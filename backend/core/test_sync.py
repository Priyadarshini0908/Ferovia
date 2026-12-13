"""Live-sync contract tests: every change a client can make must change /api/sync/'s token, so the other
client (phone <-> web) notices within one poll and refetches. Also covers ETag/304 and `since`."""
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from batches.models import Batch
from core.models import User, UserRole
from core.testing import account
from intelligence.models import Alert

PW = "StrongPassword!123"
BATCH = {
    "batch_code": "SYNC-1", "name": "Sync batch", "organism": "Saccharomyces cerevisiae", "status": "planned",
    "volume_liters": 10, "target_temperature": 30, "current_temperature": 30, "target_ph": 5.5, "current_ph": 5.5,
    "dissolved_oxygen": 45, "substrate_concentration": 20, "biomass_concentration": 1, "product_yield": 0, "notes": "",
}


@pytest.fixture(autouse=True)
def _clear():
    cache.clear()
    yield
    cache.clear()


def _client(email, role):
    user = User.objects.create_user(email=email, password=PW, full_name=email, **account(role))
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": email, "password": PW}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    return c, user


@pytest.fixture
def admin(db):
    return _client("admin@sync.test", "admin")


@pytest.fixture
def operator(db):
    return _client("op@sync.test", "engineer")


def token(c):
    r = c.get("/api/sync/")
    assert r.status_code == 200, r.content
    return r.json()["token"]


def test_requires_authentication(db):
    assert APIClient().get("/api/sync/").status_code == 401


def test_shape_and_etag(admin):
    c, _ = admin
    r = c.get("/api/sync/")
    body = r.json()
    assert set(body["resources"]) >= {"batches", "alerts", "profile", "users"}
    assert r["ETag"] == f'"{body["token"]}"'
    assert body["resources"]["batches"]["count"] == 0


def test_viewer_does_not_see_users_resource(db):
    c, _ = _client("v@sync.test", "plain")
    assert "users" not in c.get("/api/sync/").json()["resources"]


def test_token_stable_when_nothing_changes(admin):
    c, _ = admin
    assert token(c) == token(c)


def test_if_none_match_returns_304_then_200_after_change(admin):
    c, _ = admin
    etag = c.get("/api/sync/")["ETag"]
    r = c.get("/api/sync/", HTTP_IF_NONE_MATCH=etag)
    assert r.status_code == 304 and not r.content
    c.post("/api/batches/", BATCH, format="json")
    r2 = c.get("/api/sync/", HTTP_IF_NONE_MATCH=etag)
    assert r2.status_code == 200 and r2["ETag"] != etag


def test_batch_create_edit_delete_each_change_token_and_other_client_sees_it(admin, operator):
    phone, _ = operator   # writer (Android)
    web, _ = admin        # reader (web), polling
    t0 = token(web)
    created = phone.post("/api/batches/", BATCH, format="json")
    assert created.status_code == 201
    bid = created.json()["id"]
    t1 = token(web)
    assert t1 != t0
    assert [b["batch_code"] for b in web.get("/api/batches/").json()["results"]] == ["SYNC-1"]   # visible to the other client

    assert phone.patch(f"/api/batches/{bid}/", {"name": "Renamed"}, format="json").status_code == 200
    t2 = token(web)
    assert t2 != t1
    assert web.get(f"/api/batches/{bid}/").json()["name"] == "Renamed"

    assert web.delete(f"/api/batches/{bid}/").status_code == 204   # only an Admin may delete
    t3 = token(web)
    assert t3 != t2
    assert web.get("/api/batches/").json()["count"] == 0
    assert web.get("/api/sync/").json()["resources"]["batches"]["count"] == 0


def test_alert_mark_read_changes_token_and_unread(admin, operator):
    phone, _ = operator
    web, _ = admin
    Alert.objects.create(severity="warning", category="system", title="t", message="m")
    t0 = token(web)
    assert web.get("/api/sync/").json()["resources"]["alerts"]["unread"] == 1
    alert_id = Alert.objects.first().id
    assert phone.post(f"/api/alerts/{alert_id}/mark-read/").status_code == 200
    assert token(web) != t0
    assert web.get("/api/sync/").json()["resources"]["alerts"]["unread"] == 0
    assert web.get("/api/alerts/unread-count/").json()["unread_count"] == 0


def test_new_alert_changes_token(admin):
    c, _ = admin
    t0 = token(c)
    Alert.objects.create(severity="critical", category="system", title="new", message="m")
    assert token(c) != t0


def test_profile_edit_changes_own_token(operator):
    c, _ = operator
    t0 = token(c)
    r = c.patch("/api/auth/profile/", {"full_name": "New Name", "organization": "Lab", "bio": "hi"}, format="json")
    assert r.status_code == 200, r.content
    assert token(c) != t0
    assert c.get("/api/auth/profile/").json()["full_name"] == "New Name"


def test_role_change_by_admin_changes_users_token_and_target_profile(admin, operator):
    web, _ = admin
    phone, op_user = operator
    t_admin = token(web)
    t_op = token(phone)
    r = web.patch(f"/api/auth/users/{op_user.id}/", {"role": "employee", "designation_id": None}, format="json")
    assert r.status_code == 200, r.content
    assert token(web) != t_admin       # admin's users list changed
    assert token(phone) != t_op        # the affected user's own profile/role changed


def test_since_flags_and_validation(admin):
    c, _ = admin
    c.post("/api/batches/", BATCH, format="json")
    old = "2000-01-01T00:00:00+00:00"
    flags = c.get("/api/sync/", {"since": old}).json()["changed"]
    assert flags["batches"] is True
    future = "2999-01-01T00:00:00+00:00"
    assert c.get("/api/sync/", {"since": future}).json()["changed"]["batches"] is False
    assert c.get("/api/sync/", {"since": "not-a-date"}).status_code == 400


def test_dashboard_reflects_batch_created_by_other_client(admin, operator):
    phone, _ = operator
    web, _ = admin
    before = web.get("/api/dashboard/summary/").json()["total_batches"]
    phone.post("/api/batches/", BATCH, format="json")
    assert web.get("/api/dashboard/summary/").json()["total_batches"] == before + 1
    assert Batch.objects.filter(batch_code="SYNC-1").count() == 1


def test_profile_blank_full_name_rejected(operator):
    c, _ = operator
    r = c.patch("/api/auth/profile/", {"full_name": "   ", "organization": "x", "bio": ""}, format="json")
    assert r.status_code == 400
    assert "full_name" in r.json()


def test_sync_accepts_weak_etag_from_proxy(admin):
    api_client, _ = admin
    etag = api_client.get("/api/sync/")["ETag"]
    assert api_client.get("/api/sync/", HTTP_IF_NONE_MATCH="W/" + etag).status_code == 304
    assert api_client.get("/api/sync/", HTTP_IF_NONE_MATCH='"other", W/' + etag).status_code == 304
    assert api_client.get("/api/sync/", HTTP_IF_NONE_MATCH='"other"').status_code == 200
