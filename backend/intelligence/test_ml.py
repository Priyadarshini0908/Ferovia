"""/api/ml/predict/ : permission, validation, sensible answers, graceful failure; and the feature code the trainer shares."""

import json
import math

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus, Organism, Reading, Sample
from core.models import User
from core.testing import account
from intelligence import ml_features as F
from intelligence import ml_service

pytestmark = pytest.mark.django_db
PW = "MlPass!12345"
PLAN = {"organism": "Saccharomyces cerevisiae", "s0": 50, "x0": 1, "temperature": 30, "duration_hours": 24}


def _client(kind):
    u = User.objects.filter(email=f"{kind}@ml.test").first() or User.objects.create_user(email=f"{kind}@ml.test", password=PW, full_name=kind, **account(kind))
    c = APIClient()
    c.force_authenticate(u)
    return c


@pytest.fixture(autouse=True)
def _organisms():
    # migrations seed the presets; make sure the test database has them
    assert Organism.objects.filter(name__iexact="Saccharomyces cerevisiae").exists()


def _batch(samples=((0, 1.0, 40.0, 0.0), (12, 6.0, 15.0, 8.0), (24, 9.0, 3.0, 17.0)), temp=30.0):
    b = Batch.objects.create(batch_code=f"ML-{Batch.objects.count() + 1}", name="m", organism="Saccharomyces cerevisiae", status=BatchStatus.ACTIVE, volume_liters=5,
                             current_temperature=temp, target_temperature=30, current_ph=5, target_ph=5, dissolved_oxygen=40)
    for t, x, s, p in samples:
        Sample.objects.create(batch=b, time_h=t, biomass_g_l=x, substrate_g_l=s, product_g_l=p)
        Reading.objects.create(batch=b, time_h=t, temperature_c=temp, ph=5, do_pct=40)
    return b


def test_permission_follows_ai_recommend():
    url = reverse("ml-predict")
    assert APIClient().post(url, PLAN, format="json").status_code == 401
    for kind, ok in (("admin", True), ("engineer", True), ("operator", False), ("qc", False), ("plain", False)):
        status = _client(kind).post(url, PLAN, format="json").status_code
        assert (status == 200) == ok, (kind, status)


def test_planned_run_gives_finite_positive_predictions_with_ranges_and_notes():
    r = _client("engineer").post(reverse("ml-predict"), PLAN, format="json")
    assert r.status_code == 200
    p = r.data["predictions"]
    assert p["titre_g_l"] > 0 and math.isfinite(p["titre_g_l"]) and p["titre_range_g_l"][0] <= p["titre_range_g_l"][1]
    assert 0 < p["yp_s_g_g"] and p["yp_s_range_g_g"][0] <= p["yp_s_range_g_g"][1]
    assert r.data["anomaly"] is None and r.data["observed"] is None
    assert r.data["model"]["version"] and any("surrogate" in n for n in r.data["notes"])
    assert set(r.data["inputs"]) == set(F.FEATURES)


def test_more_substrate_gives_more_product():
    c = _client("engineer")
    lo = c.post(reverse("ml-predict"), {**PLAN, "s0": 20}, format="json").data["predictions"]["titre_g_l"]
    hi = c.post(reverse("ml-predict"), {**PLAN, "s0": 90}, format="json").data["predictions"]["titre_g_l"]
    assert hi > lo


@pytest.mark.parametrize("body,field", [
    ({}, "detail"), ({**PLAN, "organism": "Nonexistent bug"}, "organism"), ({**PLAN, "s0": -1}, "s0"), ({**PLAN, "duration_hours": 100000}, "duration_hours"),
    ({"organism": "Escherichia coli", "s0": 10}, "detail"),
])
def test_bad_requests_are_400_not_500(body, field):
    r = _client("engineer").post(reverse("ml-predict"), body, format="json")
    assert r.status_code == 400 and field in r.data


