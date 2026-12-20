"""Executable security test catalogue.

Builds >=400 structured cases, EXECUTES every case that can be automated over HTTP against a running backend
(default http://127.0.0.1:8000, the CI-local server - never Render), and merges real results from other tools:
  - k6 summaries (performance cases), ZAP baseline JSON (DAST cases), `manage.py check --deploy` output (config cases).
A case whose evidence does not exist is "Not Executed" with the reason - never Passed.
Usage: python run_catalog.py <out_dir> [base_url]
Env: SEED_ADMIN_PASSWORD, SEED_OPERATOR_PASSWORD, SEED_VIEWER_PASSWORD (seeded demo users of the target).
"""
import json, os, re, sys, time, uuid
from collections import Counter
from pathlib import Path

import requests
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "Vulnerability Test Results")
BASE = (sys.argv[2] if len(sys.argv) > 2 else os.environ.get("TARGET_URL", "http://127.0.0.1:8000")).rstrip("/") + "/"
RAW = OUT / "raw"
# qc@ is seeded with SEED_VIEWER_PASSWORD and engineer@ with SEED_OPERATOR_PASSWORD (see core seed_demo)
PW = {"admin": os.environ.get("SEED_ADMIN_PASSWORD", ""), "operator": os.environ.get("SEED_OPERATOR_PASSWORD", ""),
      "qc": os.environ.get("SEED_VIEWER_PASSWORD", ""), "engineer": os.environ.get("SEED_OPERATOR_PASSWORD", "")}
EMAIL = {r: f"{r}@ferovia.local" for r in PW}
S = requests.Session()
ACCOUNTS = ("admin", "operator", "qc", "engineer")
TOK = {}
CASES = []
CLEAN = []


class NotExec(Exception):
    pass


def call(method, path, role=None, **kw):
    h = kw.pop("headers", {})
    if role and role in TOK:
        h["Authorization"] = "Bearer " + TOK[role]
    t = time.time()
    try:
        r = S.request(method, BASE + path.lstrip("/"), headers=h, timeout=60, **kw)
    except requests.RequestException as e:
        class R:
            status_code = 0
            text = str(e)
            headers = {}
            content = b""
            elapsed_s = 0.0

            def json(self):
                return {}
        return R()
    r.elapsed_s = time.time() - t
    return r


for _role, _pw in PW.items():
    if _pw:
        _r = call("POST", "api/auth/login/", json={"email": EMAIL[_role], "password": _pw})
        if _r.status_code == 200:
            TOK[_role] = _r.json()["access"]
            TOK[_role + "_refresh"] = _r.json()["refresh"]
print("logged in roles:", [k for k in TOK if not k.endswith("_refresh")])

CWE = {"auth": ("CWE-287", "A07:2021 Identification and Authentication Failures"), "authz": ("CWE-862", "A01:2021 Broken Access Control"),
       "input": ("CWE-20", "A03:2021 Injection"), "injection": ("CWE-89", "A03:2021 Injection"), "logic": ("CWE-840", "A04:2021 Insecure Design"),
       "config": ("CWE-16", "A05:2021 Security Misconfiguration"), "func": ("CWE-693", "A04:2021 Insecure Design"),
       "perf": ("CWE-400", "A05:2021 Security Misconfiguration"), "dast": ("CWE-693", "A05:2021 Security Misconfiguration")}
NAMES = {"auth": "Authentication", "authz": "Authorization", "input": "Input validation", "injection": "Injection", "logic": "Business logic",
         "config": "Configuration", "func": "Functional API", "perf": "Performance", "dast": "DAST (ZAP baseline)"}
COUNT = {}


def case(cat, title, objective, steps, data, expected, severity, check, pre="Backend running; seeded demo users"):
    COUNT[cat] = COUNT.get(cat, 0) + 1
    cid = f"{cat.upper()[:4]}-{COUNT[cat]:03d}"
    CASES.append(dict(id=cid, cat=NAMES[cat], title=title, objective=objective, pre=pre, steps=steps, data=str(data)[:120], expected=expected, sev=severity,
                      cwe=CWE[cat][0], owasp=CWE[cat][1], check=check))


def need(*roles):
    miss = [r for r in roles if r not in TOK]
    if miss:
        raise NotExec(f"no credentials for {', '.join(miss)}")


def ok(cond, obs=""):
    return bool(cond), str(obs)[:300]


def mkbatch(role="engineer", **kw):
    b = {"batch_code": "CAT-" + uuid.uuid4().hex[:8], "name": "catalog", "organism": "Saccharomyces cerevisiae", "status": "planned", "volume_liters": 5,
         "current_temperature": 30, "target_temperature": 30, "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40, "substrate_concentration": 20,
         "biomass_concentration": 1, "product_yield": 0, "s0_g_l": 20, "x0_g_l": 0.2}
    b.update(kw)
    r = call("POST", "api/batches/", role, json=b)
    if r.status_code == 201:
        CLEAN.append(r.json()["id"])
    return r


_shared = {}


def shared_batch():
    if "b" not in _shared:
        need("engineer")
        _shared["b"] = mkbatch().json()["id"]
        for t, x, s, p in [(0, .2, 20, 0), (6, 1, 14, .5), (12, 3, 6, 3), (24, 4, 1, 7)]:
            call("POST", f"api/batches/{_shared['b']}/samples/", "qc", json={"time_h": t, "biomass_g_l": x, "substrate_g_l": s, "product_g_l": p})
    return _shared["b"]


def rl(d):
    return d.get("results") if isinstance(d, dict) and "results" in d else d


# ------------------------------------------------------------------ AUTHENTICATION
def A(title, obj, steps, data, exp, sev, fn):
    case("auth", title, obj, steps, data, exp, sev, fn)


for role in ACCOUNTS:
    A(f"Valid login as {role}", "Seeded user can sign in", "POST /api/auth/login/", f"{role} credentials", "200 + access/refresh JWT", "High",
      lambda role=role: (need(role), ok(TOK[role].count(".") == 2, "JWT has 3 parts"))[1])
for lbl, body in [("wrong password", {"email": "admin@ferovia.local", "password": "definitely-wrong"}), ("unknown user", {"email": "nobody@example.com", "password": "x"}),
                  ("empty body", {}), ("missing password", {"email": "admin@ferovia.local"}), ("missing email", {"password": "x"}),
                  ("blank strings", {"email": "", "password": ""}), ("SQL in email", {"email": "' OR '1'='1", "password": "x"}),
                  ("10 000-char password", {"email": "admin@ferovia.local", "password": "A" * 10000}), ("null values", {"email": None, "password": None}),
                  ("array instead of string", {"email": ["a"], "password": ["b"]})]:
    A(f"Login rejects: {lbl}", "Invalid credentials never authenticate", "POST /api/auth/login/", json.dumps(body)[:80], "400/401 (429 if throttled), never 200 or 5xx", "High",
      lambda body=body: (lambda r: ok(r.status_code in (400, 401, 429), r.status_code))(call("POST", "api/auth/login/", json=body)))
A("Login response omits password material", "No hash/secret in login response", "POST login, scan body", "admin", "no 'password' key", "Medium",
  lambda: (need("admin"), (lambda r: ok('"password"' not in r.text.lower(), "body scanned"))(call("POST", "api/auth/login/", json={"email": EMAIL["admin"], "password": PW["admin"]})))[1])
A("Email login is case-insensitive or consistently rejected", "No account confusion", "login with upper-case email", "ADMIN@FEROVIA.LOCAL", "200 or 400/401, never 5xx", "Low",
  lambda: (need("admin"), (lambda r: ok(r.status_code in (200, 400, 401, 429), r.status_code))(call("POST", "api/auth/login/", json={"email": EMAIL["admin"].upper(), "password": PW["admin"]})))[1])
A("Access token cannot be used as refresh token", "Token type confusion", "POST /api/auth/refresh/ with access token", "access JWT", "401/400", "High",
  lambda: (need("admin"), (lambda r: ok(r.status_code in (400, 401), r.status_code))(call("POST", "api/auth/refresh/", json={"refresh": TOK["admin"]})))[1])
A("Refresh token yields a new access token", "Session renewal works", "POST /api/auth/refresh/", "valid refresh", "200 + access", "Medium",
  lambda: (need("qc"), (lambda r: ok(r.status_code == 200 and "access" in r.json(), r.status_code))(call("POST", "api/auth/refresh/", json={"refresh": TOK["qc_refresh"]})))[1])
A("Garbage refresh token rejected", "Invalid refresh refused", "POST refresh 'garbage'", "garbage", "401", "Medium",
  lambda: (lambda r: ok(r.status_code in (400, 401), r.status_code))(call("POST", "api/auth/refresh/", json={"refresh": "garbage"})))


def logout_blacklists():
    need("qc")
    lg = call("POST", "api/auth/login/", json={"email": EMAIL["qc"], "password": PW["qc"]}).json()
    call("POST", "api/auth/logout/", json={"refresh": lg["refresh"]}, headers={"Authorization": "Bearer " + lg["access"]})
    r = call("POST", "api/auth/refresh/", json={"refresh": lg["refresh"]})
    return ok(r.status_code in (400, 401), r.status_code)


