"""Downstream steps, the yield cascade, final product QC, sample rejection, the Release gate and the traceability chain."""
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus as S, Sample
from core.models import User
from core.testing import account, record_upstream

pytestmark = pytest.mark.django_db
_n = iter(range(1, 10_000))


def _client(kind):
    user = User.objects.filter(email=f"{kind}@ds.test").first() or User.objects.create_user(
        email=f"{kind}@ds.test", password="Existing#Pass123", full_name=f"{kind} person", **account(kind))
    c = APIClient()
    c.force_authenticate(user)
    return c


def _running(volume=5):
    b = Batch.objects.create(batch_code=f"DS-{next(_n):04d}", name="ds", organism="Saccharomyces cerevisiae", status=S.PLANNED, volume_liters=volume)
    record_upstream(b)
    b.status = S.ACTIVE
    b.save()
    # titre 12 g/L at the last sample -> 60 g in a 5 L vessel
    Sample.objects.create(batch=b, time_h=0, biomass_g_l=0.5, substrate_g_l=50, product_g_l=0)
    Sample.objects.create(batch=b, time_h=24, biomass_g_l=6, substrate_g_l=20, product_g_l=12)
    return b


def _in_downstream(**kw):
    b = _running(**kw)
    assert _client("engineer").patch(reverse("batch-detail", args=[b.id]), {"status": "completed"}, format="json").status_code == 200
    assert _client("operator").patch(reverse("batch-detail", args=[b.id]), {"status": "downstream"}, format="json").status_code == 200
    b.refresh_from_db()
    return b


def _step(client, b, kind, i, o, **extra):
    return client.put(reverse("batch-downstream-step", args=[b.id, kind]), {"input_g": i, "output_g": o, **extra}, format="json")


def _all_steps(b, op=None):
    op = op or _client("operator")
    for kind, i, o in (("harvest", 60, 57), ("separation", 57, 50), ("purification", 50, 30), ("formulation", 30, 28.5)):
        assert _step(op, b, kind, i, o).status_code == 200, kind


def _snap(b, client=None):
    return (client or _client("qc")).get(reverse("batch-downstream", args=[b.id])).json()


def test_the_cascade_starts_from_the_frozen_titre_and_calculates_every_yield():
    b = _in_downstream()
    d = _snap(b)
    assert d["fermentation"]["quantity_g"] == 60.0 and d["fermentation"]["titre_g_l"] == 12.0
    assert d["overall_recovery_pct"] is None and d["complete"] is False          # nothing is made up for steps that have not happened
    _all_steps(b)
    d = _snap(b)
    assert [s["yield_pct"] for s in d["steps"]] == [95.0, 87.72, 60.0, 95.0]
    assert [round(x["quantity_g"], 1) for x in d["stages"]] == [60.0, 57.0, 50.0, 30.0, 28.5]
    assert d["overall_recovery_pct"] == 47.5 and d["final_product_g"] == 28.5 and d["complete"] is True
    assert all(s["operator"] == "operator person" and s["recorded_at"] for s in d["steps"])


def test_impossible_quantities_are_refused():
    b = _in_downstream()
    op = _client("operator")
    assert _step(op, b, "harvest", 60, 61).status_code == 400                      # more out than in: yield > 100 %
    assert _step(op, b, "harvest", 61, 50).status_code == 400                      # more than the fermenter held
    assert _step(op, b, "separation", 50, 40).status_code == 400                   # harvest not recorded yet
    assert _step(op, b, "harvest", 60, 57).status_code == 200
    assert _step(op, b, "separation", 58, 50).status_code == 400                   # more than harvest delivered
    assert _step(op, b, "separation", 57, 50).status_code == 200
    assert _step(op, b, "harvest", 60, 40).status_code == 400                      # would leave less than separation already took in
    assert _step(op, b, "polishing", 1, 1).status_code == 400                      # unknown step
    assert _step(op, b, "harvest", 0, 0).status_code == 400


def test_only_the_operator_records_downstream_and_only_in_downstream():
    b = _in_downstream()
    for kind in ("qc", "engineer", "plain"):
        assert _step(_client(kind), b, "harvest", 60, 57).status_code == 403, kind
    assert _step(_client("operator"), b, "harvest", 60, 57).status_code == 200
    running = _running()
    r = _step(_client("operator"), running, "harvest", 60, 57)
    assert r.status_code == 400 and "Downstream" in str(r.json())


