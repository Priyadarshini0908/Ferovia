"""Edge cases of the lifecycle input rules: what the server must refuse, and say why. (Happy paths are in test_upstream/test_downstream.)"""
import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus as S, Sample
from core.models import User
from core.testing import account

pytestmark = pytest.mark.django_db
_n = iter(range(1, 10_000))


def _client(kind):
    u = User.objects.filter(email=f"{kind}@edge.test").first() or User.objects.create_user(
        email=f"{kind}@edge.test", password="Edge#Pass12345", full_name=kind, **account(kind))
    c = APIClient()
    c.force_authenticate(u)
    return c


def _batch(status=S.PLANNED):
    return Batch.objects.create(batch_code=f"EDGE-{next(_n):04d}", name="e", organism="Saccharomyces cerevisiae", status=status, volume_liters=5)


def _put(batch, name, body, who="operator"):
    return _client(who).put(reverse(f"batch-upstream-{name}", args=[batch.id]), body, format="json")


GOOD_COMPONENT = {"name": "Glucose", "quantity": 20, "unit": "g/L", "lot_number": "LOT-1"}


def test_media_needs_components_with_lot_numbers_and_at_most_sixty():
    b = _batch()
    assert _put(b, "media", {"medium_name": "YPD", "components": []}).status_code == 400
    assert _put(b, "media", {"medium_name": "YPD", "components": [{**GOOD_COMPONENT, "lot_number": ""}]}).status_code == 400
    assert _put(b, "media", {"medium_name": "YPD", "components": [GOOD_COMPONENT] * 61}).status_code == 400
    assert _put(b, "media", {"medium_name": "YPD", "components": [GOOD_COMPONENT] * 60}).status_code == 200


def test_sterilisation_cannot_be_in_the_future_and_f0_is_calculated_when_not_given():
    b = _batch()
    soon = (timezone.now() + timezone.timedelta(hours=2)).isoformat()
    assert _put(b, "sterilisation", {"temperature_c": 121, "hold_minutes": 20, "sterilised_at": soon}).status_code == 400
    ok = _put(b, "sterilisation", {"temperature_c": 121, "hold_minutes": 20})
    assert ok.status_code == 200 and ok.json()["sterilisation"]["f0_source"] == "calculated"


@pytest.mark.parametrize("body", [
    {"probe": "ph", "buffer_low": 7.0, "buffer_high": 4.0},        # buffers in the wrong order
    {"probe": "ph", "buffer_low": 4.0, "buffer_high": 15.0},       # pH above 14
    {"probe": "do", "buffer_low": 30, "buffer_high": 100},         # DO zero point above 20 %
    {"probe": "do", "buffer_low": 0, "buffer_high": 30},           # DO span below 50 %
    {"probe": "ph", "buffer_low": 4.0, "buffer_high": 7.0, "calibrated_on": "2999-01-01"},   # date in the future
])
def test_impossible_calibrations_are_refused(body):
    assert _put(_batch(), "calibration", body).status_code == 400


def test_the_cell_bank_id_is_required_and_trimmed():
    b = _batch()
    assert _put(b, "strain", {"cell_bank_id": "   ", "passage_number": 3}).status_code == 400
    r = _put(b, "strain", {"cell_bank_id": "  MCB-1  ", "passage_number": 3})
    assert r.status_code == 200 and r.json()["strain"]["cell_bank_id"] == "MCB-1"


def test_nothing_upstream_can_be_written_by_the_wrong_role_or_after_the_start():
    b = _batch()
    for who in ("qc", "engineer", "plain"):
        assert _put(b, "strain", {"cell_bank_id": "X", "passage_number": 1}, who).status_code == 403
    b.status = S.ACTIVE
    b.save()
    assert _put(b, "strain", {"cell_bank_id": "X", "passage_number": 1}).status_code == 400


@pytest.mark.parametrize("reason,code", [("", 400), ("ab", 400), ("x" * 301, 400), ("  too dilute  ", 200)])
def test_a_sample_rejection_needs_a_real_reason(reason, code):
    b = _batch(S.COMPLETED)
    s = Sample.objects.create(batch=b, time_h=1, biomass_g_l=1, substrate_g_l=10, product_g_l=1)
    r = _client("qc").post(reverse("batch-sample-reject", args=[b.id, s.id]), {"reason": reason}, format="json")
    assert r.status_code == code, r.content
    s.refresh_from_db()
    assert bool(s.qc_rejected_at) == (code == 200)
    if code == 200:
        assert s.qc_reject_reason == "too dilute"          # trimmed


def test_rejecting_a_sample_of_another_batch_is_a_404():
    a, b = _batch(S.COMPLETED), _batch(S.COMPLETED)
    s = Sample.objects.create(batch=a, time_h=1, biomass_g_l=1, substrate_g_l=10, product_g_l=1)
    r = _client("qc").post(reverse("batch-sample-reject", args=[b.id, s.id]), {"reason": "wrong batch"}, format="json")
    assert r.status_code == 404


def test_seed_ancestry_stops_at_a_cycle_instead_of_looping():
    from batches.downstream import genealogy
    a, b = _batch(), _batch()
    from batches.upstream import SeedTrain
    SeedTrain.objects.create(batch=a, seed_id="S-A", inoculum_volume_ml=10, od600=1, age_hours=8, parent_batch=b)
    SeedTrain.objects.create(batch=b, seed_id="S-B", inoculum_volume_ml=10, od600=1, age_hours=8, parent_batch=a)
    chain = genealogy(a)
    assert len(chain) <= 2          # a -> b, then b's parent is a again: stop
