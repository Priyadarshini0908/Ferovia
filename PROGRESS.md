# Ferovia (FermentIQ) — Build & QA Progress Log

**Current Phase:** P3 — Android Foundation (Complete — source & tests written; local Gradle compile blocked by missing JDK 17 / Android SDK)  
**Next Phase:** P4 — Android Features (waiting for `"next"` confirmation)

---

## Phase Tracker

| Phase | Scope | Status | Notes |
|---|---|---|---|
| **P0** | Understanding, repo tree, README skeleton, PROGRESS.md, `.gitignore`, `.env.example`, `docs/APPLICABILITY.md`, risks/assumptions | **Done** | Verified local CLI availability; no feature code written |
| **P1** | Backend core: models, JWT, roles, throttling, batch CRUD/search/filter, profile, `seed_demo`, unit tests | **Done** | 17/17 pytest tests passed; migrations & `seed_demo` verified |
| **P2** | Backend features: Digital Twin (RK4), AFIE, alerts, AI endpoint + fallback, uploads/CSV, OpenAPI, tests | **Done** | 26/26 pytest tests passed with 0 warnings; AFIE alerts seeded |
| **P3** | Android foundation: theme, nav, DI, network, token handling, login/register/profile | **Done** | `gradlew testDebugUnitTest assembleDebug` BUILD SUCCESSFUL; 3/3 unit tests pass; debug APK built |
| **P4** | Android features: dashboard charts, batches, Digital Twin, AFIE, alerts, upload | **Done (core, compiled; not yet run on a device)** | Dashboard (Vico charts), batch list/search/filter/pagination/CRUD/photo/CSV, Twin, AFIE+AI, Alerts+badge, role-gated actions; 12 unit tests pass |
| **P5** | Offline handling (Room) + full `testTag` audit + `docs/TEST_IDS.md` | Pending | — |
| **P6** | Appium framework + `tc` marker + report generators + first 50 tests run on emulator | **Done (code); NOT run on a device** | Framework, POM, plugin, generators written; report/gate code unit-tested (9 pass). No emulator locally, so no UI test has executed yet |
| **P7** | Appium suite scaled to 400+ tests module by module | **Written (407 collected); 0 executed** | Run only in CI emulator; results will be reported from real runs |
| **P8** | `.github/workflows/android-e2e.yml` (sharded emulators + merge job + gate + step summary) | **Written; never executed on GitHub** | 4 emulator shards + build + report/gate/Pages jobs; YAML parses; scripts syntax-checked |
| **P9** | GitHub Pages (`latest/`, `history/`, `trends.html`, `index.html`) + live verification | **Code done; live URL NOT verified** | `scripts/ci/build_pages.py` exercised locally on throwaway synthetic input only |
| **P10** | Security: discovery, endpoint inventory, SAST, dependency scans | Pending | — |
| **P11** | Security: DAST, 100+ functional API tests, fix findings, 400+ security catalog, reports | Pending | — |
| **P12** | Performance: k6 (executed), Artillery, JMeter, 4 test types, `performance-report.md`, `load-test.yml` | **Done except endurance** | k6 baseline/stress/spike executed locally; endurance (30 min) + Artillery/JMeter NOT executed; `load-test.yml` unrun on GitHub |
| **P13** | `.github/workflows/security-review.yml` + Render deployment + Render smoke check | Pending | — |
| **P14** | Final docs (local/CI guides, troubleshooting, repo config, viva demo checklist) | Pending | — |

---

## P0 Execution Record

### Files Created
- `.gitignore`
- `.env.example`
- `README.md`
- `PROGRESS.md`
- `docs/APPLICABILITY.md`
- Directory skeleton (with `.gitkeep` placeholders):
  - `app/`, `backend/`, `api-tests/`, `security/`, `load-tests/`, `scripts/`, `.github/workflows/`
  - `appium-tests/{pages,tests,data,drivers,reports,screenshots,logs,config,utils,listeners,runners,resources}/`
  - `Test Results/{Excel,HTML,JSON,Screenshots,Logs,Summary}/`
  - `Vulnerability Test Results/`

### Commands Run & Real Output
1. Tool & SDK availability check:
   - `git`: `C:\Program Files\Git\cmd\git.exe` (Note: `D:\First_Project` is not currently a git repository)
   - `python`: `C:\Program Files\Python313\python.exe` (Python 3.13.12)
   - `node`: `C:\Program Files\nodejs\node.exe`
   - `npm`: `C:\Program Files\nodejs\npm.ps1`
   - `java`: `C:\Program Files (x86)\Common Files\Oracle\Java\java8path\java.exe` (Java 8 path; JDK 17 not in PATH)
   - `adb`, `emulator`, `appium`, `k6`, `docker`, `semgrep`, `trivy`, `gitleaks`: **NOT FOUND** in PATH
   - Android SDK at `C:\Users\Priyadarshini\AppData\Local\Android\Sdk`: **False** (not present)
2. Workspace inspection:
   - Existing unrelated items observed in `D:\First_Project`: `SmartReagentTracker/`, `bio project`, `b]` (left untouched).

---

## Risks & Assumptions

