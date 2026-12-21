# Code map

Where each feature lives. `android/` below means `app/app/src/main/java/com/ferovia/app/`.

**Start here.** The product is the batch lifecycle (Planned, Prepared, Running, Completed, Downstream, Released), served by the Django API in `backend/` and used by two clients that offer the same features: the Flutter phone app (`flutter_app/`) and the web app (`web/`, published on GitHub Pages). The older Kotlin app (`app/`) is kept with its Appium suite but is not adapted to the lifecycle gates (see README, Limitations). Feature parity between Flutter and web: `docs/FEATURE_PARITY.md`. Rules of the lifecycle: `docs/LIFECYCLE.md`. Science: `docs/SCIENCE.md`. ML model card: `docs/ML_MODEL.md`.

| Folder | What is in it |
|---|---|
| `backend/core/` | Users, designations, permission codes, JWT, profile extras, activity log, `seed_demo` |
| `backend/batches/` | Batches, readings, samples, lifecycle, upstream records, downstream steps, release, traceability, KPIs, PDF report |
| `backend/intelligence/` | Kinetic simulator (`twin_v2.py`), AFIE rules and alerts, AI advice, ML prediction |
| `flutter_app/lib/`, `flutter_app/test/` | The phone app and its widget tests |
| `web/` | The web app (one `app.js`, `styles.css`, `index.html`), brand SVGs in `web/img/` |
| `ml/` | Training and evaluation of the ML model (`train_model.py`, `reports/metrics.json`) |
| `selenium-tests/` | Browser tests of the web app (pytest, plus `login-tests.js`) |
| `appium-tests/` | Device tests of the Kotlin app |
| `load-tests/`, `scripts/` | k6 load tests; CI, report and security tooling |
| `ferovia_brand/` | The brand kit (logo, palette, illustrations) |

## Backend (Django REST, `backend/`)

| Feature | File | What it does |
|---|---|---|
| Settings | `backend/ferovia/settings.py` | Database, JWT lifetimes, CORS, throttles, security headers. |
| Top-level URLs | `backend/ferovia/urls.py` | Health, sync, auth and API routes. |
| Login / JWT endpoints | `backend/core/urls.py`, `backend/core/views.py` | Login, refresh, logout, profile, change password, users. |
| JWT checking | `backend/core/authentication.py` | Rejects tokens that are no longer current. |
| Password rules | `backend/core/passwords.py` | Temporary passwords and strength rules. |
| Roles: permission codes | `backend/core/permission_codes.py` | The list of permission codes. |
| Roles: enforcement | `backend/core/permissions.py` | Checks a user's code on each request. |
| User and designation models | `backend/core/models.py` | `User` (admin or employee) and `Designation`. |
| Batch models | `backend/batches/models.py` | `Organism`, `Batch`, `Reading`, `Sample`. |
| Lifecycle rules | `backend/batches/lifecycle.py`, `views.py` (`BatchLifecycleView` and the status actions) | Which status may follow which, who may do it, what blocks a step; `GET /api/batches/<id>/lifecycle/`. |
| Upstream records | `backend/batches/upstream.py` (models, F0 calculation, checklist), `upstream_api.py` (serializers, views) | Media with lot numbers, sterilisation, seed train, probe calibration, strain; the gate before Prepared/Running. |
| Downstream, QC, release, trace | `backend/batches/downstream.py` (yield cascade, release blockers, genealogy, trace), `downstream_api.py` (views) | Downstream steps, final product QC, sample rejection, release, `/api/batches/<id>/trace/`. |
| Lifecycle part of the PDF | `backend/batches/report_lifecycle.py` | Upstream, cascade, QC and trace sections of the report. |
| Lab-data sanity check | `backend/batches/data_checks.py`, `management/commands/audit_samples.py` | Read-only: lists samples that break basic physics (changes nothing). |
| Organism defaults | `backend/batches/organism_defaults.py`, `seed_series.py` | Preset values; the synthetic demo curves. |
| Alert and AI models | `backend/intelligence/models.py` | Alerts and recommendation records. |
| Batch API | `backend/batches/views.py`, `serializers.py`, `urls.py` | Batches, readings, samples, CSV import, dashboard. |
| Simulator (current) | `backend/intelligence/twin_v2.py` | Monod growth model solved with RK4; `/api/digital-twin/v2/`. |
| Simulator (older endpoint) | `backend/intelligence/digital_twin.py` | `simulate_monod_rk4`, `/api/digital-twin/simulate/`. |
| KPI and yield | `backend/batches/science.py` | `yield_kpis`, `compute_kpis`: yields, titre, productivity. |
| Growth phases | `backend/batches/phases.py` | Detects the growth phase from biomass readings. |
| AFIE rules (manual check) | `backend/intelligence/afie.py` | `evaluate_telemetry`: findings for one set of values. |
| AFIE alerts (from readings) | `backend/intelligence/afie_l1.py` | `evaluate_new_readings`: raises alerts for a batch. |
| Alert API | `backend/intelligence/views.py` | List, unread count, mark as read. |
| AI recommendation | `backend/intelligence/ai_service.py` | AI advice, with a rule-based fallback. |
| PDF report | `backend/batches/report.py` | `build_report`: the batch PDF. |
| Sync | `backend/core/views.py` (`SyncView`) | `/api/sync/`: tells clients what changed, using ETag. |
| Certificates, signature, activity log, stats | `backend/core/profile_extras.py`, `backend/core/activity.py` | `/api/auth/certifications/`, `/signature/`, `/activity/`, `/stats/`; the middleware that records actions. Models `Certification`, `UserSignature`, `ActivityLog` in `core/models.py`. |
| ML prediction | `backend/intelligence/ml_views.py`, `ml_service.py`, `ml_features.py` | `POST /api/ml/predict/`: titre and Yp/s (random forest) and an anomaly check (isolation forest). Model file in `backend/intelligence/ml_model/`. |
| Demo data | `backend/core/management/commands/seed_demo.py` | Creates the demo accounts and batches. |

