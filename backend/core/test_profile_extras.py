"""Training / certifications, digital signature, activity log and profile stats: who may do what, and that nothing else changed."""

import base64
import struct
import zlib
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus, Sample
from core.models import ActivityLog, Certification, User, UserSignature
from core.testing import account

pytestmark = pytest.mark.django_db

PW = "ProfilePass!123"


def _png(w=120, h=40) -> bytes:
    """A real, valid PNG (transparent), built by hand so the tests need no imaging library."""
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x00\x00\x00\x00" * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _data_url(raw: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(raw).decode()


def _user(kind, name=None):
    return User.objects.create_user(email=f"{name or kind}@extras.test", password=PW, full_name=name or kind, **account(kind))


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def _batch(user=None):
    return Batch.objects.create(batch_code=f"EX-{Batch.objects.count() + 1}", name="x", organism="Saccharomyces cerevisiae", status=BatchStatus.ACTIVE,
                                volume_liters=5, current_temperature=30, target_temperature=30, current_ph=5, target_ph=5, dissolved_oxygen=40, created_by=user)


# ------------------------------------------------------------------ certifications
def test_an_employee_sees_only_their_own_certifications_and_cannot_add_any():
    me, other = _user("operator"), _user("qc")
    Certification.objects.create(user=me, name="Aseptic technique", valid_until=timezone.localdate() + timedelta(days=200))
    Certification.objects.create(user=other, name="Other's course")
    c = _client(me)
    r = c.get(reverse("certification-list"))
    assert r.status_code == 200 and [x["name"] for x in r.data["results"]] == ["Aseptic technique"]
    assert c.get(reverse("certification-list"), {"user": other.id}).status_code == 403
    assert c.post(reverse("certification-list"), {"user": me.id, "name": "Self-issued"}, format="json").status_code == 403
    assert Certification.objects.filter(name="Self-issued").count() == 0


def test_an_admin_manages_certifications_of_any_employee():
    admin, emp = _user("admin"), _user("operator")
    c = _client(admin)
    r = c.post(reverse("certification-list"), {"user": emp.id, "name": "GMP basics", "kind": "training", "issuer": "QC", "issued_on": "2026-01-10",
                                              "valid_until": "2027-01-10"}, format="json")
    assert r.status_code == 201 and r.data["kind"] == "training"
    cert_id = r.data["id"]
    assert [x["name"] for x in c.get(reverse("certification-list"), {"user": emp.id}).data["results"]] == ["GMP basics"]
    assert c.patch(reverse("certification-detail", args=[cert_id]), {"valid_until": "2028-01-10"}, format="json").status_code == 200
    # the employee cannot edit or delete it
    ec = _client(emp)
    assert ec.patch(reverse("certification-detail", args=[cert_id]), {"name": "x"}, format="json").status_code == 403
    assert ec.delete(reverse("certification-detail", args=[cert_id])).status_code == 403
    assert c.delete(reverse("certification-detail", args=[cert_id])).status_code == 204


def test_certification_validity_states():
    emp = _user("operator")
    today = timezone.localdate()
    Certification.objects.create(user=emp, name="expired", valid_until=today - timedelta(days=1))
    Certification.objects.create(user=emp, name="soon", valid_until=today + timedelta(days=10))
    Certification.objects.create(user=emp, name="fine", valid_until=today + timedelta(days=100))
    Certification.objects.create(user=emp, name="forever")
    rows = {x["name"]: x for x in _client(emp).get(reverse("certification-list")).data["results"]}
    assert rows["expired"]["expired"] is True and rows["expired"]["state"] == "expired" and rows["expired"]["days_left"] == -1
    assert rows["soon"]["state"] == "expiring" and rows["fine"]["state"] == "valid"
    assert rows["forever"]["state"] == "no_expiry" and rows["forever"]["days_left"] is None and rows["forever"]["expired"] is False


