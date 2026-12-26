"""`f1sim app`: the what-if page, on this computer (DECISIONS.md D-070)."""
from __future__ import annotations

import argparse


def cmd_app(args: argparse.Namespace) -> int:
    from f1sim.app.answers import Answers
    from f1sim.app.pool import Simulator
    from f1sim.app.races import RACES, app_folder, prepare
    from f1sim.app.server import Server
    from f1sim.cli.data_commands import _data_dir
    from f1sim.cli.main import _positive_int, auto_workers
    from f1sim.data.snapshot import latest_snapshot

    workers = auto_workers(RACES) if args.workers == "auto" else _positive_int(args.workers, "--workers")
    data_dir = _data_dir(args)
    snapshot = latest_snapshot(data_dir, args.season)
    try:
        with Server(args.port) as server, Simulator(workers) as sim:        # the port first: finding it taken should not cost the wait
            races = prepare(snapshot, app_folder(data_dir), sim, workers=workers, say=lambda line: print(line, flush=True))
            server.answers = Answers(races, sim)
            race = next(iter(races.values())).page
            print(f"Ready at {server.url}, for this computer only. Ctrl+C stops it.\n"
                  f"The page itself comes next. Until then, this address answers one question in raw numbers:\n"
                  f"  {server.url}/api/answer?race={race['race']}&driver={race['starters'][0]['driver']}&place=10", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


def add_commands(sub) -> None:
    p = sub.add_parser("app", help="the what-if page in your browser: what if a driver had started somewhere else?")
    p.add_argument("--port", type=int, default=8026, help="port on this computer (default 8026)")
    p.add_argument("--workers", default="auto", help="worker processes, or auto; results never depend on it")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_app)
