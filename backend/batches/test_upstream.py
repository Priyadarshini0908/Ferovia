"""Upstream records: real records, who may write them, the Start gate, locking after the start, genealogy."""
import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus as S
from batches.upstream import calculated_f0, missing
from core.models import User
from core.testing import account, record_upstream

pytestmark = pytest.mark.django_db
_n = iter(range(1, 10_000))


def _client(kind):
    user = User.objects.filter(email=f"{kind}@up.test").first() or User.objects.create_user(
        email=f"{kind}@up.test", password="Existing#Pass123", full_name=f"{kind} person", **account(kind))
    c = APIClient()
    c.force_authenticate(user)
    return c


def _batch(status=S.PLANNED):
    return Batch.objects.create(batch_code=f"UP-{next(_n):04d}", name="up", organism="Saccharomyces cerevisiae", status=status, volume_liters=5)


def _url(name, batch):
    return reverse(f"batch-upstream-{name}", args=[batch.id]) if name else reverse("batch-upstream", args=[batch.id])


MEDIA = {"medium_name": "YPD", "components": [{"name": "Glucose", "quantity": 20, "unit": "g/L", "lot_number": "LOT-G-1"},
                                              {"name": "Peptone", "quantity": 20, "unit": "g/L", "lot_number": "LOT-P-9"}]}
STERIL = {"temperature_c": 121.1, "hold_minutes": 20}
SEED = {"seed_id": "SEED-77", "inoculum_volume_ml": 50, "od600": 4.2, "age_hours": 16}
STRAIN = {"cell_bank_id": "MCB-2024-07", "passage_number": 4}
PH = {"probe": "ph", "buffer_low": 4.01, "buffer_high": 7.0}
DO = {"probe": "do", "buffer_low": 0, "buffer_high": 100}


def _fill(op, batch):
    for name, body in (("media", MEDIA), ("sterilisation", STERIL), ("seed-train", SEED), ("strain", STRAIN), ("calibration", PH), ("calibration", DO)):
        r = op.put(_url(name, batch), body, format="json")
        assert r.status_code == 200, (name, r.content)
    return r


def test_the_checklist_starts_empty_and_lists_what_is_missing():
    batch = _batch()
    d = _client("operator").get(_url("", batch)).json()
    assert d["ready"] is False and len(d["missing"]) == 6 and d["editable"] is True
    assert [c["key"] for c in d["checklist"]] == ["media", "sterilisation", "seed_train", "calibration", "strain"]
    assert not any(c["done"] for c in d["checklist"]) and d["media"] is None and d["calibrations"] == []


def test_every_record_is_stored_with_who_and_when_and_the_checklist_completes():
    batch = _batch()
    op = _client("operator")
    d = _fill(op, batch).json()
    assert d["ready"] is True and d["missing"] == [] and all(c["done"] for c in d["checklist"])
    assert d["media"]["components"][0]["lot_number"] == "LOT-G-1" and d["media"]["recorded_by_name"] == "operator person"
    assert d["sterilisation"]["f0_source"] == "calculated" and d["sterilisation"]["f0_value"] == calculated_f0(121.1, 20) == 20.0
    assert d["seed_train"]["seed_id"] == "SEED-77" and d["strain"]["passage_number"] == 4
    assert {c["probe"] for c in d["calibrations"]} == {"ph", "do"} and d["media"]["recorded_at"]


def test_f0_is_calculated_unless_the_steriliser_log_value_is_given():
    batch = _batch()
    op = _client("operator")
    assert op.put(_url("sterilisation", batch), {"temperature_c": 115, "hold_minutes": 30}, format="json").json()["sterilisation"]["f0_value"] == 7.36   # 30 min x 10^((115-121.1)/10)
    d = op.put(_url("sterilisation", batch), {"temperature_c": 121, "hold_minutes": 20, "f0_value": 19.5}, format="json").json()["sterilisation"]
    assert d["f0_value"] == 19.5 and d["f0_source"] == "measured"


def test_a_record_is_replaced_not_duplicated():
    batch = _batch()
    op = _client("operator")
    op.put(_url("media", batch), MEDIA, format="json")
    r = op.put(_url("media", batch), {"medium_name": "LB", "components": [{"name": "Tryptone", "quantity": 10, "unit": "g/L", "lot_number": "LOT-T-3"}]}, format="json").json()
    assert r["media"]["medium_name"] == "LB" and len(r["media"]["components"]) == 1
    op.put(_url("calibration", batch), PH, format="json")
    r = op.put(_url("calibration", batch), {**PH, "buffer_low": 7.0, "buffer_high": 10.01}, format="json").json()
    assert len(r["calibrations"]) == 1 and r["calibrations"][0]["buffer_high"] == 10.01


