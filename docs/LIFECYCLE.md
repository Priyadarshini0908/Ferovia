# Batch lifecycle

```
Planned -> Prepared -> Running -> Completed -> Downstream -> Released
```

"Running" is stored as `active` (kept so existing data and clients keep working). **Paused** and **Aborted** are side states of
the run. Everything below is enforced on the server (`backend/batches/lifecycle.py`), for every client.

| Step | Permission | Who (seeded roles) | Gate (reasons are returned as `blocked_by`) |
|---|---|---|---|
| Planned -> Prepared | `batch.operate` | Operator | upstream records complete (Phase 2) |
| Planned/Prepared -> Running | `batch.operate` | Operator | upstream records complete (Phase 2) |
| Running <-> Paused, any open state -> Aborted | `batch.operate` | Operator | - |
| Running/Paused -> Completed | `batch.complete` | Engineer | - (KPIs freeze, data locks) |
| Completed -> Downstream | `downstream.record` | Operator | - |
| Downstream -> Released | `batch.release` | QC Analyst | samples verified or rejected, final product QC (Phase 3) |
| Completed -> Running, Downstream -> Completed (reopen) | `batch.reopen` | Admin | - |

* No skipping ahead and no other way back; **Released is final**. A new batch can only be created Planned (or imported as history).
* Admin never holds the QC duties (`qc.verify`, `sample.reject`, `product_qc.enter`, `batch.release`): segregation of duties.
* Completed, Downstream and Released all keep the data locked and the KPIs frozen; only a reopen unfreezes them.
* `GET /api/batches/<id>/lifecycle/` returns the stepper (steps, current step, and for each next step: permitted for me? blocked by what?).
* New permission codes: `upstream.record`, `downstream.record`, `sample.reject`, `product_qc.enter`, `batch.release`
  (migration `core/0010` adds them to the seeded roles; existing codes are unchanged).
