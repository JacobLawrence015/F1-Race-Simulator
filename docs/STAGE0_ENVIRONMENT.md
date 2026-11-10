# Environment report (Stage 0)

Written 2026-11-10.

> **Stage 0b update (2026-11-10):** the NOT RUN items below were run on the Windows machine. Results are in `LOG.md`, session 2: `python` is 3.14.7, `py` and uv find 3.15.2, and the five core packages install on 3.15.2 from binary wheels. Decision D-018.

## What could and could not be inspected

- **Your computer.** The project folder `C:\Users\jacob\PycharmProjects\F1RaceSimulator` is linked to this session for reading and writing files. This session has no way to run a command on your computer. I read the files in the folder. I did not run `python --version`, `git`, `uv` or any test there.
- **My workspace.** I can run code in a separate Linux machine: x86-64, 2 cores, Python 3.13.18. Its shell has no internet access and it cannot install packages. Web pages and APIs were read through a separate fetch tool.

Everything below that depends on running something on your computer is marked **NOT RUN**. `probes/probe_env.py` fills those gaps in under a minute.

## Where the brief's environment table and the folder disagree

| Brief, Section 2.1 | What the folder shows | Consequence |
|---|---|---|
| Python 3.15.2 | The project's `.venv` was created by uv 0.12.5 on **CPython 3.14**. `pyproject.toml` and `uv.lock` say `requires-python = ">=3.14"` | Which interpreter `python` starts in your PowerShell is not established. NOT RUN |
| Existing code: none | Five Python files, 393 lines, last edited 11–13 October 2026 | Reviewed below. One decision for you |
| IDE: VS Code | A `.idea` folder (PyCharm) inside `PycharmProjects` | None |
| Can you run code and tests yourself? Yes | Only in my Linux workspace, on Python 3.13, without `pyarrow` or `fastf1` | The working protocol needs a decision (`STAGE_PLAN.md`) |
| Internet access: yes | Web search and page fetch: yes. From code I run: no | Live APIs were probed through the fetch tool; my scripts have not talked to them |
| Project folder and git: yes | `.git` exists, branch `master`. I cannot run git | You make the commits; commands at the end |

## Python 3.15.2 and Windows wheels

Python 3.15.0 was released on 9 October 2026 and 3.15.2, an expedited security release, on 25 October 2026. The brief's version exists and is current.

Checked on PyPI on 2026-11-10. "Wheel" means a file tagged `cp315-cp315-win_amd64` for the latest release.

| Package | Latest | Released | Requires Python | Windows x64 wheel for 3.15 |
|---|---|---|---|---|
| numpy | 2.5.4 | 10 Oct 2026 | ≥ 3.12 | Yes |
| pandas | 3.1.1 | 4 Nov 2026 | ≥ 3.11 | Yes |
| pyarrow | 26.0.1 | 3 Nov 2026 | ≥ 3.11 | Yes |
| scipy | 1.18.1 | 21 Aug 2026 | ≥ 3.12 | Yes |
| matplotlib | 3.11.2 | 11 Sep 2026 | ≥ 3.11 | Yes |
| fastf1 | 3.9.2 | 2 Nov 2026 | ≥ 3.10 | Pure Python, installs anywhere. Its classifiers list 3.10 to 3.14 only |
| rapidfuzz (FastF1 dependency) | 3.14.6 | 30 Aug 2026 | ≥ 3.11 | Yes |
| contourpy, kiwisolver, pillow (matplotlib dependencies) | 1.4.0, 1.5.1, 13.0.0 | Aug–Oct 2026 | – | Yes, all three |
| numba (only if profiling ever justifies it) | 0.68.1 | 27 Oct 2026 | ≥ 3.10 | Yes |

**Conclusion.** All six packages named in the brief publish Windows wheels for Python 3.15, so there is no wheel reason to move off 3.15.2. Two caveats: FastF1 does not yet declare 3.15 support, and I did not check every indirect dependency. The real test is an install on your machine (NOT RUN):

```powershell
cd C:\Users\jacob\PycharmProjects\F1RaceSimulator
uv run --no-project --python 3.15 --with numpy --with pandas --with pyarrow --with scipy --with matplotlib probes\probe_env.py
```

That builds a temporary environment and leaves the existing `.venv` alone. If uv rejects a flag, this does the same with plain Python:

```powershell
py -3.15 -m venv .venv315
.venv315\Scripts\python.exe -m pip install numpy pandas pyarrow scipy matplotlib
.venv315\Scripts\python.exe probes\probe_env.py
```

**One constraint from my side.** My workspace is fixed at Python 3.13. If I am to run any tests myself, the code must also run on 3.13. Decision D-005 therefore sets `requires-python = ">=3.13"`, with 3.15 as the version you run. Nothing in the design needs a 3.14-only or 3.15-only feature.

## My workspace

