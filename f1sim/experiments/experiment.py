"""Running, storing and reproducing an experiment (CONTRACTS.md 6.4).

`run_experiment` resolves the parameter layers, runs the Monte Carlo simulations, and (unless told not
to) stores a named experiment with full detail. `reproduce_race` rebuilds any single race from a stored
experiment's manifest and inputs and its simulation index.
"""
from __future__ import annotations

import platform
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import f1sim
from f1sim.config.layers import LayeredParameters
from f1sim.errors import ConfigError
from f1sim.experiments import storage
from f1sim.experiments.runner import RunSpec, run_simulations, simulate_one
from f1sim.models.params import ResolvedParameterSet, canonical_json, format_utc, sha256_text
from f1sim.models.race import RaceResult
from f1sim.models.template import RaceTemplate
from f1sim.paths import code_version

MODEL_VERSION = "stage5d-weather"   # engine: Stage 1 skeleton + degradation tables (4a) + energy (4c) + incidents (5a) + pit distribution and double stacks (5b) + strategy policies (5c) + weather (5d)
SCENARIO = "normal: the model as estimated, with no change"   # the default label (experiments.scenarios)


@dataclass
class ExperimentResult:
    experiment_id: str
    path: Path | None                     # None when the experiment was not stored
    manifest: dict[str, Any]
    frames: dict[str, pd.DataFrame] = field(repr=False)


def config_hash(spec: RunSpec) -> str:
    """Hash of everything that determines the results (the worker count is deliberately excluded)."""
    return sha256_text(canonical_json({
        "template": spec.template.to_dict(), "params_hash": spec.params.content_hash,
        "master_seed": spec.master_seed, "n_simulations": spec.n_simulations,
        "sample_parameter_uncertainty": spec.sample_parameter_uncertainty, "model_version": MODEL_VERSION,
    }))


def platform_record() -> dict[str, str]:
    import pyarrow

    return {"python": sys.version.split()[0], "numpy": np.__version__, "pandas": pd.__version__,
            "pyarrow": pyarrow.__version__, "os": platform.platform(), "machine": platform.machine()}


