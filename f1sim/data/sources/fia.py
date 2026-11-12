"""FIA event documents (https://www.fia.com/documents): official starting grids, grid penalties, circuit maps.

The FIA publishes no API. Each event has a documents page listing every document with its title,
number, PDF link and publication time; the pages and PDFs are cached like any other raw response.
fia.com's robots.txt asks for 10 s between requests (`MIN_INTERVAL_S`).

Publication times are printed as "dd.mm.yy HH:MM CET". They are Paris local time (CET or CEST), D-031:
the 2026 Miami Final Starting Grid reads "03.05.26 18:00 CET", which is 16:00 UTC in May, one hour
before the 17:00 UTC start as B2.5.4 requires; read as UTC+1 it would fall after the formation lap.
"""
from __future__ import annotations

import html
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from f1sim.errors import ValidationError

SOURCE = "fia"
SITE = "https://www.fia.com"
CHAMPIONSHIP = "/documents/championships/fia-formula-one-world-championship-14"
SEASON_PAGES = {2026: "season-2026-2072"}
MIN_INTERVAL_S = 10.5
PARIS = ZoneInfo("Europe/Paris")
# FIA event names that differ from both OpenF1's meeting name and Jolpica's race name.
ALIASES = {"barcelona grand prix": "Barcelona-Catalunya Grand Prix", "bahrain grand prix in malaysia": "Bahrain Grand Prix"}


@dataclass(frozen=True)
class Document:
    number: int | None
    title: str
    url: str                 # absolute PDF URL
    published: datetime      # UTC

    @property
    def kind(self) -> str | None:
        t = self.title.lower()
        if "final sprint starting grid" in t:
            return "final_sprint_grid"
        if "final starting grid" in t:
            return "final_grid"
        if "circuit map" in t:
            return "circuit_map"
        if "pirelli preview" in t:
            return "pirelli_preview"       # compound nominations (Stage 2d)
        return None


def index_url() -> str:
    return SITE + CHAMPIONSHIP


def event_page_url(season: int, fia_name: str) -> str:
    return f"{SITE}{CHAMPIONSHIP}/season/{SEASON_PAGES[season]}/event/{quote(fia_name)}"


def event_names(index_html: str) -> list[str]:
    """Event names offered by the documents page's selector (all seasons)."""
    found = re.findall(r'<option[^>]*value="[^"]*/event/[^"]*"[^>]*>([^<]*)</option>', index_html)
    return sorted({html.unescape(n).strip() for n in found})


