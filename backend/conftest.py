"""Pytest configuration for Ferovia backend tests."""

import os

from django.core.management.utils import get_random_secret_key


def pytest_configure():
    """Ensure required test settings exist without hardcoding static secrets."""
    if not os.environ.get("DJANGO_SECRET_KEY"):
        os.environ["DJANGO_SECRET_KEY"] = get_random_secret_key()
    os.environ.setdefault("DJANGO_DEBUG", "True")
