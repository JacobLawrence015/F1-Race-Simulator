"""Stage 8b: the one-shot holdout evaluation (D-065), rehearsed on ordinary scored races that pretend to be held out.

No test scores a race of the real holdout. Since the holdout was opened to the commands (D-069), one is built here, to show
that it stays hidden from every other race's model. The real-data tests are skipped without the local snapshot."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from f1sim.config.layers import load_defaults
from f1sim.data.asof import DataView
from f1sim.data.snapshot import latest_snapshot
from f1sim.errors import ConfigError, LeakageError
from f1sim.estimation import models
from f1sim.validation import backtest, holdout as h
from f1sim.validation.report import render_holdout, render_summary

ROOT = Path(__file__).resolve().parent.parent
needs_data = pytest.mark.skipif(not (ROOT / "data" / "processed").is_dir() or not (ROOT / "data" / "raw" / "freeze").is_dir(), reason="no local 2026 snapshot")
PRETEND = ("2026-03-suzuka", "2026-04-miami")
REAL = {"2026-10-spa", "2026-14-madring", "2026-18-americas"}


@pytest.fixture
def pretend(monkeypatch):
    true = models.holdout_event_ids
    fake = lambda snapshot, at: true(snapshot, at) | set(PRETEND)  # noqa: E731
    for module in (models, backtest):
        monkeypatch.setattr(module, "holdout_event_ids", fake)
    return latest_snapshot(ROOT / "data", 2026), load_defaults()[0]


class Tracing(DataView):
    reads: list[tuple] = []

    def table(self, name, **kwargs):
        frame = super().table(name, **kwargs)
        if name not in ("events", "sessions") and len(frame):
            ev = frame["event_id"] if "event_id" in frame else frame["session_id"].str.rsplit(":", n=1).str[0] if "session_id" in frame else []
            Tracing.reads.append((self.as_of, set(ev)))
        return frame


@needs_data
@pytest.mark.integration
def test_a_revealed_race_is_forecast_as_in_any_backtest_and_hidden_from_the_others(pretend):
    snapshot, settings = pretend
    Tracing.reads = []
    kw = dict(n_simulations=20, master_seed=7, bootstrap=20, models=("v5b", "v7b"))
    r = backtest.run_backtest(snapshot, settings, reveal=PRETEND, view_factory=Tracing, **kw)
    assert [x.event_id for x in r.races] == list(PRETEND) == r.manifest["holdout_evaluated"]
    assert REAL <= set(r.manifest["holdout_excluded"]) and not set(PRETEND) & set(r.manifest["holdout_excluded"])
    suzuka, miami = r.races
    assert suzuka.order_models["grid"].races == miami.order_models["grid"].races == 2          # Suzuka is no history for Miami
    for as_of, seen in Tracing.reads:
        assert not seen & REAL and not (PRETEND[0] in seen and as_of > suzuka.race_start) and not (PRETEND[1] in seen and as_of < miami.race_start)
    assert "the holdout races" in render_summary(r)
    ref = pd.DataFrame([{"event_id": str(i), "predictor": "simulator_v7b", "metric": m, "value": v} for i in range(5) for m, v in suzuka.metrics["simulator_v7b"].items()])
    assert "Holdout (2)" in render_holdout(r, ref, h.load_protocol())


@needs_data
@pytest.mark.integration
def test_the_first_revealed_race_equals_the_ordinary_backtest(monkeypatch):
    snapshot, settings = latest_snapshot(ROOT / "data", 2026), load_defaults()[0]
    kw = dict(n_simulations=20, master_seed=7, bootstrap=20, models=("v7b",))
    plain = backtest.run_backtest(snapshot, settings, events=[PRETEND[0]], **kw).races[0]
    true = models.holdout_event_ids
    for module in (models, backtest):
        monkeypatch.setattr(module, "holdout_event_ids", lambda s, at: true(s, at) | set(PRETEND))
    with pytest.raises(LeakageError, match="holdout"):
        backtest.run_backtest(snapshot, settings, events=[PRETEND[0]], **kw)                   # still refused without `reveal`
    shown = backtest.run_backtest(snapshot, settings, reveal=PRETEND[:1], **kw).races[0]
    assert shown.params_hash == plain.params_hash and shown.metrics == plain.metrics and shown.components == plain.components
    for bad in ({"reveal": ("2026-05-villeneuve",)}, {"reveal": PRETEND[:1], "events": ["2026-05-villeneuve"]}):
        with pytest.raises(ConfigError, match="only completed holdout races"):
            backtest.run_backtest(snapshot, settings, **bad, **kw)


@needs_data
@pytest.mark.integration
def test_the_check_says_only_that_a_race_can_be_run(pretend):
    lines: list[str] = []
    h.check(*pretend, h.load_protocol(), list(PRETEND), workers=1, simulations=2, progress=lines.append)
    assert lines == ["round  3 2026-03-suzuka         ready: 22 starters, 2 earlier races, v5b and v7b run",
                     "round  4 2026-04-miami          ready: 22 starters, 2 earlier races, v5b and v7b run"]


def test_it_is_refused_when_incomplete_repeated_or_uncommitted(monkeypatch, tmp_path):
    p = h.load_protocol()
    ran = []
    monkeypatch.setattr(h, "run_backtest", lambda *a, **k: ran.append(k) or "result")
    settings = SimpleNamespace(confidence_level=0.95)

    def go(races=(["a", "b"], []), code=("git:1", False)):
        monkeypatch.setattr(h, "holdout_races", lambda s: races)
        monkeypatch.setattr(h, "code_version", lambda: code)
        return h.evaluate(None, settings, p, store_root=tmp_path, workers=1)

    with pytest.raises(ConfigError, match="no data yet for c"):
        go(races=(["a"], ["c"]))
    with pytest.raises(ConfigError, match="commit the code first"):
        go(code=("git:1", True))
    with pytest.raises(ConfigError, match="reference backtest"):
        go()
    (tmp_path / p.reference).mkdir()
    (tmp_path / p.reference / "manifest.json").write_text("{}", encoding="utf-8")
    assert go() == "result" and ran[0]["reveal"] == ("a", "b") and ran[0]["models"] == p.models and ran[0]["master_seed"] == p.seed
    (tmp_path / "one").mkdir()
    (tmp_path / "one" / "manifest.json").write_text(json.dumps({"holdout_evaluated": ["a"]}), encoding="utf-8")
    with pytest.raises(ConfigError, match="scored already: one"):
        go()
    assert len(ran) == 1


def test_the_expected_range_covers_new_races_as_often_as_it_says():
    """Seventeen races, then six more from the same distribution: their mean falls inside about 95% of the time."""
    rng = np.random.default_rng(0)
    hits = [low <= new.mean() <= high for old, new in ((rng.normal(0.13, 0.03, 17), rng.normal(0.13, 0.03, 6)) for _ in range(400))
            for low, high in [h.expected_range(old, 6, 1500, 1, 0.95)]]
    assert 0.89 <= np.mean(hits) <= 0.97
    t = h.against_reference(pd.DataFrame({"predictor": "p", "metric": "rps", "value": [0.5, 0.5]}), pd.DataFrame({"predictor": "p", "metric": "rps", "value": [0.1, 0.2, np.nan, 0.15]}),
                            "p", ["rps"], h.load_protocol(), 0.95)
    assert not t["inside"][0] and t["scored"][0] == pytest.approx(0.15) and t["holdout"][0] == 0.5


def test_the_protocol_names_the_current_model_last():
    p = h.load_protocol()
    assert p.models == ("v5b", "v7b") and p.models[-1] == models.CURRENT_MODEL and p.simulations == 1000 and p.seed == 20261112


# --- the holdout opened to the commands, after it was scored (D-069) ----------------------------------

HELD = ("2026-10-spa", "2026-14-madring", "2026-18-americas", "2026-21-vegas", "2026-22-losail", "2026-23-yas_marina")


@needs_data
@pytest.mark.integration
def test_an_opened_race_is_built_and_no_model_learns_from_it():
    snapshot, settings = latest_snapshot(ROOT / "data", 2026), load_defaults()[0]
    opened = models.opened_races(snapshot)
    assert opened == tuple(e for e in HELD if e in opened) and REAL <= set(opened)
    Tracing.reads = []
    b = models.ModelBuilder(snapshot, settings, master_seed=1, view_factory=Tracing, reveal=opened)
    b.check_event("2026-14-madring")
    inputs = b.build("v7b", "2026-14-madring")
    assert inputs.template.event_id == "2026-14-madring" and len(inputs.template.grid) == b.prerace("2026-14-madring").n == 21
    start = b.start_of["2026-14-madring"].to_pydatetime()
    seen = set().union(*(ev for _, ev in Tracing.reads))
    assert all(as_of <= start for as_of, _ in Tracing.reads) and seen & set(HELD) == {"2026-14-madring"}     # not Spa, four rounds earlier
    assert not set(b.earlier("2026-20-interlagos")) & set(HELD) and not set(b.candidates) & set(HELD)
    plain = models.ModelBuilder(snapshot, settings, master_seed=1)
    assert b.earlier("2026-20-interlagos") == plain.earlier("2026-20-interlagos")                             # opening teaches the model nothing
    with pytest.raises(LeakageError, match="holdout"):
        plain.check_event("2026-14-madring")


@needs_data
@pytest.mark.integration
def test_the_holdout_stays_closed_until_its_file_says_opened(monkeypatch, tmp_path):
    from f1sim.data import snapshot as snap

    text = snap.HOLDOUT_FILE.read_text(encoding="utf-8")
    assert snap.holdout_opened(2026) and not snap.holdout_opened(2027)
    closed = tmp_path / "holdout.yaml"
    closed.write_text("\n".join(line for line in text.splitlines() if not line.startswith("opened:")), encoding="utf-8")
    monkeypatch.setattr(snap, "HOLDOUT_FILE", closed)
    assert not snap.holdout_opened(2026) and models.opened_races(latest_snapshot(ROOT / "data", 2026)) == ()