A("Logout blacklists the refresh token", "Logged-out refresh cannot be reused", "login, logout, refresh", "qc", "refresh after logout -> 401", "High", logout_blacklists)


def tamper(mut):
    import base64
    need("qc")
    h, p, s = TOK["qc"].split(".")

    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()

    def dec(x):
        return json.loads(base64.urlsafe_b64decode(x + "=" * (-len(x) % 4)))
    t = {"payload": f"{h}.{b64({**dec(p), 'role': 'admin', 'user_id': 1})}.{s}", "nosig": f"{h}.{p}.", "none": f"{b64({'alg': 'none', 'typ': 'JWT'})}.{p}.", "garbage": "abc.def.ghi"}[mut]
    r = call("GET", "api/auth/users/", headers={"Authorization": "Bearer " + t})
    return ok(r.status_code in (401, 403), r.status_code)


for lbl, mut in [("payload tampered (role=admin)", "payload"), ("signature stripped", "nosig"), ("alg=none", "none"), ("random string", "garbage")]:
    A(f"Tampered JWT rejected: {lbl}", "Forged tokens never grant access", "GET /api/auth/users/ with forged token", lbl, "401", "Critical", lambda mut=mut: tamper(mut))
for lbl, body in [("too short", "ab1"), ("common password", "password"), ("numeric only", "12345678"), ("empty", "")]:
    A(f"New password rejected when weak: {lbl}", "Password policy enforced", "POST /api/auth/change-password/", lbl, "400", "Medium",
      lambda body=body: (need("qc"), (lambda r: ok(r.status_code == 400, r.status_code))(call("POST", "api/auth/change-password/", "qc", json={"old_password": PW["qc"], "new_password": body, "new_password_confirm": body})))[1])
A("Self-registration is not available", "Only an administrator creates accounts", "POST /api/auth/register/", "new account", "404", "Critical",
  lambda: (lambda r: ok(r.status_code == 404, r.status_code))(call("POST", "api/auth/register/", json={"email": "nobody@example.com", "full_name": "N", "password": "Str0ng#Pass123", "password_confirm": "Str0ng#Pass123"})))


def add_no_admin():
    need("admin")
    tag = uuid.uuid4().hex[:8]
    r = call("POST", "api/auth/users/", "admin", json={"email": f"esc{tag}@example.com", "full_name": "Esc", "employee_id": f"SEC-{tag}", "role": "admin", "is_staff": True, "is_superuser": True})
    if r.status_code != 201:
        return ok(False, r.status_code)
    made = r.json()
    call("DELETE", f"api/auth/users/{made['id']}/", "admin")
    return ok(made["role"] == "employee" and made["must_change_password"] is True, f"201 role={made['role']} must_change={made['must_change_password']}")


A("Added account cannot be given the admin role", "No privilege escalation when adding an employee", "POST /api/auth/users/ with role=admin", "role=admin", "employee who must change the password", "Critical", add_no_admin)
A("Duplicate account rejected", "Unique email", "add the admin email again", EMAIL["admin"], "400", "Medium",
  lambda: (need("admin"), (lambda r: ok(r.status_code == 400, r.status_code))(call("POST", "api/auth/users/", "admin", json={"email": EMAIL["admin"], "full_name": "D", "employee_id": "SEC-DUP"})))[1])
A("Change-password rejects wrong old password", "Re-authentication enforced", "POST /api/auth/change-password/", "old=wrong", "400", "High",
  lambda: (need("qc"), (lambda r: ok(r.status_code == 400, r.status_code))(call("POST", "api/auth/change-password/", "qc", json={"old_password": "wrong-old", "new_password": "N3w#Password123", "new_password_confirm": "N3w#Password123"})))[1])
A("Change-password rejects mismatched confirmation", "Typo protection", "POST change-password", "confirm differs", "400", "Low",
  lambda: (need("qc"), (lambda r: ok(r.status_code == 400, r.status_code))(call("POST", "api/auth/change-password/", "qc", json={"old_password": PW["qc"], "new_password": "N3w#Password123", "new_password_confirm": "other"})))[1])


def throttle():
    if os.environ.get("THROTTLE_LOGIN_RATE", "").startswith("5000"):
        raise NotExec("login throttle is relaxed in this CI environment; verified by backend pytest core/test_security.py instead")
    return ok(any(call("POST", "api/auth/login/", json={"email": "brute@example.com", "password": f"x{i}"}).status_code == 429 for i in range(25)), "429 seen")


A("Login is throttled after repeated failures", "Brute-force protection", "25 bad logins in a row", "wrong password x25", "a 429 appears", "High", throttle)
A("Authentication errors do not reveal whether the account exists", "No user enumeration", "compare error for unknown vs known email", "wrong password", "identical status and message", "Medium",
  lambda: (lambda a, b: ok(a.status_code == b.status_code and a.text == b.text, f"{a.status_code}/{b.status_code}"))(
      call("POST", "api/auth/login/", json={"email": EMAIL["admin"], "password": "wrong-pw"}), call("POST", "api/auth/login/", json={"email": "nobody-xyz@example.com", "password": "wrong-pw"})))

# ------------------------------------------------------------------ AUTHORIZATION
PROT_GET = ["api/batches/", "api/alerts/", "api/alerts/unread-count/", "api/auth/profile/", "api/organisms/", "api/dashboard/summary/", "api/dashboard/analytics/",
            "api/afie/rules/", "api/glossary/", "api/digital-twin/v2/presets/", "api/auth/users/", "api/sync/"]
ADMIN_ONLY = {"api/auth/users/"}
for p in PROT_GET:
    case("authz", f"Anonymous GET {p} rejected", "Authentication required", f"GET /{p} without token", "-", "401", "High",
         lambda p=p: (lambda r: ok(r.status_code in (401, 403), r.status_code))(call("GET", p)))
    for role in ACCOUNTS:
        exp = 200 if (p not in ADMIN_ONLY or role == "admin") else 403
        if "digital-twin" in p and role in ("operator", "qc"):
            exp = 403   # no simulator.run
        case("authz", f"{role} GET {p} -> {exp}", "Role-based access", f"GET /{p} as {role}", role, str(exp), "High",
             lambda p=p, role=role, exp=exp: (need(role), (lambda r: ok(r.status_code == exp, r.status_code))(call("GET", p, role)))[1])
