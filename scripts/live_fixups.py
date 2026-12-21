"""One-off correction to the LIVE data, checked before it is made. Dry run by default: nothing is changed without --apply.

  batch SCE-001: delete the one impossible lab sample (substrate far above the starting value in a batch run), then show the KPIs.
  batch Check0908: a leftover test row; deleted if it is found (exact code match, and it must be the only match).
  (User #6 is done with `manage.py replace_user_identity`, see the end of the output: the admin API cannot change an e-mail address.)

Credentials come from the environment of YOUR shell, never from a file and never printed:
    set FEROVIA_ADMIN_PASSWORD=...            (FEROVIA_ADMIN_EMAIL defaults to admin@ferovia.local)
    python scripts/live_fixups.py              # dry run: shows what it would do
    python scripts/live_fixups.py --apply      # does it

Take a backup first (the verified dumpdata file). The script refuses to continue if what it finds is not exactly what it expects.
"""
import argparse
import os
import sys

import requests

ap = argparse.ArgumentParser()
ap.add_argument("--base", default=os.getenv("FEROVIA_BASE_URL", "https://ferovia-backend-knl6.onrender.com/"))
ap.add_argument("--apply", action="store_true", help="make the changes (default: dry run)")
ap.add_argument("--batch-code", default="SCE-001")
ap.add_argument("--delete-batch", default="Check0908", help="a leftover test batch to delete (exact code, checked first; use '' to skip)")
args = ap.parse_args()
BASE = args.base.rstrip("/") + "/"
email = os.getenv("FEROVIA_ADMIN_EMAIL", "admin@ferovia.local")
password = os.getenv("FEROVIA_ADMIN_PASSWORD")
if not password:
    sys.exit("Set FEROVIA_ADMIN_PASSWORD in this shell first.")
TOL = 1.0   # g/L of analytical noise (same value as backend/batches/data_checks.py)
mode = "APPLY" if args.apply else "DRY RUN"
print(f"[{mode}] {BASE}")


def call(method, path, token=None, **kw):
    r = requests.request(method, BASE + path, headers={"Authorization": f"Bearer {token}"} if token else {}, timeout=60, **kw)
    if r.status_code >= 400:
        sys.exit(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
    return r.json() if r.content else {}


tok = call("POST", "api/auth/login/", json={"email": email, "password": password})["access"]

# ---- 1. the impossible sample
found = call("GET", "api/batches/", tok, params={"search": args.batch_code})
matches = [b for b in (found.get("results") or found) if b.get("batch_code") == args.batch_code]
if len(matches) != 1:
    sys.exit(f"expected exactly one batch {args.batch_code}, found {len(matches)}")
bid = matches[0]["id"]
rows = call("GET", f"api/batches/{bid}/samples/", tok)
rows = sorted(rows.get("results") or rows, key=lambda s: (s["time_h"], s["id"]))
with_s = [s for s in rows if s.get("substrate_g_l") is not None]
first = with_s[0]
bad = [s for s in with_s[1:] if s["substrate_g_l"] > first["substrate_g_l"] + TOL]
print(f"{args.batch_code}: {len(rows)} samples, starting substrate {first['substrate_g_l']:g} g/L")
before = (call("GET", f"api/batches/{bid}/kpis/", tok).get("kpis") or {})
print("  KPIs before:", {k: before.get(k) for k in ("titre", "yp_s", "yx_s", "productivity", "duration_h")})
if len(bad) != 1:
    print(f"  expected exactly one impossible sample, found {len(bad)}: nothing deleted" + ("" if not bad else f" ({[(s['id'], s['time_h']) for s in bad]})"))
else:
    s = bad[0]
    print(f"  impossible sample: id {s['id']}, t = {s['time_h']:g} h, substrate {s['substrate_g_l']:g} g/L, product {s.get('product_g_l')}")
    if args.apply:
        call("DELETE", f"api/batches/{bid}/samples/{s['id']}/", tok)
        after = (call("GET", f"api/batches/{bid}/kpis/", tok).get("kpis") or {})
        print("  deleted. KPIs after:", {k: after.get(k) for k in ("titre", "yp_s", "yx_s", "productivity", "duration_h")})
        if after.get("yp_s") is None or after.get("yx_s") is None:
            print("  WARNING: Yp/s or Yx/s is still empty: check the remaining samples")
    else:
        print("  (dry run) would delete it")

# ---- 2. the leftover test batch (exact code, exactly one match, never a golden/reference run)
if args.delete_batch:
    f2 = call("GET", "api/batches/", tok, params={"search": args.delete_batch})
    m2 = [b for b in (f2.get("results") or f2) if b.get("batch_code") == args.delete_batch and not b.get("is_golden")]
    if not m2:
        print(f"\n{args.delete_batch}: not found (already gone)")
    elif len(m2) > 1:
        print(f"\n{args.delete_batch}: {len(m2)} matches, nothing deleted")
    else:
        b2 = m2[0]
        print(f"\n{args.delete_batch}: id {b2['id']}, status {b2.get('status')}, name {b2.get('name')!r}")
        if args.apply:
            call("DELETE", f"api/batches/{b2['id']}/", tok)
            print("  deleted")
        else:
            print("  (dry run) would delete it")

# ---- 3. user #6 is handled by a management command, because the admin API cannot change an e-mail address:
print("\nuser #6 (real e-mail and phone): run   python manage.py replace_user_identity 6 --email user6@ferovia.local --name \"Demo User Six\"   (add --apply to do it)")
print("done" if args.apply else "dry run finished: nothing was changed")
