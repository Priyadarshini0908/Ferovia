"""Server-side authorisation and API contract of the live backend (the UI is not trusted)."""
import pytest, requests
from helpers import *

GET_ALL = ["api/batches/", "api/alerts/", "api/auth/profile/", "api/organisms/", "api/batches/?mine=true", "api/batches/?search=FERM", "api/batches/?page_size=2",
           "api/sync/"]
CASES = [(r, p) for r in ROLES for p in GET_ALL]


@pytest.mark.critical
@pytest.mark.parametrize("role,path", CASES, ids=[f"{r}-{p}" for r, p in CASES])
def test_authenticated_get_ok(role, path):
    assert api("GET", path, role).status_code == 200


@pytest.mark.critical
@pytest.mark.parametrize("path", GET_ALL + ["api/auth/users/", "api/batches/1/", "api/batches/1/report.pdf"])
def test_unauthenticated_get_is_401(path):
    assert api("GET", path).status_code in (401, 403)


@pytest.mark.parametrize("path", ["api/afie/evaluate/", "api/ai/recommend/"])
@pytest.mark.parametrize("role,expected", [("admin", 200), ("engineer", 200), ("operator", 403), ("qc", 403)])
def test_afie_and_ai_permission(role, expected, path):
    body = {"current_temperature": 30, "target_temperature": 30, "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40}
    r = api("POST", path, role, json=body)
    assert r.status_code == expected


@pytest.mark.parametrize("role,expected", [("admin", 200), ("operator", 403), ("qc", 403), ("engineer", 403)])
def test_user_list_admin_only(role, expected):
    assert api("GET", "api/auth/users/", role).status_code == expected


@pytest.mark.parametrize("role", ["operator", "qc", "engineer"])
def test_non_admin_cannot_change_roles(role):
    users = api("GET", "api/auth/users/", "admin").json()
    users = users.get("results", users)
    assert api("PATCH", f"api/auth/users/{users[0]['id']}/", role, json={"role": "admin"}).status_code in (403, 404)


@pytest.mark.parametrize("role", ["operator", "qc"])
def test_only_planners_create_batches(role):
    assert api("POST", "api/batches/", role, json={"batch_code": "SELTEST-V", "name": "x", "organism": "x"}).status_code == 403


def test_operator_cannot_download_reports():
    assert api("GET", "api/batches/1/report.pdf", "operator").status_code == 403


@pytest.mark.parametrize("role", ["admin", "qc", "engineer"])
def test_report_pdf_download(role):
    b = api("GET", "api/batches/?page_size=1", role).json()["results"]
    if not b: pytest.skip("no batch")
    r = api("GET", f"api/batches/{b[0]['id']}/report.pdf", role)
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and "application/pdf" in r.headers["content-type"]


def test_report_pdf_unknown_batch_404():
    assert api("GET", "api/batches/99999999/report.pdf", "admin").status_code == 404


@pytest.mark.parametrize("bad", [{"email": "x@x.com", "password": "wrong"}, {"email": "", "password": ""}, {"email": "admin@ferovia.local"}, {}])
def test_login_rejects_bad_credentials(bad):
    assert api("POST", "api/auth/login/", json=bad).status_code in (400, 401, 429)


@pytest.mark.parametrize("hdr", ["Bearer garbage", "Bearer ", "Basic abc", "garbage"])
def test_malformed_auth_header_rejected(hdr):
    assert requests.get(API_URL + "api/batches/", headers={"Authorization": hdr}, timeout=60).status_code in (401, 403)


@pytest.mark.parametrize("path", ["api/batches/", "api/alerts/", "api/organisms/"])
def test_list_endpoints_paginate(path):
    d = api("GET", path + "?page_size=1", "qc").json()
    assert isinstance(d, (dict, list)) and (not isinstance(d, dict) or "results" in d)


def test_cors_or_security_headers_present():
    r = requests.get(API_URL + "api/health/", timeout=60)
    assert r.headers.get("x-content-type-options", "").lower() == "nosniff"


def test_sql_injection_in_search_is_harmless():
    r = api("GET", "api/batches/?search=%27%20OR%201%3D1%3B--", "admin")
    assert r.status_code in (200, 400, 403) and "Traceback" not in r.text   # served as data or blocked, never an error page


def test_xss_payload_in_search_not_reflected_raw():
    r = api("GET", "api/batches/?search=%3Cscript%3Ealert(1)%3C/script%3E", "admin")
    assert r.status_code in (200, 400, 403) and "<script>" not in r.text


@pytest.mark.parametrize("role", ["operator", "qc", "engineer"])
@pytest.mark.parametrize("path", ["api/auth/users/", "api/auth/users/999999/reset-password/"])
def test_non_admin_cannot_manage_accounts(role, path):
    r = api("POST", path, role, json={"email": "x@example.com", "full_name": "X"})   # refused before anything is looked up
    assert r.status_code == 403
