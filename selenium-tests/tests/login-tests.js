"use strict";
/* Ferovia web E2E suite (selenium-webdriver + Mocha): login, validation, roles, navigation, logout, session, UI checks.
 * Writes report-out-login/Login_Test_Report.xlsx (Summary + Details) and login-results.json.
 *
 * Meant for a LOCAL backend and a local copy of web/. Tests that send wrong credentials or create data are never
 * executed against any other host (the live server has a login rate limit); they are reported "Not executed".
 *
 *   WEB_URL=http://127.0.0.1:5500/ API_URL=http://127.0.0.1:8000/ SEED_ADMIN_PASSWORD=.. SEED_OPERATOR_PASSWORD=..
 *   SEED_VIEWER_PASSWORD=.. npm run login-tests          (in selenium-tests/)
 */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const ExcelJS = require("exceljs");
const { Builder, By, Key, logging } = require("selenium-webdriver");
const chrome = require("selenium-webdriver/chrome");

const WEB = (process.env.WEB_URL || "http://127.0.0.1:5500/").replace(/\/?$/, "/");
const API = (process.env.API_URL || "http://127.0.0.1:8000/").replace(/\/?$/, "/");
const LOCAL = [WEB, API].every((u) => ["127.0.0.1", "localhost"].includes(new URL(u).hostname));
const OUT = process.env.REPORT_DIR || path.join(__dirname, "..", "report-out-login");

const ROLES = ["admin", "engineer", "operator", "qc"];
const EMAIL = (r) => `${r}@ferovia.local`;
const PASSWORD = { // qc@ is seeded with the viewer secret, engineer@ with the operator secret (seed_demo)
  admin: process.env.SEED_ADMIN_PASSWORD, engineer: process.env.SEED_OPERATOR_PASSWORD,
  operator: process.env.SEED_OPERATOR_PASSWORD, qc: process.env.SEED_VIEWER_PASSWORD,
};
const BADGE = { admin: "ADMIN", engineer: "PROCESS ENGINEER", operator: "PROCESS OPERATOR", qc: "QC ANALYST" };
const VIEWPORTS = { desktop: [1366, 900], tablet: [800, 1000], mobile: [500, 850] };

let driver;
let batchId = null;
const CASES = [];

/* Every case is registered at load time, so one that never runs stays "Not executed" in the report. */
function tc(id, module, name, steps, expected, fn, { localOnly = false } = {}) {
  const row = { id, module, name, steps, expected, actual: "", status: "Not executed", duration: 0 };
  CASES.push(row);
  it(`${id} ${name}`, async function () {
    if (localOnly && !LOCAL) { row.actual = "Not run: only allowed against a local backend"; this.skip(); }
    const start = Date.now();
    try {
      const actual = await fn();
      row.status = "Passed";
      row.actual = actual || expected;
    } catch (e) {
      row.status = "Failed";
      row.actual = String((e && e.message) || e).split("\n")[0].slice(0, 500);
      throw e;
    } finally {
      row.duration = (Date.now() - start) / 1000;
    }
  });
}

