"""Replace the real name, e-mail address and phone number of ONE account with fictional ones (an @ferovia.local address, a 555-01xx number).

    python manage.py replace_user_identity 6 --email user6@ferovia.local --name "Demo User Six"          # dry run: shows what it would do
    python manage.py replace_user_identity 6 --email user6@ferovia.local --name "Demo User Six" --apply  # does it

Needs DATABASE_URL in YOUR shell to point at the database (never write it to a file). Only the three fields are touched; the password,
role and everything the person created stay as they are. Take a backup first.
"""
from django.core.management.base import BaseCommand, CommandError

from core.models import User


class Command(BaseCommand):
    help = "Swap one account's name, e-mail and phone for fictional ones (dry run unless --apply)."

    def add_arguments(self, parser):
        parser.add_argument("user_id", type=int)
        parser.add_argument("--email", required=True, help="must end in @ferovia.local")
        parser.add_argument("--name", required=True)
        parser.add_argument("--phone", default="+91 98765 43206", help="must start with +91 98765 432 (obviously fake)")
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, user_id, email, name, phone, apply, **options):
        email = email.strip().lower()
        if not email.endswith("@ferovia.local"):
            raise CommandError("The new e-mail must end in @ferovia.local.")
        if not phone.startswith("+91 98765 432"):
            raise CommandError("The new phone must start with +91 98765 432 (an obviously fake number).")
        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            raise CommandError(f"No user with id {user_id}.")
        if user.email.endswith("@ferovia.local") and (not user.phone.strip() or user.phone.startswith("+91 98765 432")):
            self.stdout.write("Already a fictional account: nothing to do.")
            return
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise CommandError("Another account already uses that e-mail.")
        local = user.email.split("@")[0]
        self.stdout.write(f"User {user.pk}: {local[:2]}***@{user.email.split('@')[-1]}, phone {'set' if user.phone else 'empty'}, role {user.role} -> {email}, {phone}, {name}")
        if not apply:
            self.stdout.write("Dry run: nothing changed. Add --apply to do it.")
            return
        user.email, user.full_name, user.phone = email, name, phone
        user.save(update_fields=["email", "full_name", "phone", "updated_at"])
        self.stdout.write(self.style.SUCCESS("Updated."))
