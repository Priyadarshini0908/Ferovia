"use strict";
/* jsdom test of the permission-based UI per account (QC Analyst / Process Operator / Process Engineer / Admin), Roles & permissions, profile.
   Usage: NODE_PATH=<dir with jsdom> API=http://127.0.0.1:8000/ ADMIN_PASSWORD=.. OPERATOR_PASSWORD=.. VIEWER_PASSWORD=.. node web/tests/ui_roles_smoke.js
   (VIEWER_PASSWORD is qc@; engineer@ uses OPERATOR_PASSWORD, as seed_demo does.)
   Creates one batch and one designation on the backend (run it against a throwaway database). Real browser rendering is NOT covered. */
const fs = require("fs"), path = require("path"), { JSDOM } = require("jsdom");
const API = process.env.API || "http://127.0.0.1:8000/", dir = path.join(__dirname, "..");
const PW = { admin: process.env.ADMIN_PASSWORD, operator: process.env.OPERATOR_PASSWORD, qc: process.env.VIEWER_PASSWORD, engineer: process.env.OPERATOR_PASSWORD };
if (!PW.admin || !PW.operator || !PW.qc) { console.error("Set ADMIN_PASSWORD, OPERATOR_PASSWORD, VIEWER_PASSWORD"); process.exit(2); }
let ok = 0, bad = 0;
const check = (name, cond, extra) => { if (cond) ok++; else { bad++; console.log("FAIL:", name, extra || ""); } };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function session(role) {
  const dom = new JSDOM('<!doctype html><html><body><div id="app"></div></body></html>', { url: "http://localhost/", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window; w.fetch = (u, o) => fetch(u, o); w.FormData = FormData;
  w.eval(fs.readFileSync(path.join(dir, "config.js"), "utf8")); w.localStorage.setItem("ferovia_api", API);
  w.eval(fs.readFileSync(path.join(dir, "app.js"), "utf8"));
  const $ = (id) => w.document.querySelector(`[data-testid="${id}"]`);
  const until = async (fn, ms = 8000) => { const t = Date.now(); while (Date.now() - t < ms) { const v = fn(); if (v) return v; await sleep(50); } return null; };
  const set = (id, v) => { const el = $(id); el.value = v; el.dispatchEvent(new w.Event("input", { bubbles: true })); };
  const click = (id) => $(id).dispatchEvent(new w.MouseEvent("click", { bubbles: true }));
  w.location.hash = "#/login"; await until(() => $("login_email_input"));
  set("login_email_input", `${role}@ferovia.local`); set("login_password_input", PW[role]); click("login_submit_btn");
  await until(() => $("dashboard_signed_in_text"));
  return { w, $, until, set, click };
}

// which controls each account must see (true) or not (false) on a batch detail page
const DETAIL = ["batch_detail_edit_btn", "batch_tab_analysis", "batch_detail_delete_btn", "batch_detail_complete_btn", "batch_detail_sample_form", "batch_detail_report_btn", "batch_report_section_title_text",
  "batch_detail_pause_btn", "batch_detail_abort_btn", "batch_detail_reading_form", "batch_detail_sample_0_verify_btn", "batch_detail_sample_0_delete_btn"];
// controls that live in a tab of the batch page rather than on the Overview
const TAB_OF = { batch_detail_sample_form: "process", batch_detail_report_btn: "downstream", batch_report_section_title_text: "downstream", batch_detail_reading_form: "process", batch_detail_sample_0_verify_btn: "process", batch_detail_sample_0_delete_btn: "process" };
const Y = true, N = false;
const WANT = {
  qc: { title: "QC Analyst", detail: [N, N, N, N, Y, Y, Y, N, N, N, Y, N], add: N, afie: N, sim: N, users: N, organisms: N },
  operator: { title: "Process Operator", detail: [N, N, N, N, N, N, N, Y, Y, Y, N, N], add: N, afie: N, sim: N, users: N, organisms: N },
  engineer: { title: "Process Engineer", detail: [Y, Y, N, Y, N, Y, Y, N, N, N, N, N], add: Y, afie: Y, sim: Y, users: N, organisms: Y },
  admin: { title: "Admin", detail: [Y, Y, Y, Y, Y, Y, Y, Y, Y, Y, N, Y], add: Y, afie: Y, sim: Y, users: Y, organisms: Y },
};

// The server will not start a batch without its upstream checklist (media + lots, sterilisation, seed train, probe calibration, strain).
const UPSTREAM = [
  ["media", { medium_name: "YPD", components: [{ name: "Glucose", quantity: 20, unit: "g/L", lot_number: "LOT-G-001" }, { name: "Yeast extract", quantity: 10, unit: "g/L", lot_number: "LOT-Y-014" }] }],
  ["sterilisation", { temperature_c: 121, hold_minutes: 20 }],
  ["seed-train", { seed_id: "SEED-AUTO-001", inoculum_volume_ml: 50, od600: 4.2, age_hours: 16 }],
  ["calibration", { probe: "ph", buffer_low: 4.01, buffer_high: 7.0 }],
  ["calibration", { probe: "do", buffer_low: 0, buffer_high: 100 }],
  ["strain", { cell_bank_id: "MCB-AUTO-01", passage_number: 3 }],
];
async function startBatch(hdr, id) {
  for (const [name, body] of UPSTREAM) {
    const r = await fetch(API + `api/batches/${id}/upstream/${name}/`, { method: "PUT", headers: hdr, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(`upstream ${name}: ${r.status} ${await r.text()}`);
  }
  const r = await fetch(API + `api/batches/${id}/`, { method: "PATCH", headers: hdr, body: JSON.stringify({ status: "active" }) });
  if (!r.ok) throw new Error(`start: ${r.status} ${await r.text()}`);
}
(async () => {
  // a fresh, open batch so that every account sees the same page
  const login = async (role) => (await (await fetch(API + "api/auth/login/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: `${role}@ferovia.local`, password: PW[role] }) })).json()).access;
  const adminHdr = { "Content-Type": "application/json", Authorization: "Bearer " + await login("admin") };
  const code = "UIR-" + Date.now().toString(36);
  const bid = (await (await fetch(API + "api/batches/", { method: "POST", headers: adminHdr, body: JSON.stringify({ batch_code: code, name: "ui roles", organism: "Saccharomyces cerevisiae", volume_liters: 5, substrate_name: "glucose" }) })).json()).id;
  check("admin created the test batch", !!bid);
  await startBatch(adminHdr, bid);                      // planned -> upstream records -> running
  const sample = await fetch(API + `api/batches/${bid}/samples/`, { method: "POST", headers: adminHdr, body: JSON.stringify({ time_h: 1, biomass_g_l: 2 }) });
  check("admin added a sample", sample.status === 201);

  for (const role of ["qc", "operator", "engineer", "admin"]) {
    const want = WANT[role], s = await session(role);
    const head = s.$("dashboard_signed_in_text") ? s.$("dashboard_signed_in_text").textContent : "";
    check(`${role}: "Signed in as <name> · ${want.title}"`, head.startsWith("Signed in as ") && head.endsWith("· " + want.title), head);
    check(`${role}: badge`, s.$("dashboard_role_badge").textContent === want.title.toUpperCase());
    check(`${role}: no view-only banner`, !s.$("readonly_banner_text"));
    check(`${role}: no AFIE or Simulator tab in the navigation (they are in the batch Analysis tab)`, !s.$("nav_afie_tab") && !s.$("nav_digital_twin_tab"));
    s.w.location.hash = "#/batches"; await s.until(() => s.$("batches_title_text") && s.w.document.querySelector('[data-testid^="batches_item_0_card"]'));
    check(`${role}: Add / Import CSV ${want.add}`, !!s.$("batches_add_btn") === want.add && !!s.$("batches_import_csv_btn") === want.add);
    s.w.location.hash = `#/batches/${bid}`; await s.until(() => s.$("batch_detail_code_text") && s.$("batch_detail_tabs"));
    for (const [i, t] of DETAIL.entries()) {
      if (TAB_OF[t] && s.$(`batch_tab_${TAB_OF[t]}`)) { s.click(`batch_tab_${TAB_OF[t]}`); await s.until(() => s.$(`batch_tab_${TAB_OF[t]}_panel`) && s.$(`batch_tab_${TAB_OF[t]}`).classList.contains("on")); await s.until(() => !s.$("batch_detail_loading_indicator")); }
      check(`${role}: ${t} ${want.detail[i] ? "shown" : "hidden"}`, !!s.$(t) === want.detail[i]);
    }
    s.click("batch_tab_overview"); await s.until(() => s.$("batch_tab_overview_panel"));
    check(`${role}: no reopen button on an open batch`, !s.$("batch_detail_reopen_btn"));
    if (!want.afie) { s.w.location.hash = "#/afie"; await s.until(() => /dashboard/.test(s.w.location.hash)); check(`${role}: AFIE deep link redirects`, /#\/dashboard/.test(s.w.location.hash)); }
    s.w.location.hash = "#/profile"; await s.until(() => s.$("profile_summary_card"));
    const caps = [...s.w.document.querySelectorAll('[data-testid^="profile_permission_chip_"]')].map((e) => e.textContent);
    check(`${role}: the old "What you can do" bullet list is gone`, !s.$("profile_capabilities_list") && !s.$("profile_capabilities_title_text"));
    check(`${role}: permission chips in plain words`, caps.length > 3 && caps.every((c) => !/[a-z]+\.[a-z_]+/.test(c)), caps.join(" | "));
    check(`${role}: delete listed only for Admin`, caps.includes("Delete batches") === (role === "admin"));
    check(`${role}: designation is read-only`, s.$("profile_designation_input").disabled);
    const gear = want.users || want.organisms;
    check(`${role}: no Settings gear (the sections are on the page)`, !s.$("settings_gear_btn"));
    if (gear) { await s.until(() => (want.users ? s.$("profile_admin_users_card") && s.$("profile_user_1_role_btn") : s.$("profile_organisms_btn"))); }
    check(`${role}: users card ${want.users}`, !!s.$("profile_admin_users_card") === want.users);
    check(`${role}: organisms button ${want.organisms}`, !!s.$("profile_organisms_btn") === want.organisms);
    if (!gear) { s.w.location.hash = "#/settings"; await s.until(() => /#\/profile/.test(s.w.location.hash)); check(`${role}: old settings link lands on Settings, with no users card`, /#\/profile/.test(s.w.location.hash) && !s.$("profile_admin_users_card")); }
    if (!want.users) { s.w.location.hash = "#/roles"; await s.until(() => /#\/profile/.test(s.w.location.hash)); check(`${role}: roles screen blocked`, /#\/profile/.test(s.w.location.hash)); }

    if (!want.sim) { s.w.location.hash = "#/twin"; await s.until(() => /dashboard/.test(s.w.location.hash)); check(`${role}: simulator deep link redirects`, /#\/dashboard/.test(s.w.location.hash)); }
    if (!want.add) { s.w.location.hash = "#/batches/new"; await s.until(() => /#\/batches$/.test(s.w.location.hash)); check(`${role}: new-batch deep link redirects`, /#\/batches$/.test(s.w.location.hash)); }

    if (role === "qc") {
      s.w.location.hash = `#/batches/${bid}`; await s.until(() => s.$("batch_detail_sample_0_verify_btn"));
      s.click("batch_detail_sample_0_verify_btn");
      check("qc: verifying shows the badge", await s.until(() => s.$("batch_detail_sample_0_verified_badge") && !s.$("batch_detail_sample_0_verify_btn")));
      check("qc: badge text", s.$("batch_detail_sample_0_verified_badge").textContent === "✔ QC verified");
      s.click("batch_detail_sample_0_edit_btn"); s.set("batch_detail_sample_biomass_g_l_input", "3"); s.click("batch_detail_sample_add_btn");
      check("qc: editing a verified sample clears the badge", await s.until(() => s.$("batch_detail_sample_0_verify_btn") && !s.$("batch_detail_sample_0_verified_badge")));
    }
    if (role === "engineer") {
      s.w.location.hash = `#/batches/${bid}`; await s.until(() => s.$("batch_detail_complete_btn"));
      s.click("batch_detail_complete_btn");
      check("engineer: Mark completed works, no reopen", await s.until(() => !s.$("batch_detail_complete_btn") && s.$("batch_detail_kpi_panel") && !s.$("batch_detail_reopen_btn")));
      await fetch(API + `api/batches/${bid}/`, { method: "PATCH", headers: adminHdr, body: JSON.stringify({ status: "active" }) });   // open again for the next accounts
      s.w.location.hash = "#/organisms";
      await s.until(() => s.$("organisms_item_0_t_min_input"));
      check("engineer: only the alert limits are editable", !!s.$("organisms_item_0_t_min_input") && !s.$("organisms_item_0_t_min_input").readOnly && s.$("organisms_item_0_t_opt_input").readOnly);
      s.click("organisms_item_0_save_btn");
      check("engineer: can save the alert limits", await s.until(() => s.$("organisms_saved_text")));
    }
    if (role === "operator") {
      s.w.location.hash = `#/batches/${bid}`; await s.until(() => s.$("batch_detail_pause_btn"));
      s.click("batch_detail_pause_btn");
      check("operator: Pause works and offers Resume", await s.until(() => s.$("batch_detail_start_btn") && !s.$("batch_detail_pause_btn")));
      s.click("batch_detail_start_btn");
      check("operator: Resume works", await s.until(() => s.$("batch_detail_pause_btn")));
      s.click("batch_detail_reading_add_btn");
      check("operator: empty reading rejected", await s.until(() => s.$("batch_detail_reading_error_banner")));
      for (const [k, v] of Object.entries({ time_h: "2", temperature_c: "30", ph: "5.5", do_pct: "45" })) s.set(`batch_detail_reading_${k}_input`, v);
      const before = s.$("batch_detail_readings_count_text").textContent;
      s.click("batch_detail_reading_add_btn");
      check("operator: reading saved", await s.until(() => s.$("batch_detail_readings_count_text") && s.$("batch_detail_readings_count_text").textContent !== before));
      s.click("batch_detail_abort_btn");
      check("operator: Abort asks first", !!s.$("batch_detail_abort_dialog"));
      s.click("batch_detail_abort_cancel_btn");
    }
    if (role === "operator") {
      s.w.location.hash = "#/profile"; await s.until(() => s.$("profile_summary_card"));
      check("profile forms are collapsed by default", s.$("profile_edit_form").style.display === "none" && s.$("profile_password_form").style.display === "none");
      s.click("profile_edit_toggle_btn"); check("Edit profile button opens the form", s.$("profile_edit_form").style.display !== "none");
      const stamp = "+1-555-01" + String(Math.floor(Math.random() * 90 + 10));
      s.set("profile_phone_input", stamp); s.click("profile_save_btn");
      check("operator can save own phone", await s.until(() => s.$("profile_saved_text")));
      check("profile card shows the new phone without reload", await s.until(() => s.$("profile_phone_text") && s.$("profile_phone_text").textContent === stamp));
      check("designation unchanged by saving", s.$("profile_designation_text").textContent === "Process Operator");
    }
    if (role === "admin") {
      check("admin: users list with details and designation pickers", !!s.$("profile_user_0_details_text") && !!s.w.document.querySelector('[data-testid$="_designation_dropdown"]') && !!s.$("profile_user_1_role_btn"));
      check("admin: employee id editable", !!s.$("profile_user_0_employee_id_input"));
      s.click("profile_roles_btn");
      check("admin: roles grid", await s.until(() => s.$("roles_table") && s.w.document.querySelectorAll('[data-testid$="_checkbox"]').length >= 48));
      s.set("roles_new_name_input", "UI Test " + code); s.click("roles_add_btn");
      check("admin: designation added", await s.until(() => [...s.w.document.querySelectorAll('th [data-testid$="_name_input"]')].find((e) => e.value === "UI Test " + code)));
      const input = [...s.w.document.querySelectorAll('th [data-testid$="_name_input"]')].find((e) => e.value === "UI Test " + code);
      const did = input.getAttribute("data-testid").split("_")[1];
      s.$(`roles_${did}_report.generate_checkbox`).checked = true; s.click(`roles_${did}_save_btn`);
      check("admin: permissions saved", await s.until(() => s.$("roles_saved_text")));
      let saved = false;   // the "saved" line may still be the one from adding: poll the server
      for (let i = 0; i < 40 && !saved; i++) {
        const all = await (await fetch(API + "api/auth/designations/", { headers: adminHdr })).json();
        saved = all.find((d) => String(d.id) === did).permissions.includes("report.generate");
        if (!saved) await new Promise((r) => setTimeout(r, 250));
      }
      check("admin: the server has the ticked permission", saved);
      s.set(`roles_${did}_name_input`, "Renamed " + code); s.click(`roles_${did}_rename_btn`);
      check("admin: designation renamed", await s.until(() => [...s.w.document.querySelectorAll('th [data-testid$="_name_input"]')].find((e) => e.value === "Renamed " + code)));
      await fetch(API + `api/auth/designations/${did}/`, { method: "DELETE", headers: adminHdr });
      s.w.location.hash = "#/organisms";
      check("admin: organism editor lists presets", await s.until(() => s.$("organisms_item_0_t_opt_input")));
    }
    s.w.close();
  }
  await fetch(API + `api/batches/${bid}/`, { method: "DELETE", headers: adminHdr });

  console.log(`web roles smoke: ${ok} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error("ERROR", e); process.exit(1); });