def test_batch_with_samples_is_predicted_and_checked_for_anomalies():
    b = _batch()
    r = _client("engineer").post(reverse("ml-predict"), {"batch_id": b.id}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["observed"]["titre"] == 17.0 and r.data["observed"]["yp_s"] == pytest.approx(17 / 37, rel=1e-6)
    a = r.data["anomaly"]
    assert set(a) >= {"is_anomaly", "score", "threshold", "titre_observed_over_predicted", "yp_s_observed_over_predicted"} and isinstance(a["is_anomaly"], bool)
    assert "batch" in r.data["inputs_source"]


def test_an_absurd_batch_scores_as_more_unusual_than_a_plausible_one():
    c = _client("engineer")
    plausible = c.post(reverse("ml-predict"), {"batch_id": _batch().id}, format="json").data["anomaly"]["score"]
    absurd = c.post(reverse("ml-predict"), {"batch_id": _batch(samples=((0, 1.0, 40.0, 0.0), (24, 1.0, 39.0, 120.0))).id}, format="json").data["anomaly"]
    assert absurd["score"] < plausible
    assert absurd["is_anomaly"] is True


def test_batch_without_enough_data_is_a_clear_400():
    b = _batch(samples=((0, 1.0, 40.0, 0.0),))
    r = _client("engineer").post(reverse("ml-predict"), {"batch_id": b.id}, format="json")
    assert r.status_code == 400 and "two lab samples" in r.data["detail"]
    assert _client("engineer").post(reverse("ml-predict"), {"batch_id": 99999}, format="json").status_code == 404


def test_missing_model_file_is_a_503_and_nothing_else_breaks(monkeypatch, tmp_path):
    monkeypatch.setattr(ml_service, "MODEL_FILE", tmp_path / "nope.joblib")
    monkeypatch.setattr(ml_service, "_bundle", None)
    c = _client("engineer")
    r = c.post(reverse("ml-predict"), PLAN, format="json")
    assert r.status_code == 503 and "not available" in r.data["detail"]
    assert c.get(reverse("batch-list")).status_code == 200


def test_the_model_file_matches_the_code_and_the_metrics_are_honest_numbers():
    b = ml_service.load()
    assert b["features"] == F.FEATURES and b["anomaly_features"] == F.ANOMALY_FEATURES
    m = json.loads((ml_service.MODEL_DIR / "metrics.json").read_text(encoding="utf-8"))
    for name in F.TARGETS:
        h = m["holdout"][name]["vs_noisy_test_labels"]
        assert h["r2"] <= 1 and h["mae"] >= 0 and h["rmse"] >= h["mae"] - 1e-9
    assert m["real_batches_external_check"]["n_batches"] >= 1 and "SYNTHETIC" in m["real_batches_external_check"]["note"]


def test_feature_helpers():
    assert F.temp_position(30, 10, 30, 42) == 0 and F.temp_position(42, 10, 30, 42) == 1 and F.temp_position(10, 10, 30, 42) == -1
    v = F.anomaly_vector(10, 0.4, 10, 0.4, 0.0)
    assert v == pytest.approx([0.0, 0.0, 0.0])
    assert F.anomaly_vector(20, 0.4, 10, 0.4, 0)[0] > 0 > F.anomaly_vector(5, 0.4, 10, 0.4, 0)[0]
    with pytest.raises(KeyError):
        F.vector({"s0": 1})


def test_the_model_card_quotes_the_scores_in_the_metrics_file():
    from pathlib import Path

    m = json.loads((ml_service.MODEL_DIR / "metrics.json").read_text(encoding="utf-8"))
    card = (Path(__file__).resolve().parents[2] / "docs" / "ML_MODEL.md").read_text(encoding="utf-8")
    for name in F.TARGETS:
        assert f"{m['holdout'][name]['vs_noisy_test_labels']['r2']:.4f}" in card
        assert f"{m['leave_one_organism_out'][name]['r2_mean']:.2f}".replace("-", "−") in card
    ext = m["real_batches_external_check"]
    assert f"{ext['titre']['r2']:.2f}".replace("-", "−") in card and f"{ext['yp_s']['r2']:.2f}".replace("-", "−") in card


def test_a_temperature_outside_the_growth_range_is_flagged_as_extrapolation():
    r = _client("engineer").post(reverse("ml-predict"), {**PLAN, "temperature": 70}, format="json")
    assert r.status_code == 200
    assert any("extrapolation" in n for n in r.data["notes"])


@pytest.mark.parametrize("key,value", [("s0", 0.05), ("s0", 1001), ("x0", 0.0001), ("x0", 501), ("duration_hours", 0.1)])
def test_inputs_outside_the_range_the_model_was_trained_on_are_refused(key, value):
    r = _client("engineer").post(reverse("ml-predict"), {**PLAN, key: value}, format="json")
    assert r.status_code == 400, (key, value, r.content)


def test_a_batch_without_an_organism_preset_cannot_be_predicted():
    b = _batch()
    b.organism = "Unlisted mystery bug"
    b.organism_ref = None
    b.save()
    assert b.organism_ref is None
    r = _client("engineer").post(reverse("ml-predict"), {"batch_id": b.id}, format="json")
    assert r.status_code == 400
