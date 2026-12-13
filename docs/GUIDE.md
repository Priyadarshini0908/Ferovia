# Ferovia - Local, CI, Troubleshooting guide

## 1. Local execution
**Backend** (Windows, from `backend/`): `python -m venv .venv; .venv\Scripts\pip install -r requirements.txt`; set `DJANGO_SECRET_KEY`, `SEED_*_PASSWORD`; `python manage.py migrate; python manage.py seed_demo; python manage.py runserver 0.0.0.0:8000`. Tests: `pytest` (94 tests, ~2 min).
**Android build + unit tests** (JDK 17+; JDK 25 works with the Gradle 9.1 wrapper): `cd app; .\gradlew.bat testDebugUnitTest assembleDebug`. APK: `app/app/build/outputs/apk/debug/app-debug.apk`. Backend URL: `-PFEROVIA_API_BASE_URL=...` or env `API_BASE_URL` (see `docs/PHONE_INSTALL.md`).
**Appium** (needs an emulator/device + Node 24 + `npm i -g appium@4.1.0; appium driver install uiautomator2`):
```
python -m venv automation\.venv; automation\.venv\Scripts\pip install -r automation\requirements.txt
set SEED_ADMIN_PASSWORD=... (and OPERATOR/VIEWER, same values used for seed_demo; qc@ uses the VIEWER one, engineer@ the OPERATOR one)
set APK_PATH=app\app\build\outputs\apk\debug\app-debug.apk
appium &   # separate terminal
python -m pytest -c appium-tests/pytest.ini appium-tests/tests -k "TC_AUTH"   # or a whole file
PYTHONPATH=appium-tests python -m reports.build_reports --shards "Test Results/JSON/shards" --out "Test Results"
```
`pytest --collect-only` works without a device (407 tests). Report-code self-tests: `pytest -o addopts="" appium-tests/selftest`.
**Security**: `scripts/security/run_scans.sh` (needs bandit, pip-audit, semgrep, trivy, gitleaks) then `python scripts/security/generate_reports.py "Vulnerability Test Results"`.
**Load**: start the backend with relaxed throttles, then `k6 run -e SCENARIO=baseline -e WRITE=1 --summary-export load-tests/results/baseline.json load-tests/scenarios.js` and `python scripts/perf/generate_report.py`.

## 2. CI/CD
- `android-e2e.yml` (push, PR, manual, nightly): build -> 4 emulator shards -> merge/report/gate/Pages. Gate (scripts, not manual): FAIL if emulator/APK/Appium infra fails, critical failures > 5%, or pass % < 95% (pass % = passed / (passed+failed); skipped/blocked never count as passed).
- `security-review.yml` (push, PR, manual): scans + tests + k6 smoke + reports; fails only on an open Critical.
- `load-test.yml` (manual + weekly): k6 against the CI-local gunicorn backend (Render only on manual dispatch with `target=render`).
- Artifacts: 30-day retention. Pages: web app at the root (`web-pages.yml`); reports under `reports/` (`latest/`, `history/build-N/`, `history/index.json`, `index.html`).

## 3. Troubleshooting
| Symptom | Fix |
|---|---|
| `Gradle ... unsupported Java` | use the committed wrapper (Gradle 9.1); don't call a global `gradle` |
| `SDK location not found` | create `app/local.properties` with `sdk.dir=...` or set `ANDROID_HOME` |
| Appium `session not created` | check `adb devices`, `APK_PATH`, `appium driver list --installed` |
| Tests fail at login with 429 | throttle: set `THROTTLE_LOGIN_RATE=5000/minute` for the test backend |
| Element not found | confirm the tag in `docs/TEST_IDS.md`; Compose tags are resource-ids (`AppiumBy.ID`) |
| k6 connection refused at high VUs on Windows | waitress `--connection-limit=5000 --backlog=4096` |
| Pages 404 | enable Pages from `gh-pages` after the first publish (see `docs/REPO_CONFIG.md`) |

## 4. Viva demo checklist
1. Show the architecture (Compose app -> Django REST -> SQLite; Claude only on the backend).
2. Run the app (phone or emulator): login as admin, operator, qc and engineer; show that the buttons follow each designation's permissions, then change a tick under Roles & permissions.
3. Dashboard charts, batch CRUD, search/filters, Digital Twin curves, AFIE verdict, AI recommendation (`source`), alerts badge.
4. Open `docs/TEST_IDS.md`, a page object and one `@pytest.mark.tc` test; explain POM + explicit waits + API-based setup.
5. Show the GitHub Actions run, the step summary and the Pages report (history + trends).
6. Show `Vulnerability Test Results/executive-summary.md`: before/after pip-audit (92 -> 0), the open findings, and what was NOT run.
7. Show `performance-report.md`: baseline vs stress vs spike, plain-words explanation, limits.
8. State limitations honestly: Selenium N/A (native app), Room offline cache not built, file-picker E2E skipped, endurance/ZAP/Dependency-Check not executed locally.
