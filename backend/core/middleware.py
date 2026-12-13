"""Security response headers for every backend response (API, DRF browsable pages, admin, docs, static files)."""

from django.conf import settings

_COMMON = "base-uri 'none'; frame-ancestors 'none'; object-src 'none'"

# JSON, PDF, CSV, static files: nothing may load or run if a browser ever renders the response.
CSP_API = f"default-src 'none'; form-action 'none'; {_COMMON}"

# Django admin and DRF browsable API: same-origin only, no inline or third-party script.
# Inline *style* is needed by their templates (style="..." attributes and the highlighting <style> block).
CSP_HTML = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
    f"connect-src 'self'; form-action 'self'; {_COMMON}"
)

# HTML error pages (404, 401, ...): own stylesheets only, no inline style.
CSP_HTML_ERROR = CSP_HTML.replace(" 'unsafe-inline'", "")

# Swagger UI / ReDoc pages load their bundles from jsDelivr; still no inline script.
CSP_DOCS = (
    "default-src 'none'; script-src 'self' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "img-src 'self' data: https://cdn.jsdelivr.net https://cdn.redoc.ly; font-src 'self' data: https://fonts.gstatic.com; "
    f"connect-src 'self'; worker-src blob:; form-action 'self'; {_COMMON}"
)

PERMISSIONS_POLICY = (
    "accelerometer=(), autoplay=(), camera=(), display-capture=(), geolocation=(), gyroscope=(), "
    "magnetometer=(), microphone=(), midi=(), payment=(), usb=()"
)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path_info
        if response.get("Content-Type", "").startswith("text/html"):
            if response.status_code >= 400:
                csp = CSP_HTML_ERROR
            else:
                csp = CSP_DOCS if path.startswith(("/api/docs/", "/api/redoc/")) else CSP_HTML
        else:
            csp = CSP_API
        response.headers.setdefault("Content-Security-Policy", csp)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        # CORP only restricts no-cors embedding; CORS fetches (web app) and Android are not affected by it.
        # Uploaded photos are shown with <img> on the GitHub Pages site, so they alone stay cross-origin.
        response.headers.setdefault("Cross-Origin-Resource-Policy", "cross-origin" if path.startswith(settings.MEDIA_URL) else "same-origin")
        response.headers.setdefault("Referrer-Policy", settings.SECURE_REFERRER_POLICY)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"   # tokens and user data are never stored by browsers or proxies
        return response