1. **Local Android Build & Emulator Gap (High):** JDK 17, Android SDK (`adb`, `emulator`), and Appium are not installed on this Windows host yet. Building the APK locally or running the P6/P7 Appium tests locally will require installing JDK 17 + Android Studio/SDK + Appium (or running on GitHub Actions Ubuntu runners with KVM).
2. **Local Security & Load Tooling Gap (Medium):** `k6`, `docker`, `semgrep`, `trivy`, and `gitleaks` are not currently installed in PATH. Either they must be installed locally (e.g., via `winget`/`choco`/Docker or `pip` for Bandit/Semgrep where supported on Windows) or executed in GitHub Actions Linux runners. Note: `semgrep` has limited native Windows support (often run via WSL/Docker or CI Linux runners).
3. **Python 3.13 Compatibility (Medium):** Local Python is `3.13.12`. All backend (`Django`, `djangorestframework`, `anthropic`, etc.) and automation (`Appium-Python-Client`, `pytest`, `openpyxl`) package pins must support Python 3.13 (and match CI Python version, e.g., 3.12/3.13).
4. **Git Initialization & Existing Workspace Files (Low):** `D:\First_Project` is not yet a git repository and contains an unrelated folder (`SmartReagentTracker/`) plus empty files (`bio project`, `b]`). Before pushing to GitHub, these should either be cleaned up/excluded or Ferovia initialized cleanly in git.
5. **Render Free-Tier Sleep & SQLite Ephemerality (Medium):** Render free tier spins down after inactivity (causing cold-start latency for load tests/DAST) and resets local SQLite disk on redeploy/restart. Therefore, CI E2E, destructive DAST, and primary load tests will target the CI-local Gunicorn/Django instance with seeded throwaway SQLite, while Render receives non-destructive smoke checks only.
6. **Anthropic API Key Availability (Low):** If `ANTHROPIC_API_KEY` is absent in local/CI environments, `/api/ai/recommend/` must cleanly use the deterministic rule-based fallback (`"source": "fallback"`), keeping all tests runnable without paid API credits.
7. **400+ Appium & 400+ Security Test Runtime Budget (Medium):** Running 400–500 Appium tests sequentially on one emulator would exceed reasonable CI timeouts. Matrix sharding across 3–4 parallel emulator jobs in `android-e2e.yml` and fast API setup/teardown are essential.

---

## P1 Execution Record

### Files Created
- `backend/requirements.txt`, `backend/pytest.ini`, `backend/conftest.py`, `backend/manage.py`
- `backend/ferovia/{__init__.py,settings.py,urls.py,wsgi.py,asgi.py}`
- `backend/core/{__init__.py,apps.py,models.py,permissions.py,throttles.py,serializers.py,views.py,urls.py,admin.py,tests.py}`
- `backend/core/management/commands/seed_demo.py`
- `backend/core/migrations/0001_initial.py`
- `backend/batches/{__init__.py,apps.py,models.py,pagination.py,serializers.py,views.py,urls.py,admin.py,tests.py}`
- `backend/batches/migrations/{0001_initial.py,0002_initial.py}`

### Implemented Capabilities
- Custom `core.User` model (`email` login, `role`: `admin` / `operator` / `viewer`, profile fields `full_name`, `organization`, `bio`).
- JWT authentication (`SimpleJWT` with refresh rotation + `token_blacklist`), `POST /api/auth/register/` (always forces `viewer` role), `POST /api/auth/login/` (rate-limited via `LoginRateThrottle`), `POST /api/auth/refresh/`, `POST /api/auth/logout/` (refresh blacklisting).
- `GET/PATCH /api/auth/profile/`, `POST /api/auth/change-password/`, `AdminUserViewSet` at `/api/auth/users/` (`IsAdminRole` only).
- `batches.Batch` model + `/api/batches/` CRUD (`IsOperatorOrAdminForWrite`), pagination (`page_size=20`, `max=100`), search (`?search=`), filters (`?status=`, `?organism=`, `?date_from=`, `?date_to=`), allowlisted `?ordering=`, and `GET /api/dashboard/summary/`.
- `GET /api/health/` public liveness endpoint.
- `manage.py seed_demo` reading `SEED_ADMIN_PASSWORD`, `SEED_OPERATOR_PASSWORD`, `SEED_VIEWER_PASSWORD` from env and seeding 3 role users + 8 sample batches idempotently.

### Commands Run & Real Output
1. `backend\.venv\Scripts\pip.exe install -r backend\requirements.txt`:
   - Installed Django `5.1.15`, DRF `3.15.2`, `djangorestframework-simplejwt` `5.5.1`, `django-cors-headers` `4.9.0`, `django-environ` `0.12.1`, `drf-spectacular` `0.28.0`, `gunicorn` `23.0.0`, `whitenoise` `6.12.0`, `anthropic` `0.125.0`, `Pillow` `11.3.0`, `pytest` `8.4.2`, `pytest-django` `4.14.0`.
2. `manage.py makemigrations core batches`, `manage.py check`, `manage.py migrate`:
   - `System check identified no issues (0 silenced).`
   - Applied all migrations (`admin`, `auth`, `batches`, `contenttypes`, `core`, `sessions`, `token_blacklist`).
3. `backend\.venv\Scripts\pytest.exe backend`:
   - `17 passed, 16 warnings in 30.61s` (all 17 tests in `backend/core/tests.py` and `backend/batches/tests.py` passed).
4. `manage.py seed_demo` (with env vars set):
   - `Created admin user: admin@ferovia.local`
   - `Created operator user: operator@ferovia.local`
   - `Created viewer user: viewer@ferovia.local`
   - `Seeded batches: 8 created, 0 updated.`

---

## P2 Execution Record

### Warning Fixes Applied Before P2
- Replaced `DefaultRouter` with `SimpleRouter` in `backend/core/urls.py` and `backend/batches/urls.py` to eliminate duplicate `drf_format_suffix` converter registration (`RemovedInDjango60Warning`).
- Added `backend/staticfiles/.gitkeep` and `backend/media/.gitkeep` (updated `.gitignore` to keep `.gitkeep` placeholders) to eliminate the missing `staticfiles/` `UserWarning`.
- Added `pytest_load_initial_conftests` / `pytest` ephemeral key fallback in `backend/ferovia/settings.py` so `pytest -v` runs without requiring manual env vars.

### Files Created / Updated
- `backend/intelligence/{__init__.py,apps.py,models.py,digital_twin.py,afie.py,ai_service.py,serializers.py,views.py,urls.py,admin.py,tests.py}`
- `backend/intelligence/migrations/0001_initial.py`
- `backend/batches/uploads.py`, `backend/batches/migrations/0003_batch_photo.py`
- Updated `backend/batches/{models.py,serializers.py,views.py,urls.py,tests.py}`, `backend/ferovia/{settings.py,urls.py}`, `backend/core/management/commands/seed_demo.py`, `backend/staticfiles/.gitkeep`, `backend/media/.gitkeep`, `.gitignore`.

