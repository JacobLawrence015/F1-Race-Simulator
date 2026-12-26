# Maths specification

Version 0 (Stage 0). This is the plan for the models, how each is estimated, and what was considered and set aside. Nothing is fitted yet, so this file contains **no parameter values**. Thresholds mentioned are settings to be fixed in `DECISIONS.md` when the code is written, and tuned only on races outside the holdout.

Three rules run through it:

1. Start simple. A more complex model replaces a simpler one only if it lowers out-of-sample error in backtests.
2. Say what the data can and cannot separate.
3. Every estimate carries an uncertainty and a sample size, and every simulation draws from that uncertainty.

Notation: `i` car, `d` driver, `g` team, `l` lap, `s` segment, `c` compound. Times in seconds.

---

## 1. Lap-time model

### 1.1 Structure

The lap time is the sum of its segment times, and each segment time is a sum of named terms:

```
T(i,l)   = sum over segments s of  tau(i,l,s)

tau(i,l,s) = ref(s)                              reference time for the segment
           + ref(s) * car(g, type(s))            car effect, by segment type
           + w(s) * [ drv(d)                     driver pace
                    + comp(c)                    compound offset
                    + deg(c, age, conditions)    tyre degradation and warm-up
                    + fuel_effect * mass(l)      fuel mass
                    + evo(l)                     track evolution
                    + wet(c, wetness(l)) ]       weather
           + energy(i,l,s)                       energy mode and Overtake, on straights
           + traffic(i,l,s)                      time lost behind another car
           + w(s) * noise(d,l)                   lap-to-lap variation
```

- `ref(s)` is the segment time of a reference car in clean air on a reference tyre. Summed over the lap it is the brief's `circuit_base`.
- `type(s)` is one of straight, braking, corner, traction. `car(g, type)` is a fraction: a car that is 0.3% slower in corners has `car(g, corner) = 0.003`. Writing it as a fraction is what lets car pace carry from one circuit to another: a car's lap-level offset at any circuit is `sum over types of car(g,type) × reference time spent in that type`.
- `w(s) = ref(s) / sum of ref`. Effects that public data cannot place on the track (driver, tyre, fuel, evolution, noise) are spread in proportion to time. Tyre terms can instead be weighted toward corners and traction zones through a setting; the default is proportional.
- The model stays additive in seconds at lap level, as the brief asks, and every term is recorded separately. That is what makes time-loss attribution exact: summing a term over a stint gives the time attributed to that cause.

Sector times are sums of the segments in each FIA sector.

### 1.2 What the data can separate

| Pair | Problem | What is done |
|---|---|---|
| Car and driver | Two drivers share a car, so only the teammate difference and the team average are observed | Driver effects are modelled as deviations around the team (partial pooling). The team term absorbs the average. Driver changes mid-season add a little cross-team information. The uncertainty of each driver effect is reported and it is wide |
| Fuel, tyre age and track evolution in practice | Fuel loads are unknown, and all three change with lap count | Long runs are corrected with an explicit, uncertain fuel assumption. The assumption and its effect on the degradation estimate are reported |
| Fuel and track evolution in races | Both change steadily with lap number; tyre age resets at stops and they do not | Race data identify the tyre-age effect and one combined **lap-number trend**. The split between fuel and evolution is an assumption (section 4) |
| Compound offset and engine mode in practice | Teams run different power modes and fuel on different compounds | Compound offsets are taken from same-driver, same-session comparisons and from races; practice-only offsets are flagged |
| Qualifying pace and race pace | Different fuel, modes and tyre state | A team-level qualifying-to-race offset is estimated from earlier 2026 races, with shrinkage |
| Energy deployment | Not observable at all | Section 5 |
| Car pace over time | Upgrades move teams during the season | Car effects are time-weighted toward recent events; the weighting is a setting tested in backtests |

### 1.3 Representative laps

Estimation uses only laps that pass every filter. Each filter is a named setting, and the number of laps removed by each is reported.

Excluded: in-laps and out-laps; lap 1 of a race; laps under Safety Car, VSC or red flag, and the lap after a restart; laps with a yellow flag in a sector the car passed; laps in Low Grip Conditions (kept for the wet model only); laps slower than a set margin above the stint median (traffic, mistakes); laps with missing sector times; in practice, any run shorter than a set number of consecutive laps.

"In traffic" (gap to the car ahead below a set value at the start of the lap) is recorded as a flag. Clean-air laps estimate pace; traffic laps estimate the following penalty.

### 1.4 Estimation

**Model.** A linear mixed model on representative laps:

```
lap_time = session_level + team + driver_within_team + compound
         + f(tyre age; compound) + trend * lap_in_run + error
```

Team and driver terms are random effects with estimated variances, which is what produces shrinkage: a driver with ten laps is pulled toward the team average, a driver with three hundred is not. Solved with the standard mixed-model equations in NumPy; variances by restricted maximum likelihood, falling back to method of moments when a group is too small. No Bayesian sampling package is used (see Alternatives).

**Uncertainty.** From the model's own covariance, cross-checked by a bootstrap that resamples whole stints, because laps within a stint are not independent. The larger of the two is stored.

**Through a weekend.** Before the event, each team's pace is predicted from its segment-type profile at earlier 2026 events and this circuit's mix of segment types. After each session the prediction is updated by precision-weighted averaging (a normal approximation to Bayesian updating). Each update is a new dataset snapshot, so `f1sim params diff` shows how the estimate moved from Friday to Sunday.

**Segment-type profile.** Telemetry gives speed about every 0.27 s. Integrating speed gives distance; the time between two distances is a segment time. One lap is too coarse (a 150 m segment spans only six samples), so segment times are averaged over all representative laps of a stint. `car(g, type)` is the team's average fractional gap to the field median in each segment type, pooled over events, with a bootstrap interval. The four type effects are then scaled so that they add up to the team's lap-level offset.

### 1.5 The distribution of the pace errors (D-062)

A team's or driver's race pace is predicted before the race. Its error e is known afterwards, as a fraction of the lap. Each earlier race gives such errors, predicted from the races before it.

- **Models v1 to v6:** e ~ Normal(0, s²), where s² is the mean square of the earlier errors, pooled with a prior.
- **Variants v7 and v7b:** e = s × T, with T Student-t with 4 degrees of freedom. s is the maximum of the likelihood times a scaled inverse chi-square prior, found by the EM steps
  - weight of each error: `w = 5 / (4 + e² / s²)`, so a large miss counts little;
  - new scale: `s² = (Σ w e² + W s₀²) / (n + W)`, with the prior scale s₀ worth W = 22 errors.
- **v7b** does this separately for the faster and the slower half of the teams, with the common scale as the prior.
- **Variant v7c:** Normal with s = 1.4826 × the median of |e|, pooled in the same way.

