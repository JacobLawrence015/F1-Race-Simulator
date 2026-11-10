"""Stage 0 data-source probe (throwaway, not production code).

Queries OpenF1 and Jolpica F1 for one completed race weekend and reports what they actually
return: record counts, field names, missing values, a few distinct values, HTTP status, timings
and any rate-limit headers. Raw responses are saved under probes/out/ so nothing has to be
fetched twice.

Standard library only, so it runs on any Python 3.10+ without installing anything.

PowerShell, from the project folder:

    python probes/probe_sources.py                       # 2026 Sao Paulo GP (round 20, meeting 1299)
    python probes/probe_sources.py --meeting-key 1296 --round 17    # Singapore (a sprint weekend)

It is deliberately slow (about 2.5 s between requests) to stay inside the free rate limits.
A full run makes about 30 requests and takes two to three minutes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

USER_AGENT = "f1sim-stage0-probe/0.1 (personal research project; contact via GitHub)"

# Fields whose distinct values are worth seeing in the report.
INTERESTING = {
    "compound", "drs", "category", "flag", "scope", "rainfall", "session_name", "session_type",
    "is_pit_out_lap", "dnf", "dns", "dsq", "is_cancelled", "status", "positionText", "n_gear",
}


class Fetcher:
    """Tiny polite HTTP client: on-disk cache of raw bodies, fixed pause, retry on HTTP 429."""

    def __init__(self, out_dir: Path, pause_s: float, timeout_s: float = 60.0) -> None:
        self.out_dir = out_dir
        self.pause_s = pause_s
        self.timeout_s = timeout_s
        self.log: list[dict] = []
        self._last_request = 0.0
        out_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, url: str) -> Path:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("://", 1)[-1])[:180]
        return self.out_dir / f"{name}.json"

    def get(self, url: str) -> object | None:
        """Return parsed JSON, or None if the request failed (the failure is logged, never hidden)."""
        path = self._cache_path(url)
        if path.exists():
            self.log.append({"url": url, "status": "cached", "bytes": path.stat().st_size})
            return json.loads(path.read_text(encoding="utf-8"))

        for attempt in range(1, 5):
            wait = self.pause_s - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            started = time.monotonic()
            self._last_request = started
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                    body = response.read()
                    status = response.status
                    headers = dict(response.headers.items())
            except urllib.error.HTTPError as exc:
                status, body, headers = exc.code, exc.read(), dict(exc.headers.items())
            except Exception as exc:  # DNS failure, timeout, TLS problem...
                self.log.append({"url": url, "status": f"ERROR {type(exc).__name__}: {exc}", "attempt": attempt})
                return None

            elapsed = round(time.monotonic() - started, 3)
            limits = {k: v for k, v in headers.items() if "ratelimit" in k.lower() or k.lower() == "retry-after"}
            entry = {"url": url, "status": status, "bytes": len(body), "seconds": elapsed, "attempt": attempt}
            if limits:
                entry["rate_limit_headers"] = limits
            self.log.append(entry)

            if status == 429:  # throttled: wait as told (or back off) and try again
                retry_after = headers.get("Retry-After") or headers.get("retry-after")
                delay = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else 15.0 * attempt
                print(f"  429 throttled, waiting {delay:.0f} s ...")
                time.sleep(delay)
                continue
            if status != 200:
                return None
            try:
                parsed = json.loads(body.decode("utf-8"))
            except Exception as exc:
                self.log[-1]["status"] = f"200 but not JSON ({type(exc).__name__})"
                return None
            path.write_bytes(body)
            return parsed
        return None


def summarise(records: object) -> dict:
    """Counts, field names, missing values and a few distinct values for a list of flat records."""
    if not isinstance(records, list):
        return {"type": type(records).__name__, "keys": sorted(records) if isinstance(records, dict) else None}
    summary: dict = {"records": len(records)}
    if not records or not isinstance(records[0], dict):
        return summary
    fields: list[str] = []
    for record in records:
        for key in record:
            if key not in fields:
                fields.append(key)
    summary["fields"] = fields
    missing = {f: sum(1 for r in records if r.get(f) is None) for f in fields}
    summary["missing_counts"] = {f: n for f, n in missing.items() if n}
    absent = {f: sum(1 for r in records if f not in r) for f in fields}
    if any(absent.values()):
        summary["absent_key_counts"] = {f: n for f, n in absent.items() if n}
    distinct = {}
    for f in fields:
        if f in INTERESTING:
            counts = Counter(json.dumps(r.get(f)) for r in records)
            distinct[f] = dict(counts.most_common(12))
    if distinct:
        summary["distinct_values"] = distinct
    mixed = {}
    for f in fields:
        kinds = sorted({type(r.get(f)).__name__ for r in records if r.get(f) is not None})
        if len(kinds) > 1:
            mixed[f] = kinds
    if mixed:
        summary["mixed_types"] = mixed
    return summary


def show(title: str, summary: dict | None) -> None:
    print(f"\n--- {title}")
    if summary is None:
        print("    NO DATA (request failed, see the log at the end)")
        return
    for key, value in summary.items():
        print(f"    {key}: {json.dumps(value, ensure_ascii=False)}")


def q(text: str) -> str:
    """Encode a query string but keep the characters OpenF1 uses as operators' separators."""
    return urllib.parse.quote(text, safe="=&")