def _norm(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", plain).strip()


def candidate_names(names: list[str], *labels: str) -> list[str]:
    """FIA names that match any label (OpenF1 meeting name, Jolpica race name), best first."""
    by_norm = {_norm(n): n for n in names}
    out = []
    for label in labels:
        for key in (_norm(label), _norm(ALIASES.get(_norm(label), ""))):
            if key and key in by_norm and by_norm[key] not in out:
                out.append(by_norm[key])
    return out


def parse_published(text: str) -> datetime:
    """'03.05.26 18:00' in Paris local time -> UTC."""
    local = datetime.strptime(text.strip(), "%d.%m.%y %H:%M").replace(tzinfo=PARIS)
    return local.astimezone(ZoneInfo("UTC"))


_LINK = re.compile(r'<a href="(/system/files/decision-document/[^"]+\.pdf)"(.*?)</a>', re.S)
# fia.com uses two templates: the title sits in a "field-item" div, or directly in the "title" div.
_TITLE = (re.compile(r'class="field-item even">\s*([^<]+?)\s*</div>'), re.compile(r'class="title">\s*([^<]+?)\s*</div>'))
_WHEN = re.compile(r'date-display-single">\s*([^<]+?)\s*</span>')


def parse_event_page(page_html: str, season: int) -> list[Document]:
    """The season's documents listed on an event page (other seasons' files are ignored).

    Raises ValidationError if a document link of the season has no readable title or date, so that a
    change in the page's layout is noticed instead of silently giving no documents (brief rule 11)."""
    docs, unread = [], []
    for path, block in _LINK.findall(page_html):
        if not path.rsplit("/", 1)[-1].startswith(f"{season}_"):
            continue
        title = next((m.group(1) for rx in _TITLE if (m := rx.search(block))), None)
        when = _WHEN.search(block)
        if title is None or when is None:
            unread.append(path)
            continue
        title = html.unescape(title).strip()
        m = re.match(r"Doc\s+(\d+)", title, re.I)
        docs.append(Document(int(m.group(1)) if m else None, title, SITE + path, parse_published(when.group(1))))
    if unread:
        raise ValidationError(f"FIA event page: {len(unread)} document link(s) without a readable title or date "
                              f"(the page layout may have changed); first: {unread[0]}", unread)
    return docs


REGULATIONS_URL = SITE + "/regulation/category/110"     # the FIA archive of every issue
_REG_FILE = re.compile(r"fia_(\d{4})_f1_regulations_-_section_([a-f])_.*?iss_?0*(\d+)_?-_?(\d{4}-\d{2}-\d{2})", re.I)


@dataclass(frozen=True)
class RegulationIssue:
    section: str          # "A" ... "F"
    issue: int
    date: datetime        # issue date (midnight UTC)
    url: str


def regulation_issues(page_html: str, season: int) -> list[RegulationIssue]:
    """Every issue of the season's F1 regulations linked from the FIA archive page."""
    out = {}
    for href in set(re.findall(r'href="([^"]+\.pdf)"', page_html)):
        m = _REG_FILE.search(href.rsplit("/", 1)[-1])
        if m and int(m.group(1)) == season:
            url = href if href.startswith("http") else SITE + href
            key = (m.group(2).upper(), int(m.group(3)))
            out[key] = RegulationIssue(key[0], key[1], datetime.fromisoformat(m.group(4)).replace(tzinfo=ZoneInfo("UTC")), url)
    return sorted(out.values(), key=lambda r: (r.section, r.issue))


def issues_for_season(issues: list[RegulationIssue], first_race: datetime, sections: str = "ABC") -> list[RegulationIssue]:
    """The issues in force at the first race, and every later one, for the given sections."""
    chosen = []
    for s in sections:
        mine = [r for r in issues if r.section == s]
        before = [r for r in mine if r.date <= first_race]
        cutoff = max(r.date for r in before) if before else min(r.date for r in mine)
        chosen += [r for r in mine if r.date >= cutoff]
    return chosen


def cached_pdf_text(cache, source: str, url: str) -> str | None:
    """Text of a PDF in the raw cache, kept in `<data dir>/cache/pdf_text/<sha256 of the PDF>.txt`.
    Extraction is slow (about 0.6 s a document, more for a regulation issue); the text is a pure
    function of the raw bytes, so it can never go stale (D-033)."""
    import hashlib

    if not cache.has(source, url):
        return None
    body, _ = cache.read(source, url)
    path = cache.root.parent / "cache" / "pdf_text" / f"{hashlib.sha256(body).hexdigest()}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    text = pdf_text(body)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return text


def pdf_text(body: bytes) -> str:
    from pypdf import PdfReader

    try:
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(body)).pages)
    except Exception as exc:  # a damaged or unexpected file is reported, never guessed around
        raise ValidationError(f"cannot read PDF: {type(exc).__name__}: {exc}") from None


@dataclass(frozen=True)
class GridRow:
    position: int
    car_number: int
    penalised: bool          # marked with * on the document


@dataclass(frozen=True)
class GridPenalty:
    car_numbers: tuple[int, ...]
    places: int | None       # grid places, if the note gives a number
    back_of_grid: bool
    pit_lane: bool
    text: str


_GRID_ROW = re.compile(r"^(\d{1,2})\s+(\d{1,2})\s+(.+)$")
_CARS = re.compile(r"^Cars?\s+([\d\s,&and]+?)\s+-\s+(.*)$", re.I)


