"""Stored optimiser runs (brief 12: summaries, seeds and the configuration only; DECISIONS.md D-057, D-058).

Layout: `<data dir>/optimisations/<UTC timestamp>-<event>-<hash>/`

- `manifest.json`: schema, event, snapshot, engine, model and code versions, the parameter and template hashes
  under each set of tyre costs, settings, objective, seeds, and each finalist's plans and contingency rules;
- `screening.parquet`: one row per plan, round and set of tyre costs: simulations, mean, the paired difference
  from the round's best plan with its interval, and whether the plan was kept, dropped or cut;
- `final.parquet`: one row per finalist, simulation, car and set of tyre costs: position, points, status, stops
  and the seconds spent in the pits, on tyres, in traffic and under neutralisations;
- `report.md`: the report as it was printed.

No lap is stored. Any race can be run again from the plan, the seed and the simulation index: `rebuild`
builds the same inputs from the same snapshot and refuses if their hashes differ, and `reproduce` runs the race
and checks it against the stored row.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError, IntegrityError
from f1sim.experiments.assemble import build_race_config
from f1sim.experiments.experiment import MODEL_VERSION, platform_record
from f1sim.experiments.storage import MANIFEST, find_folder, finalize, list_folders, make_experiment_id, new_partial, read_table
from f1sim.models.params import canonical_json, format_utc, sha256_text
from f1sim.models.race import RaceResult
from f1sim.models.seeding import parameter_deviates
from f1sim.paths import code_version
from f1sim.strategy.environment import REFERENCE, Environment
from f1sim.strategy.evaluate import FEATURES, F, Evaluation, summarise
from f1sim.strategy.optimiser import EXACT, Optimisation
from f1sim.strategy.pool import Candidate, Plan, configure

SCHEMA_VERSION = 1
KIND = "optimisation"
REPORT = "report.md"
# (classified, retired or did not start) -> the stored status
_STATUS = {(True, False): "classified", (True, True): "retired, classified", (False, True): "retired",
           (False, False): "not classified"}


def optimisations_root(data_dir: Path) -> Path:
    return Path(data_dir) / "optimisations"


def _plan_dict(p: Plan) -> dict[str, Any]:
    return {"stints": [[c, e] for c, e in p.stints], "rules": dict(p.rules), "start_tyre_age_laps": p.start_age,
            "energy": list(p.energy)}


def _plan(d: dict[str, Any]) -> Plan:
    return Plan(tuple((c, e) for c, e in d["stints"]), tuple(sorted(d["rules"].items())), int(d["start_tyre_age_laps"]),
                tuple(d["energy"]))


def _origin(o: Optimisation, name: str) -> str:
    if name in (REFERENCE, EXACT):
        return "model"
    return "manual" if name in o.manual else "lap_time" if name.startswith("L") else "plan_choice"


def config_hash(o: Optimisation) -> str:
    """Everything that determines the results; the worker count is left out, as in experiments."""
    return sha256_text(canonical_json({
        "environments": {k: [e.template.content_hash(), e.layers.resolve().content_hash] for k, e in o.environments.items()},
        "settings": dataclasses.asdict(o.settings), "objective": o.weights, "mode": o.mode, "master_seed": o.master_seed,
        "n_simulations": next(iter(o.evaluations.values())).n_simulations, "engine_version": MODEL_VERSION,
        "manual": {m: [_plan_dict(p) for p in o.candidates[m]] for m in o.manual},
    }))


def screening_frame(o: Optimisation) -> pd.DataFrame:
    """`plan_1` and `rules_1` belong to the manifest's first primary car, `plan_2` and `rules_2` to the second."""
    rows = []
    for t in o.tested:
        row: dict[str, Any] = {"tyres": t.tyres, "round": t.round, "phase": o.rounds[t.round].phase}
        for k, p in enumerate(t.plans, start=1):
            row[f"plan_{k}"], row[f"rules_{k}"] = p.text, canonical_json(dict(p.rules))
        row.update(simulations=t.simulations, mean=t.mean, difference=t.difference, low=t.low, high=t.high, outcome=t.outcome)
        rows.append(row)
    frame = pd.DataFrame(rows)
    text = [c for c in frame.columns if frame[c].dtype == object or str(frame[c].dtype) in ("str", "string")]
    return frame.astype({**{c: "string" for c in text}, "round": "int16", "simulations": "int32"})


