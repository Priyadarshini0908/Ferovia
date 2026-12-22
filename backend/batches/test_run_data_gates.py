"""Data that only exists while a batch RUNS is refused by the server in every other state, for every role.

Readings and lab samples (single, bulk, CSV) need Running or Paused. Before the start there is nothing in the fermenter to measure;
after the end the run's data is locked. Upstream records are the opposite: only before the start. Downstream steps and the final
product QC only in Downstream. A role without the permission always gets 403 first (it is not told anything about the batch's state).
"""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus as S
from core.models import User
from core.testing import account

pytestmark = pytest.mark.django_db
_n = iter(range(1, 10_000))
ALL = [S.PLANNED, S.PREPARED, S.ACTIVE, S.PAUSED, S.COMPLETED, S.DOWNSTREAM, S.RELEASED, S.ABORTED]
RUNNING = {S.ACTIVE, S.PAUSED}
NOT_STARTED = {S.PLANNED, S.PREPARED}
ROLES = ["admin", "operator", "qc", "engineer", "plain"]


def _client(kind):
    user = User.objects.filter(email=f"{kind}@gate.test").first() or User.objects.create_user(
        email=f"{kind}@gate.test", password="Existing#Pass123", full_name=f"{kind} person", **account(kind))
    c = APIClient()
    c.force_authenticate(user)
    return c


def _batch(status):
    return Batch.objects.create(batch_code=f"GT-{next(_n):04d}", name="gate", organism="Saccharomyces cerevisiae", status=status, volume_liters=5)


def _csv(text):
    return {"file": SimpleUploadedFile("x.csv", text.encode(), content_type="text/csv")}


