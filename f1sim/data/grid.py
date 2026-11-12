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
