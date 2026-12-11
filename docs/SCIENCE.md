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


# Part B: Digital Twin v2

Code: `backend/intelligence/twin_v2.py` (solver), endpoints `POST /api/digital-twin/v2/simulate/` and `GET /api/digital-twin/v2/presets/`.
The v1 endpoint (`/api/digital-twin/simulate/`, plain Monod) is unchanged and kept for compatibility. In the apps the nine
original inputs keep their test ids; with the advanced section closed and the preset on *Custom* the model is the neutral
one below, which **reduces exactly to v1 Monod** (unit-tested).

## B1. State, inputs and units
State: X biomass (g/L), S substrate (g/L), P product (g/L), V working volume (L), q = ln Q (Baranyi lag state, dimensionless).
Time t in hours. Environmental inputs T (deg C), pH, DO (% air saturation) are constants, piecewise-linear profiles
`[[t_h, value], ...]`, or taken from a batch's measured readings (B6).

## B2. Equations
**Specific growth rate**

    mu = mu_opt * f_T(T) * f_pH(pH) * S / (Ks + S + S^2/Ki) * DO / (K_O + DO) * a(t)        [1/h]

* **Rosso cardinal temperature model** (CTMI):
  `f_T = (T - Tmax)(T - Tmin)^2 / ((Topt - Tmin) * [(Topt - Tmin)(T - Topt) - (Topt - Tmax)(Topt + Tmin - 2T)])` for Tmin < T < Tmax, else 0. f_T(Topt) = 1.
* **Rosso cardinal pH model** (CPM): `f_pH = (pH - pHmin)(pH - pHmax) / ((pH - pHmin)(pH - pHmax) - (pH - pHopt)^2)` for pHmin < pH < pHmax, else 0. f_pH(pHopt) = 1.
* **Haldane substrate term** `S/(Ks + S + S^2/Ki)`; with `Ki = null` (no inhibition) it is Monod `S/(Ks + S)`. Maximum at `S = sqrt(Ks*Ki)`.
* **Dual-Monod oxygen term** `DO/(K_O + DO)`; `K_O = 0` disables oxygen limitation (factor 1).
* **Baranyi-Roberts lag** `a(t) = Q/(1+Q)`, `dQ/dt = nu*Q`, `Q0 = 1/(exp(nu*lambda) - 1)`, with `nu = mu_opt` and `lambda = lag_h`.
  Then `a(0) = exp(-mu_opt*lambda)` and, in unlimited growth, `ln X(t) -> ln X0 + mu*(t - lambda)` (lambda is the extrapolated lag time; unit-tested). `lag_h = 0` gives a = 1.

**Mass balances** (D = F/V dilution rate, F feed rate, Sf feed substrate):

    dX/dt = (mu - kd) X - D X                                  kd: death/decay (1/h)
    dS/dt = -(mu/Yxs + ms * S/(S + Km)) X + D (Sf - S)       ms: maintenance (g S/g X/h), Km = 0.01 g/L smoothing so ms never drives S < 0
    dP/dt = (alpha * mu + beta) X * Kr/(Kr + S) - D P         Luedeking-Piret + catabolite repression (Kr = null: factor 1)
    dV/dt = F(t)

**Feed modes**: `none` (batch, F = 0); `constant` (F = F0 for t >= t_start); `exponential` (F = F0 * exp(g (t - t_start)), g = `feed_mu`).
Feeding stops when V reaches `v_max` (if set). Evaporation, sampling and base/acid addition are not modelled.

* `alpha` (g P/g X) growth-associated, `beta` (g P/g X/h) non-growth-associated product formation: growth-linked product (alpha > 0, beta = 0), secondary metabolite (alpha ~ 0, beta > 0), or mixed.
* **Mass-based yield** reported as `yp_s_mass = (P_end V_end - P0 V0) / (S0 V0 + Sf (V_end - V0) - S_end V_end)` (g/g), i.e. product formed per substrate consumed including the feed. This is the fed-batch-correct version of Part A's concentration Yp/s.

