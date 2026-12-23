"""Reliability of a backtest's forecasts (brief 14, 15; MATHS.md 15): of the times an event was given a probability
near p, how often did it happen?

The events are those of the Brier scores (validation.metrics): win, podium, points and not classified, with a
finisher's place counted among the classified starters. Forecasts are grouped into ten equal bins of probability,
set before any result was looked at. From the top down, a bin with fewer than MIN_FORECASTS joins the next one, so
that no point rests on a handful of forecasts.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from f1sim.errors import ConfigError
from f1sim.reporting.stats import wilson
from f1sim.validation.metrics import actual_categories

EVENTS = ("win", "podium", "points", "retire")
BINS, MIN_FORECASTS, POINTS_PLACES = 10, 10, 10


def forecast_events(forecasts: pd.DataFrame, outcomes: pd.DataFrame) -> pd.DataFrame:
    """One row per race, car and event: the probability forecast and whether it happened. `forecasts` holds one
    predictor's rows of a stored backtest, which leave out results of probability 0."""
    if forecasts["predictor"].nunique() != 1:
        raise ConfigError("give one predictor's forecasts")
    parts, by_race = [], dict(tuple(forecasts.groupby("event_id")))
    for event_id, o in outcomes.groupby("event_id", sort=False):
        if event_id not in by_race:
            raise ConfigError(f"no forecast for {event_id}")
        n = len(o)
        category = actual_categories(o["position"].astype("Float64").to_numpy(dtype=float, na_value=np.nan), o["classified"].to_numpy(dtype=bool))
        f = by_race[event_id]
        place = f["position"].astype("Float64").fillna(n + 1).to_numpy(dtype=float).astype(int) - 1       # n: not classified
        prob = np.zeros((n, n + 1))
        prob[pd.Index(o["driver_id"]).get_indexer(f["driver_id"]), place] = f["probability"].to_numpy()
        for event, columns, happened in (("win", slice(0, 1), category == 0), ("podium", slice(0, 3), category < 3),
                                         ("points", slice(0, min(POINTS_PLACES, n)), category < POINTS_PLACES),
                                         ("retire", slice(n, n + 1), category == n)):
            parts.append(pd.DataFrame({"event_id": event_id, "driver_id": o["driver_id"].to_numpy(), "event": event,
                                       "probability": prob[:, columns].sum(axis=1), "happened": happened}))
    return pd.concat(parts, ignore_index=True)


def reliability(forecasts: pd.DataFrame, outcomes: pd.DataFrame, confidence: float) -> pd.DataFrame:
    """Per event and group: its range of probabilities, the number of forecasts, their mean, and the share that
    happened with a Wilson interval (which treats the cars as independent)."""
    t, rows = forecast_events(forecasts, outcomes), []
    edges = np.linspace(0, 1, BINS + 1)
    for event in EVENTS:
        e = t[t["event"] == event]
        p, y = e["probability"].to_numpy(), e["happened"].to_numpy(dtype=bool)
        which = np.clip(np.ceil(np.round(p * BINS, 9)).astype(int) - 1, 0, BINS - 1)                       # (0, 0.1], (0.1, 0.2], ...
        groups: list[list[int]] = []
        for b in reversed(range(BINS)):
            if groups and np.isin(which, groups[-1]).sum() < MIN_FORECASTS:
                groups[-1].append(b)
            else:
                groups.append([b])
        if len(groups) > 1 and np.isin(which, groups[-1]).sum() < MIN_FORECASTS:
            groups[-2:] = [groups[-2] + groups[-1]]
        for g in reversed(groups):
            here = np.isin(which, g)
            if here.any():
                share = wilson(int(y[here].sum()), int(here.sum()), confidence)
                rows.append({"event": event, "from": float(edges[min(g)]), "to": float(edges[max(g) + 1]), "forecasts": int(here.sum()),
                             "forecast": float(p[here].mean()), "happened": share.value, "low": share.low, "high": share.high})
    return pd.DataFrame(rows)
