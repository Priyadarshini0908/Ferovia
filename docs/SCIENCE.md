# Process science in Ferovia (Part A: data foundation)

This document defines every number the dashboards show. The same definitions are served to both apps by
`GET /api/glossary/` (Glossary button on the dashboard), so wording cannot drift. Code: `backend/batches/science.py`.

## 1. Data model: `BatchReading`
One row = one time-stamped measurement of one batch.

| Field | Unit | Notes |
|---|---|---|
| `timestamp` | UTC datetime | |
| `temperature` | deg C | -10..120 |
| `ph` | pH | 0..14 |
| `dissolved_oxygen` | % air saturation | 0..100 |
| `od600` | AU | optional (null = not measured) |
| `glucose_g_l` | g/L | substrate (limiting carbon source) |
| `product_g_l` | g/L | product titre at that time |
| `volume_l` | L | working volume |

API (all authenticated; writes need Operator/Admin, Viewers are read-only):

| Endpoint | Purpose |
|---|---|
| `GET /api/batches/<id>/readings/[?since=ISO]` | list the time series |
| `POST /api/batches/<id>/readings/` | add one reading, or a JSON list (<= 500, all-or-nothing) |
| `POST /api/batches/<id>/readings/import-csv/` | CSV import, columns `timestamp,temperature,ph,dissolved_oxygen,glucose_g_l,product_g_l,volume_l[,od600]`, <= 500 rows, all-or-nothing, same upload hardening as the batch CSV (extension/MIME/size/formula-prefix checks) |
| `POST /api/batches/import-csv/` | batch import: each created batch also gets **one reading** from the row's current values |
| `GET /api/batches/<id>/kpis/` | KPIs + spec statistics of one batch |
| `GET /api/dashboard/analytics/?variable=` | per-organism KPIs, golden envelope and trajectories |
| `GET /api/glossary/` | definitions shown in the apps |

`is_golden` (boolean on `Batch`) marks reference batches.

## 2. Yield KPIs (units always shown)
Concentrations in g/L, `t` in hours, first reading = start, last reading = end.

| KPI | Formula | Unit |
|---|---|---|
| **Yp/s** product yield on substrate | `(P_end - P_0) / (S_0 - S_end)` | g/g |
| **Yx/s** biomass yield on substrate | `(X_end - X_0) / (S_0 - S_end)`, `X = OD600 x 0.4` | g/g |
| **Titre** | `P_end` (product concentration at the last reading) | g/L |
| **Volumetric productivity** Qp | `(P_end - P_0) / (t_end - t_0)` | g/L/h |

Honest limitations:
* **Batch-mode approximation.** Concentration-based; feed streams are not recorded in the readings, so for fed-batch
  runs Yp/s and Yx/s are only indicative. A mass balance would need feed volume/concentration (not modelled yet).
* **Yx/s needs OD600**, converted with a *typical* factor of 0.4 g DCW/L per OD unit. Real calibration is strain- and
  instrument-specific. Without OD600 (or if substrate consumed < 0.5 g/L) the value is `null` and shown as "-"; nothing is guessed.
* KPIs of a **running** batch describe the run so far, not the final outcome.

## 3. Specification metrics
* **% time in spec** (time-weighted): each reading represents the interval until the next one. In spec means
  `|T - T_set| <= 1.0 deg C` **and** `|pH - pH_set| <= 0.2` **and** `DO >= 20 %` (`5 %` for the microaerophilic *Lactobacillus plantarum*).
  Reported overall and per variable. Setpoints come from the batch (`target_temperature`, `target_ph`).
* **Deviation from setpoint**: `|measured - setpoint|`, time-weighted mean and maximum (deg C and pH units).
These limits are demo defaults (constants in `science.py`), not validated GMP specifications.

## 4. Grouping rule: no cross-organism averages
Dashboard KPIs are computed **per organism** (names compared case/whitespace-insensitively). Within one organism the
card value is the mean over its non-golden batches that have data; `n` is returned with every mean. Different
organisms are never combined. The Total/Active/Completed counters remain global because counts are not biological averages.
The former global "Avg yield / Avg temp / Avg pH" cards keep their test ids but now show the *selected organism's*
titre and mean |dT| / |dpH|.

