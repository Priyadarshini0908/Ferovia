"""The batch lifecycle: Planned -> Prepared -> Running -> Completed -> Downstream -> Released, enforced on the server."""
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from batches import lifecycle
from batches.models import Batch, BatchStatus as S, Sample
from core.models import User
from core.testing import account, record_upstream

pytestmark = pytest.mark.django_db


def _client(kind):
    user = User.objects.filter(email=f"{kind}@lc.test").first() or User.objects.create_user(
        email=f"{kind}@lc.test", password="Existing#Pass123", full_name=f"{kind} person", **account(kind))
    c = APIClient()
    c.force_authenticate(user)
    return c


_n = iter(range(1, 10_000))


def _batch(status=S.PLANNED):
    return Batch.objects.create(batch_code=f"LC-{next(_n):04d}", name="lifecycle", organism="Saccharomyces cerevisiae", status=status, volume_liters=5)


def _ready(status=S.PLANNED):
    """A batch with the whole upstream checklist on file, so it may be prepared and started."""
    batch = _batch(status)
    record_upstream(batch)
    return batch


def _move(client, batch, to):
    return client.patch(reverse("batch-detail", args=[batch.id]), {"status": to, "reason": "test: reopened on purpose"}, format="json")   # the reason is only read when a finished batch is reopened


# ---- the table itself --------------------------------------------------------------------------------------------

def test_the_stepper_is_the_six_stages_in_order():
    assert [s.value for s in lifecycle.STEPPER] == ["planned", "prepared", "active", "completed", "downstream", "released"]
    assert S.ACTIVE.label == "Running"


@pytest.mark.parametrize("frm,to", [
    (S.PLANNED, S.COMPLETED), (S.PLANNED, S.RELEASED), (S.PREPARED, S.COMPLETED), (S.ACTIVE, S.DOWNSTREAM),
    (S.ACTIVE, S.RELEASED), (S.COMPLETED, S.RELEASED), (S.COMPLETED, S.PLANNED), (S.RELEASED, S.DOWNSTREAM),
    (S.RELEASED, S.COMPLETED), (S.RELEASED, S.ACTIVE), (S.ABORTED, S.ACTIVE), (S.DOWNSTREAM, S.ACTIVE),
])
def test_steps_that_skip_ahead_or_go_back_are_refused_for_everyone(frm, to):
    who = _client("qc" if to == S.RELEASED else "admin")      # someone who may take that kind of step: only the batch state is wrong
    batch = _batch(frm)
    r = _move(who, batch, to)
    assert r.status_code == 400, (frm, to, r.content)
    assert "cannot go from" in r.json()["status"][0]
    batch.refresh_from_db()
    assert batch.status == frm


# ---- who may take which step (server side, not only in the UI) ----------------------------------------------------

def test_the_operator_prepares_starts_pauses_and_aborts_but_cannot_complete():
    op = _client("operator")
    batch = _ready()
    assert _move(op, batch, S.PREPARED).status_code == 200
    assert _move(op, batch, S.ACTIVE).status_code == 200
    assert _move(op, batch, S.PAUSED).status_code == 200
    assert _move(op, batch, S.ACTIVE).status_code == 200
    assert _move(op, batch, S.COMPLETED).status_code == 403          # the Engineer completes


def test_the_engineer_completes_a_running_batch_but_does_not_start_it():
    eng = _client("engineer")
    assert _move(eng, _ready(S.PREPARED), S.ACTIVE).status_code == 403
    running = _batch(S.ACTIVE)
    assert _move(eng, running, S.COMPLETED).status_code == 200
    running.refresh_from_db()
    assert running.status == S.COMPLETED


def test_downstream_is_started_by_the_operator_and_released_only_with_the_release_right():
    batch = _batch(S.COMPLETED)
    assert _move(_client("engineer"), batch, S.DOWNSTREAM).status_code == 403
    assert _move(_client("qc"), batch, S.DOWNSTREAM).status_code == 403
    assert _move(_client("operator"), batch, S.DOWNSTREAM).status_code == 200
    assert _move(_client("operator"), batch, S.RELEASED).status_code == 403
    assert _move(_client("engineer"), batch, S.RELEASED).status_code == 403
    r = _move(_client("qc"), batch, S.RELEASED)                            # the right alone is not enough: the release gate must be met
    assert r.status_code == 400 and r.json()["blocked_by"]


def test_segregation_of_duties_the_admin_can_never_release_or_verify():
    admin = _client("admin")
    batch = _batch(S.DOWNSTREAM)
    r = _move(admin, batch, S.RELEASED)
    assert r.status_code == 403 and "batch.release" in r.json()["detail"]


