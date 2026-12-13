"""Password strength rule and the temporary passwords Admins hand to employees."""

import re
import secrets

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

# no look-alike characters (0/O, 1/l/I): the password is read off a screen once
_POOLS = ("abcdefghijkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!@#$%&*?")
_RULES = ((r"[a-z]", "a lower-case letter"), (r"[A-Z]", "an upper-case letter"), (r"[0-9]", "a number"), (r"[^A-Za-z0-9]", "a symbol"))


class ComplexityValidator:
    def validate(self, password, user=None):
        missing = [label for pattern, label in _RULES if not re.search(pattern, password)]
        if missing:
            raise ValidationError(f"Password must also contain {', '.join(missing)}.", code="password_not_complex")

    def get_help_text(self):
        return "Use upper and lower case letters, a number and a symbol."


def temporary_password(length: int = 16) -> str:
    """A random password that passes every validator. Returned to the caller only: never stored or logged."""
    rng = secrets.SystemRandom()
    while True:
        chars = [secrets.choice(pool) for pool in _POOLS]
        chars += [secrets.choice("".join(_POOLS)) for _ in range(length - len(chars))]
        rng.shuffle(chars)
        candidate = "".join(chars)
        try:
            validate_password(candidate)
            return candidate
        except ValidationError:
            continue
