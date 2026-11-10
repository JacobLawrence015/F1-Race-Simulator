"""Stage 0 micro-benchmark (throwaway, not production code, not the Stage 1 engine). Needs numpy.

    python probes/bench_skeleton_loop.py

Question: is a plain 'one race at a time, NumPy across the 22 cars, Python loop over laps' engine fast
enough for 1,000 simulations, or must the design be vectorised across simulations from day one?
Model here: base pace + linear tyre deg + fuel effect + noise + fixed pit loss + per-pair logistic overtaking.
All numbers are arbitrary placeholders chosen only to exercise the code path (SYNTHETIC, not F1 data)."""
import time, math
import numpy as np

N_CARS, N_LAPS = 22, 60
rng0 = np.random.default_rng(0)
BASE = 90.0 + np.sort(rng0.uniform(0, 2.5, N_CARS))        # s
DEG = rng0.uniform(0.03, 0.08, N_CARS)                      # s/lap of tyre age
PIT_LAP = rng0.integers(18, 40, N_CARS)                     # one stop each
PIT_LOSS, FUEL_EFFECT, MIN_GAP = 22.0, 0.035, 0.2

def one_race(seed_seq):
    rng = np.random.default_rng(seed_seq)
    noise = rng.normal(0.0, 0.25, (N_LAPS, N_CARS))
    u = rng.random((N_LAPS, N_CARS))
    cum = np.arange(N_CARS) * 0.4                           # grid stagger
    age = np.zeros(N_CARS)
    order = np.arange(N_CARS)                               # order[k] = car in position k
    for lap in range(N_LAPS):
        fuel_laps = N_LAPS - lap
        lap_t = BASE + DEG * age + FUEL_EFFECT * fuel_laps + noise[lap]
        pit = PIT_LAP == lap
        lap_t = lap_t + pit * PIT_LOSS
        free = cum + lap_t
        new = free.copy()
        # resolve cars front to back in current running order
        ahead_t = new[order[0]]
        for k in range(1, N_CARS):
            i, j = order[k], order[k - 1]
            if free[i] < ahead_t + MIN_GAP and not pit[j]:
                adv = lap_t[j] - lap_t[i]
                p = 0.5 / (1.0 + math.exp(-4.0 * (adv - 0.3)))
                if u[lap, i] < p:
                    order[k], order[k - 1] = j, i           # pass
                    new[i] = max(free[i], ahead_t - 0.0)
                    new[j] = max(new[j], new[i] + MIN_GAP)
                    ahead_t = new[j]
                    continue
                new[i] = ahead_t + MIN_GAP                  # held up
            ahead_t = new[i]
        cum = new
        age = np.where(pit, 0.0, age + 1.0)
        order = np.argsort(cum, kind="stable")
    return order, cum

master = np.random.SeedSequence(12345)
n = 300
t0 = time.perf_counter()
res = [one_race(np.random.SeedSequence(12345, spawn_key=(i,))) for i in range(n)]
dt = time.perf_counter() - t0
print(f"{n} races: {dt:.2f} s  ->  {1000*dt/n:.2f} ms per race  ->  ~{dt/n*1000:.1f} s per 1,000 races (single process)")
# determinism: same seed -> identical result
o1, c1 = one_race(np.random.SeedSequence(12345, spawn_key=(7,)))
o2, c2 = one_race(np.random.SeedSequence(12345, spawn_key=(7,)))
print("same seed identical:", np.array_equal(o1, o2) and np.array_equal(c1, c2))
import platform, sys
print(sys.version.split()[0], platform.machine(), "numpy", np.__version__)