def test_certification_rejects_a_valid_until_before_the_issue_date_and_a_missing_employee():
    admin, emp = _user("admin"), _user("operator")
    c = _client(admin)
    bad = c.post(reverse("certification-list"), {"user": emp.id, "name": "x", "issued_on": "2026-05-01", "valid_until": "2026-04-01"}, format="json")
    assert bad.status_code == 400 and "valid_until" in bad.data
    assert c.post(reverse("certification-list"), {"name": "x"}, format="json").status_code == 400


# ------------------------------------------------------------------ signature
def test_signature_save_read_replace_and_delete_belong_to_the_owner():
    me, other = _user("qc"), _user("operator")
    c = _client(me)
    assert c.get(reverse("signature")).data == {"has_signature": False, "image": None, "updated_at": None}
    r = c.put(reverse("signature"), {"image": _data_url(_png())}, format="json")
    assert r.status_code == 200 and r.data["has_signature"] is True and r.data["image"].startswith("data:image/png;base64,")
    assert c.get(reverse("signature")).data["has_signature"] is True
    assert _client(other).get(reverse("signature")).data["has_signature"] is False   # not shared through this endpoint
    # plain base64 works too, and replaces the earlier one
    assert c.put(reverse("signature"), {"image": base64.b64encode(_png(200, 60)).decode()}, format="json").status_code == 200
    assert UserSignature.objects.filter(user=me).count() == 1
    assert c.delete(reverse("signature")).status_code == 204
    assert c.get(reverse("signature")).data["has_signature"] is False


@pytest.mark.parametrize("payload,why", [
    ({}, "missing"),
    ({"image": "not base64 !!!"}, "bad base64"),
    ({"image": base64.b64encode(b"GIF89a" + b"0" * 100).decode()}, "not a PNG"),
    ({"image": base64.b64encode(_png(5000, 10)).decode()}, "too wide"),
    ({"image": base64.b64encode(_png(120, 40) + b"0" * 300_000).decode()}, "too big"),
])
def test_signature_rejects_anything_that_is_not_a_small_png(payload, why):
    r = _client(_user("qc")).put(reverse("signature"), payload, format="json")
    assert r.status_code == 400, why
    assert UserSignature.objects.count() == 0


def test_signature_requires_login():
    assert APIClient().get(reverse("signature")).status_code == 401
    assert APIClient().put(reverse("signature"), {"image": _data_url(_png())}, format="json").status_code == 401


def test_the_verifier_signature_is_available_through_the_verified_sample_only():
    qc, viewer = _user("qc"), _user("plain")
    b = _batch()
    s = Sample.objects.create(batch=b, time_h=1, biomass_g_l=1)
    url = reverse("batch-sample-signature", args=[b.id, s.id])
    assert _client(viewer).get(url).data == {"verified": False, "signed_by": "", "image": None}
    _client(qc).put(reverse("signature"), {"image": _data_url(_png())}, format="json")
    assert _client(qc).post(reverse("batch-sample-verify", args=[b.id, s.id])).status_code == 200
    r = _client(viewer).get(url)   # a view-only account can see who signed
    assert r.data["verified"] is True and r.data["signed_by"] and r.data["image"].startswith("data:image/png;base64,")
    assert APIClient().get(url).status_code == 401


def test_the_pdf_report_still_builds_with_and_without_a_signature():
    qc, admin = _user("qc"), _user("admin")
    b = _batch()
    s = Sample.objects.create(batch=b, time_h=1, biomass_g_l=1, substrate_g_l=5, product_g_l=1)
    _client(qc).post(reverse("batch-sample-verify", args=[b.id, s.id]))
    plain = _client(admin).get(reverse("batch-report", args=[b.id]))
    assert plain.status_code == 200 and plain.content.startswith(b"%PDF")
    _client(qc).put(reverse("signature"), {"image": _data_url(_png())}, format="json")
    signed = _client(admin).get(reverse("batch-report", args=[b.id]))
    assert signed.status_code == 200 and signed.content.startswith(b"%PDF")
    assert len(signed.content) > len(plain.content)   # the drawing is in the file


