# Demo checklist (one page)

**Before you start (5 min before):** open the live site once so the free Render server wakes up (the first request after idle takes 30-60 s):
https://priyadarshini0908.github.io/Ferovia/ . Phone: open the Ferovia app once on Wi-Fi. Passwords are the environment values you set on Render
(`SEED_ADMIN_PASSWORD`, `SEED_OPERATOR_PASSWORD`, `SEED_VIEWER_PASSWORD`); they are not in the repository.

| Login | Role | Use it for |
|---|---|---|
| `admin@ferovia.local` | Admin | the walk-through; everything except verifying samples |
| `engineer@ferovia.local` | Process Engineer | Analysis tab (simulator, AFIE, ML), create/edit batch |
| `operator@ferovia.local` | Process Operator | readings, upstream records, downstream steps |
| `qc@ferovia.local` | QC Analyst | verify/reject samples, product QC, release |

## Order (about 8 minutes)
1. **Sign in as Admin (web, then phone).** Home shows your five most urgent tasks and "View all 7 tasks"; the Alerts badge shows **2**.
2. **Batches.** Six batches, one per lifecycle stage: FERM-2026-005 Planned, -008 Prepared, -001 Running, -003 Completed, -009 Downstream, -010 Released. Say: "the stepper on every batch is the lifecycle".
3. **FERM-2026-001 (Running), Overview.** Clean headline batch: Yp/s 0.41, 80 % of theoretical, no data warning, phase Stationary. Open **Alerts**: two Critical alerts (temperature 33.2 C against 30.0, pH 3.90 against 5.0). Say: "many out-of-range readings, one open alert per variable: that is AFIE Layer 1 de-duplication and hysteresis".
4. **FERM-2026-001, Process tab.** Upstream records, readings, samples (jump bar). **Analysis tab** (Admin or Engineer): Kinetic Simulator pre-filled from the batch, AFIE, "Predict with ML".
5. **FERM-2026-003 (Completed), Overview.** The one deliberately flagged batch: product recorded 1.7 times too high, so Yp/s 1.19 is above the theoretical 1.07 and the app says "check the data". Say: "the system refuses to trust impossible numbers".
6. **FERM-2026-009 (Downstream) as Operator.** Downstream tab: harvest, separation, purification, formulation record the yield cascade.
7. **FERM-2026-010 (Released) as QC.** Downstream tab: product QC, traceability chain (product, downstream, batch, seed train, media lots, strain), **Report** (PDF). Release was blocked until every sample was verified or rejected.
8. **Gates.** As Operator open a Planned batch: no Release button. As QC: Admin cannot verify samples (segregation of duties). **Settings** shows only what that role may open (Users, Roles, Organism presets, Alert thresholds, Sample defaults).
9. **Phone parity:** repeat steps 1-3 on the phone; same data, same rules.

## Say this about the known limits (honest answers)
* **Data is synthetic**: generated from published-style organism parameters, not a real plant. Parameters are textbook defaults, not fitted to a strain.
* **Simulator** is batch mode only (one limiting substrate, constant volume); no fed-batch, no oxygen transfer model.
* **AFIE**: only Layer 1 (organism-aware ranges, hysteresis, de-duplication, phase detection). Layers 2 and 3 are future work.
* **ML model** is trained on the simulator; it does not transfer to an unseen organism. AI suggestions are advisory and change nothing.
* **No live sensor stream** (readings are typed, CSV or API); ESP32 + MQTT is future work.
* **Free hosting**: the first request after idle is slow; the Render database has no backups.
* **Kotlin app** (`app/`) is the first version and was not adapted to the lifecycle; the phone app is the Flutter app. Its Appium suite (398 cases) still runs in CI.
* Your own live batch SCE-001, if still present, is a seventh batch.