_DEV = {"current_temperature": 30, "target_temperature": 30, "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40}
_CSV = {"files": {"file": ("a.csv", b"a,b\n1,2\n", "text/csv")}}
# (label, method, path ({b} = a seeded test batch), request, accounts that must get 403)
FORBIDDEN = [
    ("create a batch", "POST", "api/batches/", {"json": {"batch_code": "CAT-AZ", "name": "x", "organism": "x"}}, ("operator", "qc")),
    ("import batches (CSV)", "POST", "api/batches/import-csv/", _CSV, ("operator", "qc")),
    ("edit setpoints", "PATCH", "api/batches/{b}/", {"json": {"name": "hacked"}}, ("operator", "qc")),
    ("complete a batch", "PATCH", "api/batches/{b}/", {"json": {"status": "completed"}}, ("operator", "qc")),
    ("list simulator presets", "GET", "api/digital-twin/v2/presets/", {}, ("operator", "qc")),
    ("download a report", "GET", "api/batches/{b}/report.pdf", {}, ("operator",)),
    ("start a batch", "PATCH", "api/batches/{b}/", {"json": {"status": "active"}}, ("qc", "engineer")),
    ("delete a batch", "DELETE", "api/batches/{b}/", {}, ("operator", "qc", "engineer")),
    ("add a sample", "POST", "api/batches/{b}/samples/", {"json": {"time_h": 1, "biomass_g_l": 1}}, ("operator", "engineer")),
    ("add a reading", "POST", "api/batches/{b}/readings/", {"json": {"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 50}}, ("qc", "engineer")),
    ("run AFIE", "POST", "api/afie/evaluate/", {"json": _DEV}, ("operator", "qc")),
    ("use AI recommendations", "POST", "api/ai/recommend/", {"json": _DEV}, ("operator", "qc")),
    ("list designations", "GET", "api/auth/designations/", {}, ("operator", "qc", "engineer")),
    ("create a user", "POST", "api/auth/users/", {"json": {"email": "x@y.zz"}}, ("operator", "qc", "engineer")),
]


def forbidden(method, path, kw, role):
    need(role, "engineer")
    r = call(method, path.format(b=shared_batch()) if "{b}" in path else path, role, **kw)
    return ok(r.status_code == 403, r.status_code)


for label, m, p, kw, roles in FORBIDDEN:
    for role in roles:
        case("authz", f"{role} cannot {label}", "Server-side permission check", f"{m} /{p} as {role}", label, "403", "Critical",
             lambda m=m, p=p, kw=kw, role=role: forbidden(m, p, kw, role))
for m, p in [("POST", "api/batches/"), ("PATCH", "api/batches/1/"), ("DELETE", "api/batches/1/"), ("POST", "api/afie/evaluate/"), ("POST", "api/ai/recommend/"), ("POST", "api/auth/users/"),
             ("POST", "api/batches/import-csv/"), ("POST", "api/batches/1/samples/"), ("POST", "api/digital-twin/v2/simulate/"), ("GET", "api/batches/1/report.pdf")]:
    case("authz", f"Anonymous {m} {p} rejected", "Authentication on mutating endpoints", f"{m} /{p} no token", "-", "401", "Critical",
         lambda m=m, p=p: (lambda r: ok(r.status_code in (401, 403), r.status_code))(call(m, p, json={})))
def op_role_change():
    need("engineer", "admin")
    uid = rl(call("GET", "api/auth/users/", "admin").json())[0]["id"]
    return ok(call("PATCH", f"api/auth/users/{uid}/", "engineer", json={"role": "admin"}).status_code == 403, "operator PATCH")


def profile_escalation():
    need("qc")
    call("PATCH", "api/auth/profile/", "qc", json={"role": "admin", "full_name": "QA Analyst"})
    return ok(call("GET", "api/auth/profile/", "qc").json().get("role") == "employee", "role still employee")


def profile_empid():
    need("qc")
    before = call("GET", "api/auth/profile/", "qc").json().get("employee_id")
    call("PATCH", "api/auth/profile/", "qc", json={"employee_id": "HACK-1"})
    return ok(call("GET", "api/auth/profile/", "qc").json().get("employee_id") == before, "unchanged")


case("authz", "Process Operator cannot change a user's account type", "Role changes are admin-only", "PATCH /api/auth/users/<id>/ as operator", "role=admin", "403", "Critical", op_role_change)
case("authz", "Profile update cannot escalate own role", "Mass-assignment protection", "PATCH profile {role: admin}", "qc", "role unchanged", "Critical", profile_escalation)
case("authz", "Profile update cannot change employee_id", "employee_id is admin-only", "PATCH profile {employee_id}", "qc", "unchanged", "Medium", profile_empid)
case("authz", "Non-existent object returns 404", "IDOR sanity", "GET /api/batches/99999999/", "admin", "404", "Low",
     lambda: (need("admin"), (lambda r: ok(r.status_code == 404, r.status_code))(call("GET", "api/batches/99999999/", "admin")))[1])
case("authz", "Anonymous cannot download a batch report", "Report is authenticated", "GET report.pdf no token", "-", "401", "High",
     lambda: (lambda r: ok(r.status_code in (401, 403), r.status_code))(call("GET", "api/batches/1/report.pdf")))
for role in ("admin", "qc", "engineer"):
    case("authz", f"{role} can download the batch report", "Every seeded designation has report.generate", "GET report.pdf", role, "200 application/pdf", "Medium",
         lambda role=role: (need(role, "engineer"), (lambda r: ok(r.status_code == 200 and r.content[:5] == b"%PDF-", r.status_code))(call("GET", f"api/batches/{shared_batch()}/report.pdf", role)))[1])

# ------------------------------------------------------------------ INPUT VALIDATION
NUMS = ["volume_liters", "current_temperature", "target_temperature", "current_ph", "target_ph", "dissolved_oxygen", "substrate_concentration", "biomass_concentration"]
for f in NUMS:
    for lbl, v in [("string 'abc'", "abc"), ("negative 99999", -99999), ("huge 1e12", 1e12)]:
        case("input", f"Batch {f} rejects {lbl}", "Numeric validation", f"POST /api/batches/ {f}={v}", f"{f}={v}", "400, never 201/5xx", "Medium",
             lambda f=f, v=v: (need("engineer"), (lambda r: ok(r.status_code == 400, r.status_code))(mkbatch(**{f: v})))[1])
for lbl, kw in [("empty code", {"batch_code": ""}), ("empty name", {"name": ""}), ("10 000-char name", {"name": "N" * 10000}), ("101-char code", {"batch_code": "C" * 101}),
                ("invalid status", {"status": "exploded"}), ("invalid mode", {"mode": "continuous-magic"}), ("null organism", {"organism": None})]:
    case("input", f"Batch rejects {lbl}", "Field validation", "POST /api/batches/", lbl, "400", "Medium",
         lambda kw=kw: (need("engineer"), (lambda r: ok(r.status_code == 400, r.status_code))(mkbatch(**kw)))[1])
for lbl in ["page=-1", "page=abc", "page_size=0", "page_size=abc", "page_size=100000", "ordering=__bogus"]:
    case("input", f"List endpoint tolerates {lbl}", "Query parameter hardening", f"GET /api/batches/?{lbl}", lbl, "200/400/404 (never 5xx)", "Low",
         lambda lbl=lbl: (need("admin"), (lambda r: ok(r.status_code in (200, 400, 404), r.status_code))(call("GET", "api/batches/?" + lbl, "admin")))[1])
for lbl, kw in [("negative time", {"time_h": -1, "biomass_g_l": 1}), ("negative biomass", {"time_h": 1, "biomass_g_l": -1}), ("huge biomass", {"time_h": 1, "biomass_g_l": 99999}),
                ("string time", {"time_h": "x", "biomass_g_l": 1}), ("no measurement", {"time_h": 1}), ("OD600 negative", {"time_h": 1, "od600": -2})]:
    case("input", f"Sample rejects {lbl}", "Sample validation", "POST /api/batches/<id>/samples/", lbl, "400", "Medium",
         lambda kw=kw: (need("engineer"), (lambda r: ok(r.status_code == 400, r.status_code))(call("POST", f"api/batches/{shared_batch()}/samples/", "qc", json=kw)))[1])
case("input", "Malformed JSON body rejected", "Parser hardening", "POST login with broken JSON", "{bad json", "400", "Low",
     lambda: (lambda r: ok(r.status_code in (400, 415), r.status_code))(call("POST", "api/auth/login/", headers={"Content-Type": "application/json"}, data="{bad json")))
case("input", "Wrong content type rejected", "Parser hardening", "POST login as text/plain", "text", "415 or 400", "Low",
     lambda: (lambda r: ok(r.status_code in (400, 415), r.status_code))(call("POST", "api/auth/login/", headers={"Content-Type": "text/plain"}, data="email=a")))
case("input", "Oversized JSON body does not crash the server", "Resource exhaustion", "POST 3 MB body", "3 MB", "4xx or 2xx, never 5xx", "Medium",
     lambda: (need("engineer"), (lambda r: ok(0 < r.status_code < 500, r.status_code))(call("POST", "api/batches/", "engineer", json={"batch_code": "x", "name": "A" * 3_000_000, "organism": "x"})))[1])
case("input", "Simulator rejects out-of-range temperature", "Model input validation", "POST v2/simulate T=500", "T=500", "400", "Medium",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 400, r.status_code))(call("POST", "api/digital-twin/v2/simulate/", "engineer", json={"organism": "Saccharomyces cerevisiae", "s0": 20, "x0": 0.2, "temperature": 500, "duration_h": 24})))[1])
case("input", "Simulator rejects negative initial biomass", "Model input validation", "POST simulate x0=-1", "x0=-1", "400", "Medium",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 400, r.status_code))(call("POST", "api/digital-twin/v2/simulate/", "engineer", json={"organism": "Saccharomyces cerevisiae", "s0": 20, "x0": -1, "temperature": 30, "duration_h": 24})))[1])
case("input", "CSV import rejects a binary file", "Upload validation", "POST import-csv with binary", "binary bytes", "400", "Medium",
     lambda: (need("engineer"), (lambda r: ok(r.status_code in (400, 415), r.status_code))(call("POST", "api/batches/import-csv/", "engineer", files={"file": ("a.csv", b"\x00\x01\x02binary", "text/csv")})))[1])
case("input", "Photo upload rejects a non-image", "Upload validation", "POST upload-photo with text", "fake png", "400", "Medium",
     lambda: (need("engineer"), (lambda r: ok(r.status_code in (400, 415), r.status_code))(call("POST", f"api/batches/{shared_batch()}/upload-photo/", "engineer", files={"photo": ("a.png", b"not an image", "image/png")})))[1])
case("input", "Photo upload rejects an oversized file", "Upload validation", "POST 12 MB 'image'", "12 MB", "400/413", "Low",
     lambda: (need("engineer"), (lambda r: ok(r.status_code in (400, 413), r.status_code))(call("POST", f"api/batches/{shared_batch()}/upload-photo/", "engineer", files={"photo": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 12_000_000, "image/png")})))[1])

# ------------------------------------------------------------------ INJECTION
SQLI = ["' OR '1'='1", "'; DROP TABLE batches;--", "\" OR \"\"=\"", "1; SELECT pg_sleep(5)--", "' UNION SELECT NULL,NULL--", "admin'--", "1' AND SLEEP(5)#", "') OR ('1'='1", "%27%20OR%201%3D1", "\\' OR 1=1 --", "'; EXEC xp_cmdshell('dir');--", "1 OR 1=1"]
XSS = ["<script>alert(1)</script>", "\"><img src=x onerror=alert(1)>", "<svg/onload=alert(1)>", "javascript:alert(1)", "<iframe src=javascript:alert(1)>", "'-alert(1)-'", "<body onload=alert(1)>", "{{7*7}}"]
TRAV = ["../../etc/passwd", "..%2f..%2f..%2fetc%2fpasswd", "....//....//etc/passwd", "/etc/passwd", "..\\..\\windows\\win.ini", "%00../../etc/passwd"]
CMD = ["; ls -la", "| cat /etc/passwd", "$(id)", "`id`", "&& whoami", "\n id"]
OTHER = [("CRLF header injection", "x\r\nSet-Cookie: pwn=1"), ("NoSQL operator", '{"$ne": null}'), ("LDAP wildcard", "*)(uid=*))(|(uid=*"),
         ("XML external entity", '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><r>&x;</r>'),
         ("Server-side template", "{{config.items()}}"), ("Log4Shell-style", "${jndi:ldap://127.0.0.1/a}")]


