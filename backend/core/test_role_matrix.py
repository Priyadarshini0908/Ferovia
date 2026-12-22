"""Segregation of duties: the Engineer plans, the Operator runs, QC checks. Every cell enforced by the API."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus, Organism, Reading, Sample

from .models import Designation, User
from .permission_codes import ADMIN_CODES, ALL_CODES, SEED_DESIGNATIONS
from .testing import account, record_upstream

MATRIX = {
    "Process Engineer": {"batch.view", "batch.create", "batch.edit_setpoints", "batch.complete", "simulator.run", "ai.recommend",
                         "report.generate", "device.view", "alert.thresholds"},
    "Process Operator": {"batch.view", "batch.operate", "reading.add", "alert.acknowledge", "device.view",
                         "upstream.record", "downstream.record"},
    "QC Analyst": {"batch.view", "sample.manage", "qc.verify", "sample.reject", "product_qc.enter", "batch.release", "report.generate"},
}


def _client(kind):
    user = User.objects.filter(email=f"{kind}@matrix2.test").first() or User.objects.create_user(
        email=f"{kind}@matrix2.test", password="Existing#Pass123", full_name=kind, **account(kind))
    c = APIClient()
    c.force_authenticate(user)
    return c


def _batch(status=BatchStatus.PLANNED, code="RM-1"):
    return Batch.objects.create(batch_code=code, name="m", organism="Saccharomyces cerevisiae", status=status, volume_liters=5)


def _detail(batch):
    return reverse("batch-detail", args=[batch.id])


def _new(**extra):
    return {"batch_code": "RM-NEW", "name": "n", "organism": "x", "volume_liters": 1, **extra}


def test_the_matrix():
    assert {k: set(v) for k, v in SEED_DESIGNATIONS.items()} == MATRIX
    admin_only = set(ALL_CODES) - set().union(*MATRIX.values())
    assert admin_only == {"batch.reopen", "batch.delete", "sample.delete", "device.manage", "organism.manage", "user.manage"}


@pytest.mark.django_db
@pytest.mark.parametrize("kind,allowed", [("operator", True), ("admin", True), ("engineer", False), ("qc", False), ("plain", False)])
@pytest.mark.parametrize("target", ["active", "paused", "aborted"])
def test_start_pause_abort(kind, allowed, target):
    batch = _batch(BatchStatus.ACTIVE if target != "active" else BatchStatus.PLANNED)
    if target == "active":
        record_upstream(batch)       # starting needs the upstream records; who may start is what this test checks
    r = _client(kind).patch(_detail(batch), {"status": target}, format="json")
    assert r.status_code == (200 if allowed else 403)
    batch.refresh_from_db()
    assert (batch.status == target) is allowed


@pytest.mark.django_db
def test_operator_cannot_plan_complete_or_reopen():
    op = _client("operator")
    batch = _batch(BatchStatus.ACTIVE)
    for body in ({"target_ph": 6.1}, {"notes": "x"}, {"status": "completed"}, {"status": "paused", "target_temperature": 31}):
        assert op.patch(_detail(batch), body, format="json").status_code == 403, body
    batch.refresh_from_db()
    assert batch.status == BatchStatus.ACTIVE                       # nothing was half-applied
    assert op.post(reverse("batch-list"), _new(), format="json").status_code == 403
    done = _batch(BatchStatus.COMPLETED, "RM-2")
    assert op.patch(_detail(done), {"status": "active"}, format="json").status_code == 403


@pytest.mark.django_db
def test_engineer_plans_and_completes_but_does_not_run_or_record():
    eng = _client("engineer")
    assert eng.post(reverse("batch-list"), _new(), format="json").status_code == 201
    for status in ("active", "paused", "aborted"):
        assert eng.post(reverse("batch-list"), _new(batch_code="RM-" + status, status=status), format="json").status_code == 403
    batch = _batch(BatchStatus.ACTIVE)
    assert eng.patch(_detail(batch), {"target_ph": 6.1, "notes": "x"}, format="json").status_code == 200
    for body in ({"current_ph": 4.0}, {"current_temperature": 40}, {"dissolved_oxygen": 5}, {"substrate_concentration": 3}, {"biomass_concentration": 9}):
        assert eng.patch(_detail(batch), body, format="json").status_code == 403, body
    assert eng.post(reverse("batch-readings", args=[batch.id]), {"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 40}, format="json").status_code == 403
    assert eng.post(reverse("batch-samples", args=[batch.id]), {"time_h": 1, "biomass_g_l": 1}, format="json").status_code == 403
    assert eng.patch(_detail(batch), {"status": "completed"}, format="json").status_code == 200
    assert eng.patch(_detail(batch), {"status": "active"}, format="json").status_code == 403   # reopen: Admin only
    assert eng.delete(_detail(batch)).status_code == 403
    assert _client("admin").patch(_detail(batch), {"status": "active", "reason": "reopened for a test"}, format="json").status_code == 200


@pytest.mark.django_db
def test_operator_records_readings_manually_and_from_csv():
    batch = _batch(BatchStatus.ACTIVE)
    op = _client("operator")
    assert op.post(reverse("batch-readings", args=[batch.id]), {"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 40}, format="json").status_code == 201
    csv = SimpleUploadedFile("r.csv", b"time_h,temperature_c,ph,do_pct\n2,30,5,41\n", content_type="text/csv")
    assert op.post(reverse("batch-readings-import", args=[batch.id]), {"file": csv}, format="multipart").status_code == 201
    assert Reading.objects.filter(batch=batch).count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize("kind,records", [("engineer", 0), ("admin", 1)])
def test_batch_csv_import_records_measurements_only_for_those_allowed(kind, records):
    body = (b"batch_code,name,organism,status,volume_liters,target_temperature,current_temperature,target_ph,current_ph,"
            b"dissolved_oxygen,substrate_concentration,biomass_concentration,product_yield\nRM-CSV,n,x,completed,5,30,30,5,5,40,20,1,3\n")
    r = _client(kind).post(reverse("batch-import-csv"), {"file": SimpleUploadedFile("b.csv", body, content_type="text/csv")}, format="multipart")
    assert r.status_code == 201, r.data
    batch = Batch.objects.get(batch_code="RM-CSV")
    assert Reading.objects.filter(batch=batch).count() == records and Sample.objects.filter(batch=batch).count() == records
    assert batch.product_yield == (3 if records else 0)


@pytest.mark.django_db
def test_engineer_edits_alert_limits_only():
    preset = Organism.objects.first() or Organism.objects.create(name="T", t_min=10, t_opt=30, t_max=40, ph_min=4, ph_opt=5, ph_max=6,
                                                                 mu_max=0.4, ks=0.5, yxs=0.5, gdcw_per_od=0.4)
    url = reverse("organism-detail", args=[preset.id])
    eng = _client("engineer")
    assert eng.patch(url, {"do_min": 33.0, "t_max": preset.t_max + 1}, format="json").status_code == 200
    for body in ({"mu_max": 9.0}, {"name": "renamed"}, {"do_min": 20.0, "ks": 9.0}):
        assert eng.patch(url, body, format="json").status_code == 403, body
    assert eng.delete(url).status_code == 403 and eng.post(reverse("organism-list"), {}, format="json").status_code == 403
    for kind in ("operator", "qc", "plain"):
        assert _client(kind).patch(url, {"do_min": 25.0}, format="json").status_code == 403, kind
    preset.refresh_from_db()
    assert preset.do_min == 33.0


@pytest.mark.django_db
def test_every_deploy_restores_the_standard_roles_but_not_custom_ones(monkeypatch):
    for var in ("SEED_ADMIN_PASSWORD", "SEED_OPERATOR_PASSWORD", "SEED_VIEWER_PASSWORD"):
        monkeypatch.setenv(var, "Seed#Password123")
    call_command("seed_demo", verbosity=0)
    Designation.objects.filter(name__in=MATRIX).update(permissions=["batch.view", "batch.delete"])
    Designation.objects.create(name="Custom", permissions=["batch.view", "batch.delete"])
    call_command("seed_demo", verbosity=0)
    for name, codes in MATRIX.items():
        assert set(Designation.objects.get(name=name).permissions) == codes, name
    assert Designation.objects.get(name="Custom").permissions == ["batch.view", "batch.delete"]


@pytest.mark.django_db(transaction=True)
def test_migration_updates_existing_standard_roles_only():
    MigrationExecutor(connection).migrate([("core", "0007_account_admin")])
    apps = MigrationExecutor(connection).loader.project_state([("core", "0007_account_admin")]).apps
    old = apps.get_model("core", "Designation")
    for name in [*MATRIX, "Custom"]:
        old.objects.update_or_create(name=name, defaults={"permissions": ["batch.view", "batch.delete"]})
    lifecycle_codes = {"upstream.record", "downstream.record", "sample.reject", "product_qc.enter", "batch.release"}   # added by 0010
    MigrationExecutor(connection).migrate([("core", "0008_role_matrix")])
    for name, codes in MATRIX.items():
        assert set(Designation.objects.get(name=name).permissions) == codes - lifecycle_codes, name
    assert Designation.objects.get(name="Custom").permissions == ["batch.view", "batch.delete"]
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
    # 0010 adds the lifecycle codes to the standard roles only (nothing removed, the custom role untouched)
    for name, codes in MATRIX.items():
        assert set(Designation.objects.get(name=name).permissions) == codes, name
    assert Designation.objects.get(name="Custom").permissions == ["batch.view", "batch.delete"]


@pytest.mark.django_db
def test_admin_does_not_hold_qc_verify_but_can_assign_the_qc_designation():
    """Stricter segregation of duties: only a QC Analyst verifies samples; the Admin manages who is one."""
    qc_duties = {"qc.verify", "sample.reject", "product_qc.enter", "batch.release"}   # only QC verifies, rejects, enters product QC and releases
    assert qc_duties <= set(ALL_CODES) and not qc_duties & set(ADMIN_CODES) and set(ADMIN_CODES) == set(ALL_CODES) - qc_duties
    admin = _client("admin")
    batch = _batch(BatchStatus.ACTIVE, "RM-QC")
    sample = Sample.objects.create(batch=batch, time_h=1.0, biomass_g_l=2.0, substrate_g_l=10.0)
    verify = reverse("batch-sample-verify", args=[batch.id, sample.id])
    assert admin.post(verify).status_code == 403
    me = admin.get(reverse("auth-profile")).data
    assert "qc.verify" not in me["permissions"] and "user.manage" in me["permissions"]
    # ... but the Admin can make someone a QC Analyst, and that person can then verify
    person = User.objects.create_user(email="new-qc@matrix2.test", password="Existing#Pass123", full_name="New QC", **account("plain"))
    qc = Designation.objects.get(name="QC Analyst")
    r = admin.patch(reverse("admin-users-detail", args=[person.id]), {"designation_id": qc.id}, format="json")
    assert r.status_code == 200
    c = APIClient(); c.force_authenticate(User.objects.get(pk=person.pk))
    assert c.post(verify).status_code == 200
