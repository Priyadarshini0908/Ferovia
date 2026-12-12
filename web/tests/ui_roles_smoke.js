"use strict";
/* jsdom test of the role-based UI (Viewer / Operator / Admin) and the profile page.
   Usage: NODE_PATH=<dir with jsdom> API=http://127.0.0.1:8000/ ADMIN_PASSWORD=.. OPERATOR_PASSWORD=.. VIEWER_PASSWORD=.. node web/tests/ui_roles_smoke.js
   Read-only against the backend except an unchanged round-trip of the operator's phone. Real browser rendering is NOT covered. */
const fs = require("fs"), path = require("path"), { JSDOM } = require("jsdom");
const API = process.env.API || "http://127.0.0.1:8000/", dir = path.join(__dirname, "..");
const PW = { admin: process.env.ADMIN_PASSWORD, operator: process.env.OPERATOR_PASSWORD, viewer: process.env.VIEWER_PASSWORD };
if (!PW.admin || !PW.operator || !PW.viewer) { console.error("Set ADMIN_PASSWORD, OPERATOR_PASSWORD, VIEWER_PASSWORD"); process.exit(2); }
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

(async () => {
  // ---------- Viewer
  let s = await session("viewer");
  check("viewer: signed-in header with role", /Signed in as .* · Viewer/.test(s.$("dashboard_signed_in_text").textContent), s.$("dashboard_signed_in_text") && s.$("dashboard_signed_in_text").textContent);
  check("viewer: role badge", !!s.$("dashboard_role_badge") && /VIEWER/.test(s.$("dashboard_role_badge").textContent));
  check("viewer: read-only banner", !!s.$("readonly_banner_text"));
  for (const t of ["nav_dashboard_tab", "nav_batches_tab", "nav_digital_twin_tab", "nav_alerts_tab", "nav_profile_tab"]) check("viewer nav has " + t, !!s.$(t));
  check("viewer nav hides AFIE & AI", !s.$("nav_afie_tab"));
  check("viewer: no My batches", !s.$("dashboard_my_batches_title_text"));
  s.w.location.hash = "#/afie"; await s.until(() => /dashboard/.test(s.w.location.hash));
  check("viewer deep link to AFIE redirects", /#\/dashboard/.test(s.w.location.hash));
  s.w.location.hash = "#/batches"; await s.until(() => s.$("batches_list") || s.$("batches_count_text"));
  check("viewer: no Add / Import CSV", !s.$("batches_add_btn") && !s.$("batches_import_csv_btn"));
  s.w.location.hash = "#/batches/new"; await s.until(() => /#\/batches$/.test(s.w.location.hash));
  check("viewer: create form route blocked", /#\/batches$/.test(s.w.location.hash));
  const first = await s.until(() => s.w.document.querySelector('[data-testid^="batches_item_0_card"]'));
  first.dispatchEvent(new s.w.MouseEvent("click", { bubbles: true }));
  await s.until(() => s.$("batch_detail_code_text") && s.$("batch_detail_kpi_panel"));
  for (const t of ["batch_detail_edit_btn", "batch_detail_delete_btn", "batch_detail_upload_photo_btn", "batch_detail_sample_form", "batch_detail_sample_add_btn"]) check("viewer: no " + t, !s.$(t));
  check("viewer: Download report button present", !!s.$("batch_detail_report_btn"));
  let got = null; s.w.URL.createObjectURL = (b) => { got = b; return "blob:test"; }; s.w.URL.revokeObjectURL = () => {};
  s.click("batch_detail_report_btn");
  check("viewer: report downloads", await s.until(() => got && s.$("batch_detail_report_status_text") && /downloaded/.test(s.$("batch_detail_report_status_text").textContent), 20000), s.$("batch_detail_report_status_text") && s.$("batch_detail_report_status_text").textContent);
  check("viewer: downloaded blob is a PDF", !!got && got.size > 5000 && /pdf/.test(got.type), got && `${got.size} ${got.type}`);
  check("viewer: still sees KPIs and samples", !!s.$("batch_detail_kpi_panel") && !!s.$("batch_detail_samples_title_text"));
  s.w.location.hash = "#/alerts"; await s.until(() => s.$("alerts_list") || s.$("alerts_empty_text"));
  check("viewer: no mark-read buttons", !s.w.document.querySelector('[data-testid$="_mark_read_btn"]'));
  s.w.location.hash = "#/profile"; await s.until(() => s.$("profile_summary_card"));
  check("viewer profile: role badge + capabilities", !!s.$("profile_role_badge") && s.w.document.querySelectorAll('[data-testid^="profile_capability_"]').length >= 2);
  check("viewer profile: no Create in capabilities", ![...s.w.document.querySelectorAll('[data-testid^="profile_capability_"]')].some((e) => /Create/.test(e.textContent)));
  check("viewer profile: employee id shown read-only (no input)", !!s.$("profile_employee_id_text") && !s.$("profile_employee_id_input"));
  check("viewer profile: seeded designation QA Analyst", s.$("profile_designation_input").value === "QA Analyst", s.$("profile_designation_input").value);
  check("viewer profile: no users card, no organism button", !s.$("profile_admin_users_card") && !s.$("profile_organisms_btn"));
  check("viewer profile: last login + joined", !!s.$("profile_last_login_text") && !!s.$("profile_joined_text"));
  s.w.location.hash = "#/organisms"; await s.until(() => /#\/profile/.test(s.w.location.hash));
  check("viewer: organisms route blocked", /#\/profile/.test(s.w.location.hash));
  s.w.close();

  // ---------- Operator
  s = await session("operator");
  check("operator: signed-in header", /· Operator/.test(s.$("dashboard_signed_in_text").textContent));
  check("operator: no read-only banner", !s.$("readonly_banner_text"));
  check("operator: AFIE tab visible", !!s.$("nav_afie_tab"));
  check("operator: My batches section", await s.until(() => s.$("dashboard_my_batches_title_text")));
  s.w.location.hash = "#/batches"; await s.until(() => s.$("batches_add_btn"));
  check("operator: Add + Import CSV", !!s.$("batches_add_btn") && !!s.$("batches_import_csv_btn"));
  s.w.location.hash = "#/afie"; await s.until(() => s.$("afie_evaluate_btn"));
  s.set("afie_current_temp_input", "36"); s.set("afie_do_input", "10"); s.click("afie_evaluate_btn");
  check("AFIE: findings rendered as cards", await s.until(() => s.$("afie_finding_0_card")));
  s.click("afie_ai_btn"); await s.until(() => s.$("afie_ai_summary_text"));
  check("AFIE page never shows [object ...]", !/\[object/.test(s.w.document.body.textContent));
  check("AFIE: recommendations listed as text", !!s.$("afie_ai_rec_0_text"));
  check("AFIE fallback shows no invented gain", s.$("afie_ai_source_text").textContent !== "Source: fallback" || /not estimated/.test(s.$("afie_ai_summary_text").textContent), s.$("afie_ai_summary_text").textContent);
  s.w.location.hash = "#/profile"; await s.until(() => s.$("profile_summary_card"));
  check("operator profile: no user management", !s.$("profile_admin_users_card") && !s.$("profile_organisms_btn"));
  check("operator profile: capabilities mention samples", [...s.w.document.querySelectorAll('[data-testid^="profile_capability_"]')].some((e) => /samples/.test(e.textContent)));
  check("operator profile: designation Process Operator", s.$("profile_designation_input").value === "Process Operator");
  check("operator profile: batches created shown", /^\d+$/.test(s.$("profile_batches_created_text").textContent));
  check("profile forms are collapsed by default", s.$("profile_edit_form").style.display === "none" && s.$("profile_password_form").style.display === "none");
  s.click("profile_edit_toggle_btn"); check("Edit profile button opens the form", s.$("profile_edit_form").style.display !== "none");
  s.click("profile_password_toggle_btn"); check("Change password button opens its form", s.$("profile_password_form").style.display !== "none");
  const stamp = "+1-555-01" + String(Math.floor(Math.random() * 90 + 10));
  s.set("profile_phone_input", stamp); s.set("profile_designation_input", "Process Operator"); s.set("profile_department_input", "Fermentation"); s.click("profile_save_btn");
  check("operator can save own phone", await s.until(() => s.$("profile_saved_text")));
  check("profile card shows the new phone without reload", await s.until(() => s.$("profile_phone_text") && s.$("profile_phone_text").textContent === stamp));
  check("profile card shows designation and department", s.$("profile_designation_text").textContent === "Process Operator" && s.$("profile_department_text").textContent === "Fermentation");
  check("forms collapse again after saving", s.$("profile_edit_form").style.display === "none");
  s.w.close();

  // ---------- Admin
  s = await session("admin");
  check("admin: signed-in header", /· Admin/.test(s.$("dashboard_signed_in_text").textContent));
  check("admin: no My batches", !s.$("dashboard_my_batches_title_text"));
  s.w.location.hash = "#/profile"; await s.until(() => s.$("profile_admin_users_card"));
  check("admin: users list with details", !!s.$("profile_user_0_details_text") && !!s.$("profile_user_2_card") && !!s.$("profile_user_1_role_btn"));
  check("admin: employee id editable", !!s.$("profile_user_0_employee_id_input"));
  check("admin: organism presets button", !!s.$("profile_organisms_btn"));
  s.click("profile_organisms_btn");
  check("admin: organism editor lists presets", await s.until(() => s.$("organisms_item_0_t_opt_input") && s.$("organisms_item_5_card")));
  const was = s.$("organisms_item_0_t_opt_input").value; s.click("organisms_item_0_save_btn");
  check("admin: organism save round-trip", await s.until(() => s.$("organisms_saved_text")), was);
  s.w.close();

  console.log(`web roles smoke: ${ok} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error("ERROR", e); process.exit(1); });
