"""Stage 7b: the graphs show the numbers of the tables they are drawn from, and their text fits (D-060).
Hand-built races, invented forecasts and the labelled synthetic demo; no number here is a real result."""
from __future__ import annotations

import dataclasses

import matplotlib
import numpy as np
import pandas as pd
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_hex
from matplotlib.text import Text

from f1sim.demo import BANNER
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError, MissingDataError
from f1sim.estimation.explain import compare_segments
from f1sim.experiments import storage
from f1sim.experiments.experiment import run_experiment
from f1sim.models.race import GREEN, IncidentConfig, RED_FLAG, SAFETY_CAR, VSC
from f1sim.reporting import charts, style
from f1sim.reporting.header import experiment_header
from f1sim.reporting.stats import driver_stats
from f1sim.strategy.evaluate import FEATURES, F, Evaluation
from f1sim.validation.calibration import MIN_FORECASTS, forecast_events, reliability
from f1sim.validation.metrics import Forecast, Outcome, race_metrics
from tests.conftest import make_config
from tests.test_reports import view_of
from tests.test_segments import L, _profile, _segmentation, lap_traces, synthetic_run

HEADER = ["> **the banner's own line**", "", "- **Event:** Test (`2026-00-test`)", "- **Plans:** left out", "- **Scenario:** " + "a long scenario " * 25]


def drawn(fig) -> list[Text]:
    """Every text with something in it, laid out as in the saved image."""
    with matplotlib.rc_context(style._rc()):
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
    return [t for t in fig.findobj(Text) if t.get_text().strip() and t.get_visible()]


def outside(fig) -> list[str]:
    """Texts that run off the image."""
    texts, box, never_drawn = drawn(fig), fig.bbox, set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):                              # matplotlib keeps ticks beyond the limits, and does not draw them
            low, high = sorted(axis.get_view_interval())
            never_drawn |= {id(k.label1) for k in axis.get_major_ticks() if not low <= k.get_loc() <= high}
    boxes = [(t.get_text(), t.get_window_extent()) for t in texts if id(t) not in never_drawn]
    assert boxes
    return [text for text, b in boxes if b.x0 < box.x0 - 1 or b.x1 > box.x1 + 1 or b.y0 < box.y0 - 1 or b.y1 > box.y1 + 1]


def lines_of(ax, colour: str) -> list:
    return [x for x in ax.lines if to_hex(x.get_color()) == colour and len(x.get_xdata()) > 2]


# --- the shared look --------------------------------------------------------------------------------------

def test_wrapping_is_measured_and_labels_are_spread():
    text = "Seconds behind the first car to complete each lap. " * 9
    lines = style.wrap(text, 9)
    assert " ".join(lines) == " ".join(text.split()) and len(lines) > 2
    assert max(style._width(x, 9) for x in lines) <= style.WIDTH - 2 * style._MARGIN
    assert style._width(f"{lines[0]} {lines[1].split()[0]}", 9) > style.WIDTH - 2 * style._MARGIN        # no line was cut short
    assert style.wrap("", 9) == []
    got = style.spread([10.0, 10.1, 30.0, 9.9], 2.0)
    assert got[2] == 30.0 and sorted(got[:2] + got[3:]) == pytest.approx([8.0, 10.0, 12.0]) and got[3] < got[0] < got[1]
    assert style.signed(-1.25, 1).startswith("\N{MINUS SIGN}") and style.signed(0.5, 2) == "+0.50"


def _separation(a: str, b: str, sight: str | None) -> float:
    """OKLab distance x 100, for normal sight or under simulated colour blindness (Machado et al. 2009, full severity)."""
    seen = {None: np.eye(3), "protan": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
            "deutan": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]}[sight]
    lab = []
    for colour in (a, b):
        c = np.array([int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)])
        c = np.clip(np.array(seen) @ np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4), 0, 1)
        m = np.cbrt(np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                              [0.0883024619, 0.2817188376, 0.6299787005]]) @ c)
        lab.append(np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                             [0.0259040371, 0.7827717662, -0.8086757660]]) @ m)
    return 100 * float(np.linalg.norm(lab[0] - lab[1]))


@pytest.mark.parametrize("colours", [style.SERIES, tuple(style.COMPOUND.values()), (style.BETTER, style.WORSE, style.UNCLEAR)])
def test_colours_can_be_told_apart(colours):
    pairs = [(a, b) for i, a in enumerate(colours) for b in colours[i + 1:]]
    assert min(_separation(a, b, None) for a, b in pairs) >= 15
    assert min(_separation(a, b, k) for a, b in pairs for k in ("protan", "deutan")) >= 8


