"use strict";
/* jsdom test of Admin-managed accounts: add employee, one-time temporary password, forced password change,
   deactivate / reactivate, reset password, no self-registration.
   Usage: NODE_PATH=<dir with jsdom> API=http://127.0.0.1:8000/ ADMIN_PASSWORD=.. node web/tests/ui_accounts_smoke.js
   Creates one account on the backend and deletes it again (run it against a throwaway database). */
const fs = require("fs"), path = require("path"), { JSDOM } = require("jsdom");
const API = process.env.API || "http://127.0.0.1:8000/", dir = path.join(__dirname, "..");
if (!process.env.ADMIN_PASSWORD) { console.error("Set ADMIN_PASSWORD"); process.exit(2); }
let ok = 0, bad = 0;
const check = (name, cond, extra) => { if (cond) ok++; else { bad++; console.log("FAIL:", name, extra || ""); } };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function open() {
  const dom = new JSDOM('<!doctype html><html><body><div id="app"></div></body></html>', { url: "http://localhost/", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window; w.fetch = (u, o) => fetch(u, o); w.FormData = FormData;
  w.eval(fs.readFileSync(path.join(dir, "config.js"), "utf8")); w.localStorage.setItem("ferovia_api", API);
  w.eval(fs.readFileSync(path.join(dir, "app.js"), "utf8"));
  const $ = (id) => w.document.querySelector(`[data-testid="${id}"]`);
  const until = async (fn, ms = 10000) => { const t = Date.now(); while (Date.now() - t < ms) { const v = fn(); if (v) return v; await sleep(50); } return null; };
  const set = (id, v) => { const el = $(id); el.value = v; el.dispatchEvent(new w.Event("input", { bubbles: true })); };
  const click = (id) => $(id).dispatchEvent(new w.MouseEvent("click", { bubbles: true }));
  const signIn = async (email, password) => {
    w.location.hash = "#/login"; await until(() => $("login_email_input"));
    set("login_email_input", email); set("login_password_input", password); click("login_submit_btn");
  };
  return { w, $, until, set, click, signIn };
}

(async () => {
  const email = `ui.new.${Date.now().toString(36)}@example.com`, NEW = "Fermenter#Batch42";
  const adm = open();
  adm.w.location.hash = "#/login"; await adm.until(() => adm.$("login_email_input"));
  check("login: no Register link", !adm.$("login_register_btn"));
  adm.w.location.hash = "#/register"; await sleep(400);
  check("no registration screen", !adm.$("register_title_text"));
  await adm.signIn("admin@ferovia.local", process.env.ADMIN_PASSWORD);
  await adm.until(() => adm.$("dashboard_signed_in_text"));
  adm.w.location.hash = "#/profile"; await adm.until(() => adm.$("settings_gear_btn"));
  adm.click("settings_gear_btn"); await adm.until(() => adm.$("profile_add_employee_btn"));
  check("gear opens Settings", !!adm.$("settings_title_text"));
  adm.click("profile_add_employee_btn");
  const options = [...adm.$("employee_designation_dropdown").options].map((o) => o.textContent);
  check("designation dropdown", ["Process Operator", "QC Analyst", "Process Engineer"].every((n) => options.includes(n)), options.join());
  adm.click("employee_create_btn");
  check("empty form is refused with a message", await adm.until(() => adm.$("employee_error_banner")));
  adm.set("employee_name_input", "UI New Hire"); adm.set("employee_email_input", email); adm.set("employee_phone_input", "+1 555 0100"); adm.set("employee_id_input", "UI-" + Date.now().toString(36));
  const pick = adm.$("employee_designation_dropdown"); pick.value = [...pick.options].find((o) => o.textContent === "QC Analyst").value;
  adm.click("employee_create_btn");
  check("temporary password shown", await adm.until(() => adm.$("temp_password_text")));
  const temp = adm.$("temp_password_text").textContent;
  check("temporary password looks strong", temp.length >= 16);
  check("copy button", !!adm.$("temp_password_copy_btn"));
  check("password is not kept in the browser", !JSON.stringify(adm.w.localStorage).includes(temp));
  adm.click("temp_password_close_btn");
  check("gone after Done", !adm.$("temp_password_text") && !adm.w.document.body.textContent.includes(temp));

  const emp = open();
  await emp.signIn(email, temp);
  check("first login is sent to Set a new password", await emp.until(() => emp.$("set_password_title_text")));
  check("no navigation before the change", !emp.$("nav_batches_tab"));
  emp.w.location.hash = "#/batches"; await sleep(500);
  check("other screens stay closed", !!emp.$("set_password_title_text") && !emp.$("batches_title_text"));
  emp.set("set_password_old_input", temp); emp.set("set_password_new_input", "weakpassword"); emp.set("set_password_confirm_input", "weakpassword"); emp.click("set_password_save_btn");
  emp.$("set_password_new_input").form.dispatchEvent(new emp.w.Event("submit", { cancelable: true }));
  check("weak password refused", await emp.until(() => emp.$("set_password_error_banner")));
  emp.set("set_password_new_input", NEW); emp.set("set_password_confirm_input", NEW);
  emp.$("set_password_new_input").form.dispatchEvent(new emp.w.Event("submit", { cancelable: true }));
  check("dashboard after the change", await emp.until(() => emp.$("dashboard_signed_in_text") && /QC Analyst/.test(emp.$("dashboard_signed_in_text").textContent), 20000));

  // the Admin's list: deactivate, reactivate, reset
  const hdr = { "Content-Type": "application/json", Authorization: "Bearer " + adm.w.localStorage.getItem("fa") };
  const users = async () => (await (await fetch(API + "api/auth/users/", { headers: hdr })).json()).results;
  const id = (await users()).find((u) => u.email === email).id;
  const row = () => { const i = [...adm.w.document.querySelectorAll('[data-testid^="profile_user_"][data-testid$="_card"]')].find((c) => c.textContent.includes(email)); return i ? i.getAttribute("data-testid").split("_")[2] : null; };
  const n = await adm.until(row);
  check("new employee is listed", n !== null);
  adm.click(`profile_user_${n}_active_btn`); adm.click("user_confirm_btn");
  let u = null; for (let i = 0; i < 40; i++) { u = (await users()).find((x) => x.id === id); if (!u.is_active) break; await sleep(250); }
  check("deactivated", u.is_active === false);
  const login = async (pw) => fetch(API + "api/auth/login/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password: pw }) });
  check("deactivated account cannot log in", (await login(NEW)).status === 401);
  await adm.until(() => adm.$(`profile_user_${row()}_active_btn`) && adm.$(`profile_user_${row()}_active_btn`).textContent === "Reactivate");
  adm.click(`profile_user_${row()}_active_btn`);
  for (let i = 0; i < 40; i++) { u = (await users()).find((x) => x.id === id); if (u.is_active) break; await sleep(250); }
  check("reactivated", u.is_active === true);
  await adm.until(() => adm.$(`profile_user_${row()}_active_btn`) && adm.$(`profile_user_${row()}_active_btn`).textContent === "Deactivate");
  adm.click(`profile_user_${row()}_reset_password_btn`); adm.click("user_confirm_btn");
  check("reset shows a new temporary password", await adm.until(() => adm.$("temp_password_text")));
  const temp2 = adm.$("temp_password_text") ? adm.$("temp_password_text").textContent : "";
  check("it differs from the first one", temp2 && temp2 !== temp);
  check("old password no longer works", (await login(NEW)).status === 401);
  const again = await login(temp2);
  check("new temporary password forces a change", again.status === 200 && (await again.json()).user.must_change_password === true);

  await fetch(API + `api/auth/users/${id}/`, { method: "DELETE", headers: hdr });
  emp.w.close(); adm.w.close();
  console.log(`web accounts smoke: ${ok} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error("ERROR", e); process.exit(1); });
