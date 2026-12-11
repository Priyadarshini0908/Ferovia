"""Pytest configuration for Ferovia backend tests."""

import os

import pytest
from django.core.management.utils import get_random_secret_key


@pytest.hookimpl(tryfirst=True)
def pytest_load_initial_conftests(early_config, parser, args):
    """Ensure required test settings exist before pytest-django initializes Django."""
    if not os.environ.get("DJANGO_SECRET_KEY"):
        os.environ["DJANGO_SECRET_KEY"] = get_random_secret_key()
    os.environ.setdefault("DJANGO_DEBUG", "True")