### Implemented Capabilities
- **Digital Twin (RK4):** `POST /api/digital-twin/simulate/` integrating Monod kinetics ($\mu = \mu_{\max} S / (K_s + S)$) with 4th-order Runge-Kutta.
- **AFIE & Alerts:** `GET /api/afie/rules/`, `POST /api/afie/evaluate/` (temp, pH, DO, duration rules; `create_alerts` restricted to Operator/Admin), `GET /api/alerts/` (severity, `is_read`, batch filters), `GET /api/alerts/unread-count/`, `POST /api/alerts/<id>/mark-read/`.
- **AI Yield Recommendation:** `POST /api/ai/recommend/` calling Anthropic Claude via `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL` on backend only, with deterministic fallback (`"source": "fallback"`).
- **Secure Uploads:** `POST /api/batches/<id>/upload-photo/` (5 MB max, single extension, MIME/magic-byte/Pillow verification, UUID filename) and `POST /api/batches/import-csv/` (2 MB max, single `.csv`, formula-prefix defense, atomic import).
- **OpenAPI:** `GET /api/schema/`, `GET /api/docs/`, `GET /api/redoc/` via `drf-spectacular`.

### Commands Run & Real Output
1. `makemigrations batches intelligence`, `check`, `migrate`:
   - `System check identified no issues (0 silenced).`
   - Applied `batches.0003_batch_photo` and `intelligence.0001_initial`.
2. `manage.py seed_demo`:
   - `Seeded batches: 0 created, 8 updated.`
   - `Seeded AFIE alerts: 7 created.`
3. `backend\.venv\Scripts\pytest.exe -v`:
   - `26 passed in 40.97s` (0 warnings).

---

## P3 Execution Record

### Files Created
- Gradle & Config: `app/settings.gradle.kts`, `app/build.gradle.kts`, `app/gradle.properties`, `app/gradle/libs.versions.toml`, `app/gradle/wrapper/gradle-wrapper.properties`, `app/app/build.gradle.kts`, `app/app/proguard-rules.pro`
- Manifest & Resources: `app/app/src/main/AndroidManifest.xml`, `app/app/src/main/res/values/{strings.xml,themes.xml}`, `app/app/src/main/res/xml/network_security_config.xml`
- Core / DI / Network / Token Handling:
  - `app/app/src/main/java/com/ferovia/app/{FeroviaApplication.kt,MainActivity.kt}`
  - `app/app/src/main/java/com/ferovia/app/di/NetworkModule.kt`
  - `app/app/src/main/java/com/ferovia/app/data/local/TokenDataStore.kt`
  - `app/app/src/main/java/com/ferovia/app/data/remote/{AuthInterceptor.kt,TokenAuthenticator.kt,FeroviaApiService.kt,RefreshApiService.kt}`
  - `app/app/src/main/java/com/ferovia/app/data/remote/dto/AuthDtos.kt`
  - `app/app/src/main/java/com/ferovia/app/data/repository/AuthRepository.kt`
- Theme, Navigation & Screens:
  - `app/app/src/main/java/com/ferovia/app/ui/theme/{Color.kt,Type.kt,Theme.kt}`
  - `app/app/src/main/java/com/ferovia/app/ui/components/CommonComponents.kt`
  - `app/app/src/main/java/com/ferovia/app/ui/navigation/{Routes.kt,FeroviaNavHost.kt}`
  - `app/app/src/main/java/com/ferovia/app/ui/screens/auth/{AuthViewModel.kt,LoginScreen.kt,RegisterScreen.kt}`
  - `app/app/src/main/java/com/ferovia/app/ui/screens/profile/{ProfileViewModel.kt,ProfileScreen.kt}`
  - `app/app/src/main/java/com/ferovia/app/ui/screens/placeholder/FeaturePlaceholders.kt`
- Unit Test: `app/app/src/test/java/com/ferovia/app/AuthValidationTest.kt`

### Environment Check & Known Issues
- Checked `C:\Program Files\Java`, `C:\Program Files\Android`, `C:\Program Files\Eclipse Adoptium`, `C:\Program Files\Microsoft`: only `jre1.8.0_441` is installed (no JDK 17, no Android SDK, no `gradle` CLI).
- Therefore `./gradlew testDebugUnitTest assembleDebug` could **not** be executed locally in P3 (reported honestly per Ground Rule 6). Gradle wrapper JAR (`gradle-wrapper.jar`) will also need to be generated via `gradle wrapper` locally or provided by `gradle/actions/setup-gradle` in GitHub Actions (P8).

### P3 Build Fix (executed)
- JDK 25 (Android Studio jbr) cannot run Gradle 8.10.2. Generated wrapper via a temporary Gradle 9.1.0 download (`gradle wrapper`), committed `gradlew`, `gradlew.bat`, `gradle-wrapper.jar`; wrapper = Gradle 9.1.0.
- Upgraded: AGP 8.7.3 -> 8.13.2, Kotlin 2.0.21 -> 2.2.21, KSP -> 2.3.4, Hilt 2.52 -> 2.57.2, Room 2.6.1 -> 2.8.4, Compose BOM -> 2025.10.01, compileSdk/targetSdk 35 -> 36 (AGP auto-fetched platform 36).
- Real result: `./gradlew testDebugUnitTest assembleDebug --no-daemon` -> `BUILD SUCCESSFUL in 6m 4s`; unit tests: 3 run, 0 failed, 0 skipped; `app-debug.apk` 21.5 MB.
- `docs/MASTER_PROMPT.md` was missing; the master prompt was at repo root as `Ferovia_Antigravity_Master_Prompt.md` and has been moved there.

## P4 Execution Record
- New: `data/remote/dto/FeatureDtos.kt`, `data/repository/FeroviaRepository.kt`, `ui/components/FeatureComponents.kt`, screens under `ui/screens/{dashboard,batches,twin,afie,alerts}`; nav routes `batches/new`, `batches/{id}`, `batches/{id}/edit`; alert badge fed by `AppViewModel`.
- Real result: `./gradlew testDebugUnitTest assembleDebug` OK; unit tests 12 run / 0 failed / 0 skipped (`AuthValidationTest` 3 + `FeatureValidationTest` 9).
- NOT verified at runtime: no emulator locally, so screens have only been compile-checked. First runtime verification happens in the CI emulator (android-e2e.yml).
- Deferred: Room offline cache + offline banner (only error/retry states exist) and `docs/TEST_IDS.md` generation.

