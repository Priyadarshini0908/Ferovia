> **Earlier version.** This page describes the first, native Kotlin (Android) version of Ferovia, kept for reference and because its Appium suite is still part of the project. The current phone app is the Flutter app (`flutter_app/`) and there is also a web app; see the README and `docs/CODE_MAP.md`. Nothing here is distributed as an APK.

# Evaluation Brief Applicability & Stack Mapping

This document clarifies how the three college QA evaluation briefs map onto **Ferovia** and explicitly documents items marked **N/A** or **Stack-Scoped** with technical justification.

---

## 1. Brief A — Live-Web / Selenium E2E vs. Native Android Appium E2E

| Brief Item | Status | Justification |
|---|---|---|
| **Selenium WebDriver against a live web deployment** | **N/A (Not Applicable)** | Ferovia is built as a **native Android application** (Kotlin + Jetpack Compose) consuming a Django REST API — there is no browser-rendered web frontend. Therefore, Selenium browser tests do not apply and no fake Selenium tests are created. |
| **Android Appium (UiAutomator2) E2E Suite** | **Applicable (Primary E2E)** | Serves as the direct E2E automation equivalent against the native Android APK using `testTagsAsResourceId = true` resource IDs, executed in CI on Android emulators via GitHub Actions. |
| **GitHub Pages Live Reporting** | **Applicable** | Generated HTML execution reports, dashboards, historical trends, screenshots, and logs are published to the `gh-pages` branch and served live via GitHub Pages. |

---

## 2. Brief B — Backend Security Assessment (Stack-Scoped Injection & Vulnerability Checks)

| Check / Category | Status | Justification |
|---|---|---|
| **SQL Injection** | **Applicable** | Tested against Django ORM queries, raw query avoidance, search/filter parameters, and ordering parameters. |
| **Command Injection / Path Traversal / File Upload Abuse** | **Applicable** | Tested against batch photo & CSV upload validation (MIME, size, double extension, executable rejection) and server-side processing. |
| **XSS / SSTI / CSRF / CORS / Auth / IDOR / JWT** | **Applicable** | Tested via SAST (Semgrep, Bandit) and DAST (`pytest` + `requests`, OWASP ZAP baseline) against API endpoints and JWT handling. |
| **NoSQL Injection** | **Not Applicable – verified absent** | Backend uses SQLite via Django ORM; no MongoDB/NoSQL driver or query engine is present. Verified via dependency & code scan. |
| **LDAP Injection** | **Not Applicable – verified absent** | Authentication uses Django User model + SimpleJWT; no LDAP directory integration or `python-ldap`/`ldap3` dependency exists. |
| **XXE (XML External Entity)** | **Not Applicable – verified absent** | API accepts and emits JSON (`application/json`) and multipart file uploads (images/CSV); no XML parsers (`lxml`, `xml.etree`, `defusedxml`) are exposed on endpoints. |

---

## 3. Brief C — Performance & Load Testing

| Tool | Execution Status | Notes |
|---|---|---|
| **k6** | **Primary (Executed)** | Executed against the CI-local Gunicorn/Django backend (and manually against Render on `workflow_dispatch`) for Baseline, Stress, Spike, and Endurance scenarios with JSON summary export. |
| **Artillery** | **Provided (Runnable Equivalent)** | Equivalent YAML scenario provided in `load-tests/` and documented as non-primary unless explicitly executed. |
| **JMeter** | **Provided (Runnable Equivalent)** | Equivalent `.jmx` test plan provided in `load-tests/` and documented as non-primary unless explicitly executed. |
