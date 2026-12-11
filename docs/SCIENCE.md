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
