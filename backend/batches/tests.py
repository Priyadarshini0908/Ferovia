"""Unit and integration tests for fermentation batch CRUD, RBAC, search, filter, and dashboard."""

from datetime import timedelta
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus
from core.models import User, UserRole
from core.testing import account


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def role_users(db):
    return {
        "admin": User.objects.create_user(
            email="b_admin@test.local",
            password="StrongPassword!123",
            full_name="Batch Admin",
            role=UserRole.ADMIN,
        ),
        "operator": User.objects.create_user(
            email="b_operator@test.local",
            password="StrongPassword!123",
            full_name="Batch Operator",
            **account("allround"),
        ),
        "viewer": User.objects.create_user(
            email="b_viewer@test.local",
            password="StrongPassword!123",
            full_name="Batch Viewer",
            **account("plain"),
        ),
    }


@pytest.fixture
def sample_batches(role_users):
    op = role_users["operator"]
    b1 = Batch.objects.create(
        batch_code="FERM-T-001",
        name="Yeast Trial Alpha",
        organism="Saccharomyces cerevisiae",
        status=BatchStatus.ACTIVE,
        volume_liters=500.0,
        target_temperature=30.0,
        current_temperature=30.1,
        target_ph=5.0,
        current_ph=5.1,
        dissolved_oxygen=45.0,
        product_yield=15.5,
        created_by=op,
    )
    b2 = Batch.objects.create(
        batch_code="FERM-T-002",
        name="E. coli Fed-Batch",
        organism="Escherichia coli",
        status=BatchStatus.COMPLETED,
        volume_liters=1000.0,
        target_temperature=37.0,
        current_temperature=37.0,
        target_ph=7.0,
        current_ph=7.0,
        dissolved_oxygen=35.0,
        product_yield=32.0,
        created_by=op,
    )
    # Shift b2 created_at back 5 days for date filter tests
    Batch.objects.filter(pk=b2.pk).update(created_at=timezone.now() - timedelta(days=5))
    b2.refresh_from_db()
    return [b1, b2]


