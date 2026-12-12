"""Log in once per role against the live backend and write tokens.json (never uploaded as an artifact).
Avoids hitting the login throttle (10/min) when several test workers start together."""
import json, os, sys, time
import requests
from helpers import API_URL, CREDS

out = {}
for role, (email, pw) in CREDS.items():
    if not pw:
        print(f"no password for {role}: its tests will be Skipped"); continue
    for attempt in range(6):
        try:
            r = requests.post(API_URL + "api/auth/login/", json={"email": email, "password": pw}, timeout=90)
        except requests.RequestException as e:
            print(role, "login error", e); time.sleep(10); continue
        if r.status_code == 200:
            d = r.json(); out[role] = {"access": d["access"], "refresh": d["refresh"], "user": d.get("user")}; print(role, "ok"); break
        if r.status_code == 429: time.sleep(20); continue
        print(role, "login failed", r.status_code); break
json.dump(out, open(os.path.join(os.path.dirname(__file__), "tokens.json"), "w"))
sys.exit(0)