A simulation draws z from a standard normal in every variant, and the t variants use the Student-t value at the same probability. So the variants share their random numbers.

---

## 2. Circuit segmentation

Built from speed, throttle and brake traces, so it needs OpenF1 telemetry only.

1. **Reference trace.** Take the fastest clean laps from qualifying across drivers. For each, compute distance by integrating speed and scale it so the lap equals the official length. Resample speed, throttle and brake on a 5 m grid and take the median across laps.
2. **Label.** Braking: brake applied and speed falling faster than a threshold. Corner: around each local speed minimum, from brake release to throttle pick-up. Traction: from throttle pick-up until full throttle with acceleration below a threshold. Straight: everything else at full throttle.
3. **Tidy.** Merge fragments shorter than a minimum length. Snap boundaries to the FIA sector ends, the pit entry and exit, and the Overtake detection and activation points.
4. **Zones.** Overtaking zones start as braking zones that follow straights above a set length, and are then weighted by where position changes actually occur. Straight Mode zones come from the FIA circuit map and are entered by hand, because the map gives them only as a drawing.
5. **Blocks.** Consecutive segments between overtaking zones, pit entry, pit exit and the timing line are grouped into blocks (`ARCHITECTURE.md` 5.2).

The result is a versioned, editable YAML file. Validation: segments are contiguous and sum to the lap length; every segment has a type and a sector.

For a new circuit (Madrid) or one without usable history (Sepang), segmentation is possible as soon as one session has run. Before that, only a three-sector model is available, and the report says so.

**As built in Stage 4b (2026-11-13; D-047):**
- **Labelling differs from step 2 above.** A corner is the zone around a real speed minimum: within 10% plus 2 m/s of it, and inside its own valley. Labelling a corner as "brake release to throttle pick-up" left only slivers at 4 Hz with on/off brake data.
- **Short pieces are split between their neighbours,** not merged into the longer one.
- **Where the FIA map gives no sector lengths,** the sector ends come from timed sectors.
- **Laps are placed in the telemetry by their speed trace,** not by OpenF1's reported start time.
- **Not built yet:** overtaking zones, Straight Mode zones, pit entry and exit, and blocks (steps 3 to 5), all for Stage 5.
- **The segment-type car effects** `car(g, type)` are computed per event (`estimation.profiles`). They are not yet pooled over events or fed into the lap-time model.

---

## 3. Tyres

Four things are kept apart, as the brief requires.

| Aspect | Model | Estimated from |
|---|---|---|
| Performance | `comp(c)`: offset of each compound from a reference compound at this event | Same-driver comparisons in practice, sprint and earlier stints |
| Degradation | `deg(c, age)`: one of the candidate curves below | Long runs and race stints |
| Thermal behaviour | Warm-up penalty on the first laps of a stint; optional sensitivity to track temperature | Out-lap and early-lap residuals; kept only if it improves held-out error |
| Strategic limits | Longest sensible stint per compound; sets available; the two-specification rule | Derived from the fitted curve, the allocation and the regulations |

**Candidate degradation curves** (age `a` in laps):

- Linear: `k1 × a`
- Quadratic: `k1 × a + k2 × a²`
- Exponential: `k1 × (exp(a / k2) − 1)`
- Piecewise with a cliff: `k1 × a + k3 × max(0, a − a_cliff)`

**Selection.** Leave-one-stint-out cross-validation, per compound and circuit group. The score is the root-mean-square error of predicted lap times on the held-out stint. The simplest curve within one standard error of the best is chosen. In-sample fit is never used to choose.

**Pooling.** Each team's curve parameters are deviations from the compound's field-wide parameters, with shrinkage. A team with one short stint on the hard tyre gets nearly the field value and a wide interval.

**Driver tyre management.** A multiplier on the degradation rate, estimated from teammates' stint slopes on the same compound, shrunk toward 1.

**Only if the evidence supports them:** extra degradation when following closely; graining; blistering. Each is tested as an added term and kept only if cross-validated error falls.

**Sets available.** Derived per driver from the allocation, the stints run in every session and the return rules. Public data does not identify individual sets, so the result is `estimated`, with the method recorded. For the Ferrari cars you can override it.

**As built in Stage 4a (2026-11-12; D-043 to D-046):**
- **The mixed model of 1.4 is not built yet.** Each race is instead fitted by least squares with driver fixed effects. A ridge penalty worth 5 laps on the compound offsets settles offsets the race cannot identify, as in a sprint. Shrinkage happens across races instead: empirical Bayes on the qualifying-to-race corrections, and lap-weighted pooling toward field curves for the tyres.
- **Tyres are pooled by role** (HARD, MEDIUM, SOFT within each event), not by C-number. Softer C-numbers go to gentler circuits, so pooling by C-number mixes compound with circuit.
- **Degradation-curve selection** follows the rule above. The engine takes any selected curve as a table.
- **Not built yet:**
  - team degradation multipliers;
  - driver tyre management;
  - warm-up and temperature terms;
  - sets available;
  - practice long-run corrections;
  - the through-the-weekend precision-weighted update.

  A sprint-weekend update was built and tested as variant v1c, and rejected under D-045.

---

## 4. Fuel

```
mass(l)  = start_mass − burn × (laps completed, with fewer counted under Safety Car and VSC)
fuel term = fuel_effect × mass(l)
```

- No public data gives fuel load, burn rate or the time cost per kilogram for 2026 cars, and pre-2026 values may not be carried over. All three start as `assumed`, with wide uncertainty.
- What race data do identify is the **lap-number trend**: how lap time changes with lap number once tyre age is accounted for. It equals `−fuel_effect × burn + evolution rate`. The simulator is constrained so that its fuel and evolution terms together reproduce the estimated trend. In a normal dry race the split does not matter. It matters a little after long Safety Car periods, and the sensitivity analysis reports how much.
- Fuel modes (normal, save) change burn and pace by assumed amounts, flagged.
- The fuel energy-flow limit (3000 MJ/h, C5.2.3) is not a lap-level quantity. It is applied as a consistency check on the assumed burn rate, not as a driver of pace.

---

## 5. Energy and active aerodynamics

There is no public state-of-charge, deployment or wing-position data. The model is therefore small, configurable and openly assumption-based, as the brief requires.

**State.** Each car carries `soc(l)` within a window of 4 MJ (C5.2.9). Each lap: `soc(l+1) = soc(l) + recharge − deploy`, with `recharge` no more than the Recharge limit for the event (plus 0.5 MJ when Overtake is active).

**Energy modes.** A strategy chooses `save`, `neutral` or `attack` per stint or per situation. `neutral` leaves the state of charge unchanged and adds nothing to lap time, because the measured pace already contains normal deployment. `attack` spends stored energy for a lap-time gain; `save` does the reverse. The exchange rate (seconds per MJ, per circuit) is `assumed`. A car cannot attack with an empty store. This is the "deployment-aggressiveness level" the brief asks for.