// ------------------------------------------------------------------ browser helpers
const css = (tid) => By.css(`[data-testid="${tid}"]`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const js = (code, ...args) => driver.executeScript(code, ...args);
const hash = () => js("return location.hash");
const stored = (key) => js("return localStorage.getItem(arguments[0])", key);
const present = async (tid) => (await driver.findElements(css(tid))).length > 0;

async function until(fn, what, ms = 10000) {
  const end = Date.now() + ms;
  for (;;) {
    let v;
    try { v = await fn(); } catch (e) { if (!/stale|no such element/i.test(`${e.name} ${e.message}`)) throw e; }
    if (v) return v;
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await sleep(60);
  }
}
const seen = (tid, ms) => until(async () => {
  const els = await driver.findElements(css(tid));
  return els.length && (await els[0].isDisplayed()) ? els[0] : null;
}, tid, ms);
// the app redraws a page when fresh data arrives, so an element can be replaced between finding and using it
const text = (tid) => until(async () => ({ t: await (await seen(tid)).getText() }), `text of ${tid}`).then((r) => r.t);
const click = (tid, ms) => until(async () => {
  const el = await seen(tid, ms);
  await js("arguments[0].scrollIntoView({block: 'center'})", el);
  await el.click();
  return true;
}, `click on ${tid}`, ms);
const idle = () => until(() => js("return !document.querySelector('.spin') && document.getElementById('app').children.length > 0"), "page to finish loading", 20000);

// The server will not start a batch without its upstream checklist (media + lots, sterilisation, seed train, probe calibration, strain).
const UPSTREAM = [
  ["media", { medium_name: "YPD", components: [{ name: "Glucose", quantity: 20, unit: "g/L", lot_number: "LOT-G-001" }, { name: "Yeast extract", quantity: 10, unit: "g/L", lot_number: "LOT-Y-014" }] }],
  ["sterilisation", { temperature_c: 121, hold_minutes: 20 }],
  ["seed-train", { seed_id: "SEED-AUTO-001", inoculum_volume_ml: 50, od600: 4.2, age_hours: 16 }],
  ["calibration", { probe: "ph", buffer_low: 4.01, buffer_high: 7.0 }],
  ["calibration", { probe: "do", buffer_low: 0, buffer_high: 100 }],
  ["strain", { cell_bank_id: "MCB-AUTO-01", passage_number: 3 }],
];
async function startBatch(token, id) {
  for (const [name, body] of UPSTREAM) {
    const r = await apiCall("PUT", `api/batches/${id}/upstream/${name}/`, token, body);
    assert.strictEqual(r.status, 200, `upstream ${name}: ${r.status}`);
  }
  const r = await apiCall("PATCH", `api/batches/${id}/`, token, { status: "active" });
  assert.strictEqual(r.status, 200, `could not start the test batch: ${r.status}`);
}

async function apiCall(method, pathPart, token, body) {
  const res = await fetch(API + pathPart, {
    method,
    headers: Object.assign({ "Content-Type": "application/json" }, token ? { Authorization: `Bearer ${token}` } : {}),
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch (e) { /* no body */ }
  return { status: res.status, data };
}
async function apiLogin(role) {
  assert.ok(PASSWORD[role], `no password in the environment for ${role}`);
  const r = await apiCall("POST", "api/auth/login/", null, { email: EMAIL(role), password: PASSWORD[role] });
  assert.strictEqual(r.status, 200, `API login for ${role} returned ${r.status}`);
  return r.data;
}

const appUrl = (route) => `${WEB}?api=${encodeURIComponent(API)}#/${route}`;
async function loggedOut(route = "login") {
  await driver.get(appUrl("login"));
  await js("localStorage.clear(); sessionStorage.clear()");
  await driver.get(appUrl(route));
  await driver.navigate().refresh();
}
async function signedIn(role, route = "dashboard") {
  const s = await apiLogin(role);
  await driver.get(appUrl("login"));
  await js("localStorage.clear(); localStorage.setItem('fa', arguments[0]); localStorage.setItem('fr', arguments[1]); localStorage.setItem('fu', arguments[2]); localStorage.setItem('ferovia_api', arguments[3])",
    s.access, s.refresh, JSON.stringify(s.user), API);
  await driver.get(appUrl(route));
  await driver.navigate().refresh();
  await idle();
  return s;
}
async function typeInto(tid, value) {
  const el = await seen(tid);
  await el.clear();
  // long and non-ASCII strings are set directly: ChromeDriver's keyboard path cannot type all of them
  if (value.length > 60 || /[^\x20-\x7e]/.test(value)) {
    await js("arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('input', {bubbles: true}))", el, value);
  } else if (value) await el.sendKeys(value);
}
async function submitLogin(email, password) {
  await typeInto("login_email_input", email);
  await typeInto("login_password_input", password);
  await click("login_submit_btn");
}
async function size(name) {
  const [width, height] = VIEWPORTS[name];
  await driver.manage().window().setRect({ width, height });
}

// ------------------------------------------------------------------ suite
describe("Ferovia web: login-tests.js", function () {
  this.timeout(90000);

  before(async () => {
    const options = new chrome.Options().addArguments("--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--window-size=1366,900", "--lang=en-US");
    const prefs = new logging.Preferences();
    prefs.setLevel(logging.Type.BROWSER, logging.Level.ALL);
    options.setLoggingPrefs(prefs);
    driver = await new Builder().forBrowser("chrome").setChromeOptions(options).build();
    if (LOCAL) { // one active batch with one sample, for the per-role control checks
      const admin = await apiLogin("admin");
      const b = await apiCall("POST", "api/batches/", admin.access, { batch_code: `JS-${Date.now().toString(36).toUpperCase()}`, name: "login-tests.js", organism: "Saccharomyces cerevisiae" });
      assert.strictEqual(b.status, 201, "could not create the test batch");
      batchId = b.data.id;
      await startBatch(admin.access, batchId);   // planned -> upstream records -> running
      const s = await apiCall("POST", `api/batches/${batchId}/samples/`, admin.access, { time_h: 0, biomass_g_l: 1, substrate_g_l: 20, product_g_l: 0 });
      assert.strictEqual(s.status, 201, "could not create the test sample");
    }
  });

  after(async () => {
    await writeReports();
    if (driver) await driver.quit();
    if (LOCAL && batchId) { const a = await apiLogin("admin"); await apiCall("DELETE", `api/batches/${batchId}/`, a.access); }
  });

  let n = 0;
  const id = (prefix) => `${prefix}_${String(++n).padStart(3, "0")}`;

  describe("Login screen", () => {
    for (const vp of Object.keys(VIEWPORTS)) {
      for (const tid of ["login_title_text", "login_subtitle_text", "login_email_input", "login_password_input", "login_submit_btn"]) {
        tc(id("LOGIN_UI"), "Login UI", `${tid} is displayed (${vp})`, `Open the login page at ${VIEWPORTS[vp].join("x")}`, "Element displayed", async () => {
          await size(vp); await loggedOut(); await seen(tid);
        });
      }
      tc(id("LOGIN_UI"), "Login UI", `no horizontal scrolling (${vp})`, `Open the login page at ${VIEWPORTS[vp].join("x")}`, "Page is not wider than the window", async () => {
        await size(vp); await loggedOut(); await seen("login_title_text");
        const over = await js("return document.documentElement.scrollWidth - window.innerWidth");
        assert.ok(over <= 1, `page is ${over}px wider than the window`);
      });
    }
    const attrs = [
      ["login_email_input", "type", "email"], ["login_password_input", "type", "password"],
      ["login_email_input", "autocomplete", "username"], ["login_password_input", "autocomplete", "current-password"],
      ["login_submit_btn", "type", "submit"],
    ];
    for (const [tid, attr, want] of attrs) {
      tc(id("LOGIN_UI"), "Login UI", `${tid} has ${attr}="${want}"`, `Read the ${attr} attribute`, want, async () => {
        await size("desktop"); await loggedOut();
        const got = await (await seen(tid)).getAttribute(attr);
        assert.strictEqual(got, want); return got;
      });
    }
    const texts = [["login_title_text", "FEROVIA"], ["login_subtitle_text", "MONITOR. PREDICT. VERIFY."], ["login_submit_btn", "Sign In"]];   // the wordmark and the tagline are shown in capitals
    for (const [tid, want] of texts) {
      tc(id("LOGIN_UI"), "Login UI", `${tid} reads "${want}"`, "Read the text", want, async () => {
        await loggedOut(); const got = (await text(tid)).trim(); assert.strictEqual(got, want); return got;
      });
    }
    for (const tid of ["login_register_btn", "register_title_text", "nav_dashboard_tab", "nav_profile_tab", "profile_logout_btn", "login_error_banner", "login_qr_apk_img", "login_qr_apk_text"]) {   // no app-download QR: the college does not want an APK
      tc(id("LOGIN_UI"), "Login UI", `${tid} is absent before signing in`, "Open the login page", "Element absent", async () => {
        await loggedOut(); await seen("login_title_text"); assert.ok(!(await present(tid)), `${tid} is present`);
      });
    }
    tc(id("LOGIN_UI"), "Login UI", "both fields start empty", "Open the login page", "Empty email and password", async () => {
      await loggedOut();
      assert.strictEqual(await (await seen("login_email_input")).getAttribute("value"), "");
      assert.strictEqual(await (await seen("login_password_input")).getAttribute("value"), "");
    });
  });

  describe("Login validation (local backend only)", () => {
    const good = () => PASSWORD.admin || "";
    const bad = [
      ["both fields empty", () => ["", ""]], ["email empty", () => ["", "Whatever#123"]], ["password empty", () => [EMAIL("admin"), ""]],
      ["email only spaces", () => ["     ", "Whatever#123"]], ["password only spaces", () => [EMAIL("admin"), "        "]],
      ...["admin", "admin@", "@ferovia.local", "admin.ferovia.local", "admin@@ferovia.local", "admin@ferovia", "ad min@ferovia.local",
        "admin@ferovia..local", "admin@.ferovia.local", "admin,ferovia.local", "admin@ferovia,local", "<admin@ferovia.local>",
        "admin@ferovia.local.", "mailto:admin@ferovia.local", "admin#ferovia.local", "admin@ferovia.local;", "\"admin\"@ferovia"]
        .map((e) => [`malformed email ${JSON.stringify(e)}`, () => [e, good()]]),
      ...["nobody@ferovia.local", "admin@ferovia.com", "admin@ferovia.locall", "admin1@ferovia.local", "root@ferovia.local",
        "administrator@ferovia.local", "admin+x@ferovia.local", "admin@example.com", "test@test.com", "adm1n@ferovia.local"]
        .map((e) => [`unknown account ${e}`, () => [e, good()]]),
      ["wrong password", () => [EMAIL("admin"), "WrongPassword#1"]],
      ["password with one extra character", () => [EMAIL("admin"), good() + "x"]],
      ["password missing its last character", () => [EMAIL("admin"), good().slice(0, -1)]],
      ["password missing its first character", () => [EMAIL("admin"), good().slice(1)]],
      ["password in upper case", () => [EMAIL("admin"), good().toUpperCase() === good() ? good() + "A" : good().toUpperCase()]],
      ["password in lower case", () => [EMAIL("admin"), good().toLowerCase() === good() ? good() + "a" : good().toLowerCase()]],
      ["password reversed", () => [EMAIL("admin"), [...good()].reverse().join("")]],
      ["password doubled", () => [EMAIL("admin"), good() + good()]],
      ["password equal to the email", () => [EMAIL("admin"), EMAIL("admin")]],
      ["another account's password", () => [EMAIL("admin"), PASSWORD.qc]],
      ...["123456", "password", "admin", "Password@123", "qwerty", "letmein", "null", "undefined", "true", "0"]
        .map((p) => [`common password ${p}`, () => [EMAIL("admin"), p]]),
      ...["' OR '1'='1", "admin'--", "\" OR \"\"=\"", "1; DROP TABLE users;--", "' UNION SELECT NULL--", "${7*7}", "{{7*7}}", "%00", "../../etc/passwd", "*)(uid=*))(|(uid=*"]
        .flatMap((p) => [[`injection string as password ${p}`, () => [EMAIL("admin"), p]], [`injection string as email ${p}`, () => [p, good()]]]),
      ["script tag as email", () => ["<script>window.__x=1</script>@ferovia.local", "x"]],
      ["image onerror as password", () => [EMAIL("admin"), "<img src=x onerror=window.__x=1>"]],
      ["very long email (300 characters)", () => ["a".repeat(300) + "@ferovia.local", good()]],
      ["very long password (500 characters)", () => [EMAIL("admin"), "P".repeat(500)]],
      ["very long password (5000 characters)", () => [EMAIL("admin"), "Aa1!".repeat(1250)]],
      ["non-Latin email", () => ["админ@ferovia.local", good()]], ["non-Latin password", () => [EMAIL("admin"), "пароль-密码-🔑"]],
      ...ROLES.map((r) => [`wrong password for ${r}`, () => [EMAIL(r), "Not-The-Password#9"]]),
    ];
    for (const [name, make] of bad) {
      tc(id("LOGIN_NEG"), "Login validation", `rejects: ${name}`, "Enter the values and press Sign In",
        "Error shown, still on the login page, no session stored", async () => {
          await size("desktop"); await loggedOut();
          const [email, password] = make();
          await submitLogin(email, password);
          const msg = await text("login_error_banner");
          assert.ok(msg.trim(), "empty error message");
          assert.ok((await hash()).startsWith("#/login"), "left the login page");
          assert.strictEqual(await stored("fa"), null, "an access token was stored");
          assert.ok(!(await js("return window.__x === 1")), "injected markup ran");
          return `Error: ${msg.slice(0, 120)}`;
        }, { localOnly: true });
    }
    tc(id("LOGIN_NEG"), "Login validation", "error message does not reveal whether the account exists", "Compare unknown email and wrong password", "Same message", async () => {
      await loggedOut(); await submitLogin("nobody@ferovia.local", "Wrong#Pass1"); const a = await text("login_error_banner");
      await loggedOut(); await submitLogin(EMAIL("admin"), "Wrong#Pass1"); const b = await text("login_error_banner");
      assert.strictEqual(a, b); return a;
    }, { localOnly: true });
    tc(id("LOGIN_NEG"), "Login validation", "a correct attempt succeeds after a failed one", "Wrong password, then the right one", "Dashboard opens", async () => {
      await loggedOut(); await submitLogin(EMAIL("admin"), "Wrong#Pass1"); await seen("login_error_banner");
      await submitLogin(EMAIL("admin"), PASSWORD.admin); await seen("dashboard_title_text", 20000);
    }, { localOnly: true });
  });

  describe("Sign in", () => {
    const variants = [
      ["exact email, button", (r) => submitLogin(EMAIL(r), PASSWORD[r])],
      ["email in upper case", (r) => submitLogin(EMAIL(r).toUpperCase(), PASSWORD[r])],
      ["spaces around the email", (r) => submitLogin(`  ${EMAIL(r)}  `, PASSWORD[r])],
      ["Enter key instead of the button", async (r) => {
        await typeInto("login_email_input", EMAIL(r));
        await (await seen("login_password_input")).sendKeys(PASSWORD[r], Key.ENTER);
      }],
    ];
    for (const role of ROLES) {
      for (const [name, act] of variants) {
        tc(id("SIGNIN"), "Sign in", `${role}: ${name}`, "Sign in on the login page", "Dashboard opens with the role badge", async () => {
          assert.ok(PASSWORD[role], "no password in the environment");
          await size("desktop"); await loggedOut(); await act(role);
          await seen("dashboard_title_text", 20000);
          const badge = (await text("dashboard_role_badge")).trim().toUpperCase();
          assert.strictEqual(badge, BADGE[role]); return `Dashboard, badge ${badge}`;
        });
      }
    }
  });

  describe("Session", () => {
    async function signInOnPage(role) {
      await loggedOut(); await submitLogin(EMAIL(role), PASSWORD[role]); await seen("dashboard_title_text", 20000);
    }
    for (const role of ROLES) {
      tc(id("SESSION"), "Session", `${role}: access and refresh tokens are stored`, "Sign in on the login page", "Two JWTs in storage", async () => {
        await signInOnPage(role);
        for (const k of ["fa", "fr"]) assert.strictEqual(((await stored(k)) || "").split(".").length, 3, `${k} is not a JWT`);
      });
      tc(id("SESSION"), "Session", `${role}: the password is not kept in the browser`, "Sign in, read all storage and cookies", "Password nowhere", async () => {
        await signInOnPage(role);
        const all = await js("return JSON.stringify(localStorage) + JSON.stringify(sessionStorage) + document.cookie");
        assert.ok(!all.includes(PASSWORD[role]), "password found in browser storage");
      });
      tc(id("SESSION"), "Session", `${role}: reload keeps the session`, "Sign in and reload", "Still on the dashboard", async () => {
        await signedIn(role); await driver.navigate().refresh(); await seen("dashboard_title_text"); assert.ok(!(await present("login_title_text")));
      });
      tc(id("SESSION"), "Session", `${role}: an invalid access token is renewed with the refresh token`, "Leave the app, corrupt the access token, open the app again", "Dashboard loads with a new token", async () => {
        await signedIn(role);
        // leave first: a page that is still running could start a renewal that the next page load would cut off
        await driver.get(WEB + "favicon.svg");
        await js("localStorage.setItem('fa', 'not-a-token')");
        await driver.get(appUrl("dashboard"));
        await until(async () => ((await stored("fa")) || "").split(".").length === 3, "a new access token", 20000);
        await seen("dashboard_total_card", 20000);
      });
      tc(id("SESSION"), "Session", `${role}: invalid access and refresh tokens end the session`, "Corrupt both tokens and reload", "Login page, storage cleared", async () => {
        await signedIn(role);
        await js("localStorage.setItem('fa', 'bad'); localStorage.setItem('fr', 'bad')"); await driver.navigate().refresh();
        await seen("login_title_text", 20000);
        assert.strictEqual(await stored("fa"), null);
      });
      tc(id("SESSION"), "Session", `${role}: the stored account matches the server`, "Compare storage with api/auth/profile/", "Same email and permissions", async () => {
        const s = await signedIn(role);
        const me = (await apiCall("GET", "api/auth/profile/", s.access)).data;
        const kept = JSON.parse(await stored("fu"));
        assert.strictEqual(kept.email, me.email); assert.deepStrictEqual([...kept.permissions].sort(), [...me.permissions].sort());
        return `${me.email}: ${me.permissions.length} permissions`;
      });
    }
    for (const p of ["api/auth/profile/", "api/batches/", "api/dashboard/summary/", "api/alerts/", "api/organisms/"]) {
      tc(id("SESSION"), "Session", `GET ${p} without a token is refused`, "Call the API anonymously", "401", async () => {
        const r = await apiCall("GET", p); assert.strictEqual(r.status, 401); return `HTTP ${r.status}`;
      });
    }
  });

  describe("Route guard (signed out)", () => {
    for (const route of ["", "dashboard", "batches", "batches/new", "batches/1", "batches/1/edit", "twin", "afie", "alerts", "profile",
      "settings", "roles", "organisms", "set-password", "register", "no-such-page"]) {
      tc(id("GUARD"), "Route guard", `#/${route} sends a visitor to the login page`, `Open #/${route} with no session`, "Login page", async () => {
        await size("desktop"); await loggedOut(route);
        await seen("login_title_text"); await until(async () => (await hash()) === "#/login", "#/login");
        assert.ok(!(await present("nav_dashboard_tab")));
      });
    }
  });

  describe("Roles", () => {
    const planner = (r) => r === "admin" || r === "engineer";
    const TABS = [["nav_dashboard_tab", () => true], ["nav_batches_tab", () => true], ["nav_digital_twin_tab", () => false],
      ["nav_afie_tab", () => false], ["nav_alerts_tab", () => true], ["nav_profile_tab", () => true]];   // Simulator and AFIE live in the Analysis tab of a batch now
    const ROUTES = [
      ["dashboard", () => "dashboard_title_text"], ["batches", () => "batches_title_text"], ["alerts", () => "alerts_title_text"],
      ["profile", () => "profile_title_text"],
      ["twin", (r) => (planner(r) ? "twin_title_text" : "dashboard_title_text")],
      ["afie", (r) => (planner(r) ? "afie_title_text" : "dashboard_title_text")],
      ["settings", () => "profile_title_text"],   // Users and employees are a section of Settings now; the old link lands there
      ["organisms", (r) => (planner(r) ? "organisms_title_text" : "profile_title_text")],
      ["roles", (r) => (r === "admin" ? "roles_title_text" : "profile_title_text")],
      ["batches/new", (r) => (planner(r) ? "batch_form_title_text" : "batches_title_text")],
      ["set-password", () => "dashboard_title_text"], ["no-such-page", () => "dashboard_title_text"],
    ];
    const DETAIL = [ // control, who sees it
      ["batch_detail_edit_btn", ["admin", "engineer"]], ["batch_tab_analysis", ["admin", "engineer"]],
      ["batch_detail_delete_btn", ["admin"]], ["batch_detail_complete_btn", ["admin", "engineer"]],
      ["batch_detail_sample_form", ["admin", "qc"]], ["batch_detail_report_btn", ["admin", "engineer", "qc"]],
      ["batch_report_section_title_text", ["admin", "engineer", "qc"]], ["batch_detail_pause_btn", ["admin", "operator"]],
      ["batch_detail_abort_btn", ["admin", "operator"]], ["batch_detail_reading_form", ["admin", "operator"]],
      ["batch_detail_sample_0_verify_btn", ["qc"]], ["batch_detail_sample_0_delete_btn", ["admin"]],
    ];
    const DETAIL_TAB = { batch_detail_sample_form: "process", batch_detail_report_btn: "downstream", batch_report_section_title_text: "downstream", batch_detail_reading_form: "process", batch_detail_sample_0_verify_btn: "process", batch_detail_sample_0_delete_btn: "process" };
    const shown = (want) => (want ? "Shown" : "Hidden");
    for (const role of ROLES) {
      for (const [tab, may] of TABS) {
        const want = may(role);
        tc(id("ROLE_TAB"), "Roles", `${role}: ${tab} is ${shown(want).toLowerCase()}`, "Sign in and look at the navigation bar", shown(want), async () => {
          await size("desktop"); await signedIn(role); await seen("nav_profile_tab");
          assert.strictEqual(await present(tab), want);
        });
      }
      for (const [route, target] of ROUTES) {
        const want = target(role);
        tc(id("ROLE_ROUTE"), "Roles", `${role}: #/${route} shows ${want}`, `Sign in and open #/${route}`, want, async () => {
          await signedIn(role, route); await seen(want, 20000);
        });
      }
      tc(id("ROLE_ROUTE"), "Roles", `${role}: edit route of a batch`, "Open #/batches/<id>/edit", planner(role) ? "Edit form" : "Batch list", async () => {
        assert.ok(batchId, "no test batch");
        await signedIn(role, `batches/${batchId}/edit`);
        await seen(planner(role) ? "batch_form_title_text" : "batches_title_text", 20000);
      }, { localOnly: true });
      for (const tid of ["batches_add_btn", "batches_import_csv_btn"]) {
        const want = planner(role);
        tc(id("ROLE_UI"), "Roles", `${role}: ${tid} is ${shown(want).toLowerCase()}`, "Open the batch list", shown(want), async () => {
          await signedIn(role, "batches"); await seen("batches_count_text", 20000);
          assert.strictEqual(await present(tid), want);
        });
      }
      tc(id("ROLE_UI"), "Roles", `${role}: the Organism presets section is ${shown(planner(role)).toLowerCase()} in Settings`, "Open Settings", shown(planner(role)), async () => {
        await signedIn(role, "profile"); await seen("profile_summary_card", 20000);
        if (planner(role)) await seen("profile_organisms_btn", 20000);
        assert.strictEqual(await present("profile_organisms_btn"), planner(role));
        assert.strictEqual(await present("settings_organisms_title_text"), planner(role));
      });
      tc(id("ROLE_UI"), "Roles", `${role}: Users and employees and Roles and permissions are ${shown(role === "admin").toLowerCase()} in Settings`, "Open Settings", shown(role === "admin"), async () => {
        await signedIn(role, "profile");
        await seen(planner(role) ? "profile_organisms_btn" : "profile_summary_card", 20000);
        assert.strictEqual(await present("profile_admin_users_card"), role === "admin");
        assert.strictEqual(await present("profile_roles_btn"), role === "admin");
      });
      tc(id("ROLE_UI"), "Roles", `${role}: Settings reads My account first, then the sections, then About`, "Open Settings", "Sections in order", async () => {
        await signedIn(role, "profile"); await seen("profile_summary_card", 20000);
        await seen("settings_about_title_text", 20000);
        const want = ["settings_my_account_title_text", ...(role === "admin" ? ["settings_users_title_text", "settings_roles_title_text"] : []), ...(planner(role) ? ["settings_organisms_title_text"] : []), "settings_about_title_text"];
        const ys = await js("return arguments[0].map((t) => { const e = document.querySelector('[data-testid=\"' + t + '\"]'); return e ? e.getBoundingClientRect().top + window.scrollY : null; })", want);
        assert.ok(ys.every((y) => y !== null), `missing section: ${want[ys.indexOf(null)]}`);
        assert.deepStrictEqual([...ys].sort((a, b) => a - b), ys, `sections out of order: ${want.join(", ")}`);
      });
      tc(id("ROLE_UI"), "Roles", `${role}: profile badge, and no permission chips`, "Open the profile", `Badge ${BADGE[role]} and no permission section`, async () => {
        await signedIn(role, "profile");
        const badge = (await text("profile_role_badge")).trim().toUpperCase();
        assert.strictEqual(badge, BADGE[role]);
        const items = await driver.findElements(By.css('[data-testid^="profile_permission_chip_"][data-testid$="_text"]'));
        assert.strictEqual(items.length, 0, "permission chips are still shown"); assert.strictEqual(await present("profile_permissions_title_text"), false, "the Permissions section is still shown"); return `${badge}, no permission section`;
      });
      tc(id("ROLE_UI"), "Roles", `${role}: profile header with the employee ID, stats, certificates and activity are shown; there is no signature section and no Digital ID badge`, "Open the profile", "All profile sections present", async () => {
        await signedIn(role, "profile"); await seen("profile_summary_card", 20000);
        for (const tid of ["profile_header_card", "profile_avatar_text", "profile_employee_id_text", "profile_stats_row", "profile_certs_title_text", "profile_activity_title_text"]) await seen(tid, 20000);
        assert.strictEqual(await present("profile_id_badge"), false, "the Digital ID badge is still there");
        assert.strictEqual(await present("profile_qr_code"), false, "the ID QR code is still there");
        for (const tid of ["profile_signature_title_text", "profile_signature_canvas", "profile_signature_hint_text", "profile_signature_clear_btn", "profile_signature_save_btn", "profile_signature_img"]) assert.strictEqual(await present(tid), false, `${tid}: the removed signature section is still there`);
        assert.strictEqual(await present("profile_capabilities_list"), false, 'the old "What you can do" list is still there');
      });
      tc(id("ROLE_UI"), "Roles", `${role}: the theme toggle switches to light and the choice is remembered after a reload`, "Open the profile, press the theme button, reload", "data-theme=light before and after the reload", async () => {
        await signedIn(role, "profile"); await seen("profile_summary_card", 20000);
        try {
          await click("theme_toggle_btn");
          assert.strictEqual(await js("return document.documentElement.getAttribute('data-theme')"), "light");
          await driver.navigate().refresh(); await seen("profile_summary_card", 20000);
          assert.strictEqual(await js("return document.documentElement.getAttribute('data-theme')"), "light");
        } finally { await js("localStorage.removeItem('ferovia_theme')"); }
      });
      for (const [tid, who] of DETAIL) {
        const want = who.includes(role);
        tc(id("ROLE_BATCH"), "Roles", `${role}: ${tid} is ${shown(want).toLowerCase()} on an active batch`, "Open a batch detail page", shown(want), async () => {
          assert.ok(batchId, "no test batch");
          await signedIn(role, `batches/${batchId}`);
          await seen("batch_detail_code_text", 20000);
          if (DETAIL_TAB[tid] && (await present(`batch_tab_${DETAIL_TAB[tid]}`))) { await click(`batch_tab_${DETAIL_TAB[tid]}`); await seen(`batch_tab_${DETAIL_TAB[tid]}_panel`, 20000); }
          await idle(); await sleep(150);
          assert.strictEqual(await present(tid), want);
        }, { localOnly: true });
      }
    }
  });

  const PAGES = [["dashboard", "nav_dashboard_tab", "dashboard_title_text"], ["batches", "nav_batches_tab", "batches_title_text"],
    ["alerts", "nav_alerts_tab", "alerts_title_text"], ["profile", "nav_profile_tab", "profile_title_text"]];

  // Simulator and AFIE live in the Analysis tab of a batch: Home > Batches > open a batch > Analysis.
  async function gotoAnalysis(role, vp = "desktop") {
    await size(vp); await signedIn(role, `batches/${batchId}`); await seen("batch_detail_code_text", 20000);
    await click("batch_tab_analysis"); await seen("twin_title_text", 20000); await idle();
  }

  describe("Batch page: four tabs in time order", () => {
    for (const role of ROLES) {
      tc(id("BATCH_TABS"), "Batch tabs", `${role}: Overview, Process, (Analysis), Downstream are shown and the seven old tabs are gone`, "Open a batch", "Four tabs at most, old ids absent", async () => {
        assert.ok(batchId, "no test batch");
        await size("desktop"); await signedIn(role, `batches/${batchId}`); await seen("batch_detail_code_text", 20000);
        for (const t of ["overview", "process", "downstream"]) assert.ok(await present(`batch_tab_${t}`), `batch_tab_${t} missing`);
        for (const t of ["upstream", "readings", "samples", "report"]) assert.ok(!(await present(`batch_tab_${t}`)), `batch_tab_${t} still exists`);
      });
      tc(id("BATCH_TABS"), "Batch tabs", `${role}: Process shows Upstream, Readings and Samples sections with jump buttons`, "Open the Process tab", "Three sections, three jump buttons", async () => {
        await size("desktop"); await signedIn(role, `batches/${batchId}`); await seen("batch_detail_code_text", 20000);
        await click("batch_tab_process"); await seen("batch_tab_process_panel", 20000);
        for (const k of ["upstream", "readings", "samples"]) { await seen(`process_${k}_header`, 20000); await seen(`process_jump_${k}`); }
      });
      const mayReport = role !== "operator";
      tc(id("BATCH_TABS"), "Batch tabs", `${role}: the report and traceability section of Downstream is ${mayReport ? "shown" : "hidden"}`, "Open the Downstream tab", mayReport ? "Shown" : "Hidden", async () => {
        await size("desktop"); await signedIn(role, `batches/${batchId}`); await seen("batch_detail_code_text", 20000);
        await click("batch_tab_downstream"); await seen("batch_tab_downstream_panel", 20000); await idle(); await sleep(300);
        assert.strictEqual(await present("batch_report_section_title_text"), mayReport);
      });
    }
  });

  describe("Analysis tab (Simulator, AFIE, AI advice)", () => {
    for (const role of ROLES) {
      const may = role === "admin" || role === "engineer";
      tc(id("ANALYSIS"), "Analysis", `${role}: the Analysis tab is ${may ? "shown" : "hidden"} on a batch`, "Open a batch", may ? "Shown" : "Hidden", async () => {
        assert.ok(batchId, "no test batch");
        await size("desktop"); await signedIn(role, `batches/${batchId}`); await seen("batch_detail_code_text", 20000);
        assert.strictEqual(await present("batch_tab_analysis"), may);
      });
      if (!may) continue;
      tc(id("ANALYSIS"), "Analysis", `${role}: path Home > Batches > batch > Analysis opens the Simulator and AFIE`, "Click Batches, the first batch card, the Analysis tab", "Simulator and AFIE forms", async () => {
        await size("desktop"); await signedIn(role, "dashboard"); await click("nav_batches_tab"); await seen("batches_title_text", 20000);
        await js("location.hash = arguments[0]", `#/batches/${batchId}`); await seen("batch_detail_code_text", 20000);
        await click("batch_tab_analysis"); await seen("twin_run_btn", 20000); await seen("afie_evaluate_btn"); await seen("afie_ai_btn"); await seen("analysis_ml_btn");
      });
      tc(id("ANALYSIS"), "Analysis", `${role}: AFIE is filled in from the batch and Evaluate shows an overall result`, "Open Analysis, press Evaluate", "Overall status and findings", async () => {
        await gotoAnalysis(role);
        assert.ok((await (await seen("afie_organism_input")).getAttribute("value")).length > 3, "organism was not filled in from the batch");
        await click("afie_evaluate_btn"); const t = await text("afie_overall_text"); assert.ok(/Overall:/.test(t), t);
      });
      tc(id("ANALYSIS"), "Analysis", `${role}: AI recommendation returns a source and a summary`, "Open Analysis, press Get AI recommendation", "Source and summary", async () => {
        await gotoAnalysis(role);
        await click("afie_ai_btn"); assert.ok((await text("afie_ai_source_text")).startsWith("Source:")); await seen("afie_ai_summary_text");
      });
      tc(id("ANALYSIS"), "Analysis", `${role}: the Simulator is pointed at this batch and Run draws the chart`, "Open Analysis, press Run simulation", "Chart and KPI cards", async () => {
        await gotoAnalysis(role);
        await until(async () => (await js("return document.getElementById('tw_batch') && document.getElementById('tw_batch').value")) === String(batchId), "simulator batch", 20000);
        await click("twin_run_btn"); await seen("twin_chart_title_text", 30000); await seen("twin_final_x_card");
      });
      tc(id("ANALYSIS"), "Analysis", `${role}: ML prediction answers (a prediction, or a plain reason why not)`, "Open Analysis, press Predict with ML", "Result or error banner", async () => {
        await gotoAnalysis(role);
        await click("analysis_ml_btn");
        await until(async () => (await present("analysis_ml_titre_text")) || (await present("analysis_ml_error_banner")), "ML answer", 30000);
      });
    }
  });

  describe("Navigation", () => {
    for (const role of ROLES) {
      for (const [route, tab, title] of PAGES) {
        tc(id("NAV"), "Navigation", `${role}: tab ${route}`, `Click ${tab}`, `#/${route} with its title`, async () => {
          await size("desktop"); await signedIn(role, route === "dashboard" ? "profile" : "dashboard"); await click(tab);
          await seen(title, 20000); assert.strictEqual(await hash(), `#/${route}`);
          const active = await (await seen(tab)).getAttribute("class"); assert.ok(active.includes("active"), "tab not marked active");
        });
      }
      tc(id("NAV"), "Navigation", `${role}: browser back and forward`, "Dashboard, Batches, Back, Forward", "Pages follow the history", async () => {
        await signedIn(role); await click("nav_batches_tab"); await seen("batches_title_text");
        await driver.navigate().back(); await seen("dashboard_title_text");
        await driver.navigate().forward(); await seen("batches_title_text");
      });
    }
  });

  describe("Logout", () => {
    async function logout(role) {
      const s = await signedIn(role, "profile");
      await click("profile_logout_btn", 20000);
      await seen("login_title_text");
      return s;
    }
    for (const role of ROLES) {
      tc(id("LOGOUT"), "Logout", `${role}: logout shows the login page`, "Profile, Log out", "Login page without navigation", async () => {
        await size("desktop"); await logout(role); assert.ok(!(await present("nav_dashboard_tab"))); assert.strictEqual(await hash(), "#/login");
      });
      tc(id("LOGOUT"), "Logout", `${role}: logout clears the stored session`, "Log out and read storage", "No tokens or account", async () => {
        await logout(role); for (const k of ["fa", "fr", "fu"]) assert.strictEqual(await stored(k), null, `${k} still stored`);
      });
      tc(id("LOGOUT"), "Logout", `${role}: Back does not reopen the profile`, "Log out, press Back", "Login page", async () => {
        await logout(role); await driver.navigate().back();
        await seen("login_title_text"); assert.ok(!(await present("profile_summary_card")));
      });
      tc(id("LOGOUT"), "Logout", `${role}: reload stays signed out`, "Log out and reload", "Login page", async () => {
        await logout(role); await driver.navigate().refresh(); await seen("login_title_text");
      });
      tc(id("LOGOUT"), "Logout", `${role}: the refresh token is revoked on the server`, "Log out, then use the old refresh token", "401", async () => {
        const s = await logout(role);
        const r = await apiCall("POST", "api/auth/refresh/", null, { refresh: s.refresh });
        assert.strictEqual(r.status, 401); return `HTTP ${r.status}`;
      }, { localOnly: true });
    }
  });

  describe("UI checks", () => {
    async function open(vp, route, title) {
      if (route === "analysis") return gotoAnalysis("admin", vp);
      await size(vp); await signedIn("admin", route); await seen(title, 20000); await idle();
    }
    for (const [route, , title] of [...PAGES, ["analysis", null, "twin_title_text"]]) {
      for (const vp of Object.keys(VIEWPORTS)) {
        tc(id("UI"), "UI checks", `${route}: title visible (${vp})`, `Open #/${route}`, "Title displayed", async () => { await open(vp, route, title); });
        tc(id("UI"), "UI checks", `${route}: no horizontal scrolling (${vp})`, `Open #/${route}`, "Page is not wider than the window", async () => {
          await open(vp, route, title);
          const over = await js("return document.documentElement.scrollWidth - window.innerWidth");
          assert.ok(over <= 1, `page is ${over}px wider than the window`);
        });
        tc(id("UI"), "UI checks", `${route}: navigation reachable (${vp})`, `Open #/${route}`, "All six tabs displayed", async () => {
          await open(vp, route, title);
          for (const [, tab] of PAGES) await seen(tab);
        });
      }
      tc(id("UI"), "UI checks", `${route}: never shows "null", "undefined" or "NaN"`, "Read the visible text", "None of those words", async () => {
        await open("desktop", route, title);
        const found = await js("return (document.body.innerText.match(/\\b(null|undefined|NaN)\\b|\\[object Object\\]/g) || []).join(', ')");
        assert.strictEqual(found, "");
      });
      tc(id("UI"), "UI checks", `${route}: all images load`, "Check every img", "No broken images", async () => {
        await open("desktop", route, title);
        await js("document.querySelectorAll('img[loading=lazy]').forEach((i) => { i.loading = 'eager'; i.scrollIntoView(); })");
        await until(() => js("return [...document.images].every((i) => i.complete)"), "images", 20000);
        const broken = await js("return [...document.images].filter((i) => !i.naturalWidth).map((i) => i.getAttribute('src')).join(', ')");
        assert.strictEqual(broken, "");
      });
      tc(id("UI"), "UI checks", `${route}: no errors in the browser console`, "Read the console log", "No severe entries", async () => {
        await size("desktop"); await signedIn("admin", "profile");
        await driver.manage().logs().get(logging.Type.BROWSER);
        if (route === "analysis") await gotoAnalysis("admin");
        else { await js("location.hash = arguments[0]", `#/${route}`); await seen(title, 20000); await idle(); }
        await sleep(300);
        const severe = (await driver.manage().logs().get(logging.Type.BROWSER)).filter((e) => e.level.name === "SEVERE").map((e) => e.message);
        assert.strictEqual(severe.join(" | ").slice(0, 300), "");
      });
      tc(id("UI"), "UI checks", `${route}: every button has a name`, "Check text or aria-label of each button", "All named", async () => {
        await open("desktop", route, title);
        const unnamed = await js("return [...document.querySelectorAll('button')].filter((b) => !(b.textContent || '').trim() && !b.getAttribute('aria-label')).length");
        assert.strictEqual(unnamed, 0, `${unnamed} unnamed buttons`);
      });
    }
  });
});

// ------------------------------------------------------------------ reports
async function writeReports() {
  fs.mkdirSync(OUT, { recursive: true });
  const count = (s) => CASES.filter((c) => c.status === s).length;
  const passed = count("Passed"), failed = count("Failed"), skipped = count("Not executed");
  const summary = {
    total: CASES.length, passed, failed, skipped,
    pass_pct: passed + failed ? Number(((100 * passed) / (passed + failed)).toFixed(2)) : null,
    duration_s: Number(CASES.reduce((t, c) => t + c.duration, 0).toFixed(1)),
    date: new Date().toISOString(), web: WEB, api: API,
  };
  fs.writeFileSync(path.join(OUT, "login-results.json"), JSON.stringify({ summary, tests: CASES }, null, 1));

  const wb = new ExcelJS.Workbook();
  const style = (ws) => {
    ws.getRow(1).eachCell((c) => { c.font = { bold: true, color: { argb: "FFFFFFFF" } }; c.fill = { type: "pattern", pattern: "solid", fgColor: { argb: "FF1F3A5F" } }; });
    ws.views = [{ state: "frozen", ySplit: 1 }];
  };
  const s = wb.addWorksheet("Summary");
  s.columns = [{ header: "Metric", width: 24 }, { header: "Value", width: 40 }];
  [["Total", summary.total], ["Passed", passed], ["Failed", failed], ["Skipped / Not executed", skipped], ["Pass %", summary.pass_pct ?? "n/a"],
    ["Duration (s)", summary.duration_s], ["Date (UTC)", summary.date], ["Web", WEB], ["API", API]].forEach((r) => s.addRow(r));
  style(s);
  const d = wb.addWorksheet("Details");
  d.columns = [["ID", 18], ["Module", 18], ["Test name", 60], ["Steps", 46], ["Expected", 44], ["Actual", 60], ["Status", 14], ["Duration (s)", 12]]
    .map(([header, width]) => ({ header, width }));
  const FILL = { Passed: "FFC6EFCE", Failed: "FFFFC7CE", "Not executed": "FFD9D9D9" };
  for (const c of CASES) {
    const row = d.addRow([c.id, c.module, c.name, c.steps, c.expected, c.actual, c.status, c.duration]);
    row.getCell(7).fill = { type: "pattern", pattern: "solid", fgColor: { argb: FILL[c.status] } };
  }
  d.autoFilter = "A1:H1";
  style(d);
  await wb.xlsx.writeFile(path.join(OUT, "Login_Test_Report.xlsx"));
  console.log(`\n${CASES.length} cases: ${passed} passed, ${failed} failed, ${skipped} not executed -> ${OUT}`);
}