def run_experiment(template: RaceTemplate, layers: LayeredParameters, *, n_simulations: int, master_seed: int,
                   workers: int = 1, name: str = "experiment", store_root: Path | None = None,
                   sample_parameter_uncertainty: bool = True, regulation_versions: dict | None = None,
                   regulation_issues_read: dict | None = None, detail: bool = True,
                   scenario: str = SCENARIO, estimation_model: str | None = None) -> ExperimentResult:
    """`scenario` labels the run; the scenario's parameter changes are already in `layers` (experiments.scenarios).
    `estimation_model` names the model that made the parameters (such as `v7b`; None for the demo); `model_version` in the
    manifest is the engine's."""
    created = datetime.now(timezone.utc).replace(microsecond=0)
    t0 = time.perf_counter()
    params = layers.resolve()
    spec = RunSpec(template, params, master_seed, n_simulations, sample_parameter_uncertainty)
    chash = config_hash(spec)
    t1 = time.perf_counter()
    columns = run_simulations(spec, workers=workers, detail=detail)
    t2 = time.perf_counter()
    frames = {table: storage.columns_to_frame(table, cols) for table, cols in columns.items()}
    frames["entries"] = pd.DataFrame({
        "car_index": np.arange(len(template.entries), dtype=np.int16),
        "car_id": [e.car_id for e in template.entries], "team_id": [e.team_id for e in template.entries],
        "driver_id": [e.driver_id for e in template.entries], "driver_code": [e.driver_code for e in template.entries],
        "grid_position": [template.grid.index(e.car_id) + 1 for e in template.entries],
    }).astype({"car_id": "string", "team_id": "string", "driver_id": "string", "driver_code": "string"})
    frames["params"] = params.to_frame()
    t3 = time.perf_counter()

    sims = frames["simulations"]
    commit, dirty = code_version()
    experiment_id = storage.make_experiment_id(created, name, chash)
    manifest: dict[str, Any] = {
        "schema_version": storage.SCHEMA_VERSION,
        "experiment_id": experiment_id,
        "name": name,
        "kind": "named",
        "created": format_utc(created),
        "event_id": template.event_id,
        "event_name": template.event_name,
        "model_version": MODEL_VERSION,
        "estimation_model": estimation_model,
        "config_hash": chash,
        "params_hash": params.content_hash,
        "template_hash": template.content_hash(),
        "regulation_versions": regulation_versions or {},
        "regulation_issues_read": regulation_issues_read or {},
        "data_snapshot_id": template.dataset_id,
        "code_version": commit,
        "code_dirty": dirty,
        "master_seed": master_seed,
        "n_simulations": n_simulations,
        "workers": workers,
        "sample_parameter_uncertainty": sample_parameter_uncertainty,
        "scenario": scenario,
        "grid_kind": template.grid_kind,
        "primary": {"team_id": template.primary_team_id, "driver_ids": list(template.primary_driver_ids),
                    "car_ids": [template.car_ids[i] for i in template.primary_car_indices()]},
        "strategies": {s.car_id: s.strategy_id for s in template.strategies},
        "synthetic": template.synthetic,
        "share_params_estimated_or_assumed": params.share_estimated_or_assumed(),
        "param_status_counts": params.status_counts(),
        "n_params": len(params),
        "integrity": {"races": int(len(sims)), "races_with_failures": int((sims["integrity_failed"] > 0).sum()),
                      "failed_checks": int(sims["integrity_failed"].sum())},
        "platform": platform_record(),
        "tables": sorted(frames),
        "timings_s": {"resolve": round(t1 - t0, 4), "simulate": round(t2 - t1, 4), "tabulate": round(t3 - t2, 4)},
    }
    path = None
    if store_root is not None:
        inputs = {"schema_version": storage.SCHEMA_VERSION, "template": template.to_dict(),
                  "layers": layers.to_dict(), "params": params.to_dict()}
        partial = storage.write_tables(Path(store_root), experiment_id, inputs, frames)
        manifest["timings_s"]["store"] = round(time.perf_counter() - t3, 4)
        path = storage.finalize(partial, manifest)
    return ExperimentResult(experiment_id, path, manifest, frames)


def load_spec(path: Path) -> RunSpec:
    """Rebuild the RunSpec of a stored experiment, checking it against the manifest's hashes."""
    manifest, inputs = storage.read_manifest(path), storage.read_inputs(path)
    template = RaceTemplate.from_dict(inputs["template"])
    params = ResolvedParameterSet.from_dict(inputs["params"])  # refuses a set whose hash does not match
    if params.content_hash != manifest["params_hash"]:
        raise ConfigError("stored parameters do not match the manifest's params_hash")
    resolved_again = LayeredParameters.from_dict(inputs["layers"]).resolve()
    if resolved_again.content_hash != params.content_hash:
        raise ConfigError("stored layers do not resolve to the stored parameter set")
    if manifest.get("model_version") != MODEL_VERSION:
        raise ConfigError(f"experiment was made with model {manifest.get('model_version')}, this code is {MODEL_VERSION}")
    spec = RunSpec(template, params, int(manifest["master_seed"]), int(manifest["n_simulations"]),
                   bool(manifest["sample_parameter_uncertainty"]))
    if config_hash(spec) != manifest["config_hash"]:
        raise ConfigError("stored inputs do not match the manifest's config_hash")
    return spec


def reproduce_race(manifest_path: Path, simulation_index: int) -> RaceResult:
    """Re-simulate race `simulation_index` of a stored experiment."""
    spec = load_spec(manifest_path)
    if not 0 <= simulation_index < spec.n_simulations:
        raise ConfigError(f"simulation index must be 0..{spec.n_simulations - 1}")
    return simulate_one(spec, simulation_index)
