# Batch lifecycle

```
Planned -> Prepared -> Running -> Completed -> Downstream -> Released
```

"Running" is stored as `active` (kept so existing data and clients keep working). **Paused** and **Aborted** are side states of
the run. Everything below is enforced on the server (`backend/batches/lifecycle.py`), for every client.

| Step | Permission | Who (seeded roles) | Gate (reasons are returned as `blocked_by`) |
|---|---|---|---|
| Planned -> Prepared | `batch.operate` | Operator | the five upstream records exist |
| Planned/Prepared -> Running | `batch.operate` | Operator | the five upstream records exist |
| Running <-> Paused, any open state -> Aborted | `batch.operate` | Operator | - |
| Running/Paused -> Completed | `batch.complete` | Engineer | - (KPIs freeze, data locks) |
| Completed -> Downstream | `downstream.record` | Operator | - |
| Downstream -> Released | `batch.release` | QC Analyst | every sample QC verified or rejected with a reason, all four downstream steps recorded, final product QC entered |
| Completed -> Running, Downstream -> Completed (reopen) | `batch.reopen` | Admin | - |

* No skipping ahead and no other way back; **Released is final**. A new batch can only be created Planned (or imported as history).
* Admin never holds the QC duties (`qc.verify`, `sample.reject`, `product_qc.enter`, `batch.release`): segregation of duties.
* Completed, Downstream and Released all keep the data locked and the KPIs frozen; only a reopen unfreezes them.
* `GET /api/batches/<id>/lifecycle/` returns the stepper (steps, current step, and for each next step: permitted for me? blocked by what?).
* New permission codes: `upstream.record`, `downstream.record`, `sample.reject`, `product_qc.enter`, `batch.release`
  (migration `core/0010` adds them to the seeded roles; existing codes are unchanged).

## Upstream records (gate for Prepared and Running)

`GET /api/batches/<id>/upstream/` returns the checklist (`ready`, `missing`, `editable`) and the records. Each record is written with
`PUT /api/batches/<id>/upstream/<name>/` (`upstream.record`, Operator), only while the batch is Planned or Prepared.

| name | what is stored |
|---|---|
| `media` | medium name and components, each with quantity, unit and a **raw-material lot number** (required) |
| `sterilisation` | temperature, hold time, **F0** (calculated as hold x 10^((T-121.1)/10) unless a measured value is supplied; `f0_source` says which), time |
| `seed-train` | parent batch **or** seed ID (not both missing), inoculum volume, OD600, age |
| `calibration` | one per probe (`ph` or `do`): buffer values and date (pH 0-14 low<high; DO zero and span) |
| `strain` | cell bank ID and passage number |

## Downstream, yield cascade, product QC and release

All quantities are **grams of product**. The cascade starts from what the fermenter holds (frozen titre x working volume) and shows
what is left after each step. Step yield = output / input x 100 and is calculated, never typed. Overall recovery = packaged quantity / fermenter
quantity, and is **null until all four steps are recorded**.

| Endpoint | Permission | Rule |
|---|---|---|
| `GET /batches/<id>/downstream/` | `batch.view` | cascade, stages, product QC, `release_blockers`, `ready_to_release` |
| `PUT /batches/<id>/downstream/<harvest\|separation\|purification\|formulation>/` | `downstream.record` | only while Downstream; steps in order; output <= input (yield <= 100 %); input <= what the previous step delivered (Harvest: <= fermenter quantity); a later step's input must stay <= this output |
| `PUT /batches/<id>/product-qc/` | `product_qc.enter` | purity 0-100 %, potency value and unit; only while Downstream |
| `POST /batches/<id>/samples/<sid>/reject/` | `sample.reject` | a reason is required; replaces a verification (and verifying replaces a rejection); not after Release; a rejected sample is excluded from live KPIs |
| `GET /batches/<id>/trace/` | `batch.view` | product -> downstream run -> batch -> seed (parent batch lineage) -> media lots -> strain; each node has a `ref` (`batch`, `lot`, `cellbank`) the apps turn into a link; lots and cell banks list the other batches that used them |

Release (`PATCH status=released`, `batch.release`, QC only) is refused with `blocked_by` until every sample is QC verified or rejected, the
four downstream steps and the final product QC exist. The releasing user and time are stored on the batch.
`GET /batches/<id>/report.pdf` now also contains the upstream records, the downstream table with the cascade chart and overall recovery,
final product QC and release status (a batch that is not released is marked as a draft), and the traceability table.

Demo data (`seed_demo`): FERM-2026-005 is Planned with an incomplete checklist (shows the Start gate), FERM-2026-009 is in Downstream
with two steps recorded, FERM-2026-010 is fully processed, verified and Released.