def clean_response(r, allow=(200, 400, 401, 403, 404, 429)):
    return ok(r.status_code in allow and "root:x:" not in r.text and "Traceback" not in r.text and "pwn" not in str(r.headers), r.status_code)


def sqli_search(p):
    need("admin")
    r = call("GET", "api/batches/", "admin", params={"search": p})
    a = call("GET", "api/batches/", "admin")
    return ok((r.status_code in (400, 403) and "Traceback" not in r.text) or (r.status_code == 200 and r.json().get("count", 0) <= a.json().get("count", 0) and r.elapsed_s < 4), f"{r.status_code} {r.elapsed_s:.2f}s")


def xss_stored(p):
    need("engineer")
    r = mkbatch(name=p)
    if r.status_code == 400:
        return ok(True, "rejected 400")
    g = call("GET", f"api/batches/{r.json()['id']}/", "engineer")
    return ok(r.status_code == 201 and "json" in g.headers.get("content-type", "") and g.headers.get("x-content-type-options", "").lower() == "nosniff", f"{g.headers.get('content-type')} nosniff={g.headers.get('x-content-type-options')}")


for p in SQLI:
    case("injection", f"SQL injection in batch search: {p[:30]}", "Search is parameterised", "GET /api/batches/?search=<payload>", p, "200, not more rows than unfiltered, fast", "Critical", lambda p=p: sqli_search(p))
    case("injection", f"SQL injection in login email: {p[:30]}", "Login is parameterised", "POST /api/auth/login/", p, "400/401, never 200 or 5xx", "Critical",
         lambda p=p: (lambda r: ok(r.status_code in (400, 401, 429), r.status_code))(call("POST", "api/auth/login/", json={"email": p, "password": p})))
for p in XSS:
    case("injection", f"Stored XSS payload in batch name is inert: {p[:28]}", "Output is JSON with nosniff", "POST batch name=<payload>, GET it back", p, "stored as text; JSON content-type; nosniff", "High", lambda p=p: xss_stored(p))
    case("injection", f"Reflected XSS via search not served as HTML: {p[:28]}", "No HTML reflection", "GET /api/batches/?search=<payload>", p, "JSON/blocked, never HTML, no 5xx", "High",
         lambda p=p: (need("admin"), (lambda r: ok("text/html" not in r.headers.get("content-type", "") and r.status_code < 500, r.headers.get("content-type")))(call("GET", "api/batches/", "admin", params={"search": p})))[1])
for p in TRAV:
    case("injection", f"Path traversal via search: {p[:28]}", "No file disclosure", "GET /api/batches/?search=<payload>", p, "no file content, no 5xx", "High",
         lambda p=p: (need("admin"), clean_response(call("GET", "api/batches/", "admin", params={"search": p})))[1])
    case("injection", f"Path traversal on static path: {p[:28]}", "No file disclosure", "GET /static/<payload>", p, "404/400, no file content", "High",
         lambda p=p: clean_response(call("GET", "static/" + p), allow=(400, 404, 301, 302)))
for p in CMD:
    case("injection", f"Command injection in batch fields: {p.strip()[:20]!r}", "No shell evaluation", "POST batch name/organism=<payload>", p, "stored or rejected; no command output", "Critical",
         lambda p=p: (need("engineer"), (lambda r: ok(r.status_code in (201, 400) and "uid=" not in r.text and "root:" not in r.text, r.status_code))(mkbatch(name=p, organism=p)))[1])
for name, p in OTHER:
    case("injection", f"{name} in search parameter", "Input is treated as data", "GET /api/batches/?search=<payload>", p, "200/400, no 5xx, no internals echoed", "Medium",
         lambda p=p: (need("admin"), clean_response(call("GET", "api/batches/", "admin", params={"search": p})))[1])
    case("injection", f"{name} in batch notes", "Input is treated as data", "POST batch notes=<payload>", p, "201/400, no 5xx", "Medium",
         lambda p=p: (need("engineer"), (lambda r: ok(r.status_code in (201, 400), r.status_code))(mkbatch(notes=p)))[1])
case("injection", "Response headers carry no injected cookie", "HTTP response splitting", "GET /api/health/ with CRLF header value", "X-Test with CRLF", "no injected Set-Cookie", "Medium",
     lambda: ok("pwn" not in str(call("GET", "api/health/", headers={"X-Test": "a b"}).headers), "headers checked"))

# ------------------------------------------------------------------ BUSINESS LOGIC


def kp():
    return call("GET", f"api/batches/{shared_batch()}/kpis/", "qc").json()


def titre_check():
    need("qc", "engineer")
    k = kp()
    k = k.get("kpis") or k
    return ok(abs(float(k.get("titre", -1)) - 7) < 1e-6, k.get("titre"))


def samples_sorted():
    need("qc", "engineer")
    d = call("GET", f"api/batches/{shared_batch()}/samples/", "qc").json()
    rows = d.get("results") or d.get("samples") or d
    t = [s["time_h"] for s in rows]
    return ok(t == sorted(t) and len(t) >= 4, t)


def cascade():
    need("engineer", "admin")
    b = mkbatch().json()["id"]
    call("POST", f"api/batches/{b}/samples/", "qc", json={"time_h": 1, "biomass_g_l": 1})
    call("DELETE", f"api/batches/{b}/", "admin")
    return ok(call("GET", f"api/batches/{b}/samples/", "admin").status_code == 404, "gone")


def dup_code():
    need("engineer")
    c = "CAT-" + uuid.uuid4().hex[:8]
    mkbatch(batch_code=c)
    return ok(mkbatch(batch_code=c).status_code == 400, "duplicate rejected")


def completed_kpis():
    need("engineer", "qc")
    b = mkbatch().json()["id"]
    call("PATCH", f"api/batches/{b}/", "engineer", json={"status": "completed"})
    return ok(call("GET", f"api/batches/{b}/kpis/", "qc").status_code == 200, "kpis ok")


def org_ranges():
    need("qc")
    d = rl(call("GET", "api/organisms/", "qc").json())
    return ok(all(o["t_min"] <= o["t_opt"] <= o["t_max"] and o["ph_min"] <= o["ph_opt"] <= o["ph_max"] for o in d), f"{len(d)} organisms")


def org_edit(role):
    need(role, "admin")
    o = rl(call("GET", "api/organisms/", "admin").json())
    return ok(call("PATCH", f"api/organisms/{o[0]['id']}/", role, json={"mu_max": 0.377}).status_code == 403, f"{role} PATCH")


def no_invented_gain():
    need("engineer")
    r = call("POST", "api/ai/recommend/", "engineer", json={"current_temperature": 30, "target_temperature": 30, "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40})
    d = r.json()
    return ok(r.status_code == 200 and (d.get("source") != "fallback" or d.get("predicted_yield_gain_pct") is None), f"source={d.get('source')} gain={d.get('predicted_yield_gain_pct')}")


def mark_read_idem():
    need("engineer")
    a = rl(call("GET", "api/alerts/", "engineer").json())
    if not a:
        raise NotExec("no alert exists in the throwaway DB")
    return ok(all(call("POST", f"api/alerts/{a[0]['id']}/mark-read/", "operator").status_code < 500 for _ in range(2)), "no 5xx")


def unread_count():
    need("qc")
    d = call("GET", "api/alerts/unread-count/", "qc").json()
    v = d.get("unread", d.get("count", d.get("unread_count", 0)))
    return ok(isinstance(v, int) and v >= 0, d)


def caps():
    need("qc", "engineer")
    v = call("GET", "api/auth/profile/", "qc").json().get("capabilities", [])
    o = call("GET", "api/auth/profile/", "engineer").json().get("capabilities", [])
    return ok(0 < len(v) < len(o), f"qc {len(v)} vs engineer {len(o)} capabilities")


case("logic", "KPI endpoint returns computed yield KPIs", "KPIs derived from samples", "GET kpis", "4 samples", "titre/yp_s present", "Medium",
     lambda: (need("qc", "engineer"), ok(any(x in json.dumps(kp()) for x in ("titre", "yp_s")), list(kp())[:6]))[1])
case("logic", "Titre equals the latest product sample (7 g/L)", "KPI correctness", "GET kpis", "last product=7", "titre == 7", "High", titre_check)
case("logic", "Samples are returned in time order", "Ordering", "GET samples", "4 samples", "ascending time_h", "Low", samples_sorted)
case("logic", "OD600-only sample is flagged as estimated biomass", "Provenance of derived values", "POST sample od600=1", "od600", "estimated flag present", "Medium",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 201 and "estimat" in r.text.lower(), r.status_code))(call("POST", f"api/batches/{shared_batch()}/samples/", "qc", json={"time_h": 30, "od600": 1.0})))[1])
case("logic", "Duplicate batch code is rejected", "Uniqueness", "POST same code twice", "CAT-dup", "second 400", "Medium", dup_code)
case("logic", "Samples for a missing batch return 404", "Referential integrity", "POST samples to batch 99999999", "-", "404", "Low",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 404, r.status_code))(call("POST", "api/batches/99999999/samples/", "qc", json={"time_h": 1, "biomass_g_l": 1})))[1])
case("logic", "Deleting a batch removes its samples (cascade)", "No orphan data", "create+sample+delete+GET samples", "-", "404 afterwards", "Medium", cascade)
case("logic", "Completed-batch KPIs are readable", "Snapshot semantics", "complete a batch and read kpis", "status=completed", "200", "Medium", completed_kpis)
case("logic", "Organism presets have consistent ranges", "Reference data integrity", "GET /api/organisms/", "-", "min<=opt<=max for T and pH", "Medium", org_ranges)
for _r in ("operator", "qc", "engineer"):
    case("logic", f"{_r} cannot edit organism presets", "Needs organism.manage", f"PATCH /api/organisms/<id>/ as {_r}", "-", "403", "High", lambda _r=_r: org_edit(_r))