## B3. Numerical method
Classical **RK4** on the state vector. Because substrate dynamics are *stiff* when S -> 0 with high cell density (small Ks), each output step `dt` is divided
into internal RK4 sub-steps of size `h = 0.3 / lambda_local` (lambda_local = local rate scale from the substrate, maintenance, dilution, growth and death terms;
at most 300 000 sub-steps per request, otherwise HTTP 400). Output is sampled every `dt` (<= 2000 points). State is clamped at >= 0.
Verified invariants (unit tests): v1 equivalence, exact closed forms for death, maintenance, dilution/volume, Luedeking-Piret, repression, and the
fed-batch mass balance `X V gain = Yxs * substrate consumed` (kd = ms = 0) to < 0.5 % even in a stiff case. Known limits: the feed switching on inside a step adds an O(dt) error;
state clamping can create at most ~0.5 % mass-balance error in extreme transients.

## B4. Parameters (units and meaning)
Defaults are the **neutral model** (T and pH at their optimum, no inhibition, no lag, no death, no maintenance, beta = 0, batch).

| Parameter | Unit | Default | Meaning |
|---|---|---|---|
| `mu_opt` | 1/h | 0.45 | maximum specific growth rate at optimal T, pH, non-limiting substrate and oxygen |
| `ks` | g/L | 2.5 | substrate half-saturation constant (Monod/Haldane) |
| `ki` | g/L | - | substrate inhibition constant (Haldane); null = no inhibition |
| `k_o` | % air sat. | 0.0 | oxygen half-saturation constant (dual Monod); 0 = oxygen never limits |
| `t_min` | deg C | 5.0 | Rosso minimum temperature for growth |
| `t_opt` | deg C | 30.0 | Rosso optimum temperature |
| `t_max` | deg C | 45.0 | Rosso maximum temperature for growth |
| `ph_min` | pH | 3.0 | Rosso minimum pH for growth |
| `ph_opt` | pH | 5.5 | Rosso optimum pH |
| `ph_max` | pH | 8.0 | Rosso maximum pH for growth |
| `lag_h` | h | 0.0 | Baranyi lag time lambda (physiological state h0 = mu_opt * lag); 0 = no lag |
| `kd` | 1/h | 0.0 | specific death/decay rate |
| `ms` | g S/g X/h | 0.0 | maintenance coefficient (substrate used for maintenance) |
| `y_xs` | g/g | 0.5 | biomass yield on substrate for growth (true yield) |
| `alpha` | g P/g X | 0.35 | growth-associated product coefficient (Luedeking-Piret) |
| `beta` | g P/g X/h | 0.0 | non-growth-associated product coefficient (Luedeking-Piret) |
| `kr` | g/L | - | catabolite-repression constant: product formation scaled by Kr/(Kr+S); null = no repression |
| `x0` | g/L | 1.0 | initial biomass |
| `s0` | g/L | 25.0 | initial substrate |
| `p0` | g/L | 0.0 | initial product |
| `v0` | L | 10.0 | initial working volume |
| `feed_mode` | - | none | none (batch) | constant | exponential |
| `feed_f0` | L/h | 0.0 | feed rate (constant) or initial feed rate F0 (exponential: F = F0 exp(feed_mu (t - t_start))) |
| `feed_sf` | g/L | 0.0 | substrate concentration of the feed |
| `feed_mu` | 1/h | 0.0 | exponential feed rate constant (set specific growth rate) |
| `feed_start_h` | h | 0.0 | time at which feeding starts |
| `v_max` | L | - | feeding stops once the working volume reaches v_max; null = no limit |
| `temperature` | deg C | - | constant temperature (null = t_opt); overridden by a profile / measured readings |
| `ph` | pH | - | constant pH (null = ph_opt); overridden by a profile / measured readings |
| `dissolved_oxygen` | % air sat. | 100.0 | constant dissolved oxygen; overridden by a profile / measured readings |
| `duration_hours` | h | 24.0 | simulated time |
| `dt` | h | 0.5 | RK4 step |

Input precedence for `/v2/simulate/`: **defaults < preset < measured batch readings < explicit request values**. An explicit constant `temperature`/`ph` overrides
a preset or readings profile for that variable. `clear: ["ki","kr","v_max","temperature","ph"]` resets optional values to null (for clients that drop JSON nulls).

