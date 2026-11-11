"""Random-number addresses (CONTRACTS.md 6.1, DECISIONS.md D-006).

A random stream is identified by (master seed, simulation index, purpose, car index). Each stream is its
own NumPy generator, so a simulation's numbers never depend on which worker runs it, and changing one
car's strategy never shifts the numbers another car, the weather or the Safety Car receives.

This module lives in `models` (not `experiments`) because the engine may import only `models`.
"""
from __future__ import annotations

import hashlib
from enum import IntEnum
from typing import Iterable

import numpy as np

from f1sim.errors import ConfigError


class Purpose(IntEnum):
    """Append-only. Existing numbers are never reused or renumbered."""

    PARAMETER_DRAW = 0
    LAP_NOISE = 1
    TYRE_VARIATION = 2
    PIT_STOP = 3
    RELIABILITY = 4
    DRIVER_ERROR = 5
    INCIDENT = 6
    START = 7
    OVERTAKE = 8
    RIVAL_POLICY = 9
    WEATHER = 10
    SAFETY_CAR = 11


RACE_LEVEL = 65535
"""`car_index` used for race-level streams (weather, Safety Car, parameter draws)."""


def check_seed(master_seed: int, simulation_index: int) -> None:
    for label, value in (("master_seed", master_seed), ("simulation_index", simulation_index)):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ConfigError(f"{label} must be a whole number >= 0, got {value!r}")


def generator(master_seed: int, simulation_index: int, purpose: Purpose, car_index: int) -> np.random.Generator:
    """The generator for one (simulation, purpose, car) address."""
    check_seed(master_seed, simulation_index)
    sequence = np.random.SeedSequence(master_seed, spawn_key=(simulation_index, int(purpose), int(car_index)))
    return np.random.Generator(np.random.PCG64(sequence))


def name_key(name: str) -> int:
    """A stable 64-bit integer for a parameter name (first 8 bytes of its SHA-256)."""
    return int.from_bytes(hashlib.sha256(name.encode("utf-8")).digest()[:8], "big")


def parameter_deviates(names: Iterable[str], master_seed: int, simulation_index: int) -> dict[str, float]:
    """One standard normal deviate per parameter name for one simulation.

    Each parameter has its own stream, addressed by its name, so adding, removing or overriding one
    parameter never changes the draw of another. This extends CONTRACTS.md 6.1 with a fourth spawn-key
    element: (simulation, purpose 0, RACE_LEVEL, name_key(name)).
    """
    check_seed(master_seed, simulation_index)
    seen: dict[int, str] = {}
    out: dict[str, float] = {}
    for name in names:
        key = name_key(name)
        if key in seen and seen[key] != name:
            raise ConfigError(f"parameter names {seen[key]!r} and {name!r} share a random-stream key")
        seen[key] = name
        sequence = np.random.SeedSequence(
            master_seed, spawn_key=(simulation_index, int(Purpose.PARAMETER_DRAW), RACE_LEVEL, key)
        )
        out[name] = float(np.random.Generator(np.random.PCG64(sequence)).standard_normal())
    return out
