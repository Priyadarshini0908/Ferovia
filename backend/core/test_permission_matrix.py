"""Every protected action against every account type: allowed exactly when the permission code is held, else 403."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus, Sample
from core.models import Designation, User, UserRole
from core.permission_codes import ALL_CODES, NO_DESIGNATION_CODES, PERMISSIONS, SEED_DESIGNATIONS
from core.testing import account, designation
from intelligence.models import Alert

pytestmark = pytest.mark.django_db

KINDS = ["admin", "engineer", "operator", "qc", "plain"]


def test_seeded_designations_match_the_specification():
    assert set(SEED_DESIGNATIONS["Process Operator"]) == {"batch.view", "batch.create", "reading.add", "alert.acknowledge", "simulator.run", "report.generate", "device.view"}
    assert set(SEED_DESIGNATIONS["QC Analyst"]) == {"batch.view", "sample.manage", "batch.complete", "alert.acknowledge", "simulator.run", "report.generate"}
    assert set(ALL_CODES) - set(SEED_DESIGNATIONS["Process Engineer"]) == {"batch.delete", "device.manage", "organism.manage", "user.manage"}
    assert len(ALL_CODES) == 16
    for name, codes in SEED_DESIGNATIONS.items():          # the data migration created exactly these
        assert set(Designation.objects.get(name=name).permissions) == set(codes)


def _user(kind):
    return User.objects.create_user(email=f"{kind}@matrix.test", password="MatrixPass!123", full_name=kind, **account(kind))


def _codes(kind):
    return {"admin": ALL_CODES, "engineer": SEED_DESIGNATIONS["Process Engineer"], "operator": SEED_DESIGNATIONS["Process Operator"],
            "qc": SEED_DESIGNATIONS["QC Analyst"], "plain": NO_DESIGNATION_CODES}[kind]


def _batch(status=BatchStatus.ACTIVE):
    return Batch.objects.create(batch_code=f"MX-{Batch.objects.count() + 1}", name="m", organism="Saccharomyces cerevisiae", status=status, volume_liters=5,
                                current_temperature=30, target_temperature=30, current_ph=5, target_ph=5, dissolved_oxygen=40)


def _sample(batch):
    return Sample.objects.create(batch=batch, time_h=1, biomass_g_l=1)


NEW = {"batch_code": "MX-NEW", "name": "n", "organism": "Saccharomyces cerevisiae", "volume_liters": 5}


def _csv(text):
    return {"file": SimpleUploadedFile("x.csv", text.encode(), content_type="text/csv")}


# action -> (needed code(s), request). Each gets fresh data, so the order does not matter.
def _url(name, *args):
    return reverse(name, args=args)


ACTIONS = {
    "view batches": ("batch.view", lambda c: c.get(_url("batch-list"))),
    "view dashboard": ("batch.view", lambda c: c.get(_url("dashboard-summary"))),
    "view alerts": ("batch.view", lambda c: c.get(_url("alert-list"))),
    "view samples": ("batch.view", lambda c: c.get(_url("batch-samples", _batch().id))),
    "view kpis": ("batch.view", lambda c: c.get(_url("batch-kpis", _batch().id))),
    "create batch": ("batch.create", lambda c: c.post(_url("batch-list"), NEW, format="json")),
    "edit setpoints": ("batch.edit_setpoints", lambda c: c.patch(_url("batch-detail", _batch().id), {"target_ph": 6.0}, format="json")),
    "pause batch": ("batch.edit_setpoints", lambda c: c.patch(_url("batch-detail", _batch().id), {"status": "paused"}, format="json")),
    "complete batch": ("batch.complete", lambda c: c.patch(_url("batch-detail", _batch().id), {"status": "completed"}, format="json")),
    "reopen batch": ("batch.reopen", lambda c: c.patch(_url("batch-detail", _batch(status=BatchStatus.COMPLETED).id), {"status": "active"}, format="json")),
    "delete batch": ("batch.delete", lambda c: c.delete(_url("batch-detail", _batch().id))),
    "add reading": ("reading.add", lambda c: c.post(_url("batch-readings", _batch().id), {"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 40}, format="json")),
    "import readings csv": ("reading.add", lambda c: c.post(_url("batch-readings-import", _batch().id), _csv("time_h,temperature_c,ph,do_pct\n2,30,5,40\n"), format="multipart")),
    "add sample": ("sample.manage", lambda c: c.post(_url("batch-samples", _batch().id), {"time_h": 2, "biomass_g_l": 1}, format="json")),
    "edit sample": ("sample.manage", lambda c: (lambda b: c.patch(_url("batch-sample-detail", b.id, _sample(b).id), {"biomass_g_l": 2}, format="json"))(_batch())),
    "delete sample": ("sample.manage", lambda c: (lambda b: c.delete(_url("batch-sample-detail", b.id, _sample(b).id)))(_batch())),
    "import samples csv": ("sample.manage", lambda c: c.post(_url("batch-samples-import", _batch().id), _csv("time_h,biomass_g_l\n3,1\n"), format="multipart")),
    "acknowledge alert": ("alert.acknowledge", lambda c: c.post(_url("alert-mark-read", Alert.objects.create(severity="warning", category="system", title="t", message="m").id))),
    "run simulator": ("simulator.run", lambda c: c.get(_url("digital-twin-v2-presets"))),
    "run afie": ("ai.recommend", lambda c: c.post(_url("afie-evaluate"), {"batch_id": _batch().id}, format="json")),
    "ai recommend": ("ai.recommend", lambda c: c.post(_url("ai-recommend"), {"batch_id": _batch().id}, format="json")),
    "download report": ("report.generate", lambda c: c.get(_url("batch-report", _batch().id))),
    "edit organisms": ("organism.manage", lambda c: c.post(_url("organism-list"), {}, format="json")),
    "list users": ("user.manage", lambda c: c.get(_url("admin-users-list"))),
    "list designations": ("user.manage", lambda c: c.get(_url("designations-list"))),
}


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("action", list(ACTIONS))
def test_permission_matrix(kind, action, settings):
    settings.ANTHROPIC_API_KEY = ""
    code, do = ACTIONS[action]
    client = APIClient()
    client.force_authenticate(_user(kind))
    status = do(client).status_code
    if code in _codes(kind):
        assert status < 400 or (status == 400 and action == "edit organisms"), (kind, action, status)
    else:
        assert status == 403, (kind, action, status)


def test_creating_an_already_completed_batch_also_needs_complete():
    c = APIClient(); c.force_authenticate(_user("operator"))
    assert c.post(reverse("batch-list"), {**NEW, "status": "completed"}, format="json").status_code == 403
    c.force_authenticate(_user("engineer"))
    assert c.post(reverse("batch-list"), {**NEW, "status": "completed"}, format="json").status_code == 201


def test_qc_may_complete_but_not_change_anything_else_in_the_same_request():
    b = _batch()
    c = APIClient(); c.force_authenticate(_user("qc"))
    assert c.patch(reverse("batch-detail", args=[b.id]), {"status": "completed", "target_ph": 6}, format="json").status_code == 403
    b.refresh_from_db()
    assert b.status == BatchStatus.ACTIVE and b.target_ph == 5


def test_admin_edits_a_designation_and_it_applies_at_once():
    admin, op = _user("admin"), _user("operator")
    b = _batch()
    a = APIClient(); a.force_authenticate(admin)
    o = APIClient(); o.force_authenticate(op)
    assert o.delete(reverse("batch-detail", args=[b.id])).status_code == 403
    d = designation("Process Operator")
    r = a.patch(reverse("designations-detail", args=[d.id]), {"permissions": d.permissions + ["batch.delete"]}, format="json")
    assert r.status_code == 200 and "batch.delete" in r.data["permissions"]
    o.force_authenticate(User.objects.get(pk=op.pk))
    assert o.delete(reverse("batch-detail", args=[b.id])).status_code == 204
    assert a.patch(reverse("designations-detail", args=[d.id]), {"permissions": ["nonsense"]}, format="json").status_code == 400


def test_add_rename_and_delete_designation():
    a = APIClient(); a.force_authenticate(_user("admin"))
    r = a.post(reverse("designations-list"), {"name": "Lab Intern", "permissions": ["batch.view"]}, format="json")
    assert r.status_code == 201
    url = reverse("designations-detail", args=[r.data["id"]])
    assert a.patch(url, {"name": "Trainee"}, format="json").data["name"] == "Trainee"
    assert a.post(reverse("designations-list"), {"name": "trainee"}, format="json").status_code == 400     # duplicate
    u = User.objects.create_user(email="t@matrix.test", password="MatrixPass!123", role=UserRole.EMPLOYEE, designation_id=r.data["id"])
    assert a.delete(url).status_code == 400      # still assigned
    u.delete()
    assert a.delete(url).status_code == 204
    assert [p["code"] for p in a.get(reverse("permission-list")).data["results"]] == ALL_CODES
    assert all(PERMISSIONS.values())


def test_user_manage_given_to_an_employee_cannot_be_used_to_escalate():
    d = Designation.objects.create(name="HR", permissions=["batch.view", "user.manage"])
    hr = User.objects.create_user(email="hr@matrix.test", password="MatrixPass!123", role=UserRole.EMPLOYEE, designation=d)
    admin, other = _user("admin"), _user("qc")
    c = APIClient(); c.force_authenticate(hr)
    detail = lambda u: reverse("admin-users-detail", args=[u.id])
    assert c.get(reverse("admin-users-list")).status_code == 200
    assert c.patch(detail(hr), {"role": "admin"}, format="json").status_code == 403
    assert c.patch(detail(hr), {"designation_id": designation("Process Engineer").id}, format="json").status_code == 403
    assert c.patch(detail(other), {"role": "admin"}, format="json").status_code == 403
    assert c.patch(detail(admin), {"is_active": False}, format="json").status_code == 403
    assert c.delete(detail(admin)).status_code == 403
    assert c.patch(reverse("designations-detail", args=[d.id]), {"permissions": ALL_CODES}, format="json").status_code == 403
    assert c.post(reverse("designations-list"), {"name": "Root", "permissions": ALL_CODES}, format="json").status_code == 403
    assert c.patch(detail(other), {"designation_id": designation("Process Operator").id}, format="json").status_code == 403   # more than HR has
    weaker = User.objects.create_user(email="weaker@matrix.test", password="MatrixPass!123", full_name="W")
    assert c.patch(detail(weaker), {"phone": "1"}, format="json").status_code == 200


def test_employee_with_no_designation_can_only_view_batches(settings):
    """An employee account without a designation: reading works, every other action is 403."""
    settings.ANTHROPIC_API_KEY = ""
    c = APIClient()
    fresh = User.objects.create_user(email="fresh@matrix.test", password="MatrixPass!123", full_name="F")
    assert fresh.permission_codes == ["batch.view"] and fresh.designation_name == ""
    c.force_authenticate(fresh)
    for action, (code, do) in ACTIONS.items():
        status = do(c).status_code
        assert status == (200 if code == "batch.view" else 403), (action, code, status)
