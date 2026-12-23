"""Records written as files: CSV, XLSX, JSON, Parquet, the Markdown report and the graphs (brief 14; DECISIONS.md D-060).

What an exported file promises:
- a missing value stays missing: an empty cell in CSV and XLSX, null in JSON. It is never written as 0. (A CSV cannot
  tell empty text from missing text; JSON and Parquet can);
- numbers keep their full precision in CSV, JSON and Parquet; Excel itself keeps 15 significant digits;
- the run's facts come with it: `about.json`, the workbook's first sheet and the top of every JSON file;
- the files of a synthetic run have names that start with `SYNTHETIC-`, since a CSV has no room for a banner.

A folder that already holds something else is refused rather than written into.
"""
from __future__ import annotations

import dataclasses
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from f1sim.demo import BANNER
from f1sim.errors import ConfigError
from f1sim.reporting import style
from f1sim.reporting.stats import DriverStats, Estimate, TeamStats

TABLE_FORMATS = ("csv", "xlsx", "json", "parquet")
FORMATS = (*TABLE_FORMATS, "md", *style.IMAGE_FORMATS)
LARGE = 100_000                                          # rows; CSV, XLSX and JSON hold larger tables only when asked by name
EXCEL_ROWS = 1_048_575                                   # below the heading
ABOUT = "about.json"


@dataclass(frozen=True)
class Package:
    """What there is to export. Tables and graphs are made only when they are written."""
    record: str                                          # the record's id; for one race, with its simulation
    title: str
    synthetic: bool
    header: Sequence[str]                                # the report header's Markdown lines
    tables: Mapping[str, Callable[[], pd.DataFrame]]
    report: Callable[[], str] | None = None
    charts: Mapping[str, Callable[[], Any]] = field(default_factory=dict)       # name -> a function that draws the figure


def with_codes(frame: pd.DataFrame, entries: pd.DataFrame) -> pd.DataFrame:
    """The driver's code beside every car index, so that a table can be read on its own."""
    codes = dict(zip(entries["car_index"].astype(int), entries["driver_code"].astype(str)))
    out = frame.copy()
    for column, name in (("other_car_index", "other_driver_code"), ("car_index", "driver_code")):
        if column in out and name not in out:
            out.insert(out.columns.get_loc(column) + 1, name, out[column].map(lambda i: pd.NA if pd.isna(i) else codes[int(i)]).astype("string"))
    return out


def estimates_frame(items: Sequence[DriverStats | TeamStats]) -> pd.DataFrame:
    """One row per driver or team; each estimate as three columns: the value, `_low` and `_high`."""
    rows = []
    for item in items:
        row: dict[str, Any] = {}
        for f in dataclasses.fields(item):
            v = getattr(item, f.name)
            if isinstance(v, Estimate):
                row |= {f.name: v.value, f"{f.name}_low": v.low, f"{f.name}_high": v.high}
            else:
                row[f.name] = v
        rows.append(row)
    return pd.DataFrame(rows)


