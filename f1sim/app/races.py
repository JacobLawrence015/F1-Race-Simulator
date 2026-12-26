"""The races the page can ask about (DECISIONS.md D-070).

Every completed race is prepared once: its inputs, exactly as `f1sim simulate --event ID` builds them, and the forecast
from the real starting grid. The files stay in `<data dir>/cache/app` and are made again when anything behind them changes.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator

import numpy as np

import f1sim
from f1sim.app.pool import Runs, Simulator
from f1sim.cli.grid_commands import _qualifying
from f1sim.config.layers import load_defaults
from f1sim.data.asof import DataView
from f1sim.data.normalise import Built, Reader
from f1sim.data.raw_cache import RawCache
from f1sim.data.snapshot import Snapshot
from f1sim.errors import MissingDataError
from f1sim.estimation.models import CURRENT_MODEL, ModelBuilder, opened_races
from f1sim.experiments.experiment import platform_record
from f1sim.experiments.runner import RunSpec
from f1sim.models.params import ResolvedParameterSet, canonical_json, sha256_text
from f1sim.models.template import RaceTemplate

SEED = 1          # one seed for every question: a question always has the same answer, and `simulate --seed 1` gives it too
RACES = 1000      # simulated races behind a full answer


@dataclass(frozen=True)
class Race:
    page: dict[str, Any]            # what the page shows before any question: names, and the starters in their real order
    template: RaceTemplate
    params: ResolvedParameterSet
    normal: Runs                    # the forecast from the real starting grid

    def to_dict(self) -> dict[str, Any]:
        places = [[None if p != p else int(p) for p in row] for row in self.normal.position.tolist()]
        return {"page": self.page, "template": self.template.to_dict(), "params": self.params.to_dict(),
                "normal": {"position": places, "points": self.normal.points.tolist()}}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Race:
        normal = Runs(*(np.array(d["normal"][k], dtype=float) for k in ("position", "points")))      # null becomes NaN
        return cls(d["page"], RaceTemplate.from_dict(d["template"]), ResolvedParameterSet.from_dict(d["params"]), normal)


def app_folder(data_dir: Path) -> Path:
    return Path(data_dir) / "cache" / "app"


def _key(snapshot_id: str, warning: str | None) -> str:
    """Changes with anything that can change a prepared race: the data, the model, the code and the numerical packages.
    `warning` says whether the 2023-2025 history is there: the model reads it from the raw files, not from the snapshot."""
    package = Path(f1sim.__file__).parent
    code = [p for part in ("config", "data", "engine", "estimation", "experiments", "models") for p in (package / part).rglob("*")
            if p.suffix in (".py", ".yaml")] + [package / "app" / "pool.py", package / "app" / "races.py"]
    digest = hashlib.sha256()
    for path in sorted(code):
        digest.update(path.relative_to(package).as_posix().encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n"))      # git may change line ends
    return sha256_text(canonical_json({"snapshot": snapshot_id, "history": warning, "model": CURRENT_MODEL, "seed": SEED,
                                       "races": RACES, "code": digest.hexdigest(), "platform": platform_record()}))


def _load(path: Path, key: str) -> Race | None:
    """The prepared race, or None if it is missing, unreadable or out of date."""
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return Race.from_dict(stored) if stored.get("key") == key else None


def _save(path: Path, key: str, race: Race) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps({"key": key, **race.to_dict()}, ensure_ascii=False), encoding="utf-8")
    partial.replace(path)               # a file with its final name is always complete


def _names(builder: ModelBuilder) -> tuple[dict[str, str], dict[str, str]]:
    """Family names by driver id and team names by team id: for the page only, no model sees them."""
    view = DataView(builder.snapshot, builder.scoring_at)
    listed = Reader(RawCache(view.raw_root), Built()).jolpica(f"{builder.snapshot.manifest['season']}/drivers.json")
    drivers = {d["driverId"]: d["familyName"] for page in (listed[0] if listed else ()) for d in page["DriverTable"]["Drivers"]}
    rows = view.table("entries").dropna(subset=["openf1_team_name"])
    teams = {t: re.sub(r" (Racing|F1 Team)$", "", name) for t, name in zip(rows["team_id"], rows["openf1_team_name"])}
    return drivers, teams


def _page(builder: ModelBuilder, template: RaceTemplate, drivers: dict[str, str], teams: dict[str, str]) -> dict[str, Any]:
    event = builder.events.set_index("event_id").loc[template.event_id]
    qualifying = _qualifying(builder.view_at(template.event_id), template.event_id)
    pre = builder.prerace(template.event_id)
    pit_lane = {d for d, there in zip(pre.driver_ids, pre.pit_lane_start) if there}         # they stand behind the grid
    by_car = {e.car_id: e for e in template.entries}
    return {
        "race": template.event_id, "round": int(event["round"]),
        **{k: str(event[k]) for k in ("name", "circuit_name", "locality", "country")},
        "starters": [{"driver": e.driver_id, "code": e.driver_code, "name": drivers.get(e.driver_id, e.driver_id.split("_")[-1].capitalize()),
                      "team": e.team_id, "team_name": teams.get(e.team_id, e.team_id), "qualifying": qualifying.get(e.driver_id),
                      "pit_lane": e.driver_id in pit_lane}
                     for e in (by_car[c] for c in template.grid)],
    }


def _prepared(builder: ModelBuilder, events: list[str], sim: Simulator) -> Iterator[Race]:
    """Each race with its normal forecast. The workers simulate one race while the next is being built."""
    drivers, teams = _names(builder)
    waiting: deque = deque()
    for event_id in events:
        inputs = builder.build(CURRENT_MODEL, event_id)
        template, params = inputs.template, inputs.layers.resolve()
        waiting.append((_page(builder, template, drivers, teams), template, params, sim.start(RunSpec(template, params, SEED, RACES), 0, RACES)))
        if len(waiting) > 1:
            *race, jobs = waiting.popleft()
            yield Race(*race, sim.finish(jobs))
    for *race, jobs in waiting:
        yield Race(*race, sim.finish(jobs))


def prepare(snapshot: Snapshot, folder: Path, sim: Simulator, *, workers: int = 1, say: Callable[[str], None] = print,
            only: tuple[str, ...] | None = None) -> dict[str, Race]:
    """Every completed race of the snapshot (or `only` some) by event id, in calendar order. Those without an up-to-date
    file in `folder` are prepared and stored, one by one, so an interrupted preparation goes on where it stopped."""
    builder = ModelBuilder(snapshot, load_defaults()[0], master_seed=SEED, workers=workers, reveal=opened_races(snapshot))
    if builder.warning():
        say(f"warning: {builder.warning()}")
    key = _key(snapshot.snapshot_id, builder.warning())
    events = sorted((e for e in (*builder.candidates, *builder.reveal) if only is None or e in only), key=builder.round_of.__getitem__)
    if not events:
        raise MissingDataError(f"snapshot {snapshot.snapshot_id} has no completed race to ask about")
    races = {e: _load(folder / f"{e}.json", key) for e in events}
    todo = [e for e in events if races[e] is None]
    if todo:
        say(f"Preparing {len(todo)} race(s): only needed once, and again when the data or the model change.")
        builder.prefetch(todo[-1], workers)
        for k, race in enumerate(_prepared(builder, todo, sim), start=1):
            _save(folder / f"{race.template.event_id}.json", key, race)
            races[race.template.event_id] = race
            say(f"  {k:>2} of {len(todo)}  {race.page['name']}")
    return races