## 5. Golden batches and the envelope
A **golden batch** is a completed run that met specification, used as the reference. The seed creates **two per organism**
(7 organisms = 14 reference batches). For a chosen variable the API resamples every batch of the organism to a common
25-point elapsed-hours grid (linear interpolation; `null` outside a batch's own duration) and returns, per grid point,
the **min / mean / max across golden batches**. With two golden batches this is simply their range, a reference
corridor, **not** a statistical confidence interval. Apps draw production batches as lines over the shaded corridor.

## 6. Seeded demo data are synthetic
`seed_demo` generates deterministic time series (`backend/batches/seed_series.py`, noise seeded from the batch code):
logistic growth, product formation lagging growth, substrate consumption tied to both so the resulting Yp/s equals the
organism's yield parameter (e.g. yeast ethanol 0.44 g/g, citric acid 0.70, lactic acid 0.88). Scenarios: an E. coli batch
with temperature/pH drift (FERM-2026-002), an aborted *B. subtilis* run with a cooling failure and pH excursion
(FERM-2026-007, ~67 % in spec), a *Lactobacillus* batch without OD600 (Yx/s shows "-"), a paused and a planned batch
(no readings). Seeded batches are regenerated on every deploy; **user-created batches and readings are never touched**.
These are demo values, **not measurements**, and the kinetics are simplified.

## 7. Verification
* `backend/batches/test_readings.py` (15 tests): exact hand-computed KPI values, null handling, time-weighted spec
  numbers, interpolation/envelope, CRUD + role permissions + validation, CSV import (incl. injection/bad rows),
  organism grouping, seed (2 golden per organism, in spec >= 95 %, deterministic, idempotent).
* `scripts/smoke_live.py` exercises readings, KPIs, analytics and the glossary against a running backend.


# Part B: Kinetic Simulator (batch mode)

Code: `backend/intelligence/twin_v2.py`; endpoints `POST /api/digital-twin/v2/simulate/` and `GET /api/digital-twin/v2/presets/` (path kept for compatibility).
The page is called **Kinetic Simulator**, not "Digital Twin": no parameter is fitted to data yet (planned: spec Part 6). The older v1 Monod endpoint (`/api/digital-twin/simulate/`) is unchanged.

**What this model is NOT** (an earlier draft had these; they were removed because they were not part of the spec and not verified end to end):
fed-batch / feeding / volume balance, Haldane substrate inhibition, dissolved-oxygen dependence, pH dependence (Rosso pH), Baranyi lag, catabolite repression, dilution.
**Batch mode only, one limiting substrate, constant volume. pH and dissolved oxygen are not model inputs** (they are recorded and charted, nothing more).

## B1. State and units
X biomass (g/L), S limiting substrate (g/L), P product (g/L), time t (h), temperature T (deg C).

## B2. Equations
**Base model** (`model = "base"`):

    mu = mu_max * S/(Ks + S)            [1/h]      (Monod [1])
    dX/dt = mu X     dS/dt = -mu X / Yxs     dP/dt = Ypx * mu * X

**Extended model** (`model = "extended"`):

    alpha(t) = 1 - exp(-t/lambda)       (lambda = 0: no lag, alpha = 1)
    mu = mu_max(T) * S/(Ks + S) * alpha(t)
    dX/dt = (mu - kd) X
    dS/dt = -mu X / Yxs - m X
    dP/dt = a * mu * X + b * X          Luedeking-Piret [2]: growth-associated a, non-growth-associated b

`mu_max(T)` is the Rosso cardinal temperature model with inflection (CTMI [3]):
`mu_opt (T - Tmax)(T - Tmin)^2 / ((Topt - Tmin) [ (Topt - Tmin)(T - Topt) - (Topt - Tmax)(Topt + Tmin - 2T) ])` for Tmin < T < Tmax, else 0; equals mu_opt at Topt.
T is a constant, or the batch's recorded temperature readings (piecewise-linear interpolation in time).
The maintenance term m (substrate used to keep cells alive, not to grow) follows the idea introduced by Pirt [4]; kd is a plain first-order death rate (no citation: it is a modelling choice).
S is clamped at >= 0: when S = 0 growth **and maintenance** stop (maintenance cannot consume substrate that is not there); death (kd) continues.
In the code `mu_opt` is mu_max, `alpha` is Ypx (base) or a (extended), `beta` is b, `ms` is m, `lag_h` is lambda.

## B3. Numerical method
Classical RK4 on [X, S, P] with state clamping at 0. Each output step `dt` is divided into internal steps of `0.3/lambda_local` (a local stiffness estimate) so that fast substrate depletion
at high cell density stays stable (`internal_steps` is reported). Limits: at most 2000 output steps and 300 000 internal steps per request (HTTP 400 otherwise).
Verified (tests): base == the v1 endpoint, closed forms for lag, death, maintenance and Luedeking-Piret, `X - X0 = Yxs (S0 - S)` when m = kd = 0, `X = X0 e^(mu_max t)` when S >> Ks.
Not yet done (spec Part 11): RK4 vs scipy `solve_ivp` cross-check (scipy not yet a dependency).

## B4. Parameters
| Parameter | Unit | Default | Meaning |
|---|---|---|---|
| `model` | - | base | base (Monod) or extended (lag, cardinal temperature, death, maintenance, Luedeking-Piret) |
| `mu_opt` | 1/h | 0.45 | mu_max: maximum specific growth rate (at Topt in the extended model) |
| `ks` | g/L | 2.5 | substrate half-saturation constant |
| `t_min` | deg C | 5.0 | Rosso minimum temperature for growth (extended only) |
| `t_opt` | deg C | 30.0 | Rosso optimum temperature (extended only) |
| `t_max` | deg C | 45.0 | Rosso maximum temperature for growth (extended only) |
| `lag_h` | h | 0.0 | lambda: lag time constant, alpha(t) = 1 - exp(-t/lambda); 0 = no lag (extended only) |
| `kd` | 1/h | 0.0 | specific death rate (extended only) |
| `ms` | g S/g X/h | 0.0 | m: maintenance coefficient (extended only) |
| `y_xs` | g/g | 0.5 | Yxs: biomass yield on substrate |
| `alpha` | g P/g X | 0.35 | base model: Ypx (product per biomass formed); extended model: a (growth-associated Luedeking-Piret term) |
| `beta` | g P/g X/h | 0.0 | b: non-growth-associated product formation (extended only) |
| `x0` | g/L | 1.0 | initial biomass |
| `s0` | g/L | 25.0 | initial substrate |
| `p0` | g/L | 0.0 | initial product |
| `temperature` | deg C | - | constant temperature (null = t_opt); replaced by the batch's measured temperature readings when a batch is selected (extended only) |
| `duration_hours` | h | 24.0 | simulated time |
| `dt` | h | 0.5 | output step (RK4 sub-steps internally) |

Input precedence: **defaults < preset < recorded batch readings < explicit request values**. `clear: ["temperature"]` resets the constant temperature to null.

## B5. Presets (typical defaults, NOT fitted)
Order-of-magnitude, literature-style values chosen so the curves are plausible; **not fitted to or validated against any dataset**. Edit them for your strain. Simplifications: no ethanol inhibition, no acetate overflow, no morphology.

**Yeast / ethanol (batch)** (`yeast_ethanol_batch`): Glucose to ethanol batch. Growth-associated ethanol (a ~ Yp/x) plus a small non-growth term. No ethanol inhibition is modelled.

| Parameter | Value | Unit |
|---|---|---|
| `model` | extended | - |
| `mu_opt` | 0.4 | 1/h |
| `ks` | 1.0 | g/L |
| `t_min` | 5.0 | deg C |
| `t_opt` | 33.0 | deg C |
| `t_max` | 45.0 | deg C |
| `lag_h` | 1.5 | h |
| `kd` | 0.005 | 1/h |
| `ms` | 0.02 | g S/g X/h |
| `y_xs` | 0.1 | g/g |
| `alpha` | 4.2 | g P/g X |
| `beta` | 0.03 | g P/g X/h |
| `x0` | 0.5 | g/L |
| `s0` | 100.0 | g/L |
| `p0` | 0.0 | g/L |
| `temperature` | 30.0 | deg C |
| `duration_hours` | 30.0 | h |
| `dt` | 0.5 | h |

Solver output with these values (not measured data): final X 9.31 g/L, final P 48.57 g/L, Yp/s 0.4857 g/g, productivity 1.619 g/L/h.

**E. coli / recombinant protein (batch)** (`ecoli_protein_batch`): Defined-medium glucose batch; mostly growth-associated protein. No acetate overflow and no feeding are modelled.

| Parameter | Value | Unit |
|---|---|---|
| `model` | extended | - |
| `mu_opt` | 0.65 | 1/h |
| `ks` | 0.05 | g/L |
| `t_min` | 8.0 | deg C |
| `t_opt` | 40.0 | deg C |
| `t_max` | 48.0 | deg C |
| `lag_h` | 0.5 | h |
| `kd` | 0.005 | 1/h |
| `ms` | 0.04 | g S/g X/h |
| `y_xs` | 0.45 | g/g |
| `alpha` | 0.06 | g P/g X |
| `beta` | 0.002 | g P/g X/h |
| `x0` | 0.2 | g/L |
| `s0` | 10.0 | g/L |
| `p0` | 0.0 | g/L |
| `temperature` | 37.0 | deg C |
| `duration_hours` | 12.0 | h |
| `dt` | 0.25 | h |

Solver output with these values (not measured data): final X 4.48 g/L, final P 0.34 g/L, Yp/s 0.034 g/g, productivity 0.028 g/L/h.

**Penicillium / penicillin (batch, secondary metabolite)** (`penicillium_penicillin_batch`): Slow filamentous growth; penicillin is non-growth-associated (b-dominant). Batch only: no feeding, no pH shift, no catabolite repression.

| Parameter | Value | Unit |
|---|---|---|
| `model` | extended | - |
| `mu_opt` | 0.16 | 1/h |
| `ks` | 0.3 | g/L |
| `t_min` | 10.0 | deg C |
| `t_opt` | 27.0 | deg C |
| `t_max` | 37.0 | deg C |
| `lag_h` | 6.0 | h |
| `kd` | 0.003 | 1/h |
| `ms` | 0.02 | g S/g X/h |
| `y_xs` | 0.5 | g/g |
| `alpha` | 0.0 | g P/g X |
| `beta` | 0.006 | g P/g X/h |
| `x0` | 0.5 | g/L |
| `s0` | 40.0 | g/L |
| `p0` | 0.0 | g/L |
| `temperature` | 25.0 | deg C |
| `duration_hours` | 160.0 | h |
| `dt` | 1.0 | h |

Solver output with these values (not measured data): final X 12.79 g/L, final P 12.94 g/L, Yp/s 0.3235 g/g, productivity 0.081 g/L/h.

## B6. Recorded readings
With `batch_id` and readings present: `X0 = OD600(first) x 0.4` g/L (OD-to-DCW factor 0.4 is a generic default, not strain specific), `S0 = glucose(first)`, `P0 = product(first)`, duration = last reading, and (extended model) T = recorded temperatures.
The response has `measured` points (overlaid as dots in both apps) and `fit` = RMSE (g/L) of the simulation at the reading times. It is a descriptive number only; nothing is fitted, so a large RMSE with preset parameters is expected.
Without readings the batch's current fields are used (`inputs_source: "batch_fields"`).

## B7. Tests
`backend/intelligence/test_twin_v2.py` (27 tests): the closed forms above, base == v1, extended == base at neutral settings, preset physics (yeast Yp/s <= 0.511 g/g, penicillin non-growth-associated), a test that removed features (pH, DO, feed, Haldane) are absent, and API validation/readings/clear.
Android `TwinV2BodyTest`, web jsdom checks and `scripts/smoke_live.py` cover the clients and deployment.


# Data model (spec Part 2)

| Model | Purpose | Key fields (units) |
|---|---|---|
| `Organism` | Admin-editable preset, API `/api/organisms/` (everyone reads, Admin writes) | name, type, oxygen_requirement, T_min/T_opt/T_max (deg C), pH_min/pH_opt/pH_max, DO_min (% air sat.), do_alerts, mu_max (1/h), Ks (g/L), Yxs (g/g), Ypx (g/g), kd (1/h), m (g/g/h), a (g/g), b (g/g/h), lambda (h), product_name, theoretical_Yps (g/g), gDCW_per_OD (g/L per AU) |
| `Batch` | one run | organism (text) + `organism_ref` FK, substrate_name, `s0_g_l`, `x0_g_l` (g/L), volume_liters (L), mode (batch / fed-batch; **only batch is modelled**), target_temperature / target_ph / `setpoint_do`, started_at / ended_at, computed `phase`, `product_yield` (g/L, **read-only**: the latest sample titre) |
| `Reading` | online probe series, `/api/batches/<id>/readings/` | time_h (h), temperature_c (deg C), pH, do_pct (% air sat.), agitation_rpm (rpm, optional), source (manual/csv/sensor) |
| `Sample` | offline lab analysis, `/api/batches/<id>/samples/` | time_h (h), biomass_g_l (g DCW/L), biomass_method (OD600/DCW), od600 (AU), substrate_g_l, product_g_l (g/L), method_note |

Presets are **typical textbook defaults, not fitted to a strain** (stored note: "typical defaults, edit for your strain"). Notes on the seeded values:
* T_min/T_max are Rosso growth limits; pH_min..pH_max is the acceptable control range for alerts (yeast 4.5-5.5, *A. niger* production phase < 3).
* Yeast and *Lactobacillus* have `do_alerts = false` (facultative ethanol phase / microaerophilic): DO rules are skipped. DO_min is 30 % for the aerobic organisms.
* theoretical_Yps: ethanol 0.511 (Gay-Lussac), citric acid 1.067 (anhydrous, from glucose), lactic acid 1.0 (homolactic); **empty** for protein, enzyme and penicillin, where no simple stoichiometric maximum exists, so no "above theoretical" check is made there.
* *Penicillium* is filamentous: OD600 is unreliable, prefer DCW samples.

Biomass: a Sample with only OD600 gets `biomass_value = OD600 x gDCW_per_OD` and `biomass_estimated = true` (apps must label it "estimated").
Defaults on batch creation: if the caller does not give them, target temperature / pH come from the organism's T_opt / pH_opt, S0 and X0 from the substrate / biomass fields. Batches are linked to a preset by keyword match on the free-text organism name (unmatched organisms, e.g. *Pichia pastoris*, stay unlinked and use generic fallbacks).

**Migration from the old BatchReading** (`0006`): every old reading became one online Reading and one Sample (OD600, glucose -> substrate, product); the old per-reading volume was dropped (batch mode: constant volume), times are hours from the batch's first reading; then the `BatchReading` table was deleted (tested in `batches/test_migration.py`). Not reversible.
**Not done in this part:** the Android/web batch forms still send the free-text organism and do not offer the organism picker, S0/X0, mode, DO setpoint or sample entry screens (the API supports all of them); `product_yield` fields in the forms are now ignored by the server (labelled read-only).


# KPIs (spec Part 4)
Computed from **samples** (first and last sample with the needed variable). Units: titre g/L; Yp/s, Yx/s g/g; productivity g/L/h; % of theoretical, substrate conversion %; max observed mu 1/h; doubling time h.

    titre = P_end                          Yp/s = (P_end - P0) / (S0 - S_end)        % theoretical = Yp/s / theoretical_Yps x 100
    Yx/s = (X_end - X0) / (S0 - S_end)     productivity = (P_end - P0) / (t_end - t0)
    substrate conversion = (S0 - S_end) / S0 x 100
    max observed mu = max over consecutive biomass samples of ln(X2/X1)/(t2 - t1)        doubling time = ln 2 / max observed mu

* Yp/s and Yx/s are reported only if at least 0.5 g/L substrate was consumed (otherwise null, never a division by ~0).
* X is the measured DCW, or OD600 x gDCW_per_OD (then `biomass_estimated = true` and the apps say so).
* **Check data**: if Yp/s exceeds the organism's theoretical maximum the KPI block gets `check_data = true` with the reason (physically impossible, so measurement or entry error is likely). No check is made for organisms without a theoretical yield (protein, enzyme, penicillin).
* **Frozen on Completed**: setting a batch to Completed stores the KPIs (`kpi_snapshot`); later samples/edits do not change them, re-opening the batch makes them live again. A batch completed with no samples has nothing to freeze and is computed live.
* The max observed mu from sparse samples (here every 2 h) underestimates or overestimates the true mu_max; it is an observation, not a fit.
* Dashboard: KPIs are grouped by organism (preset name, or the normalised free text if unlinked) and show the product; means are within one organism only. The old dashboard-summary averages of T, pH, DO and yield over all batches were removed because they mixed organisms.
* `GET /api/batches/<id>/golden-compare/` returns this batch's X trajectory over the **best past batch of the same organism** (completed batch with the highest final titre, golden or not). The dashboard trajectory chart can also plot biomass X against the golden envelope. A dedicated per-batch "current vs best" chart screen is not built yet (API only).


# Kinetic model additions (spec Part 5)
* The base and extended models are those of Part B above (alpha(t) lag, Rosso CTMI temperature, kd, m, Luedeking-Piret a/b; S clamped at 0 with growth and maintenance stopping and death continuing). The model runs in the backend (numpy/scipy are in `requirements.txt`; the simulator itself is pure Python, scipy is used by the tests and will be used by the fitter); both apps only call the API.
* **RK4 vs scipy `solve_ivp` (LSODA, rtol 1e-10)** is tested at dt = 0.05 h for four parameter sets (base, extended, a 100 h penicillin-like run) and a time-varying temperature profile: the maximum error is below 1 % of each variable's range over the run (`test_rk4_matches_scipy_*`).
* **Batch selection**: parameters come from the batch's organism preset (unless a named preset is chosen), S0/X0/P0 from the first sample (else the batch's S0/X0 fields), T from the recorded readings (extended model); the recorded samples are overlaid on the curves.
* **What-if** (`POST /api/digital-twin/v2/whatif/`): the baseline and a variant with changed S0, X0, T (extended only), mu_max, Ks and/or Yxs are simulated; the response gives the change in final titre (g/L and %), volumetric productivity (g/L/h) and **time to 95 % substrate use** (h, linearly interpolated, null if not reached). Both apps have six sliders (range: 0.25-3x S0, 0.25-4x X0, +/-10 deg C, 0.25-2x mu_max, 0.25-4x Ks, 0.5-1.5x Yxs around the baseline) and show baseline (solid) and what-if (dashed) curves. These are scenario comparisons with unfitted parameters, not forecasts.
* The UI states that pH and DO are not part of the model.


