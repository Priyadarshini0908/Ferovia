"""The QC Analyst role: what it may and may not do, the QC sign-off, and that deploys keep the role."""
import io

import pytest
from django.urls import reverse
from pypdf import PdfReader
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus, Sample
from core.models import User
from core.testing import account
from intelligence.models import Alert, AlertSeverity

pytestmark = pytest.mark.django_db


def _client(kind):
    user = User.objects.filter(email=f"{kind}@qc.test").first() or User.objects.create_user(
        email=f"{kind}@qc.test", password="Existing#Pass123", full_name=f"{kind} person", **account(kind))
    c = APIClient()
    c.force_authenticate(user)
    return c, user


def _batch(status=BatchStatus.ACTIVE):
    return Batch.objects.create(batch_code="QC-1", name="qc", organism="Saccharomyces cerevisiae", status=status, volume_liters=5)


def _sample(batch, **kw):
    return Sample.objects.create(batch=batch, **{"time_h": 1.0, "biomass_g_l": 2.0, "substrate_g_l": 10.0, **kw})


def _url(name, *args):
    return reverse(name, args=list(args))


def test_qc_can_view_enter_results_and_download_the_report():
    qc, _ = _client("qc")
    batch = _batch()
    Alert.objects.create(batch=batch, severity=AlertSeverity.WARNING, title="t", message="m")
    assert qc.get(_url("alert-list")).status_code == 200
    r = qc.post(_url("batch-samples", batch.id), {"time_h": 3, "biomass_g_l": 1.5}, format="json")
    assert r.status_code == 201 and r.data["qc_verified"] is False
    assert qc.patch(_url("batch-sample-detail", batch.id, r.data["id"]), {"biomass_g_l": 1.6}, format="json").status_code == 200
    assert qc.get(_url("batch-report", batch.id)).status_code == 200


def test_qc_cannot_complete_simulate_acknowledge_or_delete():
    qc, _ = _client("qc")
    batch = _batch()
    sample = _sample(batch)
    alert = Alert.objects.create(batch=batch, severity=AlertSeverity.WARNING, title="t", message="m")
    assert qc.patch(_url("batch-detail", batch.id), {"status": "completed"}, format="json").status_code == 403
    assert qc.post(_url("alert-mark-read", alert.id)).status_code == 403
    assert qc.delete(_url("batch-sample-detail", batch.id, sample.id)).status_code == 403
    assert qc.post(reverse("digital-twin-simulate"), {}, format="json").status_code == 403
    assert qc.delete(_url("batch-detail", batch.id)).status_code == 403
    batch.refresh_from_db()
    assert batch.status == BatchStatus.ACTIVE and Sample.objects.filter(pk=sample.pk).exists()


def test_only_an_admin_deletes_samples_by_default():
    batch = _batch()
    sample = _sample(batch)
    for kind in ("qc", "engineer", "operator"):
        assert _client(kind)[0].delete(_url("batch-sample-detail", batch.id, sample.id)).status_code == 403, kind
    assert _client("admin")[0].delete(_url("batch-sample-detail", batch.id, sample.id)).status_code == 204


def test_verify_stores_who_and_when_and_keeps_the_first_sign_off():
    qc, user = _client("qc")
    batch = _batch()
    sample = _sample(batch)
    r = qc.post(_url("batch-sample-verify", batch.id, sample.id))
    assert r.status_code == 200 and r.data["qc_verified"] is True and r.data["qc_verified_by"] == "qc person" and r.data["qc_verified_at"]
    sample.refresh_from_db()
    assert sample.qc_verified_by == user
    again = qc.post(_url("batch-sample-verify", batch.id, sample.id))
    assert (again.data["qc_verified_by"], again.data["qc_verified_at"]) == ("qc person", r.data["qc_verified_at"])
    user.delete()                                            # the record outlives the account
    listed = _client("engineer")[0].get(_url("batch-samples", batch.id)).data["results"][0]
    assert listed["qc_verified"] is True and listed["qc_verified_by"] == "qc person"