READING = {"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 40}
SAMPLE = {"time_h": 2, "biomass_g_l": 1, "substrate_g_l": 20}
MEDIA = {"medium_name": "YPD", "components": [{"name": "Glucose", "quantity": 20, "unit": "g/L", "lot_number": "LOT-G-1"}]}

# name -> (permission holders, request(client, batch) -> response, runs when) ; "runs when" = the statuses in which it is allowed
ACTIONS = {
    "add reading": ({"admin", "operator"}, lambda c, b: c.post(reverse("batch-readings", args=[b.id]), READING, format="json"), RUNNING),
    "add readings in bulk": ({"admin", "operator"}, lambda c, b: c.post(reverse("batch-readings", args=[b.id]), [READING, {**READING, "time_h": 2}], format="json"), RUNNING),
    "import readings CSV": ({"admin", "operator"}, lambda c, b: c.post(reverse("batch-readings-import", args=[b.id]), _csv("time_h,temperature_c,ph,do_pct\n1,30,5,40\n"), format="multipart"), RUNNING),
    "add sample": ({"admin", "qc"}, lambda c, b: c.post(reverse("batch-samples", args=[b.id]), SAMPLE, format="json"), RUNNING),
    "import samples CSV": ({"admin", "qc"}, lambda c, b: c.post(reverse("batch-samples-import", args=[b.id]), _csv("time_h,biomass_g_l\n3,1\n"), format="multipart"), RUNNING),
    "type a measured value into the batch": ({"admin", "operator"}, lambda c, b: c.patch(reverse("batch-detail", args=[b.id]), {"current_temperature": 31.5}, format="json"),
                                             RUNNING | {S.COMPLETED, S.DOWNSTREAM, S.RELEASED, S.ABORTED}),     # not before the start (locked states are not this gate's business)
    "record upstream data": ({"admin", "operator"}, lambda c, b: c.put(reverse("batch-upstream-media", args=[b.id]), MEDIA, format="json"), NOT_STARTED),
}


@pytest.mark.parametrize("name", list(ACTIONS))
def test_every_role_in_every_state(name):
    holders, call, allowed_in = ACTIONS[name]
    for status in ALL:
        for role in ROLES:
            r = call(_client(role), _batch(status))
            where = f"{name} / {role} / {status}: {r.status_code} {r.content[:200]!r}"
            if role not in holders:
                assert r.status_code == 403, where            # no permission: refused before the batch's state is looked at
            elif status in allowed_in:
                assert r.status_code in (200, 201), where
            else:
                assert r.status_code == 400, where            # the right role, the wrong moment: refused on the server


def test_the_refusal_before_the_start_says_so_in_plain_words():
    for status in NOT_STARTED:
        b = _batch(status)
        for name in ("add reading", "add sample", "import readings CSV"):
            r = ACTIONS[name][1](_client("admin"), b)
            assert r.status_code == 400 and "has not started yet" in r.json()["detail"] and "Start the batch first" in r.json()["detail"], (name, status, r.content)
        r = ACTIONS["type a measured value into the batch"][1](_client("admin"), b)
        assert r.status_code == 400 and "has not started yet" in r.json()["detail"]
        b.refresh_from_db()
        assert b.current_temperature == 30.0 and not b.online_readings.exists() and not b.samples.exists()      # nothing was stored


def test_a_refused_request_stores_nothing_in_any_state():
    for status in ALL:
        if status in RUNNING:
            continue
        b = _batch(status)
        for name in ("add reading", "add readings in bulk", "import readings CSV", "add sample", "import samples CSV"):
            assert ACTIONS[name][1](_client("admin"), b).status_code == 400
        assert not b.online_readings.exists() and not b.samples.exists(), status


def test_setpoints_can_still_be_edited_before_the_start():
    b = _batch(S.PLANNED)
    r = _client("engineer").patch(reverse("batch-detail", args=[b.id]), {"target_temperature": 31.0, "target_ph": 5.2}, format="json")
    assert r.status_code == 200 and r.json()["target_temperature"] == 31.0


def test_the_lifecycle_still_works_end_to_end_with_the_gates():
    from core.testing import record_upstream

    b = _batch(S.PLANNED)
    op, qc, eng = _client("operator"), _client("qc"), _client("engineer")
    assert op.post(reverse("batch-readings", args=[b.id]), READING, format="json").status_code == 400            # planned: refused
    record_upstream(b, User.objects.get(email="operator@gate.test"))
    assert op.patch(reverse("batch-detail", args=[b.id]), {"status": "active"}, format="json").status_code == 200   # start
    assert op.post(reverse("batch-readings", args=[b.id]), READING, format="json").status_code == 201
    assert qc.post(reverse("batch-samples", args=[b.id]), SAMPLE, format="json").status_code == 201
    assert op.patch(reverse("batch-detail", args=[b.id]), {"status": "paused"}, format="json").status_code == 200
    assert op.post(reverse("batch-readings", args=[b.id]), {**READING, "time_h": 3}, format="json").status_code == 201   # paused: still in the fermenter
    assert op.patch(reverse("batch-detail", args=[b.id]), {"status": "active"}, format="json").status_code == 200
    assert eng.patch(reverse("batch-detail", args=[b.id]), {"status": "completed"}, format="json").status_code == 200
    assert op.post(reverse("batch-readings", args=[b.id]), {**READING, "time_h": 4}, format="json").status_code == 400  # run over: locked


# ---- Reopening a finished batch: a reason is required, only the role with batch.reopen may do it, and the record is shown on the batch ----
@pytest.mark.parametrize("role,allowed", [("admin", True), ("engineer", False), ("operator", False), ("qc", False)])
def test_reopen_needs_the_permission_and_a_reason_and_is_recorded(role, allowed):
    from core.models import ActivityLog
    b = _batch(S.COMPLETED)
    c = _client(role)
    url = reverse("batch-detail", args=[b.id])
    r = c.patch(url, {"status": "active"}, format="json")
    assert r.status_code == (400 if allowed else 403), (role, r.content)           # allowed role: the missing reason is refused; others: no permission
    if allowed:
        assert "reason" in r.json()
        assert c.patch(url, {"status": "active", "reason": "  "}, format="json").status_code == 400
        assert c.patch(url, {"status": "active", "reason": "ab"}, format="json").status_code == 400
    b.refresh_from_db(); assert b.status == S.COMPLETED                              # nothing changed so far
    r = c.patch(url, {"status": "active", "reason": "Wrong end time was entered"}, format="json")
    if not allowed:
        assert r.status_code == 403
        assert not ActivityLog.objects.filter(action="batch_reopened").exists()
        return
    assert r.status_code == 200, r.content
    b.refresh_from_db(); assert b.status == S.ACTIVE
    row = ActivityLog.objects.get(action="batch_reopened")
    assert b.batch_code in row.text and "Wrong end time was entered" in row.text
    shown = c.get(url).json()["reopened"]                                            # who, when and why, on the batch itself
    assert shown["reason"] == "Wrong end time was entered" and shown["by"] and shown["at"]


def test_a_batch_that_was_never_reopened_says_so_and_other_steps_need_no_reason():
    b = _batch(S.PLANNED)
    c = _client("admin")
    assert c.get(reverse("batch-detail", args=[b.id])).json()["reopened"] is None
    done = _batch(S.ACTIVE)
    assert c.patch(reverse("batch-detail", args=[done.id]), {"status": "completed"}, format="json").status_code == 200   # completing needs no reason
