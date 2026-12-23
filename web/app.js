"use strict";
/* Ferovia web client: vanilla JS, no build step. All DOM is created with textContent (no innerHTML on data -> no XSS). */
(function () {
  const qs = new URLSearchParams(location.search);
  if (qs.get("api")) localStorage.setItem("ferovia_api", qs.get("api"));
  const API = (localStorage.getItem("ferovia_api") || window.FEROVIA_CONFIG.API_BASE_URL).replace(/\/?$/, "/");
  const STATUSES = ["planned", "prepared", "active", "paused", "completed", "downstream", "released", "aborted"];
  const COLORS = { planned: "#38BDF8", prepared: "#818CF8", active: "#2A9D8F", paused: "#FBBF24", completed: "#A78BFA", downstream: "#F59E0B", released: "#22C55E", aborted: "#FB7185" };
  const PALETTE = ["#2A9D8F", "#FBBF24", "#A78BFA", "#FB7185"];
  const sync = { at: 0, online: true };
  let liveFn = null;      // re-fetches the data of the visible screen (set by each view)
  const SVGNS = "http://www.w3.org/2000/svg";
  const SVG_TAGS = ["svg", "path", "rect", "text", "line", "circle", "g"];

  // ---------- tiny DOM helper ----------
  function h(tag, attrs, ...kids) {
    const el = SVG_TAGS.includes(tag) ? document.createElementNS(SVGNS, tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "value") el.value = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    return el;
  }
  const T = (id) => ({ "data-testid": id });
  /* Dark / light theme: the choice is remembered in this browser (localStorage) and applied before anything is drawn. */
  const THEME_KEY = "ferovia_theme";
  const theme = () => (localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark");
  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    const m = document.querySelector('meta[name="theme-color"]'); if (m) m.setAttribute("content", t === "light" ? "#F1F5F9" : "#0A2540");
  }
  applyTheme(theme());

  // ---------- session + API ----------
  const store = {
    get access() { return localStorage.getItem("fa"); },
    get refresh() { return localStorage.getItem("fr"); },
    get user() { try { return JSON.parse(localStorage.getItem("fu")); } catch (e) { return null; } },
    set(a, r, u) { localStorage.setItem("fa", a); if (r) localStorage.setItem("fr", r); if (u) localStorage.setItem("fu", JSON.stringify(u)); },
    clear() { ["fa", "fr", "fu"].forEach((k) => localStorage.removeItem(k)); },
  };
  // Every button is shown or hidden from the user's permission codes (the server enforces the same codes).
  const perms = () => (store.user || {}).permissions || [];
  const can = (code) => perms().includes(code);
  const viewOnly = () => !perms().some((p) => p !== "batch.view" && p !== "device.view");
  const designationOf = (u) => (u || {}).designation || ((u || {}).role === "admin" ? "Admin" : "No designation yet");
  const roleBadge = (u, id) => h("span", { class: "chip", style: `--c:${(u || {}).role === "admin" ? "#A78BFA" : (u || {}).designation ? "#2A9D8F" : "#38BDF8"}`, ...T(id) }, designationOf(u).toUpperCase());
  /* Keep the stored account (and so the buttons) in step with what an Admin changed. */
  const rememberUser = (u) => { if (u && !(store.user && store.user.id !== u.id)) store.set(store.access, null, Object.assign({}, store.user, { full_name: u.full_name, role: u.role, designation: u.designation, permissions: u.permissions, must_change_password: u.must_change_password })); };
  const fmtDate = (v) => (v ? new Date(v).toLocaleString() : "Never");

  /* An error says what is wrong, which record it is about and what to do next. Messages from the server are kept; the generic ones are completed. */
  const errText = (v) => Array.isArray(v) ? v.map(errText).join(" ") : (v && typeof v === "object")
    ? (v.row != null ? `Row ${v.row}: ${errText(v.errors)}` : Object.entries(v).map(([k, x]) => `${k}: ${errText(x)}`).join("; ")) : String(v);
  function errMsg(data, status) {
    if (data && typeof data === "object") {
      if (data.detail) return String(data.detail);
      if (Array.isArray(data.rows)) return `Nothing was imported or saved. Fix these rows in the file and upload it again. ${data.rows.map(errText).join(" ")}`;
      const parts = Object.entries(data).map(([k, v]) => `${k}: ${errText(v)}`);
      if (parts.length) return parts.join(" | ");
    }
    if (status === 429) return "Too many requests. Wait a minute, then try again.";
    if (status === 403) return "You do not have permission to do this. Ask an Admin to give your role the permission if you need it.";
    if (status === 404) return "This record was not found: it may have been deleted by someone else. Go back and refresh the list.";
    if (status >= 500) return `The server had a problem (status ${status}) and did not finish; nothing was changed. Try again in a minute, and tell an Admin if it keeps happening.`;
    return `The request was not accepted (status ${status}). Check what you entered and try again.`;
  }
  /* The refresh token works once (the server rotates it), so parallel requests that find the access token expired
     must all wait for the same renewal: a second attempt with the old token is refused and would sign the user out. */
  let renewal = null;
  function renewSession() {
    if (!renewal) {
      renewal = (async () => {
        const r = await fetch(API + "api/auth/refresh/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh: store.refresh }) }).catch(() => null);
        if (!r || !r.ok) return false;
        const d = await r.json(); store.set(d.access, d.refresh, null); return true;
      })().finally(() => { renewal = null; });
    }
    return renewal;
  }
  async function raw(path, opt = {}, retry = true) {
    const headers = Object.assign({}, opt.headers || {});
    let body = opt.body;
    if (opt.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opt.json); }
    const sent = store.access;   // the token this request goes out with
    if (sent && !opt.anon) headers.Authorization = "Bearer " + sent;
    let res;
    try { res = await fetch(API + path, { method: opt.method || "GET", headers, body }); }
    catch (e) { sync.online = false; throw new Error("Cannot reach the server, so nothing was saved. Check your internet connection and press Retry; the free Render instance may be waking up (30-60 s)."); }
    sync.online = true; if (res.ok) sync.at = Date.now();
    if (res.status === 401 && retry && store.refresh && !opt.anon) {
      // already renewed while this request was on its way: just send it again
      if ((store.access && store.access !== sent) || await renewSession()) return raw(path, opt, false);
      store.clear(); location.hash = "#/login"; throw new Error("Session expired. Please sign in again.");
    }
    let data = null;
    try { data = res.status === 204 ? null : await res.json(); } catch (e) { /* empty body */ }
    if (!res.ok) {
      if (res.status === 403 && data && data.code === "password_change_required") { rememberUser(Object.assign({}, store.user, { must_change_password: true })); location.hash = "#/set-password"; }
      throw new Error(errMsg(data, res.status));
    }
    return data;
  }
  const api = {
    login: (email, password) => raw("api/auth/login/", { method: "POST", json: { email, password }, anon: true }),
    logout: () => raw("api/auth/logout/", { method: "POST", json: { refresh: store.refresh } }).catch(() => null),
    profile: () => raw("api/auth/profile/"),
    certifications: () => raw("api/auth/certifications/"),
    signature: () => raw("api/auth/signature/"),
    saveSignature: (image) => raw("api/auth/signature/", { method: "PUT", json: { image } }),
    deleteSignature: () => raw("api/auth/signature/", { method: "DELETE" }),
    activity: (limit = 8) => raw(`api/auth/activity/?limit=${limit}`),
    stats: () => raw("api/auth/stats/"),
    saveProfile: (b) => raw("api/auth/profile/", { method: "PATCH", json: b }),
    changePassword: (b) => raw("api/auth/change-password/", { method: "POST", json: b }),
    users: () => raw("api/auth/users/"),
    addUser: (b) => raw("api/auth/users/", { method: "POST", json: b }),
    resetPassword: (id) => raw(`api/auth/users/${id}/reset-password/`, { method: "POST" }),
    setRole: (id, role) => raw(`api/auth/users/${id}/`, { method: "PATCH", json: { role } }),
    permissionList: () => raw("api/auth/permissions/"),
    designations: () => raw("api/auth/designations/"),
    addDesignation: (b) => raw("api/auth/designations/", { method: "POST", json: b }),
    saveDesignation: (id, b) => raw(`api/auth/designations/${id}/`, { method: "PATCH", json: b }),
    dashboard: () => raw("api/dashboard/summary/"),
    batches: (p) => raw("api/batches/?" + new URLSearchParams(Object.entries(p).filter(([, v]) => v !== "" && v != null))),
    batch: (id) => raw(`api/batches/${id}/`),
    patchBatch: (id, b) => raw(`api/batches/${id}/`, { method: "PATCH", json: b }),
    saveBatch: (id, b) => raw(id ? `api/batches/${id}/` : "api/batches/", { method: id ? "PUT" : "POST", json: b }),
    delBatch: (id) => raw(`api/batches/${id}/`, { method: "DELETE" }),
    photo: (id, f) => { const fd = new FormData(); fd.append("photo", f); return raw(`api/batches/${id}/upload-photo/`, { method: "POST", body: fd }); },
    csv: (f) => { const fd = new FormData(); fd.append("file", f); return raw("api/batches/import-csv/", { method: "POST", body: fd }); },
    simulate: (b) => raw("api/digital-twin/simulate/", { method: "POST", json: b }),
    simulateV2: (b) => raw("api/digital-twin/v2/simulate/", { method: "POST", json: b }),
    twinPresets: () => raw("api/digital-twin/v2/presets/"),
    whatIf: (b) => raw("api/digital-twin/v2/whatif/", { method: "POST", json: b }),
    afie: (b) => raw("api/afie/evaluate/", { method: "POST", json: b }),
    ai: (b) => raw("api/ai/recommend/", { method: "POST", json: b }),
    alerts: (sev) => raw("api/alerts/" + (sev ? "?severity=" + encodeURIComponent(sev) : "")),
    unread: () => raw("api/alerts/unread-count/"),
    analytics: (variable) => raw("api/dashboard/analytics/?variable=" + encodeURIComponent(variable)),
    glossary: () => raw("api/glossary/"),
    reportPdf: async (id) => {
      const get = () => fetch(`${API}api/batches/${id}/report.pdf`, { headers: { Authorization: "Bearer " + store.access } });
      let res;
      try { res = await get(); } catch (e) { throw new Error("Cannot reach the server, so nothing was saved. Check your internet connection and press Retry; the free Render instance may be waking up (30-60 s)."); }
      if (res.status === 401) { await raw("api/auth/profile/"); res = await get(); }   // raw() refreshes an expired token
      if (!res.ok) { let d = null; try { d = await res.json(); } catch (e) { /* not JSON */ } throw new Error(errMsg(d, res.status)); }
      return res.blob();
    },
    organisms: () => raw("api/organisms/"),
    saveOrganism: (id, b) => raw(`api/organisms/${id}/`, { method: "PATCH", json: b }),
    saveUser: (id, b) => raw(`api/auth/users/${id}/`, { method: "PATCH", json: b }),
    mine: () => raw("api/batches/?mine=true&page_size=5"),
    samples: (id) => raw(`api/batches/${id}/samples/`),
    addSample: (id, b) => raw(`api/batches/${id}/samples/`, { method: "POST", json: b }),
    updateSample: (id, sid, b) => raw(`api/batches/${id}/samples/${sid}/`, { method: "PATCH", json: b }),
    deleteSample: (id, sid) => raw(`api/batches/${id}/samples/${sid}/`, { method: "DELETE" }),
    kpis: (id) => raw(`api/batches/${id}/kpis/`),
    verifySample: (id, sid) => raw(`api/batches/${id}/samples/${sid}/verify/`, { method: "POST", json: {} }),
    readings: (id) => raw(`api/batches/${id}/readings/`),
    addReading: (id, b) => raw(`api/batches/${id}/readings/`, { method: "POST", json: b }),
    readingsCsv: (id, f) => { const fd = new FormData(); fd.append("file", f); return raw(`api/batches/${id}/readings/import-csv/`, { method: "POST", body: fd }); },
    lifecycle: (id) => raw(`api/batches/${id}/lifecycle/`),
    upstream: (id) => raw(`api/batches/${id}/upstream/`),
    saveUpstream: (id, name, b) => raw(`api/batches/${id}/upstream/${name}/`, { method: "PUT", json: b }),
    downstream: (id) => raw(`api/batches/${id}/downstream/`),
    saveStep: (id, kind, b) => raw(`api/batches/${id}/downstream/${kind}/`, { method: "PUT", json: b }),
    saveProductQc: (id, b) => raw(`api/batches/${id}/product-qc/`, { method: "PUT", json: b }),
    rejectSample: (id, sid, reason) => raw(`api/batches/${id}/samples/${sid}/reject/`, { method: "POST", json: { reason } }),
    trace: (id) => raw(`api/batches/${id}/trace/`),
    predict: (id) => raw("api/ml/predict/", { method: "POST", json: { batch_id: id } }),
    batchAlerts: (id) => raw(`api/alerts/?batch=${id}&state=open`),
    markRead: (id) => raw(`api/alerts/${id}/mark-read/`, { method: "POST" }),
  };

  // ---------- design helpers ----------
  const ICONS = {
    dashboard: "M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z",
    batches: "M9 3v2h1v4.6L5.2 18A2 2 0 0 0 7 21h10a2 2 0 0 0 1.8-3L14 9.6V5h1V3H9zm3 8.2L15.6 18H8.4L12 11.2z",
    twin: "M3.5 18.5l6-6 4 4L22 8l-1.4-1.4-7.1 7.1-4-4L2 17l1.5 1.5z",
    afie: "M5 9.2h3V19H5V9.2zM10.6 5h2.8v14h-2.8V5zm5.6 8H19v6h-2.8v-6z",
    alerts: "M12 22a2 2 0 0 0 2-2h-4a2 2 0 0 0 2 2zm6-6v-5c0-3.1-1.6-5.6-4.5-6.3V4a1.5 1.5 0 0 0-3 0v.7C7.6 5.4 6 7.9 6 11v5l-2 2v1h16v-1l-2-2z",
    profile: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm0 2c-2.7 0-8 1.3-8 4v2h16v-2c0-2.7-5.3-4-8-4z",
  };
  const DROP = "M12 2.7s-6 6.4-6 10.6a6 6 0 0 0 12 0C18 9.1 12 2.7 12 2.7z";
  const CHECK = "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-2 15l-5-5 1.4-1.4L10 14.2l7.6-7.6L19 8l-9 9z";
  const KPI_ICONS = {
    dashboard_total_card: ICONS.batches, dashboard_active_card: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-2 14.5v-9l7 4.5-7 4.5z",
    dashboard_completed_card: CHECK,
    dashboard_yield_card: "M16 6l2.3 2.3-4.9 4.9-4-4L2 16.6 3.4 18l6-6 4 4 6.3-6.3L22 12V6h-6z",
    dashboard_temp_card: "M15 13V5a3 3 0 0 0-6 0v8a5 5 0 1 0 6 0z",
    dashboard_ph_card: DROP,
    twin_final_x_card: ICONS.batches, twin_final_s_card: DROP, twin_final_p_card: CHECK, twin_peak_mu_card: ICONS.twin,
  };
  const svgIcon = (d, size = 22) => h("svg", { viewBox: "0 0 24 24", width: size, height: size, fill: "currentColor", "aria-hidden": "true" }, h("path", { d }));
  const wordmark = () => h("div", { class: "wordmark", ...T("app_wordmark"), "aria-label": "Ferovia" }, h("img", { class: "logo-d", src: "img/ferovia_icon_dark.svg", alt: "", width: 30, height: 30 }), h("img", { class: "logo-l", src: "img/ferovia_icon_light.svg", alt: "", width: 30, height: 30 }), h("span", {}, "Ferovia"));
  const syncChip = () => h("span", { class: "sync", ...T("sync_status_text") }, h("i"), h("b", {}, "Syncing..."));
  // the toggle shows the theme you would switch TO: a moon in light mode, a sun in dark mode (drawn, not a font glyph)
  const themeIcon = (current) => svgIcon(current === "light"
    ? "M12 3a9 9 0 1 0 9 9c0-.46-.04-.92-.1-1.36a5.389 5.389 0 0 1-4.4 2.26 5.403 5.403 0 0 1-3.14-9.8c-.44-.06-.9-.1-1.36-.1z"
    : "M12 7c-2.76 0-5 2.24-5 5s2.24 5 5 5 5-2.24 5-5-2.24-5-5-5zM2 13h2c.55 0 1-.45 1-1s-.45-1-1-1H2c-.55 0-1 .45-1 1s.45 1 1 1zm18 0h2c.55 0 1-.45 1-1s-.45-1-1-1h-2c-.55 0-1 .45-1 1s.45 1 1 1zM11 2v2c0 .55.45 1 1 1s1-.45 1-1V2c0-.55-.45-1-1-1s-1 .45-1 1zm0 18v2c0 .55.45 1 1 1s1-.45 1-1v-2c0-.55-.45-1-1-1s-1 .45-1 1z", 20);
  const TICK = "M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z";
  const themeButton = () => {
    const btn = h("button", { class: "theme-btn", type: "button", ...T("theme_toggle_btn"), onclick: () => {
      const next = theme() === "light" ? "dark" : "light"; localStorage.setItem(THEME_KEY, next); applyTheme(next);
      btn.replaceChildren(themeIcon(next)); btn.setAttribute("aria-label", next === "light" ? "Switch to dark theme" : "Switch to light theme"); btn.title = btn.getAttribute("aria-label");
    } }, themeIcon(theme()));
    btn.setAttribute("aria-label", theme() === "light" ? "Switch to dark theme" : "Switch to light theme"); btn.title = btn.getAttribute("aria-label");
    return btn;
  };
  /* The top bar holds the logo, the theme toggle and the sync chip. On a wide screen the SAME elements move into the side navigation
     (logo at the top, sync and theme above the signed-in user) and the empty top bar is hidden; on a phone nothing moves. */
  const WEB_VERSION = "Ferovia 1.0.0 (build 1)";   // the product version, the same as the phone app shows
  const topbar = () => h("div", { class: "topbar" }, wordmark(), h("div", { class: "topbar-right" }, themeButton(), syncChip()));
  const WIDE = window.matchMedia("(min-width:900px)");
  function placeChrome() {
    const nav = document.querySelector("nav.nav"), tb = document.querySelector(".topbar"); if (!nav || !tb) return;
    const brand = nav.querySelector(".side-brand"), tools = nav.querySelector(".side-tools"), right = tb.querySelector(".topbar-right");
    const wm = document.querySelector('[data-testid="app_wordmark"]'), th = document.querySelector('[data-testid="theme_toggle_btn"]'), sy = document.querySelector('[data-testid="sync_status_text"]');
    if (!brand || !tools || !right || !wm || !th || !sy) return;
    if (WIDE.matches) { brand.append(wm); tools.append(sy, th); } else { tb.prepend(wm); right.append(th, sy); }
  }
  WIDE.addEventListener("change", placeChrome);
  const sideFooter = () => {
    const u = store.user || {}, name = u.full_name || u.email || "";
    return h("div", { class: "side-foot" },
      h("div", { class: "side-tools" }),
      h("div", { class: "side-user", ...T("side_user_card") }, h("div", { class: "side-avatar", "aria-hidden": "true" }, initialsOf(name)),
        h("div", { class: "side-id" }, h("div", { class: "side-name", ...T("side_user_name_text") }, name), roleBadge(u, "side_role_badge"))),
      h("button", { class: "btn ghost side-out", ...T("side_logout_btn"), onclick: async () => { await api.logout(); store.clear(); unread = 0; location.hash = "#/login"; } }, "Sign out"),
      h("div", { class: "side-version", ...T("side_version_text") }, WEB_VERSION));
  };
  function renderSync() {
    const secs = Math.max(0, Math.floor((Date.now() - sync.at) / 1000));
    let txt, cls;
    if (!sync.online) { txt = "Offline - retrying"; cls = "bad"; }
    else if (!sync.at) { txt = "Syncing..."; cls = ""; }
    else if (secs < 5) { txt = "Synced just now"; cls = "ok"; }
    else if (secs < 60) { txt = `Synced ${secs}s ago`; cls = "ok"; }
    else { txt = `Synced ${Math.floor(secs / 60)} min ago`; cls = "warn"; }
    document.querySelectorAll(".sync").forEach((el) => { el.className = "sync " + cls; el.lastChild.textContent = txt; });
  }

  // ---------- shared widgets ----------
  const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
  const chip = (status, id) => h("span", { class: "chip", style: `--c:${COLORS[status] || "#94A3B8"}`, ...T(id) }, String(status).toUpperCase());
  const sevColor = (s) => ({ critical: "#EF4444", warning: "#F59E0B" }[s] || "#38BDF8");
  const sevChip = (s, id) => h("span", { class: "chip", style: `--c:${sevColor(s)}`, ...T(id) }, String(s).toUpperCase());
  const kpi = (label, value, id, accent) => h("div", { class: "kpi", style: `--accent:${accent}`, ...T(id) }, h("div", { class: "l" }, label, KPI_ICONS[id] ? svgIcon(KPI_ICONS[id], 20) : null), h("div", { class: "v" }, value));
  const errBox = (msg, id) => (msg ? h("div", { class: "err", role: "alert", ...T(id) }, msg) : null);
  // Element.append(null) writes the text "null": drop empty children first.
  const addAll = (el, ...kids) => el.append(...kids.flat().filter((k) => k != null && k !== false));
  const spinner = (id) => h("div", { class: "spin", ...T(id) });
  // field(): id is the DOM id; testId (optional) is the data-testid
  function field(label, id, value, o = {}) {
    const input = o.area
      ? h("textarea", { id, rows: 3, "data-testid": o.t || id }, value || "")
      : h("input", { id, type: o.type || "text", value: value == null ? "" : value, inputmode: o.num ? "decimal" : null, autocomplete: o.auto || "off", "data-testid": o.t || id });
    return h("div", {}, h("label", { for: id }, label), input);
  }
  const val = (id) => document.getElementById(id).value;
  const num = (id) => Number(String(val(id)).trim());
  function select(label, id, options, current, t) {
    const s = h("select", { id, "data-testid": t || id }, options.map(([v, tx]) => h("option", { value: v }, tx)));
    s.value = current;
    return h("div", {}, h("label", { for: id }, label), s);
  }
  function emptyState(text, id, ill) {
    return h("div", { class: "empty" }, ill ? h("img", { src: `img/ill_${ill}.svg`, width: 150, height: 150, alt: "", style: "display:block;margin:0 auto" }) : null, h("div", { class: "muted", ...T(id) }, text));
  }
  function logo(size) {
    return h("img", { src: "img/ferovia_icon_dark.svg", width: size, height: size, alt: "Ferovia logo" });
  }
  const illus = (name, caption, tid) => h("figure", { class: "ill", ...T(tid) }, h("img", { src: `img/ill_${name}.svg`, width: 150, height: 150, alt: "" }), h("figcaption", {}, caption));

  // ---------- SVG charts ----------
  const W = 600, H = 210, PL = 44, PR = 12, PT = 12, PB = 34;
  function niceMax(v) { if (v <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); const n = v / p; return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p; }
  function axes(svg, ymin, ymax) {
    for (let i = 0; i <= 4; i++) {
      const y = PT + ((H - PT - PB) * i) / 4, v = ymax - ((ymax - ymin) * i) / 4;
      svg.append(h("line", { x1: PL, x2: W - PR, y1: y, y2: y, stroke: "#24346E", "stroke-opacity": 0.6 }));
      svg.append(h("text", { x: PL - 6, y: y + 4, "text-anchor": "end", fill: "#94A3B8", "font-size": 10 }, +v.toFixed(2)));
    }
  }
  function lineChart(series, id, colors = PALETTE) {
    if (!series.length || series.some((s) => !s.length)) return h("div", { class: "card muted", ...T(id) }, "No data");
    const svg = h("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", ...T(id) });
    const all = series.flat();
    let lo = Math.min(...all), hi = Math.max(...all);
    if (lo === hi) { lo -= 1; hi += 1; }
    const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
    axes(svg, lo, hi);
    const n = Math.max(...series.map((s) => s.length));
    series.forEach((s, k) => {
      const pts = s.map((v, i) => [PL + (W - PL - PR) * (n === 1 ? 0.5 : i / (n - 1)), PT + (H - PT - PB) * (1 - (v - lo) / (hi - lo))]);
      svg.append(h("path", { d: pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(""), fill: "none", stroke: colors[k % colors.length], "stroke-width": 2.5, "stroke-linejoin": "round" }));
    });
    return svg;
  }
  function barChart(labels, values, id) {
    if (!values.length) return h("div", { class: "card muted", ...T(id) }, "No data");
    const svg = h("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", ...T(id) });
    const ymax = niceMax(Math.max(...values, 1));
    axes(svg, 0, ymax);
    const slot = (W - PL - PR) / values.length, bw = Math.min(56, slot * 0.6);
    values.forEach((v, i) => {
      const hh = (H - PT - PB) * (v / ymax), x = PL + slot * i + (slot - bw) / 2;
      svg.append(h("rect", { x, y: H - PB - hh, width: bw, height: hh, rx: 6, fill: COLORS[labels[i]] || "#94A3B8" }));
      svg.append(h("text", { x: x + bw / 2, y: H - PB + 16, "text-anchor": "middle", fill: "#CBD5E1", "font-size": 11 }, cap(labels[i])));
      svg.append(h("text", { x: x + bw / 2, y: H - PB - hh - 4, "text-anchor": "middle", fill: "#F8FAFC", "font-size": 11 }, v));
    });
    return svg;
  }
  // Trajectories of each production batch over elapsed hours on top of the golden-batch envelope (green band = min-max, dashed = mean).
  function trajectoryChart(hours, env, batches, id) {
    const lines = batches.filter((b) => !b.is_golden && b.has_readings);
    const vals = lines.flatMap((b) => b.series).concat(env ? env.min.concat(env.max) : []).filter((v) => v != null);
    if (!vals.length || hours.length < 2) return h("div", { class: "card muted", ...T(id) }, "No readings yet");
    const svg = h("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", ...T(id) });
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = (hi - lo > 1e-9 ? hi - lo : 1) * 0.08; lo -= pad; hi += pad;
    axes(svg, lo, hi);
    const x0 = hours[0], x1 = hours[hours.length - 1];
    const px = (x) => PL + ((W - PL - PR) * (x - x0)) / (x1 - x0), py = (y) => PT + (H - PT - PB) * (1 - (y - lo) / (hi - lo));
    [0, 0.5, 1].forEach((f) => { const xv = x0 + (x1 - x0) * f; svg.append(h("text", { x: px(xv), y: H - PB + 16, "text-anchor": "middle", fill: "#94A3B8", "font-size": 10 }, xv.toFixed(0) + " h")); });
    if (env) {
      const idx = hours.map((_, i) => i).filter((i) => env.min[i] != null && env.max[i] != null);
      if (idx.length > 1) {
        const up = idx.map((i) => `${px(hours[i]).toFixed(1)},${py(env.max[i]).toFixed(1)}`);
        const dn = idx.slice().reverse().map((i) => `${px(hours[i]).toFixed(1)},${py(env.min[i]).toFixed(1)}`);
        svg.append(h("polygon", { points: up.concat(dn).join(" "), fill: "#22C55E", "fill-opacity": 0.18 }));
        svg.append(h("path", { d: idx.filter((i) => env.mean[i] != null).map((i, k) => (k ? "L" : "M") + px(hours[i]).toFixed(1) + "," + py(env.mean[i]).toFixed(1)).join(""), fill: "none", stroke: "#22C55E", "stroke-width": 2, "stroke-dasharray": "8 6" }));
      }
    }
    lines.forEach((b, k) => {
      let d = "", open = false;
      b.series.forEach((v, i) => {
        if (v == null || i >= hours.length) { open = false; return; }
        d += (open ? "L" : "M") + px(hours[i]).toFixed(1) + "," + py(v).toFixed(1); open = true;
      });
      svg.append(h("path", { d, fill: "none", stroke: PALETTE[k % PALETTE.length], "stroke-width": 2.5, "stroke-linejoin": "round" }));
    });
    return svg;
  }
  const legend = (items) => h("div", { class: "legend" }, items.map(([c, t]) => h("span", {}, h("i", { style: `background:${c}` }), t)));

  // ---------- views ----------
  const root = document.getElementById("app");
  const views = {};
  let unread = 0;

  function shell(active, ...content) {
    const tabs = [["dashboard", "Home", "nav_dashboard_tab"], ["batches", "Batches", "nav_batches_tab"], ["alerts", "Alerts", "nav_alerts_tab"], ["profile", "Settings", "nav_profile_tab"]];
    const nav = h("nav", { class: "nav", "aria-label": "Main" }, tabs.map(([r, label, id]) =>
      h("button", { class: r === active ? "active" : "", "aria-label": label, ...T(id), onclick: () => { location.hash = "#/" + r; } }, svgIcon(ICONS[r]), h("span", { class: "lbl" }, label),
        r === "alerts" && unread > 0 ? h("span", { class: "badge", ...T("nav_alerts_badge_text") }, unread > 99 ? "99+" : unread) : null)));
    nav.prepend(h("div", { class: "side-brand" }));
    nav.append(sideFooter());
    root.replaceChildren(nav, h("main", { class: "shell" }, topbar(), viewOnly() ? h("div", { class: "readonly", ...T("readonly_banner_text") }, "View-only access: you can view data but not change anything. An Admin assigns your designation.") : null, ...content));
    placeChrome();
    renderSync();
  }
  // quiet=true (live refresh): keep the current content on screen, swap it only when fresh data arrived.
  async function loadInto(host, spinnerId, errId, fn, retryFn, quiet) {
    if (!quiet) host.replaceChildren(spinner(spinnerId));
    const target = quiet ? h("div") : host;
    try {
      if (!quiet) host.replaceChildren();
      await fn(target);
      if (quiet) host.replaceChildren(...target.childNodes);
    } catch (e) {
      if (quiet) return;   // keep showing the last good data; the sync chip shows "Offline"
      host.replaceChildren(errBox(e.message, errId), h("button", { class: "btn ghost", ...T(errId.replace("_error_banner", "_retry_btn")), onclick: () => retryFn() }, "Retry"));
    }
  }
  async function refreshUnread() { try { unread = (await api.unread()).unread_count; } catch (e) { /* ignore */ } }
  function updateBadge() {
    const b = document.querySelector('[data-testid="nav_alerts_badge_text"]'), t = document.querySelector('[data-testid="nav_alerts_tab"]');
    if (b) b.remove();
    if (t && unread > 0) t.append(h("span", { class: "badge", ...T("nav_alerts_badge_text") }, unread > 99 ? "99+" : unread));
  }

  views.login = () => {
    const err = h("div");
    const go = async (e) => {
      e.preventDefault(); err.replaceChildren();
      const btn = document.querySelector('[data-testid="login_submit_btn"]');
      if (btn.disabled) return;
      btn.disabled = true;
      try { const d = await api.login(val("login_email").trim(), val("login_password")); store.set(d.access, d.refresh, d.user); location.hash = "#/dashboard"; }
      catch (x) { err.replaceChildren(errBox(x.message, "login_error_banner")); }
      finally { btn.disabled = false; }
    };
    root.replaceChildren(h("div", { class: "auth" }, h("div", { class: "brand" }, logo(96), h("h1", { class: "name", ...T("login_title_text") }, "Ferovia"), h("div", { class: "tagline", ...T("login_subtitle_text") }, "Monitor. Predict. Verify.")),
      h("div", { class: "card", style: "margin-top:16px" }, h("h2", {}, "Sign In"), err,
        h("form", { onsubmit: go, novalidate: true },
          field("Email", "login_email", "", { type: "email", auto: "username", t: "login_email_input" }),
          field("Password", "login_password", "", { type: "password", auto: "current-password", t: "login_password_input" }),
          h("div", { style: "margin-top:16px" }, h("button", { class: "btn", style: "width:100%", type: "submit", ...T("login_submit_btn") }, "Sign In")),
          h("p", { class: "muted" }, "Accounts are created by your administrator."))),
      h("div", { class: "qr-row", ...T("login_qr_row") },
        h("figure", { class: "qr" }, h("img", { src: "img/ferovia-source-qr.png", alt: "QR code: view the Ferovia source code on GitHub", width: 112, height: 112, ...T("login_qr_source_img") }),
          h("figcaption", { class: "muted", ...T("login_qr_source_text") }, "Scan to view the source code")))));
  };

  /* Forced first step for an account that still has a temporary password (the server refuses everything else). */
  views.setPassword = () => {
    const err = h("div");
    const go = async (e) => {
      e.preventDefault(); err.replaceChildren();
      const show = (m) => err.replaceChildren(errBox(m, "set_password_error_banner"));
      const next = val("sp_new");
      if (next !== val("sp_confirm")) return show("Passwords do not match.");
      if (next.length < 8 || ![/[a-z]/, /[A-Z]/, /[0-9]/, /[^A-Za-z0-9]/].every((r) => r.test(next))) return show("Use at least 8 characters with upper and lower case letters, a number and a symbol.");
      try {
        await api.changePassword({ old_password: val("sp_old"), new_password: next, new_password_confirm: val("sp_confirm") });
        rememberUser(await api.profile()); location.hash = "#/dashboard";
      } catch (x) { show(x.message); }
      return undefined;
    };
    root.replaceChildren(h("div", { class: "auth" }, h("div", { class: "brand" }, logo(72)),
      h("h1", T("set_password_title_text"), "Set a new password"),
      h("div", { class: "muted" }, "You signed in with a temporary password. Choose your own before continuing."),
      h("div", { class: "card", style: "margin-top:16px" }, err, h("form", { onsubmit: go, novalidate: true },
        field("Temporary password", "sp_old", "", { type: "password", auto: "current-password", t: "set_password_old_input" }),
        field("New password", "sp_new", "", { type: "password", auto: "new-password", t: "set_password_new_input" }),
        field("Confirm new password", "sp_confirm", "", { type: "password", auto: "new-password", t: "set_password_confirm_input" }),
        h("div", { class: "muted" }, "At least 8 characters: upper and lower case letters, a number and a symbol."),
        h("div", { class: "row", style: "margin-top:16px" }, h("button", { class: "btn", type: "submit", ...T("set_password_save_btn") }, "Save password"),
          h("button", { class: "btn ghost", type: "button", ...T("set_password_logout_btn"), onclick: async () => { await api.logout(); store.clear(); location.hash = "#/login"; } }, "Log out")))))); 
  };

  const dialog = (id, ...content) => {
    const dlg = h("div", { class: "dialog", ...T(id) }, h("div", { class: "card", style: "max-height:85vh;overflow:auto;width:100%" }, content));
    document.body.append(dlg);
    return dlg;
  };
  /* The only moment a temporary password is visible: it is not kept anywhere in the app. */
  function showTemporaryPassword(user, onClose) {
    const note = h("div", { class: "muted", ...T("temp_password_note_text") }, "Shown only once. Give it to the employee; they must change it at first sign-in.");
    const dlg = dialog("temp_password_dialog", h("h2", { style: "margin-top:0" }, "Temporary password"), h("div", { class: "muted" }, user.email),
      h("code", { style: "display:block;font-size:18px;margin:12px 0;word-break:break-all;user-select:all", ...T("temp_password_text") }, user.temporary_password), note,
      h("div", { class: "row", style: "margin-top:12px" },
        h("button", { class: "btn", ...T("temp_password_copy_btn"), onclick: async () => {
          try { await navigator.clipboard.writeText(user.temporary_password); note.textContent = "Copied."; } catch (e) { note.textContent = "Copy failed: select the password and copy it by hand."; }
        } }, "Copy"),
        h("button", { class: "btn ghost", ...T("temp_password_close_btn"), onclick: () => { dlg.remove(); onClose(); } }, "Done")));
  }
  function addEmployee(designations, onDone) {
    const err = h("div");
    const dlg = dialog("employee_dialog", h("h2", { style: "margin-top:0" }, "Add employee"), err,
      field("Full name", "emp_name", "", { t: "employee_name_input" }), field("Email", "emp_email", "", { type: "email", t: "employee_email_input" }),
      field("Phone", "emp_phone", "", { t: "employee_phone_input" }), field("Employee ID", "emp_id", "", { t: "employee_id_input" }),
      select("Designation", "emp_designation", [["", "No designation (view only)"], ...designations.map((d) => [String(d.id), d.name])], "", "employee_designation_dropdown"),
      h("div", { class: "muted" }, "Permissions come from the designation."),
      h("div", { class: "row", style: "margin-top:12px" },
        h("button", { class: "btn", ...T("employee_create_btn"), onclick: async (e) => {
          const btn = e.currentTarget, pick = val("emp_designation");
          if (btn.disabled) return;
          btn.disabled = true; err.replaceChildren();
          try {
            const created = await api.addUser({ full_name: val("emp_name").trim(), email: val("emp_email").trim(), phone: val("emp_phone").trim(), employee_id: val("emp_id").trim(), designation_id: pick ? Number(pick) : null });
            dlg.remove(); showTemporaryPassword(created, onDone);
          } catch (x) { err.replaceChildren(errBox(x.message, "employee_error_banner")); btn.disabled = false; }
        } }, "Create account"),
        h("button", { class: "btn ghost", ...T("employee_cancel_btn"), onclick: () => dlg.remove() }, "Cancel")));
  }
  function confirmThen(text, action) {
    const dlg = dialog("user_confirm_dialog", h("p", {}, text), h("div", { class: "row" },
      h("button", { class: "btn danger", ...T("user_confirm_btn"), onclick: () => { dlg.remove(); action(); } }, "Confirm"),
      h("button", { class: "btn ghost", ...T("user_cancel_btn"), onclick: () => dlg.remove() }, "Cancel")));
  }

  const dstate = { organism: "", variable: "product_g_l" };
  const VARIABLES = [["product_g_l", "Product (g/L)"], ["biomass_g_l", "Biomass X (g/L)"], ["glucose_g_l", "Glucose (g/L)"], ["od600", "OD600 (AU)"], ["temperature", "Temperature (°C)"], ["ph", "pH"], ["dissolved_oxygen", "Dissolved O2 (%)"]];
  const fmt = (v, nd = 2, unit = "") => (v == null ? "–" : Number(v).toFixed(nd) + (unit ? " " + unit : ""));

  function openGlossary() {
    const body = h("div", { class: "muted" }, "Loading...");
    const dlg = h("div", { class: "dialog", ...T("glossary_dialog") }, h("div", { class: "card", style: "max-width:560px;max-height:80vh;overflow:auto" },
      h("h2", T("glossary_title_text"), "Glossary"), body,
      h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("glossary_close_btn"), onclick: () => dlg.remove() }, "Close"))));
    document.body.append(dlg);
    api.glossary().then((g) => body.replaceChildren(...g.terms.map((t, i) => h("div", { style: "margin:8px 0", ...T(`glossary_item_${i}_text`) },
      h("b", { style: "color:#2A9D8F" }, t.term + (t.unit ? `  [${t.unit}]` : "")), h("div", { class: "muted" }, t.definition)))))
      .catch((e) => body.replaceChildren(errBox(e.message, "glossary_error_banner")));
  }

  function analyticsSection(an, rerun) {
    const sec = h("div", { ...T("dashboard_analytics_section") });
    sec.append(h("div", { class: "row", style: "justify-content:space-between;align-items:center" }, h("h2", T("dashboard_analytics_title_text"), "Process analytics (per organism)"),
      h("button", { class: "btn ghost", ...T("dashboard_glossary_btn"), onclick: openGlossary }, "Glossary")));
    const orgs = an.organisms;
    if (!orgs.length) { sec.append(emptyState("No process data yet. Add readings to a batch.", "dashboard_analytics_empty_text")); return sec; }
    const org = orgs.find((o) => o.organism === dstate.organism) || orgs[0];
    dstate.organism = org.organism;
    const sel = select("Organism", "dashboard_organism_dropdown", orgs.map((o) => [o.organism, o.organism]), org.organism, "dashboard_organism_dropdown");
    sel.querySelector("select").onchange = (e) => { dstate.organism = e.target.value; rerun(); };
    const m = (k) => (org.summary[k] || {}).mean;
    sec.append(sel, h("div", { class: "muted", ...T("dashboard_analytics_note_text") },
      `KPIs are averaged only within ${org.organism}${org.product ? " (product: " + org.product + ")" : ""}: ${(org.summary.titre || {}).n || 0} production batches, ${org.golden_count} golden reference batches; organisms are never mixed.${org.best_batch ? " Best past batch: " + org.best_batch.batch_code + " (" + fmt(org.best_batch.titre, 2) + " g/L)." : ""}`));
    sec.append(h("div", { class: "grid" },
      kpi("Yp/s (g/g)", fmt(m("yp_s"), 3), "dashboard_yps_card", "#2A9D8F"), kpi("Yx/s (g/g)", fmt(m("yx_s"), 3), "dashboard_yxs_card", "#A78BFA"),
      kpi("Titre (g/L)", fmt(m("titre"), 2), "dashboard_titre_card", "#FBBF24"), kpi("Productivity (g/L/h)", fmt(m("productivity"), 3), "dashboard_qp_card", "#38BDF8"),
      kpi("% of theoretical Yp/s", org.theoretical_yps == null ? "n/a" : fmt(m("pct_of_theoretical"), 1), "dashboard_pcttheo_card", "#22C55E"),
      kpi("Substrate conversion (%)", fmt(m("substrate_conversion_pct"), 1), "dashboard_conv_card", "#38BDF8"),
      kpi("Max µ observed (1/h)", fmt(m("max_mu_obs"), 3), "dashboard_mumax_card", "#FB7185"), kpi("Doubling time (h)", fmt(m("doubling_time_h"), 2), "dashboard_td_card", "#A78BFA"),
      kpi("Time in spec (%)", fmt(m("pct_in_spec_overall"), 1), "dashboard_inspec_card", "#22C55E"),
      kpi("Mean deviation: temp. (°C) / pH", `${fmt(m("mean_abs_dev_temperature"), 2)} / ${fmt(m("mean_abs_dev_ph"), 2)}`, "dashboard_dev_card", "#FB7185")));
    const vsel = select("Variable", "dashboard_variable_dropdown", VARIABLES, dstate.variable, "dashboard_variable_dropdown");
    vsel.querySelector("select").onchange = (e) => { dstate.variable = e.target.value; rerun(); };
    const lines = org.batches.filter((b) => !b.is_golden && b.has_readings);
    sec.append(h("h2", T("dashboard_trajectory_title_text"), "Trajectory vs golden envelope"), vsel,
      trajectoryChart(org.hours, org.envelope, org.batches, "dashboard_trajectory_chart"),
      h("div", { class: "legend", ...T("dashboard_trajectory_legend_text") },
        h("span", {}, h("i", { style: "background:#22C55E" }), org.envelope ? "golden min-max band, dashed = mean" : "no golden batch"),
        ...lines.map((b, k) => h("span", {}, h("i", { style: `background:${PALETTE[k % PALETTE.length]}` }), b.batch_code))));
    sec.append(h("h2", T("dashboard_batch_kpis_title_text"), `Batches in ${org.organism}`));
    org.batches.forEach((b, i) => sec.append(h("div", { class: "card item", ...T(`dashboard_batch_${i}_row`) },
      h("div", {}, h("b", { style: "color:#2A9D8F" }, b.batch_code), "  ", b.is_golden ? h("span", { style: "color:#FBBF24", ...T(`dashboard_batch_${i}_golden_text`) }, "Golden ") : "", chip(b.status, `dashboard_batch_${i}_status_chip`)),
      b.has_readings ? h("div", { class: "muted", ...T(`dashboard_batch_${i}_kpi_text`) }, `Yp/s ${fmt(b.kpis.yp_s, 3)} g/g · Yx/s ${fmt(b.kpis.yx_s, 3)} g/g · titre ${fmt(b.kpis.titre, 2)} g/L · Qp ${fmt(b.kpis.productivity, 3)} g/L/h · conversion ${fmt(b.kpis.substrate_conversion_pct, 1)} % · µmax obs ${fmt(b.kpis.max_mu_obs, 3)} 1/h${b.kpis.biomass_estimated ? " · biomass estimated from OD600" : ""}${b.kpis.frozen ? " · frozen at completion" : ""}`) : h("div", { class: "muted" }, "No readings"),
      b.has_readings && b.kpis.check_data ? h("div", { style: "color:#FB7185", ...T(`dashboard_batch_${i}_check_text`) }, "Check data: " + b.kpis.check_data_reasons.join(" ")) : "",
      b.has_readings ? h("div", { class: "muted", ...T(`dashboard_batch_${i}_spec_text`) }, `In spec ${fmt(b.spec.pct_in_spec_overall, 1)} % · max temp. deviation ${fmt(b.spec.max_abs_dev_temperature, 1)} °C · max pH deviation ${fmt(b.spec.max_abs_dev_ph, 2)}`) : "")));
    return sec;
  }

  views.dashboard = () => {
    const host = h("div");
    const me = store.user || {}, mineBox = h("div"), tasksBox = h("div", T("home_tasks"));
    const drawTasks = (list) => tasksBox.replaceChildren(h("h2", T("home_tasks_title_text"), "Your tasks"), list.length
      ? h("div", {}, list.slice(0, HOME_TASK_LIMIT).map((t, i) => taskCard(t, i)),
        list.length > HOME_TASK_LIMIT ? h("button", { class: "btn ghost", type: "button", ...T("home_tasks_view_all_btn"), onclick: () => { location.hash = "#/tasks"; } }, `View all ${list.length} tasks`) : null)
      : h("div", { class: "muted", ...T("home_tasks_empty_text") }, "Nothing is waiting for you right now."));
    api.batches({ page: 1, page_size: 100 }).then((d) => drawTasks(homeTasks(d.results || [], unread))).catch(() => tasksBox.replaceChildren());
    shell("dashboard", h("h1", T("dashboard_title_text"), "Home"),
      h("div", { class: "row", style: "margin-bottom:8px", ...T("dashboard_signed_in_row") }, h("span", { class: "muted", ...T("dashboard_signed_in_text") }, `Signed in as ${me.full_name || me.email}`), roleBadge(me, "dashboard_role_badge")),
      tasksBox, can("batch.create") ? mineBox : null, host);
    const run = (q) => loadInto(host, "dashboard_loading_indicator", "dashboard_error_banner", async (el) => {
      if (can("batch.create")) {
        try {
          const m = await api.mine();
          mineBox.replaceChildren(h("h2", T("dashboard_my_batches_title_text"), "My batches"), m.results.length
            ? h("div", T("dashboard_my_batches_list"), m.results.map((b, i) => h("div", { class: "card row sp", style: "margin-bottom:6px;cursor:pointer", ...T(`dashboard_my_batch_${i}_card`), onclick: () => { location.hash = "#/batches/" + b.id; } },
              h("span", {}, `${b.batch_code} – ${b.name}`), chip(b.status, `dashboard_my_batch_${i}_status_chip`))))
            : h("div", { class: "muted", ...T("dashboard_my_batches_empty_text") }, "You have not created any batches yet."));
        } catch (e) { /* the rest of the dashboard still loads */ }
      }
      const [d, anRes] = await Promise.all([api.dashboard(), api.analytics(dstate.variable).catch((e) => ({ error: e.message }))]);
      const an = anRes && !anRes.error ? anRes : null;
      const org = an && (an.organisms.find((o) => o.organism === dstate.organism) || an.organisms[0]);
      const om = (k) => (org && org.summary[k] ? org.summary[k].mean : null);
      el.append(h("div", { class: "grid" },
        kpi("Total batches", d.total_batches, "dashboard_total_card", "#2A9D8F"), kpi("Active", d.active_batches, "dashboard_active_card", "#A78BFA"),
        kpi("Completed", d.completed_batches, "dashboard_completed_card", "#38BDF8"), kpi(`Titre g/L (${org ? org.organism.split(" ")[0].slice(0, 12) : "organism"})`, fmt(om("titre"), 1), "dashboard_yield_card", "#FBBF24"),
        kpi("Mean temp. deviation (°C)", fmt(om("mean_abs_dev_temperature"), 2), "dashboard_temp_card", "#FB7185"), kpi("Mean pH deviation", fmt(om("mean_abs_dev_ph"), 2), "dashboard_ph_card", "#A78BFA")));
      el.append(an ? analyticsSection(an, () => run(true)) : h("div", {}, h("h2", T("dashboard_analytics_title_text"), "Process analytics (per organism)"), errBox(anRes ? anRes.error : "Analytics unavailable", "dashboard_analytics_error_banner")));
      const keys = Object.keys(d.status_breakdown);
      el.append(h("h2", T("dashboard_status_title_text"), "Batch status"), barChart(keys, keys.map((k) => d.status_breakdown[k]), "dashboard_status_chart"),
        h("div", { class: "muted", ...T("dashboard_status_legend_text") }, keys.map((k) => `${k}: ${d.status_breakdown[k]}`).join("  ")));
      el.append(h("h2", T("dashboard_temp_title_text"), "Temperature (current vs target)"),
        lineChart([d.temperature_trend.map((p) => p.current_temperature), d.temperature_trend.map((p) => p.target_temperature)], "dashboard_temp_chart"), legend([[PALETTE[0], "current"], [PALETTE[1], "target"]]));
      el.append(h("h2", T("dashboard_ph_title_text"), "pH (current vs target)"),
        lineChart([d.ph_trend.map((p) => p.current_ph), d.ph_trend.map((p) => p.target_ph)], "dashboard_ph_chart"), legend([[PALETTE[0], "current"], [PALETTE[1], "target"]]));
      el.append(h("h2", T("dashboard_yield_title_text"), "Yield & biomass trend"),
        lineChart([d.yield_trend.map((p) => p.product_yield), d.yield_trend.map((p) => p.biomass_concentration)], "dashboard_yield_chart"), legend([[PALETTE[0], "yield"], [PALETTE[1], "biomass"]]));
    }, () => run(), q === true);
    liveFn = () => run(true);
    run();
  };

  const bstate = { page: 1, search: "", status: "", organism: "", date_from: "", date_to: "", filters: false, msg: "" };
  views.batches = () => {
    const list = h("div");
    const csvIn = h("input", { type: "file", accept: ".csv,text/csv", style: "display:none", onchange: async (e) => {
      const f = e.target.files[0]; if (!f) return;
      try { const r = await api.csv(f); bstate.msg = `Imported ${r.created_count} batches.`; } catch (x) { bstate.msg = x.message; }
      views.batches();
    } });
    const top = h("div", { class: "row sp" }, h("h1", T("batches_title_text"), "Batches"), h("div", { class: "row" },
      h("button", { class: "btn ghost", ...T("batches_filter_toggle_btn"), onclick: () => { bstate.filters = !bstate.filters; views.batches(); } }, "Filters"),
      can("batch.create") ? h("button", { class: "btn ghost", ...T("batches_import_csv_btn"), onclick: () => csvIn.click() }, "Import CSV") : null,
      can("batch.create") ? h("button", { class: "btn", ...T("batches_add_btn"), onclick: () => { location.hash = "#/batches/new"; } }, "+ Add") : null));
    const filters = bstate.filters ? h("div", { class: "card" },
      select("Status", "f_status", [["", "All"], ...STATUSES.map((s) => [s, cap(s)])], bstate.status, "batches_status_dropdown"),
      select("Organism", "f_org", [["", "All organisms"], ...(bstate.organism ? [[bstate.organism, bstate.organism]] : [])], bstate.organism, "batches_organism_dropdown"),
      field("Created from (YYYY-MM-DD)", "f_from", bstate.date_from, { t: "batches_date_from_input" }),
      field("Created to (YYYY-MM-DD)", "f_to", bstate.date_to, { t: "batches_date_to_input" }),
      h("div", { class: "row", style: "margin-top:10px" },
        h("button", { class: "btn", onclick: () => { Object.assign(bstate, { status: val("f_status"), organism: val("f_org").trim(), date_from: val("f_from").trim(), date_to: val("f_to").trim(), page: 1 }); load(); } }, "Apply"),
        h("button", { class: "btn ghost", ...T("batches_clear_filters_btn"), onclick: () => { Object.assign(bstate, { status: "", organism: "", date_from: "", date_to: "", search: "", page: 1 }); views.batches(); } }, "Clear"))) : null;
    // the choices are the organisms that exist (the presets), not free text: a typo cannot return "nothing"
    if (bstate.filters) api.organisms().then((od) => {
      const sel = document.getElementById("f_org"); if (!sel) return;
      const names = [...new Set((od.results || od).map((o) => o.name).filter(Boolean))].sort();
      if (bstate.organism && !names.includes(bstate.organism)) names.push(bstate.organism);
      sel.replaceChildren(h("option", { value: "" }, "All organisms"), ...names.map((n) => h("option", { value: n }, n))); sel.value = bstate.organism;
    }).catch(() => { /* the list stays on "All organisms" */ });
    const search = h("input", { type: "search", placeholder: "Search code, name, organism", value: bstate.search, ...T("batches_search_input"),
      onkeydown: (e) => { if (e.key === "Enter") { bstate.search = e.target.value.trim(); bstate.page = 1; load(); } } });
    shell("batches", top, csvIn, bstate.msg ? h("div", { class: "ok", ...T("batches_message_text") }, bstate.msg) : null, h("div", { style: "margin:10px 0" }, search), filters, list);
    bstate.msg = "";
    function load(q) {
      loadInto(list, "batches_loading_indicator", "batches_error_banner", async (el) => {
        const d = await api.batches({ page: bstate.page, search: bstate.search, status: bstate.status, organism: bstate.organism, date_from: bstate.date_from, date_to: bstate.date_to });
        el.append(h("div", { class: "muted", ...T("batches_count_text") }, `${d.count} batches`));
        if (!d.results.length) {
          // say which filters are active and give a way out
          const active = [bstate.search && `search "${bstate.search}"`, bstate.status && `status ${cap(bstate.status)}`, bstate.organism && `organism ${bstate.organism}`,
            bstate.date_from && `created from ${bstate.date_from}`, bstate.date_to && `created to ${bstate.date_to}`].filter(Boolean);
          el.append(emptyState(active.length ? `No batches match: ${active.join(", ")}.` : "No batches yet.", "batches_empty_text", "bioreactor"));
          if (active.length) el.append(h("div", { class: "row", style: "justify-content:center" }, h("button", { class: "btn ghost", ...T("batches_empty_clear_btn"),
            onclick: () => { Object.assign(bstate, { status: "", organism: "", date_from: "", date_to: "", search: "", page: 1 }); views.batches(); } }, "Clear all filters")));
        }
        const box = h("div", { ...T("batches_list") });
        d.results.forEach((b, i) => box.append(h("div", { class: "card item", ...T(`batches_item_${i}_card`), onclick: () => { location.hash = "#/batches/" + b.id; } },
          h("div", { style: "color:#2A9D8F;font-weight:600", ...T(`batches_item_${i}_code_text`) }, b.batch_code), h("div", T(`batches_item_${i}_name_text`), b.name),
          h("div", { class: "row sp" }, h("span", { class: "muted", ...T(`batches_item_${i}_status_text`) }, `${b.organism} • ${b.status}`), chip(b.status, `batches_item_${i}_status_chip`)))));
        el.append(box, h("div", { class: "row sp" },
          h("button", { class: "btn ghost", disabled: bstate.page <= 1, title: bstate.page <= 1 ? "You are on the first page." : "Previous page", ...T("batches_prev_btn"), onclick: () => { bstate.page--; load(); } }, "Prev"),
          h("span", { class: "muted", ...T("batches_page_text") }, "Page " + bstate.page),
          h("button", { class: "btn ghost", disabled: !d.next, title: !d.next ? "You are on the last page." : "Next page", ...T("batches_next_btn"), onclick: () => { bstate.page++; load(); } }, "Next")));
      }, () => load(), q === true);
    }
    liveFn = () => load(true);
    load();
  };

  const NUMS = [["volume_liters", "Volume (L)", 0.1, 500000, "500", "volume"], ["target_temperature", "Target temperature (°C)", 0, 100, "30", "target_temp"],
    ["current_temperature", "Current temperature (°C)", -10, 120, "30", "current_temp"], ["target_ph", "Target pH", 0, 14, "5.5", "target_ph"], ["current_ph", "Current pH", 0, 14, "5.5", "current_ph"],
    ["dissolved_oxygen", "Dissolved oxygen (%)", 0, 100, "45", "do"], ["substrate_concentration", "Substrate (g/L)", 0, 1000, "20", "substrate"],
    ["biomass_concentration", "Biomass (g/L)", 0, 500, "1", "biomass"], ["product_yield", "Product titre (g/L), derived from samples (read-only)", 0, 500, "0", "yield"]];

  const SCI = [["s0_g_l", "Initial substrate S0 (g/L)", 0, 1000, "20", "s0"], ["x0_g_l", "Initial biomass X0 (g/L)", 0, 500, "1", "x0"]];
  // A new batch starts Planned (or is entered as finished history). Every later step is a lifecycle step on the batch page, never a free choice here.
  const mayMoveTo = (to, from) => from === null && (to === "planned" || (to === "completed" && can("batch.complete")));
  const lockedMeasure = (k) => (["current_temperature", "current_ph", "dissolved_oxygen"].includes(k) && !can("reading.add"))
    || (["substrate_concentration", "biomass_concentration"].includes(k) && !can("sample.manage"));

  /* Readings and lab samples exist only while a batch runs. Before the start the forms are shown but disabled, with the reason; after an abort they are gone. */
  const NOT_STARTED = ["planned", "prepared"];
  const notStartedStatus = (s) => NOT_STARTED.includes(String(s).toLowerCase());
  const runNote = (status, what) => (notStartedStatus(status) ? `This batch has not started yet: ${what} can only be recorded once it is Running.`
    : String(status).toLowerCase() === "aborted" ? `The batch was aborted: ${what} can no longer be added.` : null);
  const disableForm = (el, why) => { el.querySelectorAll("input,select,textarea,button").forEach((x) => { x.disabled = true; if (why) x.title = why; }); el.setAttribute("aria-disabled", "true"); el.style.opacity = "0.6"; return el; };

  views.batchForm = async (id) => {
    const err = h("div"); let b = { batch_code: "", name: "", organism: "", status: "planned", notes: "", substrate_name: "", mode: "batch" };
    let orgs = [];
    shell("batches", h("h1", T("batch_form_title_text"), id ? "Edit batch" : "New batch"), err, h("div", { id: "bf" }, spinner("batch_form_loading_indicator")));
    if (id) { try { b = await api.batch(id); } catch (x) { document.getElementById("bf").replaceChildren(errBox(x.message, "batch_form_error_banner")); return; } }
    let presetsErr = null;   // the presets are a convenience: if they cannot be loaded the form still works with a typed organism, but it says so
    for (let i = 0; i < 2 && !orgs.length; i++) {
      try { const od = await api.organisms(); orgs = od.results || od; presetsErr = null; } catch (x) { presetsErr = x; if (i === 0) await new Promise((r) => setTimeout(r, 1200)); }
    }
    const ranges = h("div", { class: "muted", ...T("batch_form_ranges_text") }, "Choose an organism to fill the default setpoints and see its ranges.");
    const setv = (k, v) => { const el = document.getElementById("bf_" + k); if (el) el.value = v; };
    const showRanges = (o) => { ranges.textContent = o ? `${o.name} ranges: temperature ${o.t_min}–${o.t_max} °C (optimum ${o.t_opt} °C); pH ${o.ph_min}–${o.ph_max} (optimum ${o.ph_opt}); ` + (o.do_alerts ? `dissolved oxygen ≥ ${o.do_min} %` : "dissolved-oxygen alerts off for this organism") + (o.product_name ? `; product: ${o.product_name}` : "") + ". Typical values, edit for your strain." : "Choose an organism to fill the default setpoints and see its ranges."; };
    const orgSel = h("select", { id: "bf_org_sel", "data-testid": "batch_form_organism_dropdown" }, h("option", { value: "" }, "Custom (type below)"), orgs.map((o) => h("option", { value: String(o.id) }, o.name)));
    const cur = orgs.find((o) => o.id === b.organism_ref) || orgs.find((o) => o.name === b.organism);
    orgSel.value = cur ? String(cur.id) : "";
    setTimeout(() => { const t = document.getElementById("bf_org"); if (t) t.addEventListener("input", () => { orgSel.value = ""; }); }, 0);
    orgSel.onchange = () => {
      const o = orgs.find((x) => String(x.id) === orgSel.value); showRanges(o); if (!o) return;
      setv("org", o.name); setv("target_temperature", o.t_opt); setv("target_ph", o.ph_opt);
      if (!id) { setv("current_temperature", o.t_opt); setv("current_ph", o.ph_opt); if (o.do_alerts) setv("dissolved_oxygen", Math.max(o.do_min + 15, 45)); }
    };
    const form = h("form", { novalidate: true, onsubmit: async (e) => {
      e.preventDefault(); err.replaceChildren();
      const body = { batch_code: val("bf_code").trim(), name: val("bf_name").trim(), organism: val("bf_org").trim(), status: val("bf_status"), notes: val("bf_notes"), substrate_name: val("bf_substrate_name").trim() || undefined, mode: val("bf_mode") };
      if (orgSel.value) body.organism_ref = Number(orgSel.value);
      if (!body.batch_code || !body.name || !body.organism) return err.replaceChildren(errBox("Batch code, name and organism are required.", "batch_form_error_banner"));
      for (const [k, label, lo, hi] of NUMS.filter((n) => n[0] !== "product_yield").concat(SCI)) {
        if (id && lockedMeasure(k)) continue;   // a measurement this account does not record: leave it untouched
        const v = num("bf_" + k);
        if (val("bf_" + k).trim() === "" || Number.isNaN(v) || v < lo || v > hi) return err.replaceChildren(errBox(`${label} must be a number between ${lo} and ${hi}.`, "batch_form_error_banner"));
        body[k] = v;
      }
      try { const r = await api.saveBatch(id, body); location.hash = "#/batches/" + r.id; } catch (x) { err.replaceChildren(errBox(x.message, "batch_form_error_banner")); }
    } },
      field("Batch code", "bf_code", b.batch_code, { t: "batch_form_code_input" }), field("Name", "bf_name", b.name, { t: "batch_form_name_input" }),
      h("div", {}, h("label", { for: "bf_org_sel" }, "Organism preset"), orgSel), presetsErr ? h("div", { class: "muted", role: "status", ...T("batch_form_presets_error_text") }, "The organism presets could not be loaded, so only a typed organism is possible. Type the organism below, or reload the page to try again.") : null, ranges,
      field("Organism (name)", "bf_org", b.organism, { t: "batch_form_organism_input" }), select("Status", "bf_status", STATUSES.filter((s) => s === b.status || mayMoveTo(s, id ? b.status : null)).map((s) => [s, cap(s)]), b.status, "batch_form_status_dropdown"),
      field("Substrate (name, e.g. glucose)", "bf_substrate_name", b.substrate_name, { t: "batch_form_substrate_name_input" }),
      select("Mode (only batch is modelled)", "bf_mode", [["batch", "Batch"], ["fed-batch", "Fed-batch (not modelled)"]], b.mode || "batch", "batch_form_mode_dropdown"),
      NUMS.filter((n) => n[0] !== "product_yield").map(([k, label, , , def, t]) => field(label, "bf_" + k, id ? b[k] : def, { num: true, t: `batch_form_${t}_input` })),
      SCI.map(([k, label, , , def, t]) => field(label, "bf_" + k, id ? b[k] : def, { num: true, t: `batch_form_${t}_input` })),
      field("Product titre (g/L), derived from samples (read-only)", "bf_product_yield", id ? b.product_yield : 0, { num: true, t: "batch_form_yield_input" }),
      field("Notes", "bf_notes", b.notes, { area: true, t: "batch_form_notes_input" }),
      h("div", { class: "row", style: "margin-top:14px" }, h("button", { class: "btn", type: "submit", ...T("batch_form_save_btn") }, "Save"),
        h("button", { class: "btn ghost", type: "button", ...T("batch_form_cancel_btn"), onclick: () => history.back() }, "Cancel")));
    document.getElementById("bf").replaceChildren(form);
    document.getElementById("bf_product_yield").readOnly = true;
    if (id) NUMS.filter((n) => lockedMeasure(n[0]) || (notStartedStatus(b.status) && n[0] !== "target_temperature" && n[0] !== "target_ph" && n[0] !== "volume_liters"))
      .forEach(([k]) => { document.getElementById("bf_" + k).readOnly = true; });
    showRanges(cur);
  };

  const KPI_ROWS = [["titre", "Titre", "g/L", 3], ["yp_s", "Yp/s", "g/g", 3], ["pct_of_theoretical", "% of theoretical yield", "%", 1], ["yx_s", "Yx/s", "g/g", 3],
    ["productivity", "Productivity", "g/L/h", 3], ["substrate_conversion_pct", "Substrate conversion", "%", 1], ["max_mu_obs", "Max observed µ", "1/h", 3], ["doubling_time_h", "Doubling time", "h", 2]];
  const SAMPLE_FIELDS = [["time_h", "Time (h)", 0, 5000, true], ["biomass_g_l", "Biomass (g DCW/L)", 0, 500], ["od600", "OD600 (AU; used to estimate biomass)", 0, 1000], ["substrate_g_l", "Substrate (g/L)", 0, 1000], ["product_g_l", "Product (g/L)", 0, 500]];
  const PHASE_LABEL = { lag: "Lag", exponential: "Exponential", deceleration: "Deceleration", stationary: "Stationary", death: "Death", unknown: "Not enough samples yet" };
  const has_ = (v) => v != null && v !== "" && String(v).toLowerCase() !== "null" && String(v) !== "undefined";
  const line = (label, v, id, unit = "") => (has_(v) ? h("p", { class: "muted", ...T(id) }, `${label}: ${v}${unit ? " " + unit : ""}`) : null);   // empty fields are hidden, never "null"
  const dash = (v, unit = "") => (v == null || v === "" ? "–" : `${v}${unit ? " " + unit : ""}`);   // never print "null"
  const f3 = (v, n = 3) => (v == null ? "–" : Number(v).toFixed(n));

  /* Samples, KPIs with units, phase and open alerts of one batch. */
  async function scienceSection(id, b, rerun) {
    const [sm, kp, al] = await Promise.all([api.samples(id), api.kpis(id), api.batchAlerts(id).catch(() => ({ results: [] }))]);
    const k = kp.kpis || {}, rows = sm.results || [], alerts = al.results || al;
    const canEdit = can("sample.manage") && !isLocked(b.status);   // completed batches are locked: reopen to change samples
    const sampleNote = can("sample.manage") ? runNote(b.status, "lab samples") : null;      // not started: the form is shown disabled; aborted: no add form
    const msg = h("div");
    const mayDelete = can("sample.delete") && !isLocked(b.status), mayReject = can("sample.reject") && String(b.status).toLowerCase() !== "released";
    const mayVerify = can("qc.verify");
    const anyActions = canEdit || mayDelete || mayVerify || mayReject;
    const badge = (r, i) => (r.qc_rejected
      ? h("span", { class: "chip", style: "--c:#FB7185", title: `${r.qc_rejected_by} · ${new Date(r.qc_rejected_at).toLocaleString()}`, ...T(`batch_detail_sample_${i}_rejected_badge`) }, "Rejected: " + (r.qc_reject_reason || ""))
      : r.qc_verified
      ? h("span", { class: "chip", style: "--c:#2A9D8F", title: `${r.qc_verified_by} · ${new Date(r.qc_verified_at).toLocaleString()}`, ...T(`batch_detail_sample_${i}_verified_badge`) }, "QC verified")
      : h("span", { class: "muted" }, "–"));
    const verify = (btn, r) => { btn.disabled = true; api.verifySample(id, r.id).then(() => rerun()).catch((x) => { btn.disabled = false; msg.replaceChildren(errBox(x.message, "batch_detail_sample_error_banner")); }); };
    const rejectDialog = (r, i) => fieldsDialog({ tag: "batch_detail_reject", title: `Reject the sample at ${f3(r.time_h, 2)} h?`, note: "A rejected sample is excluded from the live KPIs. The reason is kept with your name.",
      fields: [["reason", "Reason (required)", { text: true }]],
      onSave: async (v) => { if (v.reason.length < 3) return "Say why the sample is rejected."; await api.rejectSample(id, r.id, v.reason); flash = "Sample rejected."; rerun(); } });
    const table = rows.length
      ? h("div", { style: "overflow-x:auto" }, h("table", { class: "tbl", ...T("batch_detail_samples_table") },
        h("thead", {}, h("tr", {}, ["Time (h)", "Biomass (g/L)", "Substrate (g/L)", "Product (g/L)", "OD600 (AU)", "QC"].concat(anyActions ? ["Actions"] : []).map((c) => h("th", {}, c)))),
        h("tbody", {}, rows.map((r, i) => h("tr", { ...T(`batch_detail_sample_${i}_row`), ...(sampleFocus.times.some((t) => Math.abs(t - Number(r.time_h)) < 1e-6) ? { class: "hl", "data-focus": "1" } : {}) },
          h("td", {}, f3(r.time_h, 2)), h("td", {}, f3(r.biomass_value) + (r.biomass_estimated ? " (estimated)" : "")), h("td", {}, f3(r.substrate_g_l)), h("td", {}, f3(r.product_g_l)), h("td", {}, f3(r.od600)),
          h("td", {}, badge(r, i)),
          anyActions ? h("td", {},
            canEdit ? h("button", { class: "btn ghost", type: "button", ...T(`batch_detail_sample_${i}_edit_btn`), onclick: () => startEdit(r) }, "Edit") : null, " ",
            mayVerify && !r.qc_verified && !r.qc_rejected ? h("button", { class: "btn ghost", type: "button", ...T(`batch_detail_sample_${i}_verify_btn`), onclick: (e) => verify(e.currentTarget, r) }, "Verify") : null, " ",
            mayReject && !r.qc_rejected ? h("button", { class: "btn ghost", type: "button", ...T(`batch_detail_sample_${i}_reject_btn`), onclick: () => rejectDialog(r, i) }, "Reject") : null, " ",
            mayDelete ? h("button", { class: "btn danger", type: "button", ...T(`batch_detail_sample_${i}_delete_btn`), onclick: (e) => confirmDelete(e.currentTarget, r, i) }, "Delete") : null) : null)))))
      : emptyState("No samples yet.", "batch_detail_samples_empty_text", "samples");
    let form = null, editing = null;
    const fillForm = (r) => { SAMPLE_FIELDS.forEach(([fk]) => { const el = document.getElementById("sm_" + fk); if (el) el.value = r && r[fk] != null ? r[fk] : ""; }); };
    const startEdit = (r) => {
      editing = r.id; fillForm(r); msg.replaceChildren();
      document.querySelector('[data-testid="batch_detail_sample_form_title_text"]').textContent = `Edit sample at ${f3(r.time_h, 2)} h`;
      document.querySelector('[data-testid="batch_detail_sample_add_btn"]').textContent = "Save sample";
      document.querySelector('[data-testid="batch_detail_sample_cancel_btn"]').style.display = "";
      document.querySelector('[data-testid="batch_detail_sample_form"]').scrollIntoView?.({ block: "center" });
    };
    const stopEdit = () => {
      editing = null; fillForm(null);
      document.querySelector('[data-testid="batch_detail_sample_form_title_text"]').textContent = "Add sample";
      document.querySelector('[data-testid="batch_detail_sample_add_btn"]').textContent = "Add sample";
      document.querySelector('[data-testid="batch_detail_sample_cancel_btn"]').style.display = "none";
    };
    const confirmDelete = (btn, r, i) => {
      if (btn.dataset.sure !== "1") { btn.dataset.sure = "1"; btn.textContent = "Really delete?"; setTimeout(() => { if (btn.isConnected) { btn.dataset.sure = ""; btn.textContent = "Delete"; } }, 4000); return; }
      api.deleteSample(id, r.id).then(() => rerun()).catch((x) => msg.replaceChildren(errBox(x.message, "batch_detail_sample_error_banner")));
    };
    if (canEdit && !(sampleNote && !notStartedStatus(b.status))) {
      form = h("form", { class: "card", novalidate: true, ...T("batch_detail_sample_form"), onsubmit: async (e) => {
        e.preventDefault(); msg.replaceChildren();
        const body = {};
        for (const [fk, label, lo, hi, req] of SAMPLE_FIELDS) {
          const t = val("sm_" + fk).trim();
          if (t === "") { if (req) return msg.replaceChildren(errBox(`${label} is required.`, "batch_detail_sample_error_banner")); if (editing) body[fk] = null; continue; }
          const v = Number(t);
          if (Number.isNaN(v) || v < lo || v > hi) return msg.replaceChildren(errBox(`${label} must be a number between ${lo} and ${hi}.`, "batch_detail_sample_error_banner"));
          body[fk] = v;
        }
        if (body.biomass_g_l == null && body.od600 == null) return msg.replaceChildren(errBox("Enter biomass (g DCW/L) or OD600: either one is enough. Substrate and product are optional.", "batch_detail_sample_error_banner"));
        if (body.biomass_g_l == null && body.od600 != null) body.biomass_method = "OD600"; else if (body.biomass_g_l != null) body.biomass_method = "DCW";
        try { if (editing) await api.updateSample(id, editing, body); else await api.addSample(id, body); rerun(); } catch (x) { msg.replaceChildren(errBox(x.message, "batch_detail_sample_error_banner")); }
      } }, h("h3", { style: "margin-top:0", ...T("batch_detail_sample_form_title_text") }, "Add sample"),
      SAMPLE_FIELDS.map(([fk, label]) => field(label, "sm_" + fk, "", { num: true, t: `batch_detail_sample_${fk}_input` })),
      h("div", { class: "muted" }, "If only OD600 is given, biomass is stored as OD600 × gDCW/OD of the organism and shown as “estimated”."),
      h("div", { style: "margin-top:10px" }, h("button", { class: "btn", type: "submit", ...T("batch_detail_sample_add_btn") }, "Add sample"), " ",
        h("button", { class: "btn ghost", type: "button", style: "display:none", ...T("batch_detail_sample_cancel_btn"), onclick: stopEdit }, "Cancel edit")));
      if (sampleNote) disableForm(form, sampleNote);
    }
    return h("div", {},
      h("h2", T("batch_detail_samples_title_text"), "Samples"), table,
      can("sample.manage") && !canEdit ? h("div", { class: "muted", ...T("batch_detail_samples_locked_text") }, "Reopen the batch to change samples.") : null,
      sampleNote ? h("div", { class: "muted", style: "margin:6px 0", ...T("batch_detail_sample_not_started_text") }, sampleNote) : null, msg, form);
  }

  /* Overview: lifecycle stepper, a header card, six value tiles, yield and quality, open alerts. Same structure as the phone app. */
  const ICON = {
    temp: "M15 13V5c0-1.66-1.34-3-3-3S9 3.34 9 5v8c-1.21.91-2 2.37-2 4 0 2.76 2.24 5 5 5s5-2.24 5-5c0-1.63-.79-3.09-2-4zm-4-8c0-.55.45-1 1-1s1 .45 1 1h-1v1h1v2h-1v1h1v2h-2V5z",
    ph: "M12 2c-5.33 4.55-8 8.48-8 11.8 0 4.98 3.8 8.2 8 8.2s8-3.22 8-8.2c0-3.32-2.67-7.25-8-11.8z",
    oxygen: "M7 14a3 3 0 1 0 0-6 3 3 0 0 0 0 6zm9 3a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-4 5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
    volume: "M6 2v2h1v5.5L3.4 18.2c-.7 1.6.5 3.8 2.3 3.8h12.6c1.8 0 3-2.2 2.3-3.8L17 9.5V4h1V2H6zm3 2h6v6l.2.5H8.8L9 10V4z",
    biomass: "M12 3c-1 3-4 4-4 8 0 3 2 5 4 5s4-2 4-5c0-4-3-5-4-8zM11 17v5h2v-5z",
    product: "M3 2l2.01 18.23C5.13 21.23 5.97 22 7 22h10c1.03 0 1.87-.77 1.99-1.77L21 2H3zm9 17c-1.66 0-3-1.34-3-3 0-2 3-5.4 3-5.4s3 3.4 3 5.4c0 1.66-1.34 3-3 3zm6.33-11H5.67l-.44-4h13.53l-.43 4z",
  };
  const TONE = { ok: "#22C55E", warn: "#FBBF24", bad: "#FB7185", info: "#38BDF8", violet: "#A78BFA", amber: "#F59E0B" };
  const tile = (id, label, value, sub, color, icon) => h("div", { class: "tile", style: `--accent:${color}`, ...T(id) },
    h("div", { class: "tl" }, svgIcon(ICON[icon], 16), h("span", {}, label)), h("div", { class: "tv" }, value), h("div", { class: "ts" }, sub));
  const numOr = (v, nd, unit = "") => (v == null || v === "" || Number.isNaN(Number(v)) ? "–" : Number(v).toFixed(nd) + (unit ? " " + unit : ""));
  function overviewHeader(b, lc) {
    const col = { planned: TONE.info, prepared: TONE.info, active: TONE.ok, paused: TONE.warn, completed: TONE.violet, downstream: TONE.amber, released: TONE.ok, aborted: TONE.bad }[String(b.status).toLowerCase()] || TONE.info;
    const science = [has_(b.substrate_name) ? `Substrate: ${b.substrate_name}` : null, has_(b.s0_g_l) ? `S0 ${b.s0_g_l} g/L` : null, has_(b.x0_g_l) ? `X0 ${b.x0_g_l} g/L` : null, has_(b.mode) ? `mode: ${b.mode}` : null].filter(Boolean).join(" · ") || "No science inputs recorded";
    return h("div", { class: "bd-head", style: `--accent:${col}`, ...T("batch_detail_header_card") },
      h("div", { class: "row sp" }, h("div", { class: "bd-name", ...T("batch_detail_name_text") }, b.name || b.batch_code), h("span", { class: "chip", style: `--c:${col}`, ...T("batch_detail_status_text") }, lc ? lc.label : b.status)),
      h("div", { class: "muted", ...T("batch_detail_organism_text") }, `Organism: ${dash(b.organism)}`),
      b.phase ? h("div", { class: "muted", ...T("batch_detail_phase_text") }, `Phase: ${PHASE_LABEL[b.phase] || b.phase}`) : null,
      h("div", { class: "muted", ...T("batch_detail_science_text") }, science),
      has_(b.notes) ? h("div", { class: "muted", ...T("batch_detail_notes_text") }, b.notes) : null);
  }
  function overviewTiles(b) {
    // A planned or prepared batch has no readings yet: show its setpoints, not current values that nobody measured.
    const notStarted = ["planned", "prepared"].includes(String(b.status).toLowerCase());
    const NS = "Not started";
    const dT = Math.abs(Number(b.current_temperature) - Number(b.target_temperature)), dP = Math.abs(Number(b.current_ph) - Number(b.target_ph)), doV = Number(b.dissolved_oxygen);
    const tone = (ok, warn) => (ok ? TONE.ok : warn ? TONE.warn : TONE.bad);
    return h("div", { class: "tiles", ...T("batch_detail_tiles") },
      tile("batch_detail_temp_text", "Temperature", notStarted ? NS : numOr(b.current_temperature, 1, "°C"), `target ${numOr(b.target_temperature, 1)}`, notStarted || Number.isNaN(dT) ? TONE.info : tone(dT <= 1, dT <= 2), "temp"),
      tile("batch_detail_ph_text", "pH", notStarted ? NS : numOr(b.current_ph, 2), `target ${numOr(b.target_ph, 2)}`, notStarted || Number.isNaN(dP) ? TONE.info : tone(dP <= 0.2, dP <= 0.5), "ph"),
      tile("batch_detail_do_text", "Dissolved oxygen", notStarted ? NS : numOr(b.dissolved_oxygen, 0, "%"), notStarted ? `target ${numOr(b.setpoint_do, 0, "%")}` : "oxygen", notStarted || Number.isNaN(doV) ? TONE.info : tone(doV >= 30, doV >= 15), "oxygen"),
      tile("batch_detail_volume_text", "Volume", numOr(b.volume_liters, 0, "L"), "working volume", TONE.info, "volume"),
      tile("batch_detail_metrics_text", "Biomass", notStarted ? NS : numOr(b.biomass_concentration, 1, "g/L"), notStarted ? "after inoculation" : `substrate ${numOr(b.substrate_concentration, 1)}`, TONE.violet, "biomass"),
      tile("batch_detail_product_text", "Product", notStarted ? NS : numOr(b.product_yield, 1, "g/L"), "yield", TONE.amber, "product"));
  }
  const sampleFocus = { times: [] };   // the samples a "check data" warning points at, highlighted in Process
  function overviewYield(b, k, showSamples) {
    const kpiGrid = h("div", { class: "grid", ...T("batch_detail_kpi_panel") }, KPI_ROWS.map(([key, label, unit, nd]) =>
      kpi(`${label} (${unit})`, f3(k[key], nd) + (key === "yx_s" && k.biomass_estimated ? " est." : ""), `batch_detail_kpi_${key}_card`, "#2A9D8F")));
    return h("div", {},
      h("h2", T("batch_detail_kpi_title_text"), "Yield and quality" + (k.frozen ? " (frozen at completion)" : "")),
      k.check_data ? h("div", { class: "err", ...T("batch_detail_check_data_text") }, "Check data: " + ((k.check_data_reasons || []).join("; ") || "Yp/s exceeds the theoretical maximum, so the data are suspect."),
        (k.check_data_samples || []).length ? h("div", { style: "margin-top:6px" }, h("button", { class: "btn ghost", type: "button", ...T("batch_detail_check_data_link_btn"), onclick: () => showSamples(k.check_data_samples.map((s) => s.time_h)) },
          `Open the samples at t = ${k.check_data_samples.map((s) => s.time_h).join(" h and t = ")} h`)) : null) : null,
      kpiGrid,
      h("div", { class: "muted", ...T("batch_detail_kpi_note_text") }, `${k.samples || 0} complete sample(s)` + (k.theoretical_yps ? `; theoretical Yp/s ${k.theoretical_yps} g/g` : "; no simple theoretical yield for this organism") + (k.biomass_estimated ? "; Yx/s uses biomass estimated from OD600" : "")));
  }
  function overviewAlerts(alerts) {
    const sev = (a) => sevChip(a.severity, `batch_detail_alert_${a.id}_severity_text`);
    return h("div", {}, h("h2", T("batch_detail_alerts_title_text"), "Open alerts"), alerts.length
      ? h("div", T("batch_detail_alerts_list"), alerts.map((a) => h("div", { class: "card", style: "margin-bottom:8px", ...T(`batch_detail_alert_${a.id}_card`) },
        h("div", { class: "row sp" }, sev(a), h("span", { class: "muted", ...T(`batch_detail_alert_${a.id}_count_text`) }, `seen ${a.occurrences || 1}×`)),
        h("div", { style: "font-weight:600" }, a.title), h("div", { class: "muted" }, a.message),
        h("div", { class: "muted", ...T(`batch_detail_alert_${a.id}_lastseen_text`) }, "Last seen: " + (a.last_seen_at ? new Date(a.last_seen_at).toLocaleString() : "–") + (a.last_time_h != null ? ` (t = ${f3(a.last_time_h, 1)} h)` : "")))))
      : h("div", { class: "muted", ...T("batch_detail_alerts_empty_text") }, "No open alerts."));
  }

  /* Probe readings (temperature, pH, DO): typed in or imported from CSV by whoever runs the batch. */
  const READING_FIELDS = [["time_h", "Time (h)", 0, 5000], ["temperature_c", "Temperature (°C)", -10, 120], ["ph", "pH", 0, 14], ["do_pct", "Dissolved oxygen (%)", 0, 100]];
  async function readingsSection(id, b, rerun) {
    if (!can("reading.add") || isLocked(b.status)) return null;
    const note = runNote(b.status, "readings");
    if (note && !notStartedStatus(b.status)) return h("div", {}, h("h2", T("batch_detail_readings_title_text"), "Readings"), h("div", { class: "muted", ...T("batch_detail_reading_not_started_text") }, note));
    const data = await api.readings(id), msg = h("div");
    const fail = (x) => msg.replaceChildren(errBox(x.message || x, "batch_detail_reading_error_banner"));
    const csvIn = h("input", { type: "file", accept: ".csv,text/csv", style: "display:none", ...T("batch_detail_reading_csv_input"), onchange: async (e) => {
      const f = e.target.files[0]; if (!f) return;
      try { await api.readingsCsv(id, f); rerun(); } catch (x) { fail(x); }
    } });
    const readingsBox = h("div", {},
      h("h2", T("batch_detail_readings_title_text"), "Readings"),
      h("div", { class: "muted", ...T("batch_detail_readings_count_text") }, `${data.count} reading(s) recorded`),
      note ? h("div", { class: "muted", style: "margin:6px 0", ...T("batch_detail_reading_not_started_text") }, note) : null, msg, csvIn,
      h("form", { class: "card", novalidate: true, ...T("batch_detail_reading_form"), onsubmit: async (e) => {
        e.preventDefault(); msg.replaceChildren();
        const body = {};
        for (const [k, label, lo, hi] of READING_FIELDS) {
          const t = val("rd_" + k).trim(), v = Number(t);
          if (t === "" || Number.isNaN(v) || v < lo || v > hi) return fail(`${label} must be a number between ${lo} and ${hi}.`);
          body[k] = v;
        }
        try { await api.addReading(id, body); rerun(); } catch (x) { fail(x); }
      } }, READING_FIELDS.map(([k, label]) => field(label, "rd_" + k, "", { num: true, t: `batch_detail_reading_${k}_input` })),
      h("div", { class: "row", style: "margin-top:10px" }, h("button", { class: "btn", type: "submit", ...T("batch_detail_reading_add_btn") }, "Add reading"),
        h("button", { class: "btn ghost", type: "button", ...T("batch_detail_reading_import_btn"), onclick: () => csvIn.click() }, "Import CSV"))));
    if (note) disableForm(readingsBox.querySelector("form"), note);     // not started: shown, but nothing can be entered
    return readingsBox;
  }

  let twinPreBatch = null;
  /* ---------- batch lifecycle: Planned > Prepared > Running > Completed > Downstream > Released ----------
     The server decides what is allowed and what blocks a step (GET lifecycle/); this page only draws it. */
  const LOCKED = ["completed", "downstream", "released"];
  const isLocked = (s) => LOCKED.includes(String(s).toLowerCase());
  /* A Completed, Downstream or Released batch is a frozen record: say so, and say why nothing can be added. */
  const FROZEN_WORDS = { completed: "Completed", downstream: "in Downstream", released: "Released" };
  const frozenBanner = (b, tid) => !isLocked(b.status) ? null : h("div", { class: "card", style: "border-color:#94A3B8", ...T(tid) },
    h("b", {}, "Frozen batch record"), h("div", { class: "muted" }, `This batch is ${FROZEN_WORDS[String(b.status).toLowerCase()]}. Its readings, samples and KPIs are read-only${String(b.status).toLowerCase() === "released" ? " and final." : (can("batch.reopen") ? "; reopen the batch to change them." : "; an Admin can reopen it to change them.")}`));
  const reopenedLine = (b) => !b.reopened ? null : h("div", { class: "muted", ...T("batch_reopened_text") }, `Reopened by ${b.reopened.by} on ${fmtDate(b.reopened.at)}: ${b.reopened.reason}`);
  const gn = (v) => (v == null || v === "" ? "–" : Number.isInteger(+v) ? String(+v) : (+v).toFixed(2));
  const pn = (s) => { const n = Number(s); return s === "" || Number.isNaN(n) ? null : n; };
  let detailTab = { id: null, tab: "overview" };
  let flash = "";   // "Saved." shown once after a record was stored

  function stepper(lc) {
    const idx = lc.step_index;
    return h("div", { ...T("batch_detail_stepper_wrap") },
      h("div", { class: "stepper", role: "list", ...T("batch_detail_stepper") }, lc.steps.map((s, i) => {
        const state = i === idx ? "current step" : idx != null && i < idx ? "done" : "";
        return h("div", { class: "step" + (i === idx ? " cur" : idx != null && i < idx ? " done" : ""), role: "listitem", "aria-label": `${s.label}${state ? ", " + state : ""}`, ...T(`batch_stepper_${s.status}`) },
          h("span", { class: "dot" }, idx != null && i < idx ? svgIcon(TICK, 14) : String(i + 1)), h("span", { class: "sl" }, s.label));
      })),
      lc.side_state ? h("div", { class: "muted", ...T("batch_stepper_side_text") }, lc.side_state === "paused" ? "The run is paused." : "This batch was aborted.") : null);
  }

  /* A small form in a dialog. onSave returns a problem text (shown in the dialog, which stays open) or nothing when saved. */
  function fieldsDialog({ tag, title, note, fields, onSave }) {
    const err = h("div");
    const inputs = fields.map(([k, label, o = {}]) => field(label, `${tag}_${k}`, o.value, { num: !o.text, t: `${tag}_${k}_input` }));
    const dlg = dialog(`${tag}_dialog`, h("h2", { style: "margin-top:0" }, title), note ? h("p", { class: "muted" }, note) : null, err, ...inputs,
      h("div", { class: "row", style: "margin-top:12px" },
        h("button", { class: "btn", type: "button", ...T(`${tag}_save_btn`), onclick: async (e) => {
          err.replaceChildren();
          const v = Object.fromEntries(fields.map(([k]) => [k, document.getElementById(`${tag}_${k}`).value.trim()]));
          e.target.disabled = true;
          try {
            const problem = await onSave(v);
            if (problem) err.replaceChildren(errBox(problem, `${tag}_error_banner`)); else dlg.remove();
          } catch (x) { err.replaceChildren(errBox(x.message, `${tag}_error_banner`)); } finally { e.target.disabled = false; }
        } }, "Save"),
        h("button", { class: "btn ghost", type: "button", ...T(`${tag}_cancel_btn`), onclick: () => dlg.remove() }, "Cancel")));
    return dlg;
  }

  const recCard = (tag, title, done, lines, btn, labels = ["RECORDED", "MISSING"]) => h("div", { class: "card", style: "margin-bottom:10px", ...T(`${tag}_card`) },
    h("div", { class: "row sp" }, h("h2", { style: "margin:0" }, title), h("span", { class: "chip", style: `--c:${done ? "#22C55E" : "#FBBF24"}`, ...T(`${tag}_status_chip`) }, done ? labels[0] : labels[1])),
    ...lines.map((l) => h("p", { class: "muted", style: "margin:4px 0" }, l)), btn || null);

  /* Upstream: media lots, sterilisation (F0), seed train, probe calibration, strain. Required before the batch can start. */
  async function upstreamTab(id, b, rerun) {
    const u = await api.upstream(id), canEdit = can("upstream.record") && u.editable !== false;
    const edit = (key, label, fn) => (canEdit ? h("button", { class: "btn ghost", style: "margin-top:8px", ...T(`batch_upstream_${key}_edit_btn`), onclick: fn }, label) : null);
    const m = u.media, st = u.sterilisation, sd = u.seed_train, sr = u.strain, cal = (p) => (u.calibrations || []).find((c) => c.probe === p);
    const ph = cal("ph"), dox = cal("do");
    const upsave = async (name, body) => { await api.saveUpstream(id, name, body); flash = "Saved."; rerun(); };

    const mediaDialog = () => {
      const comps = m && m.components && m.components.length ? m.components.map((c) => ({ ...c })) : [{ name: "", quantity: "", unit: "g/L", lot_number: "" }];
      const err = h("div"), list = h("div");
      const draw = () => list.replaceChildren(...comps.map((c, i) => h("div", { class: "card", style: "margin-bottom:8px", ...T(`upstream_media_c${i}`) },
        field("Component", `um_name_${i}`, c.name, { t: `upstream_media_c${i}_name_input` }), field("Quantity", `um_qty_${i}`, c.quantity, { num: true, t: `upstream_media_c${i}_quantity_input` }),
        field("Unit", `um_unit_${i}`, c.unit || "g/L", { t: `upstream_media_c${i}_unit_input` }), field("Lot number (required)", `um_lot_${i}`, c.lot_number, { t: `upstream_media_c${i}_lot_input` }))));
      const pull = () => comps.forEach((c, i) => { c.name = val(`um_name_${i}`).trim(); c.quantity = val(`um_qty_${i}`).trim(); c.unit = val(`um_unit_${i}`).trim(); c.lot_number = val(`um_lot_${i}`).trim(); });
      draw();
      const dlg = dialog("upstream_media_dialog", h("h2", { style: "margin-top:0" }, "Media and raw-material lots"), err,
        field("Medium name", "um_medium", m ? m.medium_name : "", { t: "upstream_media_name_input" }), list,
        h("button", { class: "btn ghost", type: "button", ...T("upstream_media_add_btn"), onclick: () => { pull(); comps.push({ name: "", quantity: "", unit: "g/L", lot_number: "" }); draw(); } }, "Add a component"),
        h("div", { class: "row", style: "margin-top:12px" },
          h("button", { class: "btn", type: "button", ...T("upstream_media_save_btn"), onclick: async (e) => {
            err.replaceChildren(); pull();
            const out = [];
            for (let i = 0; i < comps.length; i++) {
              const c = comps[i], q = pn(c.quantity);
              if (!c.name && !c.quantity && !c.lot_number) continue;
              if (!c.name) return err.replaceChildren(errBox(`Component ${i + 1}: give it a name.`, "upstream_media_error_banner"));
              if (q == null || q <= 0) return err.replaceChildren(errBox(`${c.name}: the quantity must be a number above 0.`, "upstream_media_error_banner"));
              if (!c.lot_number) return err.replaceChildren(errBox(`${c.name}: every component needs a lot number.`, "upstream_media_error_banner"));
              out.push({ name: c.name, quantity: q, unit: c.unit || "g/L", lot_number: c.lot_number });
            }
            const mn = val("um_medium").trim();
            if (!mn) return err.replaceChildren(errBox("Give the medium a name.", "upstream_media_error_banner"));
            if (!out.length) return err.replaceChildren(errBox("Add at least one component with its lot number.", "upstream_media_error_banner"));
            e.target.disabled = true;
            try { await upsave("media", { medium_name: mn, components: out }); dlg.remove(); } catch (x) { err.replaceChildren(errBox(x.message, "upstream_media_error_banner")); } finally { e.target.disabled = false; }
          } }, "Save"),
          h("button", { class: "btn ghost", type: "button", ...T("upstream_media_cancel_btn"), onclick: () => dlg.remove() }, "Cancel")));
    };
    const sterDialog = () => fieldsDialog({ tag: "upstream_sterilisation", title: "Sterilisation", note: "F0 is calculated from temperature and hold time unless you enter a measured value.",
      fields: [["temperature_c", "Temperature (°C)", { value: st ? st.temperature_c : 121 }], ["hold_minutes", "Hold time (min)", { value: st ? st.hold_minutes : 20 }], ["f0_value", "Measured F0 (optional)", {}]],
      onSave: async (v) => {
        const t = pn(v.temperature_c), hm = pn(v.hold_minutes), f0 = pn(v.f0_value);
        if (t == null || hm == null) return "Temperature and hold time must be numbers.";
        await upsave("sterilisation", { temperature_c: t, hold_minutes: hm, ...(f0 != null ? { f0_value: f0 } : {}) });
      } });
    const seedDialog = () => fieldsDialog({ tag: "upstream_seed", title: "Seed train", note: "Give the parent batch code, or a seed ID when the seed does not come from a batch here.",
      fields: [["parent_code", "Parent batch code (optional)", { text: true, value: sd ? sd.parent_batch_code || "" : "" }], ["seed_id", "Seed ID (optional)", { text: true, value: sd ? sd.seed_id || "" : "" }],
        ["inoculum_volume_ml", "Inoculum volume (mL)", { value: sd ? sd.inoculum_volume_ml : "" }], ["od600", "OD600 of the seed", { value: sd ? sd.od600 : "" }], ["age_hours", "Seed age (h)", { value: sd ? sd.age_hours : "" }]],
      onSave: async (v) => {
        const vol = pn(v.inoculum_volume_ml), od = pn(v.od600), age = pn(v.age_hours);
        if (vol == null || od == null || age == null) return "Inoculum volume, OD600 and seed age must be numbers.";
        if (!v.parent_code && !v.seed_id) return "Give a parent batch code or a seed ID.";
        let parent = null;
        if (v.parent_code) {
          const r = await api.batches({ search: v.parent_code, page: 1, page_size: 20 });
          const hit = (r.results || []).find((x) => String(x.batch_code).toLowerCase() === v.parent_code.toLowerCase());
          if (!hit) return `No batch with the code ${v.parent_code} was found.`;
          parent = hit.id;
        }
        await upsave("seed-train", { parent_batch: parent, seed_id: v.seed_id, inoculum_volume_ml: vol, od600: od, age_hours: age });
      } });
    const calDialog = (probe, title, lowLabel, highLabel, cur, dl, dh, note) => fieldsDialog({ tag: `upstream_cal_${probe}`, title, note,
      fields: [["buffer_low", lowLabel, { value: cur ? cur.buffer_low : dl }], ["buffer_high", highLabel, { value: cur ? cur.buffer_high : dh }]],
      onSave: async (v) => {
        const lo = pn(v.buffer_low), hi = pn(v.buffer_high);
        if (lo == null || hi == null) return "Calibration values must be numbers.";
        await upsave("calibration", { probe, buffer_low: lo, buffer_high: hi });
      } });
    const strainDialog = () => fieldsDialog({ tag: "upstream_strain", title: "Strain reference",
      fields: [["cell_bank_id", "Cell bank ID", { text: true, value: sr ? sr.cell_bank_id : "" }], ["passage_number", "Passage number", { value: sr ? sr.passage_number : "" }]],
      onSave: async (v) => {
        const p = pn(v.passage_number);
        if (!v.cell_bank_id || p == null) return "Enter the cell bank ID and the passage number.";
        await upsave("strain", { cell_bank_id: v.cell_bank_id, passage_number: Math.trunc(p) });
      } });

    return h("div", {}, illus("checklist", "Record what went into the batch before it starts.", "upstream_illustration"),
      h("div", { class: "card", style: "margin-bottom:10px", ...T("batch_upstream_checklist") },
        h("div", { style: "font-weight:700", ...T("batch_upstream_status_text") }, u.ready ? "Everything is recorded: the batch can be started." : "The batch cannot be started yet."),
        ...(u.checklist || []).map((c) => h("div", { ...T(`batch_upstream_check_${c.key}`), "aria-label": `${c.label}: ${c.done ? "done" : "missing"}` }, h("span", { class: "cb" + (c.done ? " on" : ""), "aria-hidden": "true" }, c.done ? svgIcon(TICK, 13) : null), " " + c.label)),
        u.editable === false ? h("div", { class: "muted", ...T("batch_upstream_locked_text") }, "Locked: upstream records cannot change once the batch has started.") : null),
      recCard("batch_upstream_media", "Media and raw-material lots", !!m, m ? [`Medium: ${m.medium_name}`, ...(m.components || []).map((c) => `${c.name}: ${gn(c.quantity)} ${c.unit}, lot ${c.lot_number}`)] : [], edit("media", m ? "Change media" : "Record media", mediaDialog)),
      recCard("batch_upstream_sterilisation", "Sterilisation", !!st, st ? [`Temperature: ${gn(st.temperature_c)} °C for ${gn(st.hold_minutes)} min`, `F0: ${gn(st.f0_value)} min (${st.f0_source})`, `Operator: ${st.recorded_by_name || ""}`] : [], edit("sterilisation", st ? "Change sterilisation" : "Record sterilisation", sterDialog)),
      recCard("batch_upstream_seed_train", "Seed train", !!sd, sd ? [`Origin: ${sd.parent_batch_code ? "parent batch " + sd.parent_batch_code : "seed ID " + sd.seed_id}`, `Inoculum: ${gn(sd.inoculum_volume_ml)} mL`, `OD600: ${gn(sd.od600)}`, `Age: ${gn(sd.age_hours)} h`] : [], edit("seed_train", sd ? "Change seed train" : "Record seed train", seedDialog)),
      recCard("batch_upstream_calibration", "Probe calibration", !!ph && !!dox, [`pH probe: ${ph ? `buffers ${gn(ph.buffer_low)} / ${gn(ph.buffer_high)} on ${ph.calibrated_on}` : "not recorded"}`, `DO probe: ${dox ? `zero ${gn(dox.buffer_low)} / span ${gn(dox.buffer_high)} on ${dox.calibrated_on}` : "not recorded"}`],
        canEdit ? h("div", { class: "row", style: "margin-top:8px" },
          h("button", { class: "btn ghost", ...T("batch_upstream_calibration_ph_btn"), onclick: () => calDialog("ph", "pH probe calibration", "Low buffer", "High buffer", ph, 4.01, 7, "pH 0 to 14, low below high. Dated today.") }, ph ? "Change pH" : "Record pH"),
          h("button", { class: "btn ghost", ...T("batch_upstream_calibration_do_btn"), onclick: () => calDialog("do", "Dissolved-oxygen probe calibration", "Zero point (%)", "Span point (%)", dox, 0, 100, "Zero 0 to 20, span 50 to 150. Dated today.") }, dox ? "Change DO" : "Record DO")) : null),
      recCard("batch_upstream_strain", "Strain", !!sr, sr ? [`Cell bank ID: ${sr.cell_bank_id}`, `Passage: ${gn(sr.passage_number)}`] : [], edit("strain", sr ? "Change strain" : "Record strain", strainDialog)),
      !canEdit && !u.ready ? h("div", { class: "muted", ...T("batch_upstream_readonly_text") }, can("upstream.record") ? "Records can only be added while the batch is Planned or Prepared." : "Only the Process Operator records upstream data.") : null);
  }

  /* Downstream: harvest > separation > purification > formulation, yields calculated by the server, final product QC, release. */
  async function downstreamTab(id, b, rerun, msg) {
    const d = await api.downstream(id), status = String(b.status).toLowerCase();
    const f = d.fermentation || {}, canRec = can("downstream.record") && d.editable;
    const stepDialog = (s, i) => {
      const prev = i === 0 ? f.quantity_g : (d.steps[i - 1] || {}).output_g;
      return fieldsDialog({ tag: `downstream_${s.kind}`, title: `${s.label}: grams of product`, note: "The yield is calculated from input and output; output cannot exceed input.",
        fields: [["input_g", "Input (g)", { value: s.recorded ? s.input_g : prev == null ? "" : prev }], ["output_g", "Output (g)", { value: s.recorded ? s.output_g : "" }], ["note", "Note (optional)", { text: true }]],
        onSave: async (v) => {
          const a = pn(v.input_g), o = pn(v.output_g);
          if (a == null || o == null) return "Input and output must be numbers.";
          if (o > a) return "The output cannot be larger than the input.";
          await api.saveStep(id, s.kind, { input_g: a, output_g: o, ...(v.note ? { note: v.note } : {}) }); flash = "Saved."; rerun();
        } });
    };
    const qc = d.product_qc;
    const qcDialog = () => fieldsDialog({ tag: "downstream_product_qc", title: "Final product QC",
      fields: [["purity_pct", "Purity (%)", { value: qc ? qc.purity_pct : "" }], ["potency_value", "Potency", { value: qc ? qc.potency_value : "" }], ["potency_unit", "Potency unit", { text: true, value: qc ? qc.potency_unit : "IU/mg" }]],
      onSave: async (v) => {
        const p = pn(v.purity_pct), po = pn(v.potency_value);
        if (p == null || po == null) return "Purity and potency must be numbers.";
        if (p < 0 || p > 100) return "Purity must be between 0 and 100.";
        await api.saveProductQc(id, { purity_pct: p, potency_value: po, ...(v.potency_unit ? { potency_unit: v.potency_unit } : {}) }); flash = "Saved."; rerun();
      } });
    const bars = (d.stages || []).map((s, i) => h("div", { style: "margin:8px 0" },
      h("div", { class: "row sp" }, h("span", { style: "font-weight:600" }, s.label), h("span", { class: "muted" }, `${gn(s.quantity_g)} g · ${gn(s.pct_of_start)} %`)),
      h("div", { class: "bar", ...T(`batch_downstream_stage_${i}_bar`) }, h("i", { style: `width:${Math.max(0, Math.min(100, s.pct_of_start || 0))}%` }))));
    const cascade = h("div", { class: "card", style: "margin-bottom:10px", ...T("batch_downstream_cascade_card") }, h("h2", { style: "margin-top:0" }, "Yield cascade"),
      h("p", { class: "muted", ...T("batch_downstream_fermenter_text") }, `Fermenter: ${gn(f.titre_g_l)} g/L × ${gn(f.volume_l)} L = ${gn(f.quantity_g)} g of product`), ...bars,
      h("div", { class: "row sp", style: "margin-top:8px" }, h("span", {}, "Overall recovery"),
        h("b", { ...T("batch_downstream_overall_text") }, d.overall_recovery_pct == null ? "not available yet" : `${gn(d.overall_recovery_pct)} %`)),
      d.overall_recovery_pct == null && d.recovery_so_far_pct != null ? h("div", { class: "muted" }, `${gn(d.recovery_so_far_pct)} % of the fermenter quantity so far; the overall figure appears when all four steps are recorded.`) : null);
    const stepCards = (d.steps || []).map((s, i) => h("div", { class: "card", style: "margin-bottom:10px", ...T(`batch_downstream_${s.kind}_card`) },
      h("div", { class: "row sp" }, h("h2", { style: "margin:0" }, s.label), h("span", { class: "chip", style: `--c:${s.recorded ? "#22C55E" : "#FBBF24"}`, ...T(`batch_downstream_${s.kind}_chip`) }, s.recorded ? `${gn(s.yield_pct)} % yield` : "NOT RECORDED")),
      s.recorded ? h("p", { style: "margin:6px 0" }, `In ${gn(s.input_g)} g, out ${gn(s.output_g)} g`) : null,
      s.recorded ? h("p", { class: "muted", style: "margin:4px 0" }, `Recorded by ${s.operator || ""} · ${s.recorded_at ? new Date(s.recorded_at).toLocaleString() : ""}`) : null,
      canRec ? h("button", { class: "btn ghost", style: "margin-top:8px", ...T(`batch_downstream_${s.kind}_record_btn`), onclick: () => stepDialog(s, i) }, s.recorded ? "Change" : "Record this step") : null));
    const qcCard = h("div", { class: "card", style: "margin-bottom:10px", ...T("batch_downstream_product_qc_card") },
      h("div", { class: "row sp" }, h("h2", { style: "margin:0" }, "Final product QC"), h("span", { class: "chip", style: `--c:${qc ? "#22C55E" : "#FBBF24"}`, ...T("batch_downstream_product_qc_chip") }, qc ? "ENTERED" : "MISSING")),
      qc ? h("p", { ...T("batch_downstream_purity_text"), style: "margin:6px 0;font-weight:600" }, `Purity: ${qc.purity_pct} %`) : h("p", { class: "muted" }, "Purity and potency of the packaged product. QC enters them before release."),
      qc ? h("p", { ...T("batch_downstream_potency_text"), style: "margin:4px 0;font-weight:600" }, `Potency: ${qc.potency_value} ${qc.potency_unit}`) : null,
      can("product_qc.enter") && status === "downstream" ? h("button", { class: "btn ghost", style: "margin-top:8px", ...T("batch_downstream_product_qc_btn"), onclick: qcDialog }, qc ? "Change product QC" : "Enter product QC") : null);
    const blockers = d.release_blockers || [];
    const release = status === "released" || d.released
      ? h("div", { class: "card", ...T("batch_downstream_release_card") }, h("div", { style: "font-weight:700", ...T("batch_downstream_release_status_text") }, `Released${d.released_by ? " by " + d.released_by : ""}`))
      : status === "downstream"
        ? h("div", { class: "card", ...T("batch_downstream_release_card") },
          blockers.length ? h("div", {}, h("b", {}, "Release is blocked:"), ...blockers.map((x, i) => h("div", { class: "muted", ...T(`batch_downstream_blocker_${i}_text`) }, "• " + x))) : h("div", { class: "ok" }, "Everything needed for release is in place."),
          can("batch.release") ? h("button", { class: "btn", style: "margin-top:10px", disabled: !d.ready_to_release, ...T("batch_detail_release_btn"), onclick: async (e) => {
            e.target.disabled = true;
            try { await api.patchBatch(id, { status: "released" }); flash = "Batch released."; rerun(); } catch (x) { msg.replaceChildren(errBox(x.message, "batch_detail_error_banner")); e.target.disabled = !d.ready_to_release; }
          } }, "Release batch") : null)
        : null;
    return h("div", {}, illus("downstream", "From harvest to a released product.", "downstream_illustration"), cascade, ...stepCards, qcCard, release);
  }

  /* Report: the PDF and the traceability chain product > downstream run > batch > seed > media lots > strain. */
  async function reportTab(id, b, rerun, msg) {
    const t = await api.trace(id), status = String(b.status).toLowerCase();
    const lines = (n) => {
      const r = n; if (n.missing) return ["Not recorded"];
      if (n.type === "product") return [r.final_product_g == null ? "No packaged quantity recorded yet" : `${gn(r.final_product_g)} g packaged`, r.qc ? `Purity ${r.qc.purity_pct} %, potency ${r.qc.potency}` : "Final product QC not entered", r.released ? `Released${r.released_by ? " by " + r.released_by : ""}` : null];
      if (n.type === "downstream") return [(r.steps || []).length ? r.steps.map((s) => `${s.label} ${gn(s.yield_pct)} %`).join(" · ") : "No step recorded", r.overall_recovery_pct == null ? "Overall recovery not available until all steps are recorded" : `Overall recovery ${gn(r.overall_recovery_pct)} %`];
      if (n.type === "batch") return [`${r.batch_code} · ${r.name}`, `${r.organism} · ${r.status}`];
      if (n.type === "seed") { const gen = (r.genealogy || []).map((g) => g.batch_code); return [r.parent_batch ? `Parent batch ${r.parent_batch.batch_code}` : `Seed ID ${r.seed_id}`, `Inoculum ${gn(r.inoculum_volume_ml)} mL · OD600 ${gn(r.od600)} · ${gn(r.age_hours)} h old`, gen.length > 1 ? `Lineage: ${gen.join(" from ")}` : null]; }
      if (n.type === "media") return [r.medium, ...(r.lots || []).map((l) => `${l.component}: lot ${l.lot_number}${(l.also_used_in || []).length ? ` (also in ${l.also_used_in.join(", ")})` : ""}`)];
      if (n.type === "strain") return [`Cell bank ${r.cell_bank_id} · passage ${r.passage_number}`, (r.also_used_in || []).length ? `Also used in ${r.also_used_in.join(", ")}` : null];
      return [];
    };
    const open = (n) => {
      const ref = n.ref; if (!ref) return;
      if (ref.kind === "batch" && ref.batch_id != null && String(ref.batch_id) !== String(id)) { location.hash = `#/batches/${ref.batch_id}`; return; }
      let dlg;
      const close = h("button", { class: "btn ghost", ...T("batch_trace_close_btn"), onclick: () => dlg.remove() }, "Close");
      if (n.type === "media") dlg = dialog("batch_trace_lots_dialog", h("h2", { style: "margin-top:0" }, "Raw-material lots"), ...(n.lots || []).map((l) => h("p", {}, `${l.component}: lot ${l.lot_number}`, h("br"), h("span", { class: "muted" }, (l.also_used_in || []).length ? `Also used in ${l.also_used_in.join(", ")}` : "Not used in any other batch"))), close);
      else if (n.type === "strain") dlg = dialog("batch_trace_bank_dialog", h("h2", { style: "margin-top:0" }, `Cell bank ${n.cell_bank_id}`), h("p", { class: "muted" }, (n.also_used_in || []).length ? `Also used in ${n.also_used_in.join(", ")}` : "Not used in any other batch"), close);
    };
    const tappable = (n) => n.ref && (n.type === "media" || n.type === "strain" || (n.ref.kind === "batch" && n.ref.batch_id != null && String(n.ref.batch_id) !== String(id)));
    const nodes = [];
    (t.chain || []).forEach((n, i) => {
      if (i) nodes.push(h("div", { class: "muted flow-arrow", style: "text-align:center", "aria-hidden": "true" }, svgIcon("M20 12l-1.41-1.41L13 16.17V4h-2v12.17l-5.58-5.59L4 12l8 8 8-8z", 18)));
      nodes.push(h("div", { class: "card", style: tappable(n) ? "cursor:pointer;margin-bottom:6px" : "margin-bottom:6px", role: tappable(n) ? "button" : null, tabindex: tappable(n) ? "0" : null, ...T(`batch_trace_${n.type}_node`), onclick: () => tappable(n) && open(n) },
        h("div", { style: "font-weight:700" }, n.label), ...lines(n).filter(Boolean).map((x) => h("div", { class: "muted" }, x))));
    });
    return h("div", {},
      h("div", { class: "card", style: "margin-bottom:10px", ...T("batch_report_card") }, h("h2", { style: "margin-top:0" }, "PDF report"),
        h("p", { class: "muted", ...T("batch_report_state_text") }, status === "released" ? "Released: the report is final." : "Not released yet: the report is marked as a draft."),
        h("button", { class: "btn", ...T("batch_detail_report_btn"), onclick: async (e) => {
          const btn = e.currentTarget; btn.disabled = true; msg.replaceChildren(h("div", { class: "muted", ...T("batch_detail_report_status_text") }, "Generating report..."));
          try {
            const blob = await api.reportPdf(id), a = h("a", { href: URL.createObjectURL(blob), download: `ferovia-report-${String(b.batch_code).replace(/[^A-Za-z0-9._-]+/g, "_")}.pdf` });
            document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000);
            msg.replaceChildren(h("div", { class: "ok", ...T("batch_detail_report_status_text") }, "Report downloaded."));
          } catch (x) { msg.replaceChildren(errBox(x.message, "batch_detail_report_error_banner")); } finally { btn.disabled = false; }
        } }, "Download report (PDF)")),
      h("h2", T("batch_trace_title_text"), "Traceability"), h("div", { class: "muted" }, "From the final product back to the strain. Tap a seed, lot or cell bank to follow it."), ...nodes);
  }

  /* Analysis: ML prediction, AFIE rules, AI advice and the Kinetic Simulator for THIS batch, filled in from the batch. Advisory only. */
  async function analysisTab(id, b) {
    const ml = h("div"), afieHost = h("div"), twinHost = h("div");
    const card = h("div", { class: "card", style: "margin-bottom:10px", ...T("analysis_ml_card") }, h("h2", { style: "margin-top:0", ...T("analysis_ml_title_text") }, "ML prediction"),
      h("p", { class: "muted" }, "Predicted final titre and Yp/s from this batch's lab samples, with an anomaly check on what was measured."), ml,
      h("button", { class: "btn", ...T("analysis_ml_btn"), onclick: async (e) => {
        e.target.disabled = true; ml.replaceChildren(spinner("analysis_ml_loading_indicator"));
        try {
          const j = await api.predict(id), p = j.predictions || {}, an = j.anomaly, rng = (r) => (Array.isArray(r) && r.length === 2 ? ` (${r[0]} to ${r[1]})` : "");
          ml.replaceChildren(h("div", { style: "font-weight:700", ...T("analysis_ml_titre_text") }, `Predicted titre: ${p.titre_g_l} g/L${rng(p.titre_range_g_l)}`),
            h("div", { style: "font-weight:600", ...T("analysis_ml_yps_text") }, `Predicted Yp/s: ${p.yp_s_g_g} g/g${rng(p.yp_s_range_g_g)}`),
            an ? h("div", { style: `color:${an.is_anomaly ? "#FBBF24" : "#22C55E"};font-weight:600`, ...T("analysis_ml_anomaly_text") }, an.is_anomaly ? "Anomaly check: this batch looks unusual compared with the prediction." : "Anomaly check: nothing unusual.") : null,
            ...(j.notes || []).map((x) => h("div", { class: "muted" }, String(x))));
        } catch (x) { ml.replaceChildren(errBox(x.message, "analysis_ml_error_banner")); } finally { e.target.disabled = false; }
      } }, "Predict with ML"));
    const wrap = h("div", {}, illus("growth", "Simulate, evaluate and predict this batch.", "analysis_illustration"), card, afieHost, twinHost);
    twinPreBatch = id;
    if (can("ai.recommend")) views.afie(afieHost, b);
    if (can("simulator.run")) views.twin(twinHost, id);
    return wrap;
  }

  /* Home: what needs doing, from the permissions of this user and the batches as they are NOW. Nothing is made up. */
  function homeTasks(batches, unreadN) {
    const out = [], add = (kind, b, title, detail) => out.push({ key: `${kind}_${b.id}`, title, detail, id: b.id });
    if (can("alert.acknowledge") && unreadN > 0) out.push({ key: "alerts", title: `Acknowledge ${unreadN} new alert${unreadN === 1 ? "" : "s"}`, detail: "Open the Alerts tab.", route: "alerts" });
    for (const b of batches) {
      const s = String(b.status).toLowerCase(), c = b.batch_code;
      if (can("batch.operate")) {
        if (s === "planned") add("prepare", b, `Record upstream data and start ${c}`, "Media lots, sterilisation, seed train, calibration, strain.");
        if (s === "prepared") add("start", b, `Start ${c}`, "Prepared: ready to run.");
        if (s === "active") add("readings", b, `Enter readings for ${c}`, "Running now.");
        if (s === "paused") add("resume", b, `Resume or abort ${c}`, "The run is paused.");
      }
      if (can("downstream.record")) {
        if (s === "completed") add("downstream_start", b, `Start downstream for ${c}`, "The run is completed.");
        if (s === "downstream") add("downstream", b, `Record downstream steps for ${c}`, "Harvest, separation, purification, formulation.");
      }
      if (can("batch.complete") && (s === "active" || s === "paused")) add("complete", b, `Complete ${c} when the run is finished`, "Completing freezes the KPIs and locks the data.");
      if (can("batch.create") && s === "planned" && !can("batch.operate")) add("plan", b, `Review the plan for ${c}`, "Planned: waiting for the operator.");
      if (can("qc.verify") && ["active", "completed", "downstream"].includes(s)) add("qc", b, `Verify or reject the samples of ${c}`, s === "downstream" ? "Needed before release." : "QC sign-off of lab results.");
      if (can("product_qc.enter") && s === "downstream") add("product_qc", b, `Enter final product QC for ${c}`, "Purity and potency.");
      if (can("batch.release") && s === "downstream") add("release", b, `Release ${c}`, "When every sample is decided and product QC is in.");
    }
    // most urgent first: alerts, live runs, what blocks a release, downstream, QC, then starting and preparing (ties keep the batch order)
    const rank = (t) => ({ alerts: 0, readings: 1, resume: 1, release: 2, product: 2, downstream: 3, qc: 4, complete: 5, start: 6, prepare: 7 }[t.key.split("_")[0]] ?? 8);
    return out.map((t, i) => [t, i]).sort((x, y) => rank(x[0]) - rank(y[0]) || x[1] - y[1]).map((x) => x[0]);
  }
  const HOME_TASK_LIMIT = 5;
  const taskCard = (t, i, prefix = "home_task") => h("div", { class: "card row sp", style: "margin-bottom:6px;cursor:pointer", role: "button", tabindex: "0", ...T(`${prefix}_${i}_card`), onclick: () => { location.hash = t.route ? "#/" + t.route : `#/batches/${t.id}`; } },
    h("span", {}, h("b", {}, t.title), h("br"), h("span", { class: "muted" }, t.detail)), h("span", { class: "muted" }, "›"));
  /* The full list of tasks, most urgent first. Home shows only the first few. */
  views.tasks = () => {
    const host = h("div");
    shell("dashboard", h("h1", T("tasks_title_text"), "All tasks"), h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("tasks_back_btn"), onclick: () => { location.hash = "#/"; } }, "Back")), host);
    loadInto(host, "tasks_loading_indicator", "tasks_error_banner", async (el) => {
      const d = await api.batches({ page: 1, page_size: 100 });
      await refreshUnread();
      const list = homeTasks(d.results || [], unread);
      el.append(list.length ? h("div", {}, list.map((t, i) => taskCard(t, i, "tasks_item"))) : h("div", { class: "muted", ...T("tasks_empty_text") }, "Nothing is waiting for you right now."));
    }, () => views.tasks());
  };

  /* Process: upstream preparation, then the readings of the run, then the lab samples, one page in time order. A bar of jump buttons stays
     at the top; every section has a numbered header that says where it sits in the batch and a one-line state. */
  async function processTab(id, b, rerun) {
    const note = isLocked(b.status) ? "This batch is locked: readings can no longer be added." : "Your role may not add readings.";
    const [up, rdData, rdForm, sm, uData] = await Promise.all([upstreamTab(id, b, rerun), api.readings(id).catch(() => null), readingsSection(id, b, rerun), scienceSection(id, b, rerun), api.upstream(id).catch(() => null)]);
    const nr = rdData ? rdData.count : 0, ns = ((await api.samples(id).catch(() => ({ results: [] }))).results || []).length;
    const stages = [
      { key: "upstream", short: "Upstream", title: "Upstream preparation", when: "Before the run: media, sterilisation, seed, calibration, strain",
        state: uData ? (uData.ready ? "Checklist complete" : "Checklist incomplete") : "Not available", tone: uData ? (uData.ready ? "ok" : "warn") : "", body: [up] },
      { key: "readings", short: "Readings", title: "Readings", when: "During the run: online temperature, pH and dissolved oxygen",
        state: nr === 0 ? "No readings yet" : `${nr} reading${nr === 1 ? "" : "s"}`, tone: "",
        body: [nr === 0 ? emptyState("No readings yet.", "process_readings_empty_text", "growth") : null, rdForm || h("div", { class: "muted", ...T("batch_readings_note_text") }, note)] },
      { key: "samples", short: "Samples", title: "Samples", when: "Lab results: biomass, substrate and product, then QC",
        state: ns === 0 ? "No samples yet" : `${ns} sample${ns === 1 ? "" : "s"}`, tone: "", body: [sm] },
    ];
    const sections = stages.map((s, i) => h("section", { class: "stage", id: `process_${s.key}`, ...T(`process_${s.key}_section`) },
      h("div", { class: "stage-head", ...T(`process_${s.key}_header`) },
        h("span", { class: "stage-no" }, String(i + 1)),
        h("div", { class: "stage-title" }, h("b", {}, s.title), h("div", { class: "muted" }, s.when), h("span", { class: "chip", style: `--c:${s.tone === "ok" ? "#34D399" : s.tone === "warn" ? "#FBBF24" : "#94A3B8"}`, ...T(`process_${s.key}_state_text`) }, s.state))),
      ...s.body));
    const jump = h("div", { class: "pjump", role: "navigation", "aria-label": "Jump to a section", ...T("process_jump_bar") },
      stages.map((s, i) => h("button", { class: "btn ghost", type: "button", ...T(`process_jump_${s.key}`), onclick: () => {
        const el = document.getElementById(`process_${s.key}`); if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      } }, `${i + 1}  ${s.short}`)));
    if (sampleFocus.times.length) setTimeout(() => {      // coming from a "check data" warning: scroll to the samples it names
      const row = document.querySelector("tr[data-focus]"); if (row) row.scrollIntoView({ behavior: "smooth", block: "center" }); sampleFocus.times = [];
    }, 400);
    return h("div", {}, frozenBanner(b, "process_frozen_record_text"), jump, ...sections);
  }

  views.batchDetail = (id) => {
    const host = h("div");
    shell("batches", host);
    if (detailTab.id !== String(id)) detailTab = { id: String(id), tab: "overview" };
    const run = (q) => loadInto(host, "batch_detail_loading_indicator", "batch_detail_error_banner", async (el) => {
      const [b, lc] = await Promise.all([api.batch(id), api.lifecycle(id).catch(() => null)]);
      const msg = h("div", { class: "ok" });
      if (flash) { msg.replaceChildren(h("div", { class: "ok", ...T("batch_detail_saved_text") }, flash)); flash = ""; }
      const status = String(b.status).toLowerCase(), rerun = () => run(true);
      const del = () => {
        const dlg = h("div", { class: "dialog", ...T("batch_detail_delete_dialog") }, h("div", { class: "card" }, h("p", {}, "Delete this batch permanently?"), h("div", { class: "row" },
          h("button", { class: "btn danger", ...T("batch_detail_delete_confirm_btn"), onclick: async () => {
            try { await api.delBatch(id); dlg.remove(); location.hash = "#/batches"; } catch (x) { dlg.remove(); msg.replaceChildren(errBox(x.message, "batch_detail_error_banner")); }
          } }, "Delete"),
          h("button", { class: "btn ghost", ...T("batch_detail_delete_cancel_btn"), onclick: () => dlg.remove() }, "Cancel"))));
        document.body.append(dlg);
      };
      const setStatus = async (to) => {
        try { await api.patchBatch(id, { status: to }); run(); } catch (x) { msg.replaceChildren(errBox(x.message, "batch_detail_error_banner")); }
      };
      const confirmAbort = () => {
        const dlg = h("div", { class: "dialog", ...T("batch_detail_abort_dialog") }, h("div", { class: "card" }, h("p", {}, "Abort this batch?"), h("div", { class: "row" },
          h("button", { class: "btn danger", ...T("batch_detail_abort_confirm_btn"), onclick: async () => { dlg.remove(); await setStatus("aborted"); } }, "Abort batch"),
          h("button", { class: "btn ghost", ...T("batch_detail_abort_cancel_btn"), onclick: () => dlg.remove() }, "Cancel"))));
        document.body.append(dlg);
      };
      const confirmReopen = (to) => {
        const reason = h("input", { type: "text", maxlength: "120", placeholder: "Why is it being reopened? (required)", style: "width:100%", ...T("batch_detail_reopen_reason_input") });
        const err = h("div", { class: "err", role: "alert", ...T("batch_detail_reopen_error_text") });
        const what = to === "completed" ? "The batch goes back to Completed; the downstream work for it stops until it is started again." : "The batch returns to Running and its frozen KPIs unfreeze (they are recalculated from the live data). New readings and samples can be added again.";
        const dlg = h("div", { class: "dialog", ...T("batch_detail_reopen_dialog") }, h("div", { class: "card" }, h("p", {}, h("b", {}, `Reopen ${b.batch_code}?`)),
          h("p", { class: "muted", ...T("batch_detail_reopen_text") }, `${what} The reopening is recorded with your name, the time and the reason.`), reason, err,
          h("div", { class: "row", style: "margin-top:10px" },
            h("button", { class: "btn", ...T("batch_detail_reopen_confirm_btn"), onclick: async () => {
              const why = reason.value.trim();
              if (why.length < 3) { err.textContent = "Say why the batch is being reopened (a few words)."; reason.focus(); return; }
              try { await api.patchBatch(id, { status: to, reason: why }); dlg.remove(); run(); } catch (x) { err.textContent = x.message; }
            } }, "Reopen batch"),
            h("button", { class: "btn ghost", ...T("batch_detail_reopen_cancel_btn"), onclick: () => dlg.remove() }, "Cancel"))));
        document.body.append(dlg); reason.focus();
      };
      const nx = (to) => (lc ? lc.next.find((n) => n.to === to) : null);
      const stepBtn = (to, label, tid, cls = "btn") => { const n = nx(to); return n && n.permitted ? h("button", { class: cls, disabled: n.blocked_by.length > 0, ...T(tid), onclick: () => setStatus(to) }, label) : null; };
      const reopen = lc ? lc.next.find((n) => n.reopen && n.permitted) : null;
      const startTo = nx("active"), prepTo = nx("prepared");
      const blockedStep = [prepTo, startTo].find((n) => n && n.permitted && n.blocked_by.length);
      // Four tabs in the order the batch record is made. Nothing was removed: upstream, readings and samples are sections of Process; the
      // report and traceability are a section of Downstream (still only for roles that may generate reports).
      const present = [["overview", "Overview"], ["process", isLocked(status) ? "Process record" : "Process"],
        ...(can("simulator.run") || can("ai.recommend") ? [["analysis", "Analysis"]] : []), ["downstream", "Downstream"]];
      if (!present.some(([k]) => k === detailTab.tab)) detailTab.tab = "overview";
      const tab = detailTab.tab;

      const overview = (k, alerts) => h("div", {},
        lc ? stepper(lc) : null,
        overviewHeader(b, lc),
        frozenBanner(b, "overview_frozen_record_text"),
        reopenedLine(b),
        overviewTiles(b),
        overviewYield(b, k, (times) => { sampleFocus.times = times; detailTab.tab = "process"; run(); }),
        overviewAlerts(alerts),
        blockedStep ? h("div", { class: "card", style: "border-color:#FBBF24", ...T("batch_detail_start_blocked_card") }, h("b", {}, "This step is blocked:"), ...blockedStep.blocked_by.map((x, i) => h("div", { class: "muted", ...T(`batch_detail_blocker_${i}_text`) }, "• " + x))) : null,
        h("div", { class: "row", style: "margin-top:12px" },
          stepBtn("prepared", "Mark prepared", "batch_detail_prepare_btn"),
          startTo && startTo.permitted ? stepBtn("active", status === "paused" ? "Resume" : "Start", "batch_detail_start_btn") : null,
          status === "active" ? stepBtn("paused", "Pause", "batch_detail_pause_btn", "btn ghost") : null,
          stepBtn("completed", "Mark completed", "batch_detail_complete_btn", "btn ghost"),
          stepBtn("downstream", "Start downstream", "batch_detail_downstream_btn"),
          reopen ? h("button", { class: "btn ghost", ...T("batch_detail_reopen_btn"), onclick: () => confirmReopen(reopen.to) }, status === "downstream" ? "Back to completed" : "Reopen batch") : null,
          nx("aborted") && nx("aborted").permitted ? h("button", { class: "btn danger", ...T("batch_detail_abort_btn"), onclick: confirmAbort }, "Abort") : null,
          can("batch.edit_setpoints") && !isLocked(status) ? h("button", { class: "btn", ...T("batch_detail_edit_btn"), onclick: () => { location.hash = `#/batches/${id}/edit`; } }, "Edit") : null,
          can("batch.delete") ? h("button", { class: "btn danger", ...T("batch_detail_delete_btn"), onclick: del }, "Delete") : null));

      const build = {
        overview: async () => {
          const [kp, al] = await Promise.all([api.kpis(id), api.batchAlerts(id).catch(() => ({ results: [] }))]);
          return overview(kp.kpis || {}, al.results || al);
        },
        process: () => processTab(id, b, rerun),
        analysis: () => analysisTab(id, b),
        downstream: async () => h("div", {}, await downstreamTab(id, b, rerun, msg),
          can("report.generate") ? h("div", { ...T("batch_report_section") }, h("h2", T("batch_report_section_title_text"), "Report and traceability"), await reportTab(id, b, rerun, msg)) : null),
      };
      const panel = h("div", { ...T(`batch_tab_${tab}_panel`) });
      addAll(el, h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("batch_detail_back_btn"), onclick: () => { location.hash = "#/batches"; } }, "Back")), msg,
        h("h1", T("batch_detail_code_text"), b.batch_code), h("div", { style: "font-weight:600", ...T("batch_detail_name_text") }, b.name),
        h("div", { class: "tabs", role: "tablist", ...T("batch_detail_tabs") }, present.map(([k, label]) => h("button", { class: "tab" + (k === tab ? " on" : ""), role: "tab", "aria-selected": String(k === tab), ...T(`batch_tab_${k}`), onclick: () => { detailTab.tab = k; run(); } }, label))), panel);
      try { panel.append(await build[tab]()); } catch (x) { panel.replaceChildren(errBox(x.message, "batch_detail_error_banner")); }
    }, () => run(), q === true);
    liveFn = () => { if (![...host.querySelectorAll("form input:not([type=file]), .dialog input")].some((n) => n.value !== "") && !document.querySelector(".dialog")) run(true); };   // never wipe a half-typed form or an open dialog
    run();
  };

  function numericForm(fields, prefix) {
    const out = {};
    for (const [k, label, , lo, hi] of fields) {
      const rawv = val(prefix + k).trim(), v = Number(rawv);
      if (rawv === "" || Number.isNaN(v)) return { error: `${label} must be a number.` };
      if (v < lo || v > hi) return { error: `${label} must be between ${lo} and ${hi}.` };
      out[k] = v;
    }
    return { out };
  }
  const TWIN = [["mu_max", "µmax / µopt (1/h)", 0.45, 0.001, 5], ["ks", "Ks (g/L)", 2.5, 0.001, 200], ["y_xs", "Yxs", 0.5, 0.01, 5], ["y_px", "Ypx / alpha growth-linked product (g P/g X)", 0.35, 0, 50], ["x0", "X0 biomass (g/L)", 1, 0.001, 200],
    ["s0", "S0 substrate (g/L)", 25, 0, 500], ["p0", "P0 product (g/L)", 0, 0, 500], ["duration", "Duration (h)", 24, 0.5, 500], ["dt", "Step dt (h)", 0.5, 0.05, 4]];
  // extended-model parameters: [key, label, default, min, max, optional]. Defaults equal the backend's neutral values.
  const TWIN_ADV = [
    ["t_min", "Tmin (°C)", 5, -10, 100], ["t_opt", "Topt (°C)", 30, -10, 100], ["t_max", "Tmax (°C)", 45, -10, 120],
    ["lag_h", "Lag lambda (h, 0 = none): alpha(t) = 1 - e^(-t/lambda)", 0, 0, 200], ["kd", "Death kd (1/h)", 0, 0, 5], ["ms", "Maintenance m (g S/g X/h)", 0, 0, 5], ["beta", "b non-growth product (g P/g X/h)", 0, 0, 5],
    ["temperature", "Constant temperature (°C, blank = Topt or batch readings)", "", -10, 120, true]];
  const CORE_PARAM = { mu_max: "mu_opt", y_px: "alpha", duration: "duration_hours" };
  const MODELS = [["base", "Base: Monod"], ["extended", "Extended: lag, T, death, maintenance, Luedeking-Piret"]];
  const TWIN_EQUATIONS = [
    "Base:     µ = µmax·S/(Ks+S);  dX/dt = µX;  dS/dt = −µX/Yxs;  dP/dt = Ypx·µX",
    "Extended: alpha(t) = 1 - e^(-t/lambda);  µ = µmax(T)·S/(Ks+S)·alpha(t)",
    "          dX/dt = (µ − kd)X;  dS/dt = −µX/Yxs − mX;  dP/dt = a·µX + b·X",
    "µmax(T): Rosso cardinal temperature model (0 outside Tmin..Tmax, µopt at Topt).",
    "Batch mode only. pH and dissolved oxygen are NOT part of the model.",
    "S is clamped at 0: growth and maintenance stop, death continues. Solved with RK4. See docs/SCIENCE.md."].join("\n");
  const fmtParam = (v) => (v == null ? "" : String(v));
  const twinStr = (id) => document.getElementById(id).value.trim();

  /* Builds the simulator request. With a preset only fields the user CHANGED are sent; extended-only fields only for the extended model. */
  function twinBody(preset, base, baseModel, batchId, model) {
    const body = {}, nums = {};
    const changed = (key, now) => !base || now !== (base[key] ?? "");
    for (const [k, label, , lo, hi] of TWIN) {
      const raw = twinStr("tw_" + k), v = Number(raw);
      if (raw === "" || Number.isNaN(v)) return { error: `${label} must be a number.` };
      if (v < lo || v > hi) return { error: `${label} must be between ${lo} and ${hi}.` };
      nums[CORE_PARAM[k] || k] = v; if (changed(k, raw)) body[CORE_PARAM[k] || k] = v;
    }
    if (model === "extended") {
      for (const [k, label, , lo, hi, optional] of TWIN_ADV) {
        const raw = twinStr("twa_" + k);
        if (raw === "") {
          if (!optional) return { error: `${label} is required.` };
          if (base && changed(k, raw)) body[k] = null;   // clear a preset value
          continue;
        }
        const v = Number(raw);
        if (Number.isNaN(v)) return { error: `${label} must be a number.` };
        if (v < lo || v > hi) return { error: `${label} must be between ${lo} and ${hi}.` };
        nums[k] = v; if (changed(k, raw)) body[k] = v;
      }
      if (!(nums.t_min < nums.t_opt && nums.t_opt < nums.t_max)) return { error: "Temperature cardinals need Tmin < Topt < Tmax." };
    }
    if (nums.dt > nums.duration_hours) return { error: "Step dt must not exceed the duration." };
    if (nums.duration_hours / nums.dt > 2000) return { error: "Too many integration steps; increase dt or reduce the duration." };
    if (!base || model !== baseModel) body.model = model;
    if (preset) body.preset = preset;
    if (batchId) body.batch_id = Number(batchId);
    return { body };
  }

  // Simulated curves with measured readings overlaid as dots.
  function simChart(hours, series, measured, id) {
    const vals = series.flatMap((s) => s.values).concat(measured.flatMap((m) => m.values)).filter((v) => v != null);
    if (!vals.length || hours.length < 2) return h("div", { class: "card muted", ...T(id) }, "No data");
    const svg = h("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", ...T(id) });
    const lo = Math.min(0, ...vals); let hi = Math.max(...vals); hi += (hi - lo > 1e-9 ? hi - lo : 1) * 0.06;
    axes(svg, lo, hi);
    const x0 = hours[0], x1 = hours[hours.length - 1];
    const px = (x) => PL + ((W - PL - PR) * (x - x0)) / (x1 - x0), py = (y) => PT + (H - PT - PB) * (1 - (y - lo) / (hi - lo));
    [0, 0.5, 1].forEach((f) => { const xv = x0 + (x1 - x0) * f; svg.append(h("text", { x: px(xv), y: H - PB + 16, "text-anchor": "middle", fill: "#94A3B8", "font-size": 10 }, xv.toFixed(0) + " h")); });
    series.forEach((s) => {
      let d = ""; s.values.forEach((v, i) => { if (v != null) d += (d ? "L" : "M") + px(hours[i]).toFixed(1) + "," + py(v).toFixed(1); });
      svg.append(h("path", { d, fill: "none", stroke: s.color, "stroke-width": 2.5, "stroke-linejoin": "round", ...(s.dash ? { "stroke-dasharray": "7 5" } : {}) }));
    });
    measured.forEach((m) => m.times.forEach((t, i) => {
      if (m.values[i] != null && t >= x0 && t <= x1) svg.append(h("circle", { cx: px(t).toFixed(1), cy: py(m.values[i]).toFixed(1), r: 4.5, fill: m.color, stroke: "#fff", "stroke-width": 1.5, class: "measured" }));
    }));
    return svg;
  }

  const WHATIF = [["s0", "S0 (g/L)", 0.25, 3], ["x0", "X0 (g/L)", 0.25, 4], ["temperature", "Temperature (°C, extended model)", -10, 10, true], ["mu_opt", "µmax (1/h)", 0.25, 2], ["ks", "Ks (g/L)", 0.25, 4], ["y_xs", "Yxs (g/g)", 0.5, 1.5]];
  const sgn = (v, nd = 3) => (v == null ? "–" : (v >= 0 ? "+" : "") + Number(v).toFixed(nd));

  /* What-if: sliders around the baseline of the last run; dashed = what-if, solid = baseline. */
  function whatIfBlock(r, body) {
    const ext = r.parameters.model === "extended", out = h("div"), vals = {}, changed = {};
    const rows = [];
    WHATIF.forEach(([k, label, lo, hi, extOnly]) => {
      const base = r.parameters[k] != null ? Number(r.parameters[k]) : (k === "temperature" ? Number(r.parameters.t_opt) : null);
      if (base == null || (extOnly && !ext)) return;
      const [a, b] = k === "temperature" ? [base + lo, base + hi] : [base * lo, base * hi];
      const txt = h("div", { class: "muted", ...T(`twin_whatif_${k}_value_text`) }, `${label}: ${base.toFixed(3)} (baseline ${base.toFixed(3)})`);
      const inp = h("input", { type: "range", min: a, max: b, step: (b - a) / 200, value: base, style: "width:100%", ...T(`twin_whatif_${k}_slider`) });
      inp.oninput = () => { const v = Number(inp.value); txt.textContent = `${label}: ${v.toFixed(3)} (baseline ${base.toFixed(3)})`; if (Math.abs(v - base) > 1e-9) changed[k] = v; else delete changed[k]; };
      rows.push(txt, inp);
    });
    return h("div", {}, h("h2", T("twin_whatif_title_text"), "What-if simulator"),
      h("div", { class: "muted", ...T("twin_whatif_note_text") }, "Move a slider and run: dashed = what-if, solid = baseline. Model predictions with unfitted parameters, not forecasts. pH and DO are not in the model."),
      ...rows, h("div", { style: "margin-top:8px" }, h("button", { class: "btn", ...T("twin_whatif_run_btn"), onclick: async (e) => {
        out.replaceChildren();
        if (!Object.keys(changed).length) return out.append(errBox("Move at least one slider.", "twin_whatif_error_banner"));
        e.target.disabled = true;
        try {
          const w = await api.whatIf({ ...body, whatif: changed }), d = w.delta;
          out.replaceChildren(
            simChart(w.baseline.time_hours, [{ color: PALETTE[0], values: w.baseline.biomass_X }, { color: PALETTE[2], values: w.baseline.product_P }, { color: PALETTE[0], dash: true, values: w.whatif.biomass_X }, { color: PALETTE[2], dash: true, values: w.whatif.product_P }], [], "twin_whatif_chart"),
            h("div", { ...T("twin_whatif_delta_text") }, `Change vs baseline: final titre ${sgn(d.titre_g_l)} g/L (${sgn(d.titre_pct, 2)} %) · productivity ${sgn(d.productivity_g_l_h)} g/L·h · time to 95 % substrate use ${sgn(d.time_to_95pct_substrate_h)} h`));
        } catch (x) { out.replaceChildren(errBox(x.message, "twin_whatif_error_banner")); } finally { e.target.disabled = false; }
      } }, "Run what-if")), out);
  }

  views.twin = (embed, pre) => {
    const place = (r, ...c) => (embed ? embed.append(...c.flat().filter((k) => k != null && k !== false)) : shell(r, ...c));
    if (embed) twinPreBatch = pre;
    const res = h("div"), err = h("div");
    let presets = [], base = null, baseModel = null, preset = "";
    const presetSel = h("select", { id: "tw_preset", "data-testid": "twin_preset_dropdown" }, h("option", { value: "" }, "Custom (base Monod)"));
    const presetDesc = h("div", { class: "muted", ...T("twin_preset_description_text") });
    const batchSel = h("select", { id: "tw_batch", "data-testid": "twin_batch_dropdown" }, h("option", { value: "" }, "None (use parameters)"));
    const batchNote = h("div", { class: "muted", ...T("twin_batch_note_text") });
    const useMsg = h("div", { class: "muted", ...T("twin_use_batch_text") });
    async function useBatch() {
      useMsg.replaceChildren();
      if (!batchSel.value) return useMsg.replaceChildren(errBox("Choose a measured batch first.", "twin_use_batch_error_banner"));
      try {
        const b = await api.batch(batchSel.value); let o = null;
        try { const od = await api.organisms(); o = (od.results || od).find((x) => x.id === b.organism_ref) || null; } catch (e) { /* organism defaults are optional */ }
        applyPreset("");
        if (b.s0_g_l != null) setVal("tw_s0", b.s0_g_l); if (b.x0_g_l != null) setVal("tw_x0", b.x0_g_l);
        const note = [`S0 ${dash(b.s0_g_l, "g/L")}, X0 ${dash(b.x0_g_l, "g/L")}, T ${dash(b.target_temperature, "°C")}`];
        if (o) {
          setVal("tw_mu_max", o.mu_max); setVal("tw_ks", o.ks); setVal("tw_y_xs", o.yxs); setVal("tw_y_px", o.ypx);
          [["t_min", o.t_min], ["t_opt", o.t_opt], ["t_max", o.t_max], ["lag_h", o.lag_lambda], ["kd", o.kd], ["ms", o.m], ["beta", o.b]].forEach(([k, v]) => setVal("twa_" + k, v));
          note.push(`${o.name} typical kinetics (not fitted)`);
        }
        if (b.target_temperature != null) setVal("twa_temperature", b.target_temperature); modelSel.value = "extended"; syncModel();
        const sm = await api.samples(b.id), last = (sm.results || []).reduce((m, r) => Math.max(m, r.time_h), 0);
        if (last > 0) { setVal("tw_duration", Math.min(500, Math.max(0.5, Math.ceil(last)))); note.push(`duration ${Math.ceil(last)} h to cover ${sm.count} sample(s)`); }
        useMsg.textContent = "Loaded from batch: " + note.join("; ") + ". Samples are overlaid as dots after you run the simulation (extended model).";
      } catch (x) { useMsg.replaceChildren(errBox(x.message, "twin_use_batch_error_banner")); }
    }
    const modelSel = h("select", { id: "tw_model", "data-testid": "twin_model_dropdown" }, MODELS.map(([v, t]) => h("option", { value: v }, t)));
    const setVal = (id, v) => { document.getElementById(id).value = v; };
    function applyPreset(key) {
      preset = key; const pr = presets.find((x) => x.key === key);
      presetDesc.textContent = pr ? pr.description + " Literature-style values, not fitted." : "";
      if (!pr) { base = null; baseModel = null; TWIN.forEach(([k, , d]) => setVal("tw_" + k, d)); TWIN_ADV.forEach(([k, , d]) => setVal("twa_" + k, d)); modelSel.value = "base"; syncModel(); return; }
      base = {};
      TWIN.forEach(([k, , d]) => { const v = pr.params[CORE_PARAM[k] || k]; base[k] = v == null ? String(d) : fmtParam(v); setVal("tw_" + k, base[k]); });
      TWIN_ADV.forEach(([k, , d]) => { base[k] = k in pr.params ? fmtParam(pr.params[k]) : String(d === "" ? "" : d); setVal("twa_" + k, base[k]); });
      baseModel = pr.params.model || "base"; modelSel.value = baseModel; syncModel();
    }
    presetSel.onchange = () => applyPreset(presetSel.value);
    batchSel.onchange = () => { batchNote.textContent = batchSel.value ? "Initial conditions and temperature follow the batch's recorded readings (extended model); recorded samples are overlaid on the curves. pH and DO are not used." : ""; };
    const extBox = h("div", { style: "display:none" }, TWIN_ADV.map(([k, label, def]) => field(label, "twa_" + k, def, { num: true, t: `twin_adv_${k}_input` })));
    const syncModel = () => { extBox.style.display = modelSel.value === "extended" ? "" : "none"; };
    modelSel.onchange = syncModel;
    const advBox = h("div", { style: "display:none", ...T("twin_advanced_section") }, h("div", {}, h("label", { for: "tw_model" }, "Model"), modelSel), extBox);
    const advBtn = h("button", { class: "btn ghost", ...T("twin_advanced_toggle_btn"), onclick: () => { const open = advBox.style.display === "none"; advBox.style.display = open ? "" : "none"; advBtn.textContent = open ? "Hide model options" : "Model options (base / extended)"; } }, "Model options (base / extended)");
    const eqBox = h("pre", { class: "muted", style: "display:none;white-space:pre-wrap", ...T("twin_equations_text") }, TWIN_EQUATIONS);
    const eqBtn = h("button", { class: "btn ghost", ...T("twin_equations_toggle_btn"), onclick: () => { const open = eqBox.style.display === "none"; eqBox.style.display = open ? "" : "none"; eqBtn.textContent = open ? "Hide model equations" : "Show model equations"; } }, "Show model equations");

    place("twin", h("h1", T("twin_title_text"), "Kinetic Simulator"), h("div", { class: "muted", ...T("twin_subtitle_text") }, "Batch-mode Monod kinetics, RK4 solver. Parameters are not fitted to data."),
      
      h("div", { class: "card", style: "margin-top:10px" },
        h("div", {}, h("label", { for: "tw_preset" }, "Preset"), presetSel), presetDesc,
        h("div", {}, h("label", { for: "tw_batch" }, "Measured batch"), batchSel), batchNote,
        h("div", { style: "margin-top:6px" }, h("button", { class: "btn ghost", type: "button", ...T("twin_use_batch_btn"), onclick: useBatch }, "Use this batch")), useMsg,
        TWIN.map(([k, label, def]) => field(label, "tw_" + k, def, { num: true, t: `twin_${k}_input` })),
        h("div", { style: "margin-top:8px" }, advBtn), advBox, h("div", { style: "margin-top:8px" }, eqBtn), eqBox,
        h("div", { style: "margin-top:12px" }, h("button", { class: "btn", ...T("twin_run_btn"), onclick: async (e) => {
          err.replaceChildren();
          const p = twinBody(preset, base, baseModel, batchSel.value, modelSel.value); if (p.error) return err.replaceChildren(errBox(p.error, "twin_error_banner"));
          e.target.disabled = true; res.replaceChildren(spinner("twin_loading_indicator"));
          try {
            const r = await api.simulateV2(p.body), sm = r.summary, m = r.measured, f = (v, n = 3) => (v == null ? "–" : Number(v).toFixed(n));
            res.replaceChildren(h("div", { class: "grid" },
              kpi("Final biomass X", sm.final_X.toFixed(3), "twin_final_x_card", "#2A9D8F"), kpi("Final substrate S", sm.final_S.toFixed(3), "twin_final_s_card", "#FBBF24"),
              kpi("Final product P", sm.final_P.toFixed(3), "twin_final_p_card", "#A78BFA"), kpi("Peak growth rate µ", sm.peak_growth_rate.toFixed(4), "twin_peak_mu_card", "#FB7185"),
              kpi("Productivity (g/L·h)", f(sm.productivity), "twin_productivity_card", "#38BDF8"), kpi("Yp/s (g/g)", f(sm.yp_s), "twin_yps_card", "#22C55E")),
              h("h2", T("twin_chart_title_text"), "X (biomass), S (substrate), P (product) vs time"),
              simChart(r.time_hours, [{ color: PALETTE[0], values: r.biomass_X }, { color: PALETTE[1], values: r.substrate_S }, { color: PALETTE[2], values: r.product_P }],
                m ? [{ color: PALETTE[0], times: m.time_hours, values: m.biomass_X }, { color: PALETTE[1], times: m.time_hours, values: m.substrate_S }, { color: PALETTE[2], times: m.time_hours, values: m.product_P }] : [], "twin_chart"),
              legend([[PALETTE[0], "X biomass"], [PALETTE[1], "S substrate"], [PALETTE[2], "P product"]]),
              h("div", { class: "muted", ...T("twin_legend_text") }, `Lines: simulation over ${sm.points} points (g/L)` + (m ? ". Dots = recorded samples." : "")),
              r.fit ? h("div", { ...T("twin_fit_text") }, `Model vs measured (RMSE, g/L, ${r.fit.n_points} readings): X ${f(r.fit.rmse_X)} · S ${f(r.fit.rmse_S)} · P ${f(r.fit.rmse_P)}`) : "",
              h("h2", T("twin_mu_title_text"), "Specific growth rate µ (1/h)"),
              simChart(r.time_hours, [{ color: PALETTE[3], values: r.mu }], [], "twin_mu_chart"),
              h("div", { class: "muted", ...T("twin_mu_legend_text") }, `µ in 1/h (coral). Inputs: ${{ readings: "measured readings", batch_fields: "batch fields" }[r.inputs_source] || "parameters"}`),
              whatIfBlock(r, p.body));
          } catch (x) { res.replaceChildren(errBox(x.message, "twin_error_banner")); } finally { e.target.disabled = false; }
        } }, "Run simulation"))), err, res);

    // lists (non-blocking: the form works without them)
    api.twinPresets().then((d) => { presets = d.presets; presets.forEach((pr) => presetSel.append(h("option", { value: pr.key }, pr.label))); })
      .catch((e) => presetDesc.replaceChildren(errBox("Presets unavailable: " + e.message, "twin_presets_error_text")));
    api.batches({ page: 1, page_size: 100 }).then((d) => { d.results.forEach((b) => batchSel.append(h("option", { value: String(b.id) }, `${b.batch_code} – ${b.name}`)));
      if (twinPreBatch) { batchSel.value = String(twinPreBatch); twinPreBatch = null; if (batchSel.value) useBatch(); } }).catch(() => null);
  };

  const AFIE = [["current_temp", "Current temperature (°C)", 30, -10, 120], ["target_temp", "Target temperature (°C)", 30, 0, 100], ["current_ph", "Current pH", 5.5, 0, 14],
    ["target_ph", "Target pH", 5.5, 0, 14], ["do", "Dissolved oxygen (%)", 45, 0, 100], ["elapsed", "Elapsed hours", 0, 0, 1000]];
  views.afie = (embed, bt) => {
    const res = h("div"), ai = h("div");
    const place = (r, ...c) => (embed ? embed.append(...c.flat().filter((k) => k != null && k !== false)) : shell(r, ...c));
    if (embed && bt) {   // fill from this batch: its setpoints, latest measured values, organism and elapsed time
      setTimeout(async () => {
        const set = (id, v) => { const el = document.getElementById(id); if (el && v != null && v !== "") el.value = v; };
        set("af_current_temp", bt.current_temperature); set("af_target_temp", bt.target_temperature); set("af_current_ph", bt.current_ph); set("af_target_ph", bt.target_ph);
        set("af_do", bt.dissolved_oxygen); set("af_org", bt.organism);
        try { const rd = await api.readings(bt.id), rows = rd.results || rd; set("af_elapsed", rows.reduce((m, r) => Math.max(m, r.time_h || 0), 0) || ""); } catch (e) { /* elapsed stays at its default */ }
      }, 0);
    }
    place("afie", h("h1", T("afie_title_text"), "AFIE & AI"), h("div", { class: "muted", ...T("afie_subtitle_text") }, "Deviation rules and yield recommendations"),
      
      h("div", { class: "card", style: "margin-top:10px" }, AFIE.map(([k, label, def]) => field(label, "af_" + k, def, { num: true, t: `afie_${k}_input` })),
        h("div", { style: "margin-top:12px" }, h("button", { class: "btn", ...T("afie_evaluate_btn"), onclick: async (e) => {
          const p = numericForm(AFIE, "af_"); if (p.error) return res.replaceChildren(errBox(p.error, "afie_error_banner"));
          e.target.disabled = true; res.replaceChildren(spinner("afie_loading_indicator"));
          try {
            const o = p.out, r = await api.afie({ current_temperature: o.current_temp, target_temperature: o.target_temp, current_ph: o.current_ph, target_ph: o.target_ph, dissolved_oxygen: o.do, elapsed_hours: o.elapsed });
            res.replaceChildren(h("h2", T("afie_overall_text"), `Overall: ${r.overall_status} (${r.findings_count} findings)`),
              ...r.findings.map((f, i) => h("div", { class: "card", style: "margin-bottom:8px", ...T(`afie_finding_${i}_card`) }, sevChip(f.severity, `afie_finding_${i}_severity_text`),
                h("div", T(`afie_finding_${i}_title_text`), f.title), h("div", { class: "muted" }, f.recommendation))));
          } catch (x) { res.replaceChildren(errBox(x.message, "afie_error_banner")); } finally { e.target.disabled = false; }
        } }, "Evaluate"))),
      res, h("h2", T("afie_ai_title_text"), "AI yield recommendation"),
      h("div", { class: "card" }, field("Organism", "af_org", "Saccharomyces cerevisiae", { t: "afie_organism_input" }), h("div", { style: "margin-top:12px" },
        h("button", { class: "btn", ...T("afie_ai_btn"), onclick: async (e) => {
          const p = numericForm(AFIE, "af_"); if (p.error) return ai.replaceChildren(errBox(p.error, "afie_ai_error_banner"));
          e.target.disabled = true; ai.replaceChildren(spinner("afie_ai_loading_indicator"));
          try {
            const o = p.out, a = await api.ai({ organism: val("af_org").trim() || "Saccharomyces cerevisiae", current_temperature: o.current_temp, target_temperature: o.target_temp, current_ph: o.current_ph, target_ph: o.target_ph, dissolved_oxygen: o.do, substrate_concentration: 20, biomass_concentration: 2.5 });
            ai.replaceChildren(h("div", { style: "color:#2A9D8F", ...T("afie_ai_source_text") }, "Source: " + a.source), h("div", T("afie_ai_summary_text"), `Risk: ${a.risk_level} • ` + (a.predicted_yield_gain_pct == null ? "Predicted gain: not estimated (rule-based mode has no yield model)" : `Model-estimated gain: ${a.predicted_yield_gain_pct}%`)),
              h("p", { class: "muted" }, a.summary), ...a.recommendations.map((r, i) => h("div", { class: "muted", ...T(`afie_ai_rec_${i}_text`) }, "• " + r)));
          } catch (x) { ai.replaceChildren(errBox(x.message, "afie_ai_error_banner")); } finally { e.target.disabled = false; }
        } }, "Get AI recommendation"))), ai);
  };

  const aState = { sev: "" };
  views.alerts = () => {
    const host = h("div");
    shell("alerts", h("h1", T("alerts_title_text"), "Alerts"), select("Severity", "al_sev", [["", "All"], ["critical", "Critical"], ["warning", "Warning"], ["info", "Info"]], aState.sev, "alerts_severity_dropdown"), host);
    const sel = document.getElementById("al_sev");
    sel.onchange = () => { aState.sev = sel.value; run(); };
    const run = (q) => loadInto(host, "alerts_loading_indicator", "alerts_error_banner", async (el) => {
      const d = await api.alerts(aState.sev); await refreshUnread(); updateBadge();
      if (!d.results.length) return el.append(emptyState("All clear. No alerts right now.", "alerts_empty_text", "alert"));
      const box = h("div", T("alerts_list"));
      d.results.forEach((a, i) => box.append(h("div", { class: "card", style: "margin-bottom:8px", ...T(`alerts_item_${i}_card`) },
        h("div", { class: "row sp" }, sevChip(a.severity, `alerts_item_${i}_severity_text`), h("span", { class: "muted", ...T(`alerts_item_${i}_state_text`) }, a.is_read ? "Read" : "Unread")),
        h("div", { style: "font-weight:600", ...T(`alerts_item_${i}_title_text`) }, a.title), h("div", { class: "muted" }, a.message), h("div", { class: "muted" }, a.recommendation),
        !a.is_read && can("alert.acknowledge") ? h("button", { class: "btn ghost", style: "margin-top:8px", ...T(`alerts_item_${i}_mark_read_btn`), onclick: async () => {
          try { await api.markRead(a.id); run(); } catch (x) { host.prepend(errBox(x.message, "alerts_error_banner")); }
        } }, "Mark read") : null)));
      el.append(box);
    }, () => run(), q === true);
    liveFn = () => run(true);
    run();
  };

  /* ---- Profile extras: gradient header (with the employee ID), stat cards, certificates, signature, activity ---- */
  const initialsOf = (n) => (n || "?").split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map((x) => x[0].toUpperCase()).join("") || "?";
  const dayOf = (v) => (v ? new Date(v + (String(v).length === 10 ? "T00:00:00" : "")).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "");
  function qrBox(text, id) {
    const box = h("div", { class: "qr-box", role: "img", "aria-label": `QR code of ${text}`, ...T(id) });
    try { const q = qrcode(0, "M"); q.addData(String(text)); q.make(); box.innerHTML = q.createSvgTag({ scalable: true, margin: 2 }); }
    catch (e) { box.textContent = "QR unavailable"; }
    return box;
  }
  function certState(c) {
    if (c.state === "expired") return ["bad", `EXPIRED ${dayOf(c.valid_until)}`];
    if (c.state === "expiring") return ["warn", `Expires in ${c.days_left} day${c.days_left === 1 ? "" : "s"}`];
    if (c.state === "no_expiry") return ["ok", "No expiry"];
    return ["ok", `Valid until ${dayOf(c.valid_until)}`];
  }
  function signaturePad(saved, onChange) {
    const W = 480, H = 180;
    const canvas = h("canvas", { width: W, height: H, class: "sig-canvas", "aria-label": "Draw your signature here", ...T("profile_signature_canvas") });
    const ctx = canvas.getContext("2d");
    ctx.lineWidth = 3; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = "#0f172a";
    let drawing = false, inked = false;
    const hint = h("div", { class: "sig-hint", ...T("profile_signature_hint_text") }, "Draw your signature here"), wrap = h("div", { class: "sig-wrap" }, canvas, hint);
    const pos = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) * (W / r.width), (e.clientY - r.top) * (H / r.height)]; };
    canvas.addEventListener("pointerdown", (e) => { drawing = true; inked = true; wrap.classList.add("inked"); canvas.setPointerCapture(e.pointerId); const [x, y] = pos(e); ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + 0.1, y + 0.1); ctx.stroke();
      canvas.dispatchEvent(new Event("input", { bubbles: true })); });   // tells the page's live refresh not to redraw while signing
    canvas.addEventListener("pointermove", (e) => { if (!drawing) return; const [x, y] = pos(e); ctx.lineTo(x, y); ctx.stroke(); });
    const stop = () => { drawing = false; };
    canvas.addEventListener("pointerup", stop); canvas.addEventListener("pointercancel", stop);
    const status = h("div", { class: "muted", role: "status", ...T("profile_signature_status_text") });
    const say = (t, cls) => { status.className = cls || "muted"; status.textContent = t; };
    return h("div", {},
      saved ? h("div", { class: "sig-saved" }, h("img", { src: saved, alt: "Your saved signature", ...T("profile_signature_img") }), h("span", { class: "muted" }, "Saved signature")) : h("div", { class: "muted", ...T("profile_signature_empty_text") }, "No signature saved yet. Draw it below; it appears next to the samples you QC-verify and in PDF reports."),
      wrap,
      h("div", { class: "row", style: "margin-top:8px" },
        h("button", { class: "btn ghost", type: "button", ...T("profile_signature_clear_btn"), onclick: () => { ctx.clearRect(0, 0, W, H); inked = false; wrap.classList.remove("inked"); say(""); } }, "Clear"),
        h("button", { class: "btn", type: "button", ...T("profile_signature_save_btn"), onclick: async () => {
          if (!inked) return say("Draw your signature first.", "bad-text");
          try { await api.saveSignature(canvas.toDataURL("image/png")); pxCache.at = 0; say("Signature saved.", "ok"); onChange(); } catch (x) { say(x.message, "bad-text"); }
        } }, "Save signature"),
        saved ? h("button", { class: "btn ghost", type: "button", ...T("profile_signature_delete_btn"), onclick: async () => { try { await api.deleteSignature(); pxCache.at = 0; onChange(); } catch (x) { say(x.message, "bad-text"); } } }, "Remove") : null),
      status);
  }
  const pxCache = { at: 0, data: null };
  async function loadProfileExtras() {
    if (pxCache.data && Date.now() - pxCache.at < 30000) return pxCache.data;
    const [certs, sig, act, stats] = await Promise.allSettled([api.certifications(), api.signature(), api.activity(8), api.stats()]);
    const ok = (r) => (r.status === "fulfilled" ? r.value : null);
    pxCache.data = { certs: ok(certs), sig: ok(sig), act: ok(act), stats: ok(stats) }; pxCache.at = Date.now();
    return pxCache.data;
  }
  const section = (title, id, ...kids) => h("section", { class: "psec" }, h("h2", T(id), title), ...kids);
  function profileHero(u) {
    const name = u.full_name || u.email;
    return h("div", { class: "pro-head", ...T("profile_header_card") },
      h("div", { class: "avatar", "aria-hidden": "true", ...T("profile_avatar_text") }, initialsOf(name)),
      h("div", { class: "pro-id" },
        h("div", { class: "pro-name", ...T("profile_name_text") }, name),
        h("div", { class: "pro-meta", ...T("profile_email_text") }, u.email),
        h("div", { class: "pro-meta", ...T("profile_employee_id_text") }, u.employee_id ? `Employee ID ${u.employee_id}` : "No employee ID yet"),
        h("div", { class: "row", style: "gap:6px;margin-top:6px;flex-wrap:wrap", ...T("profile_role_text") }, roleBadge(u, "profile_role_badge"),
          has_(u.department) ? h("span", { class: "chip", style: "--c:#38BDF8", ...T("profile_department_text") }, u.department) : null)));
  }
  function fillExtras(host, u) {
    const render = (px) => {
      const st = px.stats, parts = [];
      // a counter this account can never produce shows a dash, not a 0 that looks like a measurement
      const STAT_NEEDS = { batches: "batch.create", samples: "sample.manage", verified: "qc.verify", alerts: "alert.acknowledge", reports: "report.generate" };
      parts.push(st ? h("div", { class: "stats", ...T("profile_stats_row") }, [["Batches", st.batches, "batches"], ["Samples", st.samples, "samples"], ["QC verified", st.samples_verified, "verified"], ["Alerts handled", st.alerts_handled, "alerts"], ["Reports", st.reports, "reports"]]
        .map(([l, v, k]) => h("div", { class: "stat" }, h("div", { class: "stat-v", ...T(`profile_stat_${k}_text`) }, can(STAT_NEEDS[k]) && v != null ? String(v) : "–"), h("div", { class: "stat-l" }, l)))) : null);
      const certs = (px.certs && px.certs.results) || [];
      const warn = certs.filter((c) => c.state === "expired" || c.state === "expiring").length;
      parts.push(section("Training and certifications", "profile_certs_title_text",
        warn ? h("div", { class: "warn-box", role: "alert", ...T("profile_certs_warning_text") }, `${warn} certificate${warn === 1 ? " needs" : "s need"} attention (expired or expiring within 30 days).`) : null,
        certs.length ? h("div", { class: "certs", ...T("profile_certs_list") }, certs.map((c, i) => { const [cls, txt] = certState(c);
          return h("div", { class: `cert ${cls}`, ...T(`profile_cert_${i}_card`) }, h("div", {}, h("div", { class: "cert-name", ...T(`profile_cert_${i}_name_text`) }, c.name),
            h("div", { class: "muted", style: "font-size:12px" }, [c.kind === "training" ? "Training" : "Certification", c.issuer, c.issued_on ? `issued ${dayOf(c.issued_on)}` : ""].filter(Boolean).join(" · "))),
            h("span", { class: `status ${cls}`, ...T(`profile_cert_${i}_status_text`) }, txt)); }))
          : h("div", { class: "empty-state", ...T("profile_certs_empty_text") }, px.certs ? "No training or certifications recorded yet. An Admin adds them." : "Certificates could not be loaded.")));
      parts.push(section("Digital signature", "profile_signature_title_text", signaturePad(px.sig && px.sig.has_signature ? px.sig.image : null, () => { pxCache.at = 0; loadProfileExtras().then(render); })));
      const acts = (px.act && px.act.results) || [];
      parts.push(section("Recent activity", "profile_activity_title_text", acts.length ? h("ul", { class: "acts", ...T("profile_activity_list") }, acts.map((a, i) =>
        h("li", { ...T(`profile_activity_${i}_text`) }, h("span", {}, a.text), h("span", { class: "muted" }, new Date(a.at).toLocaleString())))) : h("div", { class: "empty-state", ...T("profile_activity_empty_text") }, px.act ? "No activity yet. What you create, verify or acknowledge shows up here." : "Activity could not be loaded.")));
      host.replaceChildren(...parts.filter(Boolean));
    };
    host.replaceChildren(h("div", { class: "skel" }));   // skeleton until the four requests are in
    loadProfileExtras().then(render).catch(() => { host.replaceChildren(h("div", { class: "empty-state" }, "Profile extras could not be loaded.")); });
  }

  views.profile = () => {
    const host = h("div");
    let flash = null;   // message that survives the re-render after a save
    shell("profile", h("h1", T("profile_title_text"), "Settings"), h("h2", { style: "margin-top:4px", ...T("settings_my_account_title_text") }, "My account"), host);
    const run = (q) => loadInto(host, "profile_loading_indicator", "profile_error_banner", async (el) => {
      const u = await api.profile(), msg = h("div");
      if (flash) { msg.append(flash); flash = null; }
      rememberUser(u);
      const row = (label, value, id) => h("div", { class: "row sp", style: "margin:4px 0" }, h("span", { class: "muted" }, label), h("span", { ...T(id) }, value || "–"));
      const extras = h("div", { class: "extras", ...T("profile_extras") });
      el.append(profileHero(u), extras, h("div", { class: "card", ...T("profile_summary_card") },
        h("div", { class: "muted", ...T("profile_status_text") }, u.is_active ? "Active" : "Inactive"),
        row("Joined", fmtDate(u.date_joined), "profile_joined_text"), row("Last login", fmtDate(u.last_login), "profile_last_login_text"),
        row("Phone", u.phone, "profile_phone_text")),
        h("div", { class: "row", style: "margin-top:12px" }, h("button", { class: "btn ghost", ...T("profile_edit_toggle_btn"), onclick: () => { const f = document.getElementById("pf_form"); f.style.display = f.style.display === "none" ? "" : "none"; } }, "Edit profile"),
          h("button", { class: "btn ghost", ...T("profile_password_toggle_btn"), onclick: () => { const f = document.getElementById("pw_form"); f.style.display = f.style.display === "none" ? "" : "none"; } }, "Change password")),
        h("div", { class: "card", id: "pf_form", style: "display:none", ...T("profile_edit_form") }, h("h2", { style: "margin-top:0" }, "Edit profile"), field("Full name", "pf_name", u.full_name, { t: "profile_fullname_input" }),
          field("Phone", "pf_phone", u.phone, { t: "profile_phone_input", auto: "tel" }), field("Designation (set by an Admin)", "pf_designation", u.designation, { t: "profile_designation_input" }),
          field("Department", "pf_department", u.department, { t: "profile_department_input" }), field("Organization", "pf_org", u.organization, { t: "profile_org_input" }),
          field("Bio", "pf_bio", u.bio, { area: true, t: "profile_bio_input" }),
          h("div", { style: "margin-top:10px" }, h("button", { class: "btn", ...T("profile_save_btn"), onclick: async () => {
            try { const r = await api.saveProfile({ full_name: val("pf_name").trim(), organization: val("pf_org").trim(), bio: val("pf_bio"), phone: val("pf_phone").trim(), department: val("pf_department").trim() }); store.set(store.access, null, Object.assign({}, store.user, { full_name: r.full_name })); flash = h("div", { class: "ok", ...T("profile_saved_text") }, "Profile saved."); dirty = false; run(true); }
            catch (x) { msg.replaceChildren(errBox(x.message, "profile_error_banner")); }
          } }, "Save"))),
        h("div", { class: "card", id: "pw_form", style: "display:none", ...T("profile_password_form") }, h("h2", { style: "margin-top:0" }, "Change password"),
          field("Current password", "pw_old", "", { type: "password", auto: "current-password", t: "profile_old_password_input" }),
          field("New password", "pw_new", "", { type: "password", auto: "new-password", t: "profile_new_password_input" }),
          field("Confirm new password", "pw_conf", "", { type: "password", auto: "new-password", t: "profile_confirm_password_input" }),
          h("div", { style: "margin-top:10px" }, h("button", { class: "btn ghost", ...T("profile_change_password_btn"), onclick: async () => {
            try { await api.changePassword({ old_password: val("pw_old"), new_password: val("pw_new"), new_password_confirm: val("pw_conf") }); msg.replaceChildren(h("div", { class: "ok" }, "Password changed.")); ["pw_old", "pw_new", "pw_conf"].forEach((i) => { document.getElementById(i).value = ""; }); }
            catch (x) { msg.replaceChildren(errBox(x.message, "profile_error_banner")); }
          } }, "Change password"))));
      fillExtras(extras, u);
      const pfd = el.querySelector('[data-testid="profile_designation_input"]'); if (pfd) pfd.disabled = true;
      el.append(h("div", { style: "margin-top:16px" }, h("button", { class: "btn danger", ...T("profile_logout_btn"), onclick: async () => { await api.logout(); store.clear(); unread = 0; location.hash = "#/login"; } }, "Log out")));
      if (can("user.manage")) {
        const [us, ds] = await Promise.all([api.users(), api.designations()]);
        const card = h("div", { class: "card", style: "margin-top:12px", ...T("profile_admin_users_card") }, h("h2", { style: "margin-top:0", ...T("settings_users_title_text") }, "Users and employees"),
          h("div", { class: "row" },
            h("button", { class: "btn", ...T("profile_add_employee_btn"), onclick: () => addEmployee(ds, () => run(true)) }, "Add employee"),
            null));
        const save = async (uid, body, done) => {
          try { await api.saveUser(uid, body); if (done) { flash = h("div", { class: "ok", ...T("profile_saved_text") }, done); run(true); } } catch (e) { msg.replaceChildren(errBox(e.message, "profile_error_banner")); }
        };
        us.results.forEach((x, idx) => {
          const pick = h("select", { "aria-label": "Designation", ...T(`profile_user_${idx}_designation_dropdown`) },
            [["", "No designation"], ...ds.map((d) => [String(d.id), d.name])].map(([v, tx]) => h("option", { value: v }, tx)));
          pick.value = x.designation_id ? String(x.designation_id) : "";
          pick.addEventListener("change", () => save(x.id, { designation_id: pick.value ? Number(pick.value) : null }, "Designation saved."));
          card.append(h("div", { class: "card", style: "margin:8px 0", ...T(`profile_user_${idx}_card`) },
            h("div", { class: "row sp" }, h("span", { style: "font-weight:600", ...T(`profile_user_${idx}_name_text`) }, x.full_name || x.email), roleBadge(x, `profile_user_${idx}_role_badge`)),
            h("div", { class: "muted" }, x.email), h("div", { class: "muted", ...T(`profile_user_${idx}_details_text`) }, `${designationOf(x)} · ${x.department || "–"} · ${x.phone || "–"}`),
            h("div", { class: "muted", ...T(`profile_user_${idx}_login_text`) }, `Joined ${fmtDate(x.date_joined)} · last login ${fmtDate(x.last_login)} · ${x.is_active ? "active" : "inactive"}`),
            x.role === "admin" ? null : pick,
            h("div", { class: "row", style: "margin-top:6px" }, h("input", { id: `eid_${idx}`, value: x.employee_id || "", placeholder: "Employee ID", "aria-label": "Employee ID", style: "max-width:140px", ...T(`profile_user_${idx}_employee_id_input`) }),
              h("button", { class: "btn ghost", ...T(`profile_user_${idx}_employee_id_save_btn`), onclick: async () => {
                try { await api.saveUser(x.id, { employee_id: val(`eid_${idx}`).trim() }); msg.replaceChildren(h("div", { class: "ok" }, "Employee ID saved.")); } catch (e) { msg.replaceChildren(errBox(e.message, "profile_error_banner")); }
              } }, "Save ID"),
              (store.user || {}).role !== "admin" ? null : h("button", { class: "btn ghost", "aria-label": "Switch account type", ...T(`profile_user_${idx}_role_btn`), onclick: () => save(x.id, { role: x.role === "admin" ? "employee" : "admin" }, "Account type saved.") },
                x.role === "admin" ? "Make Employee" : "Make Admin")),
            // your own account, and Admin accounts for non-Admins, cannot be deactivated or reset here
            x.id === (store.user || {}).id || (x.role === "admin" && (store.user || {}).role !== "admin") ? null : h("div", { class: "row", style: "margin-top:6px" },
              h("button", { class: x.is_active ? "btn danger" : "btn ghost", ...T(`profile_user_${idx}_active_btn`), onclick: () => (x.is_active
                ? confirmThen(`Deactivate ${x.email}? They are signed out and cannot log in.`, () => save(x.id, { is_active: false }, "Account deactivated."))
                : save(x.id, { is_active: true }, "Account reactivated.")) }, x.is_active ? "Deactivate" : "Reactivate"),
              h("button", { class: "btn ghost", ...T(`profile_user_${idx}_reset_password_btn`), onclick: () => confirmThen(`Reset the password of ${x.email}? They are signed out everywhere.`, async () => {
                try { showTemporaryPassword(await api.resetPassword(x.id), () => run(true)); } catch (e) { msg.replaceChildren(errBox(e.message, "profile_error_banner")); }
              }) }, "Reset password"))));
        });
        el.append(card);
      }
      if (can("user.manage")) el.append(h("h2", { style: "margin-top:22px", ...T("settings_roles_title_text") }, "Roles and permissions"),
        h("button", { class: "btn ghost", ...T("profile_roles_btn"), onclick: () => { location.hash = "#/roles"; } }, "Open roles and permissions"));
      if (mayOrganisms()) el.append(h("h2", { style: "margin-top:22px", ...T("settings_organisms_title_text") }, "Organism presets"),
        h("button", { class: "btn ghost", ...T("profile_organisms_btn"), onclick: () => { location.hash = "#/organisms"; } }, "Edit organism presets"));
      // the same organism records, shown as the two things people look for: the limits that raise alerts, and the defaults used for samples
      if (mayOrganisms()) el.append(h("h2", { style: "margin-top:22px", ...T("settings_thresholds_title_text") }, "Alert thresholds"),
        h("button", { class: "btn ghost", ...T("profile_thresholds_btn"), onclick: () => { location.hash = "#/organisms/thresholds"; } }, "Edit alert thresholds"));
      if (can("organism.manage")) el.append(h("h2", { style: "margin-top:22px", ...T("settings_sample_defaults_title_text") }, "Sample defaults"),
        h("button", { class: "btn ghost", ...T("profile_sample_defaults_btn"), onclick: () => { location.hash = "#/organisms/defaults"; } }, "Edit sample defaults"));
      el.append(h("h2", { style: "margin-top:22px", ...T("settings_about_title_text") }, "About"),
        h("div", { class: "muted", ...T("settings_about_text") }, "Ferovia web app. Batches follow the lifecycle Planned, Prepared, Running, Completed, Downstream, Released."));
    }, () => run(), q === true);
    let dirty = false;
    host.addEventListener("input", () => { dirty = true; });
    liveFn = () => { if (!dirty) run(true); };
    run();
  };

  const mayOrganisms = () => can("organism.manage") || can("alert.thresholds");
  const hasSettings = () => can("user.manage") || mayOrganisms();
  /* Settings (the gear on Profile): accounts, roles and organism presets. */
  views.settings = () => { location.hash = "#/profile"; };   // Users and employees now live in Settings (the Settings tab)

  const ORG_FIELDS = [["t_min", "Tmin (°C)"], ["t_opt", "Topt (°C)"], ["t_max", "Tmax (°C)"], ["ph_min", "pH min"], ["ph_opt", "pH opt"], ["ph_max", "pH max"], ["do_min", "DO min (%)"],
    ["mu_max", "µmax (1/h)"], ["ks", "Ks (g/L)"], ["yxs", "Yxs (g/g)"], ["ypx", "Ypx (g/g)"], ["kd", "kd (1/h)"], ["m", "m (g/g/h)"], ["a", "a (g/g)"], ["b", "b (g/g/h)"], ["lag_lambda", "Lag time (h)"], ["gdcw_per_od", "gDCW per OD600 (g/L)"]];
  const ORG_MODES = {
    presets: ["Organism presets", "Typical textbook values used as defaults and alert limits. Edit them for your strain.", null],
    thresholds: ["Alert thresholds", "An alert is raised when a reading leaves these limits for the organism of the batch.", ["t_min", "t_max", "ph_min", "ph_max", "do_min"]],
    defaults: ["Sample defaults", "Used when a lab sample has only an OD600: biomass is estimated as OD600 times this factor and shown as estimated.", ["gdcw_per_od"]],
  };
  views.organisms = (mode) => {
    const [orgTitle, orgNote, orgOnly] = ORG_MODES[mode] || ORG_MODES.presets;
    const host = h("div"), msg = h("div");
    shell("profile", h("h1", T("organisms_title_text"), orgTitle), h("div", { class: "muted", ...T("organisms_note_text") }, orgNote),
      h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("organisms_back_btn"), onclick: () => { location.hash = "#/profile"; } }, "Back")), msg, host);
    loadInto(host, "organisms_loading_indicator", "organisms_error_banner", async (el) => {
      const d = await api.organisms();
      const limits = ["t_min", "t_max", "ph_min", "ph_max", "do_min"];
      const shown = orgOnly ? ORG_FIELDS.filter(([k]) => orgOnly.includes(k)) : ORG_FIELDS;
      const editable = shown.filter(([k]) => can("organism.manage") || limits.includes(k));
      (d.results || d).forEach((o, i) => el.append(h("div", { class: "card", style: "margin-bottom:10px", ...T(`organisms_item_${i}_card`) }, h("h3", { style: "margin-top:0" }, o.name),
        shown.map(([k, label]) => field(label, `og_${i}_${k}`, o[k], { num: true, t: `organisms_item_${i}_${k}_input` })),
        h("button", { class: "btn", style: "margin-top:8px", ...T(`organisms_item_${i}_save_btn`), onclick: async () => {
          const body = {};
          for (const [k, label] of editable) { const v = Number(val(`og_${i}_${k}`)); if (val(`og_${i}_${k}`).trim() === "" || Number.isNaN(v)) return msg.replaceChildren(errBox(`${label} must be a number.`, "organisms_error_banner")); body[k] = v; }
          try { await api.saveOrganism(o.id, body); msg.replaceChildren(h("div", { class: "ok", ...T("organisms_saved_text") }, `${o.name} saved.`)); } catch (x) { msg.replaceChildren(errBox(x.message, "organisms_error_banner")); }
        } }, "Save"))));
      if (!can("organism.manage")) el.querySelectorAll("input").forEach((n) => { n.readOnly = !limits.some((k) => n.id.endsWith("_" + k)); });
    }, () => views.organisms());
  };

  /* Admin Settings -> Roles & permissions: permissions (rows) x designations (columns). Only an Admin can change them. */
  views.roles = () => {
    const host = h("div"), msg = h("div");
    const editable = (store.user || {}).role === "admin";
    const say = (e) => msg.replaceChildren(e instanceof Error ? errBox(e.message, "roles_error_banner") : h("div", { class: "ok", ...T("roles_saved_text") }, e));
    shell("profile", h("h1", T("roles_title_text"), "Roles & permissions"),
      h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("roles_back_btn"), onclick: () => { location.hash = "#/profile"; } }, "Back")),
      h("div", { class: "muted" }, "An Employee can do what their designation is ticked for. Admin accounts can always do everything."), msg, host);
    const run = () => loadInto(host, "roles_loading_indicator", "roles_error_banner", async (el) => {
      const [pl, ds] = await Promise.all([api.permissionList(), api.designations()]);
      const boxes = {};
      const head = h("tr", {}, h("th", {}, "Permission"), ds.map((d) => h("th", {},
        h("input", { id: `rn_${d.id}`, value: d.name, "aria-label": "Designation name", style: "min-width:130px", disabled: !editable, ...T(`roles_${d.id}_name_input`) }),
        editable ? h("button", { class: "btn ghost", ...T(`roles_${d.id}_rename_btn`), onclick: async () => {
          try { await api.saveDesignation(d.id, { name: val(`rn_${d.id}`).trim() }); say("Designation renamed."); run(); } catch (e) { say(e); }
        } }, "Rename") : null)));
      const body = pl.results.map((p) => h("tr", {}, h("td", {}, h("div", {}, p.label), h("div", { class: "muted", style: "font-size:11px" }, p.code)), ds.map((d) => {
        const box = h("input", { type: "checkbox", "aria-label": `${d.name}: ${p.label}`, disabled: !editable, ...T(`roles_${d.id}_${p.code}_checkbox`) });
        box.checked = d.permissions.includes(p.code); (boxes[d.id] = boxes[d.id] || []).push([p.code, box]);
        return h("td", { style: "text-align:center" }, box);
      })));
      const foot = h("tr", {}, h("td", {}, ""), ds.map((d) => h("td", {}, editable ? h("button", { class: "btn", ...T(`roles_${d.id}_save_btn`), onclick: async () => {
        try { await api.saveDesignation(d.id, { permissions: boxes[d.id].filter(([, b]) => b.checked).map(([c]) => c) }); say(`${d.name} saved.`); } catch (e) { say(e); }
      } }, "Save") : null)));
      el.append(h("div", { style: "overflow-x:auto" }, h("table", { class: "tbl", ...T("roles_table") }, h("thead", {}, head), h("tbody", {}, body, foot))));
      if (editable) el.append(h("div", { class: "card", style: "margin-top:12px" }, field("New designation name", "roles_new", "", { t: "roles_new_name_input" }),
        h("button", { class: "btn", style: "margin-top:8px", ...T("roles_add_btn"), onclick: async () => {
          const name = val("roles_new").trim(); if (!name) return say(new Error("Enter a name."));
          try { await api.addDesignation({ name, permissions: ["batch.view"] }); say("Designation added."); run(); } catch (e) { say(e); }
        } }, "Add designation")));
    }, () => run());
    run();
  };

  // ---------- router ----------
  function route() {
    liveFn = null;
    const hash = location.hash.replace(/^#\/?/, "") || "dashboard", parts = hash.split("/");
    document.querySelectorAll(".dialog").forEach((d) => d.remove());
    if (parts[0] === "login") return views.login();
    if (!store.access) { location.hash = "#/login"; return undefined; }
    if ((store.user || {}).must_change_password) return parts[0] === "set-password" ? views.setPassword() : (location.hash = "#/set-password");
    if (parts[0] === "set-password") return (location.hash = "#/dashboard");
    if (unread === 0) refreshUnread().then(updateBadge);
    if (!store.user || !store.user.permissions) { api.profile().then((u) => { rememberUser(u); route(); }).catch(() => { store.clear(); location.hash = "#/login"; }); return undefined; }   // session from before permissions
    if ((parts[0] === "afie" && !can("ai.recommend")) || (parts[0] === "twin" && !can("simulator.run"))) { location.hash = "#/dashboard"; return undefined; }
    if (parts[0] === "roles") return can("user.manage") ? views.roles() : (location.hash = "#/profile");
    if (parts[0] === "organisms") return mayOrganisms() && (parts[1] !== "defaults" || can("organism.manage")) ? views.organisms(parts[1]) : (location.hash = "#/profile");
    if (parts[0] === "batches") {
      if (parts[1] === "new") return can("batch.create") ? views.batchForm(null) : (location.hash = "#/batches");
      if (parts[1] && parts[2] === "edit") return can("batch.edit_setpoints") ? views.batchForm(parts[1]) : (location.hash = "#/batches");
      if (parts[1]) return views.batchDetail(parts[1]);
      return views.batches();
    }
    return (views[parts[0]] || views.dashboard)();
  }
  // ---------- live sync: poll every 5 s, refetch on focus ----------
  let lastToken = null, noSyncEndpoint = 0;
  async function poll(force) {
    if (!store.access || (store.user || {}).must_change_password || document.visibilityState === "hidden") return;
    let changed = !!force;
    try {
      const res = await fetch(API + "api/sync/", { headers: { Authorization: "Bearer " + store.access } });
      if (res.ok) {
        const d = await res.json(); sync.online = true; sync.at = Date.now();
        if (lastToken !== null && d.token !== lastToken) changed = true;
        lastToken = d.token;
      } else if (res.status === 401) { await raw("api/auth/profile/").catch(() => null); }
      else if (res.status === 404) { sync.online = true; sync.at = Date.now(); if (++noSyncEndpoint % 3 === 0) changed = true; }   // older backend without /api/sync/: refetch every 15 s
      else sync.online = false;
    } catch (e) { sync.online = false; }
    if (changed) { try { rememberUser(await api.profile()); } catch (e) { /* offline or signed out */ } }
    if (changed && liveFn) { liveFn(); refreshUnread().then(updateBadge); }
  }
  setInterval(() => poll(false), 5000);
  setInterval(renderSync, 1000);
  window.addEventListener("focus", () => poll(true));
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") poll(true); });

  window.addEventListener("hashchange", route);
  route();
})();