def test_an_image_carries_the_facts_and_repeats_exactly(tmp_path):
    before = dict(matplotlib.rcParams)
    for name in ("a.png", "a.svg"):
        files = []
        for folder in ("one", "two"):
            fig, axes = style.styled(style.page)("Title", "How to read it.", HEADER, synthetic=True, height=2.0)
            files.append(style.save(fig, tmp_path / folder / name, "Title", HEADER).read_bytes())
        assert files[0] == files[1] and b"2026-00-test" in files[0]
    texts = " ".join(t.get_text() for t in drawn(fig))
    assert BANNER in texts and "Event: Test (2026-00-test)" in texts and "left out" not in texts and "*" not in texts
    assert dict(matplotlib.rcParams) == before                         # nobody else's graphs change
    with pytest.raises(ConfigError, match="png or svg"):
        style.save(fig, tmp_path / "a.pdf", "Title")


# --- distributions ----------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def experiment(demo, tmp_path_factory):
    path = run_experiment(demo.template, demo.layers, n_simulations=40, master_seed=3, name="charts",
                          store_root=tmp_path_factory.mktemp("charts"), regulation_versions=demo.regulations.issues_in_force).path
    c, e = storage.read_table(path, "classification"), storage.read_table(path, "entries")
    cars = [int(e.loc[e["driver_id"] == d, "car_index"].iloc[0]) for d in ("leclerc", "hamilton")]
    return c, e, cars, 0.95, "Demo", experiment_header(storage.read_manifest(path)), True


def test_finishing_positions(experiment):
    c, e, cars, *_ = experiment
    t = charts.finish_table(c, e, 0.95)
    assert t.groupby("car_index")["probability"].sum().to_numpy() == pytest.approx(1.0) and len(t) == len(e) * (len(e) + 1)
    d = {x.car_index: x for x in driver_stats(c, e, 0.95)}
    for car in cars:                                                   # the same numbers as the report's
        rows = t[t["car_index"] == car]
        win, out = rows[rows["position"] == 1].iloc[0], rows[rows["position"].isna()].iloc[0]
        assert (win["probability"], win["low"], win["high"]) == (d[car].p_win.value, d[car].p_win.low, d[car].p_win.high)
        assert out["probability"] == d[car].p_not_classified.value
    fig = charts.finish(*experiment)
    for ax, car in zip(fig.axes, cars):
        heights = [p.get_height() for p in ax.patches]
        assert heights == pytest.approx(100 * t[t["car_index"] == car]["probability"].to_numpy())
    assert not outside(fig)
    grid = charts.finish_all(*experiment)
    shown = np.ma.filled(grid.axes[0].collections[0].get_array(), np.nan).reshape(len(e), -1)
    assert np.nansum(shown, axis=1) == pytest.approx(100.0) and not outside(grid)
    order = [x.get_text() for x in grid.axes[0].get_yticklabels()]
    last = c.assign(place=c["position"].astype("Float64").fillna(len(e) + 1)).groupby("car_index")["place"].mean()
    assert order == [e.set_index("car_index")["driver_code"][i] for i in last.sort_values(kind="stable").index]


# --- one race -----------------------------------------------------------------------------------------------

def race(forced, *, hazard=0.0, laps=30):
    n = 8
    cfg = dataclasses.replace(make_config(n=n, laps=laps, seed=3), incidents=IncidentConfig(
        [hazard] * n, [0.0] * n, [0.0] * n, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, (3, 5), (2,), 1.4, 1.35, 1.2, 1.0, 0.25, 25.0, tuple(forced)))
    result = simulate_race(cfg)
    return result, view_of(result, laps)


@pytest.mark.parametrize("forced", [(), (("SC", 8, 3), ("VSC", 20, 2)), (("VSC", 5, 3), ("SC", 6, 4), ("RED", 12, 1)), (("SC", 27, 5),)])
def test_grey_bands_are_exactly_the_neutralised_laps(forced):
    result, view = race(forced)
    track = np.full(view.n_laps, GREEN) if result.track_status is None else np.asarray(result.track_status)
    marked = np.full(view.n_laps, GREEN)
    for b in charts.neutral_bands(view):
        marked[int(b.first) - 1:int(b.last)] = {"SC": SAFETY_CAR, "VSC": VSC, "Red flag": RED_FLAG}[b.kind]
    assert np.array_equal(marked, track)


