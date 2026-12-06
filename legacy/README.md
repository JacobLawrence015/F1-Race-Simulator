# Legacy version

My first F1 race simulator, written before the rebuild in November 2026. It is kept here to show where the project started. The new simulator does not use this code. The initial code and logic was written by me. The code has then been cleaned up by Claude Opus.

## How it works

- Each driver has a base pace and a consistency rating.
- Each lap, every driver's lap time is their pace plus a random variation.
- Cars are processed from the front. A car that catches the one ahead is either held up behind it or passes it.
- The chance of passing follows a logistic curve of how much faster the attacking car is. Each circuit has its own threshold, steepness and maximum chance, so passing is much harder at Monaco than at Monza.

## Files

| File | What it is |
| --- | --- |
| `main.py` | The simulator |
| `drivers.py` | Driver pace and consistency ratings |
| `race_setup.py` | The starting grid |
| `tracks.py` | Overtaking parameters for each circuit |
| `Race_simulator.py` | An earlier version, kept for history. It does not run |

## Run it

From inside this folder:

```
python main.py
```