## Web (`web/`, plain JavaScript)

Routes: `#/` Home, `#/batches`, `#/batches/<id>` (tabs Overview, Process, Analysis, Downstream; `processTab` holds upstream, readings and samples, the report and traceability are a section of Downstream), `#/alerts`, `#/profile` (Settings: My account, Users and employees, Roles and permissions, Organism presets, About). The Simulator and AFIE live in the batch's Analysis tab.

| Feature | File | What it does |
|---|---|---|
| Page shell and config | `web/index.html`, `web/config.js`, `web/styles.css` | Loads the app and sets the API address. |
| Login and token renewal | `web/app.js` (`views.login`, `renewSession`, `raw`) | Signs in and renews the JWT for all requests at once. |
| Roles in the UI | `web/app.js` (`perms`, `can`) | Shows only what the signed-in role may do. |
| Dashboard | `web/app.js` (`views.dashboard`, `analyticsSection`) | KPI cards and charts. |
| Batches | `web/app.js` (`views.batches`, `views.batchForm`, `scienceSection`) | List, form, detail, readings and samples. |
| Simulator, AFIE, alerts | `web/app.js` | Screens calling the APIs above. |
| PDF report | `web/app.js` (`report.pdf` request) | Downloads the batch report. |
| Sync | `web/app.js` (`api/sync/` request, `renderSync`) | Polls for changes and shows "Synced". |

## Android (Kotlin, Jetpack Compose)