def test_race_graphs_show_the_lap_table():
    result, view = race((("SC", 8, 3),), hazard=0.012)
    c = view.frames["classification"].set_index("car_index")
    cars, against = [2, 3], int(c["position"].astype("Float64").idxmin())
    out = c.index[c["finish_status"] == "RETIRED"]
    assert len(out) and against not in cars
    shown = (cars, against, "Test race", HEADER, True)
    fig, gap = charts.positions(view, *shown), charts.gaps(view, *shown)
    for k, car in enumerate([*cars, against]):
        laps = view.rows("laps", car).sort_values("lap")
        (line,), (g,) = lines_of(fig.axes[0], style.SERIES[k]), lines_of(gap.axes[0], style.SERIES[k])
        y = list(line.get_ydata())
        assert y[0] == view.entries.set_index("car_index")["grid_position"][car]
        assert y[1:1 + len(laps)] == laps["position"].tolist()
        if car not in out:
            assert y[-1] == c["position"][car] and len(y) == len(laps) + 2
        assert list(g.get_ydata()) == laps["gap_to_leader_s"].tolist()
    codes = [t.get_text() for t in drawn(fig)]
    assert all(codes.count(view.code(int(i))) >= 1 for i in c.index)    # every car is named at its end, retired or not
    assert BANNER in codes
    tyres = charts.stints(view, cars, "Test race", HEADER, True)
    bars = [p for p in tyres.axes[0].patches if p.get_height() == pytest.approx(0.62)]
    assert sum(p.get_width() for p in bars) == len(view.frames["laps"])
    assert {to_hex(p.get_facecolor()) for p in bars} == {style.COMPOUND[x] for x in view.frames["laps"]["compound"].unique()}
    assert not outside(fig) and not outside(gap) and not outside(tyres)


# --- strategies ---------------------------------------------------------------------------------------------

def _evaluation(points: dict[str, tuple[float, float]], seed: int) -> Evaluation:
    rng, n = np.random.default_rng(seed), 400
    data = np.full((len(points), n, 2, len(FEATURES)), np.nan)
    noise = rng.normal(0, 3, n)
    for s, (mean, sd) in enumerate(points.values()):
        data[s, :, :, F["points"]] = ((20 + mean + noise + rng.normal(0, sd, n)) / 2)[:, None]
        data[s, :, :, F["position"]] = 5
    labels = tuple(f"leclerc MEDIUM@{20 + s},HARD@50,SOFT / hamilton MEDIUM@{20 + 2 * s},HARD@50,SOFT" for s in range(len(points)))
    return Evaluation(tuple(points), ("ferrari:leclerc", "ferrari:hamilton"), data, None, n, seed, 0.95, labels)


def test_strategies_are_drawn_against_the_reference():
    points = {"model plan": (0.0, 0.0), "up": (4.0, 1.0), "down": (-3.0, 1.0), "same": (0.0, 1.0)}
    panels = {"lap-time tyre costs": _evaluation(points, 1), "plan-choice tyre costs": _evaluation(points | {"up": (-5.0, 1.0)}, 2)}
    fig = charts.strategies(panels, "model plan", "Test race", HEADER, False)
    for ax, ev in zip(fig.axes, panels.values()):
        dots = [x for x in ax.lines if x.get_marker() == "o"]
        want = [ev.paired(k)["team points"] for k in (1, 2, 3)]
        assert [float(x.get_xdata()[0]) for x in dots] == [iv.value for iv in want]
        assert [to_hex(x.get_color()) for x in dots] == [style.UNCLEAR if not iv.excludes_zero else style.BETTER if iv.value > 0 else style.WORSE
                                                         for iv in want]
    assert [to_hex(ax.lines[2].get_color()) for ax in fig.axes] == [style.BETTER, style.WORSE]         # "up" is good under one set only
    texts = [t.get_text() for t in drawn(fig)]
    assert not outside(fig) and "leclerc M@21,H@50,S / hamilton M@22,H@50,S" in texts and BANNER not in texts
    assert charts.short_plan("leclerc SOFT@9,WET / hamilton SOFT@9,WET") == "both cars S@9,W"
    with pytest.raises(ConfigError, match="which races were neutralised"):
        panels["lap-time tyre costs"].explanation(0)


# --- calibration ----------------------------------------------------------------------------------------------

def _backtest(races=12, n=20, seed=5):
    """Invented forecasts in the stored form (results of probability 0 left out), with the scores of the same races."""
    rng, rows, outs, scores = np.random.default_rng(seed), [], [], []
    ids = tuple(f"d{i:02d}" for i in range(n))
    for r in range(races):
        strength = np.arange(n) * 0.5
        counts = np.zeros((n, n + 1), dtype=np.int64)
        draws = []
        for _ in range(201):                                            # the last draw is the result
            alive = rng.random(n) > 0.15
            order = np.argsort(np.where(alive, strength + rng.normal(0, 2, n), np.inf))
            place = np.full(n, n)
            place[order[:alive.sum()]] = np.arange(alive.sum())
            draws.append(place)
        for place in draws[:-1]:
            counts[np.arange(n), place] += 1
        f = Forecast("simulator_x", ids, counts, 200, strength)
        real = draws[-1]
        o = Outcome(ids, np.where(real < n, real + 1.0, np.nan), real < n, np.arange(1, n + 1))
        scores.append(race_metrics(f, o))
        for i, j in zip(*np.nonzero(counts)):
            rows.append({"event_id": f"r{r}", "predictor": "simulator_x", "driver_id": ids[i], "position": j + 1 if j < n else None,
                         "probability": counts[i, j] / 200, "order_score": strength[i]})
        outs += [{"event_id": f"r{r}", "driver_id": ids[i], "grid_slot": i + 1, "position": real[i] + 1 if real[i] < n else None,
                  "classified": bool(real[i] < n)} for i in range(n)]
    return pd.DataFrame(rows).astype({"position": "Int16"}), pd.DataFrame(outs).astype({"position": "Int16"}), scores


