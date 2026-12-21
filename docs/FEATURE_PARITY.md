# Feature parity: Flutter app and web app

Checked by reading both code bases on 2026-12-20 (screens, controllers, test ids); the Kotlin app (`app/`) is not part of this table (see README, Limitations).
"Yes" means the feature exists and has tests in that client.

| Feature | Flutter | Web |
|---|---|---|
| Sign in, forced new password on first sign-in, sign out | Yes | Yes |
| Home with the task list of your role | Yes | Yes |
| Dashboard KPIs, status chart, temperature/pH/DO charts | Yes | Yes |
| Golden-batch envelope chart per organism and the Glossary dialog | **No** | Yes |
| Batch list: search, status filter | Yes | Yes |
| Batch list: organism filter and created-from/to date filter | **No** | Yes |
| Create and edit batch (organism preset fills the ranges) | Yes | Yes |
| Import batches from CSV | **No** | Yes |
| Lifecycle stepper and the lifecycle buttons (Prepare, Start, Pause, Complete, Downstream, Reopen, Abort) | Yes | Yes |
| Upstream records: media, sterilisation F0, seed train, probe calibration, strain | Yes | Yes |
| Readings: add by hand, import CSV, live chart | Yes | Yes |
| Samples: add, edit, QC verify, QC reject with reason, delete, import CSV | Yes | Yes |
| Downstream steps, yield cascade, final product QC, release with blockers | Yes | Yes |
| Traceability chain and PDF report | Yes | Yes |
| Analysis tab: Kinetic Simulator, AFIE, AI recommendation, ML prediction | Yes | Yes |
| Alerts: list, severity filter, acknowledge, unread badge | Yes | Yes |
| Settings: My account (employee ID in the header, training, signature, activity, permissions; no ID badge) | Yes | Yes |
| Settings: Users and employees (add, designation, employee ID, deactivate, reset password) | Yes | Yes |
| Settings: Roles and permissions | Yes | Yes |
| Settings: Organism presets editor | Yes | Yes |
| Settings: alert pop-ups on/off | Yes | **No** |
| Dark/light theme, sync indicator | Yes | Yes |
| Alert thresholds and Sample defaults sections (views of the organism records) | Yes | Yes |

## Gaps left on purpose
Each needs more than a small, safe change (new screens plus tests): the Flutter envelope chart and glossary, the Flutter organism/date filters and batch CSV import, the Flutter organism presets editor,
and the web alert pop-up preference (browsers have no equivalent of the in-app pop-up). Pick them up in this order of value for a demo: organism presets editor, envelope chart, filters.
