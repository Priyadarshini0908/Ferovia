# Morning summary: 18 to 19 December 2026 (times IST)

Backup before any of this: tag **`demo-safe-v6`** (on `6922e78`, pushed). To go back to it: `git revert` the three work commits below (newest first), or check the tag out.

## Live backend outage 00:07 to 02:10 IST (resolved; not caused by tonight's push)

From **00:07 IST** the live backend answered **502** (`x-render-routing: no-deploy`) for about 2 hours. Render's own status page had an open incident since **23:01 IST**: "Free services not spinning up and delayed deploys" (all regions, free tier; still listed as open at 02:15).
Why I believe it was not my push: the version pushed at 22:42 ran fine for 85 minutes, through the full Appium and Selenium runs; the only pushes after that changed documentation only; and the failure matches what Render describes (an idle free service that cannot start again).
I did not revert (a revert would not fix a platform fault). At 01:57 I pushed one more documentation-only commit, which made Render start a fresh deploy; the backend answered 200 again at **02:10**. I cannot tell whether the redeploy or Render's recovery brought it back.
After recovery (02:10 to 02:16): health 200, CORS for the Pages origin OK, the new endpoints answer 401 without a token, and the **Selenium suite on the live Pages site and live backend passed again** (run 50384049049).
Lesson for the demo: the free Render service sleeps when idle, so open the site once a few minutes before you present.

## What is done and pushed to `main` (22:42, commits `4c2b2ea`, `dd91544`, `f95b627`)

| Area | What |
|---|---|
| **Flutter app** (`flutter_app/`) | Login with token refresh, role-driven screens (by permission code), Dashboard, Batches (search, status chips, **create and edit**, detail with charts), readings (manual + CSV), lab samples with QC verify, KPIs, Alerts with acknowledge and badge, Kinetic Simulator (base model, presets), AFIE and AI advice, PDF report download, 5-second sync, dark/light theme, skeleton loaders, pull-to-refresh, page transitions. Test ids (Keys + Semantics identifiers) reuse the Kotlin app's names. |
| **New Profile page** | Gradient header with initials avatar, role badge, department; digital ID badge with **QR code** of the employee ID; four stat cards; training and certificates (red EXPIRED chip and a warning banner); **drawn digital signature** (saved to your account, shown under QC-verified samples and in the PDF report); recent activity; permission chips (green allowed, grey lock not); dark/light switch; notification preferences; app version. |
| **Settings (Admin, `user.manage`)** | Employees: add (one-time temporary password shown once), role, employee ID, active/inactive, reset password, certificates. Roles: add a role, tick permissions. |
| **Backend (additive only)** | New tables (migration `core/0009`): certifications, signatures, activity log. New endpoints: `/api/auth/certifications/`, `/signature/`, `/activity/`, `/stats/`, `/api/batches/<id>/samples/<sid>/signature/`. Activity log is a middleware that records successful actions and can never fail a request. Existing permission codes and routes are unchanged. |
| **ML** | `ml/train_model.py`; RandomForest (final titre, Yp/s) and IsolationForest; `POST /api/ml/predict/` (needs `ai.recommend`); model card `docs/ML_MODEL.md`. |

## Checks run before the push (all on this PC unless noted)