# AFIE Layer 1 (spec Part 7, Layer 1 only)
Code: `backend/intelligence/afie_l1.py`, `backend/batches/phases.py`. **Advisory only**: it creates, updates and closes alerts, it never changes a batch or setpoint.
Runs automatically when readings are added (API / CSV) and on `POST /api/afie/evaluate-batch/<id>/` (Operator/Admin). Each reading is evaluated once (pointer on the batch), so re-running is idempotent.
The older stateless `/api/afie/evaluate/` (fixed thresholds, used by the AFIE screen) is unchanged and is NOT organism-aware.

| Variable | Range (band) | Margin to close |
|---|---|---|
| temperature | setpoint +/- 1.0 deg C. Above the organism's T_max: always Critical. Below T_min: at least High | 0.5 deg C |
| pH | setpoint +/- half the organism's pH range (yeast 0.5, E. coli 0.2, A. niger 0.75; +/-0.2 without a preset) | 0.1 pH |
| dissolved oxygen | lower limit = organism DO_min (30 % for the aerobic presets) | 5 %-points (**my choice**, the spec gives no DO margin) |

* **Skipped DO rules**: anaerobic and microaerophilic organisms, presets with DO alerts off (yeast, Lactobacillus), and facultative organisms outside the lag phase (yeast fermenting ethanol).
* **Phase** only decides whether the DO rule applies; the temperature and pH bands do not change with the phase (my reading of "phase-aware"; the spec does not define phase-specific ranges).
* **De-duplication**: one open alert per (batch, variable); a repeat increments `occurrences`, updates `last_seen_at`, `last_time_h`, the value and the level. A value back inside the band but not by the margin keeps the alert open and is not counted. After closing, a new excursion opens a new alert.
* **Level** (Low, Medium, High, Critical): excess = distance beyond the band edge / reference width (T 1.0 deg C, pH half-width, DO 10 %-points): < 0.5 low, < 1 medium, < 2 high, otherwise critical; out of range >= 1 h raises one step, >= 3 h two steps; never downgraded within an episode. `severity` (info / warning / critical, used by the app filters) is derived: low -> info, medium and high -> warning, critical -> critical. The cut-offs are my choice, not from the spec.
* **Phase detection** (`phases.py`): mu_obs = ln(X2/X1)/(t2 - t1) between consecutive biomass samples; mu_max from the organism preset. Exponential: mu_obs >= 0.5 mu_max; deceleration: 0.1 to 0.5; lag: mu_obs < 0.1 mu_max before any exponential interval; stationary: |mu_obs| < 0.1 mu_max after growth; death: the last two intervals both below -0.1 mu_max (the spec says "< 0 for 2 intervals"; the -0.1 mu_max band stops a noisy plateau being called death). Batch.phase shows planned / completed / aborted from the status, otherwise the detected phase (unknown with fewer than 2 biomass samples).
* **Not implemented**: Layer 2 (model-based anomaly vs golden-batch fits), Layer 3 (trend forecast, CUSUM), refit excluding anomalies. The apps do not show level / occurrences / phase yet (API fields exist: `level`, `occurrences`, `state`, `phase`, `variable`).