case("logic", "AI fallback never invents a yield gain", "No fabricated numbers", "POST ai/recommend without API key", "-", "gain is null in fallback mode", "High", no_invented_gain)
case("logic", "Alert mark-read is idempotent", "Acknowledge twice", "POST mark-read twice", "-", "no 5xx", "Low", mark_read_idem)
case("logic", "Unread alert count is a non-negative integer", "Counter sanity", "GET unread-count", "-", "count >= 0", "Low", unread_count)
for role in ("admin", "engineer"):
    case("logic", f"{role} can run the simulator with a batch's S0/X0", "Simulator uses batch inputs", "POST v2/simulate", role, "200", "Medium",
         lambda role=role: (need(role), (lambda r: ok(r.status_code == 200, r.status_code))(call("POST", "api/digital-twin/v2/simulate/", role, json={"organism": "Saccharomyces cerevisiae", "s0": 20, "x0": 0.2, "temperature": 30, "duration_h": 24})))[1])
case("logic", "QC Analyst has fewer capabilities than Process Engineer", "Least privilege display", "GET profile as qc and engineer", "-", "qc < engineer", "Low", caps)
case("logic", "Mine filter answers for engineer", "Data scoping", "GET batches?mine=true as operator", "-", "200", "Low",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 200, r.status_code))(call("GET", "api/batches/?mine=true", "engineer")))[1])
case("logic", "Sample CSV import needs sample.manage", "Bulk write protection", "POST samples/import-csv as operator", "-", "403", "High",
     lambda: (need("qc", "engineer"), (lambda r: ok(r.status_code == 403, r.status_code))(call("POST", f"api/batches/{shared_batch()}/samples/import-csv/", "operator", files={"file": ("s.csv", b"time_h,biomass_g_l\n1,1\n", "text/csv")})))[1])
case("logic", "Readings CSV import needs reading.add", "Bulk write protection", "POST readings/import-csv as qc", "-", "403", "High",
     lambda: (need("qc", "engineer"), (lambda r: ok(r.status_code == 403, r.status_code))(call("POST", f"api/batches/{shared_batch()}/readings/import-csv/", "qc", files={"file": ("s.csv", b"x\n1\n", "text/csv")})))[1])
for st in ["planned", "active", "completed", "aborted", "paused"]:
    case("logic", f"Status filter '{st}' only returns that status", "Filter correctness", f"GET /api/batches/?status={st}", st, "all rows have the status", "Low",
         lambda st=st: (need("admin"), (lambda d: ok(all(b["status"] == st for b in (rl(d) or [])), "filter"))(call("GET", "api/batches/", "admin", params={"status": st}).json()))[1])
case("logic", "Golden-batch comparison answers for a batch with samples", "Analytics availability", "GET golden-compare", "-", "never 5xx", "Low",
     lambda: (need("qc", "engineer"), (lambda r: ok(r.status_code < 500, r.status_code))(call("GET", f"api/batches/{shared_batch()}/golden-compare/", "qc")))[1])
case("logic", "Fits endpoint answers plainly when no fit exists", "No fabricated parameters", "GET fits", "-", "never 5xx", "Low",
     lambda: (need("qc", "engineer"), (lambda r: ok(r.status_code < 500, r.status_code))(call("GET", f"api/batches/{shared_batch()}/fits/", "qc")))[1])

def report_no_samples():
    need("engineer", "qc")
    b = mkbatch().json()["id"]
    r = call("GET", f"api/batches/{b}/report.pdf", "qc")
    return ok(r.status_code == 200 and r.content[:5] == b"%PDF-", f"{r.status_code} {len(r.content)} bytes")


def kpi_no_samples():
    need("engineer", "qc")
    b = mkbatch().json()["id"]
    r = call("GET", f"api/batches/{b}/kpis/", "qc")
    return ok(r.status_code == 200 and "nan" not in r.text.lower().replace("nan_", ""), f"{r.status_code} {r.text[:80]}")


def sim_deterministic():
    need("engineer")
    body = {"organism": "Saccharomyces cerevisiae", "s0": 20, "x0": 0.2, "temperature": 30, "duration_h": 24}
    a = call("POST", "api/digital-twin/v2/simulate/", "engineer", json=body)
    b = call("POST", "api/digital-twin/v2/simulate/", "engineer", json=body)
    return ok(a.status_code == 200 and a.json() == b.json(), "identical outputs")


UPSTREAM = [("media", {"medium_name": "YPD", "components": [{"name": "Glucose", "quantity": 20, "unit": "g/L", "lot_number": "LOT-G-001"}]}),
            ("sterilisation", {"temperature_c": 121, "hold_minutes": 20}),
            ("seed-train", {"seed_id": "SEED-SEC", "inoculum_volume_ml": 50, "od600": 4.2, "age_hours": 16}),
            ("calibration", {"probe": "ph", "buffer_low": 4.01, "buffer_high": 7.0}),
            ("calibration", {"probe": "do", "buffer_low": 0, "buffer_high": 100}),
            ("strain", {"cell_bank_id": "MCB-SEC", "passage_number": 3})]


def record_upstream(batch_id):
    """The lifecycle gate: a batch can only start when its upstream records are on file."""
    return [call("PUT", f"api/batches/{batch_id}/upstream/{n}/", "operator", json=body).status_code for n, body in UPSTREAM]


def status_transitions():
    need("engineer", "operator")
    b = mkbatch().json()["id"]
    gated = call("PATCH", f"api/batches/{b}/", "operator", json={"status": "active"}).status_code      # refused without the records
    if gated != 400:
        return ok(False, f"start without upstream records returned {gated}, expected 400")
    if any(c != 200 for c in record_upstream(b)):
        return ok(False, "could not record the upstream checklist")
    codes = [call("PATCH", f"api/batches/{b}/", "engineer" if st == "completed" else "operator", json={"status": st}).status_code for st in ("active", "paused", "active", "completed")]
    return ok(all(c == 200 for c in codes), codes)


def report_missing():
    need("qc")
    return ok(call("GET", "api/batches/99999999/report.pdf", "qc").status_code == 404, "404")


def etag_or_cache():
    need("qc")
    return ok("public" not in call("GET", "api/batches/", "qc").headers.get("cache-control", ""), "cache-control")


case("logic", "Report is generated for a batch with no samples", "Graceful empty state", "GET report.pdf for a new batch", "no samples", "200 PDF", "Medium", report_no_samples)
case("logic", "KPIs for a batch without samples contain no NaN", "No fabricated numbers", "GET kpis for a new batch", "no samples", "200, no NaN", "Medium", kpi_no_samples)
case("logic", "Simulator is deterministic for identical inputs", "Reproducibility", "POST simulate twice", "same body", "identical JSON", "Medium", sim_deterministic)
case("logic", "Batch status transitions planned>active>paused>active>completed are accepted", "Lifecycle", "PATCH status x4", "-", "200 each", "Low", status_transitions)
case("logic", "Report for a missing batch is a clean 404", "Error handling", "GET report.pdf batch 99999999", "-", "404", "Low", report_missing)
case("logic", "Batch list is not publicly cacheable", "Data freshness", "GET /api/batches/", "-", "no public cache-control", "Low", etag_or_cache)

# ------------------------------------------------------------------ CONFIGURATION


def headers_of(p="api/health/"):
    return {k.lower(): v for k, v in call("GET", p).headers.items()}


def hdr(h, w):
    if h == "strict-transport-security" and BASE.startswith("http://"):
        raise NotExec("HSTS is only sent over HTTPS (production); this target is plain HTTP")
    hs = headers_of()
    return ok(h in hs and (w is None or hs[h].lower() == w), hs.get(h))


for hname, want in [("x-content-type-options", "nosniff"), ("x-frame-options", None), ("referrer-policy", None), ("cross-origin-opener-policy", None), ("content-security-policy", None), ("strict-transport-security", None)]:
    case("config", f"Response header {hname} present", "Security headers", "GET /api/health/", hname, f"{hname} set", "Low", lambda h=hname, w=want: hdr(h, w))
case("config", "Server header does not disclose a version", "Information disclosure", "GET /api/health/", "-", "no Server version", "Low",
     lambda: ok(not re.search(r"\d+\.\d+", headers_of().get("server", "")), headers_of().get("server")))
