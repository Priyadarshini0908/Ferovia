"""Unit and integration tests for Ferovia core auth, roles, throttling, profile, and seed_demo."""

from io import StringIO

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from batches.models import Batch
from core.models import User, UserRole


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def users(db):
    admin = User.objects.create_user(
        email="admin@test.local",
        password="StrongPassword!123",
        full_name="Admin User",
        role=UserRole.ADMIN,
        is_staff=True,
        is_superuser=True,
    )
    operator = User.objects.create_user(
        email="operator@test.local",
        password="StrongPassword!123",
        full_name="Operator User",
        role=UserRole.OPERATOR,
    )
    viewer = User.objects.create_user(
        email="viewer@test.local",
        password="StrongPassword!123",
        full_name="Viewer User",
        role=UserRole.VIEWER,
    )
    return {"admin": admin, "operator": operator, "viewer": viewer}


@pytest.mark.django_db
def test_health_check(api_client):
    resp = api_client.get(reverse("health-check"))
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["status"] == "ok"


@pytest.mark.django_db
def test_register_assigns_viewer_role_even_if_admin_supplied(api_client):
    payload = {
        "email": "NewUser@Test.Local",
        "full_name": "New Scientist",
        "organization": "BioLab",
        "password": "ComplexPass!987",
        "password_confirm": "ComplexPass!987",
        "role": "admin",
    }
    resp = api_client.post(reverse("auth-register"), payload, format="json")
    assert resp.status_code == status.HTTP_201_CREATED
    assert resp.data["user"]["email"] == "newuser@test.local"
    assert resp.data["user"]["role"] == UserRole.VIEWER
    assert "access" in resp.data and "refresh" in resp.data


