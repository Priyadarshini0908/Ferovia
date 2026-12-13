"""Pass/fail gate (implemented as code, never by hand).

FAIL if: emulator startup fails OR APK install fails OR Appium startup fails
         OR >5% of executed critical tests fail OR overall pass % < 95%.
Pass % = passed / executed, where executed = passed + failed. Skipped/Blocked are never counted as passed.
"""
from __future__ import annotations

CRITICAL_FAIL_MAX_PCT = 5.0
PASS_MIN_PCT = 95.0


def counts(results: list[dict]) -> dict:
    c = {"total": len(results)}
    for s in ("Passed", "Failed", "Skipped", "Blocked"):
        c[s.lower()] = sum(1 for r in results if r["status"] == s)
    c["executed"] = c["passed"] + c["failed"]
    c["pass_pct"] = round(100.0 * c["passed"] / c["executed"], 2) if c["executed"] else 0.0
    c["fail_pct"] = round(100.0 * c["failed"] / c["executed"], 2) if c["executed"] else 0.0
    crit = [r for r in results if r.get("critical") and r["status"] in ("Passed", "Failed")]
    c["critical_executed"] = len(crit)
    c["critical_failed"] = sum(1 for r in crit if r["status"] == "Failed")
    c["critical_fail_pct"] = round(100.0 * c["critical_failed"] / len(crit), 2) if crit else 0.0
    return c


def evaluate(results: list[dict], infra: dict[str, bool] | None = None) -> dict:
    infra = infra or {}
    c = counts(results)
    reasons = []
    for key, label in (("emulator", "Emulator startup failed"), ("apk_install", "APK install failed"),
                       ("appium", "Appium startup failed")):
        if infra.get(key) is False:
            reasons.append(label)
    if c["executed"] == 0:
        reasons.append("No tests executed")
    if c["critical_fail_pct"] > CRITICAL_FAIL_MAX_PCT:
        reasons.append(f"Critical failures {c['critical_fail_pct']}% > {CRITICAL_FAIL_MAX_PCT}%")
    if c["executed"] and c["pass_pct"] < PASS_MIN_PCT:
        reasons.append(f"Pass rate {c['pass_pct']}% < {PASS_MIN_PCT}%")
    return {"verdict": "FAIL" if reasons else "PASS", "reasons": reasons, "counts": c}


if __name__ == "__main__":  # PYTHONPATH=appium-tests python -m reports.gate <execution-results.json>
    import json
    import sys
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    out = evaluate(data["results"], data.get("infra"))
    print(json.dumps(out, indent=2))
    sys.exit(0 if out["verdict"] == "PASS" else 1)
