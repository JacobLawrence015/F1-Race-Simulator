"""Performance budget (TESTING.md section 7).

Workload: the demo event, 1,000 simulations, one process, full detail, not stored. On the reference
laptop (Intel Core 5 210H, Windows 11, Python 3.15.2) the same workload took between 5.6 s and 13.3 s
on 2026-11-11, depending on the laptop's power and heat state (LOG.md, session 2). The first budget,
15 s, was too close to that range. The budget is now 30 s, about 2.3 times the slowest time seen: it
still catches a real slowdown (for example, an accidental per-lap loop over all cars and laps).
"""
from __future__ import annotations

import time

import pytest

from f1sim.experiments.runner import RunSpec, run_simulations

BUDGET_S = 30.0


@pytest.mark.performance
def test_1000_demo_simulations_within_budget(demo):
    spec = RunSpec(demo.template, demo.layers.resolve(), 2026, 1000)
    start = time.perf_counter()
    cols = run_simulations(spec, workers=1)
    elapsed = time.perf_counter() - start
    print(f"\n1000 demo simulations, 1 worker: {elapsed:.2f} s ({1000 * elapsed / 1000:.2f} ms per race)")
    assert len(cols["simulations"]["sim"]) == 1000
    assert int(cols["simulations"]["integrity_failed"].sum()) == 0
    assert elapsed < BUDGET_S
