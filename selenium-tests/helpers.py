import json, os, re, time
import requests
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

HERE = os.path.dirname(os.path.abspath(__file__))
BASE_URL = (os.environ.get("BASE_URL") or "https://priyadarshini0908.github.io/Ferovia/").rstrip("/") + "/"
CREDS = {
    "admin": ("admin@ferovia.local", os.environ.get("SEED_ADMIN_PASSWORD", "")),
    "operator": ("operator@ferovia.local", os.environ.get("SEED_OPERATOR_PASSWORD", "")),
    # qc@ is seeded with the viewer secret and engineer@ with the operator secret (core seed_demo)
    "qc": ("qc@ferovia.local", os.environ.get("SEED_VIEWER_PASSWORD", "")),
    "engineer": ("engineer@ferovia.local", os.environ.get("SEED_OPERATOR_PASSWORD", "")),
}
ROLES = ["admin", "operator", "qc", "engineer"]                  # demo accounts: Admin + one Employee per seeded designation
TITLE = {"admin": "admin", "operator": "process operator", "qc": "qc analyst", "engineer": "process engineer"}   # badge text (lower case)


def _api_from_config():
    if os.environ.get("API_URL"):
        return os.environ["API_URL"]
    try:
        m = re.search(r'API_BASE_URL:\s*"([^"]+)"', requests.get(BASE_URL + "config.js", timeout=30).text)
        if m: return m.group(1)
    except requests.RequestException:
        pass
    return "https://ferovia-backend-knl6.onrender.com/"


API_URL = _api_from_config().rstrip("/") + "/"
_tokens = None


def tokens():
    global _tokens
    if _tokens is None:
        p = os.path.join(HERE, "tokens.json")
        _tokens = json.load(open(p)) if os.path.exists(p) else {}
    return _tokens


def token(role):
    """Access token for a role, or None (the test is then Skipped, never passed)."""
    t = tokens().get(role)
    if t: return t
    email, pw = CREDS[role]
    if not pw: return None
    for _ in range(5):
        r = requests.post(API_URL + "api/auth/login/", json={"email": email, "password": pw}, timeout=90)
        if r.status_code == 200:
            d = r.json(); tokens()[role] = {"access": d["access"], "refresh": d["refresh"], "user": d.get("user")}; return tokens()[role]
        if r.status_code != 429: return None
        time.sleep(15)
    return None


def auth(role):
    t = token(role)
    return {"Authorization": "Bearer " + t["access"]} if t else None


# The upstream checklist a batch needs before it may be started (media + lots, sterilisation, seed train, probe calibration, strain).
UPSTREAM_RECORDS = [
    ("media", {"medium_name": "YPD", "components": [{"name": "Glucose", "quantity": 20, "unit": "g/L", "lot_number": "LOT-G-001"},
                                                    {"name": "Yeast extract", "quantity": 10, "unit": "g/L", "lot_number": "LOT-Y-014"}]}),
    ("sterilisation", {"temperature_c": 121, "hold_minutes": 20}),
    ("seed-train", {"seed_id": "SEED-AUTO-001", "inoculum_volume_ml": 50, "od600": 4.2, "age_hours": 16}),
    ("calibration", {"probe": "ph", "buffer_low": 4.01, "buffer_high": 7.0}),
    ("calibration", {"probe": "do", "buffer_low": 0, "buffer_high": 100}),
    ("strain", {"cell_bank_id": "MCB-AUTO-01", "passage_number": 3}),
]


def record_upstream(batch_id, role="admin"):
    """Record the whole upstream checklist through the API (the server will not start a batch without it)."""
    for name, body in UPSTREAM_RECORDS:
        r = api("PUT", f"api/batches/{batch_id}/upstream/{name}/", role, json=body)
        assert r.status_code == 200, f"upstream {name}: {r.status_code} {r.text}"


def start_batch(batch_id, role="admin"):
    """Planned -> record the upstream checklist -> Running, the way the lifecycle requires."""
    record_upstream(batch_id, role)
    r = api("PATCH", f"api/batches/{batch_id}/", role, json={"status": "active"})
    assert r.status_code == 200, f"start: {r.status_code} {r.text}"


def api(method, path, role=None, **kw):
    headers = kw.pop("headers", {})
    if role:
        a = auth(role)
        if a is None: raise RuntimeError("no credentials for " + role)
        headers.update(a)
    for _ in range(4):
        r = requests.request(method, API_URL + path.lstrip("/"), headers=headers, timeout=120, **kw)
        if r.status_code != 429: return r
        time.sleep(10)
    return r


def by_tid(tid):
    return (By.CSS_SELECTOR, f'[data-testid="{tid}"]')


def wait(driver, timeout=25):
    # The app draws a page, fetches its data and draws it again, so a node found a moment ago can be replaced before it is checked.
    # That is not a failure yet: the wait looks the element up again until the deadline (and still fails at the deadline).
    return WebDriverWait(driver, timeout, ignored_exceptions=(StaleElementReferenceException,))


def find(driver, tid, timeout=25):
    return wait(driver, timeout).until(EC.presence_of_element_located(by_tid(tid)))


def has(driver, tid, timeout=12):
    try:
        wait(driver, timeout).until(EC.presence_of_element_located(by_tid(tid))); return True
    except TimeoutException:
        return False


def absent(driver, tid, settle=2.5):
    time.sleep(settle)
    return len(driver.find_elements(*by_tid(tid))) == 0


def settle_page(driver, timeout=25):
    """Wait until the SPA shows a shell (nav or login), i.e. app.js executed."""
    wait(driver, timeout).until(lambda d: d.find_elements(By.CSS_SELECTOR, "nav, .auth"))


def go(driver, route, role=None):
    """Open a hash route as a role (None = signed out)."""
    # swap accounts on a same-origin page that runs no app code: a request still in flight from the previous account
    # could otherwise refresh or clear the new session (and blacklist the cached refresh token)
    driver.get(BASE_URL + "config.js")
    t = None
    if role:
        t = token(role)
        if t is None:
            import pytest; pytest.skip(f"no token for {role}: CI secret missing or account not seeded")
    driver.execute_script("localStorage.removeItem('fa');localStorage.removeItem('fr');localStorage.removeItem('fu');"
                          "if(arguments[0]){localStorage.setItem('fa',arguments[0]);localStorage.setItem('fr',arguments[1]);localStorage.setItem('fu',arguments[2]);}",
                          t and t["access"], t and t["refresh"], json.dumps((t or {}).get("user") or {}))
    driver.get(BASE_URL + "?v=sel#/" + route.lstrip("#/"))
    settle_page(driver)


def text(driver):
    return driver.find_element(By.TAG_NAME, "body").text


def _until_settled(driver, timeout, act):
    """Run act() (find, then use, an element) and, if the page redrew in between, find it again: until the deadline, then fail with the real error."""
    end = time.time() + timeout
    while True:
        try:
            return act()
        except StaleElementReferenceException:
            if time.time() > end:
                raise
            time.sleep(0.2)


def type_into(driver, tid, value):
    def act():
        el = find(driver, tid); el.clear(); el.send_keys(value); return el
    return _until_settled(driver, 10, act)


def click(driver, tid, timeout=25):
    def act():
        el = wait(driver, timeout).until(EC.element_to_be_clickable(by_tid(tid)))
        driver.execute_script("arguments[0].scrollIntoView({block:'center'})", el); el.click(); return el
    return _until_settled(driver, 10, act)


def hash_now(driver):
    return driver.execute_script("return location.hash")
