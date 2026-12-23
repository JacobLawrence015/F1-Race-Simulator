"""Computed starting grid (brief 7.4; REGULATIONS.md 4.3, GRID-01 to GRID-05 and GRID-07).

From the qualifying classification and the grid penalties:
1. Drivers with up to `back_threshold` places of penalty take qualifying position + penalty
   (B2.5.4(b)(i)); if two land on the same slot, the better qualifier keeps it (A-03).
2. Unpenalised drivers fill the free slots in qualifying order (b)(ii).
3. Gaps close (b)(iii).
4. Drivers with more than `back_threshold` places, or sent to the back, start behind all others, in
   qualifying order (b)(iv) and A-02.
5. Drivers without a qualifying classification but allowed to race come after them (b)(v).
6. Pit-lane starters leave the grid and start from the pit lane, in grid order (B5.3, B5.6.1); they are
   listed last, with `pit_lane_start = True` and no grid position.
"""
from __future__ import annotations

from dataclasses import dataclass

from f1sim.errors import ConfigError


@dataclass(frozen=True)
class GridSlot:
    driver_id: str
    position: int | None      # None for a pit-lane start
    pit_lane_start: bool


def computed_grid(qualifying_order: list[str], penalties: dict[str, int], *, back_threshold: int,
                  back_of_grid: set[str] = frozenset(), pit_lane: set[str] = frozenset(),
                  unclassified: list[str] = ()) -> list[GridSlot]:
    qpos = {d: i + 1 for i, d in enumerate(qualifying_order)}
    to_back = [d for d in qualifying_order if penalties.get(d, 0) > back_threshold or d in back_of_grid]
    small = [d for d in qualifying_order if 0 < penalties.get(d, 0) <= back_threshold and d not in back_of_grid]
    clean = [d for d in qualifying_order if d not in to_back and d not in small]
    slots: dict[int, str] = {}
    for d in sorted(small, key=lambda d: (qpos[d] + penalties[d], qpos[d])):
        p = qpos[d] + penalties[d]
        while p in slots:
            p += 1
        slots[p] = d
    p = 1
    for d in clean:
        while p in slots:
            p += 1
        slots[p] = d
    order = [slots[k] for k in sorted(slots)] + to_back + [d for d in unclassified if d not in qpos]
    on_grid = [d for d in order if d not in pit_lane]
    out = [GridSlot(d, i + 1, False) for i, d in enumerate(on_grid)]
    out += [GridSlot(d, None, True) for d in order if d in pit_lane]
    return out


def start_order(rows, qualifying: dict | None = None) -> list[str]:
    """Driver ids in starting order from one grid's rows (`grids` or `user_grid`): the slots, then the pit-lane starters in
    qualifying order, then by car number (D-038), or in the order you gave them."""
    pit = rows["pit_lane_start"].fillna(False).astype(bool) | rows["position"].isna()
    slots = rows[~pit].sort_values("position")
    if slots["position"].duplicated().any():
        raise ConfigError("two cars share a grid position: " + ", ".join(slots.loc[slots["position"].duplicated(keep=False), "driver_id"]))
    behind = rows[pit].copy()
    behind["_q"] = [float((qualifying or {}).get(d, float("nan"))) for d in behind["driver_id"]]
    keys = ["_q", "car_number"] if "car_number" in behind else ["position"]
    return list(slots["driver_id"]) + list(behind.sort_values(keys, na_position="last")["driver_id"])


def moved(order: tuple[str, ...], moves: dict[str, int]) -> tuple[str, ...]:
    """`order` with some cars moved to given slots (1 = pole); the others keep their order in the slots left."""
    if len(set(moves.values())) < len(moves):
        raise ConfigError("two cars are moved to the same grid position")
    for car, slot in moves.items():
        if car not in order or not 1 <= slot <= len(order):
            raise ConfigError(f"cannot put {car} in slot {slot}: the grid has {len(order)} cars")
    at, rest = {slot: car for car, slot in moves.items()}, iter([c for c in order if c not in moves])
    return tuple(at[k] if k in at else next(rest) for k in range(1, len(order) + 1))