def test_only_the_admin_reopens_and_a_released_batch_is_final():
    done, down = _batch(S.COMPLETED), Batch.objects.create(batch_code="LC-D", name="d", organism="x", status=S.DOWNSTREAM)
    for kind in ("engineer", "operator", "qc"):
        assert _move(_client(kind), done, S.ACTIVE).status_code == 403
        assert _move(_client(kind), down, S.COMPLETED).status_code == 403
    admin = _client("admin")
    assert _move(admin, done, S.ACTIVE).status_code == 200
    assert _move(admin, down, S.COMPLETED).status_code == 200
    final = Batch.objects.create(batch_code="LC-F", name="f", organism="x", status=S.RELEASED)
    for to in (S.DOWNSTREAM, S.COMPLETED, S.ACTIVE, S.PLANNED):
        assert _move(admin, final, to).status_code == 400


# ---- locking and KPI freezing ------------------------------------------------------------------------------------

def test_data_stays_locked_and_kpis_frozen_through_downstream_until_reopened():
    batch = _batch(S.ACTIVE)
    Sample.objects.create(batch=batch, time_h=0, biomass_g_l=1, substrate_g_l=20, product_g_l=0)
    Sample.objects.create(batch=batch, time_h=10, biomass_g_l=5, substrate_g_l=5, product_g_l=6)
    assert _move(_client("engineer"), batch, S.COMPLETED).status_code == 200
    batch.refresh_from_db()
    assert batch.kpi_snapshot and batch.kpi_snapshot["titre"] == 6.0
    assert _move(_client("operator"), batch, S.DOWNSTREAM).status_code == 200
    batch.refresh_from_db()
    assert batch.kpi_snapshot is not None                                   # still frozen in Downstream
    qc = _client("qc")
    r = qc.post(reverse("batch-samples", args=[batch.id]), {"time_h": 12, "biomass_g_l": 5}, format="json")
    assert r.status_code == 400 and "Reopen" in r.content.decode()           # no new samples after the run
    assert _move(_client("admin"), batch, S.COMPLETED).status_code == 200
    batch.refresh_from_db()
    assert batch.kpi_snapshot is not None                                   # Completed again: still frozen
    assert _move(_client("admin"), batch, S.ACTIVE).status_code == 200
    batch.refresh_from_db()
    assert batch.kpi_snapshot is None                                       # reopened: live again


# ---- gates and the stepper endpoint -----------------------------------------------------------------------------

def test_a_gate_blocks_the_step_with_its_reasons_and_the_endpoint_says_so(monkeypatch):
    monkeypatch.setitem(lifecycle._GATES, S.ACTIVE, [lambda b: ["media record missing"]])
    monkeypatch.setitem(lifecycle._GATES, S.PREPARED, [lambda b: ["media record missing"]])
    batch = _batch()
    op = _client("operator")
    r = _move(op, batch, S.ACTIVE)
    assert r.status_code == 400
    assert r.json()["blocked_by"] == ["media record missing"] and "Cannot move to Running yet" in r.json()["status"][0]
    info = op.get(reverse("batch-lifecycle", args=[batch.id])).json()
    to_running = next(n for n in info["next"] if n["to"] == "active")
    assert to_running["permitted"] is True and to_running["blocked_by"] == ["media record missing"]


def test_lifecycle_endpoint_describes_the_stepper_for_the_current_user():
    batch = _batch(S.ACTIVE)
    info = _client("engineer").get(reverse("batch-lifecycle", args=[batch.id])).json()
    assert info["status"] == "active" and info["label"] == "Running" and info["step_index"] == 2
    assert [s["label"] for s in info["steps"]] == ["Planned", "Prepared", "Running", "Completed", "Downstream", "Released"]
    nxt = {n["to"]: n for n in info["next"]}
    assert nxt["completed"]["permitted"] is True and nxt["paused"]["permitted"] is False and nxt["aborted"]["permitted"] is False
    assert _client("plain").get(reverse("batch-lifecycle", args=[batch.id])).status_code == 200


def test_new_batches_can_only_be_created_planned_or_as_imported_history():
    op, eng = _client("operator"), _client("engineer")
    body = {"batch_code": "LC-N", "name": "n", "organism": "Saccharomyces cerevisiae", "volume_liters": 5}
    for st in (S.PREPARED, S.DOWNSTREAM, S.RELEASED):
        r = _client("allround").post(reverse("batch-list"), {**body, "batch_code": f"LC-{st}", "status": st}, format="json")
        assert r.status_code in (400, 403), (st, r.content)
    assert eng.post(reverse("batch-list"), body, format="json").status_code == 201
    assert op.post(reverse("batch-list"), {**body, "batch_code": "LC-X"}, format="json").status_code == 403    # operators do not plan


def test_someone_who_may_never_take_a_step_gets_403_even_when_the_step_is_illegal_for_the_batch():
    batch = _batch(S.PLANNED)           # Planned -> Completed does not exist, and the Operator could never complete a batch anyway
    assert _move(_client("operator"), batch, S.COMPLETED).status_code == 403
    assert _move(_client("qc"), batch, S.COMPLETED).status_code == 403
    assert _move(_client("engineer"), batch, S.COMPLETED).status_code == 400      # may complete in general, but not from Planned
