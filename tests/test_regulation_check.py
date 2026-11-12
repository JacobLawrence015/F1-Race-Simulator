"""Regulation files against the FIA text (Stage 2d, D-034). Unit tests on invented text; one integration
test on the cached 2026 issues (skipped, with the reason, when they are absent)."""
from __future__ import annotations

from pathlib import Path

import pytest

from f1sim.config.regulation_check import cached_issue_texts, check, clean, compare, points_column

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

TABLE = ("Position Points Col. 1 Col. 2 Col. 3 Col. 4 ≥ 2L ≥25% ≥50% ≥75% 1st 6 13 19 25 2nd 4 10 14 18 3rd 3 8 12 15 "
         "4th 2 6 10 12 5th 1 5 8 10 6th 4 6 8 7th 3 4 6 8th 2 3 4 9th 1 2 2 10th 1 1 A2.2.2 Points awarded for a Sprint")


def test_points_table_rows_are_right_aligned():
    assert points_column(4)(TABLE) == "25, 18, 15, 12, 10, 8, 6, 4, 2, 1"
    assert points_column(3)(TABLE) == "19, 14, 12, 10, 8, 6, 4, 3, 2, 1"
    assert points_column(2)(TABLE) == "13, 10, 8, 6, 5, 4, 3, 2, 1"
    assert points_column(1)(TABLE) == "6, 4, 3, 2, 1"


@pytest.mark.parametrize("found, expected, factor, status", [
    ("8.5", 8.5, 1.0, "match"),
    ("305", 305000.0, 1000.0, "match"),           # the file holds metres, the text kilometres
    ("two", 7200.0, 3600.0, "match"),             # "two hours"
    ("5 4", 4, 1.0, "tracked change"),            # 5 struck, 4 inserted
    ("87", 7, 1.0, "tracked change"),             # run together
    ("87", 8, 1.0, "MISMATCH"),
    ("6", 7, 1.0, "MISMATCH"),
    (None, 7, 1.0, "not found"),
    ("15 | 15", 15, 1.0, "match"),
    ("15 | 16", 15, 1.0, "MISMATCH"),
])
def test_compare(found, expected, factor, status):
    assert compare(found, expected, factor) == status


def test_clean_drops_next_years_appendix_and_fixes_ligatures():
    text = ("CONTENTS APPENDIX B5: APPROVED CHANGES TO SECTION B FOR SUBSEQUENT YEARS 95\n"
            "B6.3.6 at least two (2) di‘erent speciﬁcations ... exceed a distance of 305km\n"
            "APPENDIX B5: APPROVED CHANGES TO SECTION B FOR SUBSEQUENT YEARS exceed a distance of 290km")
    out = clean(text)
    assert "305km" in out and "290km" not in out          # cut at the last heading, not the contents entry
    assert "different specifications" in out


needs_regs = pytest.mark.skipif(not (RAW / "fia").is_dir(),
                                reason="no cached FIA regulation issues (run `uv run f1sim data freeze --source fia`)")


@needs_regs
@pytest.mark.integration
def test_regulation_files_agree_with_every_2026_issue():
    rows = check(cached_issue_texts(RAW, 2026), 2026)
    assert {(r.section, r.issue) for r in rows} >= {("A", 2), ("A", 3), ("B", 5), ("B", 9), ("C", 16), ("C", 21)}
    bad = [(r.rule, r.section, r.issue, r.found) for r in rows if r.status in ("MISMATCH", "not found")]
    assert bad == []
    by = {(r.rule, r.issue): r for r in rows}
    assert by[("EN-07", 16)].status == "match" and by[("EN-07", 17)].status == "tracked change"
    assert by[("EN-07", 21)].found == "7"
    assert by[("EN-08", 19)].status == "match" and by[("EN-08", 19)].found == "5"
    assert by[("EN-08", 20)].status == "tracked change" and by[("EN-08", 20)].found == "5 4"
