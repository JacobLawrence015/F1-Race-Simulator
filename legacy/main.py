"""F1 race simulator.

Model: every driver has a natural lap time (pace plus random variation). Each lap,
cars are processed front to back. A car that would catch the one in front is either
held up behind it or, with a probability that depends on how much faster it is and
on the track, passes it.

race_times holds ELAPSED time, so a smaller number means further ahead.
"""
import math
import random
from drivers import drivers
from race_setup import starting_grid
from tracks import track_parameters

# --- Configuration ---------------------------------------------------------
LAPS = 60
TRACK = "Monaco"   # any key of track_parameters
MIN_GAP = 0.1           # seconds a car sits behind the one it can't get past
GRID_GAP = 0.2          # seconds between grid slots at the start


# --- Setup -----------------------------------------------------------------
def validate_field(drivers, grid):
    """Fail early, with a clear message, if the grid and driver data don't match."""
    if sorted(grid) != sorted(drivers):
        raise ValueError(
            "starting_grid and drivers must contain exactly the same drivers, each once"
        )


def get_track(track):
    """Look up a track's overtaking parameters by name."""
    if track not in track_parameters:
        raise ValueError(
            f"Unknown track {track!r}. Choose from: {', '.join(track_parameters)}"
        )
    return track_parameters[track]


def initial_race_times(grid):
    """Elapsed time at the start: each grid slot starts GRID_GAP behind the one in front."""
    return {driver: slot * GRID_GAP for slot, driver in enumerate(grid)}


# --- One lap ---------------------------------------------------------------
def generate_lap_times(drivers, rng):
    """Natural lap time for every driver this lap: pace plus a random swing."""
    lap_times = {}
    for driver, data in drivers.items():
        variation = rng.uniform(-data["consistency"], data["consistency"])
        lap_times[driver] = data["pace"] + variation
    return lap_times


def overtake_chance(pace_advantage, track):
    """Chance per lap of completing a pass, from how much faster the attacker is.

    A logistic curve: it reaches half of maximum_chance at `threshold` seconds of
    advantage, rises at a rate set by `steepness`, and never exceeds maximum_chance.
    """
    advantage = max(pace_advantage, 0.0)    # guard against tiny negative rounding
    x = track["steepness"] * (advantage - track["threshold"])
    return track["maximum_chance"] / (1 + math.exp(-x))


def resolve_car(free_time, ahead_time, two_up_time, pace_advantage, track, rng):
    """Decide what happens to one car this lap. Pure racing logic: no lists, no loops.

    free_time:      the time the car would finish on if the road were clear
    ahead_time:     the car directly ahead's finish time (already updated this lap)
    two_up_time:    the finish time of the car two places up (-inf if there isn't one)
    pace_advantage: seconds this car's lap is faster than the car ahead's this lap
    track:          the track's overtaking parameters

    Returns (new_time, passed). passed=True means it swaps places with the car ahead.
    A car is never given a time faster than free_time.
    """
    gap = free_time - ahead_time

    if gap > MIN_GAP:                        # clear road: nothing to interact with
        return free_time, False
    if gap > 0:                              # close behind: held to MIN_GAP
        return ahead_time + MIN_GAP, False

    # Would catch the car ahead this lap: try to pass. Needs the roll to succeed
    # AND room between the car ahead and the one in front of it.
    chance = overtake_chance(pace_advantage, track)
    if rng.uniform(0, 1) < chance and ahead_time > two_up_time + MIN_GAP:
        return max(free_time, two_up_time + MIN_GAP), True   # capped: one pass per lap
    return ahead_time + MIN_GAP, False       # no pass (failed roll, or no room): held up


def run_lap(race_order, race_times, lap_times, track, rng):
    """Update race_times and race_order IN PLACE for one lap, front to back.

    Swaps only touch the current index and the one in front of it, so changing
    race_order while looping over it is safe.
    """
    for position, driver in enumerate(race_order):
        free_time = race_times[driver] + lap_times[driver]

        if position == 0:                    # the leader has nobody to interact with
            race_times[driver] = free_time
            continue

        driver_ahead = race_order[position - 1]
        if position > 1:
            two_up_time = race_times[race_order[position - 2]]
        else:
            two_up_time = float("-inf")      # nobody there, so never a limit

        pace_advantage = lap_times[driver_ahead] - lap_times[driver]
        new_time, passed = resolve_car(
            free_time, race_times[driver_ahead], two_up_time, pace_advantage, track, rng
        )
        race_times[driver] = new_time
        if passed:
            race_order[position - 1], race_order[position] = driver, driver_ahead


# --- Whole race ------------------------------------------------------------
def simulate_race(drivers, grid, track, laps=LAPS, seed=None):
    """Run a whole race at the named track. Returns (finishing_order, race_times).

    Pass a seed to make the race reproducible.
    """
    validate_field(drivers, grid)
    track_params = get_track(track)
    rng = random.Random(seed)
    race_order = grid.copy()                 # never modify the caller's grid
    race_times = initial_race_times(grid)

    for _ in range(laps):
        lap_times = generate_lap_times(drivers, rng)
        run_lap(race_order, race_times, lap_times, track_params, rng)

    return race_order, race_times


# --- Output ----------------------------------------------------------------
def print_results(race_order, race_times):
    for position, driver in enumerate(race_order, start=1):
        print(f"P{position}: {driver} - {race_times[driver]:.2f}s")


if __name__ == "__main__":
    order, times = simulate_race(drivers, starting_grid, TRACK)
    print_results(order, times)










