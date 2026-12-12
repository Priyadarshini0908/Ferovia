"""Profile fields and who may change what (role-based UI relies on these server rules)."""

import pytest
from django.urls import reverse
from rest_framework import status

from core.models import UserRole
from core.permissions import ROLE_CAPABILITIES
from core.tests import api_client, clear_throttle_cache, users  # noqa: F401  (shared fixtures)

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("who", ["viewer", "operator", "admin"])
def test_user_edits_own_contact_fields_but_not_employee_id_or_role(api_client, users, who):
    u = users[who]
    u.employee_id = "FRV-9"; u.save()
    api_client.force_authenticate(user=u)
    r = api_client.patch(reverse("auth-profile"), {
        "full_name": "New Name", "phone": "+1 555 010 9999", "designation": "Analyst", "department": "QA",
        "employee_id": "HACK-1", "role": "admin", "is_active": False,
    }, format="json")
    assert r.status_code == status.HTTP_200_OK
    u.refresh_from_db()
    assert (u.full_name, u.phone, u.designation, u.department) == ("New Name", "+1 555 010 9999", "Analyst", "QA")
    assert u.employee_id == "FRV-9"
    assert u.role == who and u.is_active
    assert r.data["employee_id"] == "FRV-9" and r.data["phone"] == "+1 555 010 9999"


def test_profile_shows_capabilities_last_login_and_joined(api_client, users):
    api_client.force_authenticate(user=users["viewer"])
    d = api_client.get(reverse("auth-profile")).data
    assert d["capabilities"] == ROLE_CAPABILITIES[UserRole.VIEWER]
    assert "date_joined" in d and "last_login" in d
    assert d["batches_created"] == 0


def test_last_login_is_written_on_login(api_client, users):
    assert users["operator"].last_login is None
    r = api_client.post(reverse("auth-login"), {"email": users["operator"].email, "password": "StrongPassword!123"}, format="json")
    assert r.status_code == 200
    users["operator"].refresh_from_db()
    assert users["operator"].last_login is not None
    assert r.data["user"]["capabilities"]


def test_capabilities_differ_by_role():
    assert not any("Create" in c for c in ROLE_CAPABILITIES[UserRole.VIEWER])
    assert any("Manage users" in c for c in ROLE_CAPABILITIES[UserRole.ADMIN])
    assert not any("Manage users" in c for c in ROLE_CAPABILITIES[UserRole.OPERATOR])


def test_only_admin_changes_employee_id_and_role(api_client, users):
    target = users["viewer"]
    url = reverse("admin-users-detail", args=[target.id])
    for who in ("viewer", "operator"):
        api_client.force_authenticate(user=users[who])
        assert api_client.patch(url, {"employee_id": "X", "role": "admin"}, format="json").status_code == status.HTTP_403_FORBIDDEN
    api_client.force_authenticate(user=users["admin"])
    r = api_client.patch(url, {"employee_id": "FRV-77", "role": "operator", "designation": "Process Operator"}, format="json")
    assert r.status_code == 200
    target.refresh_from_db()
    assert (target.employee_id, target.role) == ("FRV-77", "operator")


def test_user_list_admin_only_with_details(api_client, users):
    url = reverse("admin-users-list")
    api_client.force_authenticate(user=users["operator"])
    assert api_client.get(url).status_code == status.HTTP_403_FORBIDDEN
    api_client.force_authenticate(user=users["admin"])
    row = api_client.get(url).data["results"][0]
    for k in ("employee_id", "designation", "department", "phone", "last_login", "role"):
        assert k in row


def test_batches_created_count_and_mine_filter(api_client, users):
    api_client.force_authenticate(user=users["operator"])
    body = {"batch_code": "MINE-1", "name": "n", "organism": "Saccharomyces cerevisiae", "volume_liters": 10}
    assert api_client.post(reverse("batch-list"), body, format="json").status_code == 201
    api_client.force_authenticate(user=users["admin"])
    api_client.post(reverse("batch-list"), {**body, "batch_code": "ADM-1"}, format="json")
    api_client.force_authenticate(user=users["operator"])
    codes = [b["batch_code"] for b in api_client.get(reverse("batch-list") + "?mine=true").data["results"]]
    assert codes == ["MINE-1"]
    assert api_client.get(reverse("auth-profile")).data["batches_created"] == 1


def test_viewer_cannot_write_anything_the_ui_hides(api_client, users):
    api_client.force_authenticate(user=users["viewer"])
    assert api_client.post(reverse("batch-list"), {"batch_code": "V", "name": "n", "organism": "x"}, format="json").status_code == 403
    assert api_client.post(reverse("afie-evaluate-batch", args=[1]), {}, format="json").status_code == 403
    assert api_client.post(reverse("alert-mark-read", args=[1])).status_code == 403
    # NOTE: stateless AFIE evaluate and AI recommend are deliberately open to Viewers on the server (existing, tested
    # behaviour); the apps hide those buttons for Viewers, so there it is a UI-level restriction only.
    assert api_client.post(reverse("organism-list"), {}, format="json").status_code == 403