# ------------------------------------------------------------------ activity log and stats
def test_actions_are_logged_for_the_user_who_did_them_and_only_on_success():
    op, other = _user("allround", "worker"), _user("operator")
    b = _batch(op)
    c = _client(op)
    assert c.post(reverse("batch-readings", args=[b.id]), {"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 40}, format="json").status_code == 201
    assert c.post(reverse("batch-readings", args=[b.id]), {"time_h": "x"}, format="json").status_code == 400   # failed: not logged
    assert c.post(reverse("batch-samples", args=[b.id]), {"time_h": 2, "biomass_g_l": 1}, format="json").status_code == 201
    rows = list(ActivityLog.objects.filter(user=op).order_by("id").values_list("action", "text"))
    assert rows == [("reading_added", f"Added a reading to {b.batch_code}"), ("sample_added", f"Added a sample to {b.batch_code}")]
    assert ActivityLog.objects.filter(user=other).count() == 0


def test_reads_are_not_logged_except_the_report():
    admin = _user("admin")
    b = _batch()
    c = _client(admin)
    c.get(reverse("batch-list"))
    c.get(reverse("dashboard-summary"))
    assert ActivityLog.objects.count() == 0
    assert c.get(reverse("batch-report", args=[b.id])).status_code == 200
    assert list(ActivityLog.objects.values_list("action", flat=True)) == ["report_generated"]


def test_a_logging_failure_never_breaks_the_request(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("db down")
    monkeypatch.setattr(ActivityLog.objects, "create", boom)
    admin = _user("admin")
    assert _client(admin).post(reverse("batch-list"), {"batch_code": "LOGX", "name": "n", "organism": "Saccharomyces cerevisiae", "volume_liters": 5}, format="json").status_code == 201


def test_activity_endpoint_is_private_to_the_owner_and_to_admins():
    me, other, admin = _user("operator"), _user("qc"), _user("admin")
    for i in range(3):
        ActivityLog.objects.create(user=me, action="x", text=f"did {i}")
    ActivityLog.objects.create(user=other, action="x", text="secret")
    r = _client(me).get(reverse("activity"), {"limit": 2})
    assert [x["text"] for x in r.data["results"]] == ["did 2", "did 1"]   # newest first, limited
    assert _client(me).get(reverse("activity"), {"user": other.id}).status_code == 403
    assert [x["text"] for x in _client(admin).get(reverse("activity"), {"user": other.id}).data["results"]] == ["secret"]
    assert _client(me).get(reverse("activity"), {"limit": "abc"}).status_code == 400
    assert APIClient().get(reverse("activity")).status_code == 401


def test_logging_works_with_a_real_jwt_login():
    admin = _user("admin")
    c = APIClient()
    tokens = c.post(reverse("auth-login"), {"email": admin.email, "password": PW}, format="json").data
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert c.post(reverse("batch-list"), {"batch_code": "JWT-1", "name": "n", "organism": "Saccharomyces cerevisiae", "volume_liters": 5}, format="json").status_code == 201
    assert ActivityLog.objects.filter(user=admin, action="batch_created").count() == 1


def test_stats_count_real_records_and_logged_actions():
    qc, other = _user("qc"), _user("operator")
    mine = _batch(qc)
    _batch(other)
    s1, s2 = (Sample.objects.create(batch=mine, time_h=t, biomass_g_l=1) for t in (1, 2))
    c = _client(qc)
    c.post(reverse("batch-sample-verify", args=[mine.id, s1.id]))
    c.post(reverse("batch-sample-verify", args=[mine.id, s2.id]))
    st = c.get(reverse("profile-stats")).data
    assert st["batches"] == 1 and st["samples_verified"] == 2 and st["since"] is not None
    assert st["alerts_handled"] == 0 and st["reports"] == 0
    assert c.get(reverse("profile-stats"), {"user": other.id}).status_code == 403
    assert _client(other).get(reverse("profile-stats")).data["samples_verified"] == 0


def test_the_existing_permission_codes_are_unchanged_by_the_new_endpoints():
    """A designation with only batch.view still gets exactly that: the new endpoints add no permission code."""
    from core.permission_codes import ALL_CODES

    assert len(ALL_CODES) == len(set(ALL_CODES))
    plain = _user("plain")
    assert plain.permission_codes == ["batch.view"]
    assert _client(plain).get(reverse("auth-profile")).data["permissions"] == ["batch.view"]


# ---- test data never shows up in what a person sees about themselves (core/test_data.py) ----

def _log(user, action, text):
    return ActivityLog.objects.create(user=user, action=action, text=text)


@pytest.mark.django_db
def test_recent_activity_and_counters_leave_out_test_and_reference_batches():
    u = _user("operator")
    for code in ("FERM-2026-001", "SELTEST-gw3-25edba57", "SEL-RBAC-ab12cd34", "GOLD-SCE-A"):
        Batch.objects.create(batch_code=code, name="n", organism="Yeast", created_by=u, is_golden=code.startswith("GOLD"))
    _log(u, "sample_added", "Added a sample to FERM-2026-001")
    _log(u, "sample_added", "Added a sample to SELTEST-gw3-25edba57")
    _log(u, "downstream_recorded", "Recorded a downstream step for SELTEST-gw3-3eaf15f4")
    _log(u, "report_generated", "Generated the report of SEL-RBAC-ab12cd34")
    _log(u, "batch_updated", "Updated batch FERM-2026-001")
    c = _client(u)
    texts = [r["text"] for r in c.get("/api/auth/activity/?limit=50").json()["results"]]
    assert texts == ["Updated batch FERM-2026-001", "Added a sample to FERM-2026-001"]
    st = c.get("/api/auth/stats/").json()
    assert (st["batches"], st["samples"], st["reports"]) == (1, 1, 0)
    assert c.get("/api/auth/profile/").json()["batches_created"] == 1            # the profile's own counter agrees with the card


@pytest.mark.django_db
def test_actions_on_test_batches_are_not_logged_even_when_the_batch_is_deleted():
    admin = _user("admin")
    c = _client(admin)
    body = {"batch_code": "SELTEST-gw0-aaaa1111", "name": "t", "organism": "Saccharomyces cerevisiae", "volume_liters": 10}
    r = c.post("/api/batches/", body, format="json"); assert r.status_code == 201
    bid = r.json()["id"]
    assert c.patch(f"/api/batches/{bid}/", {"name": "t2"}, format="json").status_code == 200
    assert c.delete(f"/api/batches/{bid}/").status_code == 204
    assert ActivityLog.objects.filter(user=admin).count() == 0                   # not created, updated or deleted lines
    r = c.post("/api/batches/", {**body, "batch_code": "REAL-1"}, format="json"); assert r.status_code == 201
    assert list(ActivityLog.objects.filter(user=admin).values_list("action", flat=True)) == ["batch_created"]


@pytest.mark.django_db
def test_seed_removes_old_log_lines_about_test_batches_and_keeps_the_rest(monkeypatch):
    for k in ("SEED_ADMIN_PASSWORD", "SEED_OPERATOR_PASSWORD", "SEED_VIEWER_PASSWORD"):
        monkeypatch.setenv(k, "Scratch-Pw-1!")
    from io import StringIO

    from django.core.management import call_command

    call_command("seed_demo", stdout=StringIO())
    op = User.objects.get(email="operator@ferovia.local")
    _log(op, "batch_updated", "Updated batch SELTEST-gw3-25edba57")
    _log(op, "downstream_recorded", "Recorded a downstream step for SELTEST-gw3-3eaf15f4")
    _log(op, "reading_added", "Added a reading to FERM-2026-001")
    call_command("seed_demo", stdout=StringIO())
    assert list(ActivityLog.objects.filter(user=op).values_list("text", flat=True)) == ["Added a reading to FERM-2026-001"]
    # the seeded reference runs (created by the operator account) are not "batches created" by the operator: six demo batches, not twenty
    assert Batch.objects.filter(created_by=op).count() == 20
    assert _client(op).get("/api/auth/stats/").json()["batches"] == 6
    assert _client(op).get("/api/auth/profile/").json()["batches_created"] == 6

