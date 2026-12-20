"""Tests for the Kinetic Simulator (RK4), AFIE, Alerts, AI recommendation + fallback, and OpenAPI."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from batches.models import Batch, BatchStatus
from core.models import User, UserRole
from core.testing import account
from intelligence.models import Alert, AlertCategory, AlertSeverity


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def intel_users(db):
    return {
        "operator": User.objects.create_user(
            email="i_operator@test.local",
            password="StrongPassword!123",
            full_name="Intel Operator",
            **account("allround"),
        ),
        "admin": User.objects.create_user(
            email="i_admin@test.local",
            password="StrongPassword!123",
            full_name="Intel Admin",
            role=UserRole.ADMIN,
        ),
        "viewer": User.objects.create_user(
            email="i_viewer@test.local",
            password="StrongPassword!123",
            full_name="Intel Viewer",
            **account("allround"),
        ),
    }


@pytest.fixture
def test_batch(intel_users):
    return Batch.objects.create(
        batch_code="FERM-INT-001",
        name="Simulator Reference",
        organism="Saccharomyces cerevisiae",
        status=BatchStatus.ACTIVE,
        target_temperature=30.0,
        current_temperature=33.5,
        target_ph=5.0,
        current_ph=5.9,
        dissolved_oxygen=18.0,
        substrate_concentration=40.0,
        biomass_concentration=2.0,
        product_yield=1.0,
        created_by=intel_users["operator"],
    )


@pytest.mark.django_db
def test_digital_twin_rk4_simulation_physics(api_client, intel_users, test_batch):
    api_client.force_authenticate(user=intel_users["viewer"])
    resp = api_client.post(
        reverse("digital-twin-simulate"),
        {
            "batch_id": test_batch.id,
            "mu_max": 0.4,
            "ks": 2.0,
            "y_xs": 0.5,
            "y_px": 0.3,
            "duration_hours": 12.0,
            "dt": 0.5,
        },
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.data
    assert len(data["time_hours"]) == 25
    assert data["biomass_X"][-1] > data["biomass_X"][0]
    assert data["substrate_S"][-1] < data["substrate_S"][0]
    assert data["product_P"][-1] > data["product_P"][0]
    assert data["summary"]["points"] == 25


@pytest.mark.django_db
def test_digital_twin_rejects_invalid_dt(api_client, intel_users):
    api_client.force_authenticate(user=intel_users["viewer"])
    resp = api_client.post(
        reverse("digital-twin-simulate"),
        {"duration_hours": 1.0, "dt": 2.0},
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_afie_rules_and_evaluate_with_rbac(api_client, intel_users, test_batch):
    no_ai = User.objects.create_user(email="i_qc@test.local", password="StrongPassword!123", full_name="QC", **account("qc"))
    api_client.force_authenticate(user=no_ai)
    rules_resp = api_client.get(reverse("afie-rules"))
    assert rules_resp.status_code == status.HTTP_200_OK
    assert len(rules_resp.data["rules"]) == 4

    # Viewer cannot evaluate at all (server-side), with or without persisting alerts
    for create in (False, True):
        denied = api_client.post(reverse("afie-evaluate"), {"batch_id": test_batch.id, "create_alerts": create}, format="json")
        assert denied.status_code == status.HTTP_403_FORBIDDEN

    # Operator and Admin can evaluate read-only
    for who in ("operator", "admin"):
        api_client.force_authenticate(user=intel_users[who])
        eval_resp = api_client.post(reverse("afie-evaluate"), {"batch_id": test_batch.id, "create_alerts": False}, format="json")
        assert eval_resp.status_code == status.HTTP_200_OK
        assert eval_resp.data["overall_status"] == "critical"
        assert eval_resp.data["findings_count"] >= 3

    # Operator can persist alerts
    api_client.force_authenticate(user=intel_users["operator"])
    op_resp = api_client.post(
        reverse("afie-evaluate"),
        {"batch_id": test_batch.id, "create_alerts": True},
        format="json",
    )
    assert op_resp.status_code == status.HTTP_200_OK
    assert len(op_resp.data["created_alert_ids"]) >= 3


@pytest.mark.django_db
def test_alerts_list_filter_unread_and_mark_read(api_client, intel_users, test_batch):
    a1 = Alert.objects.create(
        batch=test_batch,
        severity=AlertSeverity.CRITICAL,
        category=AlertCategory.TEMPERATURE,
        title="Temp critical",
        message="Temp too high",
        is_read=False,
    )
    a2 = Alert.objects.create(
        batch=test_batch,
        severity=AlertSeverity.INFO,
        category=AlertCategory.SYSTEM,
        title="Batch started",
        message="Started",
        is_read=True,
    )

    api_client.force_authenticate(user=intel_users["viewer"])
    list_resp = api_client.get(reverse("alert-list"), {"severity": "critical"})
    assert list_resp.status_code == status.HTTP_200_OK
    assert list_resp.data["count"] == 1
    assert list_resp.data["results"][0]["id"] == a1.id

    unread_resp = api_client.get(reverse("alert-unread-count"))
    assert unread_resp.status_code == status.HTTP_200_OK
    assert unread_resp.data["unread_count"] == 1

    # An employee without a designation cannot mark read
    plain = User.objects.create_user(email="i_plain@test.local", password="StrongPassword!123", full_name="Plain", **account("plain"))
    api_client.force_authenticate(user=plain)
    assert (
        api_client.post(reverse("alert-mark-read", args=[a1.id])).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Operator can mark read
    api_client.force_authenticate(user=intel_users["operator"])
    mark_resp = api_client.post(reverse("alert-mark-read", args=[a1.id]))
    assert mark_resp.status_code == status.HTTP_200_OK
    assert mark_resp.data["is_read"] is True
    assert a2.is_read is True

    assert api_client.get(reverse("alert-unread-count")).data["unread_count"] == 0


@pytest.mark.django_db
def test_ai_recommend_fallback_when_api_key_missing(api_client, intel_users, test_batch, settings):
    settings.ANTHROPIC_API_KEY = ""
    api_client.force_authenticate(user=intel_users["operator"])
    resp = api_client.post(
        reverse("ai-recommend"),
        {"batch_id": test_batch.id},
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["source"] == "fallback"
    assert resp.data["predicted_yield_gain_pct"] is None   # rule-based mode makes no numeric yield claim
    assert resp.data["risk_level"] == "high"
    assert len(resp.data["recommendations"]) >= 1


@pytest.mark.django_db
def test_ai_recommend_claude_success_and_error_fallback(api_client, intel_users, test_batch, settings):
    settings.ANTHROPIC_API_KEY = "test-placeholder-key"
    settings.ANTHROPIC_MODEL = "claude-3-5-sonnet-latest"
    api_client.force_authenticate(user=intel_users["operator"])

    fake_json = (
        '{"predicted_yield_gain_pct": 11.5, "risk_level": "medium", '
        '"summary": "Adjust cooling and sparge.", "recommendations": ["Lower temp to 30C"], '
        '"parameter_targets": {"temperature_c": 30.0, "ph": 5.0, "dissolved_oxygen_pct": 40.0, "recommended_substrate_g_l": 40.0}}'
    )
    mock_client = MagicMock()
    mock_client.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=fake_json)]
    )

    with patch("anthropic.Anthropic", return_value=mock_client):
        resp = api_client.post(reverse("ai-recommend"), {"batch_id": test_batch.id}, format="json")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["source"] == "claude"
    assert resp.data["predicted_yield_gain_pct"] == 11.5

    # Error falls back safely
    mock_client.messages.create.side_effect = RuntimeError("Network timeout")
    with patch("anthropic.Anthropic", return_value=mock_client):
        fb_resp = api_client.post(reverse("ai-recommend"), {"batch_id": test_batch.id}, format="json")
    assert fb_resp.status_code == status.HTTP_200_OK
    assert fb_resp.data["source"] == "fallback"


@pytest.mark.django_db
def test_openapi_schema_and_docs_endpoints(api_client):
    schema_resp = api_client.get(reverse("schema"))
    assert schema_resp.status_code == status.HTTP_200_OK
    assert b"Ferovia (FermentIQ) API" in schema_resp.content

    docs_resp = api_client.get(reverse("swagger-ui"))
    assert docs_resp.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_ai_recommend_rbac_viewer_403_operator_admin_200(api_client, intel_users, test_batch, settings):
    settings.ANTHROPIC_API_KEY = ""
    no_ai = User.objects.create_user(email="i_qc@test.local", password="StrongPassword!123", full_name="QC", **account("qc"))
    api_client.force_authenticate(user=no_ai)
    assert api_client.post(reverse("ai-recommend"), {"batch_id": test_batch.id}, format="json").status_code == status.HTTP_403_FORBIDDEN
    for who in ("operator", "admin"):
        api_client.force_authenticate(user=intel_users[who])
        assert api_client.post(reverse("ai-recommend"), {"batch_id": test_batch.id}, format="json").status_code == status.HTTP_200_OK
    api_client.force_authenticate(user=None)
    assert api_client.post(reverse("ai-recommend"), {}, format="json").status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_afie_evaluate_unauthenticated_401(api_client):
    assert api_client.post(reverse("afie-evaluate"), {}, format="json").status_code == status.HTTP_401_UNAUTHORIZED
