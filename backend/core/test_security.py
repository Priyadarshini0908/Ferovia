"""Security regression tests (authn/authz, JWT tampering, IDOR-style, injection, headers, validation).
Run with the normal backend pytest; also executed by .github/workflows/security-review.yml."""
import base64
import json

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from batches.models import Batch
from core.models import User, UserRole

PW = "StrongPassword!123"


@pytest.fixture(autouse=True)
def _clear():
    cache.clear()
    yield
    cache.clear()


def _user(email, role):
    return User.objects.create_user(email=email, password=PW, full_name=email, role=role)


def _client(user=None):
    c = APIClient()
    if user:
        tok = c.post("/api/auth/login/", {"email": user.email, "password": PW}, format="json").json()["access"]
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    return c


@pytest.fixture
def batch(db):
    return Batch.objects.create(batch_code="SEC-1", name="n", organism="o")


PROTECTED_GET = ["/api/dashboard/summary/", "/api/batches/", "/api/alerts/", "/api/alerts/unread-count/",
                 "/api/afie/rules/", "/api/auth/profile/", "/api/auth/users/"]
PROTECTED_POST = ["/api/digital-twin/simulate/", "/api/afie/evaluate/", "/api/ai/recommend/", "/api/batches/",
                  "/api/auth/change-password/", "/api/auth/logout/", "/api/batches/import-csv/"]


@pytest.mark.django_db
@pytest.mark.parametrize("url", PROTECTED_GET)
def test_unauthenticated_get_is_401(url):
    assert APIClient().get(url).status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize("url", PROTECTED_POST)
def test_unauthenticated_post_is_401(url):
    assert APIClient().post(url, {}, format="json").status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize("token", ["garbage", "a.b.c", "Bearer", "null", "' OR 1=1--", ""])
def test_malformed_bearer_rejected(token):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert c.get("/api/batches/").status_code == 401


@pytest.mark.django_db
def test_jwt_alg_none_rejected():
    u = _user("a@t.local", UserRole.ADMIN)
    good = _client(u)._credentials["HTTP_AUTHORIZATION"].split()[1]
    head, payload, _ = good.split(".")
    b64 = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    forged = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{payload}."
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {forged}")
    assert c.get("/api/batches/").status_code == 401


@pytest.mark.django_db
def test_jwt_signature_tamper_rejected():
    u = _user("b@t.local", UserRole.VIEWER)
    tok = _client(u)._credentials["HTTP_AUTHORIZATION"].split()[1]
    head, payload, sig = tok.split(".")
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {head}.{payload}.{sig[:-3]}AAA")
    assert c.get("/api/batches/").status_code == 401


@pytest.mark.django_db
def test_jwt_payload_role_escalation_rejected():
    u = _user("c@t.local", UserRole.VIEWER)
    tok = _client(u)._credentials["HTTP_AUTHORIZATION"].split()[1]
    head, payload, sig = tok.split(".")
    data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    data["user_id"] = 1
    forged = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {head}.{forged}.{sig}")
    assert c.get("/api/auth/users/").status_code == 401


@pytest.mark.django_db
def test_refresh_token_not_accepted_as_access():
    u = _user("d@t.local", UserRole.ADMIN)
    r = APIClient().post("/api/auth/login/", {"email": u.email, "password": PW}, format="json").json()
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r['refresh']}")
    assert c.get("/api/batches/").status_code == 401


@pytest.mark.django_db
def test_logout_blacklists_refresh_token():
    u = _user("e@t.local", UserRole.ADMIN)
    c = APIClient()
    r = c.post("/api/auth/login/", {"email": u.email, "password": PW}, format="json").json()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r['access']}")
    assert c.post("/api/auth/logout/", {"refresh": r["refresh"]}, format="json").status_code in (200, 205)
    assert APIClient().post("/api/auth/refresh/", {"refresh": r["refresh"]}, format="json").status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize("method,url", [("post", "/api/batches/"), ("patch", "/api/batches/{id}/"), ("delete", "/api/batches/{id}/"),
                                        ("post", "/api/batches/import-csv/"), ("post", "/api/batches/{id}/upload-photo/"),
                                        ("post", "/api/alerts/1/mark-read/")])
def test_viewer_cannot_write(batch, method, url):
    c = _client(_user("v@t.local", UserRole.VIEWER))
    r = getattr(c, method)(url.format(id=batch.id), {}, format="json")
    assert r.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("method,url", [("get", "/api/auth/users/"), ("post", "/api/auth/users/"), ("patch", "/api/auth/users/1/")])
@pytest.mark.parametrize("role", [UserRole.VIEWER, UserRole.OPERATOR])
def test_non_admin_cannot_manage_users(method, url, role):
    c = _client(_user(f"{role}@t.local", role))
    assert getattr(c, method)(url, {}, format="json").status_code == 403