| Feature | File | What it does |
|---|---|---|
| App start | `android/MainActivity.kt` | Restores the session and starts navigation. |
| Navigation and alert badge | `android/ui/navigation/FeroviaNavHost.kt`, `Routes.kt` | Screens, bottom tabs, unread badge. |
| API calls | `android/data/remote/FeroviaApiService.kt` | Retrofit endpoints. |
| Token handling | `android/data/remote/AuthInterceptor.kt`, `TokenAuthenticator.kt`, `data/local/TokenDataStore.kt` | Adds, renews and stores the JWT. |
| Roles in the UI | `android/ui/RolePolicy.kt` | What each permission allows on screen. |
| Login | `android/ui/screens/auth/LoginScreen.kt`, `AuthViewModel.kt` | Sign-in screen. |
| First password | `android/ui/screens/auth/SetPasswordScreen.kt` | Forced password change. |
| Dashboard | `android/ui/screens/dashboard/DashboardScreen.kt`, `AnalyticsSection.kt` | KPI cards and charts. |
| Batches | `android/ui/screens/batches/BatchScreens.kt`, `BatchViewModels.kt`, `BatchValidation.kt` | List, detail, form and checks. |
| Report download | `android/ui/screens/batches/ReportDownload.kt` | Saves the PDF. |
| Simulator | `android/ui/screens/twin/TwinScreen.kt`, `TwinChart.kt` | Runs and plots the simulation. |
| AFIE | `android/ui/screens/afie/AfieScreen.kt` | Telemetry check screen. |
| Alerts | `android/ui/screens/alerts/AlertsScreen.kt` | Alert list and mark as read. |
| Profile, roles, settings | `android/ui/screens/profile/` | Account, user management, settings. |
| Sync chip | `android/ui/components/SyncComponents.kt` | Shows sync status. |

## Flutter app (`flutter_app/`)

The phone app. Tabs: Home, Batches, Alerts, Settings. A batch opens a tabbed page (`lib/screens/batch/`: upstream, downstream, analysis, report tabs; `stepper_card.dart` is the lifecycle stepper).

| Feature | File | What it does |
|---|---|---|
| Start, providers, sign-in switch | `lib/main.dart`, `lib/app.dart` | Builds the app, the signed-in controllers, shows Login or the tabs. |
| API client | `lib/api/api_client.dart` | JWT, refresh on 401, errors in plain words. Base URL: `lib/config.dart` (`--dart-define=API_BASE_URL`). |
| Permissions | `lib/policy/role_policy.dart` | Which buttons and tabs exist, by permission code. |
| Theme | `lib/theme.dart`, `lib/state/theme_controller.dart` | Ferovia colours, dark and light. |
| Shared widgets and test ids | `lib/widgets/common.dart` | `tagged()` gives each key widget a Key and a Semantics identifier for Appium. |
| Screens | `lib/screens/` | Login, dashboard (Home), batches, batch detail with its tabs, batch form, alerts, profile/Settings, users and roles. The simulator, AFIE and ML prediction are in `screens/batch/analysis_tab.dart`. |
| State | `lib/state/` | One controller per screen area (ChangeNotifier). |
| Signature pad | `lib/widgets/signature_pad.dart` | Draws and exports the PNG. |
| Tests | `flutter_app/test/` | Widget and logic tests with a fake backend (`test_helpers.dart`). |

## Brand

`ferovia_brand/` is the source kit; Flutter uses `flutter_app/assets/brand/` and `lib/theme.dart` (palette constants), web uses `web/img/` and CSS variables in `web/styles.css`. Wordmark is FEROVIA in capitals; the tagline "Monitor. Predict. Verify." appears only on the splash, the login and the README.

## ML (`ml/`)

`ml/train_model.py` trains the models, `ml/reports/metrics.json` holds the scores, `docs/ML_MODEL.md` is the model card.

## Tests

| Suite | Path | Run with |
|---|---|---|
| Backend | `backend/` (`pytest`) | `run_tests.ps1 backend` |
| Login (JavaScript Selenium) | `selenium-tests/tests/login-tests.js` | `run_tests.ps1 login` |
| Web (Python Selenium) | `selenium-tests/tests/` | `run_tests.ps1 selenium` |
| Live read-only smoke | `scripts/smoke_live.py` | `run_tests.ps1 smoke` |
| Android (Appium) | `appium-tests/` | `run_tests.ps1 appium smoke` |