| Check | Result |
|---|---|
| Backend pytest (whole suite) | **463 passed** (428 existing, 20 for certificates/signature/activity, 15 for ML) |
| Flutter widget and logic tests | **71 passed**, `flutter analyze` no issues |
| Flutter debug APK build | OK (`flutter_app/build/app/outputs/flutter-apk/app-debug.apk`) |
| Kotlin app debug build | OK (the Kotlin app was not changed) |
| GitHub: Security Review (on the push) | success |
| GitHub: Selenium login suite (new backend code, CI-local server) | success |
| GitHub: Web CI/CD, Selenium on the **live** Pages site + live backend | success (started by me after the deploy, 22:49) |
| Live site after deploy | new version up at 22:45; health 200; login with wrong password 401; CORS for the Pages origin OK; new endpoints answer 401 without a token |
| GitHub: Android E2E (Appium), full suite, run on the push (22:42) | gate **FAIL**: 382 of 400 passed, 15 failed (critical failures 5.61 % against the 5 % limit). 11 of the 15 also failed in the nightly run of 18 Dec 02:36 (before any of tonight's changes): twin result checks, offline, add/cancel, landscape. The other 4 (alert badge and mark-read, change password) were most likely interference: that run overlapped with my own live Selenium runs and with a Render restart |
| GitHub: Android E2E (Appium), full suite again, alone (23:19) | gate **PASS**: 385 of 400 passed, 12 failed (the 11 old ones plus `test_old_password_rejected`) |
| GitHub: Android E2E (Appium), only TC_PROF_010 and TC_PROF_011 (00:06) | both **passed**, so that failure is a timing flake under full load, not a regression |

## What is NOT done or NOT verified (please read)

* **The Flutter app has not been installed on your vivo phone since phase 1.** After you said it was reconnected, `adb devices` showed nothing all night (also not in Windows device list). Phases 2 to 4 (the whole new design, Profile, Settings) are therefore **tested only with widget tests and built, never seen on the phone**. Replug the cable, unlock the phone, accept the USB debugging prompt, then see "Run it" below. Expect small visual fixes.
* **The Admin screens and the signature were not tried against the live server with a real login** (I do not have your passwords and did not extract them). They are covered by backend tests, by Flutter tests against a fake server, and by the live Selenium run (which exercises the web app, not the Flutter app).
* Certificates are managed by an Admin only (an employee sees their own). That was my reading of "proper role permissions" without adding a new permission code; say if you want a different rule.
* Activity counts for samples, alerts and reports start from the moment this version went live (earlier actions were not logged). "Batches" and "samples verified" are counted from the data itself.
* Not built in Flutter: simulator extended-model and what-if (the Kotlin app does not have them either), batch photo upload, batch delete, organism and alert-threshold editing, push notifications. The "New-alert message" preference only controls a message while the app is open.
* **ML honesty:** hold-out scores on simulated data are good (titre R² 0.90, Yp/s R² 0.96), but on the app's own 16 batches they are poor (titre R² -1.01, Yp/s R² -0.18; those batches are synthetic demo curves, not measurements) and on an organism the model has not seen they are worse than guessing the average. The anomaly detector catches some injected faults (product failure 100 %, low biomass yield 90 %) and misses mild ones (about 9 %), with 6.5 % false alarms. Full numbers in `docs/ML_MODEL.md`. The model is a stand-in for the simulator, not a forecast of real fermentations.
* The nightly Appium run already failed its gate on 17 and 18 Dec (before tonight) with the same group of about 11 tests (simulator result checks, offline, landscape, add/cancel); `Ferovia - All Tests` failed on its scheduled runs those days too. I did not fix those tonight; they are not caused by the changes above.

## What you must check

1. Plug in the phone and install the new Flutter build (below). Walk through: login, Dashboard, a batch, Profile (scroll the whole page), draw a signature, Settings as Admin, dark/light switch.
2. Log in as the QC account, verify a sample after saving a signature: the signature should appear under the sample and in the downloaded PDF report.
3. As Admin, add a certificate with a past "valid until" for an employee and check the red EXPIRED chip on that employee's Profile.
4. Try `POST /api/ml/predict/` from the web API docs (as Admin or Engineer) with `{"batch_id": <id>}`.
5. Skim `docs/ML_MODEL.md` before you present it: the weak results are stated there on purpose.

## Run it: open the Flutter app in Android Studio

1. Android Studio > **File > Open** > `D:\First_Project\flutter_app` (the folder itself, not the repo root).
2. First time: **Settings > Plugins**: install **Flutter** (installs Dart), restart; **Settings > Languages & Frameworks > Flutter**: SDK path `D:\flutter`.
3. Wait for "Pub get" (or run `flutter pub get` in the Terminal tab). The pub cache is on D: (`PUB_CACHE=D:\flutter_pub_cache`), because C: is almost full.
4. Plug in the phone (USB debugging on), pick it in the device list at the top, press the green **Run** button. First build takes a few minutes.
5. Another server: **Run > Edit Configurations > Additional run args**: `--dart-define=API_BASE_URL=https://your-server/`
6. Without Android Studio: `flutter run -d <id>` or `flutter build apk --debug` (file under `flutter_app\build\app\outputs\flutter-apk\`). Tests: `flutter test`.

Details: `flutter_app/README.md`. ML retraining: `ml/README.md`.

---

# Earlier summary (16 December 2026)

## Pushed to `main` (23:11)

| Commit | What |
|---|---|
| `0e55b24` | `run_tests.ps1` (all suites, incl. Appium on a USB phone), `docs/CODE_MAP.md`, alert badge test fix, read-only live smoke, local-copy HTTPS skips |
| `e02b937` | "Ferovia - All Tests" now runs every suite itself and builds one combined report |

Before the push: backend 428 of 428, Android unit tests 36 of 36, Appium smoke on the V27 phone 41 of 41.
`ferovia.apk` on the release was not replaced.

## All Tests run (manual, finished 23:55, commit `e02b937`)

Run: https://github.com/Priyadarshini0908/Ferovia/actions/runs/49863849539
Download the artifact **`ferovia-all-test-reports`**: `Ferovia_Test_Report.xlsx` plus each suite's own Excel files.

| Suite | Total | Passed | Failed | Skipped | Not executed | Pass % |
|---|---|---|---|---|---|---|
| Selenium `login-tests.js` | 445 | 445 | 0 | 0 | 0 | 100 |
| Selenium (Python, live site) | 621 | 620 | 0 | 1 | 0 | 100 |
| Android (Appium, emulator) | 400 | 386 | 11 | 3 | 0 | 97.23 |
| Security Review | 544 | 464 | 1 | 0 | 79 | 99.78 |
| Load test cases | 35 | 13 | 8 | 0 | 14 | 61.9 |
| **Total** | **2045** | **1928** | **20** | **4** | **93** | **98.97** |

Load test (CI-local server on the GitHub runner, not Render):

| Scenario | Requests | RPS | Average (ms) | Min (ms) | Max (ms) | p95 (ms) | Error % |
|---|---|---|---|---|---|---|---|
| baseline | 12,380 | 200.17 | 383.67 | 3.03 | 7,474.08 | 738.1 | 0 |
| stress | 16,713 | 95.5 | 3,904.3 | 2.05 | 20,645.37 | 14,809.58 | 0 |
| spike | 8,735 | 103.11 | 2,418.63 | 1.68 | 29,719.1 | 18,167.23 | 0 |
| endurance | Not executed | | | | | | |

## Still failing

- **The run shows red** because of the Android test failures. The Android gate itself **passes**: 3 of 107 critical tests failed (2.8%, limit 5%).
- **Android (11):** `TC_CRUD_024`, `TC_NAV_040` (Cancel in the batch form); `TC_RESP_002`, `005` (landscape); `TC_TWIN_007`, `013`, `014` (simulator); `TC_OFF_001`, `002` (offline Dashboard); `TC_ERR_005`; `TC_NOTIF_012` (badge after a new alert).
  `TC_NOTIF_007` and `008` now pass. `TC_TWIN_013` did not fail in the run of 14 December.
- **Load (8):** all are response-time limits under stress and spike. Every baseline limit passed, with 0% errors.
- **Security (1):** `CONF-039`.

## Good to know

- The nightly All Tests run (10:30) now runs every suite, including the Python Selenium suite against the **live site**. Android also still runs on its own at 07:30.
- A run from All Tests does not update the Android or Selenium report pages on GitHub Pages; their own runs still do.
- The run also lists each suite's own artifacts. The combined one is `ferovia-all-test-reports`.

---

# Earlier: 14 December 2026

**The round 2 fixes are pushed and `ferovia.apk` is replaced** (7:31). After the last push (`7c9f596`) live Selenium passed 620 with 0 failures, all four roles signed in, and the new APK downloads from release v1.0.0.

## Know these before the demo

1. **Install the new `ferovia.apk` on the demo phone and try it before you present.** The same app code ran on the CI emulator (383 passed, 14 failed); it has not been tried on your phone. The old APK is kept as `dist/ferovia-old-backup.apk` on this PC.
2. **A blank "Substrate (name)" now saves as Glucose**, on the web and in the new APK.
3. **Keep the phone in portrait.** Two landscape tests still fail (Batches and Alerts).
4. **The Android run is still red, but much better:** 383 passed, 14 failed (96.47%). 6 of 107 critical tests failed (5.61%); the gate allows 5%.
5. **The load test has one real failure:** baseline p99 latency 5115 ms against a limit of 5000 ms. Stress, spike and endurance were not run.
6. **Wake the server before you present.** The free Render instance can take about 45 s to answer.
7. **Use one browser tab for the web app.** Two tabs renewing the sign-in at the same moment can sign you out.
8. **Scheduled runs will replace the "latest" results:** Android at 07:30 and All Test Reports at 10:30.

## Pushed to `main`

| Commit | What |
|---|---|
| `7aa60bc` | `login-tests.js`; `automation/` renamed to `appium-tests/`; load test Excel; login suite added to All Test Reports; web token-renewal fix; first round of Android test fixes |
| `5c2dc4a` | `login-tests.js`: retry a click when the page redraws |
| `bcfc516` | Load test reports only its own run's results |
| `fe7b13f` | Round 2: blank substrate name (app and web), rotation, unread-alert number, more Android test fixes |
| `7c9f596` | Selenium test updated: a blank substrate name now saves |

No backend, database or permission change. No test was deleted or skipped, and no gate was changed. The Android pytest time budget went from 45 to 55 minutes.

## Fixed automatically

- **Android tests:** the scroll helper gave up after one swipe (the main cause of failures); lists were only partly read; an open filter panel hid results; some checks expected old labels.
- **Login suite:** one flaky click in CI.
- **Load test report:** old stress and spike files stored in the repository were counted as tonight's results, including 8 failures. My new load Excel showed them as "Executed". Both are corrected.
- **Web:** parallel requests now share one sign-in renewal. Before the fix the old code signed the user out 3 times in 10 with an expired token; after it, 0 in 10.

## Latest results

| Suite | Total | Passed | Failed | Skipped | Not executed |
|---|---|---|---|---|---|
| Live Selenium (Python), `7c9f596` | 621 | 620 | 0 | 1 | 0 |
| `login-tests.js`, `fe7b13f` | 445 | 445 | 0 | 0 | 0 |
| Android (Appium), `fe7b13f` | 400 | 383 | 14 | 3 | 0 |
| Security Review, `5c2dc4a` | 544 | 464 | 1 | 0 | 79 |
| Load test cases, `bcfc516` | 35 | 6 | 1 | 0 | 28 |

- Android went from 347 to 383 passed. `TC_TWIN_007` and `TC_TWIN_026` failed this time and passed the run before. Run: https://github.com/Priyadarshini0908/Ferovia/actions/runs/49189064391
- Load baseline (100 users, 1 minute, server inside CI, not Render): 10,030 requests, 164.5 per second, average 491 ms, min 2.6 ms, max 10,234 ms, p95 935 ms, 0% errors.
- All Test Reports, with every Excel file in `ferovia-all-test-reports`: https://github.com/Priyadarshini0908/Ferovia/actions/runs/49151796265

## Round 2 checks before the push

On this PC: backend 428 of 428, `login-tests.js` 445 of 445, Android unit tests 36 of 36, Android build succeeded, 400 Appium tests collect. The Python Selenium suite was not part of these checks. The emulator run is under "Latest results".

## Still failing

- **Android, 14 tests**, not diagnosed except the offline pair:
  - Unread-alert badge (4): `TC_NOTIF_007`, `008`, `012`, `TC_REG_P0_008`. The round 2 fix did not make them pass.
  - Digital Twin (3): `TC_TWIN_007`, `014`, `026`.
  - Offline Dashboard shows saved data instead of the expected error (2): `TC_OFF_001`, `002`. Your decision which is right.
  - Cancel in the batch form (2): `TC_CRUD_024`, `TC_NAV_040`.
  - Landscape (2): `TC_RESP_002`, `005`. Server error on the Twin screen (1): `TC_ERR_005`.
- **Security:** 1 failed check (HSTS preload), 79 not executed.
- **Load:** the p99 limit above.
