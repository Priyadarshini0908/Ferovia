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
Android will ask to allow "Install unknown apps" for the browser. Demo logins: see `docs/RENDER_DEPLOY.md` (accounts `admin@`, `operator@`, `viewer@ferovia.local`).
The link only works for people who can see the repository: the repo must be **public** (see `docs/RELEASE.md`).

## Web version

Browser client (same backend, same navy theme): https://priyadarshini0908.github.io/Ferovia/ - source in `web/`. Needs `CORS_ALLOWED_ORIGINS=https://priyadarshini0908.github.io` on Render (`docs/RENDER_DEPLOY.md`). Test reports: https://priyadarshini0908.github.io/Ferovia/reports/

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
├── automation/                   # Appium E2E framework (POM, 400+ tests, report generators)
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
- The simulator ("Kinetic Simulator") is **batch mode only**, one limiting substrate, constant volume. Fed-batch (feed term + volume balance) is not modelled.
- No Haldane substrate inhibition and no kLa oxygen transfer; **pH and dissolved oxygen are recorded and charted but are not part of the kinetic model**. Temperature enters only the extended model (Rosso CTMI).
- Parameters are **not fitted to data yet**: presets are typical literature-style values (not validated), and the RMSE shown against recorded samples is descriptive only. The page will be renamed "Digital Twin" only when parameter fitting works.
- Readings and samples are entered by hand or by CSV; there is no live sensor stream (ESP32 + MQTT is future work). Charts show "recorded" data.
- AFIE rules and AI suggestions are advisory only and are not validated by plant trials; nothing changes a batch automatically.
- See `docs/SCIENCE.md` for the equations and `PROGRESS.md` for what is verified and what is not.