@pytest.mark.django_db
def test_register_cannot_self_assign_admin():
    r = APIClient().post("/api/auth/register/", {"email": "x@t.local", "full_name": "X", "organization": "o", "password": PW,
                                                 "password_confirm": PW, "role": "admin", "is_staff": True, "is_superuser": True}, format="json")
    assert r.status_code == 201
    u = User.objects.get(email="x@t.local")
    assert u.role == UserRole.VIEWER and not u.is_staff and not u.is_superuser


@pytest.mark.django_db
def test_profile_patch_cannot_change_role():
    u = _user("p@t.local", UserRole.VIEWER)
    c = _client(u)
    c.patch("/api/auth/profile/", {"role": "admin", "email": "evil@t.local", "is_staff": True}, format="json")
    u.refresh_from_db()
    assert u.role == UserRole.VIEWER and u.email == "p@t.local" and not u.is_staff


@pytest.mark.django_db
def test_login_response_has_no_password_hash():
    u = _user("h@t.local", UserRole.ADMIN)
    body = APIClient().post("/api/auth/login/", {"email": u.email, "password": PW}, format="json").content.decode()
    assert "pbkdf2" not in body and "password" not in json.loads(body).get("user", {})


@pytest.mark.django_db
def test_user_enumeration_same_error_for_unknown_and_wrong_password():
    _user("known@t.local", UserRole.VIEWER)
    a = APIClient().post("/api/auth/login/", {"email": "known@t.local", "password": "wrong-password"}, format="json")
    b = APIClient().post("/api/auth/login/", {"email": "nobody@t.local", "password": "wrong-password"}, format="json")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


@pytest.mark.django_db
def test_login_rate_limited():
    codes = [APIClient().post("/api/auth/login/", {"email": "z@t.local", "password": "bad-password"}, format="json").status_code for _ in range(15)]
    assert 429 in codes


@pytest.mark.django_db
@pytest.mark.parametrize("term", ["' OR 1=1--", "\"; DROP TABLE batches;--", "%", "_", "\\", "<script>x</script>", "a" * 5000], ids=["sqli", "drop", "pct", "underscore", "backslash", "xss", "long5000"])
def test_search_injection_safe(batch, term):
    r = _client(_user("s@t.local", UserRole.VIEWER)).get("/api/batches/", {"search": term})
    assert r.status_code == 200 and Batch.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("ordering", ["password", "created_by__password", "id;--", "(select 1)"])
def test_ordering_allowlist(ordering):
    r = _client(_user("o@t.local", UserRole.VIEWER)).get("/api/batches/", {"ordering": ordering})
    assert r.status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [{"batch_code": "A" * 500}, {"volume_liters": -1}, {"target_ph": 99}, {"name": "<script>"}, {"status": "hacked"}], ids=["code500", "vol-neg", "ph99", "xss-name", "bad-status"])
def test_batch_validation_rejects_bad_input(payload):
    c = _client(_user("w@t.local", UserRole.OPERATOR))
    body = {"batch_code": "VAL-1", "name": "n", "organism": "o", **payload}
    r = c.post("/api/batches/", body, format="json")
    if payload.get("name") == "<script>":
        assert r.status_code == 201 and r.json()["name"] == "<script>"  # stored as inert text; JSON API never renders HTML
    else:
        assert r.status_code == 400


@pytest.mark.django_db
def test_unknown_batch_404_without_stack_trace():
    r = _client(_user("n@t.local", UserRole.VIEWER)).get("/api/batches/999999/")
    assert r.status_code == 404 and "Traceback" not in r.content.decode()


@pytest.mark.django_db
def test_security_headers_present():
    r = APIClient().get("/api/health/")
    assert r["X-Content-Type-Options"] == "nosniff" and r["X-Frame-Options"] == "DENY"


@pytest.mark.django_db
def test_cors_not_wildcard_for_foreign_origin():
    r = APIClient().get("/api/health/", HTTP_ORIGIN="https://evil.example")
    assert r.get("Access-Control-Allow-Origin") not in ("*", "https://evil.example")


@pytest.mark.django_db
@pytest.mark.parametrize("name,data", [("shell.php", b"<?php echo 1;"), ("a.jpg.php", b"\xff\xd8\xff"), ("x.exe", b"MZ"), ("p.png", b"not a png")], ids=["php", "double-ext", "exe", "fake-png"])
def test_photo_upload_rejects_dangerous_files(batch, name, data):
    from django.core.files.uploadedfile import SimpleUploadedFile
    c = _client(_user("u@t.local", UserRole.OPERATOR))
    r = c.post(f"/api/batches/{batch.id}/upload-photo/", {"photo": SimpleUploadedFile(name, data)}, format="multipart")
    assert r.status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize("name,data", [("evil.csv.exe", b"a,b"), ("x.txt", b"a,b"), ("big.csv", b"a" * (3 * 1024 * 1024))], ids=["double-ext", "txt", "over-2MB"])
def test_csv_upload_rejects_bad_files(name, data):
    from django.core.files.uploadedfile import SimpleUploadedFile
    c = _client(_user("cs@t.local", UserRole.OPERATOR))
    assert c.post("/api/batches/import-csv/", {"file": SimpleUploadedFile(name, data)}, format="multipart").status_code == 400
