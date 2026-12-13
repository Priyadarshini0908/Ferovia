# Ferovia (FermentIQ)

**Open the web app: https://priyadarshini0908.github.io/Ferovia/** (same data as the Android app, live-synced every 5 s; deep links such as `/Ferovia/#/batches` work). Test reports: `/Ferovia/reports/`.

AI-powered fermentation monitoring platform built as a **native Android application** (Kotlin + Jetpack Compose) backed by a **Django REST Framework** API.

This repository is structured to satisfy three QA & Engineering evaluation briefs:
- **Brief A:** Android Appium E2E Automation + GitHub Actions CI/CD + GitHub Pages Reporting
- **Brief B:** Backend Security Assessment (SAST, DAST, Dependency Scanning, Functional API Testing)
- **Brief C:** Performance & Load Testing (k6 primary execution + Artillery & JMeter scripts)

---

## Install the app (scan to download)

<img src="docs/qr/ferovia-apk-qr.png" alt="QR code: download Ferovia APK" width="220">

Scan with the phone camera, or open
`https://github.com/Priyadarshini0908/Ferovia/releases/latest/download/ferovia.apk`.
The APK talks to the live backend `https://ferovia-backend-knl6.onrender.com/` (free tier: the first request after idle takes ~30-60 s).
Android will ask to allow "Install unknown apps" for the browser. Demo logins: see `docs/RENDER_DEPLOY.md` (accounts `admin@`, `operator@`, `qc@`, `engineer@ferovia.local`; see [Accounts and permissions](#accounts-and-permissions)).
The link only works for people who can see the repository: the repo must be **public** (see `docs/RELEASE.md`).

## Web version

Browser client (same backend, same navy theme): https://priyadarshini0908.github.io/Ferovia/ - source in `web/`. Needs `CORS_ALLOWED_ORIGINS=https://priyadarshini0908.github.io` on Render (`docs/RENDER_DEPLOY.md`). Test reports: https://priyadarshini0908.github.io/Ferovia/reports/

## Accounts and permissions

There are two account types: **Admin** and **Employee**. An Admin has every permission. An Employee has the permissions of their **designation**; with no designation they can only view batches. The three standard designations are reset to the table below on every deploy (`seed_demo`); custom designations are left alone. Admins edit designations under *Admin settings -> Roles & permissions* and assign them in the Users list. The server checks the permission code on every request (403 otherwise); the apps show only the controls the signed-in user's codes allow. There is no Viewer role.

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
| `qc.verify` | Mark a sample *QC verified* (who and when are stored; editing the sample clears it) | yes | - | yes | - |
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

- *Profile -> the Settings gear -> Users -> Add employee*: name, email, phone, employee ID, designation. The server generates a temporary password, shows it once (with a copy button) and stores only its hash.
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
| **Android App** | Kotlin, Jetpack Compose (Material 3), MVVM, Hilt, Retrofit + OkHttp, Room, DataStore, Vico, Navigation Compose (`minSdk 26`) |
| **Backend API** | Django, Django REST Framework, SimpleJWT (with token blacklist), SQLite, `drf-spectacular`, `django-cors-headers`, `django-environ`, Gunicorn, WhiteNoise |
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
├── backend/                      # Django REST API + Digital Twin + AFIE + AI service
├── appium-tests/                 # Appium E2E suite (POM, 400 test cases, Excel report: Summary + Details)
├── selenium-tests/               # Selenium: tests/login-tests.js (JavaScript, Mocha) and the Python suite
├── api-tests/                    # Functional API & DAST pytest suites
├── security/                     # SAST/DAST configs, checklists, security catalog & report scripts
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

## Project Status

See [`PROGRESS.md`](PROGRESS.md) for current phase status, executed commands, real outputs, and pending manual steps.


## Limitations (what the code does NOT do)
- The simulator ("Kinetic Simulator") is **batch mode only**, one limiting substrate, constant volume. Fed-batch (feed term + volume balance) is not modelled; the batch `mode` field can say fed-batch but nothing is simulated for it.
- No Haldane substrate inhibition and no kLa oxygen transfer; **pH and dissolved oxygen are recorded, charted and used by the AFIE rules but are not part of the kinetic model**. Temperature enters only the extended model (Rosso CTMI).
- **Parameters are not fitted to data**: organism presets and simulator presets are typical textbook-style defaults (not validated against any strain), and the RMSE against recorded samples is descriptive only. The page is called "Kinetic Simulator"; it becomes "Digital Twin" only when parameter fitting (spec Part 6) works. The `KineticFit` table and API exist but nothing fills it.
- Readings (online) and samples (offline) are entered by hand, by CSV or through the API; there is no live sensor stream (ESP32 + MQTT is future work). Charts show "recorded" data.
- AFIE: only **Layer 1** (organism-aware ranges, hysteresis, de-duplication, phase detection) is implemented in the backend. Layer 2 (model-based anomaly), Layer 3 (trend forecast, CUSUM) are not. The apps' AFIE screen still uses the older stateless thresholds and does not show the new alert level / occurrence count yet.
- AI suggestions (Claude API or the rule-based fallback) are advisory and not validated by plant trials; nothing changes a batch automatically. The structured JSON, twin-verified recommendations (spec Part 8) are not implemented.
- Not implemented from the master spec: PDF report (Part 9), Cloudinary photo storage, AuditLog, registration approval (Part 1 items 2-4), Part 3 monitoring charts with setpoint lines and alert bands, Part 6, Part 8, the new images of Part 10 (the SVG files are not in the repository), the spec's extra Selenium/security-mapping tests (Part 11). SQLite is the local default and Render uses PostgreSQL; the SQLite-to-Postgres data-migration script was not written.
- The apps do not yet have screens to choose an organism preset, enter samples or show fits; the API supports these.
- See `docs/SCIENCE.md` for equations, KPI definitions and AFIE rules, and `PROGRESS.md` for what was verified and what was not.