| Present | Version |
|---|---|
| Python | 3.13.18 |
| numpy | 2.5.3 |
| pandas | 3.0.5 |
| scipy | 1.18.1 |
| matplotlib | 3.11.2 |
| openpyxl | 3.1.5 |
| PyYAML | 6.0.3 |
| requests | 2.34.2 |
| pytest | 9.1.1 |

Missing and not installable: `pyarrow`, `fastf1`, `numba`.

What I therefore cannot verify myself: anything that writes or reads Parquet, anything that uses FastF1, any real download, and anything specific to Windows (the `spawn` start method on Windows, PowerShell commands, Windows paths and console encoding). Results can also differ in the last decimal place between Linux and Windows, which matters for the stored-hash regression test (`TESTING.md`).

## Hardware

The brief lists an Intel Core 5 210H, 16 GB RAM and an RTX 5050. Not verified; the design does not use the GPU.

As a sizing check, a throwaway loop in my workspace (22 cars, 60 laps, one stop, logistic overtaking, synthetic numbers) took **about 1 ms per race** in a single process (0.8 to 1.1 ms over eight runs), so about 1 s per 1,000 races. The real engine will do far more per lap, but this shows that a simple "one race at a time" design is fast enough to start with. Run times on your laptop will be measured from Stage 1.

## Review of the existing code

| File | Lines | What it is | Runs? |
|---|---|---|---|
| `main.py` | 159 | A small complete simulator: lap time = pace + uniform noise; cars processed front to back; a car that catches another is held 0.1 s behind or passes with a logistic probability; seeded `random.Random`; checks that grid and driver list match | Yes. In my workspace it printed 22 finishing positions, and the same seed gave the same result twice |
| `Race_simulator.py` | 55 | An earlier version of the same loop as a flat script | No. Line 4 is an unfinished `from` statement: `SyntaxError` |
| `drivers.py` | 132 | 22 drivers with hand-entered `pace` (97.2 to 100.6 s), `consistency` and `tyre management` (0.1 for everyone, never used) | Data only |
| `race_setup.py` | 23 | A hand-typed starting grid of 22 | Data only |
| `tracks.py` | 24 | Overtaking parameters for 22 circuits: `threshold`, `steepness` (4 everywhere), `maximum_chance` | Data only |
| `pyproject.toml`, `uv.lock` | – | Project `f1racesimulator` 0.1.0, no dependencies | – |

**What carries over.**

1. `tracks.py` is exactly what the brief's Section 10.2 anticipates: prior per-circuit overtaking parameters supplied by you. They will be imported as `assumed` priors and replaced by calibrated values when the data allow. Their meaning: the chance per lap of completing a pass is `maximum_chance / (1 + exp(−steepness × (advantage − threshold)))`, where `advantage` is how many seconds faster the attacker's lap is. Two gaps: there is no entry for Sepang (round 16), and the names need mapping to circuit identifiers.
2. The model shape, a logistic curve with a ceiling, is kept as the starting form for the overtaking model.
3. The habits in `main.py` (a seed, a fail-early check on the field, never mutating the caller's grid) reappear in the Stage 1 engine.

**What cannot carry over.**

- The `pace` and `consistency` numbers are hand-entered ratings. The brief rules out arbitrary ratings and unlabelled invented data, so they can only ever appear as clearly labelled synthetic demo input.
- The driver list and grid are typed in. The brief requires both to be loaded from data, and the list is already out of date for some races (Haas ran Rafael Câmara at São Paulo).
- The structure (module-level settings, one file, the standard `random` module) does not meet the determinism, storage or provenance requirements.

**Proposal, awaiting your approval (P-003).** Leave these files untouched for now. At the start of Stage 1, move the five `.py` files into `legacy/`, copy the `tracks.py` values into a priors file with provenance `user_supplied` and status `assumed`, and replace `pyproject.toml`. I have not changed, moved or deleted any existing file.

## Committing Stage 0

I wrote new files only, under `docs/` and `probes/`. To record them (NOT RUN):

```powershell
cd C:\Users\jacob\PycharmProjects\F1RaceSimulator
git status
git add docs probes
git commit -m "Stage 0: discovery and design documents, probe scripts"
```

## Sources

- Python 3.15.2 release page: https://www.python.org/downloads/release/python-3152/
- What's new in Python 3.15 (release date): https://docs.python.org/id/3/whatsnew/3.15.html
- PyPI file lists: https://pypi.org/project/numpy/#files · https://pypi.org/project/pandas/#files · https://pypi.org/project/pyarrow/#files · https://pypi.org/project/scipy/#files · https://pypi.org/project/matplotlib/#files · https://pypi.org/project/fastf1/ · https://pypi.org/project/rapidfuzz/#files · https://pypi.org/project/contourpy/#files · https://pypi.org/project/kiwisolver/#files · https://pypi.org/project/pillow/#files · https://pypi.org/project/numba/#files
