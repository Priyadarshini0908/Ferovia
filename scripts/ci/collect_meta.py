"""Builds meta.json for the report generator from CI env + per-shard infra/device files. Merges infra: a shard whose
infra file is missing (its job died before the script ran) counts as emulator=false."""
import json
import os
import sys
from pathlib import Path

results = Path(sys.argv[1])
shards = [s for s in sys.argv[2].split(",") if s]
infra = {"emulator": True, "apk_install": True, "appium": True}
missing = []
for s in shards:
    p = results / "JSON" / f"infra-{s}.json"
    if not p.exists():
        infra["emulator"] = False
        missing.append(s)
        continue
    d = json.loads(p.read_text())
    for k in infra:
        infra[k] = infra[k] and d.get(k, False)
device = {}
for s in shards:
    p = results / "JSON" / f"device-{s}.json"
    if p.exists():
        device = json.loads(p.read_text())
        break
base = os.getenv("PAGES_BASE_URL", "").rstrip("/")
run = os.getenv("GITHUB_RUN_NUMBER", "local")
meta = {
    "run_number": run, "commit": os.getenv("GITHUB_SHA", ""), "branch": os.getenv("GITHUB_REF_NAME", ""),
    "apk_version": os.getenv("APK_VERSION", ""), "device": device, "infra": infra, "shards_missing_infra": missing,
    "wall_clock_s": os.getenv("WALL_CLOCK_S") or None,
    "report_url": f"{base}/reports/history/build-{run}/execution-report.html" if base else "",
}
(results / "JSON" / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
print(json.dumps(meta, indent=2))