def test_verification_needs_the_permission_and_the_right_batch():
    batch = _batch()
    sample = _sample(batch)
    for kind in ("engineer", "operator", "plain", "admin"):   # segregation of duties: not even the Admin may sign off a lab result
        assert _client(kind)[0].post(_url("batch-sample-verify", batch.id, sample.id)).status_code == 403, kind
    sample.refresh_from_db()
    assert sample.qc_verified is False
    assert _client("qc")[0].post(_url("batch-sample-verify", batch.id + 99, sample.id)).status_code == 404
    assert APIClient().post(_url("batch-sample-verify", batch.id, sample.id)).status_code == 401


def test_clients_cannot_set_the_verification_fields():
    qc, _ = _client("qc")
    batch = _batch()
    forged = {"qc_verified": True, "qc_verified_by": "Someone Else", "qc_verified_at": "2020-01-01T00:00:00Z"}
    r = qc.post(_url("batch-samples", batch.id), {"time_h": 4, "biomass_g_l": 1, **forged}, format="json")
    assert r.status_code == 201 and r.data["qc_verified"] is False and r.data["qc_verified_at"] is None
    r = qc.patch(_url("batch-sample-detail", batch.id, r.data["id"]), forged, format="json")
    assert r.data["qc_verified"] is False and r.data["qc_verified_by"] == ""


@pytest.mark.parametrize("change", [{"biomass_g_l": 2.5}, {"substrate_g_l": None}, {"time_h": 1.5}, {"method_note": "re-read"}, {"od600": 4.0}])
def test_editing_a_verified_sample_clears_the_verification(change):
    qc, _ = _client("qc")
    batch = _batch()
    sample = _sample(batch)
    qc.post(_url("batch-sample-verify", batch.id, sample.id))
    r = _client("admin")[0].patch(_url("batch-sample-detail", batch.id, sample.id), change, format="json")
    assert r.status_code == 200 and r.data["qc_verified"] is False and r.data["qc_verified_by"] == "" and r.data["qc_verified_at"] is None


def test_saving_without_changing_a_value_keeps_the_verification():
    qc, _ = _client("qc")
    batch = _batch()
    sample = _sample(batch)
    qc.post(_url("batch-sample-verify", batch.id, sample.id))
    r = qc.patch(_url("batch-sample-detail", batch.id, sample.id), {"time_h": 1.0, "biomass_g_l": 2.0, "substrate_g_l": 10.0}, format="json")
    assert r.status_code == 200 and r.data["qc_verified"] is True


def test_completed_batch_can_be_verified_but_not_edited():
    qc, _ = _client("qc")
    batch = _batch(BatchStatus.COMPLETED)
    sample = _sample(batch)
    assert qc.post(_url("batch-sample-verify", batch.id, sample.id)).status_code == 200
    assert qc.patch(_url("batch-sample-detail", batch.id, sample.id), {"biomass_g_l": 9}, format="json").status_code == 400


def test_pdf_report_shows_the_verification():
    qc, _ = _client("qc")
    batch = _batch()
    checked, _unchecked = _sample(batch), _sample(batch, time_h=2.0)

    def text():
        resp = qc.get(_url("batch-report", batch.id))
        data = b"".join(resp.streaming_content) if resp.streaming else resp.content
        return " ".join("\n".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages).split())

    assert "QC verified" not in text()
    qc.post(_url("batch-sample-verify", batch.id, checked.id))
    report = text()
    assert report.count("QC verified") == 1 and "qc person" in report


def test_capabilities_follow_the_role():
    labels = _client("qc")[0].get(_url("auth-profile")).data["capabilities"]
    assert "Mark lab results QC verified" in labels and "Add and edit lab results (samples)" in labels
    for gone in ("Mark a batch Completed", "Acknowledge alerts", "Run the Kinetic Simulator", "Delete samples"):
        assert gone not in labels
