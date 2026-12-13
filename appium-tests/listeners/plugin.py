"""pytest plugin: tc marker metadata, per-test result capture, screenshot-on-failure, logcat/appium logs.

Results are written to <RESULTS_DIR>/JSON/shards/<SHARD_NAME>.json from the xdist controller, so every
number in the generated reports comes from a real pytest execution.
"""
import json
import os
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pytest

from config import settings

TC_FIELDS = ["id", "module", "name", "priority", "critical", "preconditions", "steps", "test_data", "expected"]
_results: dict[str, dict] = {}
_reruns: dict[str, int] = defaultdict(int)
_started = time.time()


def tc_meta(item) -> dict | None:
    m = item.get_closest_marker("tc")
    if not m:
        return None
    meta = {k: m.kwargs.get(k, "") for k in TC_FIELDS}
    meta["critical"] = bool(m.kwargs.get("critical", False))
    return meta


def pytest_configure(config):
    config.addinivalue_line("markers", "tc(...): test-case metadata")


def shard_items(items, index: int, total: int):
    """Deal the sorted test ids round-robin, so every collected test is in exactly one shard (no hand-kept file lists)."""
    mine = {it.nodeid for n, it in enumerate(sorted(items, key=lambda i: i.nodeid)) if n % total == index - 1}
    return [it for it in items if it.nodeid in mine], [it for it in items if it.nodeid not in mine]


def pytest_collection_modifyitems(config, items):
    if all("selftest" in it.nodeid for it in items):
        return   # unit tests of the report code: not application test cases
    ids = {}
    for it in items:
        meta = tc_meta(it)
        if meta is None:
            raise pytest.UsageError(f"{it.nodeid} has no @pytest.mark.tc metadata")
        if meta["id"] in ids:
            raise pytest.UsageError(f"Duplicate test-case id {meta['id']}: {it.nodeid} and {ids[meta['id']]}")
        ids[meta["id"]] = it.nodeid
    wanted = {t for t in os.getenv("TEST_IDS", "").replace(",", " ").split() if t}
    if wanted:
        unknown = wanted - set(ids)
        if unknown:
            raise pytest.UsageError(f"Unknown test-case id(s): {', '.join(sorted(unknown))}")
        keep = [it for it in items if tc_meta(it)["id"] in wanted]
        config.hook.pytest_deselected(items=[it for it in items if it not in keep])
        items[:] = keep
    total = int(os.getenv("SHARD_TOTAL", "0") or 0)
    if total > 1:
        keep, drop = shard_items(items, int(os.environ["SHARD_INDEX"]), total)
        items[:] = keep
        config.hook.pytest_deselected(items=drop)


def pytest_collection_finish(session):
    out = os.getenv("CATALOG_OUT")
    if out:
        cat = []
        for it in session.items:
            meta = tc_meta(it)
            meta["nodeid"] = it.nodeid
            cat.append(meta)
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(cat, indent=2, ensure_ascii=False), encoding="utf-8")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed"):
        meta = tc_meta(item)
        if meta:
            rep.user_properties.append(("tc", json.dumps(meta)))
        drv = item.funcargs.get("driver") if hasattr(item, "funcargs") else None
        if rep.failed and drv is not None:
            shots = settings.RESULTS_DIR / "Screenshots"
            shots.mkdir(parents=True, exist_ok=True)
            fn = shots / f"{(meta or {}).get('id', 'unknown')}_{int(time.time())}.png"
            try:
                drv.save_screenshot(str(fn))
                rep.user_properties.append(("screenshot", fn.name))
            except Exception as exc:  # noqa: BLE001
                rep.user_properties.append(("screenshot_error", str(exc)))


def pytest_runtest_logreport(report):
    """Runs on the controller (also under xdist)."""
    props = dict(report.user_properties)
    if report.outcome == "rerun":
        _reruns[report.nodeid] += 1
        return
    final_phase = report.when == "call" or (report.when == "setup" and report.outcome != "passed") \
        or (report.when == "teardown" and report.outcome == "failed" and report.nodeid not in _results)
    if not final_phase:
        return
    if "tc" not in props and report.nodeid in _results:
        return
    meta = json.loads(props["tc"]) if "tc" in props else {"id": report.nodeid, "module": "Unknown", "name": report.nodeid,
                                                          "priority": "", "critical": False}
    status = {"passed": "Passed", "failed": "Failed", "skipped": "Skipped"}[report.outcome]
    reason = ""
    if report.outcome == "skipped":
        lr = report.longrepr
        reason = lr[2].replace("Skipped: ", "") if isinstance(lr, tuple) else str(lr)
    elif report.outcome == "failed":
        reason = report.longreprtext[-3000:]
    if report.when == "setup" and report.outcome == "failed":
        reason = "Setup failed (sign-in or app start):\n" + reason   # still a failure: it is shown and counted as one
    _results[report.nodeid] = {
        **meta, "nodeid": report.nodeid, "status": status, "duration_s": round(report.duration, 3),
        "reason": reason, "screenshot": props.get("screenshot", ""), "reruns": 0,
        "metrics": {k[7:]: v for k, v in props.items() if k.startswith("metric:")},
        "worker": getattr(report, "node", None) and getattr(report.node, "gateway", None) and report.node.gateway.id or "main",
    }
    if not os.getenv("PYTEST_XDIST_WORKER"):
        _write_results(1)   # after every test, so a shard that is stopped or times out keeps what it really ran


def pytest_sessionfinish(session, exitstatus):
    if hasattr(session.config, "workerinput"):  # xdist worker; controller writes
        return
    _write_results(exitstatus)


def _write_results(exitstatus):
    for nid, r in _results.items():
        r["reruns"] = _reruns.get(nid, 0)
    out = settings.RESULTS_DIR / "JSON" / "shards"
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "shard": settings.SHARD_NAME,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "duration_s": round(time.time() - _started, 2),
        "exit_status": int(exitstatus),
        "results": list(_results.values()),
    }
    tmp = out / f"{settings.SHARD_NAME}.json.tmp"
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, out / f"{settings.SHARD_NAME}.json")
