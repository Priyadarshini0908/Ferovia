import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.models import User

pytestmark = pytest.mark.django_db


def _real():
    return User.objects.create_user(email="someone.real@gmail.com", password="Existing#Pass123", full_name="Real Person", phone="+44 7700 900123")


def test_dry_run_changes_nothing(capsys):
    u = _real()
    call_command("replace_user_identity", str(u.pk), "--email", "user6@ferovia.local", "--name", "Demo User Six")
    u.refresh_from_db()
    assert u.email == "someone.real@gmail.com" and u.phone == "+44 7700 900123"
    assert "Dry run" in capsys.readouterr().out


def test_apply_swaps_only_name_email_and_phone():
    u = _real()
    old_hash = u.password
    call_command("replace_user_identity", str(u.pk), "--email", "User6@Ferovia.local", "--name", "Demo User Six", "--apply")
    u.refresh_from_db()
    assert (u.email, u.full_name, u.phone) == ("user6@ferovia.local", "Demo User Six", "+1 555 010 0106")
    assert u.password == old_hash and u.is_active


@pytest.mark.parametrize("args", [["--email", "x@gmail.com"], ["--email", "a@ferovia.local", "--phone", "+44 7700 900123"]])
def test_refuses_real_looking_replacements(args):
    u = _real()
    with pytest.raises(CommandError):
        call_command("replace_user_identity", str(u.pk), "--name", "N", "--apply", *args)


def test_refuses_an_address_another_account_uses():
    u = _real()
    User.objects.create_user(email="taken@ferovia.local", password="Existing#Pass123")
    with pytest.raises(CommandError):
        call_command("replace_user_identity", str(u.pk), "--email", "taken@ferovia.local", "--name", "N", "--apply")