## References (kinetic model)

Only sources that were checked against a bibliographic record (publisher or index entry with the DOI) are listed.

1. Monod, J. (1949). The growth of bacterial cultures. *Annual Review of Microbiology*, 3(1), 371-394. Annual Reviews. (The saturation law mu = mu_max S/(Ks + S).)
2. Luedeking, R. and Piret, E. L. (1959). A kinetic study of the lactic acid fermentation. Batch process at controlled pH. *Journal of Biochemical and Microbiological Technology and Engineering*, 1(4), 393-412. doi:10.1002/jbmte.390010406. (Product formation as growth-associated plus non-growth-associated terms. Some reference lists print different page numbers for this paper; the DOI is the reliable identifier.)
3. Rosso, L., Lobry, J. R. and Flandrois, J. P. (1993). An unexpected correlation between cardinal temperatures of microbial growth highlighted by a new model. *Journal of Theoretical Biology*, 162(4), 447-463. doi:10.1006/jtbi.1993.1099. (The cardinal temperature model with inflection, CTMI, used for mu_max(T).)
4. Pirt, S. J. (1965). The maintenance energy of bacteria in growing cultures. *Proceedings of the Royal Society of London. Series B, Biological Sciences*, 163(991), 224-231. doi:10.1098/rspb.1965.0069. (Maintenance consumption of substrate at a constant rate.)

**Not covered by a source (deliberately left out, not invented):**
* The numerical values of the organism and simulator presets (mu_max, Ks, Yxs, Ypx, a, b, m, kd, cardinal temperatures). They are described as typical defaults and are not traced to a specific paper; to cite them, each value needs its own verified source (strain, medium, conditions).
* The theoretical yields quoted in the KPI section (for example ethanol 0.511 g/g, citric acid, lactic acid): these need a verified reference (a biochemistry or fermentation-technology textbook with edition and page).
* The classical fourth-order Runge-Kutta method used in B3: a standard numerical-analysis textbook reference (title, edition, year) still has to be chosen and checked.
* The AFIE alert bands (temperature, pH, DO per organism): no source is cited for them.
