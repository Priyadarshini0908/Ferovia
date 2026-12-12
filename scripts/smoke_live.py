"""Live end-to-end smoke test: logs in as admin/operator/viewer and calls EVERY endpoint the Android and web apps use.

Usage (credentials come from the environment - never hardcoded):
  set FEROVIA_ADMIN_PASSWORD=...  FEROVIA_OPERATOR_PASSWORD=...  FEROVIA_VIEWER_PASSWORD=...
  python scripts/smoke_live.py [--base https://ferovia-backend-knl6.onrender.com/] [--roles] [--json out.json]

Everything it creates (batches, photo, CSV rows) is deleted again; profile edits are restored. --roles additionally
round-trips an operator's role through the admin API (use on local/CI, not on a shared demo). Exit code 1 if any check fails.
"""
import argparse
import io
import json
import os
import struct
import sys
import time
import zlib

import requests

ap = argparse.ArgumentParser()
ap.add_argument("--base", default=os.getenv("FEROVIA_BASE_URL", "https://ferovia-backend-knl6.onrender.com/"))
ap.add_argument("--roles", action="store_true")
ap.add_argument("--json")
args = ap.parse_args()
BASE = args.base.rstrip("/") + "/"
EMAIL = {r: os.getenv(f"FEROVIA_{r.upper()}_EMAIL", f"{r}@ferovia.local") for r in ("admin", "operator", "viewer")}
PASS = {r: os.getenv(f"FEROVIA_{r.upper()}_PASSWORD", "") for r in ("admin", "operator", "viewer")}
missing = [r for r, p in PASS.items() if not p]
if missing:
    sys.exit(f"Set FEROVIA_<ROLE>_PASSWORD for: {', '.join(missing)}")

results = []
S = requests.Session()


def rec(name, ok, detail=""):
    results.append({"check": name, "ok": bool(ok), "detail": str(detail)[:300]})
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if (detail and not ok) else ""))


def call(method, path, token=None, expect=(200,), **kw):
    h = kw.pop("headers", {})
    if token:
        h["Authorization"] = "Bearer " + token
    t0 = time.time()
    try:
        r = S.request(method, BASE + path.lstrip("/"), headers=h, timeout=kw.pop("timeout", 90), **kw)
    except requests.RequestException as e:
        return None, f"{type(e).__name__}: {e}"
    r.elapsed_s = time.time() - t0
    return r, None


def check(name, method, path, token=None, expect=(200,), **kw):
    r, err = call(method, path, token, **kw)
    if r is None:
        rec(name, False, err)
        return None
    ok = r.status_code in expect
    rec(name, ok, f"HTTP {r.status_code} {r.text[:160]}")
    return r if ok else None


def png_bytes():
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"\x00\xff\x00\x00"  # 1x1 red pixel
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


BATCH = {"name": "Smoke batch", "organism": "Saccharomyces cerevisiae", "status": "active", "volume_liters": 12, "target_temperature": 30,
         "current_temperature": 31, "target_ph": 5.5, "current_ph": 5.4, "dissolved_oxygen": 44, "substrate_concentration": 20,
         "biomass_concentration": 1.5, "product_yield": 2.0, "notes": "created by smoke_live.py"}
STAMP = str(int(time.time()))[-7:]
created = []