## B5. Presets (literature-style, NOT fitted)
The values below are **textbook orders of magnitude** for each organism/process (e.g. Rosso cardinal values of the right size, mu_opt 0.1-0.7 1/h, Yxs 0.1-0.5 g/g,
maintenance 0.02-0.04 g/g/h). They were chosen/tuned so the simulated curves are plausible; they are **not fitted to any dataset** and not validated against
real runs. Use them as demonstrations of model behaviour, not as predictions. Known simplifications: no product (ethanol) inhibition, no acetate overflow for
*E. coli*, no pellet/morphology or oxygen-transfer (kLa) model for *Penicillium*; DO is an input, not a state.

**Yeast / ethanol (batch)** (`yeast_ethanol_batch`): Anaerobic-like glucose to ethanol batch. Growth-associated ethanol (alpha ~ Yp/x), small non-growth term, Haldane substrate inhibition at high glucose. No ethanol inhibition is modelled.

| Parameter | Value | Unit |
|---|---|---|
| `mu_opt` | 0.4 | 1/h |
| `ks` | 1.0 | g/L |
| `ki` | 150.0 | g/L |
| `k_o` | 0.5 | % air sat. |
| `t_min` | 5.0 | deg C |
| `t_opt` | 33.0 | deg C |
| `t_max` | 45.0 | deg C |
| `ph_min` | 2.0 | pH |
| `ph_opt` | 5.0 | pH |
| `ph_max` | 8.0 | pH |
| `lag_h` | 1.5 | h |
| `kd` | 0.005 | 1/h |
| `ms` | 0.02 | g S/g X/h |
| `y_xs` | 0.1 | g/g |
| `alpha` | 4.2 | g P/g X |
| `beta` | 0.03 | g P/g X/h |
| `kr` | - | g/L |
| `x0` | 0.5 | g/L |
| `s0` | 100.0 | g/L |
| `p0` | 0.0 | g/L |
| `v0` | 1000.0 | L |
| `feed_mode` | none | - |
| `temperature` | 30.0 | deg C |
| `ph` | 5.0 | pH |
| `dissolved_oxygen` | 20.0 | % air sat. |
| `duration_hours` | 30.0 | h |
| `dt` | 0.5 | h |

Result with these values (computed by the solver, not measured): final X 9.6 g/L, final P 48.19 g/L, final V 1000.00 L, Yp/s(mass) 0.4819, peak mu 0.321 1/h.

**E. coli / recombinant protein (fed-batch, exponential feed)** (`ecoli_protein_fedbatch`): Defined-medium glucose batch phase, then exponential glucose feed holding mu below the acetate-overflow threshold. Mostly growth-associated protein; oxygen via DO cascade.

| Parameter | Value | Unit |
|---|---|---|
| `mu_opt` | 0.65 | 1/h |
| `ks` | 0.05 | g/L |
| `ki` | 200.0 | g/L |
| `k_o` | 0.5 | % air sat. |
| `t_min` | 8.0 | deg C |
| `t_opt` | 40.0 | deg C |
| `t_max` | 48.0 | deg C |
| `ph_min` | 4.2 | pH |
| `ph_opt` | 7.0 | pH |
| `ph_max` | 9.2 | pH |
| `lag_h` | 0.5 | h |
| `kd` | 0.005 | 1/h |
| `ms` | 0.04 | g S/g X/h |
| `y_xs` | 0.45 | g/g |
| `alpha` | 0.06 | g P/g X |
| `beta` | 0.002 | g P/g X/h |
| `kr` | - | g/L |
| `x0` | 0.2 | g/L |
| `s0` | 10.0 | g/L |
| `p0` | 0.0 | g/L |
| `v0` | 10.0 | L |
| `feed_mode` | exponential | - |
| `feed_f0` | 0.025 | L/h |
| `feed_sf` | 500.0 | g/L |
| `feed_mu` | 0.12 | 1/h |
| `feed_start_h` | 8.0 | h |
| `v_max` | 20.0 | L |
| `temperature` | 37.0 | deg C |
| `ph` | 7.0 | pH |
| `dissolved_oxygen` | 30.0 | % air sat. |
| `duration_hours` | 30.0 | h |
| `dt` | 0.25 | h |