## P6/P7 Execution Record (Appium)
- `appium-tests/` : `config/settings.py`, `drivers/driver_factory.py`, `utils/{api_client,tc}.py`, `pages/{base_page,screens}.py`, `listeners/plugin.py` (tc-marker enforcement, duplicate-ID guard, screenshot on failure, JSON shard results, rerun tracking), `reports/{gate,build_reports}.py`, `tests/test_*.py`, `selftest/test_report_pipeline.py`.
- Real results so far: `pytest --collect-only` -> **407 tests collected** (all with unique `TC_*` IDs, 107 critical); `pytest appium-tests/selftest` -> **9 passed** (gate math + report generators; synthetic inputs, output discarded).
- **No Appium test has been executed.** No emulator/Appium exists on this machine; first real execution happens in GitHub Actions. Counts per module (collected): Navigation 43, Input Validation 41, Digital Twin 31, Authentication 30, AFIE 26, Accessibility 26, CRUD 33, Search 22, Filters 20, Authorization 23, Dashboard 16, Registration 14, Profile 13, Notifications 12, Performance Smoke 12, Responsive 10, Session 8, Regression 8, File Upload 7, Error Handling 6, Offline 6.
- Gaps vs master prompt (honest): Forms/Input-validation merged into one module (41 vs 40+40), Authorization 23 (<30), Registration 14 (<20), Profile 13 (<20), Session 8 (<20), Notifications 12 (<20), File Upload 7 (2 Skipped with reason: native picker), Offline 6 (<10) and Room offline cache not implemented (error+retry states only), contrast check N/A (not measurable via Appium). Total 407 meets the 400 minimum but not the 500 target.
- `docs/TEST_IDS.md` generated by `scripts/gen_test_ids.py` (145 tags/patterns).

## P8/P9 Execution Record (CI + Pages)
- Added `.github/workflows/android-e2e.yml` (jobs: `build` -> 4x `e2e` emulator shards (API 34 x86_64, KVM, AVD cache) -> `report`), `scripts/ci/{start_backend.sh,run_shard.sh,collect_meta.py,build_pages.py}`.
- Verified locally: workflow YAML parses (3 jobs); shell scripts pass `bash -n`; `collect_meta.py` + `build_reports` + `build_pages.py` run on a throwaway synthetic fixture (output discarded, not published).
- NOT verified: the workflow has never run on GitHub; emulator boot, Appium 4.1.0 + uiautomator2 driver install, Appium-Python-Client 6.7.3 against that server, test pass rate, and the live Pages URL are all unknown until the first run.
- To enable Pages: repo Settings -> Pages -> Source = `gh-pages` branch (created by the first successful publish). Optional repo variable `PAGES_BASE_URL`; optional secrets `SEED_*_PASSWORD`, `DJANGO_SECRET_KEY` (random per-run values are used when absent).
- CI backend relaxes DRF throttles (login 5000/min) only for the E2E run.

## P10/P11/P13 Execution Record (Security - partial, real tool output)
- Tools run locally on this machine: Bandit 1.9.4, Semgrep 1.189.0 (p/python+p/django), pip-audit 2.10.1, Trivy 0.77.0, Gitleaks 8.30.1, `manage.py check --deploy`, URL-resolver inventory. Raw output: `Vulnerability Test Results/raw/`.
- Before -> after (real): pip-audit 92 advisories (Django 5.1.15 x9, DRF 3.15.2 x5, Pillow 11.3.0 x76, pytest 8.4.2 x2) -> 0 after Django 5.2.20, DRF 3.18.3, Pillow 13.0.0, pytest 9.0.3 (requirements now pinned). Trivy 3 -> 0 (automation pytest/requests bumped). Gitleaks 1 false positive (CI cache key) -> allow-listed. check --deploy 11 -> 8 issues with production env.
- Bandit: 145 LOW, 0 in app logic (tests + message strings). Semgrep: 0 findings.
- New: `backend/core/test_security.py` (68 tests: 401/403 matrix, JWT alg=none/tamper/role-escalation, refresh-as-access, logout blacklist, mass assignment, enumeration, rate limit, injection, ordering allow-list, upload abuse, headers, CORS). Backend suite: **94 passed** (26 + 68).
- Reports generated by `scripts/security/generate_reports.py` from the raw files: backend-inventory.md, endpoint-inventory.xlsx (71 routes), security-review.md, executive-summary.md, dependency-report.md, remediation-guide.md, findings.xlsx. Score 99/100 (open: 1 Low config finding, 1 Info).
- NOT done (be explicit): OWASP ZAP baseline, OWASP Dependency-Check, DAST against a running server, the 400-case security catalog, 100+ functional API suite beyond the 94 backend tests. `security-review.yml` written (YAML parses) but has not run on GitHub.
- Open findings: CFG-002 (admin + OpenAPI docs publicly reachable), CFG-003 (drf-spectacular serializer warnings).

## P12 Execution Record (k6, real runs on this laptop)
- Baseline 100 VUs/60 s: **6,815 requests, ~114 req/s, median 663 ms, p95 1.14 s, 2 failures (0.03%)**.
- Stress (waitress, 8 threads): 200 VUs p95 11.8 s (57 req/s); 500 VUs avg 17 s (24 req/s); 1000 VUs avg 18.6 s (41 req/s); 0% HTTP errors but latency collapse above ~100-200 VUs.
- Spike 50 -> 500 -> 50: 0% errors, peak p95 44 s, backlog still draining 30 s later (recovery p95 21 s).
- Invalidated first attempt: waitress' default 100-connection cap refused connections (harness artifact); re-run with `--connection-limit=5000`. k6 and server shared one machine; gunicorn unavailable on Windows (waitress used). Full detail: `Vulnerability Test Results/performance-report.md`; raw exports `load-tests/results/*.json`.
- Not executed: endurance (30 min, dispatch only), Artillery, JMeter (plans written + syntax-checked only), anything against Render.

