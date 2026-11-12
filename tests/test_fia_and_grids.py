"""FIA documents and starting grids (Stage 2c; brief 7.4). Invented inputs only, except where marked:
the São Paulo acceptance test reads the local raw cache (skipped, with the reason, when it is absent)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from f1sim.data.asof import DataView
from f1sim.data.freeze import run_freeze
from f1sim.data.grid import computed_grid
from f1sim.data.raw_cache import Response
from f1sim.data.sources import fia
from f1sim.data.snapshot import build_snapshot
from tests.test_data_freeze import FakeServer, NOW

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
UTC = timezone.utc

GRID_TEXT = """2026 TEST GRAND PRIX
Document 59
Title Final Starting Grid
1 1 Ann ONE Team A 1:27.470
3 30 Cat THREE Team C 1:28.321
2 12 Bob TWO * Team B 1:28.095
4 27 Dan FOUR Team D
* PENALTIES
Car 12 - 5 place grid penalty - Additional power unit element has been used - Stewards' document no. 15
Cars 3 & 11 - 30 place grid penalties - Additional power unit elements have been used - Stewards' document nos. 33 & 39
Car 44 - Required to start from the pit lane - Stewards' document no. 40
Car 7 - something the parser does not know
The F1 FORMULA 1 logo ... trade marks
"""

MAP_TEXT = """CIRCUIT DATA
SECTOR 3
SECTOR 2
SECTOR 1
-  1.873km
-  1.396km
-  1.092km
CIRCUIT CENTRELINE LENGTH -  4.361km
"""


def test_grid_document_rows_and_penalty_notes():
    rows, pens, unread = fia.parse_starting_grid(GRID_TEXT)
    assert [(r.position, r.car_number, r.penalised) for r in rows] == [(1, 1, False), (2, 12, True), (3, 30, False), (4, 27, False)]
    assert [(p.car_numbers, p.places, p.pit_lane) for p in pens] == [((12,), 5, False), ((3, 11), 30, False), ((44,), None, True), ((7,), None, False)]
    assert unread == ["Car 7 - something the parser does not know"]


def test_circuit_map_length_and_sectors():
    data = fia.parse_circuit_map(MAP_TEXT)
    assert data.lap_length_m == 4361.0 and data.sector_m == (1092.0, 1396.0, 1873.0)
    bad = fia.parse_circuit_map(MAP_TEXT.replace("1.873km", "1.999km"))
    assert bad.sector_m is None          # sectors that do not add up to the lap are not used


def test_published_times_are_paris_local_time():
    assert fia.parse_published("03.05.26 18:00") == datetime(2026, 5, 3, 16, 0, tzinfo=UTC)    # summer: UTC+2
    assert fia.parse_published("08.11.26 17:00") == datetime(2026, 11, 8, 16, 0, tzinfo=UTC)   # winter: UTC+1


def test_computed_grid_rules():
    q = ["A", "B", "C", "D", "E", "F"]
    slots = computed_grid(q, {"B": 2, "E": 30}, back_threshold=15, pit_lane={"F"}, unclassified=["G"])
    assert [(s.driver_id, s.position, s.pit_lane_start) for s in slots] == [
        ("A", 1, False), ("C", 2, False), ("D", 3, False), ("B", 4, False),   # B: 2 + 2 places
        ("E", 5, False), ("G", 6, False), ("F", None, True)]                 # E to the back; F from the pit lane
    # Two penalised drivers on the same slot: the better qualifier keeps it (A-03).
    slots = computed_grid(["A", "B", "C", "D"], {"A": 2, "B": 1}, back_threshold=15)
    assert [s.driver_id for s in slots] == ["C", "D", "A", "B"]


def test_computed_grid_reproduces_sao_paulo_from_stage0():
    quali = "NOR RUS ANT LEC LAW HUL HAD BEA ALO ALB HAM PIA CAM LIN SAI VER COL GAS STR BOT PER BOR".split()
    pens = {"RUS": 5, "LEC": 10, "LIN": 10, "BOR": 10, "VER": 30, "PER": 30, "HAM": 75}
    official = "NOR ANT LAW HUL HAD BEA RUS ALO ALB PIA CAM SAI COL LEC GAS STR BOT LIN BOR HAM VER PER".split()
    assert [s.driver_id for s in computed_grid(quali, pens, back_threshold=15)] == official


EVENT_HTML = """<a href="/system/files/decision-document/2026_alpha_grand_prix_-_final_starting_grid.pdf" download>
<div class="field-item even">Doc 59 - Final Starting Grid</div> <span class="date-display-single">08.11.26 17:00</span> CET</a>
<a href="/system/files/decision-document/2026_alpha_grand_prix_-_circuit_map.pdf" download>
<div class="field-item even">Doc 5 - Competition Notes - Circuit Map</div> <span class="date-display-single">05.11.26 10:00</span> CET</a>
<a href="/system/files/decision-document/2025_alpha_grand_prix_-_final_starting_grid.pdf" download>
<div class="field-item even">Doc 61 - Final Starting Grid</div> <span class="date-display-single">09.11.25 17:00</span> CET</a>"""
INDEX_HTML = '<select><option value="/documents/x/event/Alpha%20Grand%20Prix">Alpha Grand Prix</option></select>'
ARCHIVE_HTML = "".join(f'<a href="/system/files/documents/fia_2026_f1_regulations_-_section_{s}_x_-_iss_{i:02d}_-_{d}.pdf">x</a>'
                       for s, i, d in (("a", 1, "2025-12-10"), ("a", 2, "2026-02-27"), ("b", 5, "2026-02-27"),
                                       ("c", 16, "2026-02-27"), ("d", 5, "2026-02-27")))


F_MEETINGS = [{"meeting_key": 2, "meeting_name": "Alpha Grand Prix", "date_start": "2026-09-29T10:00:00+00:00",
               "date_end": "2026-10-01T15:00:00+00:00", "is_cancelled": False, "circuit_key": 9}]
F_SESSIONS = [{"session_key": 203, "meeting_key": 2, "session_type": "Race", "session_name": "Race",
               "date_start": "2026-10-01T13:00:00+00:00", "date_end": "2026-10-01T15:00:00+00:00", "is_cancelled": False}]
F_CALENDAR = {"MRData": {"total": "1", "RaceTable": {"Races": [
    {"season": "2026", "round": "1", "raceName": "Alpha Grand Prix", "date": "2026-10-01", "time": "13:00:00Z",
     "Circuit": {"circuitId": "alpha"}}]}}}


class FiaServer(FakeServer):
    def transport(self, url, headers, timeout):
        import json
        from f1sim.data.sources import jolpica, openf1
        fixed = {openf1.calendar_urls(2026)[0]: F_MEETINGS, openf1.calendar_urls(2026)[1]: F_SESSIONS,
                 jolpica.calendar_url(2026): F_CALENDAR}
        if url in fixed:
            self.calls.append(url)
            return Response(200, {}, json.dumps(fixed[url]).encode())
        if url.startswith(fia.SITE):
            self.calls.append(url)
            if url == fia.index_url():
                return Response(200, {}, INDEX_HTML.encode())
            if url == fia.REGULATIONS_URL:
                return Response(200, {}, ARCHIVE_HTML.encode())
            if url == fia.event_page_url(2026, "Alpha Grand Prix"):
                return Response(200, {}, EVENT_HTML.encode())
            if url.endswith(".pdf"):
                return Response(200, {"Content-Type": "application/pdf"}, b"%PDF-1.7 placeholder")
            return Response(404, {}, b"not found")
        return super().transport(url, headers, timeout)


def test_fia_documents_are_frozen_after_the_calendars(tmp_path):
    server = FiaServer()
    report = run_freeze(tmp_path, 2026, transport_factory=lambda: server.transport, intervals={s: 0.0 for s in ("openf1", "jolpica", "fia")},
                        sleep=lambda s: None, progress=lambda line: None, now=NOW)
    f = report.sources["fia"]
    assert not f.failures and f.planned_requests == 5          # grid and map (the 2025 file is ignored) + 3 issues
    pdfs = [u for u in server.calls if "decision-document" in u]
    assert sorted(pdfs) == sorted([fia.SITE + "/system/files/decision-document/2026_alpha_grand_prix_-_final_starting_grid.pdf",
                                   fia.SITE + "/system/files/decision-document/2026_alpha_grand_prix_-_circuit_map.pdf"])
    regs = sorted(u.rsplit("section_", 1)[1][:1] + u.split("iss_")[1][:2] for u in server.calls if "regulations" in u and u.endswith(".pdf"))
    assert regs == ["a02", "b05", "c16"]   # the issue in force at the first race for A, B, C; A01 too early, D not used
    calls = len(server.calls)
    again = run_freeze(tmp_path, 2026, transport_factory=lambda: server.transport, intervals={s: 0.0 for s in ("openf1", "jolpica", "fia")},
                       sleep=lambda s: None, progress=lambda line: None, now=NOW, sources=("fia",))
    assert again.sources["fia"].downloaded == 0 and len(server.calls) == calls   # pages fresh, PDFs cached: no request
    offline = run_freeze(tmp_path, 2026, offline=True, transport_factory=lambda: None, sources=("fia",),
                         progress=lambda line: None, now=NOW)
    assert offline.complete


needs_raw = pytest.mark.skipif(not (RAW / "freeze").is_dir() or not (RAW / "fia").is_dir(),
                               reason="no local raw cache with FIA documents (run `uv run f1sim data freeze`)")


@needs_raw
@pytest.mark.integration
def test_real_sao_paulo_computed_grid_matches_the_fia_grid(tmp_path):
    """Acceptance test from STAGE_PLAN.md: all 22 positions of the 2026 São Paulo grid."""
    snap = build_snapshot(tmp_path, 2026, raw_root=RAW)
    view = DataView(snap, datetime(2026, 11, 8, 17, 0, tzinfo=UTC))       # the race start: the grid is public
    grids = view.table("grids", event_id="2026-20-interlagos")
    official = grids[(grids["grid_kind"] == "official") & (grids["session_code"] == "R")].set_index("driver_id")["position"]
    computed = grids[(grids["grid_kind"] == "computed") & (grids["session_code"] == "R")].set_index("driver_id")["position"]
    assert len(official) == 22 and len(computed) == 22
    assert (official.sort_index() == computed.sort_index()).all()
    assert official["norris"] == 1 and official["hamilton"] == 20
    pens = view.table("penalties", event_id="2026-20-interlagos")
    assert dict(zip(pens["driver_id"], pens["grid_places"])) == {
        "russell": 5, "max_verstappen": 30, "perez": 30, "leclerc": 10, "hamilton": 75, "arvid_lindblad": 10, "bortoleto": 10}
    circuit = view.table("circuits", event_id="2026-20-interlagos").iloc[0]
    assert 4000 < circuit["lap_length_m"] < 4500
    event = view.table("events", event_id="2026-20-interlagos").iloc[0]
    assert event["lap_length_m"] == circuit["lap_length_m"] and event["scheduled_laps"] == 71   # 305 km rule
    early = DataView(snap, datetime(2026, 11, 8, 15, 0, tzinfo=UTC))      # before the final grid was published
    assert not len(early.table("grids", event_id="2026-20-interlagos").query("grid_kind == 'official'"))


def test_pirelli_preview_gives_the_three_nominated_compounds():
    text = "Grand Prix of Test  C4 C3 C5 Maximum heating times ... C5 C3 C4 tread"
    assert fia.parse_pirelli_preview(text) == ("C3", "C4", "C5")
    assert fia.parse_pirelli_preview("C1 C3 C4 C4 C1") == ("C1", "C3", "C4")    # a step need not be adjacent
    with pytest.raises(Exception, match="expected three"):
        fia.parse_pirelli_preview("only C3 and C4")


@needs_raw
@pytest.mark.integration
def test_real_nominations_agree_with_pirelli_and_reach_the_stints(tmp_path):
    """Nominations read from the FIA Pirelli Previews, against Pirelli's own release of 15 December 2025."""
    snap = build_snapshot(tmp_path, 2026, raw_root=RAW)
    view = DataView(snap, datetime(2026, 11, 11, tzinfo=UTC))
    n = view.table("compound_nominations").set_index("event_id")
    for event, expected in (("2026-01-albert_park", ("C3", "C4", "C5")), ("2026-02-shanghai", ("C2", "C3", "C4")),
                            ("2026-03-suzuka", ("C1", "C2", "C3"))):
        assert tuple(n.loc[event, ["hard", "medium", "soft"]]) == expected
    assert len(n) == 20
    suzuka = n.loc["2026-03-suzuka"]
    assert suzuka["available_from"] < pd.Timestamp("2026-03-27T02:30:00Z")     # from the first version, before FP1
    stints = view.table("stints", session_id="2026-20-interlagos:R")
    assert set(stints.loc[stints["compound_role"] == "SOFT", "compound"]) == {"C5"}