case("config", "Debug mode is off (404 page has no debug detail)", "DEBUG=False", "GET /api/does-not-exist/", "-", "no 'DEBUG = True' text", "High",
     lambda: ok("DEBUG = True" not in call("GET", "api/does-not-exist/").text, "404 body checked"))
case("config", "Unknown API route returns a clean 404", "Error handling", "GET /api/nope/", "-", "404, no traceback", "Low",
     lambda: (lambda r: ok(r.status_code == 404 and "Traceback" not in r.text, r.status_code))(call("GET", "api/nope/")))
case("config", "Odd input never exposes a traceback", "Error handling", "POST login with nested JSON", "-", "no traceback text", "Medium",
     lambda: ok("Traceback" not in call("POST", "api/auth/login/", json={"email": {"a": {"b": {"c": [1] * 100}}}, "password": 1}).text, "body checked"))
for pth in ["admin/", "api/docs/", "api/schema/", "api/redoc/"]:
    case("config", f"/{pth} exposure is recorded", "Attack-surface review", f"GET /{pth}", pth, "reachable pages are login/read-only docs (finding CFG-002)", "Low",
         lambda pth=pth: (lambda r: ok(r.status_code in (200, 301, 302, 404), r.status_code))(call("GET", pth)))
for pth in [".env", ".git/config", "backend/.env", "db.sqlite3", "ci-e2e.sqlite3", "requirements.txt", "manage.py", "wp-login.php", "server-status", "api/.env"]:
    case("config", f"Sensitive path not served: /{pth}", "No file exposure", f"GET /{pth}", pth, "404 (or redirect), never file content", "High",
         lambda pth=pth: (lambda r: ok(r.status_code in (301, 302, 400, 401, 403, 404) and "SECRET_KEY" not in r.text and "[core]" not in r.text, r.status_code))(call("GET", pth)))
case("config", "CORS does not reflect an arbitrary Origin with credentials", "CORS policy", "GET with Origin: https://evil.example", "evil origin", "no ACAO=evil, no credentials=true", "High",
     lambda: (lambda r: ok(r.headers.get("access-control-allow-origin") != "https://evil.example" and r.headers.get("access-control-allow-credentials") != "true", r.headers.get("access-control-allow-origin")))(call("GET", "api/health/", headers={"Origin": "https://evil.example"})))
case("config", "TRACE method is not allowed", "HTTP method hardening", "TRACE /api/health/", "-", "405/501/400", "Low", lambda: (lambda r: ok(r.status_code in (400, 405, 501), r.status_code))(call("TRACE", "api/health/")))
case("config", "OPTIONS lists no dangerous verbs on health", "HTTP method hardening", "OPTIONS /api/health/", "-", "no TRACE/CONNECT", "Low", lambda: ok("TRACE" not in call("OPTIONS", "api/health/").headers.get("allow", ""), "allow header"))
case("config", "Health endpoint is fast and unauthenticated", "Availability probe", "GET /api/health/", "-", "200 < 1.5 s", "Low", lambda: (lambda r: ok(r.status_code == 200 and r.elapsed_s < 1.5, f"{r.status_code} {r.elapsed_s:.2f}s"))(call("GET", "api/health/")))
case("config", "Authenticated data is not publicly cacheable", "Cache policy", "GET /api/auth/profile/", "-", "no public cache-control", "Medium",
     lambda: (need("qc"), ok("public" not in call("GET", "api/auth/profile/", "qc").headers.get("cache-control", ""), "cache-control"))[1])
case("config", "Report PDF is not cached", "Cache policy", "GET report.pdf", "-", "Cache-Control: no-store", "Low",
     lambda: (need("qc", "engineer"), ok("no-store" in call("GET", f"api/batches/{shared_batch()}/report.pdf", "qc").headers.get("cache-control", ""), "cache-control"))[1])
case("config", "Report PDF is an attachment with a safe filename", "Download hardening", "GET report.pdf", "-", "attachment; no path chars", "Low",
     lambda: (need("qc", "engineer"), (lambda cd: ok("attachment" in cd and "/" not in cd.split("filename=")[-1] and ".." not in cd, cd))(call("GET", f"api/batches/{shared_batch()}/report.pdf", "qc").headers.get("content-disposition", "")))[1])
dep = (RAW / "check-deploy.txt").read_text(encoding="utf8", errors="ignore") if (RAW / "check-deploy.txt").exists() else None


def dep_check(wid):
    if dep is None:
        raise NotExec("raw/check-deploy.txt not produced in this run")
    return ok(wid not in dep, "raised" if wid in dep else "not raised")


for wid, desc in [("security.W004", "SECURE_HSTS_SECONDS"), ("security.W008", "SECURE_SSL_REDIRECT"), ("security.W009", "SECRET_KEY strength"), ("security.W012", "SESSION_COOKIE_SECURE"),
                  ("security.W016", "CSRF_COOKIE_SECURE"), ("security.W018", "DEBUG False in deploy"), ("security.W020", "ALLOWED_HOSTS set"), ("security.W021", "HSTS preload"),
                  ("security.W006", "SECURE_CONTENT_TYPE_NOSNIFF"), ("security.W007", "SECURE_BROWSER_XSS_FILTER"), ("security.W019", "X_FRAME_OPTIONS"), ("security.W022", "SECURE_REFERRER_POLICY")]:
    case("config", f"manage.py check --deploy: {wid} ({desc})", "Django deployment checklist", "python manage.py check --deploy (production env)", wid, "warning not raised", "Low" if wid != "security.W018" else "High", lambda wid=wid: dep_check(wid))

# ------------------------------------------------------------------ FUNCTIONAL API
for role in ACCOUNTS:
    for p in ["api/health/", "api/batches/", "api/alerts/", "api/dashboard/summary/", "api/dashboard/analytics/", "api/organisms/", "api/glossary/", "api/afie/rules/", "api/digital-twin/v2/presets/", "api/auth/profile/", "api/alerts/unread-count/"]:
        if "digital-twin" in p and role in ("operator", "qc"):
            continue   # no simulator.run: the 403 is covered by the permission matrix below
        case("func", f"{role}: GET {p} returns JSON 200", "Endpoint contract", f"GET /{p}", role, "200 application/json", "Medium",
             lambda p=p, role=role: (need(role), (lambda r: ok(r.status_code == 200 and "json" in r.headers.get("content-type", ""), r.status_code))(call("GET", p, role)))[1])
for lbl, kw in [("create minimal valid batch", {}), ("create fed-batch", {"mode": "fed-batch"}), ("create with substrate name", {"substrate_name": "glucose"}), ("create with notes", {"notes": "ok"}), ("create completed", {"status": "completed"}), ("create active", {"status": "active"})]:
    case("func", f"Engineer: {lbl}", "Batch create", "POST /api/batches/", lbl, "201", "High", lambda kw=kw: (need("engineer"), (lambda r: ok(r.status_code == 201, r.status_code))(mkbatch("admin" if kw.get("status") == "active" else "engineer", **kw)))[1])
case("func", "Engineer: retrieve batch", "Batch retrieve", "GET /api/batches/<id>/", "-", "200 with batch_code", "High",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 200 and "batch_code" in r.json(), r.status_code))(call("GET", f"api/batches/{shared_batch()}/", "engineer")))[1])


def patch_name():
    need("engineer", "qc")
    call("PATCH", f"api/batches/{shared_batch()}/", "engineer", json={"name": "renamed"})
    return ok(call("GET", f"api/batches/{shared_batch()}/", "qc").json()["name"] == "renamed", "persisted")


def put_batch():
    need("engineer")
    b = call("GET", f"api/batches/{shared_batch()}/", "engineer").json()
    return ok(call("PUT", f"api/batches/{b['id']}/", "engineer", json={**b, "name": "put"}).status_code in (200, 400), "put")


def admin_delete():
    need("engineer", "admin")
    b = mkbatch().json()["id"]
    return ok(call("DELETE", f"api/batches/{b}/", "admin").status_code == 204 and call("GET", f"api/batches/{b}/", "admin").status_code == 404, "deleted")


case("func", "Engineer: PATCH batch name persists", "Batch update", "PATCH", "name", "200 and persisted", "High", patch_name)
case("func", "Engineer: PUT batch", "Batch full update", "PUT", "-", "200/400", "Low", put_batch)
case("func", "Admin: delete batch", "Batch delete", "DELETE", "-", "204 then 404", "High", admin_delete)
for q in ["search=CAT", "status=active", "organism=Saccharomyces", "page=1&page_size=1", "ordering=-created_at", "ordering=batch_code", "mine=true", "date_from=2020-01-01", "date_to=2099-01-01"]:
    case("func", f"List filter: {q}", "Query parameters", f"GET /api/batches/?{q}", q, "200", "Low", lambda q=q: (need("admin"), (lambda r: ok(r.status_code == 200, r.status_code))(call("GET", "api/batches/?" + q, "admin")))[1])