def final_frame(o: Optimisation) -> pd.DataFrame:
    parts = []
    for tyres, ev in o.evaluations.items():
        s, n, c, _ = ev.data.shape
        strategy, sim, car = (a.ravel() for a in np.meshgrid(np.arange(s), np.arange(n), np.arange(c), indexing="ij"))
        d = {k: ev.data[..., i].ravel() for k, i in F.items()}
        status = [_STATUS[bool(a), bool(b)] for a, b in zip(d["classified"], d["retired"])]
        parts.append(pd.DataFrame({
            "tyres": tyres, "strategy": np.array(ev.names, dtype=object)[strategy], "sim": sim.astype(np.int32),
            "car_id": np.array(ev.car_ids, dtype=object)[car], "position": pd.Series(d["position"]).astype("Int16"),
            "points": d["points"], "status": status, "stops": d["stops"].astype(np.int16), "pit_s": d["pit_s"],
            "tyre_s": d["tyre_s"], "traffic_s": d["traffic_s"], "neutral_s": d["neutral_s"]}))
    return pd.concat(parts, ignore_index=True).astype({c: "string" for c in ("tyres", "strategy", "car_id", "status")})


def new_id(o: Optimisation, created: datetime) -> str:
    first = next(iter(o.environments.values()))
    return make_experiment_id(created, first.template.event_id, config_hash(o))


def store(o: Optimisation, root: Path, report: str, *, created: datetime, workers: int, timings_s: dict[str, float]) -> Path:
    envs = o.environments
    t, ev = next(iter(envs.values())).template, next(iter(o.evaluations.values()))
    commit, dirty = code_version()
    frames = {"screening": screening_frame(o), "final": final_frame(o)}
    run_id = new_id(o, created)
    manifest = {
        "schema_version": SCHEMA_VERSION, "kind": KIND, "optimisation_id": run_id, "created": format_utc(created),
        "event_id": t.event_id, "event_name": t.event_name, "n_laps": t.n_laps, "synthetic": t.synthetic,
        "data_snapshot_id": t.dataset_id, "engine_version": MODEL_VERSION,
        "model_versions": {k: e.model for k, e in envs.items()}, "code_version": commit, "code_dirty": dirty,
        "config_hash": config_hash(o), "params_hash": {k: e.layers.resolve().content_hash for k, e in envs.items()},
        "template_hash": {k: e.template.content_hash() for k, e in envs.items()},
        "objective": o.weights, "mode": o.mode, "settings": dataclasses.asdict(o.settings),
        "master_seed": o.master_seed, "final_seed": o.final_seed, "n_simulations": ev.n_simulations,
        "confidence": ev.confidence, "races": o.races, "workers": workers, "primary_car_ids": list(ev.car_ids),
        "finalists": {name: {"origin": _origin(o, name), "plans": {car: _plan_dict(p) for car, p in zip(ev.car_ids, cand)}}
                      for name, cand in o.candidates.items()},
        "best": {k: o.best(k) for k in envs},
        "tables": sorted(frames), "platform": platform_record(), "timings_s": timings_s,
    }
    partial = new_partial(Path(root), run_id)
    for name, frame in frames.items():
        frame.to_parquet(partial / f"{name}.parquet", engine="pyarrow", index=False)
    (partial / REPORT).write_text(report, encoding="utf-8")
    return finalize(partial, manifest)


# --- reading them back ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Record:
    path: Path
    manifest: dict[str, Any]

    def table(self, name: str, *, sim: int | None = None) -> pd.DataFrame:
        if name not in self.manifest["tables"]:
            raise ConfigError(f"an optimiser run has the tables {', '.join(self.manifest['tables'])}, not {name!r}")
        return read_table(self.path, name, sim=sim)

    @property
    def report(self) -> str:
        return (self.path / REPORT).read_text(encoding="utf-8")

    @property
    def header(self) -> list[str]:
        """The facts at the top of the stored report, with the event and the run's id."""
        m, top = self.manifest, self.report.split("\n## ", 1)[0].splitlines()
        facts = [line for line in top if line.startswith("- **") and not line.startswith("- **Stored as:")]
        return [f"- **Event:** {m['event_name']} (`{m['event_id']}`)", *facts, f"- **Optimiser run:** `{m['optimisation_id']}`"]

    def evaluation(self, tyres: str) -> Evaluation:
        """The final evaluation, so that its statistics come from the same code as the report's. Two things are not
        stored: which races were neutralised, and the cars' race times."""
        m = self.manifest
        if tyres not in m["params_hash"]:
            raise ConfigError(f"this run was scored under {', '.join(m['params_hash'])} costs, not {tyres}")
        names, cars, n = tuple(m["finalists"]), tuple(m["primary_car_ids"]), m["n_simulations"]
        f = self.table("final")
        f = f[f["tyres"] == tyres]
        at = (pd.Index(names).get_indexer(f["strategy"]), f["sim"].to_numpy(), pd.Index(cars).get_indexer(f["car_id"]))
        if len(f) != len(names) * n * len(cars) or min(at[0].min(), at[2].min()) < 0:
            raise IntegrityError(f"{self.path.name}: the final table does not hold every finalist, simulation and car")
        data = np.full((len(names), n, len(cars), len(FEATURES)), np.nan)
        for col in ("position", "points", "stops", "pit_s", "tyre_s", "traffic_s", "neutral_s"):
            data[(*at, F[col])] = f[col].astype("Float64").to_numpy(dtype=float, na_value=np.nan)
        flags = {v: k for k, v in _STATUS.items()}
        for k, col in enumerate(("classified", "retired")):
            data[(*at, F[col])] = [float(flags[x][k]) for x in f["status"]]
        labels = tuple(" / ".join(f"{car.split(':')[1]} {p.text}" for car, p in zip(cars, self.candidate(name))) for name in names)
        return Evaluation(names, cars, data, None, n, m["final_seed"], m["confidence"], labels)

    def candidate(self, name: str) -> Candidate:
        finalists = self.manifest["finalists"]
        if name not in finalists:
            raise ConfigError(f"no finalist {name!r}; this run has {', '.join(finalists)}")
        return tuple(_plan(finalists[name]["plans"][car]) for car in self.manifest["primary_car_ids"])