def parse_starting_grid(text: str) -> tuple[list[GridRow], list[GridPenalty], list[str]]:
    """Rows, penalty notes, and note lines that could not be read (reported as issues)."""
    body, _, notes = text.partition("PENALTIES")
    rows = []
    lines = [line.strip() for line in body.splitlines()]
    for line in lines:                       # layout 1: "1 63 George RUSSELL * Team 1:42.526" on one line
        m = _GRID_ROW.match(line)
        if m and int(m.group(1)) <= 30:
            rows.append(GridRow(int(m.group(1)), int(m.group(2)), "*" in m.group(3)))
    if not rows:                             # layout 2: position, car number, name, team, time on separate lines
        for i in range(len(lines) - 2):
            a, b, name = lines[i], lines[i + 1], lines[i + 2]
            if re.fullmatch(r"\d{1,2}", a) and re.fullmatch(r"\d{1,2}", b) and int(a) <= 30 and re.search(r"[A-Z]{2,}", name):
                rows.append(GridRow(int(a), int(b), "*" in name))
    rows.sort(key=lambda r: r.position)
    if len({r.position for r in rows}) != len(rows) or len({r.car_number for r in rows}) != len(rows):
        raise ValidationError(f"starting grid: repeated positions or car numbers in {len(rows)} rows read")
    penalties, unread = [], []
    for line in notes.splitlines():
        line = line.strip()
        if not line or line.startswith("The F1") or line.startswith("Formula 1 company") or "reproduced" in line:
            continue
        m = _CARS.match(line)
        if not m:
            if re.match(r"^Cars?\s+\d", line, re.I):
                unread.append(line)
            continue
        cars = tuple(int(n) for n in re.findall(r"\d+", m.group(1)))
        rest = m.group(2)
        places = re.search(r"(\d+)\s+place", rest, re.I)
        penalties.append(GridPenalty(cars, int(places.group(1)) if places else None,
                                     bool(re.search(r"back of the grid", rest, re.I)),
                                     bool(re.search(r"pit lane", rest, re.I)), line))
        if places is None and not penalties[-1].back_of_grid and not penalties[-1].pit_lane:
            unread.append(line)
    return rows, penalties, unread


def parse_pirelli_preview(text: str) -> tuple[str, str, str]:
    """(hard, medium, soft) from an FIA 'Pirelli Preview' (Pirelli's tyre prescription for the event).

    The document names the three nominated compounds (each appears in more than one table) but not their
    roles. Roles follow Pirelli's convention: the hardest nominated compound is the Hard, the middle one
    the Medium, the softest the Soft (D-035). The three need not be adjacent (Pirelli has nominated, for
    example, C1, C3, C4)."""
    found = sorted({int(n) for n in re.findall(r"\bC([1-6])\b", text)})
    if len(found) != 3:
        raise ValidationError(f"Pirelli preview: expected three nominated compounds, found {['C%d' % n for n in found]}")
    hard, medium, soft = (f"C{n}" for n in found)
    return hard, medium, soft


@dataclass(frozen=True)
class CircuitData:
    lap_length_m: float
    sector_m: tuple[float, float, float] | None


def parse_circuit_map(text: str) -> CircuitData:
    m = re.search(r"CIRCUIT\s+CENTRELINE\s+LENGTH\s*-\s*([\d.]+)\s*km", text, re.I)
    if not m:
        raise ValidationError("circuit map: no 'CIRCUIT CENTRELINE LENGTH'")
    length = float(m.group(1)) * 1000
    labels = [int(x) for x in re.findall(r"SECTOR\s+([123])\b", text)]
    values = [float(x) * 1000 for x in re.findall(r"^\s*-\s*([\d.]+)\s*km\s*$", text, re.M)]
    sectors = None
    if sorted(labels[:3]) == [1, 2, 3] and len(values) >= 3:
        by_label = dict(zip(labels[:3], values[:3]))
        candidate = (by_label[1], by_label[2], by_label[3])
        if abs(sum(candidate) - length) <= 5.0:     # the three sectors must add up to the lap (within 5 m)
            sectors = candidate
    return CircuitData(length, sectors)
