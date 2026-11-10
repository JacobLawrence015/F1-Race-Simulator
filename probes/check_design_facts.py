"""Stage 0 design-fact checks (throwaway, not production code). Needs numpy.

    python probes/check_design_facts.py

1. Random streams: is SeedSequence(seed).spawn(n)[i] identical to SeedSequence(seed, spawn_key=(i,))?
   The seeding design (docs/DECISIONS.md, D-006) relies on it.
2. Starting grid: does the grid rule read from Sporting Regulations B2.5.4 reproduce the FIA's
   Final Starting Grid for the 2026 Sao Paulo Grand Prix?
   Inputs are REAL: qualifying classification from Jolpica (2026 round 20) and the penalties listed
   on FIA Document 59. Tie handling and the order at the back are ASSUMED (docs/DECISIONS.md A-02, A-03).
"""
import numpy as np

# ---- 1. SeedSequence identity -------------------------------------------------
master = 20261108
kids = np.random.SeedSequence(master).spawn(5)
ok = all(
    np.array_equal(kids[i].generate_state(8),
                   np.random.SeedSequence(master, spawn_key=(i,)).generate_state(8))
    for i in range(5)
)
print("spawn()[i] == SeedSequence(master, spawn_key=(i,)):", ok)
# named streams: (sim_index, purpose_id, car_index) -> independent of how many were created before
a = np.random.default_rng(np.random.SeedSequence(master, spawn_key=(3, 2, 7))).standard_normal(4)
_ = [np.random.default_rng(np.random.SeedSequence(master, spawn_key=(3, 2, c))).standard_normal(100) for c in range(7)]
b = np.random.default_rng(np.random.SeedSequence(master, spawn_key=(3, 2, 7))).standard_normal(4)
print("named stream unaffected by other streams being drawn:", np.array_equal(a, b))
c = np.random.default_rng(np.random.SeedSequence(master, spawn_key=(3, 2, 8))).standard_normal(4)
print("different car -> different draws:", not np.array_equal(a, c))
print("numpy", np.__version__)

# ---- 2. Grid formation --------------------------------------------------------
def computed_grid(quali_order, penalties, back_threshold=15):
    """quali_order: driver codes in qualifying classification order (classified drivers only).
    penalties: {driver: cumulative grid places}. Returns grid order (list)."""
    qpos = {d: i + 1 for i, d in enumerate(quali_order)}
    small = [d for d in quali_order if 0 < penalties.get(d, 0) <= back_threshold]
    back = [d for d in quali_order if penalties.get(d, 0) > back_threshold]
    clean = [d for d in quali_order if penalties.get(d, 0) == 0]
    slots = {}
    # (i) temporary position = qualifying position + penalty (ties: qualifying order, next free slot -- ASSUMED)
    for d in sorted(small, key=lambda d: (qpos[d] + penalties[d], qpos[d])):
        p = qpos[d] + penalties[d]
        while p in slots:
            p += 1
        slots[p] = d
    # (ii) unpenalised drivers take the lowest unoccupied positions in qualifying order
    p = 1
    for d in clean:
        while p in slots:
            p += 1
        slots[p] = d
    # (iii) close the gaps; (iv) >15 places start behind, in qualifying order (ASSUMED ordering)
    return [slots[k] for k in sorted(slots)] + back

quali = "NOR RUS ANT LEC LAW HUL HAD BEA ALO ALB HAM PIA CAM LIN SAI VER COL GAS STR BOT PER BOR".split()
pens = {"RUS": 5, "LEC": 10, "LIN": 10, "BOR": 10, "VER": 30, "PER": 30, "HAM": 75}
official = "NOR ANT LAW HUL HAD BEA RUS ALO ALB PIA CAM SAI COL LEC GAS STR BOT LIN BOR HAM VER PER".split()
got = computed_grid(quali, pens)
print("computed:", " ".join(got))
print("official:", " ".join(official))
print("match:", got == official, f"({sum(g == o for g, o in zip(got, official))}/22 positions)")