def test_sample_rejection_needs_a_reason_and_replaces_a_verification():
    b = _in_downstream()
    s = b.samples.first()
    qc = _client("qc")
    assert qc.post(reverse("batch-sample-verify", args=[b.id, s.id])).status_code == 200
    url = reverse("batch-sample-reject", args=[b.id, s.id])
    assert qc.post(url, {}, format="json").status_code == 400 and qc.post(url, {"reason": "  "}, format="json").status_code == 400
    for kind in ("operator", "engineer", "admin", "plain"):
        assert _client(kind).post(url, {"reason": "contaminated"}, format="json").status_code == 403, kind
    r = qc.post(url, {"reason": "Contaminated plate"}, format="json")
    assert r.status_code == 200
    d = r.json()
    assert d["qc_verified"] is False and d["qc_rejected"] is True and d["qc_reject_reason"] == "Contaminated plate" and d["qc_rejected_by"] == "qc person"
    assert qc.post(reverse("batch-sample-verify", args=[b.id, s.id])).status_code == 200   # a new decision replaces the old one
    s.refresh_from_db()
    assert s.qc_verified and not s.qc_rejected


def test_changing_a_measured_value_clears_a_rejection_like_a_verification():
    b = _running()
    s = b.samples.last()
    s.qc_rejected_at, s.qc_reject_reason, s.qc_rejected_by_name = s.created_at, "bad", "x"
    s.save()
    s.product_g_l = 11
    s.save()
    s.refresh_from_db()
    assert not s.qc_rejected and s.qc_reject_reason == ""


def test_a_rejected_sample_no_longer_feeds_the_live_kpis():
    b = _running()
    assert _client("qc").post(reverse("batch-sample-reject", args=[b.id, b.samples.last().id]), {"reason": "Pipetting error"}, format="json").status_code == 200
    from batches import science
    assert science.batch_kpis(b)["titre"] != 12.0


def test_release_is_gated_on_samples_steps_and_product_qc():
    b = _in_downstream()
    qc = _client("qc")
    rel = lambda c: c.patch(reverse("batch-detail", args=[b.id]), {"status": "released"}, format="json")   # noqa: E731
    r = rel(qc)
    assert r.status_code == 400
    blockers = r.json()["blocked_by"]
    assert any("sample" in x for x in blockers) and any("downstream step" in x for x in blockers) and any("product QC" in x for x in blockers)
    d = _snap(b)
    assert d["ready_to_release"] is False and d["release_blockers"] == blockers
    s1, s2 = b.samples.all()
    assert qc.post(reverse("batch-sample-verify", args=[b.id, s1.id])).status_code == 200
    assert qc.post(reverse("batch-sample-reject", args=[b.id, s2.id]), {"reason": "Out of calibration"}, format="json").status_code == 200
    assert not any("sample" in x for x in _snap(b)["release_blockers"])          # verified or rejected: both count as decided
    _all_steps(b)
    assert rel(qc).status_code == 400                                             # product QC still missing
    pq = reverse("batch-product-qc", args=[b.id])
    for kind in ("operator", "engineer", "admin", "plain"):
        assert _client(kind).put(pq, {"purity_pct": 98.5, "potency_value": 1200}, format="json").status_code == 403, kind
    assert qc.put(pq, {"purity_pct": 101, "potency_value": 5}, format="json").status_code == 400
    assert qc.put(pq, {"purity_pct": 98.5, "potency_value": 1200, "potency_unit": "IU/mg"}, format="json").status_code == 200
    assert _snap(b)["ready_to_release"] is True
    for kind in ("operator", "engineer", "admin", "plain"):                       # segregation of duties: only QC releases
        assert rel(_client(kind)).status_code == 403, kind
    r = rel(qc)
    assert r.status_code == 200 and r.json()["status"] == "released"
    d = _snap(b)
    assert d["released"] is True and d["released_by"] == "qc person" and d["released_at"]


def test_released_is_final_and_nothing_downstream_changes_afterwards():
    b = _in_downstream()
    qc = _client("qc")
    _all_steps(b)
    for s in b.samples.all():
        qc.post(reverse("batch-sample-verify", args=[b.id, s.id]))
    qc.put(reverse("batch-product-qc", args=[b.id]), {"purity_pct": 99, "potency_value": 10}, format="json")
    assert qc.patch(reverse("batch-detail", args=[b.id]), {"status": "released"}, format="json").status_code == 200
    assert _client("admin").patch(reverse("batch-detail", args=[b.id]), {"status": "active"}, format="json").status_code == 400
    assert _client("admin").patch(reverse("batch-detail", args=[b.id]), {"status": "downstream"}, format="json").status_code == 400
    assert _step(_client("operator"), b, "harvest", 60, 50).status_code == 400
    assert qc.put(reverse("batch-product-qc", args=[b.id]), {"purity_pct": 50, "potency_value": 1}, format="json").status_code == 400
    assert qc.post(reverse("batch-sample-reject", args=[b.id, b.samples.first().id]), {"reason": "too late"}, format="json").status_code == 400


