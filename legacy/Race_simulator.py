import random
from drivers import drivers
from race_setup import starting_grid
from

overtake_chance = 0.1
laps = 60
race_order = starting_grid.copy()
race_times = {driver: slot * 0.2 for slot, driver in enumerate(starting_grid)}

for lap in range(laps):

    lap_times = {}

    for driver, data in drivers.items():
        pace = data["pace"]
        consistency = data["consistency"]
        variation = random.uniform(-consistency, consistency)
        lap_time = pace + variation
        lap_times[driver] = lap_time

    for position, driver in enumerate(race_order):

        if position == 0:
            race_times[driver] += lap_times[driver]

        else:
            driver_ahead = race_order[position - 1]
            if position != 1:
                driver_2_ahead = race_order[position - 2]
            natural_lap_time = lap_times[driver]
            temp_race_time = race_times[driver] + natural_lap_time
            gap = temp_race_time - race_times[driver_ahead]
            if gap > 0.1:
                race_times[driver] = temp_race_time
            elif gap > 0:
                race_times[driver] = race_times[driver_ahead] + 0.1
            else:
                if random.uniform(0, 1) < overtake_chance:
                    if position == 1:
                        race_times[driver] = temp_race_time
                        race_order[position - 1], race_order[position] = race_order[position], race_order[position - 1]
                    elif temp_race_time > race_times[driver_2_ahead] + 0.1:
                        race_times[driver] = temp_race_time
                        race_order[position - 1], race_order[position] = race_order[position], race_order[position - 1]
                    elif race_times[driver_ahead] > race_times[driver_2_ahead] + 0.1:
                        race_times[driver] = race_times[driver_2_ahead] + 0.1
                        race_order[position - 1], race_order[position] = race_order[position], race_order[position - 1]
                    else:
                        race_times[driver] = race_times[driver_ahead] + 0.1
                else:
                    race_times[driver] = race_times[driver_ahead] + 0.1


for position, driver in enumerate(race_order, start=1):
    print(f"P{position}: {driver} - {race_times[driver]:.2f}s")