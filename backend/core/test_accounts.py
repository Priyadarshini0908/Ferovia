"""Admin-managed accounts: temporary passwords, forced change, deactivation, reset, permissions."""

import logging

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Designation, User
from .permission_codes import SEED_DESIGNATIONS
from .testing import account, designation

pytestmark = pytest.mark.django_db

NEW_PASSWORD = "Fermenter#Batch42"


@pytest.fixture(autouse=True)
def _fresh_login_throttle():
    cache.clear()   # these tests sign in often; the login rate limit is tested in test_security.py


def _user(kind):
    return User.objects.create_user(email=f"{kind}@acc.test", password="Existing#Pass123", full_name=kind, **account(kind))


def _admin_client():
    c = APIClient()
    c.force_authenticate(_user("admin"))
    return c


def _create(client, email="new.hire@acc.test", level="QC Analyst", **extra):
    body = {"full_name": "New Hire", "email": email, "phone": "+1 555 0100", "employee_id": "E-" + email.split("@")[0],
            "designation_id": designation(level).id if level else None, **extra}
    return client.post(reverse("admin-users-list"), body, format="json")


def _login(email, password):
    c = APIClient()
    r = c.post(reverse("auth-login"), {"email": email, "password": password}, format="json")
    if r.status_code == 200:
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c, r


def _change(client, old, new=NEW_PASSWORD):
    return client.post(reverse("auth-change-password"), {"old_password": old, "new_password": new, "new_password_confirm": new}, format="json")


@pytest.mark.parametrize("role", list(SEED_DESIGNATIONS))
def test_created_employee_gets_the_permissions_of_the_designation(role):
    r = _create(_admin_client(), level=role)
    assert r.status_code == 201
    user = User.objects.get(pk=r.data["id"])
    assert user.role == "employee" and user.designation.name == role and user.must_change_password
    assert set(user.permission_codes) == set(SEED_DESIGNATIONS[role])
    assert (user.phone, user.employee_id, user.full_name) == ("+1 555 0100", "E-new.hire", "New Hire")


def test_extra_fields_cannot_make_an_admin():
    r = _create(_admin_client(), level=None, role="admin", is_staff=True, is_superuser=True, password="Chosen#Pass123")
    user = User.objects.get(pk=r.data["id"])
    assert user.role == "employee" and not user.is_staff and not user.is_superuser and user.permission_codes == ["batch.view"]
    assert not user.check_password("Chosen#Pass123")


def test_duplicate_email_and_employee_id_are_rejected():
    admin = _admin_client()
    assert _create(admin).status_code == 201
    assert "email" in _create(admin, email="NEW.HIRE@acc.test", employee_id="other").data
    assert "employee_id" in _create(admin, email="second@acc.test", employee_id="e-new.hire").data


def test_temporary_password_is_strong_shown_once_and_never_logged(caplog):
    admin = _admin_client()
    with caplog.at_level(logging.DEBUG):
        r = _create(admin)
        temp = r.data["temporary_password"]
        c, login = _login("new.hire@acc.test", temp)
        _change(c, temp)
    assert len(temp) >= 16 and any(ch.isdigit() for ch in temp) and any(not ch.isalnum() for ch in temp)
    assert r["Cache-Control"] == "no-store"
    user = User.objects.get(email="new.hire@acc.test")
    assert temp not in user.password                                  # only the hash is stored
    assert temp not in caplog.text
    for response in (admin.get(reverse("admin-users-list")), admin.get(reverse("admin-users-detail", args=[user.id])),
                     admin.get(reverse("sync")), login):
        assert temp not in response.content.decode() and "temporary_password" not in response.content.decode()
    other = _create(admin, email="second@acc.test").data["temporary_password"]
    assert other != temp


def test_first_login_must_set_a_new_password_before_anything_else():
    temp = _create(_admin_client()).data["temporary_password"]
    c, login = _login("new.hire@acc.test", temp)
    assert login.status_code == 200 and login.data["user"]["must_change_password"] is True
    for url in ("batch-list", "alert-list", "sync"):
        r = c.get(reverse(url))
        assert r.status_code == 403 and r.data["code"] == "password_change_required", url
    assert c.patch(reverse("auth-profile"), {"full_name": "X"}, format="json").status_code == 403
    assert c.get(reverse("auth-profile")).status_code == 200
    for weak in ("short1!", "alllowercase123!", "NoSymbolHere123", "NoNumbers!Here", temp):
        assert _change(c, temp, weak).status_code == 400, weak
    assert c.get(reverse("batch-list")).status_code == 403            # a refused change leaves the gate shut
    assert _change(c, temp).status_code == 200
    assert c.get(reverse("batch-list")).status_code == 200
    assert _login("new.hire@acc.test", NEW_PASSWORD)[1].data["user"]["must_change_password"] is False
    assert _login("new.hire@acc.test", temp)[1].status_code == 401


