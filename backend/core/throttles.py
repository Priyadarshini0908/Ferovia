"""Custom DRF throttle classes."""

from rest_framework.throttling import AnonRateThrottle


class LoginRateThrottle(AnonRateThrottle):
    """Strict rate limit on login attempts to mitigate credential stuffing."""

    scope = "login"