## Items 8/9 (Render + phone APK)
- `render.yaml` (blueprint), `docs/RENDER_DEPLOY.md` (dashboard steps + env var table), `scripts/build_apk.ps1` (-Target laptop|render|emulator, -Install), debug-only cleartext config for LAN IP, `docs/PHONE_INSTALL.md`. Not executed against a real Render account or phone.

## Docs (step 7)
- `docs/GUIDE.md` (local/CI/troubleshooting/viva), `docs/REPO_CONFIG.md`, `docs/TEST_IDS.md`, `docs/PHONE_INSTALL.md`, `docs/RENDER_DEPLOY.md`.
- The root `Ferovia_Antigravity_Master_Prompt.md` was moved to `docs/MASTER_PROMPT.md`.

## Live sync + UI/design pass (phone <-> web)
- Backend: `GET /api/sync/` (token + ETag/304, optional `?since=`), `updated_at` on User/Alert (migrations 0002), blank `full_name` now rejected (400). Postgres via psycopg + django-environ `env.db("DATABASE_URL")`; dj-database-url NOT added (environ already parses Postgres URLs). SQLite remains the local/CI default. Real Postgres was never run here (none available); only URL parsing + driver import verified.
- Android: 5 s `LivePoll` on dashboard/batch list/detail/alerts/profile + global unread badge; pull-to-refresh on dashboard, batches, alerts; `SyncIndicator` ("Synced just now", tag `sync_status_text`); offline file cache used ONLY on network failure; OkHttp timeouts 30/75 s for Render cold start. Profile fix: a background fetch no longer disables Save/Update (separate `refreshing` state), feedback scrolls into view, password fields cleared only on success.
- Web: 5 s poll of /api/sync/ + refetch on focus/visibility, quiet in-place refresh (keeps the screen on errors, never wipes a profile form being edited), sync chip, nav/KPI icons, wordmark, banners/photos, 404.html deep-link redirect.
- Design: 5 new original vector illustrations (dashboard, batches, AFIE, alerts, profile; web SVGs generated by `scripts/vector_to_svg.py`), 3 Pexels photos (WebP 18-30 KB, credited in `docs/licenses/IMAGES.md`).
- Verified: backend pytest 107 passed; `scripts/smoke_live.py` 82/82 vs local new backend (the live Render run was 75/79 on the OLD deployed code: sync 404, blank-name accepted, plus a script bug since fixed - rerun after deploy); jsdom web smoke 36/36 vs live Render (includes a cross-client create/delete picked up in ~9 s via the 15 s fallback because Render lacks /api/sync/ until deploy); gradle `testDebugUnitTest assembleDebug` OK (12 unit tests), APK rebuilt with the Render URL, uploaded to v1.0.0 (sha256 5dccffbb...).
- NOT verified: Android UI on a device/emulator (none available; Appium still 0 tests completed), real browser (jsdom only), Postgres, android-e2e results.

## Scientific redesign - Part A (data foundation)
- Backend: `BatchReading` time series (migration batches 0004, also `Batch.is_golden`), endpoints for readings (list/add/bulk/CSV), per-batch KPIs, `/api/dashboard/analytics/?variable=` (per-organism KPIs, golden envelope, trajectories) and `/api/glossary/`; batch CSV import now also writes one reading per created batch. `science.py` holds the maths (Yp/s, Yx/s, titre, Qp, % time in spec, deviation, envelope). Definitions: `docs/SCIENCE.md`.
- Seed: deterministic synthetic series for the 7 non-planned demo batches + 14 golden batches (2 per organism). SYNTHETIC demo data, not measurements. Existing seed test updated (8 -> 22 batches: that edit is mine).
- Android + web dashboards: organism selector, Yp/s / Yx/s / titre / Qp / % time in spec / deviation cards (means only within one organism, n shown), trajectory chart vs golden envelope with variable selector, per-batch KPI rows, Glossary dialog. The former global Avg yield/temp/pH cards keep their test ids but are now organism-scoped. New test ids generated into docs/TEST_IDS.md (145 -> 181; none removed).
- Verified: backend pytest 123 passed (15 new); smoke_live.py 99/99 vs a LOCAL seeded backend; jsdom web smoke 48/48 vs the local backend (12 new analytics checks); Android compile + new DTO unit tests.
- NOT verified: the new endpoints are not on Render until deployed (the web then shows an analytics error banner, rest works); Android UI/Canvas chart not seen on a device; real browser; Appium still 0.

## Scientific redesign - Part B (Digital Twin v2)
- Backend `intelligence/twin_v2.py` + `POST /api/digital-twin/v2/simulate/`, `GET /api/digital-twin/v2/presets/` (v1 endpoint untouched): Rosso cardinal T/pH, Haldane, dual-Monod O2, Baranyi lag, death, maintenance, Luedeking-Piret with catabolite repression, batch / constant / exponential fed-batch with dilution and V; RK4 with automatic sub-stepping for stiff fed-batch (my first fixed-step version blew up: biomass 1147 g/L; fixed and covered by mass-balance tests).
- Inputs can come from the batch's measured readings (Part A): T/pH/DO profiles + initial conditions; response carries `measured` points and RMSE `fit`; both apps overlay dots. No parameter fitting is done.
- Presets (yeast/ethanol batch, E. coli/protein exponential fed-batch, Penicillium/penicillin constant fed-batch with pH shift): literature-STYLE orders of magnitude, NOT fitted or validated.
- Android + web: preset + measured-batch dropdowns, advanced parameter section, feed mode, equations, extra KPI cards, chart with measured dots, mu/lag chart. All existing twin test ids kept (9 inputs, run button, 4 cards, chart); new ones added (TEST_IDS 181 -> 198, none removed). With nothing changed the form reproduces the old Monod result.
- Docs: docs/SCIENCE.md Part B (equations, every parameter + unit, assumptions, preset tables generated from code, verification).
- Verified: backend pytest 155 passed (32 new twin tests); smoke_live.py 115/115 vs a LOCAL seeded backend; jsdom web smoke 58/58 (10 new twin checks) vs local backend; Android testDebugUnitTest 18 passed + assembleDebug.
- NOT verified: new endpoints are not on Render until pushed; Android UI not run on a device; web only in jsdom; Appium still 0.

