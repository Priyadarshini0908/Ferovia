# Code map

Where each feature lives. `android/` below means `app/app/src/main/java/com/ferovia/app/`.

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
| Batch models | `backend/batches/models.py` | `Organism`, `Batch`, `Reading`, `Sample`, `KineticFit`. |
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
| Demo data | `backend/core/management/commands/seed_demo.py` | Creates the demo accounts and batches. |

## Web (`web/`, plain JavaScript)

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

## Tests

| Suite | Path | Run with |
|---|---|---|
| Backend | `backend/` (`pytest`) | `run_tests.ps1 backend` |
| Login (JavaScript Selenium) | `selenium-tests/tests/login-tests.js` | `run_tests.ps1 login` |
| Web (Python Selenium) | `selenium-tests/tests/` | `run_tests.ps1 selenium` |
| Live read-only smoke | `scripts/smoke_live.py` | `run_tests.ps1 smoke` |
| Android (Appium) | `appium-tests/` | `run_tests.ps1 appium smoke` |
