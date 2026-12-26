"""Worker processes that stay open, so that a question is answered in seconds (DECISIONS.md D-070).

A simulated race depends only on its `RunSpec` and its number (experiments.runner), so these are the races of
`f1sim simulate`, whichever worker runs them. Every worker imports this module, so it stays light: no pandas.
"""
from __future__ import annotations

import os
import pickle
import signal
import threading
from concurrent.futures import Future, ProcessPoolExecutor, wait
from dataclasses import dataclass
from functools import lru_cache
from multiprocessing import get_context, parent_process
from typing import Callable

import numpy as np

from f1sim.experiments.runner import RunSpec, simulate_one

JOB = 10           # races per job: short, so that a dropped question frees the workers within a fraction of a second
LOOK_S = 0.05      # how often to look whether an answer is still wanted


@dataclass(frozen=True)
class Runs:
    """Simulated races: one row per race, one column per car in the order of the template's entries."""

    position: np.ndarray      # finishing place; NaN = not classified
    points: np.ndarray

    def __len__(self) -> int:
        return len(self.position)

    def first(self, n: int) -> Runs:
        return Runs(self.position[:n], self.points[:n])

    @classmethod
    def join(cls, parts: list[Runs]) -> Runs:
        return cls(np.concatenate([p.position for p in parts]), np.concatenate([p.points for p in parts]))


def _start_worker() -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)      # Ctrl+C reaches every process of the window; the main one ends the workers
    threading.Thread(target=_end_with_parent, daemon=True).start()


def _end_with_parent() -> None:
    """Without this, a worker stays behind for good when the main process is ended from outside."""
    parent_process().join()
    os._exit(1)


@lru_cache(maxsize=4)
def _spec(blob: bytes) -> RunSpec:
    return pickle.loads(blob)


def _simulate(blob: bytes, first: int, last: int) -> Runs:
    spec = _spec(blob)
    results = [simulate_one(spec, i).classification for i in range(first, last)]
    return Runs(np.array([r.position for r in results]), np.array([r.points for r in results]))


class Simulator:
    """Runs the races of any `RunSpec` on `workers` processes. Use it as a context manager."""

    def __init__(self, workers: int) -> None:
        self._pool = ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_start_worker)
        for _ in range(workers):              # start them now: the first question should not wait for Python to load
            self._pool.submit(int)

    def __enter__(self) -> Simulator:
        return self

    def __exit__(self, *exc: object) -> None:
        self._pool.shutdown(cancel_futures=True)

    def start(self, spec: RunSpec, first: int, last: int) -> list[Future]:
        """Queue races `first` to `last - 1`."""
        blob = pickle.dumps(spec)
        return [self._pool.submit(_simulate, blob, k, min(k + JOB, last)) for k in range(first, last, JOB)]

    def finish(self, jobs: list[Future], stop: Callable[[], bool] = lambda: False) -> Runs | None:
        """The races of `start`, in order. None as soon as `stop()` is true; jobs still queued by then never run."""
        try:
            for job in jobs:
                while wait([job], timeout=LOOK_S).not_done:
                    if stop():
                        return None
            return Runs.join([job.result() for job in jobs])
        finally:
            for job in jobs:
                job.cancel()