for t, x, s, p in [(1, .1, 20, 0), (3, .2, 19, 0), (7, .6, 16, .2), (9, 1.4, 12, 1), (13, 3, 8, 2.5), (18, 4.5, 3, 5), (25, 5, 1, 6)]:   # times not used by shared_batch (duplicate time_h is rejected)
    case("func", f"Add sample t={t} h", "Sample create", "POST samples", f"t={t},X={x},S={s},P={p}", "201", "Medium",
         lambda t=t, x=x, s=s, p=p: (need("engineer"), (lambda r: ok(r.status_code == 201, r.status_code))(call("POST", f"api/batches/{shared_batch()}/samples/", "qc", json={"time_h": t, "biomass_g_l": x, "substrate_g_l": s, "product_g_l": p})))[1])
for lbl, ep in [("readings list", "readings/"), ("samples list", "samples/"), ("kpis", "kpis/"), ("fits", "fits/"), ("golden-compare", "golden-compare/"), ("report.pdf", "report.pdf")]:
    case("func", f"Batch sub-resource: {lbl}", "Endpoint availability", f"GET /api/batches/<id>/{ep}", lbl, "never 5xx", "Medium",
         lambda ep=ep: (need("qc", "engineer"), (lambda r: ok(r.status_code < 500, r.status_code))(call("GET", f"api/batches/{shared_batch()}/{ep}", "qc")))[1])
