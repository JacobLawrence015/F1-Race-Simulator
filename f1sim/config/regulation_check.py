"""Check the regulation files against the text of every FIA issue in force this season (Stage 2d).

For each rule in `regulations/<season>/*.yaml` that has a reader below, the value is read from each
issue's text and compared with the version the file says was in force on that issue's date:

- `match`: the text gives the file's value;
- `tracked change`: the text runs an old and a new number together (Word tracked changes, e.g.
  "5 4MJ" or "87MJ") and the new one is the file's value; consistent, but worth a look by eye;
- `not found`: the reader found no such sentence in that issue;
- `MISMATCH`: the text gives a different value.

Text after "APPROVED CHANGES TO SECTION ... FOR SUBSEQUENT YEARS" is ignored: those appendices hold
next year's rules (Section B Issue 09 already says 290 km for 2027).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Callable
import unicodedata

from f1sim.config.regulations_loader import TO_SI, load_regulations, load_rules

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def clean(text: str) -> str:
    """One line, single spaces, 'dry -weather' -> 'dry-weather', and next year's appendix removed."""
    # The heading also appears in the table of contents at the front: cut at its LAST occurrence.
    heads = list(re.finditer(r"APPROVED CHANGES TO SECTION [A-F] FOR SUBSEQUENT YEARS", text))
    if heads:
        text = text[:heads[-1].start()]
    text = unicodedata.normalize("NFKC", text)             # ligatures: "speciﬁcations" -> "specifications"
    text = re.sub(r"(?<=[a-z])‘(?=[a-z])", "ff", text)     # some issues' font maps "ff" to ‘ ("di‘erent")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"(\w) -(\w)", r"\1-\2", text)


def _rx(pattern: str) -> Callable[[str], str | None]:
    compiled = re.compile(pattern, re.I)

    def find(text: str) -> str | None:
        values = sorted({m.group(1).strip() for m in compiled.finditer(text)})
        return None if not values else " | ".join(values)
    return find


def points_column(column: int) -> Callable[[str], str | None]:
    """Column 1-4 of the A2.2.1 table. Rows are right-aligned: a row with k values fills the last k columns."""
    def find(text: str) -> str | None:
        m = re.search(r"Col\. 1 Col\. 2 Col\. 3 Col\. 4(.*?)A2\.2\.2", text)
        if not m:
            return None
        rows: list[list[str]] = []
        for token in m.group(1).split():
            if re.fullmatch(r"\d+(?:st|nd|rd|th)", token):
                rows.append([])                   # "1st", "2nd", ... opens a row
            elif re.fullmatch(r"\d+", token) and rows:
                rows[-1].append(token)
        out = []
        for nums in rows:
            if not 1 <= len(nums) <= 4:
                return None
            cols = [None] * (4 - len(nums)) + nums
            if cols[column - 1] is not None:
                out.append(cols[column - 1])
        return ", ".join(out) if out else None
    return find


# rule id -> (section, reader). Rules without a reader are reported as "no reader".
READERS: dict[str, tuple[str, Callable[[str], str | None]]] = {
    "PTS-01": ("A", points_column(4)),
    "PTS-02": ("A", points_column(1)),
    "PTS-03": ("A", points_column(2)),
    "PTS-04": ("A", points_column(3)),
    "PTS-05": ("A", _rx(r"no points will be awarded unless a minimum of (\w+) complete and consecutive laps have been completed by the leader")),
    "RACE-01": ("B", _rx(r"exceed a distance of ([\d. ]+?) ?km, with the exception of the two following circumstances")),
    "RACE-02": ("B", _rx(r"Race in Monaco shall be equal to the least number of complete laps which exceed a distance of ([\d. ]+?) ?km")),
    "RACE-03": ("B", _rx(r"Should (\w+) hours elapse from the start signal before the scheduled Race distance")),
    "RACE-04": ("B", _rx(r"up to a maximum total Race duration of (\w+) \(\d\) hours")),
    "RACE-08": ("B", _rx(r"Cars having covered less than ([\d ]+?)% of the number of laps covered by the winner")),
    "GRID-04": ("B", _rx(r"accrued more than ([\d ]+?) cumulative unserved grid position penalties")),
    "TYR-05": ("B", _rx(r"each driver must use at least (\w+) \(\d\) different specifications of dry-weather tyres during the Race")),
    "EN-05": ("C", _rx(r"state of charge of the ES may not exceed ([\d. ]+?) ?MJ")),
    "EN-06": ("C", _rx(r"must not exceed a limit of ([\d. ]+?) ?MJ in each lap")),
    "EN-07": ("C", _rx(r"This limit may be reduced to ([\d. ]+?) ?MJ at Competitions")),
    "EN-08": ("C", _rx(r"further reduced to no less than ([\d. ]+?) ?MJ for Sprint Qualifying")),
    "EN-09": ("C", _rx(r"Up to ([\d. ]+?) ?MJ of additional energy may be harvested")),
}
# Values read for the report only (not yet in the regulation files): REGULATIONS.md section 7, item 1.
EXTRA: dict[str, tuple[str, Callable[[str], str | None]]] = {
    "C5.12.6 (-250kW floor present?)": ("C", _rx(r"(-\s?250 ?kW)")),
}