**Overtake.** Following the regulations: at the Detection Line, a car closer than the Detection Gap to the car ahead gets Overtake from the Activation Line. It is unavailable before the leader first crosses the Detection Line after a start or restart, under Safety Car, and in Low Grip Conditions. In the model it does two things: raises the Recharge allowance, and adds a term to the overtaking probability in the zones that follow (section 8).

*Calibration idea.* The Detection Gap is a sharp threshold. Comparing pass rates for cars just inside and just outside it isolates the effect of Overtake from the general advantage of being close. Whether the timing data are fine enough to do this is not yet known.

**Active aero.** In normal grip every car uses Straight Mode in every zone on every lap, so its effect is already inside the reference segment times. It is not a strategic choice and is not modelled as one. In Low Grip Conditions only partial activation is allowed; that loss is part of the wet-pace model (section 13).

**Indirect evidence used.** A *clipping index* per team and circuit: the fraction of peak speed lost by the end of each main straight on race laps. It ranks teams by how energy-limited they are and feeds the straight-segment car effect. It is evidence about behaviour, not a state-of-charge measurement, and is labelled that way.

**As built in Stage 4c (2026-11-13; D-048):**
- **The design above is in the engine,** apart from the energy-to-lap-time exchange rate: one assumed value (0.3 s per MJ, the same at every circuit) instead of one per circuit.
- **It is inert by default, your decision:** neutral modes, and an Overtake pass bonus of 0. Race outcomes are therefore identical to the engine without energy until Stage 5 calibrates Overtake and Stage 6 chooses modes.
- **The clipping index is measured** (Stage 4b), with a time-loss figure in seconds per lap. It is not yet used to set any energy parameter.

---

## 6. Drivers

Each trait is a data-derived estimate with a sample size, shrunk toward a neutral value, and adjustable by you.

| Trait | Measure | Data | Note |
|---|---|---|---|
| Baseline pace | Deviation from team, all representative laps | 2026 | |
| Qualifying pace | Gap to teammate in the last qualifying segment both reached | 2026 | |
| Race pace | Deviation from team in race stints | 2026 | |
| Consistency | Robust spread of lap-time residuals | 2026 | Sets `noise(d)` |
| Tyre management | Degradation-rate multiplier | 2026 | Section 3 |
| Overtaking, defending | Attacker and defender effects in the battle model | 2026 | Section 8 |
| Starts | Places gained from grid to the end of lap 1, adjusted for grid position | 2026, with a multi-season prior | Prior flagged, recent data weighted more |
| Wet weather | Wet-session pace relative to teammate against the dry gap | 2026, with a multi-season prior | Few wet sessions; wide interval |
| Error frequency | Rate of race laps with a large unexplained time loss, or a retirement classed as an accident | 2026, with a multi-season prior | |
| Under pressure | Not modelled | – | No measure was found that separates it from the effect of following or being followed. Revisited only if one is |

Rivals get the same structure with fewer traits estimated individually; sparse traits fall back to the field value.

---

## 7. Ferrari effective performance profile

No true aerodynamic or power-unit figures are invented. The profile is a table of observable quantities for each Ferrari car, each with evidence and sample size:

- fractional time gap to the field by segment type, per event and pooled;
- speed-trap and peak speeds, and the clipping index;
- degradation parameters by compound;
- qualifying-to-race pace offset;
- pit-stop stationary-time distribution;
- reliability record.

Both cars share one car profile unless a test for a difference between them (beyond the driver effect) is passed. Given the car and driver confound in section 1.2, that test can pass only with a known specification difference that you supply.

"Higher fidelity than competitors" means: every Ferrari parameter is estimated individually where data allow, tyre sets are tracked per car, parameter uncertainty is sampled per car, the two cars have independent strategies and team-order settings, and time-loss attribution is stored for every lap.

---

## 8. Traffic and overtaking

**Following.** A car cannot leave a block ahead of the car in front unless it has passed it. When held, its block time is the leader's exit time plus a minimum gap. A separate corner-speed loss in dirty air is added only if clean-air and traffic laps show one.

**Battles.** At an overtaking zone, a car within the battle gap of the car ahead makes one attempt:

```
P(pass) = p_max(z) / (1 + exp(−x))

x = k(z) × (advantage − threshold(z))
  + b_tyre × (tyre age of defender − tyre age of attacker)
  + b_overtake × [attacker has Overtake active]
  + attack(attacker) − defend(defender)
```

`advantage` is the attacker's clean-air pace advantage on that lap, in seconds per lap. The faster car never passes automatically. A pass costs both cars a small amount of time.

**Your priors.** `tracks.py` gives a per-lap chance for each circuit: `maximum_chance / (1 + exp(−steepness × (advantage − threshold)))`. With several zones per lap, zone `z` with weight `u(z)` (weights sum to 1) is given

```
p(z) = 1 − (1 − p_lap) ^ u(z)
```

so that the chance of at least one pass over a lap equals your `p_lap` exactly. These enter as `assumed` priors with provenance `user_supplied`.

**Calibration.** From 2026 races: for each lap and zone, find cars within the battle gap at zone entry (from intervals and lap timing) and whether the order changed before the next zone. Position changes caused by pit stops, lap 1, retirements and penalties are removed first; OpenF1's `overtakes` records are position changes with no location, so they are used only as a cross-check. The model is a logistic regression with circuit-level parameters shrunk toward your priors and attacker and defender effects shrunk toward zero. With about twenty races, circuit-level values will stay close to the priors; the fitted global terms (tyre-age effect, Overtake effect) are where data add most.

**Lapped cars.** A lapped car being passed loses a set time and the lapping car a smaller one, estimated from laps with blue flags.