def test_admin_can_send_a_downstream_batch_back_to_completed_and_the_steps_survive():
    b = _in_downstream()
    _step(_client("operator"), b, "harvest", 60, 57)
    assert _client("admin").patch(reverse("batch-detail", args=[b.id]), {"status": "completed", "reason": "reopened for a test"}, format="json").status_code == 200
    assert b.downstream_steps.count() == 1


def test_trace_follows_product_to_downstream_to_batch_to_seed_to_media_lots_to_strain():
    parent = _running()
    b = Batch.objects.create(batch_code="DS-CHILD", name="child", organism="Saccharomyces cerevisiae", status=S.PLANNED, volume_liters=5)
    record_upstream(b)
    b.seed_train.parent_batch = parent
    b.seed_train.save()
    b.status = S.ACTIVE
    b.save()
    Sample.objects.create(batch=b, time_h=0, substrate_g_l=50, product_g_l=0)
    Sample.objects.create(batch=b, time_h=20, substrate_g_l=20, product_g_l=10)
    assert _client("engineer").patch(reverse("batch-detail", args=[b.id]), {"status": "completed"}, format="json").status_code == 200
    assert _client("operator").patch(reverse("batch-detail", args=[b.id]), {"status": "downstream"}, format="json").status_code == 200
    _step(_client("operator"), b, "harvest", 50, 45)
    t = _client("qc").get(reverse("batch-trace", args=[b.id])).json()
    assert [n["type"] for n in t["chain"]] == ["product", "downstream", "batch", "seed", "media", "strain"]
    seed = t["chain"][3]
    assert seed["parent_batch"]["batch_code"] == parent.batch_code and seed["ref"] == {"kind": "batch", "batch_id": parent.id, "tab": "overview"}
    assert seed["genealogy"][0]["batch_id"] == parent.id
    media = t["chain"][4]
    assert media["lots"] and all(l["lot_number"] and l["ref"]["kind"] == "lot" for l in media["lots"])
    assert parent.batch_code in media["lots"][0]["also_used_in"]                  # the same lot went into the parent batch: lot recall view
    assert t["chain"][5]["cell_bank_id"] and t["chain"][5]["ref"]["kind"] == "cellbank"
    assert t["chain"][0]["ref"]["batch_id"] == b.id and t["chain"][1]["steps"][0]["yield_pct"] == 90.0
    assert t["chain"][1]["overall_recovery_pct"] is None                          # not all steps recorded: no invented number


def test_trace_marks_what_was_never_recorded_instead_of_inventing_it():
    b = Batch.objects.create(batch_code="DS-BARE", name="bare", organism="Yeast", status=S.COMPLETED, volume_liters=5)
    t = _client("qc").get(reverse("batch-trace", args=[b.id])).json()
    assert {n["type"] for n in t["chain"] if n.get("missing")} == {"seed", "media", "strain"}


def test_the_report_carries_the_cascade_and_the_trace():
    b = _in_downstream()
    _all_steps(b)
    r = _client("qc").get(reverse("batch-report", args=[b.id]))
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    import io
    try:
        from pypdf import PdfReader
    except ImportError:
        pytest.skip("pypdf not installed")
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "Downstream" in text and "47.5" in text and "Traceability" in text and "LOT-" in text


def test_lifecycle_describe_lists_the_release_gate_reasons():
    b = _in_downstream()
    d = _client("qc").get(reverse("batch-lifecycle", args=[b.id])).json()
    nxt = {n["to"]: n for n in d["next"]} if "next" in d else {}
    assert nxt.get("released") and nxt["released"]["blocked_by"]


def test_seed_demo_has_a_downstream_batch_and_a_fully_released_one(monkeypatch):
    from django.core.management import call_command

    for var in ("SEED_ADMIN_PASSWORD", "SEED_OPERATOR_PASSWORD", "SEED_VIEWER_PASSWORD"):
        monkeypatch.setenv(var, "Seed#Password123")
    call_command("seed_demo", verbosity=0)
    call_command("seed_demo", verbosity=0)                       # runs on every deploy: no duplicates, still consistent
    from batches import downstream
    mid = Batch.objects.get(batch_code="FERM-2026-009")
    assert mid.status == S.DOWNSTREAM and mid.downstream_steps.count() == 2
    assert downstream.release_blockers(mid)                      # samples undecided, two steps and product QC still open
    done = Batch.objects.get(batch_code="FERM-2026-010")
    assert done.status == S.RELEASED and done.released_by_name and done.downstream_steps.count() == 4
    assert downstream.release_blockers(done) == []               # the seeded release satisfies its own gate
    c = downstream.cascade(done)
    assert c["complete"] and 0 < c["overall_recovery_pct"] < 100
    assert all(s.yield_pct <= 100 for s in done.downstream_steps.all())
    assert [n["type"] for n in downstream.trace(done)["chain"]] == ["product", "downstream", "batch", "seed", "media", "strain"]
    assert not any(n.get("missing") for n in downstream.trace(done)["chain"])
