"use strict";
/* Ferovia web client: vanilla JS, no build step. All DOM is created with textContent (no innerHTML on data -> no XSS). */
(function () {
  const qs = new URLSearchParams(location.search);
  if (qs.get("api")) localStorage.setItem("ferovia_api", qs.get("api"));
  const API = (localStorage.getItem("ferovia_api") || window.FEROVIA_CONFIG.API_BASE_URL).replace(/\/?$/, "/");
  const STATUSES = ["planned", "active", "paused", "completed", "aborted"];
  const COLORS = { planned: "#38BDF8", active: "#2DD4BF", paused: "#FBBF24", completed: "#A78BFA", aborted: "#FB7185" };
  const PALETTE = ["#2DD4BF", "#FBBF24", "#A78BFA", "#FB7185"];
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
    const m = document.querySelector('meta[name="theme-color"]'); if (m) m.setAttribute("content", t === "light" ? "#F1F5F9" : "#060D26");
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
  const roleBadge = (u, id) => h("span", { class: "chip", style: `--c:${(u || {}).role === "admin" ? "#A78BFA" : (u || {}).designation ? "#2DD4BF" : "#38BDF8"}`, ...T(id) }, designationOf(u).toUpperCase());
  /* Keep the stored account (and so the buttons) in step with what an Admin changed. */
  const rememberUser = (u) => { if (u && !(store.user && store.user.id !== u.id)) store.set(store.access, null, Object.assign({}, store.user, { full_name: u.full_name, role: u.role, designation: u.designation, permissions: u.permissions, must_change_password: u.must_change_password })); };
  const fmtDate = (v) => (v ? new Date(v).toLocaleString() : "Never");

  function errMsg(data, status) {
    if (data && typeof data === "object") {
      if (data.detail) return String(data.detail);
      const parts = Object.entries(data).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(" ") : v}`);
      if (parts.length) return parts.join(" | ");
    }
    if (status === 429) return "Too many requests. Please wait a moment.";
    return `Request failed (${status}).`;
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
    catch (e) { sync.online = false; throw new Error("Cannot reach the server. The free Render instance may be waking up (30-60 s) - retry shortly."); }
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
      try { res = await get(); } catch (e) { throw new Error("Cannot reach the server. The free Render instance may be waking up (30-60 s) - retry shortly."); }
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
  const banner = (img, id) => h("img", { src: "img/" + img, class: "banner", alt: "", ...T(id) });
  const photo = (img, caption, id) => h("div", { class: "photo", ...T(id) }, h("img", { src: "img/" + img, alt: "", loading: "lazy" }), h("span", {}, caption));
  const wordmark = () => h("div", { class: "wordmark", ...T("app_wordmark") }, h("img", { src: "img/ic_logo.svg", alt: "", height: 30 }), h("span", {}, "Ferovia"));
  const syncChip = () => h("span", { class: "sync", ...T("sync_status_text") }, h("i"), h("b", {}, "Syncing..."));
  const themeButton = () => {
    const btn = h("button", { class: "theme-btn", type: "button", ...T("theme_toggle_btn"), onclick: () => {
      const next = theme() === "light" ? "dark" : "light"; localStorage.setItem(THEME_KEY, next); applyTheme(next);
      btn.textContent = next === "light" ? "☾" : "☀"; btn.setAttribute("aria-label", next === "light" ? "Switch to dark theme" : "Switch to light theme"); btn.title = btn.getAttribute("aria-label");
    } }, theme() === "light" ? "☾" : "☀");
    btn.setAttribute("aria-label", theme() === "light" ? "Switch to dark theme" : "Switch to light theme"); btn.title = btn.getAttribute("aria-label");
    return btn;
  };
  const topbar = () => h("div", { class: "topbar" }, wordmark(), h("div", { class: "topbar-right" }, themeButton(), syncChip()));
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
  function emptyState(text, id) {
    return h("div", { class: "empty" },
      h("svg", { viewBox: "0 0 160 120", width: 150, height: 110, "aria-hidden": "true" },
        h("circle", { cx: 80, cy: 60, r: 48, fill: "#16224D" }),
        h("path", { d: "M70,28H90V50L106,86Q109,96 99,96H61Q51,96 54,86L70,50Z", fill: "none", stroke: "#38508F", "stroke-width": 3, "stroke-linejoin": "round" }),
        h("circle", { cx: 78, cy: 70, r: 3, fill: "#A78BFA" }), h("circle", { cx: 88, cy: 64, r: 2, fill: "#2DD4BF" }), h("circle", { cx: 84, cy: 56, r: 2.4, fill: "#FBBF24" })),
      h("div", { class: "muted", ...T(id) }, text));
  }
  function logo(size) {
    return h("svg", { viewBox: "0 0 60 70", width: size, height: (size * 70) / 60, role: "img", "aria-label": "Ferovia logo" },
      h("g", { transform: "translate(-24 -12)" },
        h("path", { d: "M47,30H61V46L74,72Q77,80 69,80H39Q31,80 34,72L47,46Z", fill: "#1A2A5E", "fill-opacity": 0.55 }),
        h("path", { d: "M39.6,62H68.4L74,72Q77,80 69,80H39Q31,80 34,72Z", fill: "#2DD4BF" }),
        h("path", { d: "M47,30H61V46L74,72Q77,80 69,80H39Q31,80 34,72L47,46Z", fill: "none", stroke: "#5EEAD4", "stroke-width": 2.4, "stroke-linejoin": "round" }),
        h("path", { d: "M54,29C53,21 59,14 69,14C70,23 63,29 54,29Z", fill: "#86EFAC" }),
        h("circle", { cx: 50, cy: 71, r: 3.2, fill: "#FBBF24" }), h("circle", { cx: 61, cy: 75, r: 2.7, fill: "#FB7185" }), h("circle", { cx: 58.5, cy: 67, r: 2.2, fill: "#fff" })));
  }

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
    const tabs = [["dashboard", "Dashboard", "nav_dashboard_tab"], ["batches", "Batches", "nav_batches_tab"], ["twin", "Simulator", "nav_digital_twin_tab"],
      ["afie", "AFIE & AI", "nav_afie_tab"], ["alerts", "Alerts", "nav_alerts_tab"], ["profile", "Profile", "nav_profile_tab"]];
    const nav = h("nav", { class: "nav", "aria-label": "Main" }, tabs.filter(([r]) => !((r === "afie" && !can("ai.recommend")) || (r === "twin" && !can("simulator.run")))).map(([r, label, id]) =>
      h("button", { class: r === active ? "active" : "", "aria-label": label, ...T(id), onclick: () => { location.hash = "#/" + r; } }, svgIcon(ICONS[r]), h("span", { class: "lbl" }, label),
        r === "alerts" && unread > 0 ? h("span", { class: "badge", ...T("nav_alerts_badge_text") }, unread > 99 ? "99+" : unread) : null)));
    root.replaceChildren(nav, h("main", { class: "shell" }, topbar(), viewOnly() ? h("div", { class: "readonly", ...T("readonly_banner_text") }, "View-only access: you can view data but not change anything. An Admin assigns your designation.") : null, ...content));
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
    root.replaceChildren(h("div", { class: "auth" }, h("div", { class: "hero" }, h("img", { class: "hero-bg", src: "img/ill_login_header.svg", alt: "" }), logo(70)),
      h("h1", T("login_title_text"), "Ferovia"), h("div", { class: "muted", ...T("login_subtitle_text") }, "FermentIQ Bioprocess Monitor"),
      h("div", { class: "card", style: "margin-top:16px" }, h("h2", {}, "Sign In"), err,
        h("form", { onsubmit: go, novalidate: true },
          field("Email", "login_email", "", { type: "email", auto: "username", t: "login_email_input" }),
          field("Password", "login_password", "", { type: "password", auto: "current-password", t: "login_password_input" }),
          h("div", { style: "margin-top:16px" }, h("button", { class: "btn", style: "width:100%", type: "submit", ...T("login_submit_btn") }, "Sign In")),
          h("p", { class: "muted" }, "Accounts are created by your administrator."))),
      h("div", { class: "qr-row", ...T("login_qr_row") },
        h("figure", { class: "qr" }, h("img", { src: "img/ferovia-apk-qr.png", alt: "QR code: install the Ferovia app", width: 112, height: 112, ...T("login_qr_apk_img") }),
          h("figcaption", { class: "muted", ...T("login_qr_apk_text") }, "Scan to install the app")),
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
    root.replaceChildren(h("div", { class: "auth" }, h("div", { class: "hero" }, logo(70)),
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
      h("b", { style: "color:#2DD4BF" }, t.term + (t.unit ? `  [${t.unit}]` : "")), h("div", { class: "muted" }, t.definition)))))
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
      kpi("Yp/s (g/g)", fmt(m("yp_s"), 3), "dashboard_yps_card", "#2DD4BF"), kpi("Yx/s (g/g)", fmt(m("yx_s"), 3), "dashboard_yxs_card", "#A78BFA"),
      kpi("Titre (g/L)", fmt(m("titre"), 2), "dashboard_titre_card", "#FBBF24"), kpi("Productivity (g/L/h)", fmt(m("productivity"), 3), "dashboard_qp_card", "#38BDF8"),
      kpi("% of theoretical Yp/s", org.theoretical_yps == null ? "n/a" : fmt(m("pct_of_theoretical"), 1), "dashboard_pcttheo_card", "#22C55E"),
      kpi("Substrate conversion (%)", fmt(m("substrate_conversion_pct"), 1), "dashboard_conv_card", "#38BDF8"),
      kpi("Max μ observed (1/h)", fmt(m("max_mu_obs"), 3), "dashboard_mumax_card", "#FB7185"), kpi("Doubling time (h)", fmt(m("doubling_time_h"), 2), "dashboard_td_card", "#A78BFA"),
      kpi("Time in spec (%)", fmt(m("pct_in_spec_overall"), 1), "dashboard_inspec_card", "#22C55E"),
      kpi("Mean |ΔT| (°C) / |ΔpH|", `${fmt(m("mean_abs_dev_temperature"), 2)} / ${fmt(m("mean_abs_dev_ph"), 2)}`, "dashboard_dev_card", "#FB7185")));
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
      h("div", {}, h("b", { style: "color:#2DD4BF" }, b.batch_code), "  ", b.is_golden ? h("span", { style: "color:#FBBF24", ...T(`dashboard_batch_${i}_golden_text`) }, "★ golden ") : "", chip(b.status, `dashboard_batch_${i}_status_chip`)),
      b.has_readings ? h("div", { class: "muted", ...T(`dashboard_batch_${i}_kpi_text`) }, `Yp/s ${fmt(b.kpis.yp_s, 3)} g/g · Yx/s ${fmt(b.kpis.yx_s, 3)} g/g · titre ${fmt(b.kpis.titre, 2)} g/L · Qp ${fmt(b.kpis.productivity, 3)} g/L/h · conversion ${fmt(b.kpis.substrate_conversion_pct, 1)} % · μmax obs ${fmt(b.kpis.max_mu_obs, 3)} 1/h${b.kpis.biomass_estimated ? " · biomass estimated from OD600" : ""}${b.kpis.frozen ? " · frozen at completion" : ""}`) : h("div", { class: "muted" }, "No readings"),
      b.has_readings && b.kpis.check_data ? h("div", { style: "color:#FB7185", ...T(`dashboard_batch_${i}_check_text`) }, "⚠ Check data: " + b.kpis.check_data_reasons.join(" ")) : "",
      b.has_readings ? h("div", { class: "muted", ...T(`dashboard_batch_${i}_spec_text`) }, `In spec ${fmt(b.spec.pct_in_spec_overall, 1)} % · max |ΔT| ${fmt(b.spec.max_abs_dev_temperature, 1)} °C · max |ΔpH| ${fmt(b.spec.max_abs_dev_ph, 2)}`) : "")));
    return sec;
  }

  views.dashboard = () => {
    const host = h("div");
    const me = store.user || {}, mineBox = h("div");
    shell("dashboard", h("h1", T("dashboard_title_text"), "Dashboard"),
      h("div", { class: "row", style: "margin-bottom:8px", ...T("dashboard_signed_in_row") }, h("span", { class: "muted", ...T("dashboard_signed_in_text") }, `Signed in as ${me.full_name || me.email} · ${designationOf(me)}`), roleBadge(me, "dashboard_role_badge")),
      can("batch.create") ? mineBox : null, banner("ill_dashboard.svg", "dashboard_banner_image"), photo("photo_tanks.webp", "Live fermentation overview", "dashboard_photo_image"), host);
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
        kpi("Total batches", d.total_batches, "dashboard_total_card", "#2DD4BF"), kpi("Active", d.active_batches, "dashboard_active_card", "#A78BFA"),
        kpi("Completed", d.completed_batches, "dashboard_completed_card", "#38BDF8"), kpi(`Titre g/L (${org ? org.organism.split(" ")[0].slice(0, 12) : "organism"})`, fmt(om("titre"), 1), "dashboard_yield_card", "#FBBF24"),
        kpi("Mean |ΔT| °C", fmt(om("mean_abs_dev_temperature"), 2), "dashboard_temp_card", "#FB7185"), kpi("Mean |ΔpH|", fmt(om("mean_abs_dev_ph"), 2), "dashboard_ph_card", "#A78BFA")));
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
      field("Organism", "f_org", bstate.organism, { t: "batches_organism_input" }),
      field("Created from (YYYY-MM-DD)", "f_from", bstate.date_from, { t: "batches_date_from_input" }),
      field("Created to (YYYY-MM-DD)", "f_to", bstate.date_to, { t: "batches_date_to_input" }),
      h("div", { class: "row", style: "margin-top:10px" },
        h("button", { class: "btn", onclick: () => { Object.assign(bstate, { status: val("f_status"), organism: val("f_org").trim(), date_from: val("f_from").trim(), date_to: val("f_to").trim(), page: 1 }); load(); } }, "Apply"),
        h("button", { class: "btn ghost", ...T("batches_clear_filters_btn"), onclick: () => { Object.assign(bstate, { status: "", organism: "", date_from: "", date_to: "", search: "", page: 1 }); views.batches(); } }, "Clear"))) : null;
    const search = h("input", { type: "search", placeholder: "Search code, name, organism", value: bstate.search, ...T("batches_search_input"),
      onkeydown: (e) => { if (e.key === "Enter") { bstate.search = e.target.value.trim(); bstate.page = 1; load(); } } });
    shell("batches", top, banner("ill_batches.svg", "batches_banner_image"), csvIn, bstate.msg ? h("div", { class: "ok", ...T("batches_message_text") }, bstate.msg) : null, h("div", { style: "margin:10px 0" }, search), filters, list);
    bstate.msg = "";
    function load(q) {
      loadInto(list, "batches_loading_indicator", "batches_error_banner", async (el) => {
        const d = await api.batches({ page: bstate.page, search: bstate.search, status: bstate.status, organism: bstate.organism, date_from: bstate.date_from, date_to: bstate.date_to });
        el.append(h("div", { class: "muted", ...T("batches_count_text") }, `${d.count} batches`));
        if (!d.results.length) el.append(emptyState("No batches match.", "batches_empty_text"));
        const box = h("div", { ...T("batches_list") });
        d.results.forEach((b, i) => box.append(h("div", { class: "card item", ...T(`batches_item_${i}_card`), onclick: () => { location.hash = "#/batches/" + b.id; } },
          h("div", { style: "color:#2DD4BF;font-weight:600", ...T(`batches_item_${i}_code_text`) }, b.batch_code), h("div", T(`batches_item_${i}_name_text`), b.name),
          h("div", { class: "row sp" }, h("span", { class: "muted", ...T(`batches_item_${i}_status_text`) }, `${b.organism} • ${b.status}`), chip(b.status, `batches_item_${i}_status_chip`)))));
        el.append(box, h("div", { class: "row sp" },
          h("button", { class: "btn ghost", disabled: bstate.page <= 1, ...T("batches_prev_btn"), onclick: () => { bstate.page--; load(); } }, "Prev"),
          h("span", { class: "muted", ...T("batches_page_text") }, "Page " + bstate.page),
          h("button", { class: "btn ghost", disabled: !d.next, ...T("batches_next_btn"), onclick: () => { bstate.page++; load(); } }, "Next")));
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
  const mayMoveTo = (to, from) => {
    if (to === "completed") return can("batch.complete");
    if (from === "completed") return can("batch.reopen");
    return (from === null && to === "planned") || can("batch.operate");
  };
  const lockedMeasure = (k) => (["current_temperature", "current_ph", "dissolved_oxygen"].includes(k) && !can("reading.add"))
    || (["substrate_concentration", "biomass_concentration"].includes(k) && !can("sample.manage"));

  views.batchForm = async (id) => {
    const err = h("div"); let b = { batch_code: "", name: "", organism: "", status: "planned", notes: "", substrate_name: "", mode: "batch" };
    let orgs = [];
    shell("batches", h("h1", T("batch_form_title_text"), id ? "Edit batch" : "New batch"), err, h("div", { id: "bf" }, spinner("batch_form_loading_indicator")));
    if (id) { try { b = await api.batch(id); } catch (x) { document.getElementById("bf").replaceChildren(errBox(x.message, "batch_form_error_banner")); return; } }
    try { const od = await api.organisms(); orgs = od.results || od; } catch (x) { /* the form still works with a free-text organism */ }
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
      h("div", {}, h("label", { for: "bf_org_sel" }, "Organism preset"), orgSel), ranges,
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
    if (id) NUMS.filter((n) => lockedMeasure(n[0])).forEach(([k]) => { document.getElementById("bf_" + k).readOnly = true; });
    showRanges(cur);
  };

  const KPI_ROWS = [["titre", "Titre", "g/L", 3], ["yp_s", "Yp/s", "g/g", 3], ["pct_of_theoretical", "% of theoretical yield", "%", 1], ["yx_s", "Yx/s", "g/g", 3],
    ["productivity", "Productivity", "g/L/h", 3], ["substrate_conversion_pct", "Substrate conversion", "%", 1], ["max_mu_obs", "Max observed μ", "1/h", 3], ["doubling_time_h", "Doubling time", "h", 2]];
  const SAMPLE_FIELDS = [["time_h", "Time (h)", 0, 5000, true], ["biomass_g_l", "Biomass (g DCW/L)", 0, 500], ["od600", "OD600 (AU, → estimated biomass)", 0, 1000], ["substrate_g_l", "Substrate (g/L)", 0, 1000], ["product_g_l", "Product (g/L)", 0, 500]];
  const PHASE_LABEL = { lag: "Lag", exponential: "Exponential", deceleration: "Deceleration", stationary: "Stationary", death: "Death" };
  const has_ = (v) => v != null && v !== "" && String(v).toLowerCase() !== "null" && String(v) !== "undefined";
  const line = (label, v, id, unit = "") => (has_(v) ? h("p", { class: "muted", ...T(id) }, `${label}: ${v}${unit ? " " + unit : ""}`) : null);   // empty fields are hidden, never "null"
  const dash = (v, unit = "") => (v == null || v === "" ? "–" : `${v}${unit ? " " + unit : ""}`);   // never print "null"
  const f3 = (v, n = 3) => (v == null ? "–" : Number(v).toFixed(n));

  /* Samples, KPIs with units, phase and open alerts of one batch. */
  async function scienceSection(id, b, rerun) {
    const [sm, kp, al] = await Promise.all([api.samples(id), api.kpis(id), api.batchAlerts(id).catch(() => ({ results: [] }))]);
    const k = kp.kpis || {}, rows = sm.results || [], alerts = al.results || al;
    const canEdit = can("sample.manage") && String(b.status).toLowerCase() !== "completed";   // completed batches are locked: reopen to change samples
    const msg = h("div");
    const mayDelete = can("sample.delete") && String(b.status).toLowerCase() !== "completed";
    const mayVerify = can("qc.verify");
    const anyActions = canEdit || mayDelete || mayVerify;
    const badge = (r, i) => (r.qc_verified
      ? h("span", { class: "chip", style: "--c:#2DD4BF", title: `${r.qc_verified_by} · ${new Date(r.qc_verified_at).toLocaleString()}`, ...T(`batch_detail_sample_${i}_verified_badge`) }, "✔ QC verified")
      : h("span", { class: "muted" }, "–"));
    const verify = (btn, r) => { btn.disabled = true; api.verifySample(id, r.id).then(() => rerun()).catch((x) => { btn.disabled = false; msg.replaceChildren(errBox(x.message, "batch_detail_sample_error_banner")); }); };
    const kpiGrid = h("div", { class: "grid", ...T("batch_detail_kpi_panel") }, KPI_ROWS.map(([key, label, unit, nd]) =>
      kpi(`${label} (${unit})`, f3(k[key], nd) + (key === "yx_s" && k.biomass_estimated ? " est." : ""), `batch_detail_kpi_${key}_card`, "#2DD4BF")));
    const table = rows.length
      ? h("div", { style: "overflow-x:auto" }, h("table", { class: "tbl", ...T("batch_detail_samples_table") },
        h("thead", {}, h("tr", {}, ["Time (h)", "Biomass (g/L)", "Substrate (g/L)", "Product (g/L)", "OD600 (AU)", "QC"].concat(anyActions ? ["Actions"] : []).map((c) => h("th", {}, c)))),
        h("tbody", {}, rows.map((r, i) => h("tr", T(`batch_detail_sample_${i}_row`),
          h("td", {}, f3(r.time_h, 2)), h("td", {}, f3(r.biomass_value) + (r.biomass_estimated ? " (estimated)" : "")), h("td", {}, f3(r.substrate_g_l)), h("td", {}, f3(r.product_g_l)), h("td", {}, f3(r.od600)),
          h("td", {}, badge(r, i)),
          anyActions ? h("td", {},
            canEdit ? h("button", { class: "btn ghost", type: "button", ...T(`batch_detail_sample_${i}_edit_btn`), onclick: () => startEdit(r) }, "Edit") : null, " ",
            mayVerify && !r.qc_verified ? h("button", { class: "btn ghost", type: "button", ...T(`batch_detail_sample_${i}_verify_btn`), onclick: (e) => verify(e.currentTarget, r) }, "Verify") : null, " ",
            mayDelete ? h("button", { class: "btn danger", type: "button", ...T(`batch_detail_sample_${i}_delete_btn`), onclick: (e) => confirmDelete(e.currentTarget, r, i) }, "Delete") : null) : null)))))
      : h("div", { class: "muted", ...T("batch_detail_samples_empty_text") }, "No samples yet.");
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
    if (canEdit) {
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
    }
    const sev = (a) => sevChip(a.severity, `batch_detail_alert_${a.id}_severity_text`);
    const alertBox = alerts.length
      ? h("div", T("batch_detail_alerts_list"), alerts.map((a) => h("div", { class: "card", style: "margin-bottom:8px", ...T(`batch_detail_alert_${a.id}_card`) },
        h("div", { class: "row sp" }, sev(a), h("span", { class: "muted", ...T(`batch_detail_alert_${a.id}_count_text`) }, `seen ${a.occurrences || 1}×`)),
        h("div", { style: "font-weight:600" }, a.title), h("div", { class: "muted" }, a.message),
        h("div", { class: "muted", ...T(`batch_detail_alert_${a.id}_lastseen_text`) }, "Last seen: " + (a.last_seen_at ? new Date(a.last_seen_at).toLocaleString() : "–") + (a.last_time_h != null ? ` (t = ${f3(a.last_time_h, 1)} h)` : "")))))
      : h("div", { class: "muted", ...T("batch_detail_alerts_empty_text") }, "No open alerts.");
    return h("div", {},
      h("h2", T("batch_detail_phase_title_text"), "Current phase"),
      h("div", { class: "chip", style: "--c:#38BDF8", ...T("batch_detail_phase_text") }, b.phase ? (PHASE_LABEL[b.phase] || b.phase) : "Not determined (needs ≥ 3 biomass samples)"),
      h("h2", T("batch_detail_kpi_title_text"), "Yield KPIs" + (k.frozen ? " (frozen at completion)" : "")),
      k.check_data ? h("div", { class: "err", ...T("batch_detail_check_data_text") }, "Check data: " + ((k.check_data_reasons || []).join("; ") || "Yp/s exceeds the theoretical maximum, so the data are suspect.")) : null,
      kpiGrid,
      h("div", { class: "muted", ...T("batch_detail_kpi_note_text") }, `${k.samples || 0} complete sample(s)` + (k.theoretical_yps ? `; theoretical Yp/s ${k.theoretical_yps} g/g` : "; no simple theoretical yield for this organism") + (k.biomass_estimated ? "; Yx/s uses biomass estimated from OD600" : "")),
      h("h2", T("batch_detail_samples_title_text"), "Samples"), table,
      can("sample.manage") && !canEdit ? h("div", { class: "muted", ...T("batch_detail_samples_locked_text") }, "Reopen the batch to change samples.") : null, msg, form,
      h("h2", T("batch_detail_alerts_title_text"), "Open alerts"), alertBox);
  }

  /* Probe readings (temperature, pH, DO): typed in or imported from CSV by whoever runs the batch. */
  const READING_FIELDS = [["time_h", "Time (h)", 0, 5000], ["temperature_c", "Temperature (°C)", -10, 120], ["ph", "pH", 0, 14], ["do_pct", "Dissolved oxygen (%)", 0, 100]];
  async function readingsSection(id, b, rerun) {
    if (!can("reading.add") || String(b.status).toLowerCase() === "completed") return null;
    const data = await api.readings(id), msg = h("div");
    const fail = (x) => msg.replaceChildren(errBox(x.message || x, "batch_detail_reading_error_banner"));
    const csvIn = h("input", { type: "file", accept: ".csv,text/csv", style: "display:none", ...T("batch_detail_reading_csv_input"), onchange: async (e) => {
      const f = e.target.files[0]; if (!f) return;
      try { await api.readingsCsv(id, f); rerun(); } catch (x) { fail(x); }
    } });
    return h("div", {},
      h("h2", T("batch_detail_readings_title_text"), "Readings"),
      h("div", { class: "muted", ...T("batch_detail_readings_count_text") }, `${data.count} reading(s) recorded`), msg, csvIn,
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
  }

  let twinPreBatch = null;
  views.batchDetail = (id) => {
    const host = h("div");
    shell("batches", host);
    const run = (q) => loadInto(host, "batch_detail_loading_indicator", "batch_detail_error_banner", async (el) => {
      const b = await api.batch(id), msg = h("div", { class: "ok" });
      const photoIn = h("input", { type: "file", accept: "image/*", style: "display:none", onchange: async (e) => {
        const f = e.target.files[0]; if (!f) return;
        try { await api.photo(id, f); run(); } catch (x) { msg.replaceChildren(errBox(x.message, "batch_detail_error_banner")); }
      } });
      const del = () => {
        const dlg = h("div", { class: "dialog", ...T("batch_detail_delete_dialog") }, h("div", { class: "card" }, h("p", {}, "Delete this batch permanently?"), h("div", { class: "row" },
          h("button", { class: "btn danger", ...T("batch_detail_delete_confirm_btn"), onclick: async () => {
            try { await api.delBatch(id); dlg.remove(); location.hash = "#/batches"; } catch (x) { dlg.remove(); msg.replaceChildren(errBox(x.message, "batch_detail_error_banner")); }
          } }, "Delete"),
          h("button", { class: "btn ghost", ...T("batch_detail_delete_cancel_btn"), onclick: () => dlg.remove() }, "Cancel"))));
        document.body.append(dlg);
      };
      const setStatus = async (status) => {
        try { await api.patchBatch(id, { status }); run(); } catch (x) { msg.replaceChildren(errBox(x.message, "batch_detail_error_banner")); }
      };
      const confirmAbort = () => {
        const dlg = h("div", { class: "dialog", ...T("batch_detail_abort_dialog") }, h("div", { class: "card" }, h("p", {}, "Abort this batch?"), h("div", { class: "row" },
          h("button", { class: "btn danger", ...T("batch_detail_abort_confirm_btn"), onclick: async () => { dlg.remove(); await setStatus("aborted"); } }, "Abort batch"),
          h("button", { class: "btn ghost", ...T("batch_detail_abort_cancel_btn"), onclick: () => dlg.remove() }, "Cancel"))));
        document.body.append(dlg);
      };
      const operate = can("batch.operate"), running = String(b.status).toLowerCase();
      addAll(el, h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("batch_detail_back_btn"), onclick: () => { location.hash = "#/batches"; } }, "Back")), msg, photoIn,
        h("h1", T("batch_detail_code_text"), b.batch_code), h("div", { style: "font-weight:600", ...T("batch_detail_name_text") }, b.name),
        line("Organism", b.organism, "batch_detail_organism_text"),
        line("Status", b.status, "batch_detail_status_text"), has_(b.status) ? chip(b.status, "batch_detail_status_chip") : null,
        line("Volume", b.volume_liters, "batch_detail_volume_text", "L"),
        (has_(b.current_temperature) || has_(b.target_temperature)) ? h("p", { class: "muted", ...T("batch_detail_temp_text") }, `Temperature: ${dash(b.current_temperature)} / ${dash(b.target_temperature)} °C`) : null,
        (has_(b.current_ph) || has_(b.target_ph)) ? h("p", { class: "muted", ...T("batch_detail_ph_text") }, `pH: ${dash(b.current_ph)} / ${dash(b.target_ph)}`) : null,
        line("Dissolved O₂", b.dissolved_oxygen, "batch_detail_do_text", "%"),
        h("p", { class: "muted", ...T("batch_detail_metrics_text") }, `Substrate: ${dash(b.substrate_concentration, "g/L")}  Biomass: ${dash(b.biomass_concentration, "g/L")}  Titre: ${dash(b.product_yield, "g/L")}`),
        line("Notes", b.notes, "batch_detail_notes_text"),
        h("p", { class: "muted", ...T("batch_detail_science_text") }, [has_(b.substrate_name) ? `Substrate: ${b.substrate_name}` : null, has_(b.s0_g_l) ? `S0 ${b.s0_g_l} g/L` : null, has_(b.x0_g_l) ? `X0 ${b.x0_g_l} g/L` : null, has_(b.mode) ? `mode: ${b.mode}` : null].filter(Boolean).join(" · ") || "No science inputs recorded"),
        b.photo ? h("img", { src: /^https?:/.test(b.photo) ? b.photo : API.replace(/\/$/, "") + b.photo, alt: "Batch photo", style: "max-width:100%;border-radius:12px", ...T("batch_detail_photo_image") }) : null,
        h("div", { class: "row", style: "margin-top:12px" },
          operate && (running === "planned" || running === "paused") ? h("button", { class: "btn", ...T("batch_detail_start_btn"), onclick: () => setStatus("active") }, running === "paused" ? "Resume" : "Start") : null,
          operate && running === "active" ? h("button", { class: "btn ghost", ...T("batch_detail_pause_btn"), onclick: () => setStatus("paused") }, "Pause") : null,
          operate && ["planned", "active", "paused"].includes(running) ? h("button", { class: "btn danger", ...T("batch_detail_abort_btn"), onclick: confirmAbort }, "Abort") : null,
          can("batch.edit_setpoints") ? h("button", { class: "btn", ...T("batch_detail_edit_btn"), onclick: () => { location.hash = `#/batches/${id}/edit`; } }, "Edit") : null,
          can("batch.create") || can("batch.edit_setpoints") ? h("button", { class: "btn ghost", ...T("batch_detail_upload_photo_btn"), onclick: () => photoIn.click() }, "Upload photo") : null,
          can("batch.complete") && b.status !== "completed" ? h("button", { class: "btn ghost", ...T("batch_detail_complete_btn"), onclick: () => setStatus("completed") }, "Mark completed") : null,
          can("batch.reopen") && b.status === "completed" ? h("button", { class: "btn ghost", ...T("batch_detail_reopen_btn"), onclick: () => setStatus("active") }, "Reopen batch") : null,
          can("batch.delete") ? h("button", { class: "btn danger", ...T("batch_detail_delete_btn"), onclick: del }, "Delete") : null),
        !can("report.generate") ? null : h("div", { class: "row", style: "margin-top:12px" }, h("button", { class: "btn", ...T("batch_detail_report_btn"), onclick: async (e) => {
          const btn = e.currentTarget; btn.disabled = true; msg.replaceChildren(h("div", { class: "muted", ...T("batch_detail_report_status_text") }, "Generating report..."));
          try {
            const blob = await api.reportPdf(id), a = h("a", { href: URL.createObjectURL(blob), download: `ferovia-report-${String(b.batch_code).replace(/[^A-Za-z0-9._-]+/g, "_")}.pdf` });
            document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000);
            msg.replaceChildren(h("div", { class: "ok", ...T("batch_detail_report_status_text") }, "Report downloaded."));
          } catch (x) { msg.replaceChildren(errBox(x.message, "batch_detail_report_error_banner")); } finally { btn.disabled = false; }
        } }, "Download report (PDF)")),
        !can("simulator.run") ? null : h("div", { class: "row", style: "margin-top:8px" }, h("button", { class: "btn ghost", ...T("batch_detail_simulate_btn"), onclick: () => { twinPreBatch = id; location.hash = "#/twin"; } }, "Open in Kinetic Simulator")),
        await readingsSection(id, b, () => run(true)),
        await scienceSection(id, b, () => run(true)));
    }, () => run(), q === true);
    liveFn = () => { if (![...host.querySelectorAll("form input:not([type=file])")].some((n) => n.value !== "")) run(true); };   // never wipe a half-typed form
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
  const TWIN = [["mu_max", "μmax / μopt (1/h)", 0.45, 0.001, 5], ["ks", "Ks (g/L)", 2.5, 0.001, 200], ["y_xs", "Yxs", 0.5, 0.01, 5], ["y_px", "Ypx / α growth-linked product (g P/g X)", 0.35, 0, 50], ["x0", "X0 biomass (g/L)", 1, 0.001, 200],
    ["s0", "S0 substrate (g/L)", 25, 0, 500], ["p0", "P0 product (g/L)", 0, 0, 500], ["duration", "Duration (h)", 24, 0.5, 500], ["dt", "Step dt (h)", 0.5, 0.05, 4]];
  // extended-model parameters: [key, label, default, min, max, optional]. Defaults equal the backend's neutral values.
  const TWIN_ADV = [
    ["t_min", "Tmin (°C)", 5, -10, 100], ["t_opt", "Topt (°C)", 30, -10, 100], ["t_max", "Tmax (°C)", 45, -10, 120],
    ["lag_h", "Lag λ (h, 0 = none): α(t) = 1 − e^(−t/λ)", 0, 0, 200], ["kd", "Death kd (1/h)", 0, 0, 5], ["ms", "Maintenance m (g S/g X/h)", 0, 0, 5], ["beta", "b non-growth product (g P/g X/h)", 0, 0, 5],
    ["temperature", "Constant temperature (°C, blank = Topt or batch readings)", "", -10, 120, true]];
  const CORE_PARAM = { mu_max: "mu_opt", y_px: "alpha", duration: "duration_hours" };
  const MODELS = [["base", "Base: Monod"], ["extended", "Extended: lag, T, death, maintenance, Luedeking-Piret"]];
  const TWIN_EQUATIONS = [
    "Base:     μ = μmax·S/(Ks+S);  dX/dt = μX;  dS/dt = −μX/Yxs;  dP/dt = Ypx·μX",
    "Extended: α(t) = 1 − e^(−t/λ);  μ = μmax(T)·S/(Ks+S)·α(t)",
    "          dX/dt = (μ − kd)X;  dS/dt = −μX/Yxs − mX;  dP/dt = a·μX + b·X",
    "μmax(T): Rosso cardinal temperature model (0 outside Tmin..Tmax, μopt at Topt).",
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

  const WHATIF = [["s0", "S0 (g/L)", 0.25, 3], ["x0", "X0 (g/L)", 0.25, 4], ["temperature", "Temperature (°C, extended model)", -10, 10, true], ["mu_opt", "μmax (1/h)", 0.25, 2], ["ks", "Ks (g/L)", 0.25, 4], ["y_xs", "Yxs (g/g)", 0.5, 1.5]];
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

  views.twin = () => {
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

    shell("twin", h("h1", T("twin_title_text"), "Kinetic Simulator"), h("div", { class: "muted", ...T("twin_subtitle_text") }, "Batch-mode Monod kinetics, RK4 solver. Parameters are not fitted to data."),
      banner("ill_twin.svg", "twin_banner_image"), photo("photo_microscope.webp", "Growth kinetics: from cells to curves", "twin_photo_image"),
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
              kpi("Final biomass X", sm.final_X.toFixed(3), "twin_final_x_card", "#2DD4BF"), kpi("Final substrate S", sm.final_S.toFixed(3), "twin_final_s_card", "#FBBF24"),
              kpi("Final product P", sm.final_P.toFixed(3), "twin_final_p_card", "#A78BFA"), kpi("Peak growth rate μ", sm.peak_growth_rate.toFixed(4), "twin_peak_mu_card", "#FB7185"),
              kpi("Productivity (g/L·h)", f(sm.productivity), "twin_productivity_card", "#38BDF8"), kpi("Yp/s (g/g)", f(sm.yp_s), "twin_yps_card", "#22C55E")),
              h("h2", T("twin_chart_title_text"), "X (biomass), S (substrate), P (product) vs time"),
              simChart(r.time_hours, [{ color: PALETTE[0], values: r.biomass_X }, { color: PALETTE[1], values: r.substrate_S }, { color: PALETTE[2], values: r.product_P }],
                m ? [{ color: PALETTE[0], times: m.time_hours, values: m.biomass_X }, { color: PALETTE[1], times: m.time_hours, values: m.substrate_S }, { color: PALETTE[2], times: m.time_hours, values: m.product_P }] : [], "twin_chart"),
              legend([[PALETTE[0], "X biomass"], [PALETTE[1], "S substrate"], [PALETTE[2], "P product"]]),
              h("div", { class: "muted", ...T("twin_legend_text") }, `Lines: simulation over ${sm.points} points (g/L)` + (m ? ". Dots = recorded samples." : "")),
              r.fit ? h("div", { ...T("twin_fit_text") }, `Model vs measured (RMSE, g/L, ${r.fit.n_points} readings): X ${f(r.fit.rmse_X)} · S ${f(r.fit.rmse_S)} · P ${f(r.fit.rmse_P)}`) : "",
              h("h2", T("twin_mu_title_text"), "Specific growth rate μ (1/h)"),
              simChart(r.time_hours, [{ color: PALETTE[3], values: r.mu }], [], "twin_mu_chart"),
              h("div", { class: "muted", ...T("twin_mu_legend_text") }, `μ in 1/h (coral). Inputs: ${{ readings: "measured readings", batch_fields: "batch fields" }[r.inputs_source] || "parameters"}`),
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
  views.afie = () => {
    const res = h("div"), ai = h("div");
    shell("afie", h("h1", T("afie_title_text"), "AFIE & AI"), h("div", { class: "muted", ...T("afie_subtitle_text") }, "Deviation rules and yield recommendations"),
      banner("ill_afie.svg", "afie_banner_image"), photo("photo_lab.webp", "Sensor-driven deviation checks", "afie_photo_image"),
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
            ai.replaceChildren(h("div", { style: "color:#2DD4BF", ...T("afie_ai_source_text") }, "Source: " + a.source), h("div", T("afie_ai_summary_text"), `Risk: ${a.risk_level} • ` + (a.predicted_yield_gain_pct == null ? "Predicted gain: not estimated (rule-based mode has no yield model)" : `Model-estimated gain: ${a.predicted_yield_gain_pct}%`)),
              h("p", { class: "muted" }, a.summary), ...a.recommendations.map((r, i) => h("div", { class: "muted", ...T(`afie_ai_rec_${i}_text`) }, "• " + r)));
          } catch (x) { ai.replaceChildren(errBox(x.message, "afie_ai_error_banner")); } finally { e.target.disabled = false; }
        } }, "Get AI recommendation"))), ai);
  };

  const aState = { sev: "" };
  views.alerts = () => {
    const host = h("div");
    shell("alerts", h("h1", T("alerts_title_text"), "Alerts"), banner("ill_alerts.svg", "alerts_banner_image"), select("Severity", "al_sev", [["", "All"], ["critical", "Critical"], ["warning", "Warning"], ["info", "Info"]], aState.sev, "alerts_severity_dropdown"), host);
    const sel = document.getElementById("al_sev");
    sel.onchange = () => { aState.sev = sel.value; run(); };
    const run = (q) => loadInto(host, "alerts_loading_indicator", "alerts_error_banner", async (el) => {
      const d = await api.alerts(aState.sev); await refreshUnread(); updateBadge();
      if (!d.results.length) return el.append(emptyState("No alerts.", "alerts_empty_text"));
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

  /* ---- Profile extras: gradient header, digital ID badge (QR), stat cards, certificates, signature, activity ---- */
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
    const pos = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) * (W / r.width), (e.clientY - r.top) * (H / r.height)]; };
    canvas.addEventListener("pointerdown", (e) => { drawing = true; inked = true; canvas.setPointerCapture(e.pointerId); const [x, y] = pos(e); ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + 0.1, y + 0.1); ctx.stroke();
      canvas.dispatchEvent(new Event("input", { bubbles: true })); });   // tells the page's live refresh not to redraw while signing
    canvas.addEventListener("pointermove", (e) => { if (!drawing) return; const [x, y] = pos(e); ctx.lineTo(x, y); ctx.stroke(); });
    const stop = () => { drawing = false; };
    canvas.addEventListener("pointerup", stop); canvas.addEventListener("pointercancel", stop);
    const status = h("div", { class: "muted", role: "status", ...T("profile_signature_status_text") });
    const say = (t, cls) => { status.className = cls || "muted"; status.textContent = t; };
    return h("div", {},
      saved ? h("div", { class: "sig-saved" }, h("img", { src: saved, alt: "Your saved signature", ...T("profile_signature_img") }), h("span", { class: "muted" }, "Saved signature")) : h("div", { class: "muted", ...T("profile_signature_empty_text") }, "No signature saved yet. Draw it below; it appears next to the samples you QC-verify and in PDF reports."),
      h("div", { class: "sig-wrap" }, canvas),
      h("div", { class: "row", style: "margin-top:8px" },
        h("button", { class: "btn ghost", type: "button", ...T("profile_signature_clear_btn"), onclick: () => { ctx.clearRect(0, 0, W, H); inked = false; say(""); } }, "Clear"),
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
        h("div", { class: "pro-name", ...T("profile_header_name_text") }, name),
        h("div", { class: "row", style: "gap:6px" }, roleBadge(u, "profile_header_role_badge")),
        h("div", { class: "pro-meta", ...T("profile_header_meta_text") }, [u.employee_id ? `ID ${u.employee_id}` : "No employee ID yet", u.department || "No department"].join(" · "))));
  }
  function idBadge(u) {
    const code = u.employee_id || u.email;
    return h("div", { class: "id-badge", ...T("profile_id_badge") },
      h("div", {}, h("div", { class: "id-label" }, "FEROVIA · DIGITAL ID"), h("div", { class: "id-name" }, u.full_name || u.email),
        h("div", { class: "id-line", ...T("profile_id_designation_text") }, designationOf(u)), h("div", { class: "id-line" }, u.employee_id ? `Employee ID ${u.employee_id}` : "Employee ID not set"), h("div", { class: "id-line" }, u.department || "")),
      qrBox(code, "profile_qr_code"));
  }
  function fillExtras(host, u) {
    const render = (px) => {
      const st = px.stats, parts = [];
      parts.push(st ? h("div", { class: "stats", ...T("profile_stats_row") }, [["Batches", st.batches, "batches"], ["Samples", st.samples, "samples"], ["QC verified", st.samples_verified, "verified"], ["Alerts handled", st.alerts_handled, "alerts"], ["Reports", st.reports, "reports"]]
        .map(([l, v, k]) => h("div", { class: "stat" }, h("div", { class: "stat-v", ...T(`profile_stat_${k}_text`) }, String(v ?? 0)), h("div", { class: "stat-l" }, l)))) : null);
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
    shell("profile", h("div", { class: "row sp" }, h("h1", T("profile_title_text"), "Profile"),
      hasSettings() ? h("button", { class: "btn ghost", "aria-label": "Settings", title: "Settings", ...T("settings_gear_btn"), onclick: () => { location.hash = "#/settings"; } }, "⚙ Settings") : null), banner("ill_profile.svg", "profile_banner_image"), host);
    const run = (q) => loadInto(host, "profile_loading_indicator", "profile_error_banner", async (el) => {
      const u = await api.profile(), msg = h("div");
      if (flash) { msg.append(flash); flash = null; }
      rememberUser(u);
      const row = (label, value, id) => h("div", { class: "row sp", style: "margin:4px 0" }, h("span", { class: "muted" }, label), h("span", { ...T(id) }, value || "–"));
      const extras = h("div", { class: "extras", ...T("profile_extras") });
      el.append(profileHero(u), idBadge(u), extras, h("div", { class: "card", ...T("profile_summary_card") },
        h("div", { class: "row sp" }, h("div", { style: "font-weight:600", ...T("profile_name_text") }, u.full_name || u.email), roleBadge(u, "profile_role_badge")),
        h("div", { class: "muted", ...T("profile_email_text") }, u.email), h("div", { style: "color:#2DD4BF", ...T("profile_role_text") }, `${u.role === "admin" ? "Admin" : "Employee"} account · ${designationOf(u)}`),
        h("div", { class: "muted", ...T("profile_status_text") }, u.is_active ? "Active" : "Inactive"),
        row("Employee ID (set by an Admin)", u.employee_id, "profile_employee_id_text"), row("Joined", fmtDate(u.date_joined), "profile_joined_text"), row("Last login", fmtDate(u.last_login), "profile_last_login_text"),
        row("Phone", u.phone, "profile_phone_text"), row("Designation (set by an Admin)", u.designation, "profile_designation_text"), row("Department", u.department, "profile_department_text"),
        row("Batches created", String(u.batches_created), "profile_batches_created_text")),
        h("h2", T("profile_permissions_title_text"), "Permissions"),
        h("div", { class: "chips", ...T("profile_permissions_grid") }, (u.capabilities || []).filter((c) => !/^Edit your own/.test(c)).map((c, i) => h("span", { class: "pchip", ...T(`profile_permission_chip_${i}_text`) }, c))), msg,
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
    }, () => run(), q === true);
    let dirty = false;
    host.addEventListener("input", () => { dirty = true; });
    liveFn = () => { if (!dirty) run(true); };
    run();
  };

  const mayOrganisms = () => can("organism.manage") || can("alert.thresholds");
  const hasSettings = () => can("user.manage") || mayOrganisms();
  /* Settings (the gear on Profile): accounts, roles and organism presets. */
  views.settings = () => {
    if (!hasSettings()) { location.hash = "#/profile"; return; }
    const host = h("div");
    let flash = null;
    shell("profile", h("h1", T("settings_title_text"), "Settings"),
      h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("settings_back_btn"), onclick: () => { location.hash = "#/profile"; } }, "Back")), host);
    const run = (q) => loadInto(host, "settings_loading_indicator", "profile_error_banner", async (el) => {
      const msg = h("div");
      if (flash) { msg.append(flash); flash = null; }
      el.append(msg);
      if (can("user.manage")) {
        const [us, ds] = await Promise.all([api.users(), api.designations()]);
        const card = h("div", { class: "card", style: "margin-top:12px", ...T("profile_admin_users_card") }, h("h2", { style: "margin-top:0" }, "Admin settings: users"),
          h("div", { class: "row" },
            h("button", { class: "btn", ...T("profile_add_employee_btn"), onclick: () => addEmployee(ds, () => run(true)) }, "Add employee"),
            h("button", { class: "btn ghost", ...T("profile_roles_btn"), onclick: () => { location.hash = "#/roles"; } }, "Roles & permissions")));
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
      if (mayOrganisms()) el.append(h("div", { style: "margin-top:12px" }, h("button", { class: "btn ghost", ...T("profile_organisms_btn"), onclick: () => { location.hash = "#/organisms"; } }, "Edit organism presets")));
    }, () => run(), q === true);
    let dirty = false;
    host.addEventListener("input", () => { dirty = true; });
    liveFn = () => { if (!dirty) run(true); };
    run();
  };

  const ORG_FIELDS = [["t_min", "Tmin (°C)"], ["t_opt", "Topt (°C)"], ["t_max", "Tmax (°C)"], ["ph_min", "pH min"], ["ph_opt", "pH opt"], ["ph_max", "pH max"], ["do_min", "DO min (%)"],
    ["mu_max", "μmax (1/h)"], ["ks", "Ks (g/L)"], ["yxs", "Yxs (g/g)"], ["ypx", "Ypx (g/g)"], ["kd", "kd (1/h)"], ["m", "m (g/g/h)"], ["a", "a (g/g)"], ["b", "b (g/g/h)"], ["lag_lambda", "Lag λ (h)"], ["gdcw_per_od", "gDCW per OD600 (g/L)"]];
  views.organisms = () => {
    const host = h("div"), msg = h("div");
    shell("profile", h("h1", T("organisms_title_text"), "Organism presets"), h("div", { class: "muted", ...T("organisms_note_text") }, "Typical textbook values used as defaults and alert limits. Edit them for your strain."),
      h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("organisms_back_btn"), onclick: () => { location.hash = "#/settings"; } }, "Back")), msg, host);
    loadInto(host, "organisms_loading_indicator", "organisms_error_banner", async (el) => {
      const d = await api.organisms();
      const limits = ["t_min", "t_max", "ph_min", "ph_max", "do_min"];
      const editable = ORG_FIELDS.filter(([k]) => can("organism.manage") || limits.includes(k));
      (d.results || d).forEach((o, i) => el.append(h("div", { class: "card", style: "margin-bottom:10px", ...T(`organisms_item_${i}_card`) }, h("h3", { style: "margin-top:0" }, o.name),
        ORG_FIELDS.map(([k, label]) => field(label, `og_${i}_${k}`, o[k], { num: true, t: `organisms_item_${i}_${k}_input` })),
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
      h("div", { class: "row" }, h("button", { class: "btn ghost", ...T("roles_back_btn"), onclick: () => { location.hash = "#/settings"; } }, "Back")),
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
    if (parts[0] === "organisms") return mayOrganisms() ? views.organisms() : (location.hash = "#/profile");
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