def _working_employee(admin):
    temp = _create(admin).data["temporary_password"]
    c, login = _login("new.hire@acc.test", temp)
    assert _change(c, temp).status_code == 200
    return c, login.data["refresh"], User.objects.get(email="new.hire@acc.test")


def _refresh(token):
    return APIClient().post(reverse("auth-refresh"), {"refresh": token}, format="json")


def test_deactivated_user_cannot_log_in_and_tokens_stop_working():
    admin = _admin_client()
    c, refresh, user = _working_employee(admin)
    refresh = _refresh(refresh).data["refresh"]                        # a rotated token too
    url = reverse("admin-users-detail", args=[user.id])
    assert admin.patch(url, {"is_active": False}, format="json").status_code == 200
    assert c.get(reverse("batch-list")).status_code == 401
    assert _refresh(refresh).status_code == 401
    assert _login("new.hire@acc.test", NEW_PASSWORD)[1].status_code == 401
    assert admin.patch(url, {"is_active": True}, format="json").status_code == 200
    assert c.get(reverse("batch-list")).status_code == 401             # old sessions stay ended after reactivation
    assert _refresh(refresh).status_code == 401
    assert _login("new.hire@acc.test", NEW_PASSWORD)[0].get(reverse("batch-list")).status_code == 200


def test_reset_password_gives_a_new_temporary_password_and_ends_sessions():
    admin = _admin_client()
    c, refresh, user = _working_employee(admin)
    r = admin.post(reverse("admin-users-reset-password", args=[user.id]))
    assert r.status_code == 200
    temp = r.data["temporary_password"]
    assert c.get(reverse("batch-list")).status_code == 401 and _refresh(refresh).status_code == 401
    assert _login("new.hire@acc.test", NEW_PASSWORD)[1].status_code == 401
    fresh, login = _login("new.hire@acc.test", temp)
    assert login.data["user"]["must_change_password"] is True and fresh.get(reverse("batch-list")).status_code == 403


def test_designation_change_applies_to_the_session_already_open():
    admin = _admin_client()
    c, _, user = _working_employee(admin)
    before = c.get(reverse("sync")).data
    assert admin.patch(reverse("admin-users-detail", args=[user.id]), {"designation_id": designation("Process Engineer").id},
                       format="json").status_code == 200
    after = c.get(reverse("sync")).data
    assert after["token"] != before["token"] and "batch.edit_setpoints" in after["resources"]["profile"]["permissions"]


@pytest.mark.parametrize("kind", ["engineer", "operator", "qc", "plain"])
def test_non_admins_get_403(kind):
    target = _user("plain" if kind != "plain" else "qc")
    c = APIClient()
    c.force_authenticate(_user(kind))
    assert _create(c).status_code == 403
    assert c.post(reverse("admin-users-reset-password", args=[target.id])).status_code == 403
    assert c.patch(reverse("admin-users-detail", args=[target.id]), {"is_active": False}, format="json").status_code == 403
    assert not User.objects.filter(email="new.hire@acc.test").exists()


def test_user_manage_without_admin_cannot_create_or_reset_above_itself():
    hr = User.objects.create_user(email="hr@acc.test", password="x", full_name="HR",
                                  designation=Designation.objects.create(name="HR", permissions=["batch.view", "user.manage"]))
    engineer = _user("engineer")
    c = APIClient()
    c.force_authenticate(hr)
    assert _create(c, level="Process Engineer").status_code == 403
    assert c.post(reverse("admin-users-reset-password", args=[engineer.id])).status_code == 403
    assert c.post(reverse("admin-users-reset-password", args=[_user("admin").id])).status_code == 403
    assert _create(c, level=None).status_code == 201


def test_admin_cannot_lock_themselves_out():
    me = _user("admin")
    c = APIClient()
    c.force_authenticate(me)
    url = reverse("admin-users-detail", args=[me.id])
    assert c.patch(url, {"is_active": False}, format="json").status_code == 400
    assert c.patch(url, {"role": "employee"}, format="json").status_code == 400
    assert c.delete(url).status_code == 400
    assert c.post(reverse("admin-users-reset-password", args=[me.id])).status_code == 400


def test_tokens_issued_before_this_release_still_work():
    """Old tokens carry no version claim: nobody is signed out just because the server was updated."""
    from rest_framework_simplejwt.tokens import RefreshToken

    user = _user("qc")
    token = RefreshToken.for_user(user)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    assert c.get(reverse("batch-list")).status_code == 200 and _refresh(str(token)).status_code == 200