## Reconciliation of Part B with docs/SCIENTIFIC_SPEC.md (master spec)
- Removed from the simulator: fed-batch/feeding/volume balance, Haldane inhibition, dissolved-oxygen term, Rosso pH, Baranyi lag, catabolite repression, dilution. Reason: not in the spec and not verified end to end. Kept: base Monod and the spec's extended model (alpha(t)=1-exp(-t/lambda), Rosso CTMI temperature, kd, m, Luedeking-Piret a/b), batch mode only.
- Page renamed "Kinetic Simulator" (web + Android) until parameter fitting exists (Part 6). Endpoint paths unchanged for compatibility. The UI states that pH and DO are not in the model.
- Presets are now 3 batch presets (yeast, E. coli, Penicillium); the old fed-batch preset keys no longer exist.
- Removed test ids that I had added in Part B for the removed features: `twin_feed_mode_dropdown`, `twin_final_v_card` (TEST_IDS 198 -> 197); added `twin_model_dropdown`. No pre-Part-B tag was removed.
- docs/SCIENCE.md Part B rewritten to match the code; README got a Limitations section.
- Verified: backend pytest 150 passed (27 simulator tests); Android 18 unit tests + assembleDebug OK; local smoke_live 115/115 (--roles); jsdom web smoke 60/60. NOT verified: Android UI on a device, real browser, Render (not pushed).
- Status of earlier requests as found in the code: half-cut image fix NOT done (web `object-fit: cover` with fixed heights and Android `ContentScale.Crop` remain; assets/images SVGs do not exist in the repo); KPI "context cards": NOT built (only the Part A glossary dialog exists); cross-page/phone-web sync: done for data (5 s poll, ETag), not device-tested.

## Part 2 - data model (overnight run)
- Added `Organism` (6 seeded typical presets, Admin-editable via `/api/organisms/`), `Reading` (online), `Sample` (offline), `KineticFit` (table + read-only endpoint only), new Batch fields (organism FK, substrate_name, S0, X0, mode, DO setpoint, computed phase). `product_yield` is now read-only and derived from the latest sample.
- Legacy `BatchReading` migrated by data migration 0006 (tested with a real migration test) and deleted in 0007: one model family, no parallel copies. Readings/samples have API, bulk POST, CSV import, admin, and are in the `/api/sync/` token.
- Seeded demo series now produce readings every 0.5 h and lab samples every 2 h (synthetic data).
- Verified: backend pytest 155 passed; local smoke_live 127/127 (--roles) after migrating the previous local DB (real legacy data) and re-seeding; jsdom web smoke 60/60; Android 19 unit tests + assembleDebug OK.
- NOT done: phone/web screens for organism choice, sample entry, fit display; Part 1 items (AuditLog, registration approval, Cloudinary) are outside the overnight order and not started; KineticFit is never filled (Part 6).

## Part 4 - KPIs (overnight run)
- KPIs now come from samples: titre, Yp/s, % of theoretical (only where the organism has a stoichiometric maximum), Yx/s (DCW or OD600 x gDCW_per_OD, labelled estimated), productivity, substrate conversion %, max observed mu, doubling time, with units; "check data" flag when Yp/s exceeds the theoretical maximum.
- Frozen when a batch becomes Completed (`kpi_snapshot`), live again if re-opened; a completed batch with no samples is not frozen.
- Dashboard: grouped by organism and product (preset name when linked); the old cross-organism averages of T/pH/DO/yield were removed from `/api/dashboard/summary/`. New API `/api/batches/<id>/golden-compare/` (current X vs best past batch of the same organism); biomass X added to the trajectory variable list. New KPI cards + per-batch "check data" line in web and Android; glossary extended.
- Bug found and fixed on the way: keyword linking mapped "Lactobacillus plantarum" to Bacillus (substring); order fixed and tested.
- Verified: backend pytest 163 passed (8 new KPI tests); local smoke_live 127/127; jsdom web 60/60; Android 19 unit tests + assembleDebug OK (fresh local DB, migrated + seeded).
- NOT done: a dedicated per-batch "current vs best past" chart screen in the apps (API only); KPI screens were not run on a device/browser beyond jsdom; APK not re-uploaded (no push yet).

## Part 5 - kinetic model (overnight run)
- The base/extended model (batch mode) already existed from the Part B reconciliation. New: RK4 vs scipy LSODA cross-check tests (<1 % at dt 0.05 h, 5 cases), numpy 2.5.5 + scipy 1.18.1 pinned in requirements, `make_rates` exposed, organism preset defaults when a batch is selected, S0/X0 from the batch fields, `time_to_95pct_substrate_h` in every result, what-if endpoint + six sliders in the web and Android Kinetic Simulator (baseline vs dashed what-if, deltas of titre / productivity / time to 95 % substrate).
- Verified: backend pytest 171 passed; local smoke_live 130/130; jsdom web 64/64 (one earlier run showed 61/64 with 3 failures that I could not reproduce in three later runs; cause not identified, likely timing in the test harness); Android 19 unit tests + assembleDebug OK.
- NOT verified: Android sliders/charts on a device; scipy on Render (requirements changed, not deployed).

## Part 7 - AFIE Layer 1 + phase detection (overnight run)
- Layer 1: organism-aware bands, DO skip for anaerobic/microaerophilic/yeast ethanol phase, hysteresis (0.1 pH, 0.5 C, 5 % DO), one open alert per variable per batch with count/last-seen, Low-Critical level by distance and duration, T above T_max Critical; runs automatically when readings are added, plus `/api/afie/evaluate-batch/<id>/`. Phase detection from biomass samples (lag/exponential/deceleration/stationary/death) feeds `Batch.phase`.
- Verified: backend pytest 183 passed (12 new AFIE/phase tests incl. hysteresis, de-dup, idempotency, synthetic phase curves).
- NOT done (future work): Layer 2 and Layer 3, CUSUM, anomaly-aware refit; apps do not display the new alert fields; the AFIE screen still uses the old stateless thresholds; interpretation choices (DO margin, level cut-offs, death band) are mine and listed in docs/SCIENCE.md.