def probe_openf1(fetch: Fetcher, base: str, meeting_key: int, report: dict) -> None:
    print("\n================ OpenF1 ================")
    meeting = fetch.get(f"{base}/meetings?meeting_key={meeting_key}")
    show("meetings", summarise(meeting))
    info_url = meeting[0].get("circuit_info_url") if isinstance(meeting, list) and meeting else None

    sessions = fetch.get(f"{base}/sessions?meeting_key={meeting_key}")
    show("sessions", summarise(sessions))
    report["openf1"] = {"meetings": summarise(meeting), "sessions": summarise(sessions)}
    if not isinstance(sessions, list) or not sessions:
        return

    by_name = {s.get("session_name"): s for s in sessions}
    for s in sessions:
        print(f"    {s.get('session_key')}  {str(s.get('session_name')):<18} {s.get('date_start')} -> {s.get('date_end')}")

    race = by_name.get("Race")
    newest = max(sessions, key=lambda s: s.get("date_end") or "")
    try:
        ended = dt.datetime.fromisoformat(newest["date_end"])
        age_h = (dt.datetime.now(dt.timezone.utc) - ended).total_seconds() / 3600
        print(f"\n    newest session ended {age_h:.1f} h ago. If it has data below, the publishing delay was at most that.")
        report["openf1"]["hours_since_newest_session_end"] = round(age_h, 2)
    except Exception:
        pass

    def per_session(session: dict | None, endpoints: list[str]) -> None:
        if not session:
            return
        key, name = session["session_key"], session["session_name"]
        for endpoint in endpoints:
            data = fetch.get(f"{base}/{endpoint}?session_key={key}")
            summary = summarise(data) if data is not None else None
            show(f"{endpoint} [{name}, session_key={key}]", summary)
            report["openf1"][f"{endpoint}:{name}"] = summary

    race_endpoints = ["drivers", "laps", "stints", "pit", "race_control", "weather", "session_result",
                      "overtakes", "position", "intervals"]
    per_session(race, race_endpoints)
    for name in ("Practice 2", "Practice 1", "Sprint", "Qualifying"):
        per_session(by_name.get(name), ["laps", "stints"])

    grid = fetch.get(f"{base}/starting_grid?meeting_key={meeting_key}")
    show("starting_grid [whole meeting]", summarise(grid) if grid is not None else None)
    report["openf1"]["starting_grid"] = summarise(grid) if grid is not None else None

    # Telemetry is huge, so take a two-minute window ten minutes into the race for one car.
    if race:
        try:
            start = dt.datetime.fromisoformat(race["date_start"]) + dt.timedelta(minutes=10)
            end = start + dt.timedelta(minutes=2)
            window = f"date>={start:%Y-%m-%dT%H:%M:%S}&date<{end:%Y-%m-%dT%H:%M:%S}"
            for endpoint in ("car_data", "location"):
                url = f"{base}/{endpoint}?" + q(f"session_key={race['session_key']}&driver_number=16&{window}")
                data = fetch.get(url)
                summary = summarise(data) if data is not None else None
                if isinstance(data, list) and len(data) > 2:
                    stamps = [dt.datetime.fromisoformat(r["date"]) for r in data if r.get("date")]
                    gaps = sorted((b - a).total_seconds() for a, b in zip(stamps, stamps[1:]))
                    summary["median_sample_spacing_s"] = round(gaps[len(gaps) // 2], 3)
                show(f"{endpoint} [Race, car 16, 2-minute window]", summary)
                report["openf1"][f"{endpoint}:window"] = summary
        except Exception as exc:
            print("    telemetry window skipped:", type(exc).__name__, exc)

    if info_url:
        print(f"\n    circuit_info_url = {info_url}")
        circuit = fetch.get(info_url)
        if isinstance(circuit, dict):
            shape = {k: (len(v) if isinstance(v, list) else type(v).__name__) for k, v in circuit.items()}
            show("circuit info (MultiViewer, via OpenF1 circuit_info_url)", {"top_level": shape})
            corners = circuit.get("corners")
            if isinstance(corners, list) and corners:
                print("    first corner:", json.dumps(corners[0], ensure_ascii=False))
            report["circuit_info"] = shape
        else:
            show("circuit info (MultiViewer)", None)


def probe_jolpica(fetch: Fetcher, base: str, year: int, round_no: int, report: dict) -> None:
    print("\n================ Jolpica F1 ================")
    report["jolpica"] = {}

    def table(path: str, *keys: str) -> None:
        data = fetch.get(f"{base}/{path}")
        if not isinstance(data, dict):
            show(path, None)
            report["jolpica"][path] = None
            return
        mr = data.get("MRData", {})
        node: object = mr
        for key in keys:
            if isinstance(node, dict):
                node = node.get(key)
            elif isinstance(node, list) and node:
                node = node[0].get(key) if isinstance(node[0], dict) else None
        summary = {"total": mr.get("total"), "limit": mr.get("limit"), "offset": mr.get("offset")}
        summary.update(summarise(node) if node is not None else {"records": 0})
        show(path, summary)
        report["jolpica"][path] = summary

    table(f"{year}.json", "RaceTable", "Races")
    table(f"{year}/{round_no}/results.json", "RaceTable", "Races", "Results")
    table(f"{year}/{round_no}/qualifying.json", "RaceTable", "Races", "QualifyingResults")
    table(f"{year}/{round_no}/sprint.json", "RaceTable", "Races", "SprintResults")
    table(f"{year}/{round_no}/pitstops.json?limit=100", "RaceTable", "Races", "PitStops")
    table(f"{year}/{round_no}/laps.json?limit=100", "RaceTable", "Races", "Laps")
    table(f"{year}/driverstandings.json", "StandingsTable", "StandingsLists", "DriverStandings")
    table(f"{year}/constructorstandings.json", "StandingsTable", "StandingsLists", "ConstructorStandings")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Stage 0 probe of OpenF1 and Jolpica F1")
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--meeting-key", type=int, default=1299, help="OpenF1 meeting_key (1299 = 2026 Sao Paulo GP)")
    parser.add_argument("--round", type=int, default=20, dest="round_no", help="championship round for Jolpica")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "out")
    parser.add_argument("--pause", type=float, default=2.5, help="seconds between requests")
    parser.add_argument("--openf1-base", default="https://api.openf1.org/v1")
    parser.add_argument("--jolpica-base", default="https://api.jolpi.ca/ergast/f1")
    parser.add_argument("--skip-openf1", action="store_true")
    parser.add_argument("--skip-jolpica", action="store_true")
    args = parser.parse_args()

    fetch = Fetcher(args.out, args.pause)
    report: dict = {"run_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    "year": args.year, "meeting_key": args.meeting_key, "round": args.round_no}
    print(f"Probe run at {report['run_at_utc']}  (raw responses -> {args.out})")

    if not args.skip_openf1:
        probe_openf1(fetch, args.openf1_base.rstrip("/"), args.meeting_key, report)
    if not args.skip_jolpica:
        probe_jolpica(fetch, args.jolpica_base.rstrip("/"), args.year, args.round_no, report)

    print("\n================ Request log ================")
    for entry in fetch.log:
        extra = f"  {entry['rate_limit_headers']}" if "rate_limit_headers" in entry else ""
        print(f"  {str(entry.get('status')):<8} {entry.get('seconds', '-')!s:>7}s {entry.get('bytes', 0):>9} B  {entry['url']}{extra}")
    failures = [e for e in fetch.log if e.get("status") not in (200, "cached")]
    print(f"\n{len(fetch.log)} requests, {len(failures)} not OK.")

    report["request_log"] = fetch.log
    report_path = args.out / "probe_sources_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Summary written to {report_path}")
    print("Paste the text above (or send that JSON file) back into the chat.")
    succeeded = sum(1 for e in fetch.log if e.get("status") in (200, "cached"))
    return 0 if succeeded else 1  # exit code 1 only when nothing at all could be fetched


if __name__ == "__main__":
    raise SystemExit(main())
