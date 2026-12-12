import json, os, time, uuid
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
import helpers

RESULTS = os.path.join(helpers.HERE, "results")
for d in ("raw", "screenshots", "logs"):
    os.makedirs(os.path.join(RESULTS, d), exist_ok=True)
WORKER = os.environ.get("PYTEST_XDIST_WORKER", "main")


def _options(width=1366, height=900):
    o = Options()
    for a in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu", f"--window-size={width},{height}", "--lang=en-US"):
        o.add_argument(a)
    o.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    return o


@pytest.fixture(scope="session")
def driver():
    d = webdriver.Chrome(options=_options())
    d.set_page_load_timeout(90); d.implicitly_wait(0)
    yield d
    d.quit()


@pytest.fixture()
def fresh(driver):
    driver.set_window_size(1366, 900)
    yield driver
    driver.set_window_size(1366, 900)


def pytest_configure(config):
    config._ferovia_started = time.time()


def _category(item):
    return os.path.basename(str(item.fspath)).replace("test_", "").replace(".py", "").split("_", 1)[-1].replace("_", " ").title()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" or (rep.when == "setup" and rep.outcome in ("failed", "skipped")):
        d = item.funcargs.get("driver") or item.funcargs.get("fresh")
        shot = logf = ""
        if rep.outcome == "failed" and d is not None:
            tag = uuid.uuid4().hex[:8]
            try:
                shot = f"screenshots/{item.name[:60].replace('/', '_').replace('[', '_').replace(']', '')}_{tag}.png"
                d.save_screenshot(os.path.join(RESULTS, shot))
            except Exception: shot = ""
            try:
                logf = f"logs/{tag}.log"
                with open(os.path.join(RESULTS, logf), "w", encoding="utf8") as f:
                    f.write(f"URL: {d.current_url}\n"); [f.write(json.dumps(e) + "\n") for e in d.get_log("browser")]
            except Exception: logf = ""
        marker = item.get_closest_marker("critical")
        rec = {"id": item.nodeid, "name": item.name, "module": os.path.basename(str(item.fspath)), "category": _category(item),
               "critical": bool(marker), "outcome": rep.outcome, "duration": round(rep.duration, 2),
               "reason": (str(rep.longrepr.reprcrash.message)[:400] if rep.outcome == "failed" and hasattr(rep.longrepr, "reprcrash") else (str(rep.longrepr[2])[:200] if rep.outcome == "skipped" and isinstance(rep.longrepr, tuple) else "")),
               "rerun": getattr(rep, "rerun", 0) if hasattr(rep, "rerun") else 0, "screenshot": shot, "console_log": logf, "worker": WORKER, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with open(os.path.join(RESULTS, "raw", f"{WORKER}.jsonl"), "a", encoding="utf8") as f:
            f.write(json.dumps(rec) + "\n")