## Part 10 - images (overnight run): PARTLY done
- **STOPPED on the new images, as the spec requires:** `assets/images/` does not exist in the repo and none of the 10 SVGs is anywhere in it (login_hero, dashboard_banner, batches_header, batches_empty, digital_twin_header, afie_header, alerts_empty, profile_lab_header, report_header, yeast_micrograph). Nothing was invented or substituted. Please add the files to `assets/images/` and I will place them.
- **Half-cut fix applied to the images that already exist** (web + Android): no fixed height with object-fit cover / ContentScale.Crop any more. Web: banners `width:100%; height:auto; object-fit:contain`, photos `aspect-ratio:16/9; object-fit:contain` with no `overflow:hidden` parent, login/register hero in normal flow with the image's own aspect ratio. Android: `SectionBanner` and `PhotoCard` use `ContentScale.Fit` with `aspectRatio` (max width 640 dp); their old `height` parameters are ignored.
- Verified: headless Chrome screenshots of the login page (500 px viewport) and of a test page with the real banners/photo at 500 px show every image in full. NOT verified: 360/768/1440 px layouts of the logged-in screens in a real browser (headless Chrome has a 500 px minimum width; 1440 screenshot taken but not inspected), no phone/tablet Compose preview or device run; the Android layout was only compiled.
- Verified after the change: jsdom 64/64, local smoke_live 130/130, Android build + 19 unit tests.

## App screens for the new science (morning run, phone + web)
- **Batch create/edit:** organism dropdown (Admin-editable presets from `/api/organisms/`; picking one fills the organism name and the target/current temperature and pH, and shows its T/pH/DO ranges), substrate name, S0 (g/L), X0 (g/L), mode (batch / fed-batch "not modelled"), units on every field. Existing ids kept (`batch_form_organism_input`, `..._yield_input`, ...).
- **Batch detail:** current phase, 8 KPI cards with units (titre, Yp/s, % of theoretical, Yx/s "est." when from OD600, productivity, substrate conversion, max mu, doubling time), "check data" banner, samples table (biomass shown "estimated" when derived from OD600), add-sample form (Operator/Admin only; time, biomass, OD600, substrate, product), open alerts with severity, count and last seen. Data from `/samples/`, `/kpis/`, `/alerts/?batch=&state=open`.
- **Kinetic Simulator:** "Use this batch" loads S0, X0, T (setpoint) from the batch, the organism's typical kinetics (not fitted) and a duration covering the last sample, switches to the extended model; running overlays the batch's samples as dots. Web also has "Open in Kinetic Simulator" on the batch detail. The batch dropdown now lists planned batches too.
- **Tests:** Android 25 unit tests pass (6 new: sample validation, S0/X0 request, use-batch fill); new committed jsdom test `web/tests/ui_science_smoke.js` 36/36 against a local seeded backend (form, samples, KPIs, check-data flag, simulator overlay; it creates and deletes one batch); backend pytest 183 passed (no backend change). TEST_IDS 210 -> 239 literal/pattern tags, none removed.
- **NOT verified:** the Android screens were compiled and unit-tested only, not run on a device or emulator; the web screens ran in jsdom only, not in a real browser (no visual check of layout); the Render backend must already have the samples/KPI/alert endpoints (not pushed/deployed yet).

## Role-based UI + profile details (high-priority demo block)
- **Backend:** `User` gets `employee_id` (Admin-only), `designation`, `department`, `phone` (migration core 0003). Profile API returns them plus read-only `last_login`, `date_joined`, `capabilities` (generated from `ROLE_CAPABILITIES` in `core/permissions.py`) and `batches_created`. Users PATCH name/phone/designation/department/organization/bio; role, employee_id and activation stay Admin-only (`/api/auth/users/<id>/`). `GET /api/batches/?mine=true` for the operator's "My batches". `seed_demo` sets fictional details (Admin: Lab Manager, Operator: Process Operator, Viewer: QA Analyst; 555 phone numbers).
- **Web + Android:** Viewer: "Read-only access" banner, no create/edit/delete/add-sample/mark-read buttons, no AFIE & AI tab (deep link redirects), nav = Dashboard, Batches, Simulator, Alerts, Profile. Operator: dashboard shows "My batches"; no user management. Admin: Users list with details, employee-ID edit, role change, and an organism-preset editor (new screen/route). Dashboard header "Signed in as <name> · <Role>" with a role-coloured badge. Profile: all new fields, role badge, joined/last login, "What you can do" list, batches-created count.
- **Left out on purpose:** "samples added" and "alerts acknowledged" counts - Sample and Alert carry no author, so a count would be invented (needs the AuditLog, Part 1, not built). "Report generate" buttons: none exist in either app, so nothing to hide.
- **Known gap (UI-level only):** server-side, stateless AFIE evaluate and AI recommend remain callable by a Viewer (existing, tested behaviour: `test_afie_rules_and_evaluate_with_rbac`); the apps just hide them. Tightening the server is a one-line permission change plus test updates if wanted.
- **Verified:** backend pytest 193 passed (10 new in `core/test_profiles.py`: per-role profile update permissions, employee_id/role admin-only, last_login on login, mine filter, viewer 403s); Android 33 unit tests pass (8 new `RolePolicyTest`); jsdom `web/tests/ui_roles_smoke.js` 44/44 and `ui_science_smoke.js` 36/36 vs a local seeded backend. TEST_IDS now 277 tags, none removed.
- **NOT verified:** Android UI not run on a device (compile + unit tests only); web only in jsdom (no real browser/visual check); the Render DB needs deploy + `migrate` + `seed_demo` before the new fields appear there; the APK on the release is from the previous commit (not rebuilt/uploaded for this block).