def list_optimisations(data_dir: Path) -> list[dict[str, Any]]:
    return list_folders(optimisations_root(data_dir))


def open_optimisation(data_dir: Path, ref: str) -> Record:
    """A stored run from a path, an exact id, or a unique id prefix."""
    folder = find_folder(optimisations_root(data_dir), ref, "optimiser run", "optimisation_id")
    return Record(folder, json.loads((folder / MANIFEST).read_text(encoding="utf-8")))


# --- running one of its races again ---------------------------------------------------------------------

def check_environment(record: Record, env: Environment) -> None:
    m, k = record.manifest, env.tyres
    if m["engine_version"] != MODEL_VERSION:
        raise ConfigError(f"the run was made with engine {m['engine_version']}, this code is {MODEL_VERSION}")
    if env.template.content_hash() != m["template_hash"].get(k) or env.layers.resolve().content_hash != m["params_hash"].get(k):
        raise ConfigError(f"the inputs built now differ from the stored run's under {k} costs, so its races cannot be repeated "
                          f"exactly: the estimation code, the configuration or the 2023-2025 race history has changed since {m['code_version']}")


def rebuild(record: Record, data_dir: Path, tyres: str, workers: int = 1) -> Environment:
    """The race the run was scored in, built again from the snapshot it names and checked against its hashes."""
    from f1sim.config.layers import load_defaults
    from f1sim.data.snapshot import snapshot_by_id
    from f1sim.estimation.models import ModelBuilder, opened_races
    from f1sim.strategy.environment import build_environments

    m = record.manifest
    if tyres not in m["params_hash"]:
        raise ConfigError(f"this run was scored under {', '.join(m['params_hash'])} costs, not {tyres}")
    settings, _ = load_defaults()
    snapshot = snapshot_by_id(data_dir, m["data_snapshot_id"])
    builder = ModelBuilder(snapshot, settings, master_seed=m["master_seed"], workers=workers, reveal=opened_races(snapshot))
    builder.check_event(m["event_id"])
    builder.prefetch(m["event_id"], workers)
    env = build_environments(builder, m["event_id"], (tyres,), m["model_versions"])[tyres]
    check_environment(record, env)
    return env


def reproduce(record: Record, env: Environment, strategy: str, sim: int) -> RaceResult:
    """Simulation `sim` of a finalist's final evaluation, run again and checked against the stored row."""
    m = record.manifest
    check_environment(record, env)
    if not 0 <= sim < m["n_simulations"]:
        raise ConfigError(f"simulation index must be 0..{m['n_simulations'] - 1}")
    params, seed, cars = env.layers.resolve(), m["final_seed"], env.template.primary_car_indices()
    values = params.to_engine_values(parameter_deviates(params.uncertain_names(), seed, sim))
    result = simulate_race(configure(build_race_config(env.template, values, seed, sim), cars, record.candidate(strategy)))
    now = np.array(summarise(cars, result)[0])
    f = record.table("final", sim=sim)
    f = f[(f["tyres"] == env.tyres) & (f["strategy"] == strategy)].set_index("car_id")
    f = f.loc[m["primary_car_ids"]]
    for col in ("position", "points", "stops", "pit_s", "tyre_s", "traffic_s", "neutral_s"):
        if not np.array_equal(f[col].astype("Float64").to_numpy(dtype=float, na_value=np.nan), now[:, F[col]], equal_nan=True):
            raise IntegrityError(f"the repeated race differs from the stored one in {col}")
    return result