@pytest.mark.django_db
def test_batches_require_authentication(api_client, sample_batches):
    resp = api_client.get(reverse("batch-list"))
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_viewer_can_read_but_cannot_write_batches(api_client, role_users, sample_batches):
    api_client.force_authenticate(user=role_users["viewer"])
    list_resp = api_client.get(reverse("batch-list"))
    assert list_resp.status_code == status.HTTP_200_OK
    assert list_resp.data["count"] == 2

    detail_resp = api_client.get(reverse("batch-detail", args=[sample_batches[0].id]))
    assert detail_resp.status_code == status.HTTP_200_OK

    create_resp = api_client.post(
        reverse("batch-list"),
        {"batch_code": "FERM-V-999", "name": "Blocked", "organism": "Yeast"},
        format="json",
    )
    assert create_resp.status_code == status.HTTP_403_FORBIDDEN

    patch_resp = api_client.patch(
        reverse("batch-detail", args=[sample_batches[0].id]),
        {"name": "Blocked Edit"},
        format="json",
    )
    assert patch_resp.status_code == status.HTTP_403_FORBIDDEN

    del_resp = api_client.delete(reverse("batch-detail", args=[sample_batches[0].id]))
    assert del_resp.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_operator_and_admin_batch_crud(api_client, role_users):
    api_client.force_authenticate(user=role_users["operator"])
    create_resp = api_client.post(
        reverse("batch-list"),
        {
            "batch_code": "FERM-OP-101",
            "name": "Operator Batch",
            "organism": "Pichia pastoris",
            "status": BatchStatus.PLANNED,
            "volume_liters": 250.0,
            "target_temperature": 29.0,
            "current_temperature": 29.2,
            "target_ph": 6.0,
            "current_ph": 6.0,
            "dissolved_oxygen": 50.0,
            "product_yield": 10.0,
        },
        format="json",
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    batch_id = create_resp.data["id"]
    assert create_resp.data["created_by"] == role_users["operator"].id
    # a batch is started through the lifecycle: upstream records first, then Running, then Completed
    from core.testing import record_upstream
    record_upstream(Batch.objects.get(pk=batch_id))
    assert api_client.patch(reverse("batch-detail", args=[batch_id]), {"status": BatchStatus.ACTIVE}, format="json").status_code == status.HTTP_200_OK

    update_resp = api_client.patch(
        reverse("batch-detail", args=[batch_id]),
        {"status": BatchStatus.COMPLETED, "product_yield": 24.5},
        format="json",
    )
    assert update_resp.status_code == status.HTTP_200_OK
    assert update_resp.data["status"] == BatchStatus.COMPLETED

    api_client.force_authenticate(user=role_users["admin"])
    delete_resp = api_client.delete(reverse("batch-detail", args=[batch_id]))
    assert delete_resp.status_code == status.HTTP_204_NO_CONTENT
    assert not Batch.objects.filter(id=batch_id).exists()


@pytest.mark.django_db
def test_batch_search_and_filters(api_client, role_users, sample_batches):
    api_client.force_authenticate(user=role_users["viewer"])
    url = reverse("batch-list")

    # Search
    r_search = api_client.get(url, {"search": "Alpha"})
    assert r_search.status_code == status.HTTP_200_OK
    assert r_search.data["count"] == 1
    assert r_search.data["results"][0]["batch_code"] == "FERM-T-001"

    # Status filter
    r_status = api_client.get(url, {"status": "completed"})
    assert r_status.status_code == status.HTTP_200_OK
    assert r_status.data["count"] == 1
    assert r_status.data["results"][0]["batch_code"] == "FERM-T-002"

    # Invalid status filter returns 400
    r_bad_status = api_client.get(url, {"status": "nonexistent"})
    assert r_bad_status.status_code == status.HTTP_400_BAD_REQUEST

    # Organism filter
    r_org = api_client.get(url, {"organism": "Escherichia"})
    assert r_org.status_code == status.HTTP_200_OK
    assert r_org.data["count"] == 1

    # Date filter (last 2 days -> only b1)
    recent_date = (timezone.now() - timedelta(days=2)).date().isoformat()
    r_date = api_client.get(url, {"date_from": recent_date})
    assert r_date.status_code == status.HTTP_200_OK
    assert r_date.data["count"] == 1
    assert r_date.data["results"][0]["batch_code"] == "FERM-T-001"

    # Ordering validation
    r_bad_order = api_client.get(url, {"ordering": "created_by__password"})
    assert r_bad_order.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_batch_validation_bounds(api_client, role_users):
    api_client.force_authenticate(user=role_users["operator"])
    resp = api_client.post(
        reverse("batch-list"),
        {
            "batch_code": "FERM-BAD-1",
            "name": "Bad pH",
            "organism": "Yeast",
            "current_ph": 16.0,
        },
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_dashboard_summary_endpoint(api_client, role_users, sample_batches):
    api_client.force_authenticate(user=role_users["viewer"])
    resp = api_client.get(reverse("dashboard-summary"))
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["total_batches"] == 2
    assert resp.data["active_batches"] == 1
    assert resp.data["completed_batches"] == 1
    assert len(resp.data["temperature_trend"]) == 2
    assert len(resp.data["ph_trend"]) == 2
    assert len(resp.data["yield_trend"]) == 2
    # a Planned / Prepared batch has no measured values: it counts in the totals but is not plotted in the trends
    Batch.objects.create(batch_code="TREND-PLANNED", name="Not started", organism="Yeast", status="planned", created_by=role_users["viewer"])
    resp = api_client.get(reverse("dashboard-summary"))
    assert resp.data["total_batches"] == 3 and len(resp.data["temperature_trend"]) == 2
    assert "TREND-PLANNED" not in [p["batch_code"] for p in resp.data["temperature_trend"] + resp.data["ph_trend"] + resp.data["yield_trend"]]


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (32, 32), color=(6, 13, 38))
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.django_db
def test_batch_photo_upload_validation_and_rbac(api_client, role_users, sample_batches, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    batch = sample_batches[0]
    url = reverse("batch-upload-photo", args=[batch.id])

    # Viewer forbidden
    api_client.force_authenticate(user=role_users["viewer"])
    valid_png = SimpleUploadedFile("bioreactor.png", _make_png_bytes(), content_type="image/png")
    assert api_client.post(url, {"photo": valid_png}, format="multipart").status_code == status.HTTP_403_FORBIDDEN

    api_client.force_authenticate(user=role_users["operator"])

    # Double extension rejected
    dbl = SimpleUploadedFile("shell.php.png", _make_png_bytes(), content_type="image/png")
    assert api_client.post(url, {"photo": dbl}, format="multipart").status_code == status.HTTP_400_BAD_REQUEST

    # Executable MZ payload disguised as .png rejected
    exe = SimpleUploadedFile("malware.png", b"MZ\x90\x00fake-pe-binary", content_type="image/png")
    assert api_client.post(url, {"photo": exe}, format="multipart").status_code == status.HTTP_400_BAD_REQUEST

    # Valid PNG succeeds with sanitized UUID filename
    ok_png = SimpleUploadedFile("bioreactor.png", _make_png_bytes(), content_type="image/png")
    resp = api_client.post(url, {"photo": ok_png}, format="multipart")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["filename"].endswith(".png")
    assert resp.data["filename"] != "bioreactor.png"


@pytest.mark.django_db
def test_batch_csv_import_validation_and_atomicity(api_client, role_users):
    url = reverse("batch-import-csv")

    # Viewer forbidden
    api_client.force_authenticate(user=role_users["viewer"])
    csv_ok = SimpleUploadedFile(
        "batches.csv",
        b"batch_code,name,organism,status\nFERM-CSV-1,CSV Batch 1,Yeast,planned\n",
        content_type="text/csv",
    )
    assert api_client.post(url, {"file": csv_ok}, format="multipart").status_code == status.HTTP_403_FORBIDDEN

    api_client.force_authenticate(user=role_users["operator"])

    # Reject double extension
    bad_ext = SimpleUploadedFile("evil.exe.csv", b"batch_code,name,organism\nA,B,C\n", content_type="text/csv")
    assert api_client.post(url, {"file": bad_ext}, format="multipart").status_code == status.HTTP_400_BAD_REQUEST

    # Reject formula injection
    formula_csv = SimpleUploadedFile(
        "formula.csv",
        b"batch_code,name,organism\nFERM-F1,=CMD('calc'),Yeast\n",
        content_type="text/csv",
    )
    assert api_client.post(url, {"file": formula_csv}, format="multipart").status_code == status.HTTP_400_BAD_REQUEST

    # Valid CSV import creates batches
    good_csv = SimpleUploadedFile(
        "batches.csv",
        (
            b"batch_code,name,organism,status,target_temperature\n"
            b"FERM-CSV-101,CSV Batch One,Saccharomyces cerevisiae,planned,30.0\n"
            b"FERM-CSV-102,CSV Batch Two,Escherichia coli,completed,37.0\n"
        ),
        content_type="text/csv",
    )
    ok_resp = api_client.post(url, {"file": good_csv}, format="multipart")
    assert ok_resp.status_code == status.HTTP_201_CREATED
    assert ok_resp.data["created_count"] == 2
    assert Batch.objects.filter(batch_code="FERM-CSV-101").exists()