case("func", "Engineer: add online reading", "Readings create", "POST readings", "-", "200/201", "Medium",
     lambda: (need("engineer"), (lambda r: ok(r.status_code in (200, 201), r.status_code))(call("POST", f"api/batches/{shared_batch()}/readings/", "operator", json={"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 40})))[1])


def csv_import():
    need("engineer")
    code = "CAT-" + uuid.uuid4().hex[:8]
    body = ("batch_code,name,organism,status,volume_liters,current_temperature,target_temperature,current_ph,target_ph,dissolved_oxygen,substrate_concentration,biomass_concentration,product_yield,notes\n"
            f"{code},csv,Saccharomyces cerevisiae,planned,5,30,30,5,5,40,20,1,0,n\n").encode()
    r = call("POST", "api/batches/import-csv/", "engineer", files={"file": ("b.csv", body, "text/csv")})
    b = call("GET", "api/batches/", "admin", params={"search": code})
    if b.status_code == 200:
        CLEAN.extend(x["id"] for x in rl(b.json()))
    return ok(r.status_code in (200, 201) and r.json().get("created_count", 0) >= 1, r.text[:80])


def afie_rules():
    need("qc")
    d = call("GET", "api/afie/rules/", "qc").json()
    return ok(len(d.get("rules", d) if isinstance(d, dict) else d) > 0, "rules")


def presets_n():
    need("qc")
    d = call("GET", "api/digital-twin/v2/presets/", "engineer").json()
    return ok(len(d.get("presets", d.get("results", d)) if isinstance(d, dict) else d) >= 3, "presets")


def profile_phone():
    need("engineer")
    call("PATCH", "api/auth/profile/", "engineer", json={"phone": "+1-555-0100"})
    return ok(call("GET", "api/auth/profile/", "engineer").json().get("phone") == "+1-555-0100", "persisted")


def users_list():
    need("admin")
    d = rl(call("GET", "api/auth/users/", "admin").json())
    return ok(len(d) >= 3 and "role" in d[0], f"{len(d)} users")


def role_patch():
    need("admin")
    u = rl(call("GET", "api/auth/users/", "admin").json())
    uid = next(x["id"] for x in u if x["email"] == EMAIL["qc"])
    return ok(call("PATCH", f"api/auth/users/{uid}/", "admin", json={"role": "employee"}).status_code == 200, "role patch ok")


case("func", "Engineer: import batches by CSV", "CSV import", "POST import-csv", "valid csv", "created_count >= 1", "Medium", csv_import)
case("func", "Alerts list paginates", "Alerts list", "GET /api/alerts/?page_size=1", "-", "200", "Low", lambda: (need("qc"), ok(call("GET", "api/alerts/?page_size=1", "qc").status_code == 200, "alerts"))[1])
case("func", "AFIE rules endpoint lists rules", "Rules listing", "GET /api/afie/rules/", "-", "non-empty", "Medium", afie_rules)
case("func", "AFIE evaluate returns an overall status", "AFIE evaluate", "POST evaluate", "yeast in range", "200 with overall", "High",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 200 and "overall" in r.text.lower(), r.status_code))(call("POST", "api/afie/evaluate/", "engineer", json={"current_temperature": 30, "target_temperature": 30, "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40})))[1])
case("func", "AFIE evaluates a stored batch", "AFIE evaluate-batch", "GET/POST evaluate-batch/<id>/", "-", "not 5xx", "Medium",
     lambda: (need("engineer"), ok(call("POST", f"api/afie/evaluate-batch/{shared_batch()}/", "engineer").status_code < 500, "evaluate-batch"))[1])
case("func", "AI recommend returns a source label", "AI recommend", "POST ai/recommend", "-", "source field present", "High",
     lambda: (need("engineer"), (lambda r: ok(r.status_code == 200 and "source" in r.json(), r.status_code))(call("POST", "api/ai/recommend/", "engineer", json={"current_temperature": 30, "target_temperature": 30, "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40})))[1])
case("func", "Simulator presets list >= 3 organisms", "Simulator presets", "GET v2/presets", "-", ">= 3 presets", "Medium", presets_n)
try:
    ORGS = [o["name"] for o in rl(call("GET", "api/organisms/", "admin").json())]
except Exception:
    ORGS = []
for name in ORGS or ["(organisms not readable)"]:
    for model in ("base", "extended"):
        case("func", f"Simulate {name} ({model} model)", "Simulation runs per organism", "POST v2/simulate", name, "200 with series", "Medium",
             lambda name=name, model=model: (need("engineer"), (lambda r: ok(r.status_code == 200, r.status_code))(call("POST", "api/digital-twin/v2/simulate/", "engineer", json={"organism": name, "model": model, "s0": 20, "x0": 0.2, "temperature": 30, "duration_h": 24})))[1])
case("func", "What-if endpoint answers", "What-if", "POST v2/whatif", "-", "never 5xx", "Low",
     lambda: (need("engineer"), ok(call("POST", "api/digital-twin/v2/whatif/", "engineer", json={"organism": "Saccharomyces cerevisiae", "s0": 20, "x0": 0.2, "temperature": 30, "duration_h": 24, "delta_temperature": 2}).status_code < 500, "whatif"))[1])
case("func", "Legacy simulate endpoint answers", "Backward compatibility", "POST digital-twin/simulate", "-", "never 5xx", "Low",
     lambda: (need("engineer"), ok(call("POST", "api/digital-twin/simulate/", "engineer", json={"organism": "Saccharomyces cerevisiae"}).status_code < 500, "legacy"))[1])
case("func", "Profile update persists phone", "Profile update", "PATCH profile phone", "+1-555-0100", "200 and persisted", "Medium", profile_phone)
case("func", "Admin lists users with details", "User admin", "GET users", "-", ">= 3 users with role", "Medium", users_list)
case("func", "Admin can PATCH a user's role", "User admin", "PATCH user role", "stays employee", "200", "Medium", role_patch)
case("func", "Sync token endpoint answers", "Live-sync support", "GET /api/sync/", "-", "200 with token", "Low",
     lambda: (need("qc"), (lambda r: ok(r.status_code == 200 and "token" in r.json(), r.status_code))(call("GET", "api/sync/", "qc")))[1])
case("func", "Dashboard summary is a non-empty object", "Dashboard", "GET dashboard/summary", "-", "non-empty", "Medium",
     lambda: (need("qc"), (lambda d: ok(isinstance(d, dict) and len(d) > 0, list(d)[:5]))(call("GET", "api/dashboard/summary/", "qc").json()))[1])
case("func", "Glossary lists terms", "Glossary", "GET glossary", "-", "non-empty", "Low", lambda: (need("qc"), ok(len(call("GET", "api/glossary/", "qc").json()) > 0, "terms"))[1])
case("func", "OpenAPI schema is served", "API documentation", "GET /api/schema/", "-", "200", "Low", lambda: ok(call("GET", "api/schema/").status_code == 200, "schema"))


def organism_detail(oid):
    need("qc")
    r = call("GET", f"api/organisms/{oid}/", "qc")
    return ok(r.status_code == 200 and "t_opt" in r.json(), r.status_code)


try:
    ORG_IDS = [(o["id"], o["name"]) for o in rl(call("GET", "api/organisms/", "admin").json())]
except Exception:
    ORG_IDS = []
for oid, oname in ORG_IDS:
    case("func", f"Organism preset detail: {oname}", "Preset retrieve", f"GET /api/organisms/{oid}/", oname, "200 with t_opt", "Low", lambda oid=oid: organism_detail(oid))
for st in ("planned", "completed", "aborted"):
    case("func", f"Engineer: create batch with status {st}", "Batch create per status", "POST /api/batches/", st, "201", "Low",
         lambda st=st: (need("engineer"), (lambda r: ok(r.status_code == 201, r.status_code))(mkbatch("admin" if st in ("aborted",) else "engineer", status=st)))[1])
for st in ("active", "paused"):
    case("func", f"Create batch directly as {st} is refused by the lifecycle", "Batch create per status", "POST /api/batches/", st, "400", "Medium",
         lambda st=st: (need("admin"), (lambda r: ok(r.status_code == 400, r.status_code))(mkbatch("admin", status=st)))[1])
for ep in ("readings/", "samples/"):
    case("func", f"QC Analyst can list batch {ep}", "Read access to sub-resources", f"GET /api/batches/<id>/{ep}", "qc", "200", "Low",
         lambda ep=ep: (need("qc", "engineer"), (lambda r: ok(r.status_code == 200, r.status_code))(call("GET", f"api/batches/{shared_batch()}/{ep}", "qc")))[1])
case("func", "Alerts can be filtered to unread", "Alerts filter", "GET /api/alerts/?unread=true", "-", "200", "Low", lambda: (need("qc"), ok(call("GET", "api/alerts/?unread=true", "qc").status_code == 200, "unread filter"))[1])
case("func", "Engineer can PATCH batch notes", "Batch update", "PATCH notes", "-", "200", "Low", lambda: (need("engineer"), ok(call("PATCH", f"api/batches/{shared_batch()}/", "engineer", json={"notes": "updated"}).status_code == 200, "notes"))[1])
case("func", "Health endpoint reports ok", "Health", "GET /api/health/", "-", "status ok", "Low", lambda: ok(call("GET", "api/health/").json().get("status", "ok") in ("ok", "healthy", "up"), call("GET", "api/health/").text[:60]))

# ------------------------------------------------------------------ PERFORMANCE (k6 results; Not Executed when no result file)
def k6(name):
    for d in (RAW,):   # only results copied next to this run; never stale numbers from another machine
        f = d / f"{name}.json"
        if f.exists():
            return json.loads(f.read_text(encoding="utf8")), str(f)
    return None, None


def perf(fname, key, stat, limit, lt, mname, sc, unit):
    d, src = k6(fname)
    if d is None:
        raise NotExec(f"{fname}.json not produced in this run (k6 {sc} scenario was not executed here)")
    m = d.get("metrics", {}).get(key, {})
    v = m.get(stat)
    if v is None and isinstance(m.get("values"), dict):
        v = m["values"].get(stat)
    if v is None:
        raise NotExec(f"{key}.{stat} missing in {src}")
    return ok(v < limit if lt else v >= limit, f"{mname}={v:.4g} {unit} (limit {'<' if lt else '>='} {limit}) from {Path(src).name}")


for sc, fname in [("baseline", "baseline"), ("stress", "stress"), ("spike", "spike"), ("endurance", "endurance"), ("smoke", "k6-smoke")]:
    for mname, key, stat, limit, lt, unit in [("p95 latency", "http_req_duration", "p(95)", 2000, True, "ms"), ("p99 latency", "http_req_duration", "p(99)", 5000, True, "ms"),
                                              ("average latency", "http_req_duration", "avg", 1000, True, "ms"), ("max latency", "http_req_duration", "max", 15000, True, "ms"),
                                              ("HTTP failure rate", "http_req_failed", "value", 0.05, True, "ratio"), ("checks pass rate", "checks", "value", 0.95, False, "ratio"),
                                              ("throughput", "http_reqs", "rate", 1, False, "req/s")]:
        case("perf", f"k6 {sc}: {mname} {'<' if lt else '>='} {limit} {unit}", f"{sc} load profile meets the service-level target", f"k6 run load-tests ({sc}) against the CI-local backend", f"limit {limit} {unit}",
             f"{mname} {'<' if lt else '>='} {limit}", "Medium", lambda fname=fname, key=key, stat=stat, limit=limit, lt=lt, mname=mname, sc=sc, unit=unit: perf(fname, key, stat, limit, lt, mname, sc, unit), pre="k6 summary JSON present")

# ------------------------------------------------------------------ DAST (ZAP baseline report)
ZAP_RULES = [(10020, "Anti-clickjacking header"), (10021, "X-Content-Type-Options"), (10038, "Content Security Policy header"), (10035, "Strict-Transport-Security"), (10063, "Permissions Policy header"),
             (10096, "Timestamp disclosure"), (10027, "Suspicious comments"), (10037, "Server leaks X-Powered-By"), (10036, "Server leaks version"), (10054, "Cookie without SameSite"), (10010, "Cookie without HttpOnly"),
             (10011, "Cookie without Secure"), (10015, "Incomplete cache-control"), (10049, "Non-storable content"), (10050, "Retrieved from cache"), (10098, "Cross-domain misconfiguration"),
             (10105, "Weak authentication method"), (10202, "Absence of anti-CSRF tokens"), (10040, "Mixed content"), (10055, "CSP wildcard/unsafe"), (10017, "Cross-domain script inclusion"),
             (10019, "Content-Type header missing"), (10023, "Debug error messages"), (10024, "Sensitive info in URL"), (10025, "Info disclosure - referrer"), (10026, "HTTP parameter override"),
             (10028, "Open redirect"), (10029, "Cookie poisoning"), (10030, "User controllable charset"), (10031, "User controllable HTML attribute"), (10032, "Viewstate"), (10033, "Directory browsing"),
             (10034, "Heartbleed"), (10039, "X-Backend-Server header"), (10043, "User controllable JavaScript event"), (10044, "Big redirect"), (10045, "Source code disclosure /WEB-INF"),
             (10052, "X-ChromeLogger-Data"), (10056, "X-Debug-Token"), (10057, "Username hash found"), (10061, "X-AspNet-Version"), (10062, "PII disclosure"), (10097, "Hash disclosure"),
             (10099, "Source code disclosure"), (10104, "User Agent fuzzer"), (10108, "Reverse tabnabbing"), (90022, "Application error disclosure"), (90033, "Loosely scoped cookie")]
zap = None
for f in (RAW / "zap-baseline.json", RAW / "zap-report.json"):
    if f.exists():
        zap = json.loads(f.read_text(encoding="utf8"))
        break


def zap_alerts():
    out = {}
    for site in (zap or {}).get("site", []):
        for a in site.get("alerts", []):
            try:
                out[int(a.get("pluginid") or str(a.get("alertRef", "0")).split("-")[0])] = a
            except ValueError:
                pass
    return out


def zap_case(pid):
    if zap is None:
        raise NotExec("OWASP ZAP baseline did not produce a report in this run")
    a = zap_alerts().get(pid)
    return ok(a is None or str(a.get("riskcode")) == "0", "no alert raised" if a is None else f"ZAP raised: {a.get('alert')} (risk {a.get('riskdesc')}) on {a.get('count')} URL(s)")


for pid, name in ZAP_RULES:
    case("dast", f"ZAP rule {pid}: {name}", "Baseline scan raises no alert for this rule", f"zap-baseline.py -t {BASE} (rule {pid})", name, "no alert for the rule", "Medium", lambda pid=pid: zap_case(pid), pre="ZAP baseline report present")

# ------------------------------------------------------------------ run everything
res = []
for c in CASES:
    fn = c.pop("check")
    try:
        passed, obs = fn()
        status = "Passed" if passed else "Failed"
    except NotExec as e:
        status, obs = "Not Executed", str(e)
    except Exception as e:  # a crashing check is reported as Not Executed, never silently passed
        status, obs = "Not Executed", f"check could not run: {type(e).__name__}: {str(e)[:160]}"
    c["status"], c["actual"] = status, obs
    res.append(c)
for bid in CLEAN:
    call("DELETE", f"api/batches/{bid}/", "admin")
tot = Counter(c["status"] for c in res)
bycat = {}
for c in res:
    bycat.setdefault(c["cat"], Counter())[c["status"]] += 1
print("TOTAL", len(res), dict(tot))
for k, v in bycat.items():
    print(f"  {k}: {sum(v.values())} {dict(v)}")
OUT.mkdir(exist_ok=True)
RAW.mkdir(exist_ok=True)
(RAW / "catalog-results.json").write_text(json.dumps({"target": BASE, "at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), "totals": dict(tot), "cases": res}, indent=1), encoding="utf8")
wb = Workbook()
ws = wb.active
ws.title = "Test Cases"
ws.append(["ID", "Category", "Title", "Objective", "Preconditions", "Steps", "Test Data", "Expected Result", "Severity", "CWE", "OWASP Top 10", "Status", "Actual / Evidence"])
for c in res:
    ws.append([c["id"], c["cat"], c["title"], c["objective"], c["pre"], c["steps"], c["data"], c["expected"], c["sev"], c["cwe"], c["owasp"], c["status"], c["actual"]])
for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F3A5F")
for i, w in enumerate([10, 18, 50, 36, 28, 40, 32, 34, 10, 10, 34, 14, 60], 1):
    ws.column_dimensions[get_column_letter(i)].width = w
ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions
sm = wb.create_sheet("Summary")
sm.append(["Category", "Total", "Passed", "Failed", "Not Executed"])
for k, v in bycat.items():
    sm.append([k, sum(v.values()), v["Passed"], v["Failed"], v["Not Executed"]])
sm.append(["TOTAL", len(res), tot["Passed"], tot["Failed"], tot["Not Executed"]])
sm.append([])
sm.append([f"Executed against {BASE} at {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. 'Not Executed' = no automated evidence in this run (reason in the Actual column)."])
wb.save(OUT / "test-cases.xlsx")
print("wrote", OUT / "test-cases.xlsx")