def plain(value: Any) -> Any:
    """A cell as plain Python: None when missing. JSON and Excel cannot hold an infinity, so it becomes text."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None if math.isnan(value) else str(value)
    if isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _rows(frame: pd.DataFrame):
    columns = [[plain(v) for v in frame[c].astype(object)] for c in frame.columns]
    return zip(*columns)


def _write_xlsx(path: Path, package: Package, about: Mapping[str, Any], frames: Mapping[str, pd.DataFrame]) -> None:
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book, bold = Workbook(write_only=True), Font(bold=True)

    def cell(sheet, value: Any, *, font: Font | None = None, fill: PatternFill | None = None):
        if font is None and fill is None and not (isinstance(value, str) and value[:1] in "=+-@"):
            return value
        c = WriteOnlyCell(sheet, value=value)
        if isinstance(value, str):
            c.data_type = "s"                            # text stays text: a name that starts with = is not a formula
        if font:
            c.font = font
        if fill:
            c.fill = fill
        return c

    sheet = book.create_sheet("About")
    sheet.column_dimensions["A"].width, sheet.column_dimensions["B"].width = 26, 120
    if package.synthetic:
        yellow = PatternFill("solid", fgColor=style.WARNING.lstrip("#").upper())
        sheet.append([cell(sheet, BANNER, font=bold, fill=yellow)])
    sheet.append([cell(sheet, package.title, font=bold)])
    for fact in style.facts_of(package.header):
        name, _, text = fact.partition(": ")
        sheet.append([cell(sheet, name), cell(sheet, text)])
    sheet.append([])
    sheet.append([cell(sheet, h, font=bold) for h in ("Sheet", "Rows")])
    for name, frame in frames.items():
        sheet.append([name, len(frame)])
    for name, why in about["left_out"].items():
        sheet.append([name, cell(sheet, f"not here: {why}")])
    for name, frame in frames.items():
        sheet = book.create_sheet(name[:31])
        sheet.freeze_panes = "A2"
        for i, c in enumerate(frame.columns, start=1):
            longest = frame[c].head(200).astype("string").str.len().max()
            sheet.column_dimensions[get_column_letter(i)].width = min(48, 3 + max(len(str(c)), 0 if pd.isna(longest) else min(int(longest), 45)))
        if len(frame.columns):
            sheet.auto_filter.ref = f"A1:{get_column_letter(len(frame.columns))}{len(frame) + 1}"
        sheet.append([cell(sheet, str(c), font=bold) for c in frame.columns])
        for row in _rows(frame):
            sheet.append([cell(sheet, v) for v in row])
    book.save(path)


def _write_json(path: Path, package: Package, name: str, frame: pd.DataFrame) -> None:
    head = {"record": package.record, "table": name, "facts": style.facts_of(package.header), **({"banner": BANNER} if package.synthetic else {})}
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ",\n \"columns\": " + json.dumps(list(map(str, frame.columns))) + ",\n \"rows\": [")
        for i, row in enumerate(_rows(frame)):
            f.write(("," if i else "") + "\n  " + json.dumps(row, ensure_ascii=False, allow_nan=False))
        f.write("\n ]\n}\n")


def check_folder(out: Path, record: str) -> None:
    """Only an empty or new folder, or one an export of the same record made."""
    if out.exists() and not out.is_dir():
        raise ConfigError(f"{out} is a file; --out names a folder")
    if not out.exists() or not any(out.iterdir()):
        return
    about = out / ABOUT
    held = json.loads(about.read_text(encoding="utf-8")).get("record") if about.exists() else None
    if held != record:
        raise ConfigError(f"{out} already holds {held or 'other files'}; choose another folder with --out")


def write(package: Package, out: Path, formats: Sequence[str], tables: Sequence[str] | None = None) -> tuple[list[Path], dict[str, str]]:
    """Write the package into `out`. Returns the files, and the tables left out with the reason."""
    formats = tuple(dict.fromkeys(formats))
    unknown = [f for f in formats if f not in FORMATS]
    if unknown or not formats:
        raise ConfigError(f"formats are {', '.join(FORMATS)}, not {', '.join(unknown) or 'nothing'}")
    missing = [t for t in tables or () if t not in package.tables]
    if missing:
        raise ConfigError(f"no table {', '.join(missing)}; there are {', '.join(package.tables)}")
    check_folder(out, package.record)
    prefix = "SYNTHETIC-" if package.synthetic else ""
    wanted = [f for f in formats if f in TABLE_FORMATS]
    frames = {t: package.tables[t]() for t in (tables or package.tables)} if wanted else {}
    small = {t: f for t, f in frames.items() if tables or len(f) <= LARGE}
    left_out = {t: f"{len(f):,} rows; ask for it with --tables {t}, or use Parquet" for t, f in frames.items() if t not in small} if \
        any(f != "parquet" for f in wanted) else {}
    if "xlsx" in wanted and (over := [t for t, f in small.items() if len(f) > EXCEL_ROWS]):
        raise ConfigError(f"an Excel sheet holds {EXCEL_ROWS:,} rows, and {', '.join(over)} has more; use CSV or Parquet, or export one race")
    out.mkdir(parents=True, exist_ok=True)
    about = {"record": package.record, "title": package.title, "synthetic": package.synthetic, **({"banner": BANNER} if package.synthetic else {}),
             "facts": style.facts_of(package.header), "tables": {t: {"rows": len(f), "columns": list(map(str, f.columns))} for t, f in frames.items()},
             "left_out": left_out}
    (out / ABOUT).write_text(json.dumps(about, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")   # first: it marks the folder as this record's
    files = [out / ABOUT]
    for kind in formats:
        if kind == "xlsx":
            path = out / f"{prefix}tables.xlsx"
            _write_xlsx(path, package, about, small)
            files.append(path)
        elif kind in TABLE_FORMATS:
            for name, frame in (frames if kind == "parquet" else small).items():
                path = out / f"{prefix}{name}.{kind}"
                if kind == "csv":
                    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
                elif kind == "json":
                    _write_json(path, package, name, frame)
                else:
                    frame.attrs = {"record": package.record, "facts": style.facts_of(package.header), **({"banner": BANNER} if package.synthetic else {})}
                    frame.to_parquet(path, engine="pyarrow", index=False)
                files.append(path)
        elif kind == "md" and package.report:
            path = out / f"{prefix}report.md"
            path.write_text(package.report(), encoding="utf-8")
            files.append(path)
        elif kind in style.IMAGE_FORMATS:
            for name, draw in package.charts.items():
                files.append(style.save(draw(), out / f"{prefix}{name}.{kind}", f"{package.title}: {name}", package.header))
    return files, left_out