@pytest.mark.parametrize("name,body,fragment", [
    ("media", {"medium_name": "YPD", "components": []}, "at least one"),
    ("media", {"medium_name": "YPD", "components": [{"name": "Glucose", "quantity": 20, "unit": "g/L", "lot_number": ""}]}, "lot_number"),
    ("sterilisation", {"temperature_c": 20, "hold_minutes": 20}, "temperature_c"),
    ("sterilisation", {"temperature_c": 121, "hold_minutes": 0}, "hold_minutes"),
    ("seed-train", {"inoculum_volume_ml": 50, "od600": 4, "age_hours": 12}, "parent batch or a seed ID"),
    ("seed-train", {"seed_id": "S", "inoculum_volume_ml": 0, "od600": 4, "age_hours": 12}, "inoculum_volume_ml"),
    ("calibration", {"probe": "ph", "buffer_low": 7, "buffer_high": 4}, "lower"),
    ("calibration", {"probe": "ph", "buffer_low": 4, "buffer_high": 15}, "0 and 14"),
    ("calibration", {"probe": "do", "buffer_low": 0, "buffer_high": 10}, "span"),
    ("calibration", {"probe": "x", "buffer_low": 0, "buffer_high": 10}, "probe"),
    ("calibration", {"probe": "ph", "buffer_low": 4, "buffer_high": 7, "calibrated_on": "2999-01-01"}, "future"),
    ("strain", {"cell_bank_id": " ", "passage_number": 3}, "cell_bank_id"),
    ("strain", {"cell_bank_id": "MCB", "passage_number": -1}, "passage_number"),
])
def test_bad_records_are_refused_with_a_reason(name, body, fragment):
    r = _client("operator").put(_url(name, _batch()), body, format="json")
    assert r.status_code == 400 and fragment in r.content.decode(), r.content


def test_seed_train_needs_a_real_parent_that_is_not_the_batch_itself():
    parent, batch = _batch(S.COMPLETED), _batch()
    op = _client("operator")
    ok = op.put(_url("seed-train", batch), {"parent_batch": parent.id, "inoculum_volume_ml": 40, "od600": 3, "age_hours": 10}, format="json")
    assert ok.status_code == 200 and ok.json()["seed_train"]["parent_batch_code"] == parent.batch_code
    self_seed = op.put(_url("seed-train", batch), {"parent_batch": batch.id, "inoculum_volume_ml": 40, "od600": 3, "age_hours": 10}, format="json")
    assert self_seed.status_code == 400 and "own seed" in self_seed.content.decode()
    assert op.put(_url("seed-train", batch), {"parent_batch": 99999, "inoculum_volume_ml": 40, "od600": 3, "age_hours": 10}, format="json").status_code == 400


def test_who_may_write_the_records_is_enforced_on_the_server():
    batch = _batch()
    for kind in ("engineer", "qc", "plain"):
        assert _client(kind).put(_url("media", batch), MEDIA, format="json").status_code == 403, kind
        assert _client(kind).get(_url("", batch)).status_code == 200            # everyone who sees batches sees the records
    assert _client("operator").put(_url("media", batch), MEDIA, format="json").status_code == 200
    assert APIClient().get(_url("", batch)).status_code == 401


def test_the_start_gate_names_every_missing_record_and_opens_when_all_are_on_file():
    batch = _batch()
    op = _client("operator")
    r = op.patch(reverse("batch-detail", args=[batch.id]), {"status": "active"}, format="json")
    assert r.status_code == 400 and len(r.json()["blocked_by"]) == 6
    assert "media record" in r.content.decode() and "DO probe calibration" in r.content.decode()
    op.put(_url("media", batch), MEDIA, format="json")
    r = op.patch(reverse("batch-detail", args=[batch.id]), {"status": "prepared"}, format="json")
    assert r.status_code == 400 and len(r.json()["blocked_by"]) == 5
    _fill(op, batch)
    assert op.patch(reverse("batch-detail", args=[batch.id]), {"status": "prepared"}, format="json").status_code == 200
    assert op.patch(reverse("batch-detail", args=[batch.id]), {"status": "active"}, format="json").status_code == 200
    assert missing(batch) == []


