"""Regression: a stored result hash for a fixed seed (TESTING.md section 6; D-013).

The hash is tagged with the platform that produced it. On the reference platform (the Windows machine)
the hash must match exactly. Elsewhere, summary statistics are compared within a tolerance and a
warning says so. A hash is replaced only on purpose, with the reason logged in DECISIONS.md:

    uv run python -m tests.test_regression --write
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

from f1sim.experiments.experiment import MODEL_VERSION
from f1sim.experiments.runner import RunSpec, run_simulations

REFERENCE = Path(__file__).with_name("regression_reference.json")
MASTER_SEED = 20261111
N_SIMULATIONS = 20
POSITION_TOLERANCE = 0.75


def platform_tag() -> str:
    return f"{sys.platform}|python {platform.python_version()}|numpy {np.__version__}"


def compute(demo) -> dict:
    spec = RunSpec(demo.template, demo.layers.resolve(), MASTER_SEED, N_SIMULATIONS)
    cols = run_simulations(spec, workers=1)
    hashes = cols["simulations"]["result_hash"].tolist()
    c = cols["classification"]
    means = {}
    for i, car in enumerate(demo.template.car_ids):
        pos = c["position"][c["car_index"] == i]
        means[car] = round(float(np.nanmean(pos)), 4)
    return {"combined_hash": hashlib.sha256("".join(hashes).encode()).hexdigest(), "mean_position": means,
            "demo_dataset": demo.template.dataset_id, "params_hash": spec.params.content_hash,
            "model_version": MODEL_VERSION}


@pytest.mark.regression
def test_fixed_seed_result_matches_the_stored_reference(demo):
    assert REFERENCE.exists(), "no regression reference; create it with `uv run python -m tests.test_regression --write`"
    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
    got = compute(demo)
    for key in ("demo_dataset", "params_hash", "model_version"):
        assert got[key] == ref[key], (f"{key} changed ({ref[key]} -> {got[key]}): regenerate the reference on "
                                      "purpose and log the reason in DECISIONS.md")
    tag = platform_tag()
    if tag in ref["hashes"]:
        assert got["combined_hash"] == ref["hashes"][tag]
        return
    warnings.warn(f"no reference hash for {tag}; compared mean positions within {POSITION_TOLERANCE} instead")
    for car, expected in ref["mean_position"].items():
        assert abs(got["mean_position"][car] - expected) <= POSITION_TOLERANCE, car


if __name__ == "__main__" and "--write" in sys.argv:
    from f1sim.config.layers import load_defaults
    from f1sim.demo import load_demo

    settings, defaults = load_defaults()
    result = compute(load_demo(settings, defaults))
    ref = json.loads(REFERENCE.read_text(encoding="utf-8")) if REFERENCE.exists() else {"hashes": {}}
    if ref.get("params_hash") not in (None, result["params_hash"]) or ref.get("model_version") not in (None, result["model_version"]):
        ref["hashes"] = {}  # inputs changed: hashes from other platforms no longer apply
    ref.update({k: v for k, v in result.items() if k != "combined_hash"})
    ref["hashes"][platform_tag()] = result["combined_hash"]
    ref.update({"master_seed": MASTER_SEED, "n_simulations": N_SIMULATIONS, "reference_platform": platform_tag()})
    REFERENCE.write_text(json.dumps(ref, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {REFERENCE} for {platform_tag()}")
