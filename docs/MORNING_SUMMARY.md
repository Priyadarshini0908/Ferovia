# Morning summary (night of 20 Dec 2026, branch `polish`)

Everything below is on the `polish` branch only. Nothing was pushed to `main`, nothing merged, no live data changed, the live negative-login suite was not run, the phone was not touched.

## What I did (all committed and pushed to `polish`)
1. **The four queued items.**
   * SCE-001 sample (t = 24 h, substrate 32 g/L, product 23 g/L): it is **live data, so I did not change it**. Decision: delete it, not invent a value (the substrate cannot rise from 0.2 to 32 g/L in a batch run; 23 g/L product from 20 g/L substrate is impossible). Proven on a scratch copy of the pre-lifecycle backup: before, Yp/s and Yx/s were empty ("check data"); after deleting that row, titre 8.9 g/L, Yp/s 0.449, Yx/s 0.164. Added a read-only check, `python manage.py audit_samples [BATCH-CODE]`, with tests; on the backup it flags SCE-001 (sample 7005) and nothing else.
   * README and docs describe the lifecycle, the three clients, the Analysis tab, the ML model and real test numbers; no FermentIQ (also removed from the API schema title, settings, `.env.example` and the older docs), no old APK QR in the README or release docs; `docs/qr/ferovia-apk-qr.png` and `scripts/make_qr.py` still exist (see decisions).
   * `docs/SCIENCE.md` has a References section: Monod 1949, Luedeking-Piret 1959, Rosso et al. 1993, Pirt 1965, each with title, journal, year and DOI where one exists. Not cited, and said so in the file: the preset parameter values, the theoretical yields, the Runge-Kutta method, the AFIE alert bands.
   * Seed/demo data: already clean (`@ferovia.local`, `+1 555 010 010x`). The only real personal address is **user #6 in the live database** (a Gmail account with phone and name). I did not touch it.
2. **Repo cleanup**: removed the unused Flutter `TwinScreen`, `scripts/vector_to_svg.py`, two empty placeholder folders. Unsure, left alone, listed under decisions.
3. **Code-review sweep**: no TODO/FIXME, no commented-out code, no debug prints in app code. Long functions listed under "still left".
4. **Parity**: `docs/FEATURE_PARITY.md` (table both ways). No gap was small enough to fix safely.
5. **Tests added**: `batches/test_validation_edges.py` (15), `batches/test_data_checks.py` (3), 3 more ML endpoint tests. Coverage of the lifecycle/downstream/upstream/ML modules was 96 % in a real run (214 tests in `batches` and `intelligence`; uncovered lines are error branches).
6. **Flutter**: `test/settings_account_test.dart` (7 tests: My account blocks, permission list, sign-out, About, Users/Roles pages, splash).
7. **ML model card**: re-ran the whole evaluation (fresh, 6,000 simulated batches, nothing saved, served model untouched) and added a dated table next to the v1.0 numbers. Conclusions unchanged: hold-out R² 0.94 (titre) / 0.97 (Yp/s) on simulated data; negative R² on unseen organisms and on the app's own demo batches; not for release decisions.
8. `docs/CODE_MAP.md` updated; 9. `docs/VIVA_PREP.md` written.

## Test numbers (all from real runs tonight, on `polish`)
| Suite | Result |
|---|---|
| Backend pytest (`run_tests.ps1 backend`) | **552 passed**, 0 failed |
| Login suite (`login-tests.js`, local backend) | **454 of 454 passed** |
| Selenium Python suite (local backend) | **658 passed, 2 skipped, 2 passed only on automatic rerun** (flaky, not hidden) |
| Flutter `flutter test` | **119 passed**; `flutter analyze` **no issues** |
| Appium smoke | **not run**: no emulator exists on this laptop and the only device is your phone |
| ML evaluation (fresh, not saved) | titre R² 0.9355, Yp/s R² 0.9668 on 600+ held-out simulated batches |
Note: the Selenium/login/backend runs were before the last small commit (API title text "Ferovia API"); I re-ran the one test that asserts that title (passes).

## Anything red
* **Android E2E (Kotlin app) on `main`**: full run after the README push: 395 passed, 2 failed, 3 skipped of 400, gate PASS. `TC_PROF_010` and `TC_PROF_011` (change password) fail in every run since the lifecycle work. My manual targeted run (4 tests: 2 failed) shows a FAIL gate; I kept it. The failure screenshot shows the form saying "New passwords do not match" with the form below the fold. Likely a layout shift in the Kotlin Profile screen. Not fixed: no emulator to verify. `TC_NOTIF_012`, `TC_REG_P0_008`, `TC_TWIN_013` pass in some runs and fail in others. **Correction**: earlier I called Android E2E "green"; the gate passes but these tests fail.
* The Kotlin app is not adapted to the lifecycle gates.

## Decisions I need from you
1. **Live SCE-001 sample**: delete it (as admin: web, Batches, SCE-001, Samples tab, the t = 24 h row, Delete). I will not do live writes.
2. **Live user #6** has a real Gmail address and phone: change it in Settings, Users and employees, or tell me to leave it.
3. **Old APK QR**: the web login page and `web/img/ferovia-apk-qr.png` still point at the old Kotlin APK (release v1.0.0). I left it because Selenium tests assert it. Options: replace with the Flutter build, or remove QR plus the tests together.
4. **Delete or keep** (unsure): `docs/WHERE_I_STOPPED.md` (now marked historical), `docs/APPIUM_FAILURE_ANALYSIS.md`, `docs/REQUIREMENTS_COVERAGE.md`, `docs/PHONE_INSTALL.md`, `scripts/build_apk.ps1` (Kotlin era), `docs/qr/ferovia-apk-qr.png`, `scripts/make_qr.py`, the tracked `Vulnerability Test Results/` (31 generated files).
5. Retire or fix the Kotlin app and its 400-test Appium suite?
6. Merge `polish` into `main` after review. Live batch count check from earlier: Home "Total batches" card (any role) should read **26** (24 from the backup plus the two demo batches seed_demo adds).

## Still left
* Long functions not refactored (risk): `ml/train_model.py main` (151 lines), `intelligence/afie.py evaluate_telemetry` (148), `batches/report.py build_report` (117), `report_lifecycle.sections` (104), `digital_twin.simulate_monod_rk4` (102), `seed_demo.handle` (102); `web/app.js` is one 1,677-line file.
* Flutter parity gaps (envelope chart and glossary, organism/date filters, batch CSV import, organism presets editor), web alert pop-up setting.
* The served ML model (v1.0) was not retrained.
* Alert thresholds and Sample defaults Settings sections do not exist.
* Item 11 (extra improvement): I did not start a new feature; the weakest parts are the Kotlin app and the missing server-side guard against impossible samples (only a read-only audit exists). I chose not to change write behaviour unattended.

Where I stopped: items 1 to 10 done, item 10 minus the Appium smoke run; item 11 not started beyond the above.
