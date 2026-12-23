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
    """One request. Every failure ends the script with one plain sentence (never a traceback, never the password)."""
    try:
        r = requests.request(method, BASE + path, headers={"Authorization": f"Bearer {token}"} if token else {}, timeout=90, **kw)
    except requests.exceptions.Timeout:
        sys.exit(f"{method} {path}: no answer within 90 s. The free Render server may be waking up: wait a minute and run it again. Nothing was changed by this request.")
    except requests.exceptions.RequestException as e:
        sys.exit(f"{method} {path}: cannot reach {BASE} ({type(e).__name__}). Check your internet connection and the address, then run it again. Nothing was changed by this request.")
    if r.status_code >= 400:
        if path.startswith("api/auth/login") and r.status_code in (400, 401):
            sys.exit(f"Sign-in refused ({r.status_code}): the e-mail or password is wrong for {email}. Check FEROVIA_ADMIN_EMAIL and FEROVIA_ADMIN_PASSWORD in this shell. Nothing was changed.")
        hint = {401: "your sign-in expired or is not valid", 403: "this account is not allowed to do that (it must be an Admin)",
                404: "that record does not exist", 429: "too many requests: wait a minute and run it again"}.get(r.status_code, "the server refused it")
        sys.exit(f"{method} {path} -> {r.status_code}: {hint}. Server said: {r.text[:200]}")
    if not r.content:
        return {}
    try:
        return r.json()
    except ValueError:
        sys.exit(f"{method} {path} -> {r.status_code}, but the answer is not JSON (is {BASE} really the Ferovia backend?): {r.text[:120]!r}")


def items(resp, what):
    """The rows of a list answer, whether it is a plain list or a paged {"results": [...]} (an EMPTY results list is a valid answer)."""
    if isinstance(resp, list):
        rows = resp
    elif isinstance(resp, dict) and isinstance(resp.get("results"), list):
        rows = resp["results"]
    else:
        sys.exit(f"Unexpected answer for {what}: expected a list or a page with 'results', got {type(resp).__name__}: {str(resp)[:150]!r}. Nothing was changed.")
    bad = [r for r in rows if not isinstance(r, dict)]
    if bad:
        sys.exit(f"Unexpected rows for {what}: expected records, got {type(bad[0]).__name__}: {str(bad[0])[:100]!r}. Nothing was changed.")
    return rows


def known_codes():
    return ", ".join(sorted(str(b.get("batch_code")) for b in items(call("GET", "api/batches/", tok), "the batch list"))[:25]) or "(none)"


login = call("POST", "api/auth/login/", json={"email": email, "password": password})
tok = login.get("access") if isinstance(login, dict) else None
if not tok:
    sys.exit("Sign-in answered without an access token: is the address a Ferovia backend? Nothing was changed.")
problems = []

# ---- 1. the impossible sample
found = call("GET", "api/batches/", tok, params={"search": args.batch_code})
matches = [b for b in items(found, "the batch search") if b.get("batch_code") == args.batch_code]
rows = []
if len(matches) != 1:
    problems.append(f"expected exactly one batch {args.batch_code}, found {len(matches)}")
    print(f"{args.batch_code}: NOT FIXED: found {len(matches)} batches with that exact code. Codes on this server: {known_codes()}. "
          f"If it has another code, run again with --batch-code <code>.")
else:
    bid = matches[0]["id"]
    rows = sorted(items(call("GET", f"api/batches/{bid}/samples/", tok), "the samples"), key=lambda s: (s.get("time_h") or 0, s.get("id") or 0))
with_s = [s for s in rows if s.get("substrate_g_l") is not None]
if matches and len(matches) == 1 and not with_s:
    problems.append(f"{args.batch_code} has no samples with a substrate value")
    print(f"{args.batch_code}: NOT FIXED: it has {len(rows)} samples and none has a substrate value, so there is nothing to check.")
    matches = []
if matches:
    first = with_s[0]
    bad = [s for s in with_s[1:] if s["substrate_g_l"] > first["substrate_g_l"] + TOL]
    print(f"{args.batch_code}: {len(rows)} samples, starting substrate {first['substrate_g_l']:g} g/L")
    before = (call("GET", f"api/batches/{bid}/kpis/", tok).get("kpis") or {})
    print("  KPIs before:", {k: before.get(k) for k in ("titre", "yp_s", "yx_s", "productivity", "duration_h")})
if not matches:
    pass
elif len(bad) != 1:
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
    m2 = [b for b in items(f2, "the batch search") if b.get("batch_code") == args.delete_batch and not b.get("is_golden")]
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
if problems:
    sys.exit("FINISHED WITH PROBLEMS: " + "; ".join(problems) + ". Nothing else was touched.")
print("done" if args.apply else "dry run finished: nothing was changed")
