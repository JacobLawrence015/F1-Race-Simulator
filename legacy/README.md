# Legacy code (not part of the simulator)

These five scripts were in the project folder before Stage 0. They were moved here unchanged at the start of Stage 1 under proposal P-003 (approved 2026-11-10). They are kept for reference only and are not imported, packaged or tested.

| File | What it is |
|---|---|
| `main.py` | A small earlier simulator (pace + uniform noise, logistic passing) |
| `Race_simulator.py` | An earlier flat version; does not run (`SyntaxError` at line 4) |
| `drivers.py` | Hand-entered driver ratings. Not used as data (brief rule 2) |
| `race_setup.py` | A hand-typed starting grid. Not used as data |
| `tracks.py` | Per-circuit overtaking parameters supplied by the user. Copied into `f1sim/config/priors/overtaking_user_supplied.yaml` with origin `user_supplied` and status `assumed` |

The old `pyproject.toml` (project `f1racesimulator` 0.1.0, `requires-python = ">=3.14"`, no dependencies) and its `uv.lock` were replaced by the new project files.
