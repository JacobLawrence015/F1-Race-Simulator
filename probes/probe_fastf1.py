"""Stage 0 FastF1 probe (throwaway, not production code). OPTIONAL.

STATUS: NOT RUN by the assistant. FastF1 could not be installed in the assistant's workspace,
so this file has only been syntax-checked. Treat any error it raises as information, not as
a fault on your machine.

Why it exists: since FastF1 v3.9.0 (24 Oct 2026) most FastF1 features need an F1TV Access
subscription, because Formula 1 put its data API behind a sign-in. This script shows what
FastF1 gives you with and without signing in.

PowerShell, from the project folder (FastF1 must be installed: `uv pip install fastf1`):

    python probes/probe_fastf1.py                 # version + 2026 schedule only (no sign-in expected)
    python probes/probe_fastf1.py --load          # also load the 2026 Sao Paulo race timing data
    python probes/probe_fastf1.py --load --telemetry

If it asks for F1TV credentials and you have no subscription, press Ctrl+C. That prompt is
itself the answer to "does this need F1TV?".
"""
from __future__ import annotations

import argparse
import sys


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def attempt(label: str, func) -> object | None:
    """Run one probe step; report a failure instead of stopping."""
    try:
        return func()
    except BaseException as exc:  # BaseException so Ctrl+C at a sign-in prompt is reported too
        print(f"{label}: FAILED -> {type(exc).__name__}: {exc}")
        return None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Stage 0 probe of FastF1")
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--round", type=int, default=20, dest="round_no", help="20 = 2026 Sao Paulo GP")
    parser.add_argument("--session", default="R", help="R, Q, S, SQ, FP1, FP2, FP3")
    parser.add_argument("--load", action="store_true", help="load timing data (may ask for F1TV sign-in)")
    parser.add_argument("--telemetry", action="store_true", help="with --load: also load car telemetry (large)")
    args = parser.parse_args()

    try:
        import fastf1
    except Exception as exc:
        print("fastf1 is not installed:", type(exc).__name__, exc)
        print("Install it with:  uv pip install fastf1    (or: python -m pip install fastf1)")
        return 1

    section("Version")
    print("fastf1", getattr(fastf1, "__version__", "?"), "| python", sys.version.split()[0])

    section(f"{args.year} event schedule")
    schedule = attempt("schedule", lambda: fastf1.get_event_schedule(args.year))
    if schedule is not None:
        wanted = ["RoundNumber", "EventName", "Location", "EventFormat", "EventDate"]
        columns = [c for c in wanted if c in schedule.columns]
        print("rows:", len(schedule), "| columns:", list(schedule.columns))
        print(schedule[columns].to_string(index=False))

    if not args.load:
        print("\nSchedule only. Run again with --load to test timing data (this is where F1TV sign-in may be required).")
        return 0

    section(f"Loading {args.year} round {args.round_no} session {args.session}")
    session = attempt("get_session", lambda: fastf1.get_session(args.year, args.round_no, args.session))
    if session is None:
        return 2
    loaded = attempt(
        "session.load",
        lambda: (session.load(laps=True, telemetry=args.telemetry, weather=True, messages=True), True)[1],
    )
    if not loaded:
        print("Timing data did not load. If the message mentions authentication, FastF1 needs F1TV for this.")
        return 2

    section("Laps")
    laps = attempt("laps", lambda: session.laps)
    if laps is not None:
        print("rows:", len(laps))
        print("columns:", list(laps.columns))
        for column in ("LapTime", "Sector1Time", "Sector2Time", "Sector3Time", "Compound", "TyreLife",
                       "FreshTyre", "Stint", "SpeedI1", "SpeedI2", "SpeedFL", "SpeedST", "TrackStatus"):
            if column in laps.columns:
                print(f"  {column:<12} missing: {int(laps[column].isna().sum())}")
        if "Compound" in laps.columns:
            print("  compounds:", laps["Compound"].value_counts(dropna=False).to_dict())

    section("Results, weather, race control, track status")
    for label, getter in (
        ("results", lambda: session.results),
        ("weather_data", lambda: session.weather_data),
        ("race_control_messages", lambda: session.race_control_messages),
        ("track_status", lambda: session.track_status),
    ):
        frame = attempt(label, getter)
        if frame is not None:
            print(f"{label}: rows={len(frame)} columns={list(frame.columns)}")
    messages = attempt("messages", lambda: session.race_control_messages)
    if messages is not None and "Message" in messages.columns:
        key = messages["Message"].astype(str)
        hits = key[key.str.contains("OVERTAKE|LOW GRIP|NORMAL GRIP|STRAIGHT MODE|SAFETY CAR|RED FLAG", regex=True)]
        print("messages about Overtake / grip / Straight Mode / SC / red flag:")
        for text in hits.unique()[:30]:
            print("   ", text)

    section("Circuit information (corner positions)")
    info = attempt("get_circuit_info", lambda: session.get_circuit_info())
    if info is not None:
        corners = getattr(info, "corners", None)
        if corners is not None:
            print("corners:", len(corners), "| columns:", list(corners.columns))
            print(corners.head(3).to_string(index=False))

    if args.telemetry:
        section("Car telemetry for car 16")
        car = attempt("car_data", lambda: session.car_data["16"])
        if car is not None:
            print("rows:", len(car), "| columns:", list(car.columns))
            if "DRS" in car.columns:
                print("distinct DRS values:", car["DRS"].value_counts(dropna=False).to_dict())
            energy_like = [c for c in car.columns if any(k in c.lower() for k in ("ers", "energy", "soc", "batt", "aero", "overtake"))]
            print("columns that look like energy / battery / aero state:", energy_like or "none")

    print("\nDone. Paste everything above back into the chat.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
