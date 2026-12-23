"""Strategies compared on common random numbers (brief 11.3, 12; MATHS.md 16; DECISIONS.md D-056).

Every strategy is run with the same master seed, so simulation i of each draws the same parameter values and
the same random numbers for every car and purpose (models.seeding). The differences between strategies,
taken simulation by simulation, are then mostly the strategies' own effect. How much that helps is measured,
not assumed: the variance reduction is (var A + var B) / var(A - B) for the team's points, against running
the two on independent seeds.

**Per car and strategy** (each a mean over simulations, with a normal interval):
- P(win), P(podium), P(points), expected points, expected position when classified, P(classified),
  retirement risk (retired or did not start);
- 10th-percentile points (a bootstrap interval) and the sd of points (consistency).

**For the team:** expected constructors' points (both cars) and their 10th percentile, P(either car wins),
P(either car on the podium) and P(both classified).

**Against the reference** (the first strategy), per simulation: the difference in each car's and the team's
points, and in win and podium; mean and interval, and whether the interval excludes 0.

**Why** (means over simulations, for each car): seconds in the pit lane and stationary, on tyres (compound
offset and degradation), in traffic and under neutralisations; the number of stops; and the points difference
from the reference in the simulations with a Safety Car, VSC or red flag, and in those without.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import partial

import numpy as np

from f1sim.config.layers import LayeredParameters
from f1sim.errors import ConfigError
from f1sim.experiments.runner import RunSpec, map_simulations
from f1sim.models.race import DNS, RETIRED, RaceResult
from f1sim.models.template import RaceTemplate
from f1sim.strategy.files import Strategy, apply_to

FEATURES = ("position", "points", "classified", "retired", "stops", "pit_s", "tyre_s", "traffic_s", "neutral_s", "time_s")
F = {name: k for k, name in enumerate(FEATURES)}
MODEL_PLAN = "model plan"


def summarise(cars: tuple[int, ...], result: RaceResult) -> tuple[list[list[float]], bool]:
    """Per car the FEATURES, and whether the race had a Safety Car, VSC or red flag. Module level, so that worker
    processes can import it."""
    c, lt, a = result.classification, result.laps, result.attribution
    rows = []
    for i in cars:
        done = lt.completed[i]
        rows.append([
            float(c.position[i]), float(c.points[i]), float(bool(c.classified[i])),
            float(c.finish_status[i] in (RETIRED, DNS)), float(lt.pit_in[i].sum()),
            float(np.nansum(a["pit_lane"][i][done]) + np.nansum(a["pit_stationary"][i][done])),
            float(np.nansum(a["tyre_compound"][i][done]) + np.nansum(a["tyre_degradation"][i][done])),
            float(np.nansum(a["traffic"][i][done])), float(np.nansum(a["neutralisation"][i][done])),
            float(c.total_time_s[i]),
        ])
    neutral = bool(result.track_status is not None and np.any(result.track_status != 0))
    return rows, neutral


@dataclass(frozen=True)
class Interval:
    value: float
    low: float
    high: float

    @property
    def excludes_zero(self) -> bool:
        return self.low > 0 or self.high < 0


def mean_interval(x: np.ndarray, z: float) -> Interval:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if not x.size:
        return Interval(float("nan"), float("nan"), float("nan"))
    m = float(x.mean())
    half = z * float(x.std(ddof=1)) / np.sqrt(x.size) if x.size > 1 else float("nan")
    return Interval(m, m - half, m + half)


def quantile_interval(x: np.ndarray, q: float, *, replicates: int = 500, seed: int = 0, confidence: float = 0.95) -> Interval:
    x = np.asarray(x, dtype=float)
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(0x5747,)))
    boots = np.quantile(x[rng.integers(0, x.size, size=(replicates, x.size))], q, axis=1)
    tail = (1 - confidence) / 2
    lo, hi = np.quantile(boots, [tail, 1 - tail])
    return Interval(float(np.quantile(x, q)), float(lo), float(hi))


@dataclass(frozen=True)
class Evaluation:
    names: tuple[str, ...]                 # strategies; the first is the reference
    car_ids: tuple[str, ...]               # the cars reported (the primary team's)
    data: np.ndarray                       # (strategies, simulations, cars, FEATURES)
    neutral: np.ndarray | None             # (strategies, simulations) bool; None when read back, as it is not stored
    n_simulations: int
    master_seed: int
    confidence: float
    labels: tuple[str, ...]                # each strategy's label (file, sha256) or the model plan

    @property
    def z(self) -> float:
        from statistics import NormalDist
        return NormalDist().inv_cdf(0.5 + self.confidence / 2)

    def feature(self, s: int, car: int, name: str) -> np.ndarray:
        return self.data[s, :, car, F[name]]

    def team_points(self, s: int) -> np.ndarray:
        return self.data[s, :, :, F["points"]].sum(axis=1)

    def objectives(self, s: int) -> dict[str, dict[str, Interval]]:
        """Per car id and "team": objective -> interval."""
        z = self.z
        out: dict[str, dict[str, Interval]] = {}
        for k, car in enumerate(self.car_ids):
            pos, pts = self.feature(s, k, "position"), self.feature(s, k, "points")
            out[car] = {
                "P(win)": mean_interval(pos == 1, z), "P(podium)": mean_interval(pos <= 3, z),
                "P(points)": mean_interval(pts > 0, z), "expected points": mean_interval(pts, z),
                "expected position (classified)": mean_interval(pos, z),
                "P(classified)": mean_interval(self.feature(s, k, "classified"), z),
                "retirement risk": mean_interval(self.feature(s, k, "retired"), z),
                "points, 10th percentile": quantile_interval(pts, 0.1, seed=self.master_seed, confidence=self.confidence),
                "points sd": Interval(float(np.std(pts, ddof=1)), float("nan"), float("nan")),
            }
        team = self.team_points(s)
        both = self.data[s, :, :, F["classified"]].min(axis=1)
        with np.errstate(invalid="ignore"):
            first = self.data[s, :, :, F["position"]] == 1
            podium = self.data[s, :, :, F["position"]] <= 3
        out["team"] = {"expected constructors' points": mean_interval(team, z),
                       "P(either car wins)": mean_interval(first.any(axis=1), z),
                       "P(either car on the podium)": mean_interval(podium.any(axis=1), z),
                       "P(both classified)": mean_interval(both, z),
                       "points, 10th percentile": quantile_interval(team, 0.1, seed=self.master_seed,
                                                                    confidence=self.confidence),
                       "points sd": Interval(float(np.std(team, ddof=1)), float("nan"), float("nan"))}
        return out

    def paired(self, s: int, ref: int = 0) -> dict[str, Interval]:
        """Strategy s minus the reference, simulation by simulation."""
        z = self.z
        out = {"team points": mean_interval(self.team_points(s) - self.team_points(ref), z)}
        for k, car in enumerate(self.car_ids):
            d = lambda name: self.feature(s, k, name) - self.feature(ref, k, name)  # noqa: E731
            out[f"{car} points"] = mean_interval(d("points"), z)
            ps, pr = self.feature(s, k, "position"), self.feature(ref, k, "position")
            out[f"{car} P(win)"] = mean_interval((ps == 1).astype(float) - (pr == 1), z)
            out[f"{car} P(podium)"] = mean_interval((ps <= 3).astype(float) - (pr <= 3), z)
        return out

    def variance_reduction(self, s: int, ref: int = 0) -> float:
        a, b = self.team_points(s), self.team_points(ref)
        var_d = float(np.var(a - b, ddof=1))
        return float((np.var(a, ddof=1) + np.var(b, ddof=1)) / var_d) if var_d > 0 else float("inf")

    def explanation(self, s: int, ref: int = 0) -> dict[str, dict[str, float]]:
        if self.neutral is None:
            raise ConfigError("a stored run does not keep which races were neutralised")
        out = {}
        neutral = self.neutral[s]
        for k, car in enumerate(self.car_ids):
            row = {name: float(np.nanmean(self.feature(s, k, name))) for name in ("stops", "pit_s", "tyre_s", "traffic_s", "neutral_s")}
            diff = self.feature(s, k, "points") - self.feature(ref, k, "points")
            row["points vs reference, with a neutralisation"] = float(diff[neutral].mean()) if neutral.any() else float("nan")
            row["points vs reference, without"] = float(diff[~neutral].mean()) if (~neutral).any() else float("nan")
            row["share with a neutralisation"] = float(neutral.mean())
            out[car] = row
        return out


def evaluate(template: RaceTemplate, layers: LayeredParameters, strategies: list[Strategy | None], *,
             n_simulations: int, master_seed: int, workers: int = 1, confidence: float = 0.95,
             sample_parameter_uncertainty: bool = True) -> Evaluation:
    """Run each strategy (None: the model's own plan) on the same seeds. Validate the strategies first."""
    if not strategies:
        raise ConfigError("give at least one strategy")
    cars = template.primary_car_indices()
    if not cars:
        raise ConfigError("the template names no primary team's cars to report")
    specs, names, labels = [], [], []
    for st in strategies:
        t, lay = (template, layers) if st is None else apply_to(st, template, layers)
        specs.append(RunSpec(t, lay.resolve(), master_seed, n_simulations, sample_parameter_uncertainty))
        names.append(MODEL_PLAN if st is None else st.name)
        labels.append("the model's common plan" if st is None else f"{st.name} ({st.path}, sha256 {st.sha256[:12]})")
    if len(set(names)) != len(names):
        raise ConfigError("two strategies have the same name")
    results = map_simulations(specs, partial(summarise, tuple(cars)), workers=workers)
    data = np.array([[rows for rows, _ in per] for per in results], dtype=float)
    neutral = np.array([[flag for _, flag in per] for per in results], dtype=bool)
    return Evaluation(tuple(names), tuple(template.car_ids[i] for i in cars), data, neutral, n_simulations, master_seed,
                      confidence, tuple(labels))