## Server-side RBAC for AFIE/AI + AFIE page fixes
- `POST /api/afie/evaluate/` and `POST /api/ai/recommend/` now require Operator/Admin (Viewer 403, anonymous 401). Existing test `test_afie_rules_and_evaluate_with_rbac` (which allowed Viewer evaluate) was rewritten; new `test_ai_recommend_rbac_viewer_403_operator_admin_200`, `test_afie_evaluate_unauthenticated_401`; `smoke_live.py` updated to match.
- AFIE page bug "[object HTMLDivElement]": cause was passing an array to `replaceChildren`/`append` (the recommendation list and the findings list were stringified). Fixed by spreading; regression checks in `web/tests/ui_roles_smoke.js`.
- Invented "Predicted gain: 10%": the rule-based fallback computed a made-up score. Fallback now returns `predicted_yield_gain_pct: null` and both apps show "not estimated (rule-based mode has no yield model)"; a real number is shown only when Claude returned one, labelled "Model-estimated gain".

## Batch PDF report (demo version of spec Part 9)
- `GET /api/batches/<id>/report.pdf` (ReportLab + matplotlib, pinned in requirements; `pypdf` pinned for tests). Any signed-in role (Admin, Operator, Viewer) can download; anonymous 401, unknown batch 404. Generated on demand, nothing stored.
- Contents: Ferovia logo (vector) + title header on every page; batch information with units; T/pH/DO vs time with setpoint line, in-spec band (T ±1 °C, pH ±0.2) / DO lower-limit band and orange alert periods; X/S/P sample points with the Kinetic Simulator curve of the batch (typical organism parameters, labelled NOT fitted) and a samples table (OD600-derived biomass marked "est."); KPI table with units, % of theoretical yield and the "check data" flag (frozen note for completed batches); alerts table (raised, variable, severity, level, count, status, last seen); the rule-based recommendation with its source (the Claude API is not called for reports and AI history is not stored, so it is always `fallback`, with no yield-gain number); footer "Generated by <user> (<role>) at <UTC time>" and "Page n of m".
- Honest sections: "Fitted parameters: not available (parameter fitting is future work)" and "Audit trail: not available (the audit log is future work)". Batches with no readings/samples/alerts say so instead of showing values; missing S0/X0 print "–".
- Apps: "Download report (PDF)" on the batch detail for all roles (`batch_detail_report_btn`). Web: authenticated fetch -> file download. Android: DownloadManager to Downloads with the bearer token, then a PDF-viewer intent when the download completes.
- Verified: backend pytest 205 passed (10 new in `batches/test_report.py`: completed + running batch, all sections, placeholders, check-data flag, every role, 401, 404, escaping); Android 36 unit tests; jsdom roles smoke 51/51 (viewer downloads a real PDF > 5 kB through the button) and science smoke 36/36; the PDF pages were also rendered to images and looked at (layout, charts, logo). TEST_IDS 280 tags.
- NOT verified: the Android DownloadManager + PDF viewer flow on a device (only the helper functions are unit-tested); the web download in a real browser (jsdom stubs the blob URL); the report on Render (needs push; adds matplotlib/reportlab to the build).
- Report verified on Render after the push (Viewer account, batch FERM-2026-001): HTTP 200, `application/pdf`, attachment filename, 4 pages, all sections present; first request took about 23 s on the free instance (cold start + chart rendering). APK rebuilt and uploaded (sha256 7e75151a...). Security Review on dc42c04: success (backend pytest 205 passed, k6 293/293 checks, gate open_critical 0, open_high 0, score 99). Android E2E (Appium): still running at the time of writing, no pass/fail counts yet.

## Small fixes: stray "null" and add-sample validation
- Stray "null" on the web batch detail: `Element.append(null)` writes the text "null"; the optional photo and the Edit/Delete row (null when there is no photo / for Viewers) were passed straight to `append`. Fixed with a null-safe `addAll`. Also: S0/X0/other numbers that are null now print "–" (web and Android; Android DTO fields S0/X0/mode are nullable), and "Use this batch" no longer writes "null" into the simulator fields.
- Add-sample validation (web + Android): time plus biomass (g DCW/L) OR OD600 is enough; substrate and product are optional; a sample with neither biomass nor OD600 is rejected with a clear message. The backend rule is unchanged (it still accepts any one measured value, e.g. from CSV/API). No sample edit/delete (not requested).
- Verified: jsdom science smoke 41/41 (new: null S0/X0 legacy batch shows "–" and no "null" text, substrate-only rejected, OD600 alone accepted), roles smoke 51/51, Android unit tests pass (new cases for the biomass-or-OD600 rule and null S0/X0). Backend untouched (pytest 205 passed on the previous commit).

## Android report download fix
- Cause: the report was fetched with DownloadManager, whose request carried the JWT only as a header snapshot and bypassed the app's OkHttp client (no refresh on 401, no long timeout for the ~23 s generation), so it reported "Download unsuccessful".
- Fix (Android only): the PDF is now downloaded with the app's authenticated OkHttp client (JWT interceptor, token-refresh authenticator, 75 s read timeout), saved to Downloads via MediaStore as `Ferovia_<batch_code>_report.pdf` (application/pdf; Android 8/9 use the public Downloads folder + media scanner), a progress indicator shows while it generates (`batch_detail_report_progress`), then it opens with ACTION_VIEW through the content Uri with FLAG_GRANT_READ_URI_PERMISSION. No PDF app: "Saved to Downloads. Install a PDF viewer to open it."
- Tests: unit test for the request (Bearer header, Accept, URL), file-name tests updated. 38 unit tests pass. NOT verified on a device or emulator (the download/open flow itself).

## Roles redesign: Admin / Employee + designation
- Viewer role removed. 16 permission codes; designations are Admin-editable; seeded: Process Operator, QC Analyst, Process Engineer.
- Migration: operator -> Process Operator; only viewer@ferovia.local -> QC Analyst; all other viewers -> no designation (view-only). seed_demo adds qc@ and engineer@.
- Web and Android: controls follow the permission codes; Roles & permissions grid; designation assigned per user (no longer free text edited by the user).
- Also: check-deploy.txt regenerated by run_scans.sh; strict CSP on HTML error pages; per-worker Selenium batch prefix; ReDoc pinned to 2.1.5.

## Admin-managed accounts (2026-12-13)

- Public self-registration removed (API, web, Android). Older entries above that mention it are history.
- Admin adds employees (one-time temporary password), forced password change, deactivate / reactivate, password reset. Server-side permission `user.manage`.
- APKs built before this change still show "Register" (it now fails) and have no set-password screen: install the new APK.
