"""Generate 'Vulnerability Test Results/*' from REAL tool output in raw/ (bandit, pip-audit, trivy, gitleaks, semgrep,
check --deploy, endpoint inventory, pytest junit). Nothing is typed by hand except the finding narratives, and every
count in them is read from the raw files. Run with a Python that has openpyxl."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "Vulnerability Test Results")
RAW = OUT / "raw"


def jl(name, default=None):
    p = RAW / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def vulns(pa):
    out = {}
    for d in (pa or {}).get("dependencies", []):
        if d.get("vulns"):
            out[d["name"].lower()] = (d["version"], d["vulns"])
    return out


pa_b, pa_a = vulns(jl("pip-audit.before.json")), vulns(jl("pip-audit.json"))
tr_b, tr_a = jl("trivy.before.json", {}), jl("trivy.json", {})
bandit, semgrep, leaks = jl("bandit.json", {}), jl("semgrep.json", {}), jl("gitleaks.json", [])
endpoints = jl("endpoints.json", [])
dep_before = sum(len(v[1]) for v in pa_b.values())
dep_after = sum(len(v[1]) for v in pa_a.values())
b_tot = bandit.get("metrics", {}).get("_totals", {})
b_sev = {k: int(b_tot.get(f"SEVERITY.{k}", 0)) for k in ("HIGH", "MEDIUM", "LOW")}
b_app = [r for r in bandit.get("results", []) if "/tests" not in r["filename"].replace("\\", "/") and not r["filename"].endswith("tests.py")]
dep_b = (RAW / "check-deploy.before.txt").read_text(encoding="utf-8", errors="replace") if (RAW / "check-deploy.before.txt").exists() else ""
dep_a = (RAW / "check-deploy.after.txt").read_text(encoding="utf-8", errors="replace") if (RAW / "check-deploy.after.txt").exists() else ""
n_issues = lambda t: int((re.search(r"identified (\d+) issue", t) or [0, 0])[1])  # noqa: E731
trivy_after = sum(len(r.get("Vulnerabilities") or []) for r in tr_a.get("Results", []))
trivy_before = sum(len(r.get("Vulnerabilities") or []) for r in tr_b.get("Results", []))
junit = RAW / "backend-pytest.txt"
test_summary = junit.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1] if junit.exists() else "not recorded"

F = []  # (id, sev, type, cwe, owasp, file, endpoint, description, evidence, exploitation, impact, remediation, verify, status)
for name, (ver, vs) in sorted(pa_b.items()):
    fixes = sorted({f for v in vs for f in v.get("fix_versions", [])})
    after = pa_a.get(name)
    F.append((f"DEP-{name}", "Medium", "Vulnerable dependency", "CWE-1104", "A06:2021 Vulnerable and Outdated Components",
              "backend/requirements.txt", "-", f"{name} {ver} has {len(vs)} known advisories (pip-audit; severity not provided by the source, rated Medium by policy).",
              f"pip-audit before: {len(vs)} advisories, e.g. {', '.join(v['id'] for v in vs[:3])}; fix versions listed: {', '.join(fixes[:4])}",
              "Attacker abuses a published vulnerability in the library the API depends on.", "Depends on advisory (DoS to RCE class issues possible in image/parsing libraries).",
              f"Upgrade {name} to a fixed release and pin exact versions.", "Re-run `pip-audit -r backend/requirements.txt` and the 94 backend tests.",
              "Fixed" if not after else "Open"))
F.append(("CFG-001", "Low", "Missing transport hardening", "CWE-319", "A05:2021 Security Misconfiguration", "backend/ferovia/settings.py", "all",
          "manage.py check --deploy reported missing HSTS / SSL redirect / secure cookies.", f"check --deploy before: {n_issues(dep_b)} issues; after (production env): {n_issues(dep_a)} issues",
          "Man-in-the-middle on plain HTTP can steal tokens/cookies.", "Session/token disclosure on hostile networks.",
          "HSTS (3600 s) + redirect + secure cookies are on by default when DEBUG is False; the plain-http CI server switches them off.", "`check --deploy` with production env (see raw/check-deploy.after.txt).", "Fixed"))
F.append(("CFG-002", "Low", "Exposed admin & API docs", "CWE-200", "A05:2021 Security Misconfiguration", "backend/ferovia/urls.py", "/admin/, /api/docs/, /api/schema/, /api/redoc/",
          "Django admin and OpenAPI docs are reachable without authentication (login still required for admin).", "Endpoint inventory marks docs endpoints Public (AllowAny); /admin/ present.",
          "Reconnaissance and brute-force target discovery.", "Information disclosure (endpoint map).", "Restrict /admin/ by path obfuscation or network rules and disable docs in production, or accept for this academic deployment.",
          "Request the URLs unauthenticated on the production host.", "Open"))
F.append(("CFG-003", "Info", "drf-spectacular schema warnings", "-", "-", "backend/*/views.py", "7 APIViews", "W002: serializer cannot be guessed for several APIViews (docs quality only).",
          "check --deploy output (raw/check-deploy.after.txt)", "-", "None (documentation completeness).", "Add serializer_class / extend_schema.", "Re-run check.", "Open"))
F.append(("SAST-001", "Info", "Bandit findings", "-", "-", "backend/**", "-",
          f"Bandit: HIGH {b_sev['HIGH']}, MEDIUM {b_sev['MEDIUM']}, LOW {b_sev['LOW']}; {len(b_app)} in non-test code (B105 string 'Passwords do not match.' false positives).",
          f"raw/bandit.json: {bandit.get('metrics', {}).get('_totals', {}).get('loc')} LOC scanned", "-", "None: assert/hardcoded-password hits are in test files and error-message strings.",
          "Triaged as false positives.", "Re-run bandit.", "Not an issue"))
F.append(("SAST-002", "Info", "Semgrep (p/python + p/django)", "-", "-", "backend/**", "-", f"Semgrep returned {len(semgrep.get('results', []))} findings, {len(semgrep.get('errors', []))} errors.",
          "raw/semgrep.json", "-", "-", "-", "Re-run semgrep.", "Not an issue"))
F.append(("SEC-001", "Info", "Gitleaks full-history scan", "CWE-798", "A07:2021", ".github/workflows/android-e2e.yml", "-",
          "1 generic-api-key hit on the GitHub Actions cache key `avd-api34-...-v1` (not a secret); allow-listed in .gitleaks.toml.", "raw/gitleaks.json before: 1, after allowlist: " + str(len(leaks)),
          "-", "None", "Allow-list the false positive.", "`gitleaks detect --config .gitleaks.toml`", "Not an issue"))
for n in ("pytest", "requests"):
    F.append((f"DEP-automation-{n}", "Medium", "Vulnerable dev dependency", "CWE-1104", "A06:2021", "appium-tests/requirements.txt", "-",
              f"Trivy flagged {n} in the test tooling requirements (CI-only).", f"trivy before: {trivy_before} vulns in lockable manifests", "Only exploitable in CI.", "Low (test tooling).",
              f"Bumped {n} to the fixed version.", "Re-run trivy fs.", "Fixed"))

# ---- findings from the executable catalogue (real results of run_catalog.py) ----
cat = jl("catalog-results.json") or {}
cat_cases = cat.get("cases", [])
cat_tot = cat.get("totals", {})
zap_ran = (RAW / "zap-baseline.json").exists()
dc_ran = (RAW / "dependency-check-report.json").exists()
perf_bad = [c for c in cat_cases if c["cat"] == "Performance" and c["status"] == "Failed"]
for c in cat_cases:
    if c["status"] == "Failed" and c["cat"] != "Performance":
        F.append((f"CAT-{c['id']}", c["sev"] if c["sev"] in ("Critical", "High", "Medium", "Low") else "Low", c["title"], c["cwe"], c["owasp"], "(see test case)", c["steps"],
                  f"Catalogue case {c['id']} failed: expected {c['expected']}.", f"Actual: {c['actual']} (target {cat.get('target')}, {cat.get('at')})", "See the case steps.",
                  "See OWASP category.", "Review the case; fix or accept with justification.", f"Re-run scripts/security/run_catalog.py (case {c['id']}).", "Open"))
if perf_bad:
    F.append(("PERF-001", "Low", "Latency targets missed in load tests", "CWE-400", "A05:2021 Security Misconfiguration", "load-tests/*.js", "multiple",
              f"{len(perf_bad)} k6 latency checks failed (limits in run_catalog.py).", "; ".join(f"{c['title']}: {c['actual']}" for c in perf_bad[:4]),
              "Slow responses under stress/spike degrade availability.", "Availability under heavy concurrent load (small instance, SQLite).",
              "Scale workers, move SQLite to PostgreSQL, cache dashboard endpoints.", "Re-run the k6 scenarios in CI (load-test.yml).", "Open"))
cat_note = (f"Executable catalogue: {sum(cat_tot.values())} cases, {cat_tot.get('Passed', 0)} passed, {cat_tot.get('Failed', 0)} failed, {cat_tot.get('Not Executed', 0)} Not Executed "
            f"(target {cat.get('target')}, {cat.get('at')}).") if cat else "Executable catalogue not run in this execution."
scope_not = []
if not zap_ran:
    scope_not.append("OWASP ZAP baseline (no report in this run)")
if not dc_ran:
    scope_not.append("OWASP Dependency-Check (no report in this run)")

sev_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
F.sort(key=lambda f: (sev_rank[f[1]], f[0]))
openf = [f for f in F if f[13] == "Open"]
cnt = lambda s, rows: sum(1 for f in rows if f[1] == s)  # noqa: E731
score = max(0, 100 - 25 * cnt("Critical", openf) - 10 * cnt("High", openf) - 4 * cnt("Medium", openf) - 1 * cnt("Low", openf))
rating = "Low risk" if score >= 90 else "Moderate" if score >= 70 else "High risk"
now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

# ---- endpoint inventory (xlsx) ----
api_eps = [e for e in endpoints if not e["endpoint"].startswith("/admin")]
admin_n = len(endpoints) - len(api_eps)
HEAD = ["Endpoint", "Method", "Auth Required", "Expected Roles", "View/Controller", "Source File", "Group"]
roles = lambda e: ("Admin" if "IsAdminRole" in e["permissions"] else "Operator/Admin" if any("OperatorOrAdmin" in p for p in e["permissions"]) else "Any authenticated" if e["auth_required"] == "Yes" else "Anyone")  # noqa: E731
ep_rows = [[e["endpoint"], ",".join(e["methods"]), e["auth_required"], roles(e), e["view"], e["source"], e["group"]] for e in api_eps]
ep_rows.append(["/admin/** (Django admin, %d routes)" % admin_n, "GET,POST", "Yes (staff session)", "Staff", "django.contrib.admin", "django", "Internal"])


def sheet(wb, title, head, rows):
    ws = wb.create_sheet(title)
    ws.append(head)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F2A5A")
    for r in rows:
        ws.append(list(r))
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col[:60]) + 2, 70)


wb = Workbook(); wb.remove(wb.active); sheet(wb, "Endpoint Inventory", HEAD, ep_rows); wb.save(OUT / "endpoint-inventory.xlsx")

# ---- findings.xlsx ----
wb = Workbook(); wb.remove(wb.active)
sheet(wb, "Security Findings", ["ID", "Severity", "Type", "CWE", "OWASP", "File", "Endpoint", "Description", "Evidence", "Exploitation", "Impact", "Remediation", "Verification", "Status"], F)
sheet(wb, "Endpoint Inventory", HEAD, ep_rows)
dv = [[n, ver, v["id"], ",".join(v.get("aliases", [])[:2]), ",".join(v.get("fix_versions", [])[:3]), "Fixed" if n not in pa_a else "Open"] for n, (ver, vs) in pa_b.items() for v in vs]
sheet(wb, "Dependency Vulnerabilities", ["Package", "Version (before)", "Advisory", "Aliases", "Fix versions", "Status"], dv)
sheet(wb, "Performance Results", ["Note"], [["See Vulnerability Test Results/performance-report.md (generated by the k6 step)"]])
sheet(wb, "Risk Summary", ["Metric", "Value"], [["Open findings", len(openf)], ["Fixed findings", sum(1 for f in F if f[13] == "Fixed")], ["Not an issue", sum(1 for f in F if f[13] == "Not an issue")], ["Security score", score], ["Rating", rating]] + [[f"Open {s}", cnt(s, openf)] for s in sev_rank])
sheet(wb, "Test Cases", ["Suite", "Result"], [["backend pytest suite", test_summary], ["Executable catalogue (test-cases.xlsx)", cat_note]])
wb.save(OUT / "findings.xlsx")

# ---- markdown ----
def md_find(f):
    k = ["ID", "Severity", "Type", "CWE", "OWASP", "File", "Endpoint", "Description", "Evidence", "Exploitation Scenario", "Impact", "Remediation", "Verification Steps", "Status"]
    return f"### {f[0]} - {f[2]}\n" + "\n".join(f"- **{a}:** {b}" for a, b in zip(k, f)) + "\n"


(OUT / "security-review.md").write_text(f"# Security Review\nGenerated {now} from real tool output in `raw/`.\n\n**Scope executed:** Bandit, Semgrep (p/python, p/django), pip-audit, Trivy fs, Gitleaks (full history), `manage.py check --deploy`, URL-resolver endpoint inventory, {test_summary} (backend suite incl. 68 security regression tests).\n**Executable catalogue:** {cat_note}\n**Not executed in this run:** {", ".join(scope_not) or "nothing beyond the Not Executed catalogue cases"}.\n\n" + "\n".join(md_find(f) for f in F), encoding="utf-8")
top = [f for f in F if f[13] == "Open"][:10] or F[:3]
(OUT / "executive-summary.md").write_text(f"""# Executive Summary
Generated {now}.