@pytest.mark.django_db
def test_register_password_mismatch_rejected(api_client):
    payload = {
        "email": "mismatch@test.local",
        "full_name": "Mismatch",
        "password": "ComplexPass!987",
        "password_confirm": "DifferentPass!987",
    }
    resp = api_client.post(reverse("auth-register"), payload, format="json")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_login_returns_jwt_and_user_info(api_client, users):
    resp = api_client.post(
        reverse("auth-login"),
        {"email": "operator@test.local", "password": "StrongPassword!123"},
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    assert "access" in resp.data
    assert "refresh" in resp.data
    assert resp.data["user"]["role"] == UserRole.OPERATOR


@pytest.mark.django_db
def test_refresh_and_logout_blacklist(api_client, users):
    login_resp = api_client.post(
        reverse("auth-login"),
        {"email": "viewer@test.local", "password": "StrongPassword!123"},
        format="json",
    )
    access = login_resp.data["access"]
    refresh = login_resp.data["refresh"]

    # Refresh rotates token and blacklists old refresh
    refresh_resp = api_client.post(reverse("auth-refresh"), {"refresh": refresh}, format="json")
    assert refresh_resp.status_code == status.HTTP_200_OK
    new_refresh = refresh_resp.data["refresh"]
    assert new_refresh != refresh

    # Reusing rotated old refresh fails
    reuse_resp = api_client.post(reverse("auth-refresh"), {"refresh": refresh}, format="json")
    assert reuse_resp.status_code == status.HTTP_401_UNAUTHORIZED

    # Logout blacklists current refresh
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    logout_resp = api_client.post(reverse("auth-logout"), {"refresh": new_refresh}, format="json")
    assert logout_resp.status_code == status.HTTP_200_OK

    # Refresh after logout fails
    post_logout_refresh = api_client.post(
        reverse("auth-refresh"), {"refresh": new_refresh}, format="json"
    )
    assert post_logout_refresh.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_login_rate_throttle_triggers_429(api_client, users, settings):
    # Default login throttle is 10/minute; make 11 failed attempts
    for _ in range(10):
        r = api_client.post(
            reverse("auth-login"),
            {"email": "viewer@test.local", "password": "WrongPassword!123"},
            format="json",
        )
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    throttled = api_client.post(
        reverse("auth-login"),
        {"email": "viewer@test.local", "password": "WrongPassword!123"},
        format="json",
    )
    assert throttled.status_code == status.HTTP_429_TOO_MANY_REQUESTS


@pytest.mark.django_db
def test_profile_view_and_update_cannot_escalate_role(api_client, users):
    api_client.force_authenticate(user=users["viewer"])
    get_resp = api_client.get(reverse("auth-profile"))
    assert get_resp.status_code == status.HTTP_200_OK
    assert get_resp.data["role"] == UserRole.VIEWER

    patch_resp = api_client.patch(
        reverse("auth-profile"),
        {"full_name": "Updated Viewer", "bio": "QA Reviewer", "role": "admin"},
        format="json",
    )
    assert patch_resp.status_code == status.HTTP_200_OK
    users["viewer"].refresh_from_db()
    assert users["viewer"].full_name == "Updated Viewer"
    assert users["viewer"].role == UserRole.VIEWER


@pytest.mark.django_db
def test_change_password(api_client, users):
    api_client.force_authenticate(user=users["operator"])
    bad_resp = api_client.post(
        reverse("auth-change-password"),
        {
            "old_password": "Incorrect!123",
            "new_password": "NewComplexPass!456",
            "new_password_confirm": "NewComplexPass!456",
        },
        format="json",
    )
    assert bad_resp.status_code == status.HTTP_400_BAD_REQUEST

    ok_resp = api_client.post(
        reverse("auth-change-password"),
        {
            "old_password": "StrongPassword!123",
            "new_password": "NewComplexPass!456",
            "new_password_confirm": "NewComplexPass!456",
        },
        format="json",
    )
    assert ok_resp.status_code == status.HTTP_200_OK
    users["operator"].refresh_from_db()
    assert users["operator"].check_password("NewComplexPass!456")


@pytest.mark.django_db
def test_admin_user_management_rbac(api_client, users):
    url = reverse("admin-users-list")
    detail_url = reverse("admin-users-detail", args=[users["viewer"].id])

    # Viewer and Operator forbidden
    for role_key in ("viewer", "operator"):
        api_client.force_authenticate(user=users[role_key])
        assert api_client.get(url).status_code == status.HTTP_403_FORBIDDEN
        assert api_client.patch(detail_url, {"role": "operator"}, format="json").status_code == status.HTTP_403_FORBIDDEN

    # Admin allowed
    api_client.force_authenticate(user=users["admin"])
    list_resp = api_client.get(url)
    assert list_resp.status_code == status.HTTP_200_OK
    assert list_resp.data["count"] == 3

    promote_resp = api_client.patch(detail_url, {"role": UserRole.OPERATOR}, format="json")
    assert promote_resp.status_code == status.HTTP_200_OK
    users["viewer"].refresh_from_db()
    assert users["viewer"].role == UserRole.OPERATOR


@pytest.mark.django_db
def test_seed_demo_requires_env_passwords(monkeypatch):
    monkeypatch.delenv("SEED_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("SEED_OPERATOR_PASSWORD", raising=False)
    monkeypatch.delenv("SEED_VIEWER_PASSWORD", raising=False)
    with pytest.raises(CommandError):
        call_command("seed_demo")


@pytest.mark.django_db
def test_seed_demo_creates_users_and_batches_idempotently(monkeypatch):
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "SeedAdminPass!123")
    monkeypatch.setenv("SEED_OPERATOR_PASSWORD", "SeedOpPass!123")
    monkeypatch.setenv("SEED_VIEWER_PASSWORD", "SeedViewPass!123")

    out = StringIO()
    call_command("seed_demo", stdout=out)
    assert User.objects.filter(role=UserRole.ADMIN).count() == 1
    assert User.objects.filter(role=UserRole.OPERATOR).count() == 1
    assert User.objects.filter(role=UserRole.VIEWER).count() == 1
    assert Batch.objects.count() == 22  # 8 demo batches + 2 golden reference batches x 7 organisms

    # Running a second time remains idempotent
    call_command("seed_demo", stdout=out)
    assert User.objects.count() == 3
    assert Batch.objects.count() == 22  # 8 demo batches + 2 golden reference batches x 7 organisms