**As built in Stage 5b (D-052; model v3, not kept).**
- **The engine** still makes one logistic attempt per lap when a car is held up. `overtake.pass_bonus` stays 0, because the Overtake effect could not be measured (below).
- **The calibration.** p_max = min(1, s × the user's circuit prior). s is fitted walk-forward so that simulated passes in the earlier races match real ones:

  ```
  s = argmin Σ_j (log(sim_j(s) + 1) − log(obs_j + 1))² + 2 (log s)²
  ```

  - sim_j(s) is the mean over 100 common-seed simulations of race j, with model v2's inputs from j's own race-start view, at seven scales from 0.25 to 3. It is interpolated in log s.
  - A pass is an order swap at the line between consecutive green laps, from lap 2, with neither car pitting. Real and simulated races are counted with the same function.
- **2026 facts** (17 races):
  - **By gap at the line:** the pass rate is 41% under 0.4 s, 16% at 0.4–0.6 s, 6% at 0.6–0.8 s, and about 2% from 0.9 to 1.4 s.
  - **By pace advantage:** 8% when the car behind is slower, about 30% when it is more than 0.8 s a lap faster.
  - **Overtake at the 1 s detection gap:** no jump. 1.5% just under the gap, 2.9% just over, and no clean step with pace advantage held level. With line timing, Overtake's effect cannot be separated from the effect of the gap (U-09).
- **The engine's passes against real ones.** With the user's priors the engine makes too few passes: Albert Park 21 against 58, Suzuka 22 against 40, Monza 71 against 102. Monaco matched, at 14. The fitted s was 1.2–1.6. The engine ties passing to pace advantage, while the data say the gap at the line matters more; adding a gap term to `x` is the candidate (R-25).

---

## 9. Pit stops

```
time lost = lane_time − bypass_time + stationary + queue
```

- `lane_time`: pit entry line to exit line at the speed limit, per circuit. Measured: OpenF1 `lane_duration` minus `stop_duration`.
- `bypass_time`: what a car at racing speed takes between the same two lines on track, from the circuit file and the reference segment times.
- `stationary`: per team, a main distribution plus a rare delay. With probability `1 − q` the stop comes from the team's log-normal; with probability `q` an extra delay is added. Team parameters are shrunk toward the field; the delay tail is pooled across teams because slow stops are rare.
- `queue`: for a double stack, the second car waits until the first has left plus a buffer.
- Under Safety Car or VSC the field is slower, so `bypass_time` is multiplied by the ratio of neutralised to green lap time. That is the whole reason a stop is cheaper then.
- A 5 s or 10 s penalty served at a stop is added before work begins (B1.9.6).
- Cold tyres on the out-lap are the tyre model's warm-up term, not part of pit loss. Traffic at pit exit is handled by the traffic model, because the car rejoins at its real cumulative time.

Pit-lane geometry persists between seasons, so `lane_time` may use earlier years (justified in `DECISIONS.md`). Stationary times are 2026 only.

**As built in Stage 5b (D-052; in model v3, which was not kept, so v2's fixed values remain current).**

```
stationary = median_team × exp(σ × z)  + [u < q] × delay,   delay drawn uniformly from earlier excesses
wait (2nd car of a team in on the same lap) = max(0, start_1 + stationary_1 + buffer − start_2)
lane loss(circuit) = median 2023–25 lane time(circuit) − b,   b = median over earlier 2026 races of (lane time − lap-based lane loss)
lap-based lane loss = in-lap + out-lap − 2 × median clean green lap within five laps − stationary
```

- **Fitted values:** σ ≈ 0.15, q ≈ 0.18, b ≈ 3.6 s. Team medians run 2.5–3.3 s, shrunk toward the field with 10 stops of weight.
- **What counts:** green-flag stops after lap 3 only. Stops on laps 1–3 are mostly repairs after lap-1 damage, which the engine does not model.
- **Delays include served penalties,** which the data cannot separate from slow stops.

**As built in Stage 5a (D-050).** The lane loss is still one assumed number (20 s) for every circuit. Under a Safety Car or VSC it falls by `(ratio − 1) × pit_bypass_s`, with `pit_bypass_s` = 25 s assumed. At ratio 1.39 a stop is about 9.7 s cheaper. Per-circuit lane and bypass times come in Stage 5b.

---

## 10. Start and lap 1

Each car gets a launch time: a driver and team start effect plus noise. Launch time and grid slot give the order into the first braking zone. Lap 1 then runs with a compressed field, a raised incident hazard and the normal battle model. The distribution of places gained on lap 1 in simulation is compared with 2026 data as a validation check.

---

## 11. Safety Car, VSC and red flags

**How often.** Each simulated incident (section 12) triggers a Safety Car, a VSC, a red flag or nothing, with probabilities by incident type. These are calibrated so that the number of neutralisations per race matches the circuit's rate. The circuit's rate uses gamma–Poisson shrinkage: `(prior strength × global rate + events at this circuit) / (prior strength + races at this circuit)`. A new circuit gets the global rate and a wide interval.

**Fallback.** If coupling to incidents does not reproduce the observed pattern, neutralisations are drawn as an independent process with the same rates. The backtest decides.

**Safety Car.** The leader's lap time becomes the Safety Car lap time. Cars behind close up at a catch-up pace until the queue gap is reached, which is what compresses the field. The pit lane stays open; which cars can pit on the deployment lap depends on where each is on track at that moment, known from block times. Lapped cars may unlap when permitted. Overtake is disabled and returns after the restart (B7.2.2).

**VSC.** Every car laps at the VSC pace and gaps are held. Pit stops are cheaper by the ratio in section 9.

**Red flag.** Cars return to the pit lane; tyres may be changed (B5.14.4); the race resumes with a standing or rolling restart; gaps are reset. The two-hour and three-hour limits can end the race early, in which case the points bands in A2.2.1 apply.

Durations (laps under Safety Car, under VSC) are drawn from the observed distributions.

**As built in Stage 5a (D-050).**
- **Both routes are used together.**
  - **Triggered:** each retirement brings out a Safety Car, VSC or red flag with probabilities `p_kind`, from the next lap.
  - **Independent:** each kind also has a Poisson count of periods per race, `rate_kind`, on uniformly drawn laps.
  - A period within one lap of a retirement counts as triggered (A-10). Over 17 races that is 11 of 14 Safety Cars, 9 of 20 VSCs and 2 of 4 red flags.
- **Estimates:**

  ```
  p_kind    = (matched_kind + p0 × w) / (retirements + w)          × circuit factor_kind
  rate_kind = (other_kind   + r0 × w) / (races + w)                × circuit factor_kind
  factor    = (events at the circuit 2023–25 + 3 × g) / ((past races + 3) × g)
  ```

  Here `g` is the all-circuit rate per race in 2023–2025. A circuit with no history gets a factor of 1.
- **Safety Car lap.** The first car laps at `sc_ratio` × the field's median clean lap. Each car behind laps at `max(start + catch-up × own clean lap, car ahead + queue gap)`, with catch-up 1.20 and queue gap 1.0 s (assumed). A car that pits on the lap takes the catch-up pace plus its stop. There is no passing.
- **Not built yet:**
  - which cars can pit on the deployment lap;
  - lapped cars unlapping;
  - the 2-hour and 3-hour limits;
  - tyre changes under a red flag.
- **Red-flag lap.** It is run as a Safety Car lap. Cars on the lead lap restart `restart_gap_s` (0.25 s) apart; cars a lap or more down keep their time.
- **Ratios,** from the earlier races: 1.39 under a Safety Car (whole laps by number) and 1.33 under a VSC (between its messages), against the race's median clean lap.

---

## 12. Incidents and reliability

| Event | Model | Data |
|---|---|---|
| Mechanical failure | Per-lap hazard by team, shrunk toward the power-unit supplier and the field | 2026 only |
| Driver error | Per-lap hazard by driver; outcome is a time loss or a retirement | 2026 with a multi-season prior |
| Collision | Probability per battle, raised on lap 1 and in low grip | 2026 |
| Puncture | Not included unless the data show a rate worth modelling | – |

Hazards are small numbers from few events, so each is stored with a beta or gamma uncertainty and re-drawn for every simulation. That makes retirement risk honestly uncertain instead of a fixed percentage.

Scenario profiles (`clean`, `normal`, `high-risk`, `custom`) multiply these hazards. `normal` uses the estimates; the multipliers for the others are settings and are labelled as assumptions.

**As built in Stage 5a (D-050).** One per-lap hazard per team covers every cause, because Jolpica gives only "Retired". There are separate field-wide values for lap 1 and for a non-start. The causes in the table above stay the design.

```
team hazard  h_t  = (retirements_t + 600 × h_field) / (car-laps_t + 600)       sd = sqrt(numerator) / denominator
field hazard h_field = (retirements + 0.0025 × 2000) / (car-laps + 2000)
lap 1        = (lap-1 retirements + 0.02 × 22) / (starts + 22)
non-start    = (non-starts + 0.02 × 22) / (entries + 22)
```

- Retirements on lap 1 count only in the lap-1 value.
- The team hazard's gamma sd is drawn per simulation and clipped to [0, 1].
- A car that has taken the chequered flag cannot retire.
- **Over 17 races:** 0.00335 per car-lap after lap 1, 0.0063 on lap 1, and 2.1% non-starts. After shrinkage, the team hazards run from 0.0016 (RB) to 0.0104 (Aston Martin).
- **Not built yet:** driver error, collisions in battles, and the power-unit supplier level.

---

## 13. Weather

- **Input:** a timeline of rain probability for the race, supplied by you or taken from a forecast published before the start. In a backtest only information dated before the start may be used.
- **Rain:** a per-lap on/off process drawn from that timeline, with persistence.
- **Track wetness** `0…1`: rises while it rains, falls at a drying rate otherwise.
- **Pace:** each tyre family (slick, intermediate, wet) has a lap-time penalty that depends on wetness. The crossover points are where those curves meet.
- **Low Grip Conditions** are declared above a wetness threshold: Overtake off, Straight Mode partial.
- **Policies** switch tyres at the crossover, with a per-team spread in timing.

Every number here starts as `assumed`. The 2026 wet and mixed races are the only calibration data, and there are few. The report states this whenever rain probability is above zero.

**As built in Stage 5d (D-055; `models.race.WeatherConfig`, `estimation/weather.py`, model v6):**
- **Rain** is a two-state chain over laps:

  ```
  P(rain on lap l | rain on lap l − 1) = p_l + ρ (1 − p_l)        P(rain on lap l | dry on lap l − 1) = p_l (1 − ρ)
  ```

  So p_l is the overall share of rain laps, and ρ their persistence: at a small p, a spell lasts about 1/(1 − ρ) laps. `forced_rain` schedules rain for scenarios and tests.
- **Wetness** w ∈ [0, 1] at the start of each lap. It starts at a drawn value, and then on each lap:
  - it rises by the race's wet rate on a rain lap (one rate drawn per race, from drizzle to a downpour);
  - it falls by the dry rate on a dry lap.
- **Pace.** A lap on family f costs `b_f + k_f × w` extra (slick, intermediate, wet). It is part of the `tyre_compound` component, so the stored format is unchanged. The crossovers are where two lines meet.
- **Tyre choice.** Car i has a margin m_i = m + s × |z_i|, with z_i drawn per car. With the best family at the next lap's wetness f*, the rules are:
  - at the end of a lap, a car pits for f* when `penalty(its family) − penalty(f*) > m_i`;
  - it starts on f* if its planned compound fails the same test at the start wetness;
  - while it is on intermediates or wets, its planned stops wait. Back on slicks, it fits its next planned compound, or its plan's last;
  - at a red flag it changes to f* for free.
- **Low Grip Conditions** hold when w ≥ the threshold: Overtake is off. **Retirement hazards** are × (1 + (h − 1) × w).
- **The tyre rule** (B6.3.6) no longer binds a car that used intermediates or wets.
- **What a backtest may know** (P-007): race control's notices before the start.
  - **The start.** The last grip notice: Low Grip means a wet start, its wetness drawn per simulation from (0.35, 0.5, 0.65, 0.8).
  - **The rain risk R,** "RISK OF RAIN FOR THE F1 RACE IS X%". The per-lap p solves

    ```
    (1 − p) (1 − p (1 − ρ))^(L − 1) = 1 − min(0.99, s × R)
    ```

    so that P(rain at some point) = s × R.
  - **The scale s** is fitted walk-forward. In each earlier race, "tyre-changing rain" means Low Grip declared after lap 1, or at least three cars going to intermediates or wets after lap 3. The model's probability of that, for a candidate s, is the share of 4,000 simulated rain paths (chain only, dry start) in which wetness reaches the Low Grip threshold from lap 3. s is the MAP over a grid, with log s ~ N(0, 0.7²).
- **Assumed values** (`config/model_v6.yaml`), as fractions of the lap:

  | Family | penalty on a dry track | per unit of wetness |
  |---|---|---|
  | slick | 0 | 0.30 |
  | intermediate | 0.09 | 0.15 |
  | wet | 0.15 | 0.08 |

  - The crossovers fall at wetness 0.6 (about 18% off the dry pace, as at Interlagos) and 0.86.
  - ρ = 0.85; wet rates 0.03, 0.08, 0.15 and 0.25 per lap; dry rate 0.035 per lap.
  - Margins: 1.0 s plus 1.5 s × |z|. Low Grip from 0.3. Hazard factor 2.
- **2026 so far:** 16 of 17 scored races carry a rain risk. Tyre-changing rain came at 1 of them (Interlagos), while the risks sum to about 3.3. s falls to about 0.53 by Interlagos.

**Scenario profiles** (brief 10.4; `experiments/scenarios.py`, `config/scenarios/`):
- A scenario multiplies or sets parameters, as labelled overrides.
- **clean:** every hazard, rate and rain probability × 0.
- **normal:** nothing changed.
- **high_risk:** a race at about the 90th percentile.
  - Retirement hazards × 1.65: 2026 retirements per race, mean 4.24, 90th percentile 7.
  - Independent neutralisation rates × 2.05: 2023–2026 periods per race, mean 1.46, 90th percentile 3.
  - Rain probability × 2: the FIA risk at face value.
- **custom:** your own YAML file.

---

## 14. Strategy policies

Each car, Ferrari or rival, runs a policy: a base plan plus contingency rules. Once per lap, before the pit entry, the policy sees the race state (lap, position, gaps, tyre age, compound, neutralisation, wetness, sets left) and returns: stay out or pit for a named compound; pace mode; energy mode.

Rules are evaluated in a fixed order: forced stops (damage, a stop still needed to satisfy the tyre rule); weather crossover; Safety Car or VSC opportunity; covering an undercut; the planned window, optionally extended if the car would rejoin in traffic; otherwise continue.

**Rival policies.** Each circuit is raced once a season, so there is no "typical 2026 strategy at this circuit" before the race. Instead, for each rival the model evaluates feasible plans in clean air using that team's tyre parameters and available sets, then samples among the good ones. How strongly teams favour the model's best plan, and each team's lean (early stops, extra stops), are estimated from earlier 2026 races with shrinkage. Sampling uses its own random stream, so rival choices do not change when a Ferrari strategy changes.

**Team orders:** `none`; `hold_position` (teammates do not attack each other); `swap_if_faster` (if the car behind is faster by the threshold over a set number of laps, the positions are exchanged at a small time cost).

**As built in Stage 5c (D-053; in model v4, which was not kept).**
- **The engine's policy** (`PolicyConfig`) is the same for every car. Its rules, in order:
  1. a planned stop that is due;
  2. under a Safety Car, the next planned stop if the stint is at least 8 laps old at the end of the lap;
  3. under a VSC, the next planned stop if it is due within 5 laps;
  4. under a Safety Car with at most 15 laps left, no stop left and tyres at least 10 laps old, a stop for softs;
  5. at a red flag, a free change to the next planned set, or a fresh one.

  After an early stop, later stops keep the minimum stint, never past the second-last lap. These rules are assumed; they give 53% of cars pitting under a Safety Car and 10% under a VSC, against 54% and 14% in 2026.
- **Not built:** covering an undercut, extending a stint to avoid traffic, `swap_if_faster`, and weather crossovers (5d).
- **Plans that differ between cars.** Each car draws from a menu on its RIVAL_POLICY stream:

  ```
  base plan b = the cheapest clean-air plan;  alternative a = the cheapest with the other number of stops
  P(plan with stop laps s) = (1 − q) × N(s; s_b, σ)   [b's compounds]   +   q × N(s; s_a, σ)   [a's compounds]
  σ = spread × race laps,   spread = robust sd of (first green stop − race median) / race laps,   q = share of cars with another stop count
  ```

  Each stop lap is moved independently. Moves outside three sds or under the minimum stint are left out.
- **Fitted values:** spread ≈ 0.05–0.06, q ≈ 0.32.
- **The rejected first design** fitted a temperature T for P ∝ exp(−cost/T). Real plans sit 15–44 s from the model's best, further than the average legal plan, so T ran to its bound (D-053, R-26).

**Tyre costs from the plans teams chose (D-054; model v5).**
- **Why.** The lap-time fits of section 3 pool soft stints mostly from gentle circuits and hard stints mostly from severe ones. The soft therefore comes out with the lowest wear of the three, and the cheapest plan finished on softs at every 2026 race (R-26). Teams know their tyres better than a fit to filtered lap times can, so their choices are used as evidence about the costs.
- **Model.** For race j, with severity s_j shared by its cars:

  ```
  cost(plan | s_j) = μ_j × Σ_stints [ o_c × n + s_j × k_c × n(n − 1)/2 ]  +  Σ_stops loss_j(l)  +  π × stops  +  b_first
  P(plan | s_j)    ∝ exp(−cost / T)        over the engine's plan set (≤ 2 stops, stints ≥ 8 laps, two compounds)
  log s_j ~ N(0, σ²)
  loss_j(l) = lane_j − b + stationary_j,  less (ratio − 1) × 25 s under a Safety Car or VSC,  0 at a red flag
  ```

  - o_c and k_c are each compound's offset against HARD and its linear wear per lap of age, as fractions of the lap time μ_j. They are kept in the order the compounds are designed in: o_SOFT ≤ o_MEDIUM ≤ 0 and 0 ≤ k_HARD ≤ k_MEDIUM ≤ k_SOFT.
  - π is the value per stop of track position, beyond the pit loss. b_first is a preference for the compound a car starts on. Both shape the choice only; they are not lap-time costs.
  - lane_j is the race's median pit-lane time. b is pooled as model v3 pools it (section 9).
- **Fit.** Maximum a posteriori over the earlier races' real plans, with s_j integrated by Gauss–Hermite quadrature (9 nodes) and exact gradients.
  - Priors: o and k normal around the lap-time fit's pooled values (sds 0.004 and 0.0005); π ~ N(0, 30 s); b_first ~ N(0, 10 s); σ log-normal with median 0.3 and log sd 1; T free.
  - The stop loss, measured in seconds, fixes the scale: the trade between one more stop and fresher tyres is what reveals the wear.
  - **π cannot be told apart from the general level of wear by plans alone,** because fewer stops can mean either low wear or costly stops. The prior on k anchors the level, and the plans then set the differences between compounds, the offsets and π. Without π the wear came out near zero (hard 0.005 s per lap).
- **Which plans count.** Full-distance cars on dry tyres:
  - stop laps from the pit-stop table, compound order from the stints;
  - pit-lane entries of a minute or more are red-flag suspensions, and a free change if the stints say so;
  - an early red flag restarts the plan;
  - cars that stopped before lap 4 are left out, as are cars whose stints and stops disagree and plans outside the plan set;
  - races where more than a quarter of the starters used wet tyres are left out.

  Over the 17 scored races, 121 plans from 12 races count.
- **Prediction at race k.** μ_k is the reference lap. The stop loss is the circuit's 2023–2025 pit-lane time minus b, plus the median stationary time, with no neutralisation. The common plan is the cheapest at s = 1 with π and b_first. Variant v5c draws each car's plan from the mixture over s.
- **Values by Mexico City** (118 plans, 11 races):
  - offsets: MEDIUM −0.20 s, SOFT −0.56 s;
  - wear: HARD 0.038, MEDIUM 0.062, SOFT 0.103 s per lap;
  - π = 33.5 s; b_first: MEDIUM −16 s, SOFT −9 s;
  - T = 6.8 s; σ = 0.56.

  The cheapest plan is MEDIUM for 29 laps, then HARD.
- **Scored walk-forward** by `f1sim validate plans`: the log-likelihood per car of race k's real plans, against the lap-time costs (with only T fitted) and a uniform choice.

---

## 15. Monte Carlo

- 1,000 simulations by default. Each draws its own parameter set, then its own race randomness (`ARCHITECTURE.md` 5.3, 5.4).
- **Precision.** With 1,000 independent simulations, a probability near 50% has a standard error of about 1.6 percentage points, and one near 5% about 0.7. Reports show the interval beside every number.
- **Intervals.** Probabilities: Wilson interval. Means: t-interval, checked against a bootstrap. Percentiles and medians: order-statistic interval.
  - **The order-statistic interval.** The number of simulated values below the true q-quantile is Binomial(n, q), whatever the distribution. The interval runs from the l-th to the u-th smallest value, with l and u − 1 the lower and upper 2.5% points of that binomial, so it covers with at least 95%. If l is 0, the lower end does not exist and is reported as missing.
  - **What intervals cover.** The number of simulations, and nothing else: not a wrong model. Best and worst outcomes have no interval; they are given with the share of simulations that reached them.
- **Comparing strategies.** Both use the same seeds. The quantity reported is the mean of the per-simulation difference, its confidence interval, and whether the interval excludes zero.
- **Does pairing help?** Reported every time as the correlation between the paired outcomes and the variance-reduction ratio `(var A + var B) / var(A − B)`. Once two strategies send a car into different traffic, their races diverge and the benefit shrinks. The ratio shows by how much.
- **Calibration** (D-060). For each event (win, podium, points, not classified), a backtest gives every car in every race a probability p and a result y of 0 or 1. The forecasts are put in ten equal bins of p; from the top down, a bin with fewer than 10 joins the next lower one. Each point is the mean of p against the mean of y in its group, with a Wilson interval on the latter. A calibrated forecast lies on the diagonal. The events are exactly those of the Brier scores (section 17).
  - **The interval is too narrow.** It counts every car as independent, while one race has one winner and ten scorers. To judge a single group, whole races are resampled.
- **Segment intervals** (D-060). The difference between two teams in one segment has a 95% percentile interval from 500 resamples of the laps within each driver, as the gaps by segment type have (section 2). With about 30 segments, one or two whose interval excludes 0 are expected by chance alone.
- **Comparing stored experiments** (D-058). Simulation i of two experiments shares its random numbers only when the race, the cars, the master seed, the engine and the uncertainty switch are the same; then the paired difference is used. Otherwise they are independent and the difference of means has a Welch interval.
- **A what-if answer** (D-070). Let `x_i` and `y_i` be the same quantity in simulated race i from the real and from the changed grid, with N = 1,000 races from the real grid and n of the changed one done so far.
  - **Before** is `mean_N(x)`. **After** is `mean_n(y) + (mean_N(x) − mean_n(x))`. So before stays put while the answer sharpens, the change is the difference over the n races both have, and at n = N after is simply `mean_N(y)`, what `f1sim simulate` prints.
  - **Give or take** is half the width of the paired 95% t-interval of `y_i − x_i`. For the average finish it uses the races in which the car is classified in both. The starting place did not change whether a car was classified in any of 3,000 races compared.
  - With small n a rare share can come out below 0; it is shown as 0.
  - **In words.** The answer's sentence states a change only when it is larger than its give or take and at least 0.095 of a place or point. Otherwise it says that there is no clear change.
- **Where the time went** (D-058). The engine records each lap as a sum of causes, `t = Σ_c a_c`. Over the n laps cars A and B both completed, the gap is exactly `(slot_A − slot_B) + Σ_c Σ_{lap ≤ n} (a_c,A − a_c,B)`: the reference lap cancels. Car and driver pace are shown as one cause (section 1.2). It is bookkeeping, not a causal claim: under a Safety Car every car laps at the queue's pace, so what a car loses in one cause can come back in the neutralisation cause.

---

## 16. Strategy optimisation

1. **Enumerate** stop counts and compound sequences that satisfy the tyre rules and the sets available. This is a small set.
2. **Coarse timing.** Pit laps on a coarse grid inside each stint's feasible range.
3. **Screen** every candidate with a small number of simulations on common seeds.
4. **Successive halving.** Double the simulations each round and drop candidates, but never one whose paired difference from the current best is not yet distinguishable from zero.
5. **Refine** survivors by moving each stop a lap or two and by trying contingency settings.
6. **Final evaluation** at the full 1,000 simulations, with the manual strategies in the same run on the same seeds.

Two Ferrari cars: each is first optimised with the teammate on a baseline plan (independent mode). Joint mode then evaluates pairs of the best plans for each car against the constructors' objective.

Each objective in the brief is reported on its own. The Pareto front is computed over expected points, 10th-percentile points, win probability and podium probability. Weighted scores are optional and always show their weights.

Everything is driven by the master seed, so a rerun gives the same ranking. Evolutionary search is not planned: the space is small and structured, and nothing so far justifies it.

**Explanation.** For each strategy, the attribution terms are averaged over simulations: time in the pit lane, time from tyre degradation, time in traffic, and the share of simulations in which a Safety Car helped or hurt.

**As built in Stage 6a (D-056; `strategy/evaluate.py`):** the evaluation every later step uses.
- **Common seeds.** Every strategy runs on the same master seed. Simulation i then draws the same parameter values and the same random numbers for every car and purpose. Differences between strategies are taken simulation by simulation: d_i = X_i(A) − X_i(B).
- **Paired difference:** mean(d) ± z × sd(d)/√n, normal over simulations. It is distinguishable from 0 when the interval excludes 0.
- **Variance reduction,** measured rather than assumed: (var X(A) + var X(B)) / var(d) on team points, which is what independent seeds would give relative to common ones. Trajectories diverge through traffic, so it shrinks as strategies differ more: 8.0× for a nearby plan and 4.7× for a different compound at Mexico City.
- **Objectives** per car: P(win), P(podium), P(points), expected points, expected position when classified, P(classified), retirement risk, the 10th percentile of points (a bootstrap interval over simulations) and the sd of points. For the team: constructors' points, P(both classified) and their 10th percentile.
- **Explanation:** the attribution terms summed over each car's laps and averaged, and the paired points difference in the simulations with a Safety Car, VSC or red flag and in those without.

**As built in Stage 6b (D-057; `strategy/environment.py`, `pool.py`, `optimiser.py`).**
- **The race strategies are scored in** is the current model with rivals that behave as the 2026 evidence says:
  - each rival draws its plan per simulation from the plan-choice model (section 14);
  - each rival runs model v4's contingency rules;
  - a team's second car waits when both stop on one lap.

  The current model alone would stop every rival on the same lap and let none react to a Safety Car.
- **Two sets of tyre costs** (R-27), each searched and scored separately: the lap-time fit's (model v7b) and the plan-choice fit's (model v7d; D-064).
- **Screening.** Every legal sequence, with stops every 7 laps, runs on the same 16 simulations; the count then doubles to 256.
- **Dropping a plan.** With d_i = X_i(plan) − X_i(best), a plan is dropped when mean(d) + t × sd(d)/√n < 0, t at 99% with n − 1 degrees of freedom, unless it is distinguishably better than the best on points, wins or podiums. The level is above the report's 95% because the best was itself picked, out of hundreds, for looking good.
- **The budget.** A round simulates at most 6,000 new races. If more plans are still in, the lowest means are cut, and the report counts them.
- **Refinement** moves each stop by ±3 laps, then tries nine Safety Car and VSC settings on the best two plans. 256 simulations cannot resolve single laps, so the report gives the **window** of laps not distinguishable from the best plan.
- **Objective:** a weighted sum of points, P(win) and P(podium), weight 1 on points by default. In joint mode: both cars' points, either car's win, either car on the podium.
- **The final evaluation uses new random numbers,** from a seed derived from the master seed. This changes step 6 above: on the search's own seeds the winner's result would include the luck it was picked for.
- **Pareto front:** the finalists that no other one matches or beats on all of expected constructors' points, their 10th percentile, P(either car wins) and P(either car on the podium). It uses point estimates.
- **The robust choice** is the finalist with the smallest largest regret, regret(s, costs) = best value under those costs − value of s.

---

## 17. Validation metrics

For each race, simulations give every driver a probability for each outcome and an expected finishing position.

| Metric | Definition |
|---|---|
| Finishing-position error | Mean absolute difference between expected and actual position, classified finishers |
| Rank agreement | Spearman and Kendall correlation between predicted and actual order |
| Brier score (win, podium, points, retirement) | Mean of `(probability − outcome)²` |
| Log loss | Mean of `−log(probability of what happened)`. Probabilities are smoothed as `(count + 1) / (simulations + 2)` so that an event never seen in simulation is not given probability zero |
| Ranked probability score | Mean squared difference between predicted and actual cumulative distributions over finishing positions |
| Reliability diagram | Predicted probability against observed frequency, in bins |
| Lap time | Mean absolute and root-mean-square error on representative race laps, and by sector |
| Tyres | Error of predicted stint pace; error of the degradation rate against the rate fitted after the race |
| Strategy | Pit-lap error; share of cars with the correct stop count and compounds |

**Uncertainty.** A bootstrap that resamples whole races, with percentile intervals. Model-against-baseline differences are bootstrapped as paired differences. With about twenty races these intervals will be wide, and reports will say so in words.

**Walk-forward.** To predict race *k*, only data with `available_from` before its start may be used, including the races before it. Nothing is tuned on a holdout race.

**Baselines.**
- grid order;
- qualifying pace order;
- long-run pace order;
- the simulator with incidents switched off;
- bookmaker probabilities, if you supply them (normalised to remove the margin).

Baselines that give only an order are turned into probabilities using the frequency of each finishing position from each starting rank in earlier 2026 races, smoothed. That conversion is itself walk-forward.

**As built in Stage 3 (2026-11-12):**
- **Metric details** are in D-039. Position error and rank correlation are taken over classified finishers, with the predicted rank among those finishers. "Not classified" is the last RPS category.
- **The smoothing is parametric** (D-040):
  - a finisher's place is `rank + sigma x standard normal`;
  - each starter is not classified with probability `q`;
  - both are fitted on earlier non-holdout races, with priors;
  - this replaces a raw table of start rank by finishing position, which would hold about 16 observations per cell.
- **Model v0** (D-038) has no incidents, so it doubles as "the simulator with incidents switched off".
- **The holdout** is excluded from every input as well as from scoring (D-037).

---

## 18. Sensitivity analysis

For the parameters that are `estimated` or `assumed`, each is moved by plus and minus one standard deviation with all random numbers held fixed, and the change in Ferrari's expected points and finishing positions is recorded. A parameter is listed in the report as "matters" if the change exceeds twice the Monte Carlo standard error of the paired difference. This is how the report names the estimates you should check first.

**As built** (`f1sim sensitivity`, D-063):
- **Steps.** One standard deviation where a parameter has one; for a Student-t spread (1.5), the point as unlikely as one sd of a normal, 1.14 scales. The others move by a stated judgement: 20% if estimated, 50% if assumed, with exceptions in `config/sensitivity.yaml`. The report marks them.
- **What moves together.** A parameter that exists per team or driver moves alone for Ferrari and its drivers, and together for all the others. Car pace moves alone for every team.
- **Everything else is held,** including each simulation's draw of the other parameters, so the change is paired. A step moves the centre of a parameter's distribution; the parameter is still drawn around it.
- **By chance.** About 1 in 22 changes with no real effect pass the twice-the-standard-error test. The report states how many to expect.
- **With a strategy,** the outcome is the points it gains over the model's plan, so the table names the estimates the advice rests on.
- **Limit.** One parameter moves at a time, so effects that need two together are not seen.

---

## 19. Alternatives considered

| Topic | Chosen | Set aside | Why |
|---|---|---|---|
| Lap model form | Additive in seconds, car effect as a fraction by segment type | Fully multiplicative; a physics lap simulator | Additive is what the brief specifies and makes attribution exact. A physics model needs aerodynamic, power and tyre data that are not public |
| Shrinkage | Linear mixed model, closed form | Full Bayesian sampling (PyMC, Stan) | Adds a heavy dependency and long run times for little gain at this sample size; uncertainty still comes from the model and a bootstrap |
| Degradation selection | Cross-validation by stint, one-standard-error rule | Information criteria on in-sample fit | The brief requires out-of-sample selection; stints are the independent unit |
| Tyre model | Empirical curves | Thermal or wear physics model | No tyre temperature or wear data are public |
| Energy | Three modes plus Overtake, state of charge at lap level | Segment-by-segment deployment optimiser | Would be false precision without any deployment data |
| Overtaking | Logistic per battle at a zone | Automatic pass above a pace threshold; continuous-time car following | The brief rules out automatic passing; car following needs data at a finer scale than public timing |
| Neutralisations | Triggered by simulated incidents, calibrated to circuit rates | Independent random process only | Coupling lets a simulated crash cause the Safety Car it would cause in reality; the independent process is kept as a fallback |
| Rival strategy | Sampled from near-optimal plans under each team's own parameters | Fixed pit laps; copying the previous year's race | Fixed laps cannot react; previous-year strategies belong to different cars and tyres |
| Engine layout | One race at a time, arrays across cars | One array across all simulations; numba | Simpler, and fast enough on the Stage 0 timing check (about 1 ms per simple race). Revisited after profiling |
| Search | Enumeration, coarse grid, successive halving | Evolutionary search; Bayesian optimisation | Small structured space; simpler method is reproducible and explainable |

---

## 20. What starts as an assumption

These have no public data behind them at the start and will show as `assumed` in every report until evidence replaces them: start fuel mass, fuel burn per lap, time cost per kilogram; the energy exchange rate and mode sizes; the lap-time effect of Overtake; all wet-weather pace curves and crossover points; Straight Mode zone positions; per-event Recharge limits; the battle gap and the time cost of a pass; scenario multipliers; and, until calibrated, your per-circuit overtaking parameters.
