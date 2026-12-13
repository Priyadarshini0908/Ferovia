"""Security response headers, and the production-only https settings."""

import json
import os
import subprocess
import sys

import pytest
from django.conf import settings

from core.tests import api_client, clear_throttle_cache, users  # noqa: F401

pytestmark = pytest.mark.django_db


def _assert_common(r):
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert "camera=()" in r.headers["Permissions-Policy"]
    assert r.headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert r.headers["Referrer-Policy"] == "same-origin"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_api_responses_have_strict_headers_and_are_not_stored(api_client, users):  # noqa: F811
    api_client.force_authenticate(users["viewer"])
    for url in ("/api/health/", "/api/batches/", "/api/auth/profile/", "/api/nope/"):
        r = api_client.get(url)
        _assert_common(r)
        assert r.headers["Cache-Control"] == "no-store", url
    assert api_client.get("/api/batches/").headers["Content-Security-Policy"].startswith("default-src 'none'; form-action 'none'")


@pytest.mark.parametrize("url", ["/admin/login/", "/api/docs/", "/api/redoc/", "/api/batches/"])
def test_html_pages_allow_no_inline_script(api_client, users, url, settings):  # noqa: F811
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}   # no collectstatic needed
    r = api_client.get(url, HTTP_ACCEPT="text/html")
    _assert_common(r)
    csp = r.headers["Content-Security-Policy"]
    script = [d for d in csp.split("; ") if d.startswith("script-src")][0]
    assert "unsafe" not in script and ("jsdelivr" in script) == url.startswith(("/api/docs", "/api/redoc"))
    body = r.content.decode()
    inline = [t for t in body.split("<script")[1:] if "src=" not in t.split(">")[0] and "application/json" not in t.split(">")[0]]
    assert not inline, "an inline script would be blocked by the CSP"


def test_cors_preflight_still_allowed(api_client, settings):  # noqa: F811
    settings.CORS_ALLOWED_ORIGINS = ["https://priyadarshini0908.github.io"]
    r = api_client.options("/api/auth/login/", HTTP_ORIGIN="https://priyadarshini0908.github.io",
                           HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST", HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type")
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "https://priyadarshini0908.github.io"
    assert "authorization" in r.headers["access-control-allow-headers"]


def _settings_values(debug: str) -> dict:
    """Import the real settings in a fresh process (no pytest), as gunicorn would."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SECURE_", "SESSION_COOKIE", "CSRF_COOKIE"))}
    env.update(DJANGO_DEBUG=debug, DJANGO_SECRET_KEY="x" * 60)
    code = ("import json, ferovia.settings as s; print(json.dumps({k: getattr(s, k) for k in "
            "('SECURE_SSL_REDIRECT','SECURE_HSTS_SECONDS','SESSION_COOKIE_SECURE','CSRF_COOKIE_SECURE','SECURE_HSTS_PRELOAD')}))")
    out = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_https_settings_are_on_only_when_debug_is_off():
    assert _settings_values("False") == {"SECURE_SSL_REDIRECT": True, "SECURE_HSTS_SECONDS": 3600, "SESSION_COOKIE_SECURE": True,
                                         "CSRF_COOKIE_SECURE": True, "SECURE_HSTS_PRELOAD": False}
    assert _settings_values("True") == {"SECURE_SSL_REDIRECT": False, "SECURE_HSTS_SECONDS": 0, "SESSION_COOKIE_SECURE": False,
                                        "CSRF_COOKIE_SECURE": False, "SECURE_HSTS_PRELOAD": False}


def test_redirect_behind_proxy_exempts_health(client, settings):  # noqa: F811
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_HSTS_SECONDS = 3600
    assert client.get("/api/health/").status_code == 200
    assert client.get("/api/batches/").status_code == 301
    r = client.get("/api/batches/", HTTP_X_FORWARDED_PROTO="https")
    assert r.status_code == 401 and r.headers["Strict-Transport-Security"].startswith("max-age=3600")
