"""scripts/live_fixups.py must end with one plain sentence on every failure (never a traceback) and must never print the password.
The server is faked: nothing here touches a network."""
import runpy
import sys
from pathlib import Path
from unittest import mock

import pytest
import requests

SCRIPT = str(Path(__file__).resolve().parents[2] / "scripts" / "live_fixups.py")
PW = "Sup3r-Secret-Pw!"


class Resp:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status; self._b = body; self.text = text if text is not None else str(body)
        self.content = b"x" if (body is not None or text) else b""

    def json(self):
        if self._b is None:
            raise ValueError("not json")
        return self._b


def run(routes, args=(), monkeypatch=None):
    """routes: {(method, path-prefix): Resp | Exception | callable}. Returns the SystemExit message (or None)."""
    def fake(method, url, **kw):
        path = url.split("/", 3)[3]
        for (m, p), v in routes.items():
            if m == method and path.startswith(p):
                if isinstance(v, Exception): raise v
                return v(kw) if callable(v) else v
        raise AssertionError(f"unexpected request {method} {path}")
    monkeypatch.setenv("FEROVIA_ADMIN_PASSWORD", PW)
    monkeypatch.setattr(sys, "argv", ["live_fixups.py", *args])
    with mock.patch("requests.request", side_effect=fake):
        try:
            runpy.run_path(SCRIPT, run_name="__main__")
        except SystemExit as e:
            return str(e.code) if e.code is not None else None
    return None


LOGIN = ("POST", "api/auth/login/")
OK_LOGIN = Resp(200, {"access": "tok"})
SEARCH = ("GET", "api/batches/")


def test_empty_search_page_is_not_found_not_a_traceback(monkeypatch, capsys):
    """The live crash: an empty paged answer {"count":0,"results":[]} used to be iterated as a dict."""
    msg = run({LOGIN: OK_LOGIN, SEARCH: Resp(200, {"count": 0, "next": None, "previous": None, "results": []})}, monkeypatch=monkeypatch)
    out = capsys.readouterr().out
    assert "found 0 batches" in out and "--batch-code" in out
    assert msg and "FINISHED WITH PROBLEMS" in msg


def test_wrong_password_says_so(monkeypatch):
    msg = run({LOGIN: Resp(401, {"detail": "bad"})}, monkeypatch=monkeypatch)
    assert "password is wrong" in msg and PW not in msg


def test_network_failure_and_timeout(monkeypatch):
    assert "cannot reach" in run({LOGIN: requests.exceptions.ConnectionError("boom")}, monkeypatch=monkeypatch)
    assert "no answer within" in run({LOGIN: requests.exceptions.ReadTimeout("slow")}, monkeypatch=monkeypatch)


def test_unexpected_shapes_end_clearly(monkeypatch):
    assert "Unexpected answer" in run({LOGIN: OK_LOGIN, SEARCH: Resp(200, {"detail": "x"})}, monkeypatch=monkeypatch)
    assert "Unexpected rows" in run({LOGIN: OK_LOGIN, SEARCH: Resp(200, ["a", "b"])}, monkeypatch=monkeypatch)
    assert "not JSON" in run({LOGIN: Resp(200, None, text="<html>")}, monkeypatch=monkeypatch)
    assert "without an access token" in run({LOGIN: Resp(200, {"x": 1})}, monkeypatch=monkeypatch)


def test_forbidden_and_server_errors_say_what_to_do(monkeypatch):
    assert "must be an Admin" in run({LOGIN: OK_LOGIN, SEARCH: Resp(403, {"detail": "no"})}, monkeypatch=monkeypatch)
    assert "refused" in run({LOGIN: OK_LOGIN, SEARCH: Resp(500, None, text="oops")}, monkeypatch=monkeypatch)


def test_dry_run_finds_the_sample_and_changes_nothing(monkeypatch, capsys):
    batch = {"id": 7, "batch_code": "SCE-001", "status": "completed"}
    samples = [{"id": 1, "time_h": 0, "substrate_g_l": 20.0}, {"id": 2, "time_h": 6, "substrate_g_l": 12.0}, {"id": 3, "time_h": 8, "substrate_g_l": 40.0}]
    routes = {LOGIN: OK_LOGIN, ("GET", "api/batches/7/samples/"): Resp(200, {"results": samples}), ("GET", "api/batches/7/kpis/"): Resp(200, {"kpis": {"titre": 3}}),
              SEARCH: Resp(200, {"results": [batch]}),
              ("DELETE", ""): lambda kw: (_ for _ in ()).throw(AssertionError("a dry run must not delete"))}
    msg = run(routes, monkeypatch=monkeypatch)
    out = capsys.readouterr().out
    assert msg is None and "would delete it" in out and "id 3" in out and "dry run finished" in out
    assert PW not in out


def test_batch_without_samples_is_reported(monkeypatch, capsys):
    routes = {LOGIN: OK_LOGIN, ("GET", "api/batches/7/samples/"): Resp(200, []), SEARCH: Resp(200, [{"id": 7, "batch_code": "SCE-001"}])}
    msg = run(routes, args=("--delete-batch", ""), monkeypatch=monkeypatch)
    assert "no samples with a substrate value" in msg