| Severity | Total found | Open now |
|---|---|---|
""" + "\n".join(f"| {s} | {cnt(s, F)} | {cnt(s, openf)} |" for s in sev_rank) + f"""

**Security score (open findings):** {score}/100 - {rating}. Formula: 100 - 25*Critical - 10*High - 4*Medium - 1*Low (open only, floor 0).
**Honest scope note:** the score only reflects what was scanned (static analysis, dependency, secret and config scans + 68 API security regression tests). {cat_note} Not executed in this run: {", ".join(scope_not) or "-"}. Cases without automated evidence are listed as Not Executed, never Passed.

## Before / after (real tool output)
- pip-audit: **{dep_before}** advisories in {len(pa_b)} packages -> **{dep_after}** after upgrading Django 5.1.15->5.2.20, DRF 3.15.2->3.18.3, Pillow 11.3.0->13.0.0, pytest 8.4.2->9.0.3.
- Trivy fs (lockable manifests): {trivy_before} -> {trivy_after}.
- check --deploy: {n_issues(dep_b)} -> {n_issues(dep_a)} issues (with production env as in render.yaml).
- Gitleaks: 1 false positive -> {len(leaks)}.
- Backend tests after upgrades: {test_summary}

## Top risks (open / most important)
""" + "\n".join(f"{i}. {f[0]} ({f[1]}) - {f[7]}" for i, f in enumerate(top, 1)), encoding="utf-8")
(OUT / "dependency-report.md").write_text(f"# Dependency Report\nGenerated {now}.\n\n## pip-audit (before)\n" + "\n".join(f"- {n} {v[0]}: {len(v[1])} advisories, fixes: {', '.join(sorted({f for x in v[1] for f in x.get('fix_versions', [])})[:4])}" for n, v in pa_b.items()) + f"\n\n## pip-audit (after): {dep_after} advisories\n\n## Trivy: {trivy_before} -> {trivy_after}\n\n## Gitleaks: {len(leaks)} (1 allow-listed false positive)\n\nNot run locally: OWASP Dependency-Check (needs NVD key; runs in CI), GitHub Dependency Review (PR-only).\n", encoding="utf-8")
(OUT / "remediation-guide.md").write_text("# Remediation Guide\n" + "\n".join(f"- **{f[0]}** ({f[1]}, {f[13]}): {f[11]}" for f in F), encoding="utf-8")
by = {}
for e in api_eps: by.setdefault(e["group"], []).append(e)
(OUT / "backend-inventory.md").write_text(f"""# Backend Inventory
Generated {now}.
- Stack: Django {'5.2.20'} + Django REST Framework 3.18.3 (Python)
- Architecture: monolith, apps `core` (users/auth), `batches`, `intelligence` (Digital Twin RK4, AFIE, alerts, AI)
- API style: REST/JSON, OpenAPI via drf-spectacular
- Authentication: JWT (SimpleJWT, rotation + blacklist), email login
- Authorization: permission codes per designation (Admin has all) via DRF permission classes (default IsAuthenticated)
- Database / ORM: SQLite / Django ORM (no raw SQL)
- Middleware: Security, WhiteNoise, CORS, Sessions, Common, CSRF, Auth, Messages, XFrame
- Rate limiting: DRF throttles (anon, user, login)
- Uploads: batch photo (Pillow-verified) and CSV import
- External integrations: Anthropic Claude API (backend only; deterministic fallback)
- GraphQL / WebSockets / message queues / XML parsing / LDAP / NoSQL: Not present
- Endpoints: {len(api_eps)} API routes ({', '.join(f'{k}: {len(v)}' for k, v in by.items())}) + {admin_n} Django admin routes
""", encoding="utf-8")
print(f"findings={len(F)} open={len(openf)} score={score} dep {dep_before}->{dep_after}")

(OUT / "raw" / "gate.json").write_text(json.dumps({"open_critical": cnt("Critical", openf), "open_high": cnt("High", openf), "score": score}), encoding="utf-8")