def _numbers(found: str) -> list[float]:
    words = [WORDS.get(w.lower()) for w in re.findall(r"[A-Za-z]+", found)]
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", found)]
    return nums or [float(w) for w in words if w is not None]


def compare(found: str | None, expected: object, factor: float = 1.0) -> str:
    """`factor` converts the file's SI value back to the published units (e.g. 305000 m -> 305 km)."""
    if found is None:
        return "not found"
    if isinstance(expected, tuple):
        got = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", found)]
        return "match" if got == [float(x) for x in expected] else "MISMATCH"
    target = round(float(expected) / factor, 9)
    nums = _numbers(found)
    if "|" in found:
        return "MISMATCH" if any(_numbers(part) != [target] and not _tracked(part, target) for part in found.split("|")) else "match"
    if nums == [target]:
        return "match"
    if _tracked(found, target):
        return "tracked change"
    return "MISMATCH"


def _tracked(found: str, target: float) -> bool:
    nums = re.findall(r"\d+(?:\.\d+)?", found)
    if len(nums) == 2 and float(nums[1]) == target:
        return True                                          # "5 4": 5 struck, 4 inserted
    if len(nums) == 1 and "." not in nums[0] and len(nums[0]) == 2 and target.is_integer() and nums[0].endswith(str(int(target))):
        return True                                          # "87": 8 struck, 7 inserted, run together
    return False


def cached_issue_texts(raw_root, season: int) -> dict[tuple[str, int, date], str]:
    """Texts of the season's Section A, B and C issues from the raw cache (`f1sim data freeze --source fia`)."""
    from f1sim.data.raw_cache import RawCache
    from f1sim.data.sources import fia, jolpica
    from f1sim.errors import MissingDataError
    import json

    cache = RawCache(raw_root)
    archive = cache.latest("fia", fia.REGULATIONS_URL)
    calendar = cache.latest("jolpica", jolpica.calendar_url(season))
    if archive is None or calendar is None:
        raise MissingDataError("no cached FIA regulation archive or calendar; run `f1sim data freeze`")
    first_race = min(jolpica.race_start(r) for r in jolpica.races(json.loads(cache.read_entry(calendar).decode())))
    issues = fia.issues_for_season(fia.regulation_issues(cache.read_entry(archive).decode("utf-8", "replace"), season), first_race)
    texts = {}
    for r in issues:
        text = fia.cached_pdf_text(cache, "fia", r.url)
        if text is None:
            raise MissingDataError(f"Section {r.section} Issue {r.issue:02d} is not cached; run `f1sim data freeze --source fia`")
        texts[(r.section, r.issue, r.date.date())] = text
    return texts


@dataclass(frozen=True)
class CheckRow:
    rule: str
    section: str
    issue: int
    issue_date: date
    found: str | None
    in_file: object
    status: str


def check(texts: dict[tuple[str, int, date], str], season: int) -> list[CheckRow]:
    """`texts`: (section, issue, issue date) -> extracted text."""
    rows = []
    units = {rid: rule["units"] for rid, (_, rule) in load_rules(season).items()}
    for (section, issue, day), raw in sorted(texts.items()):
        text = clean(raw)
        regs = load_regulations(season, max(day, date(season, 2, 27)))
        for rule_id, (sec, reader) in {**READERS, **EXTRA}.items():
            if sec != section:
                continue
            found = reader(text)
            if rule_id in READERS:
                name = next((n for n, p in regs.params.items() if p.source.endswith(f"#{rule_id}")), None)
                expected = regs.params[name].value if name else None
                factor = TO_SI.get(units.get(rule_id, ""), (None, 1.0))[1]
                status = compare(found, expected, factor) if name else "no rule in the files"
            else:
                expected, status = None, "report only"
            rows.append(CheckRow(rule_id, section, issue, day, found, expected, status))
    return rows
