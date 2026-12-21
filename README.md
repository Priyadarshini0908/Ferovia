<p align="center"><img src="ferovia_brand/logo/ferovia_icon_dark.svg" width="120" alt="Ferovia logo"></p>

# Ferovia

**Monitor. Predict. Verify.**

**Open the web app: https://priyadarshini0908.github.io/Ferovia/** (same data as the phone apps, live-synced every 5 s; deep links such as `/Ferovia/#/batches` work). Test reports: `/Ferovia/reports/`.

Ferovia is a fermentation monitoring platform that follows a batch through its whole industrial lifecycle: **Planned, Prepared, Running, Completed, Downstream, Released**.
One **Django REST Framework** API (live on Render, PostgreSQL) serves three clients that always show the same data: a **web app** (`web/`), a **Flutter app** (`flutter_app/`, the phone app) and the original **native Android app** (`app/`, Kotlin + Jetpack Compose).
The rules (who may do what, what must be recorded before a step) are enforced by the server, so every client behaves the same.

This repository is structured to satisfy three quality & engineering evaluation briefs:
- **Brief A:** Android Appium E2E Automation + GitHub Actions CI/CD + GitHub Pages Reporting
- **Brief B:** Backend Security Assessment (SAST, DAST, Dependency Scanning, Functional API Testing)
- **Brief C:** Performance & Load Testing (k6 primary execution + Artillery & JMeter scripts)

---

## Using it

* **Web:** https://priyadarshini0908.github.io/Ferovia/ (nothing to install).
* **Phone (Flutter), Android:** scan the QR code or open <https://github.com/Priyadarshini0908/Ferovia/releases/latest/download/ferovia.apk> and install the file (allow installs from this source once). It is the Flutter app, release v1.1.0, and talks to the live backend `https://ferovia-backend-knl6.onrender.com/` (free tier: the first request after idle takes about 30-60 s). To build it yourself: `flutter build apk --release` in `flutter_app/` ([`flutter_app/README.md`](flutter_app/README.md)).

  <img src="docs/qr/ferovia-apk-qr.png" width="160" alt="QR code: download the Ferovia phone app (APK)">
