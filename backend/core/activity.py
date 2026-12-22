"""Activity log: one row per successful action (create / edit / verify / acknowledge / report) of a signed-in user.

Done in a middleware so the existing views are untouched. DRF puts the authenticated user on the Django request
(`request._request.user`), which is what is read here after the response was built. Logging must never break a
request: every failure is swallowed.
"""

import logging
import re

from .models import ActivityLog
from .test_data import is_test_code

log = logging.getLogger(__name__)

# (method, path regex, action, text template; {batch} is the batch code when the path has one)
_RULES = [
    ("POST", r"^/api/batches/$", "batch_created", "Created a batch"),
    ("POST", r"^/api/batches/import-csv/$", "batches_imported", "Imported batches from CSV"),
    ("PATCH", r"^/api/batches/(?P<pk>\d+)/$", "batch_updated", "Updated batch {batch}"),
    ("PUT", r"^/api/batches/(?P<pk>\d+)/$", "batch_updated", "Updated batch {batch}"),
    ("DELETE", r"^/api/batches/(?P<pk>\d+)/$", "batch_deleted", "Deleted a batch"),
    ("POST", r"^/api/batches/(?P<pk>\d+)/readings/$", "reading_added", "Added a reading to {batch}"),
    ("POST", r"^/api/batches/(?P<pk>\d+)/readings/import-csv/$", "readings_imported", "Imported readings into {batch}"),
    ("POST", r"^/api/batches/(?P<pk>\d+)/samples/$", "sample_added", "Added a sample to {batch}"),
    ("POST", r"^/api/batches/(?P<pk>\d+)/samples/import-csv/$", "samples_imported", "Imported samples into {batch}"),
    ("PATCH", r"^/api/batches/(?P<pk>\d+)/samples/\d+/$", "sample_edited", "Edited a sample of {batch}"),
    ("PUT", r"^/api/batches/(?P<pk>\d+)/samples/\d+/$", "sample_edited", "Edited a sample of {batch}"),
    ("DELETE", r"^/api/batches/(?P<pk>\d+)/samples/\d+/$", "sample_deleted", "Deleted a sample of {batch}"),
    ("POST", r"^/api/batches/(?P<pk>\d+)/samples/\d+/verify/$", "sample_verified", "QC-verified a sample of {batch}"),
    ("PUT", r"^/api/batches/(?P<pk>\d+)/upstream/[a-z-]+/$", "upstream_recorded", "Recorded upstream data for {batch}"),
    ("PUT", r"^/api/batches/(?P<pk>\d+)/downstream/[a-z]+/$", "downstream_recorded", "Recorded a downstream step for {batch}"),
    ("PUT", r"^/api/batches/(?P<pk>\d+)/product-qc/$", "product_qc_entered", "Entered final product QC for {batch}"),
    ("POST", r"^/api/batches/(?P<pk>\d+)/samples/\d+/reject/$", "sample_rejected", "QC-rejected a sample of {batch}"),
    ("GET", r"^/api/batches/(?P<pk>\d+)/report\.pdf$", "report_generated", "Generated the report of {batch}"),
    ("POST", r"^/api/alerts/\d+/mark-read/$", "alert_acknowledged", "Acknowledged an alert"),
    ("POST", r"^/api/auth/change-password/$", "password_changed", "Changed the password"),
    ("PATCH", r"^/api/auth/profile/$", "profile_updated", "Updated the profile"),
    ("PUT", r"^/api/auth/signature/$", "signature_saved", "Saved the digital signature"),
    ("POST", r"^/api/afie/evaluate/$", "afie_run", "Ran an AFIE check"),
    ("POST", r"^/api/ai/recommend/$", "ai_advice", "Asked for AI advice"),
    ("POST", r"^/api/digital-twin/v2/simulate/$", "simulation_run", "Ran the Kinetic Simulator"),
]
_COMPILED = [(m, re.compile(p), a, t) for m, p, a, t in _RULES]


def describe(method: str, path: str):
    """(action, text) for a request, or None when it is not worth logging."""
    for m, rx, action, text in _COMPILED:
        if m == method:
            match = rx.match(path)
            if match:
                batch = ""
                pk = match.groupdict().get("pk")
                if pk:
                    from batches.models import Batch

                    batch = Batch.objects.filter(pk=pk).values_list("batch_code", flat=True).first() or "a batch"
                return action, text.format(batch=batch)[:200]
    return None


_BATCH_PATH = re.compile(r"^/api/batches/(?P<pk>\d+)/")


def _batch_code_before(request) -> str:
    """Code of the batch a write request is about (read before the view runs, so it is known even if the view deletes it)."""
    try:
        if request.method not in ("POST", "PUT", "PATCH", "DELETE") and not request.path_info.endswith("/report.pdf"):
            return ""
        m = _BATCH_PATH.match(request.path_info)
        if not m:
            return ""
        from batches.models import Batch

        return Batch.objects.filter(pk=m.group("pk")).values_list("batch_code", flat=True).first() or ""
    except Exception:  # noqa: BLE001 - logging must never break the request
        return ""


def _batch_code_after(request, response) -> str:
    """Batch code for requests that name no batch in the path: a created batch (in the reply) or an acknowledged alert (its batch)."""
    try:
        if request.method == "POST" and request.path_info == "/api/batches/":
            return str((getattr(response, "data", None) or {}).get("batch_code", ""))
        m = re.match(r"^/api/alerts/(?P<pk>\d+)/mark-read/$", request.path_info)
        if m:
            from intelligence.models import Alert

            return Alert.objects.filter(pk=m.group("pk")).values_list("batch__batch_code", flat=True).first() or ""
    except Exception:  # noqa: BLE001
        pass
    return ""


class ActivityLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        before = _batch_code_before(request)      # looked up first: a DELETE removes the batch before the log line is written
        response = self.get_response(request)
        try:
            if request.path_info.startswith("/api/") and 200 <= response.status_code < 300:
                user = getattr(request, "user", None)
                if user is not None and user.is_authenticated:
                    hit = describe(request.method, request.path_info)
                    if hit and not is_test_code(before or _batch_code_after(request, response)):    # the test suite's batches are never logged
                        ActivityLog.objects.create(user=user, action=hit[0], text=hit[1])
        except Exception:  # noqa: BLE001 - logging must never break the request
            log.exception("activity log failed")
        return response
