# Summary: 16 December 2026 (times IST)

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
