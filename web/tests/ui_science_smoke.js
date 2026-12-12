"use strict";
/* jsdom smoke test of the science screens (batch form, samples/KPIs/alerts on the detail page, simulator "Use this batch").
   Usage: NODE_PATH=<dir with jsdom> API=http://127.0.0.1:8000/ OPERATOR_PASSWORD=... node web/tests/ui_science_smoke.js
   Creates one batch (SMOKE-UI-xxxx) and deletes it again. Real browser rendering is NOT covered. */
const fs = require("fs"), path = require("path"), { JSDOM } = require("jsdom");
const API = process.env.API || "http://127.0.0.1:8000/", PASS = process.env.OPERATOR_PASSWORD, EMAIL = process.env.OPERATOR_EMAIL || "operator@ferovia.local";
if (!PASS) { console.error("Set OPERATOR_PASSWORD"); process.exit(2); }
const dir = path.join(__dirname, "..");
let ok = 0, bad = 0;
const check = (name, cond, extra) => { if (cond) ok++; else { bad++; console.log("FAIL:", name, extra || ""); } };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const dom = new JSDOM('<!doctype html><html><body><div id="app"></div></body></html>', { url: "http://localhost/", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window; w.fetch = (u, o) => fetch(u, o); w.FormData = FormData;
  w.eval(fs.readFileSync(path.join(dir, "config.js"), "utf8"));
  w.localStorage.setItem("ferovia_api", API);
  w.eval(fs.readFileSync(path.join(dir, "app.js"), "utf8"));
  const $ = (id) => w.document.querySelector(`[data-testid="${id}"]`);
  const until = async (fn, ms = 8000) => { const t = Date.now(); while (Date.now() - t < ms) { const v = fn(); if (v) return v; await sleep(50); } return null; };
  const set = (id, v) => { const el = $(id); el.value = v; el.dispatchEvent(new w.Event("input", { bubbles: true })); el.dispatchEvent(new w.Event("change", { bubbles: true })); };
  const click = (id) => $(id).dispatchEvent(new w.MouseEvent("click", { bubbles: true }));

  // login
  w.location.hash = "#/login";
  await until(() => $("login_email_input"));
  set("login_email_input", EMAIL); set("login_password_input", PASS); click("login_submit_btn");
  check("login reaches the dashboard", await until(() => $("nav_batches_tab")));

  // ---- batch form
  w.location.hash = "#/batches/new";
  check("form: organism dropdown", await until(() => $("batch_form_organism_dropdown") && $("batch_form_organism_dropdown").options.length > 2));
  for (const t of ["batch_form_substrate_name_input", "batch_form_mode_dropdown", "batch_form_s0_input", "batch_form_x0_input", "batch_form_ranges_text", "batch_form_volume_input"]) check("form has " + t, !!$(t));
  const sel = $("batch_form_organism_dropdown"), opt = [...sel.options].find((o) => o.text === "Saccharomyces cerevisiae");
  check("yeast preset exists", !!opt);
  sel.value = opt.value; sel.dispatchEvent(new w.Event("change", { bubbles: true }));
  check("preset fills target temperature 30", $("batch_form_target_temp_input").value === "30");
  check("preset fills target pH 5", $("batch_form_target_ph_input").value === "5");
  check("preset fills organism name", $("batch_form_organism_input").value === "Saccharomyces cerevisiae");
  check("ranges text shows ranges", /°C/.test($("batch_form_ranges_text").textContent) && /pH/.test($("batch_form_ranges_text").textContent));
  const code = "SMOKE-UI-" + Date.now().toString().slice(-6);
  set("batch_form_code_input", code); set("batch_form_name_input", "UI smoke"); set("batch_form_substrate_name_input", "glucose");
  set("batch_form_s0_input", "30"); set("batch_form_x0_input", "0.4"); click("batch_form_save_btn");
  check("save navigates to the detail page", await until(() => /#\/batches\/\d+$/.test(w.location.hash)));
  const id = (w.location.hash.match(/(\d+)$/) || [])[1];
  check("detail shows S0/X0/substrate", await until(() => $("batch_detail_science_text") && /S0 30 g\/L · X0 0.4 g\/L/.test($("batch_detail_science_text").textContent) && /glucose/.test($("batch_detail_science_text").textContent)), $("batch_detail_science_text") && $("batch_detail_science_text").textContent);

  // ---- legacy batch with no S0/X0 stored: the page must never print "null"
  const pr = await fetch(API + `api/batches/${id}/`, { method: "PATCH", headers: { "Content-Type": "application/json", Authorization: "Bearer " + w.localStorage.getItem("fa") }, body: JSON.stringify({ s0_g_l: null, x0_g_l: null }) });
  w.location.hash = "#/batches"; await until(() => $("batches_add_btn")); w.location.hash = "#/batches/" + id;
  await until(() => $("batch_detail_science_text") && /S0/.test($("batch_detail_science_text").textContent));
  check("legacy batch accepted null S0/X0 (setup)", pr.ok, pr.status);
  { const txt = w.document.querySelector("main").textContent, m = txt.match(/.{0,30}null.{0,30}/); check("detail never shows 'null'", !m, m && m[0]); }
  check("missing S0/X0 shown as a dash", /S0 – · X0 –/.test($("batch_detail_science_text").textContent), $("batch_detail_science_text").textContent);

  await fetch(API + `api/batches/${id}/`, { method: "PATCH", headers: { "Content-Type": "application/json", Authorization: "Bearer " + w.localStorage.getItem("fa") }, body: JSON.stringify({ s0_g_l: 30, x0_g_l: 0.4 }) });   // restore for the simulator checks

  // ---- samples
  check("sample form visible", await until(() => $("batch_detail_sample_form")));
  check("no samples yet", !!$("batch_detail_samples_empty_text"));
  click("batch_detail_sample_add_btn");
  check("empty sample rejected (time required)", await until(() => $("batch_detail_sample_error_banner")));
  set("batch_detail_sample_time_h_input", "1"); set("batch_detail_sample_substrate_g_l_input", "20"); click("batch_detail_sample_add_btn");
  check("substrate-only sample rejected: biomass or OD600 needed", await until(() => /either one is enough/.test(($("batch_detail_sample_error_banner") || { textContent: "" }).textContent)));
  set("batch_detail_sample_od600_input", "0.4"); click("batch_detail_sample_add_btn");
  check("OD600 alone (plus substrate) is enough", await until(() => $("batch_detail_sample_0_row")));
  set("batch_detail_sample_time_h_input", ""); set("batch_detail_sample_substrate_g_l_input", "");
  const add = async (vals) => { for (const [k, v] of Object.entries(vals)) set(`batch_detail_sample_${k}_input`, v); click("batch_detail_sample_add_btn"); };
  await add({ time_h: "0", od600: "2.5", substrate_g_l: "30", product_g_l: "0" });
  check("OD600-only sample listed as estimated", await until(() => $("batch_detail_sample_0_row") && /estimated/.test($("batch_detail_sample_0_row").textContent)));
  await sleep(300); await add({ time_h: "6", biomass_g_l: "3.2", substrate_g_l: "22", product_g_l: "1.5" });
  await until(() => $("batch_detail_sample_1_row"));
  await sleep(300); await add({ time_h: "12", biomass_g_l: "9", substrate_g_l: "8", product_g_l: "4.8" });
  check("four samples in the table", await until(() => $("batch_detail_sample_3_row")));
  check("KPI panel with 8 cards", await until(() => $("batch_detail_kpi_panel") && $("batch_detail_kpi_panel").children.length === 8));
  const titre = $("batch_detail_kpi_titre_card");
  check("titre card shows 4.800 with units", titre && /g\/L/.test(titre.textContent) && /4\.800/.test(titre.textContent), titre && titre.textContent);
  check("Yp/s card has g/g unit", /g\/g/.test($("batch_detail_kpi_yp_s_card").textContent));
  check("phase element present", !!$("batch_detail_phase_text"));
  check("alerts section present", !!($("batch_detail_alerts_list") || $("batch_detail_alerts_empty_text")));

  // impossible Yp/s -> check data
  await sleep(300); await add({ time_h: "24", biomass_g_l: "10", substrate_g_l: "5", product_g_l: "60" });
  check("check-data flag raised for impossible yield", await until(() => $("batch_detail_check_data_text")));

  // ---- simulator
  w.location.hash = "#/twin";
  await until(() => $("twin_batch_dropdown") && [...$("twin_batch_dropdown").options].some((o) => o.value === id));
  check("simulator lists the batch", !!$("twin_batch_dropdown") && [...$("twin_batch_dropdown").options].some((o) => o.value === id));
  click("twin_use_batch_btn");
  check("use-batch without selection shows an error", await until(() => $("twin_use_batch_error_banner")));
  $("twin_batch_dropdown").value = id; $("twin_batch_dropdown").dispatchEvent(new w.Event("change", { bubbles: true }));
  click("twin_use_batch_btn");
  check("use this batch loads S0=30", await until(() => $("twin_s0_input").value === "30"), $("twin_s0_input").value);
  check("X0=0.4", $("twin_x0_input").value === "0.4");
  check("T = batch setpoint (30)", $("twin_adv_temperature_input").value === "30", $("twin_adv_temperature_input").value);
  check("yeast mu_max loaded", $("twin_mu_max_input").value === "0.4", $("twin_mu_max_input").value);
  check("note names the batch inputs", await until(() => /S0 30 g\/L, X0 0.4 g\/L, T 30/.test($("twin_use_batch_text").textContent)), $("twin_use_batch_text").textContent);
  click("twin_run_btn");
  check("run produces the chart", await until(() => $("twin_chart"), 15000));
  check("samples overlaid as dots", !!$("twin_chart") && $("twin_chart").querySelectorAll("circle.measured").length > 0, $("twin_chart") && $("twin_chart").querySelectorAll("circle").length);

  // ---- cleanup
  const login = await (await fetch(API + "api/auth/login/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: EMAIL, password: PASS }) })).json();
  const del = await fetch(API + `api/batches/${id}/`, { method: "DELETE", headers: { Authorization: "Bearer " + login.access } });
  check("cleanup deleted the test batch", del.status === 204);
  console.log(`web science smoke: ${ok} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error("ERROR", e); process.exit(1); });
