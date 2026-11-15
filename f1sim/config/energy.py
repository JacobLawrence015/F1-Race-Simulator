"""The energy model's assumed settings as default-layer parameters (Stage 4c; D-048)."""
from __future__ import annotations

from pathlib import Path

from f1sim.config.layers import param_from_entry, read_yaml
from f1sim.models.params import Layer, Origin, Param, Status

ENERGY_PATH = Path(__file__).resolve().parent / "energy_model.yaml"


def energy_params(path: Path | None = None) -> list[Param]:
    path = Path(path or ENERGY_PATH)
    raw = read_yaml(path) or {}
    return [param_from_entry(e, layer=Layer.DEFAULT, source=f"config:{path.name}", default_status=Status.ASSUMED,
                             default_origin=Origin.DEFAULT) for e in raw.get("params") or []]