def main():
    # ---- health / unauthenticated ----
    check("health", "GET", "api/health/")
    check("batches require auth (401)", "GET", "api/batches/", expect=(401,))
    check("sync requires auth (401)", "GET", "api/sync/", expect=(401,))
    check("bad login rejected (401)", "POST", "api/auth/login/", expect=(401,), json={"email": EMAIL["admin"], "password": "wrong-password"})

    tokens, refresh, users = {}, {}, {}
    for role in ("admin", "operator", "viewer"):
        r = check(f"login {role}", "POST", "api/auth/login/", json={"email": EMAIL[role], "password": PASS[role]})
        if not r:
            return
        d = r.json()
        tokens[role], refresh[role], users[role] = d["access"], d["refresh"], d["user"]
        rec(f"login {role}: role in response is '{role}'", d["user"]["role"] == role, d["user"].get("role"))
    A, O, V = tokens["admin"], tokens["operator"], tokens["viewer"]

    # ---- token refresh ----
    r = check("refresh token", "POST", "api/auth/refresh/", json={"refresh": refresh["viewer"]})
    if r:
        rec("refresh returns access", "access" in r.json())
        refresh["viewer"] = r.json().get("refresh", refresh["viewer"])  # rotation: the old token is now blacklisted

    # ---- profile (the screen reported broken) ----
    r = check("profile GET (operator)", "GET", "api/auth/profile/", O)
    prof = r.json() if r else {}
    rec("profile has email/full_name/role/organization/bio/is_active", all(k in prof for k in ("email", "full_name", "role", "organization", "bio", "is_active")), list(prof))
    orig = {k: prof.get(k, "") for k in ("full_name", "organization", "bio")}
    r = check("profile PATCH (operator)", "PATCH", "api/auth/profile/", O, json={"full_name": "Smoke Operator", "organization": "Smoke Org", "bio": "smoke"})
    if r:
        body = r.json()
        rec("profile PATCH response carries full_name/organization/bio", all(k in body for k in ("full_name", "organization", "bio")), body)
    r = check("profile GET reflects edit", "GET", "api/auth/profile/", O)
    rec("profile edit persisted", bool(r) and r.json()["full_name"] == "Smoke Operator")
    check("profile PATCH invalid (blank name) -> 400", "PATCH", "api/auth/profile/", O, expect=(400,), json={"full_name": "", "organization": "x", "bio": ""})
    check("profile restore", "PATCH", "api/auth/profile/", O, json=orig)
    check("change-password wrong old -> 400", "POST", "api/auth/change-password/", O, expect=(400,),
          json={"old_password": "definitely-wrong", "new_password": "NewStrong#Pass123", "new_password_confirm": "NewStrong#Pass123"})

    # ---- users (admin only) ----
    r = check("users list (admin)", "GET", "api/auth/users/", A)
    rec("users list has >= 3 users", bool(r) and r.json()["count"] >= 3)
    check("users list forbidden for operator (403)", "GET", "api/auth/users/", O, expect=(403,))
    if args.roles and r:
        op = users["operator"]["id"]
        rr = check("role change operator->viewer (admin)", "PATCH", f"api/auth/users/{op}/", A, json={"role": "viewer"})
        check("role restore viewer->operator", "PATCH", f"api/auth/users/{op}/", A, json={"role": "operator"})
    else:
        rec("role change round-trip (skipped: pass --roles; avoided on shared demo)", True)

    # ---- sync (new) ----
    r = check("sync GET (admin)", "GET", "api/sync/", A)
    etag = r.headers.get("ETag") if r else None
    if r:
        rec("sync has token + resources + ETag", bool(r.json().get("token")) and "batches" in r.json()["resources"] and etag, r.json())
        r2, _ = call("GET", "api/sync/", A, headers={"If-None-Match": etag})
        rec("sync If-None-Match -> 304", r2 is not None and r2.status_code == 304, getattr(r2, "status_code", None))

    # ---- dashboard ----
    r = check("dashboard summary", "GET", "api/dashboard/summary/", V)
    if r:
        d = r.json()
        rec("dashboard fields", all(k in d for k in ("total_batches", "status_breakdown", "temperature_trend", "ph_trend", "yield_trend")), list(d))

    # ---- organism presets ----
    r = check("organisms list (viewer)", "GET", "api/organisms/", V)
    if r:
        d = r.json(); rows = d["results"] if isinstance(d, dict) else d
        names = {o["name"] for o in rows}
        rec("6 organism presets seeded", {"Saccharomyces cerevisiae", "Escherichia coli", "Bacillus subtilis", "Penicillium chrysogenum", "Aspergillus niger", "Lactobacillus"} <= names, sorted(names))
        y = next((o for o in rows if o["name"] == "Saccharomyces cerevisiae"), {})
        rec("yeast preset: theoretical Yp/s 0.511 g/g, DO alerts off", y.get("theoretical_yps") == 0.511 and y.get("do_alerts") is False, y)
        check("organism edit forbidden for viewer (403)", "PATCH", f"api/organisms/{y.get('id', 0)}/", V, expect=(403,), json={"mu_max": 0.4})
        check("organism edit forbidden for operator (403)", "PATCH", f"api/organisms/{y.get('id', 0)}/", O, expect=(403,), json={"mu_max": 0.4})

    # ---- scientific analytics (readings-based) ----
    r = check("dashboard analytics (viewer)", "GET", "api/dashboard/analytics/", V)
    if r:
        d = r.json()
        rec("analytics grouped by organism with unit + envelope", bool(d["organisms"]) and d["unit"] == "g/L" and all("summary" in o and "hours" in o for o in d["organisms"]), d["unit"])
        names = [o["organism"].strip().lower() for o in d["organisms"]]
        rec("analytics has one group per organism (no mixing)", len(names) == len(set(names)), names)
        rec("every organism with golden batches has an envelope", all(o["envelope"] for o in d["organisms"] if o["golden_count"]), [(o["organism"], o["golden_count"]) for o in d["organisms"]])
    check("analytics variable=ph", "GET", "api/dashboard/analytics/?variable=ph", V)
    check("analytics bad variable -> 400", "GET", "api/dashboard/analytics/?variable=bogus", V, expect=(400,))
    r = check("glossary", "GET", "api/glossary/", V)
    if r:
        terms = {t["term"]: t for t in r.json()["terms"]}
        rec("glossary defines Yp/s, Yx/s, titre, productivity with units", all(k in terms and terms[k]["unit"] for k in ("Yp/s", "Yx/s", "Titre", "Volumetric productivity")), list(terms))

    # ---- batches CRUD + filters ----
    r = check("batches list (viewer)", "GET", "api/batches/", V)
    before = r.json()["count"] if r else 0
    check("batch create forbidden for viewer (403)", "POST", "api/batches/", V, expect=(403,), json={**BATCH, "batch_code": f"SM-V-{STAMP}"})
    check("batch create invalid -> 400", "POST", "api/batches/", O, expect=(400,), json={**BATCH, "batch_code": "", "volume_liters": -5})
    code = f"SMOKE-{STAMP}"
    r = check("batch create (operator)", "POST", "api/batches/", O, expect=(201,), json={**BATCH, "batch_code": code})
    bid = r.json()["id"] if r else None
    if bid:
        created.append(bid)
        r = check("batch appears for admin (cross-client visibility)", "GET", f"api/batches/{bid}/", A)
        check("batch duplicate code -> 400", "POST", "api/batches/", O, expect=(400,), json={**BATCH, "batch_code": code})
        rd = {"time_h": 0, "temperature_c": 30.0, "ph": 5.0, "do_pct": 60, "agitation_rpm": 300}
        sm1 = {"time_h": 0, "od600": 1.0, "substrate_g_l": 50, "product_g_l": 0.0}
        sm2 = {"time_h": 10, "od600": 11, "substrate_g_l": 30, "product_g_l": 8}
        check("reading create forbidden for viewer (403)", "POST", f"api/batches/{bid}/readings/", V, expect=(403,), json=rd)
        check("reading invalid pH -> 400", "POST", f"api/batches/{bid}/readings/", O, expect=(400,), json={**rd, "ph": 15})
        check("readings bulk create (operator)", "POST", f"api/batches/{bid}/readings/", O, expect=(201,), json=[rd, {**rd, "time_h": 10}])
        r = check("readings list (viewer)", "GET", f"api/batches/{bid}/readings/", V)
        rec("readings persisted", bool(r) and r.json()["count"] == 2)
        check("samples create forbidden for viewer (403)", "POST", f"api/batches/{bid}/samples/", V, expect=(403,), json=sm1)
        check("sample with nothing measured -> 400", "POST", f"api/batches/{bid}/samples/", O, expect=(400,), json={"time_h": 1})
        check("samples bulk create (operator)", "POST", f"api/batches/{bid}/samples/", O, expect=(201,), json=[sm1, sm2])
        r = check("samples list (viewer)", "GET", f"api/batches/{bid}/samples/", V)
        if r:
            first = r.json()["results"][0]
            rec("OD600-only sample gets an estimated biomass", first["biomass_estimated"] is True and first["biomass_value"] > 0, first)
        r = check("batch KPIs", "GET", f"api/batches/{bid}/kpis/", V)
        if r:
            k = r.json()["kpis"]
            rec("KPIs computed from samples (Yp/s 0.4 g/g, titre 8 g/L, Qp 0.8 g/L/h)", (k["yp_s"], k["titre"], k["productivity"]) == (0.4, 8.0, 0.8), k)
        r = check("product_yield derived from samples (read-only)", "GET", f"api/batches/{bid}/", V)
        rec("batch.product_yield equals the latest sample titre", bool(r) and r.json()["product_yield"] == 8.0, r.json().get("product_yield") if r else None)
        csv_body = "time_h,temperature_c,ph,do_pct\n12,30,5,60\n"
        check("readings CSV import (operator)", "POST", f"api/batches/{bid}/readings/import-csv/", O, expect=(201,), files={"file": ("r.csv", csv_body.encode(), "text/csv")})
        check("readings CSV bad column -> 400", "POST", f"api/batches/{bid}/readings/import-csv/", O, expect=(400,), files={"file": ("r.csv", b"time_h,temperature_c\n1,2\n", "text/csv")})
        check("batch update PUT (operator)", "PUT", f"api/batches/{bid}/", O, json={**BATCH, "batch_code": code, "name": "Smoke renamed", "status": "paused"})
        r = check("batch update visible", "GET", f"api/batches/{bid}/", V)
        rec("batch rename+status persisted", bool(r) and r.json()["name"] == "Smoke renamed" and r.json()["status"] == "paused")
        check("search by code", "GET", f"api/batches/?search={code}", V)
        r = check("search finds batch", "GET", f"api/batches/?search={code}", V)
        rec("search result contains created batch", bool(r) and any(b["id"] == bid for b in r.json()["results"]))
        r = check("filter status=paused", "GET", "api/batches/?status=paused", V)
        rec("status filter includes batch", bool(r) and any(b["id"] == bid for b in r.json()["results"]))
        check("filter organism", "GET", "api/batches/?organism=Saccharomyces", V)
        check("filter date range", "GET", "api/batches/?date_from=2020-01-01&date_to=2099-12-31", V)
        check("filter invalid status -> 400", "GET", "api/batches/?status=bogus", V, expect=(400,))
        check("pagination page=1", "GET", "api/batches/?page=1", V)
        check("photo upload forbidden for viewer (403)", "POST", f"api/batches/{bid}/upload-photo/", V, expect=(403,), files={"photo": ("p.png", png_bytes(), "image/png")})
        r = check("photo upload (operator)", "POST", f"api/batches/{bid}/upload-photo/", O, files={"photo": ("p.png", png_bytes(), "image/png")})
        rec("photo_url returned", bool(r) and bool(r.json().get("photo_url")))
        check("photo upload rejects non-image (400)", "POST", f"api/batches/{bid}/upload-photo/", O, expect=(400,), files={"photo": ("p.png", b"not an image", "image/png")})
        csv_code = f"SMCSV-{STAMP}"
        csv_body = f"batch_code,name,organism\n{csv_code},Smoke CSV,Saccharomyces cerevisiae\n"
        r = check("csv import (operator)", "POST", "api/batches/import-csv/", O, expect=(201,), files={"file": ("smoke.csv", csv_body.encode(), "text/csv")})
        if r:
            for b in r.json().get("batches", []):
                created.append(b["id"])
            rec("csv created_count == 1", r.json()["created_count"] == 1)
        check("csv import missing columns -> 400", "POST", "api/batches/import-csv/", O, expect=(400,), files={"file": ("bad.csv", b"a,b\n1,2\n", "text/csv")})
        r = check("dashboard after create reflects +", "GET", "api/dashboard/summary/", A)
        r = check("batches count after create", "GET", "api/batches/", A)
        rec("count increased by created batches", bool(r) and r.json()["count"] >= before + 1, r.json()["count"] if r else None)

    # ---- digital twin ----
    sim = {"mu_max": 0.45, "ks": 2.5, "y_xs": 0.5, "y_px": 0.35, "x0": 1, "s0": 25, "p0": 0, "duration_hours": 24, "dt": 0.5}
    r = check("twin simulate", "POST", "api/digital-twin/simulate/", V, json=sim)
    if r:
        d = r.json()
        rec("twin series + summary", all(k in d for k in ("time_hours", "biomass_X", "substrate_S", "product_P", "summary")) and d["summary"]["points"] > 10, list(d))
    check("twin invalid -> 400", "POST", "api/digital-twin/simulate/", V, expect=(400,), json={**sim, "mu_max": 99})

    # ---- kinetic simulator (batch mode; /v2/ path kept for compatibility) ----
    r = check("simulator presets", "GET", "api/digital-twin/v2/presets/", V)
    keys = [p["key"] for p in r.json()["presets"]] if r else []
    rec("3 batch presets (yeast, E. coli, Penicillium)", len(keys) == 3 and not any("fed" in k for k in keys), keys)
    for key in keys:
        r = check(f"simulator preset {key}", "POST", "api/digital-twin/v2/simulate/", V, json={"preset": key})
        if r:
            d = r.json()
            rec(f"simulator {key}: physical (S>=0, X>0, titre>0)", min(d["substrate_S"]) >= 0 and min(d["biomass_X"]) > 0 and d["summary"]["titre"] > 0, d["summary"])
    r = check("simulator yeast preset", "POST", "api/digital-twin/v2/simulate/", V, json={"preset": "yeast_ethanol_batch"})
    if r:
        rec("yeast Yp/s below the Gay-Lussac maximum 0.511 g/g", 0.3 < r.json()["summary"]["yp_s"] <= 0.511, r.json()["summary"]["yp_s"])
    check("simulator invalid cardinals -> 400", "POST", "api/digital-twin/v2/simulate/", V, expect=(400,), json={"t_min": 40, "t_opt": 30})
    check("simulator fed-batch model rejected -> 400", "POST", "api/digital-twin/v2/simulate/", V, expect=(400,), json={"model": "fed-batch"})
    r = check("what-if (S0 x2)", "POST", "api/digital-twin/v2/whatif/", V, json={"model": "base", "mu_opt": 0.45, "ks": 2.5, "y_xs": 0.5, "alpha": 0.35, "x0": 1, "s0": 25, "duration_hours": 24, "dt": 0.25, "whatif": {"s0": 50}})
    if r:
        d = r.json()
        rec("what-if doubles titre and delays 95 % substrate use", 90 < d["delta"]["titre_pct"] < 110 and d["delta"]["time_to_95pct_substrate_h"] > 0, d["delta"])
    check("what-if without a change -> 400", "POST", "api/digital-twin/v2/whatif/", V, expect=(400,), json={"whatif": {}})
    check("simulator unknown preset -> 400", "POST", "api/digital-twin/v2/simulate/", V, expect=(400,), json={"preset": "nope"})
    # measured overlay: use a batch that has readings (seeded demo batches do)
    rb = check("batches with readings (search FERM-2026-001)", "GET", "api/batches/?search=FERM-2026-001", V)
    seeded = rb.json()["results"][0]["id"] if rb and rb.json()["results"] else None
    if seeded:
        r = check("simulator from batch readings", "POST", "api/digital-twin/v2/simulate/", V, json={"batch_id": seeded, "model": "extended", "mu_opt": 0.4, "ks": 1.0, "y_xs": 0.1, "alpha": 4.2})
        if r:
            d = r.json()
            rec("simulator uses recorded readings + reports RMSE", d["inputs_source"] == "readings" and d["measured"] and d["fit"]["n_points"] > 5, d["fit"])
    else:
        rec("simulator recorded overlay (skipped: seeded batch FERM-2026-001 not found)", True)

    # ---- AFIE + AI ----
    afie = {"current_temperature": 45, "target_temperature": 30, "current_ph": 5.5, "target_ph": 5.5, "dissolved_oxygen": 45, "elapsed_hours": 0}
    check("afie evaluate (viewer -> 403)", "POST", "api/afie/evaluate/", V, expect=(403,), json=afie)
    r = check("afie evaluate (operator)", "POST", "api/afie/evaluate/", O, json=afie)
    if r:
        rec("afie finds temperature deviation", r.json()["findings_count"] >= 1 and r.json()["overall_status"] != "nominal", r.json())
    check("afie invalid -> 400", "POST", "api/afie/evaluate/", O, expect=(400,), json={**afie, "current_ph": 99})
    ai_body = {
        "organism": "Saccharomyces cerevisiae", "current_temperature": 33, "target_temperature": 30, "current_ph": 5.2, "target_ph": 5.5,
        "dissolved_oxygen": 40, "substrate_concentration": 20, "biomass_concentration": 2.5}
    check("ai recommend (viewer -> 403)", "POST", "api/ai/recommend/", V, expect=(403,), json=ai_body)
    r = check("ai recommend (operator)", "POST", "api/ai/recommend/", O, timeout=120, json=ai_body)
    if r:
        rec("ai response has source/risk/recommendations", all(k in r.json() for k in ("source", "risk_level", "recommendations")), list(r.json()))
        if r.json().get("source") == "fallback":
            rec("ai fallback makes no numeric gain claim", r.json().get("predicted_yield_gain_pct") is None, r.json().get("predicted_yield_gain_pct"))

    # ---- alerts ----
    r = check("alerts list", "GET", "api/alerts/", V)
    alerts = r.json()["results"] if r else []
    check("alerts filter severity", "GET", "api/alerts/?severity=critical", V)
    check("alerts filter invalid -> 400", "GET", "api/alerts/?severity=bogus", V, expect=(400,))
    r = check("alerts unread-count", "GET", "api/alerts/unread-count/", V)
    unread0 = r.json()["unread_count"] if r else None
    # AFIE with create_alerts makes a fresh alert we can mark read (does not touch the seeded ones)
    r = check("afie create_alerts=true (operator)", "POST", "api/afie/evaluate/", O, json={**afie, "create_alerts": True})
    r = check("alerts after afie", "GET", "api/alerts/", O)
    fresh = [a for a in (r.json()["results"] if r else []) if not a["is_read"]]
    if fresh:
        aid = fresh[0]["id"]
        check("alert mark-read forbidden for viewer (403)", "POST", f"api/alerts/{aid}/mark-read/", V, expect=(403,))
        r = check("alert mark-read (operator)", "POST", f"api/alerts/{aid}/mark-read/", O)
        rec("alert is_read true", bool(r) and r.json()["is_read"] is True)
        r = check("unread-count after mark-read", "GET", "api/alerts/unread-count/", V)
        rec("unread count is a number", bool(r) and isinstance(r.json()["unread_count"], int))
    else:
        rec("alert mark-read (no unread alert available)", False, "no unread alerts after create_alerts")

    # ---- logout ----
    check("logout (viewer)", "POST", "api/auth/logout/", V, json={"refresh": refresh["viewer"]})
    r, _ = call("POST", "api/auth/refresh/", json={"refresh": refresh["viewer"]})
    rec("refresh token blacklisted after logout (401)", r is not None and r.status_code == 401, getattr(r, "status_code", None))


try:
    main()
finally:
    for bid in created:  # cleanup everything we created
        try:
            tok = S.post(BASE + "api/auth/login/", json={"email": EMAIL["admin"], "password": PASS["admin"]}, timeout=60).json()["access"]
            break
        except Exception:
            tok = None
    else:
        tok = None
    for bid in created:
        if tok:
            r = requests.delete(BASE + f"api/batches/{bid}/", headers={"Authorization": "Bearer " + tok}, timeout=60)
            rec(f"cleanup batch {bid}", r.status_code in (204, 404), r.status_code)

failed = [r for r in results if not r["ok"]]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed against {BASE}")
if args.json:
    with open(args.json, "w", encoding="utf-8") as f:
        json.dump({"base": BASE, "total": len(results), "failed": len(failed), "results": results}, f, indent=2)
sys.exit(1 if failed else 0)
