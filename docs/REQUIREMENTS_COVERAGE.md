> **Earlier version.** This page describes the first, native Kotlin (Android) version of Ferovia, kept for reference and because its Appium suite is still part of the project. The current phone app is the Flutter app (`flutter_app/`) and there is also a web app; see the README and `docs/CODE_MAP.md`. Nothing here is distributed as an APK.

# Requirements coverage (college briefs: web Selenium CI/CD, backend security audit, Android Appium CI/CD, load testing)

Source of the checklist: the task description given on 2026-12-12 (the original brief documents are not stored in the repository, so this list is derived from that description).
Status vocabulary: **Done** = built and executed with real results; **Partial** = built, but not fully executed/verified or only part of the item exists; **Not done** = absent.
Nothing is marked Done unless it ran. Numbers below are from real runs; run IDs and links are given as evidence.

Live Selenium report (GitHub Pages): https://priyadarshini0908.github.io/Ferovia/reports/selenium/latest/dashboard.html
(history: `.../reports/selenium/history/build-N/`)

## 0. Roles and permissions (Admin / Employee + designation)

| Requirement | Status | Evidence |
|---|---|---|
| Viewer role removed; Admin and Employee; permissions from the designation | Done | `core/models.py`, `core/permission_codes.py`, migrations `0004`-`0006` |
| 16 permission codes checked server-side (403 otherwise) | Done | `core/permissions.py`, `batches/views.py`, `intelligence/views.py`; matrix test `core/test_permission_matrix.py` |
| Designation model, Admin-editable; three seeded designations | Done | `/api/auth/designations/`, `seed_demo` |
| Existing users migrated (operator -> Process Operator; only viewer@ -> QC Analyst; other viewers -> view-only) | Done | `core/test_role_migration.py` (upgrade from the old schema, then `seed_demo`) |
| Web + Android show controls from the permission codes; Roles & permissions grid; designation per user; plain-language permission chips (profile) | Done | `web/app.js`, `web/tests/ui_roles_smoke.js`; `ui/RolePolicy.kt`, `RolesScreen.kt`; Android unit tests `RolePolicyTest` |
| Appium tests updated for the new roles | Partial | tests rewritten and collected locally; not run on an emulator here (the Android E2E workflow runs them) |
| `device.view` / `device.manage` | Partial | codes exist and are assignable; there are no device endpoints or screens |
| Local checks for this change (not the live site) | Done | Selenium against a local `DEBUG=False` backend: 612 cases, 609 passed, 1 skipped (no batch option), 2 failed (HTTPS checks, local server is plain http). Web smokes 97/97 and 51/51. Android unit tests 37/37. Full backend suite 369 passed. `smoke_live.py` against local: 156/156. Security catalogue against a local `DEBUG=True` dev server: 434 passed, 97 not executed, 5 failed (server header and debug-mode artefacts of the dev server) |

The run numbers in the sections below are from before this change unless a line says otherwise.

## 1. Web Selenium CI/CD

| Item | Status | Evidence |
|---|---|---|
| Workflow `.github/workflows/deploy-and-test.yml` with push / pull_request / workflow_dispatch | Done | `.github/workflows/deploy-and-test.yml` (push trigger fired on every commit that touches `web/`, `selenium-tests/` or the workflow) |
| Stages: checkout, install, build web, static analysis, deploy, wait + verify live URL, tests, reports | Done | Run 48923277388: jobs *Build web + static analysis* (success), *Deployment + live URL verification* (success), *Selenium against the live URL* (success) |
| Static analysis | Partial | `node --check` on the JS and flake8 (syntax and undefined names) on the tests. There is no full ESLint configuration for `web/app.js` |
| Deploy to GitHub Pages | Partial | The deploy itself is done by the separate `web-pages.yml` workflow (path-filtered to `web/**`); this workflow waits for it and verifies that the live `app.js` is byte-identical to the repository file, failing after 20 minutes otherwise. It does not publish `web/` itself |
| Verify live URL (HTTP 200, CSS/JS assets, main page renders) | Done | `deploy-verify` job (curl for index/app.js/styles.css/config.js/favicon, markup check) plus `test_01_deploy_smoke.py` |
| Selenium headless against the LIVE Pages URL, `BASE_URL` from repo variable, credentials from `SEED_*_PASSWORD` secrets | Done | Variable `BASE_URL` and the three secrets are set; suite logged in as admin/operator/viewer (roles at that time) against the live Render backend |
| Parallel where safe, retry once | Done | pytest-xdist `-n 4`, `--reruns 1`; one run recorded 6 reruns |
| At least 400 real test cases | Done | 494 collected (run 2: 494 total, 493 executed, 491 passed, 2 failed, 1 skipped; failures were timing races in two banner tests, fixed afterwards, see below). Categories: deploy smoke 21, login/register UI 31, route guard + navigation 67, view elements 148, role-based UI 27, API/RBAC 65, batch CRUD + forms 36, samples/upload 23, session/errors/regression 34, responsive + simulator 42 |
| Cases for CRUD, forms, file upload, session, error handling, regression | Done | `test_07_batch_crud_forms.py`, `test_08_samples_upload.py` (CSV file upload via a real file input), `test_09_session_errors_regression.py` |
| Excel: `Automation_Test_Report.xlsx` (Executed/Passed/Failed/Skipped/Execution Metrics/Defect Summary), `Failed_Test_Cases.xlsx`, `Passed_Test_Cases.xlsx`, `Summary_Report.xlsx` | Done | produced by `selenium-tests/build_reports.py`, uploaded as artifact `selenium-reports-build-N` |
| HTML `execution-report.html`, `dashboard.html` with trend chart; JSON `execution-results.json`; `Summary/summary.md`; screenshots and console logs for failures | Done | same artifact; the trend chart is an inline SVG built from `reports/selenium/history.json` (it has few points so far) |
| Upload artifacts always, 30 days | Done | `actions/upload-artifact` with `if: always()`, `retention-days: 30` |
| Publish to gh-pages `reports/selenium/latest` and `history/build-N` | Done | publish step; `latest/dashboard.html` returns HTTP 200 |
| GitHub step summary in the brief's format | Partial | a summary (metrics table, categories, failures, skipped reasons) is written; the brief's exact format was not available, so it may differ |
| Fail only if deployment fails or more than 5 % of critical tests fail | Done | gate step; run 2: critical 0 of 101 failed |
| Concurrency group with cancel-in-progress so runs never overlap | Done | `concurrency: selenium-live`, `cancel-in-progress: true` (run 1 was cancelled by run 2 as designed) |
| Known limitation | Partial | the suite creates and deletes its own `SELTEST-` batches on the live demo database; the cleanup runs in a module fixture and via the API |