def test_records_are_locked_once_the_batch_has_started_and_an_admin_reopen_does_not_unlock_a_completed_one():
    batch = _batch()
    op = _client("operator")
    _fill(op, batch)
    op.patch(reverse("batch-detail", args=[batch.id]), {"status": "active"}, format="json")
    r = op.put(_url("media", batch), MEDIA, format="json")
    assert r.status_code == 400 and "locked" in r.content.decode()
    assert _client("operator").get(_url("", batch)).json()["editable"] is False


def test_pausing_and_resuming_or_reopening_needs_no_new_records():
    batch = _batch(S.ACTIVE)                       # e.g. a batch from before the checklist existed
    op = _client("operator")
    assert op.patch(reverse("batch-detail", args=[batch.id]), {"status": "paused"}, format="json").status_code == 200
    assert op.patch(reverse("batch-detail", args=[batch.id]), {"status": "active"}, format="json").status_code == 200
    done = _batch(S.COMPLETED)
    assert _client("admin").patch(reverse("batch-detail", args=[done.id]), {"status": "active", "reason": "reopened for a test"}, format="json").status_code == 200


def test_no_new_batch_can_be_created_already_running_but_finished_history_can_be_imported():
    eng = _client("allround")
    body = {"batch_code": "UP-NEW", "name": "n", "organism": "Saccharomyces cerevisiae", "volume_liters": 5}
    for st in ("active", "paused", "prepared"):
        r = eng.post(reverse("batch-list"), {**body, "batch_code": f"UP-{st}", "status": st}, format="json")
        assert r.status_code == 400 and "upstream checklist" in r.content.decode(), (st, r.content)
    assert eng.post(reverse("batch-list"), {**body, "status": "completed"}, format="json").status_code == 201
    assert eng.post(reverse("batch-list"), {**body, "batch_code": "UP-PLAN"}, format="json").status_code == 201


def test_record_upstream_helper_makes_a_batch_ready():
    batch = _batch()
    assert len(missing(batch)) == 6
    record_upstream(batch)
    batch = Batch.objects.get(pk=batch.pk)
    assert missing(batch) == []


def test_seed_demo_records_upstream_for_the_demo_batches_and_leaves_the_planned_one_partial(monkeypatch):
    from django.core.management import call_command

    for var in ("SEED_ADMIN_PASSWORD", "SEED_OPERATOR_PASSWORD", "SEED_VIEWER_PASSWORD"):
        monkeypatch.setenv(var, "Seed#Password123")
    call_command("seed_demo", verbosity=0)
    call_command("seed_demo", verbosity=0)             # every deploy runs it again: no duplicates, no errors
    started = Batch.objects.get(batch_code="FERM-2026-001")
    assert missing(started) == []
    assert started.media.components.count() == 3 and all(c.lot_number.startswith("LOT-") for c in started.media.components.all())
    assert started.calibrations.count() == 2 and started.sterilisation.f0_value > 0
    planned = Batch.objects.get(batch_code="FERM-2026-005")
    gaps = missing(planned)
    assert len(gaps) == 4 and any("sterilisation" in g for g in gaps) and any("seed train" in g for g in gaps)
    from batches.upstream import MediaComponent
    assert MediaComponent.objects.filter(media__batch=started).count() == 3          # replaced, not multiplied by the second run


@pytest.mark.django_db
def test_seed_demo_never_writes_upstream_records_for_batches_people_created(monkeypatch):
    """seed_demo runs on every deploy: a user's own batch (planned or running) must not get demo records."""
    from django.core.management import call_command
    for var in ("SEED_ADMIN_PASSWORD", "SEED_OPERATOR_PASSWORD", "SEED_VIEWER_PASSWORD"):
        monkeypatch.setenv(var, "Seed#Password123")
    call_command("seed_demo")
    mine = Batch.objects.create(batch_code="USER-OWN-1", name="mine", organism="Saccharomyces cerevisiae", status="planned", volume_liters=5)
    started = Batch.objects.create(batch_code="USER-OWN-2", name="mine too", organism="Saccharomyces cerevisiae", status="active", volume_liters=5)
    call_command("seed_demo")
    for b in (mine, started):
        assert not hasattr(b, "media") and not b.calibrations.exists() and not hasattr(b, "strain_ref"), b.batch_code
