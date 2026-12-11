"""Dump the DRF endpoint inventory from the live URL resolver. Run with the backend interpreter:
   cd backend && DJANGO_SECRET_KEY=x python ../scripts/security/endpoint_inventory.py ../"Vulnerability Test Results/raw/endpoints.json"
"""
import inspect
import json
import os
import sys

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ferovia.settings")
import django  # noqa: E402

django.setup()
from django.urls import URLPattern, URLResolver, get_resolver  # noqa: E402


def walk(patterns, prefix=""):
    for p in patterns:
        if isinstance(p, URLResolver):
            yield from walk(p.url_patterns, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            yield prefix + str(p.pattern), p


rows = []
for route, p in walk(get_resolver().url_patterns):
    cb = p.callback
    cls = getattr(cb, "cls", None) or getattr(cb, "view_class", None)
    actions = getattr(cb, "actions", None)
    methods = sorted(m.upper() for m in (actions or {}).keys()) if actions else \
        sorted(m.upper() for m in getattr(cls, "http_method_names", []) if cls and hasattr(cls, m) and m not in ("options",))
    perms = [c.__name__ for c in getattr(cls, "permission_classes", [])] if cls else []
    src = ""
    try:
        src = os.path.relpath(inspect.getsourcefile(cls or cb), os.getcwd()).replace("\\", "/")
    except Exception:
        pass
    path = "/" + route.replace("^", "").replace("$", "").replace("\\.(?P<format>[a-z0-9]+)/?", "")
    public = "AllowAny" in perms  # empty list => DRF default (IsAuthenticated, see settings)
    group = "Internal" if path.startswith("/admin") else ("Public" if public else "Protected")
    rows.append({"endpoint": path, "methods": methods or ["GET"], "auth_required": "No" if public else "Yes",
                 "permissions": perms, "view": (cls.__name__ if cls else getattr(cb, "__name__", "")), "source": src, "group": group})
rows = [r for r in rows if "(?P<format>" not in r["endpoint"]]
json.dump(sorted(rows, key=lambda r: r["endpoint"]), open(sys.argv[1], "w"), indent=2)
print(len(rows), "endpoints")