Defects found by the suite (documented, not fixed because application code was frozen): the server requires `substrate_name` but the batch form does not mark it required (error shown only after saving); the API sends no `Content-Security-Policy` header.

## 2. Backend security audit

| Item | Status | Evidence |
|---|---|---|
| `Vulnerability Test Results/test-cases.xlsx`, at least 400 structured cases with ID, category, title, objective, preconditions, steps, test data, expected, severity, status | Done | 500 cases; generated by `scripts/security/run_catalog.py`. Each case also has CWE and OWASP Top 10 |
| Distribution: auth 30+, authz 40+, input 40+, injection 60+, business logic 30+, config 30+, functional API 100+, performance 30+, DAST 40+ | Done | auth 33, authz 76, input 51, injection 71, business logic 33, config 43, functional API 110, performance 35, DAST 48 |
| Status taken from real results; "Not Executed" where there is no automated result | Done | cases are executed over HTTP against a backend (local result: 408 passed, 7 failed, 85 Not Executed). Not Executed = performance cases without k6 results (35), DAST cases without a ZAP report (48), the throttle case and the HSTS case (environment reasons are in the Actual column) |
| Local vs CI | Partial | the committed `test-cases.xlsx` was produced against a local dev server (so the 'Server header' and `/admin/` cases fail on dev-server artefacts). `security-review.yml` and `load-test.yml` regenerate it in CI against a gunicorn backend with k6/ZAP results; see the artifacts of those runs |
| Every finding has CWE + OWASP Top 10 | Done | `findings.xlsx` columns CWE and OWASP; findings with no applicable class (Info scanner notes) carry "-" and are marked "Not an issue" |
| `endpoint-inventory.xlsx`, `findings.xlsx` (6 sheets), `backend-inventory.md`, `executive-summary.md`, `dependency-report.md`, `remediation-guide.md` | Done | regenerated from raw tool output by `scripts/security/generate_reports.py` (112 routes in the inventory) |
| Static analysis, dependency, secret scans | Done | Bandit, Semgrep, pip-audit, Trivy, Gitleaks, `check --deploy` in `security-review.yml` (success on every recent push; gate: 0 open Critical/High) |
| OWASP ZAP baseline against the CI-local backend | Partial | step added to `security-review.yml`; its result is read by the DAST catalogue cases. Whether it completed is stated in the run's artifact (`raw/zap-baseline.json` present or not) |
| OWASP Dependency-Check | Partial | step added; the NVD download needs an API key and is rate-limited, so it may not finish in its 12-minute limit. If it does not, `raw/dependency-check-NOT_COMPLETED.txt` says so and the report lists it as not executed |

## 3. Android Appium CI/CD

| Item | Status | Evidence |
|---|---|---|
| Workflow building the APK, unit tests, emulator shards, report merge | Partial | `.github/workflows/android-e2e.yml` exists. Build + 37 unit tests: success. The four emulator shards did **not** finish: run 48915591048 (secrets missing at run time) was cancelled by the 75-minute job limit, the merge job failed, so there are no Appium pass/fail counts |
| Rerun with CI secrets present | Not done | a rerun (run 48923277465, started after the secrets were set) cannot finish before the 75-minute limit; its result is not part of this document |
| Reports published to Pages | Not done | the run above did not reach the publish step |
| Path filters so docs/tests-only pushes do not re-trigger it | Done | `paths-ignore` in `android-e2e.yml` |

## 4. Load testing

| Item | Status | Evidence |
|---|---|---|
| k6 baseline / stress / spike against the CI-local backend | Done (earlier, local) and re-run in CI | `Vulnerability Test Results/performance-report.md` (CI run 48923302919 regenerates it) |
| k6 30-minute endurance test | Partial | started in CI (run 48923302919, 100 virtual users, 30 min); the result is only in that run's artifact `load-test-results` and may not have finished before the push cutoff |
| Artillery executed once | Partial | step in `load-test.yml` runs it once; result parsed into `performance-report.md` if it completed |
| JMeter executed once | Partial | same, JMeter 5.6.3 against the CI-local backend |
| `performance-report.md` updated with real numbers | Partial | generated by the workflow from the result files; sections for tools that did not run say "Not executed in this run" |

## 5. Other

| Item | Status | Evidence |
|---|---|---|
| App code unchanged during this work | Done | only `selenium-tests/`, `.github/workflows/`, `scripts/`, `docs/`, `Vulnerability Test Results/` changed (`scripts/ci/start_backend.sh` gained `collectstatic`) |
| Render not redeployed by these pushes | Done | no file under `backend/` changed |
| Android E2E not cancelled | Done | its in-progress run ended on its own timeout, not by cancellation from a newer push |