def test_calibration_uses_the_events_of_the_scores():
    f, o, scores = _backtest()
    e = forecast_events(f, o)
    for event in ("win", "podium", "points", "retire"):                 # the same probabilities and events as the Brier scores
        x = e[e["event"] == event]
        assert len(x) == len(o)
        brier = ((x["probability"] - x["happened"]) ** 2).groupby(x["event_id"], sort=False).mean()
        assert brier.to_numpy() == pytest.approx([s[f"brier_{event}"] for s in scores])
    r = reliability(f, o, 0.95)
    for event, g in r.groupby("event"):
        x = e[e["event"] == event]
        assert g["forecasts"].sum() == len(x) and g["forecasts"].min() >= MIN_FORECASTS
        assert (g["forecast"] * g["forecasts"]).sum() == pytest.approx(x["probability"].sum())
        assert round((g["happened"] * g["forecasts"]).sum()) == x["happened"].sum()
        assert (g["from"] <= g["forecast"]).all() and (g["forecast"] <= g["to"]).all() and (g["low"] <= g["happened"]).all()
        assert g["from"].iloc[0] == 0.0 and list(g["from"][1:]) == list(g["to"][:-1])                      # no gap between groups
    fig = charts.calibration(f, o, "Simulator x", 0.95, HEADER)
    dots = [[x for x in ax.lines if x.get_marker() == "o"][0] for ax in fig.axes]
    assert [len(d.get_xdata()) for d in dots] == [(r["event"] == k).sum() for k in ("win", "podium", "points", "retire")]
    assert not outside(fig)
    with pytest.raises(ConfigError, match="one predictor"):
        forecast_events(pd.concat([f, f.assign(predictor="other")]), o)
    with pytest.raises(ConfigError, match="no forecast for r3"):
        forecast_events(f[f["event_id"] != "r3"], o)


# --- the segment map --------------------------------------------------------------------------------------------

def test_segment_map_recovers_a_planted_gap():
    seg, traces, teams = _segmentation(), {}, {}
    for team, slower in (("fast", 1.0), ("slow", 1.02), ("middle", 1.01)):
        for d in "ab":
            car, laps = synthetic_run(laps=4, profile=lambda x, k=slower: _profile(x) / k)
            traces[team + d], teams[team + d] = lap_traces(car, laps, team + d, L), team
    c = compare_segments("race", traces, seg, teams, "slow")
    assert c.rival == "fast" and c.laps == (8, 8)                       # by default the fastest other team
    lap = np.mean([t.lap_time_s for t in traces["fasta"]])
    assert c.total.value == pytest.approx(0.02 * lap, rel=0.1) and c.total.value == pytest.approx(c.difference.sum())
    assert (c.low <= c.difference + 1e-9).all() and (c.difference <= c.high + 1e-9).all()
    back = compare_segments("race", traces, seg, teams, "fast", "slow")
    assert back.difference == pytest.approx(-c.difference)
    grid, ours, theirs = c.speed
    assert np.median(theirs / ours) == pytest.approx(1.02, abs=0.005)
    assert len(c.table()) == len(seg.segments) and c.table()["difference_s"].sum() == pytest.approx(c.total.value)
    fig = charts.segment_map(c, {"slow": "Slow Team"}, "Test race", HEADER)
    texts = [t.get_text() for t in drawn(fig)]
    clear = [1000 * d for d, lo, hi in zip(c.difference, c.low, c.high) if lo > 0 or hi < 0]
    assert all(style.signed(d, 0) in texts for d in sorted(clear, key=abs)[-5:]) and clear                # the bar's value, not its index
    assert not outside(fig) and any("Where Slow Team gains and loses against fast" in t for t in texts)
    assert float(fig.axes[2].lines[2].get_ydata()[-1]) == pytest.approx(c.total.value)
    for team, rival, words in (("nobody", None, "no usable race laps"), ("fast", "nobody", "no usable race laps"), ("fast", "fast", "with itself")):
        with pytest.raises(MissingDataError, match=words):
            compare_segments("race", traces, seg, teams, team, rival)

