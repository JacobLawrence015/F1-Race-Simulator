"""Tyre degradation curves (MATHS.md 3; DECISIONS.md D-044). numpy only, shared by estimation and assembly.

A curve gives the time lost at tyre age `a` laps, relative to age 0. Every form is linear in its
coefficients once its shape setting is fixed:

    linear      k1*a
    quadratic   k1*a + k2*a^2
    cliff_<c>   k1*a + k3*max(0, a - c)     the slope changes after c laps
    exp_<s>     k1*(exp(a/s) - 1)

A negative value means the tyre is faster than at age 0, for example once it is up to temperature.
"""
from __future__ import annotations

import numpy as np

FORMS = ("linear", "quadratic", "cliff_10", "cliff_15", "cliff_20", "cliff_25", "exp_10", "exp_20", "exp_40")
SIMPLICITY = {f: (0 if f == "linear" else 1) for f in FORMS}


def n_coefficients(form: str) -> int:
    return len(curve_columns(np.zeros(1), form))


def curve_columns(age: np.ndarray, form: str) -> list[np.ndarray]:
    a = np.asarray(age, dtype=float)
    if form == "linear":
        return [a]
    if form == "quadratic":
        return [a, a * a]
    if form.startswith("cliff_"):
        return [a, np.maximum(0.0, a - float(form.split("_")[1]))]
    if form.startswith("exp_"):
        return [np.expm1(a / float(form.split("_")[1]))]
    raise ValueError(f"unknown degradation curve form {form!r} (known: {', '.join(FORMS)})")


def curve_value(age: np.ndarray, form: str, coefs) -> np.ndarray:
    cols = curve_columns(age, form)
    if len(coefs) != len(cols):
        raise ValueError(f"curve {form} takes {len(cols)} coefficient(s), got {len(coefs)}")
    out = np.zeros_like(np.asarray(age, dtype=float))
    for c, col in zip(coefs, cols):
        out = out + float(c) * col
    return out