Result with these values (computed by the solver, not measured): final X 46.1 g/L, final P 3.62 g/L, final V 12.71 L, Yp/s(mass) 0.0316, peak mu 0.582 1/h.

**Penicillium / penicillin (fed-batch, pH shift, non-growth-associated)** (`penicillium_penicillin_fedbatch`): Slow filamentous growth phase at pH 6.5, then a pH shift to 7.2 and a constant glucose feed. Penicillin is a secondary metabolite: beta-dominant (non-growth-associated) with glucose catabolite repression.

| Parameter | Value | Unit |
|---|---|---|
| `mu_opt` | 0.16 | 1/h |
| `ks` | 0.3 | g/L |
| `ki` | 120.0 | g/L |
| `k_o` | 5.0 | % air sat. |
| `t_min` | 10.0 | deg C |
| `t_opt` | 27.0 | deg C |
| `t_max` | 37.0 | deg C |
| `ph_min` | 3.0 | pH |
| `ph_opt` | 6.5 | pH |
| `ph_max` | 8.5 | pH |
| `lag_h` | 6.0 | h |
| `kd` | 0.003 | 1/h |
| `ms` | 0.02 | g S/g X/h |
| `y_xs` | 0.5 | g/g |
| `alpha` | 0.0 | g P/g X |
| `beta` | 0.006 | g P/g X/h |
| `kr` | 1.0 | g/L |
| `x0` | 0.5 | g/L |
| `s0` | 20.0 | g/L |
| `p0` | 0.0 | g/L |
| `v0` | 10.0 | L |
| `feed_mode` | constant | - |
| `feed_f0` | 0.012 | L/h |
| `feed_sf` | 300.0 | g/L |
| `feed_start_h` | 40.0 | h |
| `v_max` | 14.0 | L |
| `temperature` | 25.0 | deg C |
| `ph` | 6.5 | pH |
| `dissolved_oxygen` | 40.0 | % air sat. |
| `duration_hours` | 200.0 | h |
| `dt` | 1.0 | h |

Profiles (`[t_h, value]`): `ph` = [[0, 6.5], [60, 6.5], [64, 7.2], [200, 7.2]]; `temperature` = [[0, 25.0], [200, 25.0]]

Result with these values (computed by the solver, not measured): final X 14.7 g/L, final P 11.53 g/L, final V 11.92 L, Yp/s(mass) 0.1772, peak mu 0.123 1/h.

## B6. Linking the model to measured data (Part A readings)
With `batch_id` and the batch's readings present (`use_readings`, default true) the server sets:
`X0 = OD600(first) x 0.4` g/L (or the batch's biomass field if OD600 is missing), `S0 = glucose(first)`, `P0 = product(first)`, `V0 = volume(first)`,
`duration = last reading time`, and **T, pH and DO profiles from the readings** (piecewise-linear). The response contains `measured` (time, X from OD600 x 0.4, S, P, T, pH, DO) which both apps
overlay as dots on the simulated curves, and `fit` = RMSE (g/L) between the simulation (interpolated to the reading times) and the measurements for X, S and P.
RMSE is a descriptive goodness-of-fit number only: parameters are **not** estimated from the data (no fitting is done), so with preset or default parameters a large RMSE is expected.
Without readings the batch's current fields are used (`inputs_source: "batch_fields"`).

## B7. Verification
`backend/intelligence/test_twin_v2.py` (32 tests): hand-computed Rosso values, Haldane optimum, dual-Monod, Baranyi (a(0) and extrapolated lag), v1 equivalence, closed forms for death /
maintenance / constant and exponential feed / v_max / Luedeking-Piret / repression, fed-batch mass balance (normal and stiff), T/pH profile effects, preset physics (yeast Yp/s below the 0.511 g/g
Gay-Lussac maximum, E. coli mu following the exponential feed constant, penicillin beta-dominant with pH shift), API validation, presets, readings overlay + RMSE.
Android `TwinV2BodyTest` (request building, preset-diff, validation) and web jsdom checks cover the clients.