* The upload workflow "Flutter - Firebase App Distribution" exists ([docs/FIREBASE_DISTRIBUTION.md](docs/FIREBASE_DISTRIBUTION.md)) but the Firebase project is not set up, so there is no tester link; the release APK above is the install path.
* Demo logins: [`docs/RENDER_DEPLOY.md`](docs/RENDER_DEPLOY.md), [Accounts and permissions](#accounts-and-permissions) (`admin@`, `operator@`, `qc@`, `engineer@ferovia.local`; passwords are environment variables, never in the repository) and the one-page walk-through [`docs/DEMO_CHECKLIST.md`](docs/DEMO_CHECKLIST.md).

## The batch lifecycle

`Planned -> Prepared -> Running -> Completed -> Downstream -> Released` (Paused and Aborted are side states). Each step needs its own permission and its own gate:
the five **upstream records** (media lots, sterilisation F0, seed train, probe calibration, strain) must exist before a batch can be Prepared or Running; after Completed an operator records the four
**downstream steps** (harvest, separation, purification, formulation and packaging) and the yield cascade is calculated; a QC Analyst enters the **final product QC** and may **reject samples** with a reason;
**Release** is blocked until every sample is verified or rejected, all downstream steps and the product QC are recorded. Released is final, and the report carries a **traceability chain** (product, downstream, batch, seed train, media lots, strain).
Full rules and endpoints: [`docs/LIFECYCLE.md`](docs/LIFECYCLE.md).

## Web version

Browser client: https://priyadarshini0908.github.io/Ferovia/ - source in `web/`. Navigation is **Home** (a task list for your role), **Batches**, **Alerts** and **Settings**.
A batch opens with a lifecycle stepper and four tabs in the order the batch record is made: **Overview**, **Process** (upstream preparation, readings, samples, with a jump bar), **Analysis** and **Downstream** (steps, QC and release, report, traceability).
**The Kinetic Simulator, AFIE and the ML prediction are in the Analysis tab of a batch** (Home, Batches, open a batch, Analysis; shown to roles with the simulator or AI permission), pre-filled from that batch.
**Settings** reads: My account (with the employee ID, no ID badge), Users and employees, Roles and permissions, Organism presets, Alert thresholds, Sample defaults, About (the last three according to permission). Needs `CORS_ALLOWED_ORIGINS=https://priyadarshini0908.github.io` on Render (`docs/RENDER_DEPLOY.md`). Test reports: https://priyadarshini0908.github.io/Ferovia/reports/

## Flutter app (the phone app)

`flutter_app/` is a Flutter (Dart) app. It uses the **same live backend** as the web app and the Kotlin app, so data and permissions are identical. It has the full lifecycle
(stepper, upstream records, downstream cascade, product QC, sample rejection, release, traceability and the PDF report) and the same navigation as the web app: Home, Batches, Alerts, Settings.
The Simulator, AFIE, AI advice and ML prediction are in the **Analysis** tab of a batch. The Flutter SDK lives outside the repo (here `D:\flutter`, Flutter 3.50.x).

```text
flutter_app/
├── pubspec.yaml            # dependencies (provider, http, flutter_secure_storage, fl_chart, qr_flutter, file_picker ...)
├── lib/
│   ├── main.dart, app.dart # start-up, theme/route wiring
│   ├── config.dart         # API base URL (--dart-define=API_BASE_URL, default = the Render backend), app version
│   ├── theme.dart          # Ferovia colours, Poppins, dark/light themes
│   ├── api/                # HTTP client with JWT refresh
│   ├── models/             # plain Dart models of the API responses
│   ├── state/              # ChangeNotifier controllers (auth, batches, alerts, profile, admin, prefs ...)
│   ├── policy/             # RolePolicy: what is shown follows permission codes, never role names
│   ├── screens/            # login, home, batches, batch detail (tabs under screens/batch/), alerts, settings (My account, users, roles)
│   └── widgets/            # shared widgets (skeleton loaders, cards, signature pad ...)
├── test/                   # widget + logic tests against a fake backend (flutter test)
├── assets/                 # brand kit (icon, illustrations) and Poppins fonts
└── android/                # Android host project (icon, splash, manifest, Gradle)
```

**Open it in Android Studio and press Run:** *File > Open* and choose the `flutter_app` folder (not the repo root); install the **Flutter** plugin the
first time (it adds Dart) and point *Settings > Languages & Frameworks > Flutter* at the Flutter SDK; let *Pub get* finish; plug in a phone with USB
debugging (or start an emulator), pick it in the device drop-down and press the green **Run** button. Details, a different server URL and terminal
commands: [`flutter_app/README.md`](flutter_app/README.md). Tests: `cd flutter_app && flutter analyze && flutter test`. Release APK: `flutter build apk --release`.

## Machine-learning model

A scikit-learn RandomForestRegressor (final titre and Yp/s) and an IsolationForest (anomaly flag), trained on the Kinetic Simulator with noise, are served
by `POST /api/ml/predict/` (permission `ai.recommend`). Training code: `ml/`. Honest scores, limits (the model does not transfer to an unseen organism and scored
poorly on the app's own synthetic demo batches) and the model card: **[`docs/ML_MODEL.md`](docs/ML_MODEL.md)**. It is used from the Analysis tab of a batch ("Predict with ML": predicted titre and Yp/s with a range, and an anomaly check of the measured samples).

## Accounts and permissions

There are two account types: **Admin** and **Employee**. An Admin has every permission **except `qc.verify`** (segregation of duties: only a QC Analyst can verify samples; an Admin can assign the QC Analyst designation to someone). An Employee has the permissions of their **designation**; with no designation they can only view batches. The three standard designations are reset to the table below on every deploy (`seed_demo`); custom designations are left alone. Admins edit designations under *Admin settings -> Roles & permissions* and assign them in the Users list. The server checks the permission code on every request (403 otherwise); the apps show only the controls the signed-in user's codes allow. There is no Viewer role.

| Permission | What it allows | Admin | Process Operator | QC Analyst | Process Engineer |
|---|---|---|---|---|---|
| `batch.view` | View the dashboard, batches, samples, KPIs and alerts | yes | yes | yes | yes |
| `batch.create` | Create batches (also CSV import) | yes | - | - | yes |
| `batch.edit_setpoints` | Edit batch details and setpoints | yes | - | - | yes |
| `batch.operate` | Start, pause and abort batches | yes | yes | - | - |
| `batch.complete` | Mark a batch Completed | yes | - | - | yes |
| `batch.reopen` | Reopen a Completed batch | yes | - | - | - |
| `batch.delete` | Delete batches | yes | - | - | - |
| `reading.add` | Add sensor readings (manual and CSV) | yes | yes | - | - |
| `sample.manage` | Add and edit lab results (samples) | yes | - | yes | - |
| `sample.delete` | Delete samples | yes | - | - | - |
| `upstream.record` | Record media, sterilisation, seed train, probe calibration, strain (batch Planned or Prepared) | yes | yes | - | - |
| `downstream.record` | Start Downstream and record harvest, separation, purification, formulation | yes | yes | - | - |
| `product_qc.enter` | Enter the final product QC (purity, potency) | **-** (QC only) | - | yes | - |
| `sample.reject` | Reject a sample with a reason | **-** (QC only) | - | yes | - |
| `batch.release` | Release a batch (gated) | **-** (QC only) | - | yes | - |
| `qc.verify` | Mark a sample *QC verified* (who and when are stored; editing the sample clears it) | **-** (QC only) | - | yes | - |
| `alert.acknowledge` | Acknowledge alerts | yes | yes | - | - |
| `alert.thresholds` | Edit the temperature, pH and DO alert limits of organism presets | yes | - | - | yes |
| `simulator.run` | Run the Kinetic Simulator | yes | - | - | yes |
| `ai.recommend` | Run AFIE evaluations and AI recommendations | yes | - | - | yes |
| `report.generate` | Download batch reports (PDF) | yes | - | yes | yes |
| `device.view` | View devices | yes | yes | - | yes |
| `device.manage` | Manage devices | yes | - | - | - |
| `organism.manage` | Edit organism presets | yes | - | - | - |
| `user.manage` | Manage users and their designations | yes | - | - | - |

`device.view` / `device.manage` are defined for later use: there are no device screens or endpoints yet.

**Accounts are created by an Admin** (there is no self-registration):

- *Settings -> Users and employees -> Add employee*: name, email, phone, employee ID, designation. The server generates a temporary password, shows it once (with a copy button) and stores only its hash.
- At first sign-in the app and the web page require a new password before anything else; the API refuses other requests until then. New passwords need at least 8 characters with upper and lower case letters, a number and a symbol.
- An Admin can change a designation, deactivate or reactivate an account, and reset a password (new one-time password). Deactivating or resetting ends that person's sessions.
- A non-Admin who is given `user.manage` can only manage accounts and designations within their own permissions.
- `seed_demo` runs on every deploy and resets the demo accounts' passwords and designations; a deactivated demo account stays deactivated.

Demo accounts created by `seed_demo` (passwords come from environment variables, never from the repository):

| Login | Account / designation | Password variable |
|---|---|---|
| `admin@ferovia.local` | Admin | `SEED_ADMIN_PASSWORD` |
| `operator@ferovia.local` | Employee, Process Operator | `SEED_OPERATOR_PASSWORD` |
| `qc@ferovia.local` | Employee, QC Analyst | `SEED_VIEWER_PASSWORD` (name kept so existing secrets keep working) |
| `engineer@ferovia.local` | Employee, Process Engineer | `SEED_OPERATOR_PASSWORD` |

Upgrading an older database: the migration keeps Admins, turns `operator` into Employee / Process Operator and the demo `viewer@ferovia.local` into Employee / QC Analyst. **Every other former viewer becomes an Employee with no designation (view-only)**, so nobody gains write access until an Admin assigns a designation.

## Locked Tech Stack

| Layer | Technology |
|---|---|
| **Flutter App** | Flutter 3.50 / Dart, Provider, `http`, `flutter_secure_storage`, `fl_chart`, `qr_flutter` (`flutter_app/`) |
| **Android App** | Kotlin, Jetpack Compose (Material 3), MVVM, Hilt, Retrofit + OkHttp, Room, DataStore, Vico, Navigation Compose (`minSdk 26`) |
| **Backend API** | Django, Django REST Framework, SimpleJWT (with token blacklist), PostgreSQL on Render (SQLite locally), `drf-spectacular`, `django-cors-headers`, `django-environ`, Gunicorn, WhiteNoise |
| **ML** | scikit-learn (RandomForestRegressor, IsolationForest), joblib; see `docs/ML_MODEL.md` |
| **AI Integration** | Anthropic Python SDK (`anthropic`), backend-only (`ANTHROPIC_MODEL` via env, deterministic rule-based fallback when `ANTHROPIC_API_KEY` is unset) |
| **E2E Automation** | Python, `pytest`, `Appium-Python-Client` (UiAutomator2), POM, `pytest-xdist`, `pytest-rerunfailures`, `pytest-html`, `pytest-json-report`, `openpyxl` |
| **API / Security** | `pytest` + `requests`, Semgrep, Bandit, Trivy, Gitleaks, OWASP Dependency-Check, `pip-audit`, OWASP ZAP baseline |
| **Load Testing** | k6 (executed), Artillery, JMeter |
| **CI/CD & Hosting** | GitHub Actions, GitHub Pages (`gh-pages`), Render (`render.yaml`) |

---

## Repository Structure

```text
.
├── app/                          # Native Android Kotlin/Compose project
├── flutter_app/                  # Flutter (Dart) version of the mobile app, same backend
├── ml/                           # scikit-learn training script and metrics (model card: docs/ML_MODEL.md)
├── web/                          # Static web client (GitHub Pages)
├── backend/                      # Django REST API + Digital Twin + AFIE + AI service
├── appium-tests/                 # Appium E2E suite (POM, 400 test cases, Excel report: Summary + Details)
├── selenium-tests/               # Selenium: tests/login-tests.js (JavaScript, Mocha) and the Python suite
├── load-tests/                   # k6, Artillery, and JMeter load test scripts
├── docs/                         # Architecture, applicability, test IDs, repo & runbooks
├── scripts/                      # Shared CI/CD helper scripts & pass/fail gates
├── .github/workflows/            # CI pipelines (android-e2e, security-review, load-test, pages)
├── Test Results/                 # Generated E2E Excel, HTML, JSON, Markdown, Screenshots, Logs
├── Vulnerability Test Results/   # Generated Security & Performance reports and Excel workbooks
├── .env.example                  # Environment variable template
├── PROGRESS.md                   # Phase-by-phase build & verification log
└── README.md
```

---

## Tests (real runs on `main`, 2026-12-21)

| Suite | Result | Where it runs |
|---|---|---|
| Backend (pytest) | 562 passed, 0 failed | local |
| Flutter (`flutter test`, `flutter analyze` clean) | 146 passed | local |
| Selenium, Python suite (web, all roles) | 700 passed, 0 failed, 2 skipped (HTTPS checks that only apply to the live site) | local; CI "Web CI/CD" runs it against the live site |
| Selenium, `login-tests.js` | 468 of 468 passed | local; CI |
| Android E2E (Appium, Kotlin app) | Full CI run on `polish` (2026-12-21, commit `b77980a`): 395 passed, 0 failed, 3 skipped of 398 (gate PASS). Earlier runs had `TC_PROF_010/011` failing (a keyboard covering the confirm-password field, fixed in the Kotlin app) and three timing-dependent cases that now wait for the app's 5-second sync | CI emulator |
| Security Review, Load Test (k6 baseline) | green on `b77980a` | CI |

See [`PROGRESS.md`](PROGRESS.md) for the phase-by-phase log and pending steps.

## Limitations (what the code does NOT do)
- The simulator ("Kinetic Simulator") is **batch mode only**, one limiting substrate, constant volume. Fed-batch is not modelled. No Haldane substrate inhibition and no kLa oxygen transfer; pH and dissolved oxygen are recorded, charted and used by the AFIE rules but are not part of the kinetic model. Temperature enters only the extended model (Rosso cardinal temperatures).
- **Parameters are not fitted to data**: organism and simulator presets are typical textbook-style defaults (not validated against any strain); the RMSE against recorded samples is descriptive only.
- Readings (online) and samples (offline) are entered by hand, by CSV or through the API; there is no live sensor stream (ESP32 + MQTT is future work).
- AFIE: only **Layer 1** (organism-aware ranges, hysteresis, de-duplication, phase detection) is implemented. Layer 2 (model-based anomaly) and Layer 3 (trend forecast, CUSUM) are not.
- AI suggestions (Claude API or the rule-based fallback) and the ML prediction are advisory and not validated by plant trials; nothing changes a batch automatically. The ML model does not transfer to an unseen organism.
- The native Android (Kotlin) app has not been adapted to the lifecycle: it keeps its old navigation and its start/create buttons are refused by the new server gates.
- Alert thresholds and Sample defaults are two views of the organism records (limits, and the OD600-to-biomass factor), not separate data; both apps have them. The full Organism presets editor is in both apps.
- Free-tier Render PostgreSQL has no backups and no recovery: take a manual backup (`pg_dump`, or Django `dumpdata` run with the code that matches the live schema) before any schema change.
- See `docs/SCIENCE.md` for equations, KPI definitions and AFIE rules, and `PROGRESS.md` for what was verified and what was not.
