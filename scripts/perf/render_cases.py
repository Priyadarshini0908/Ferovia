"""test-cases.xlsx and catalog-results.json for a load test against Render, from that run's k6 summaries only.

The security catalogue is not run against the live server (it creates accounts' data and sends attack payloads), so a
Render run reports the performance cases alone. Sends no requests. Usage: python render_cases.py <k6 dir> <out dir> <target>
"""
import json
import sys
import time
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

# same service-level targets as scripts/security/run_catalog.py
LIMITS = [("p95 latency", "http_req_duration", "p(95)", 2000, True, "ms"), ("p99 latency", "http_req_duration", "p(99)", 5000, True, "ms"),
          ("average latency", "http_req_duration", "avg", 1000, True, "ms"), ("max latency", "http_req_duration", "max", 15000, True, "ms"),
          ("HTTP failure rate", "http_req_failed", "value", 0.05, True, "ratio"), ("checks pass rate", "checks", "value", 0.95, False, "ratio"),
          ("throughput", "http_reqs", "rate", 1, False, "req/s")]


def cases(k6_dir: Path, target: str) -> list[dict]:
    out = []
    for sc in ("baseline", "stress", "spike", "endurance"):
        f = k6_dir / f"{sc}.json"
        metrics = json.loads(f.read_text(encoding="utf-8")).get("metrics", {}) if f.exists() else None
        for name, key, stat, limit, lower, unit in LIMITS:
            op = "<" if lower else ">="
            c = {"id": f"PERF-{len(out) + 1:03d}", "cat": "Performance", "title": f"k6 {sc}: {name} {op} {limit} {unit}",
                 "objective": f"{sc} load profile meets the service-level target", "expected": f"{name} {op} {limit}"}
            m = (metrics or {}).get(key, {})
            v = m.get(stat, m.get("values", {}).get(stat) if isinstance(m.get("values"), dict) else None)
            if v is None:
                c["status"], c["actual"] = "Not Executed", f"{sc}.json not produced in this run" if metrics is None else f"{key}.{stat} missing"
            else:
                c["status"] = "Passed" if (v < limit if lower else v >= limit) else "Failed"
                c["actual"] = f"{name}={v:.4g} {unit} against {target}"
            out.append(c)
    return out


def main() -> None:
    k6_dir, out, target = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    rows = cases(k6_dir, target)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    at = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    (out / "raw" / "catalog-results.json").write_text(json.dumps({"target": target, "at": at, "cases": rows}, indent=1), encoding="utf-8")
    wb = Workbook()
    ws = wb.active
    ws.title = "Test Cases"
    ws.append(["ID", "Category", "Title", "Objective", "Expected Result", "Status", "Actual / Evidence"])
    for c in rows:
        ws.append([c["id"], c["cat"], c["title"], c["objective"], c["expected"], c["status"], c["actual"]])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
    for letter, width in zip("ABCDEFG", (10, 14, 50, 48, 30, 14, 70)):
        ws.column_dimensions[letter].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(out / "test-cases.xlsx")
    print({s: sum(1 for c in rows if c["status"] == s) for s in ("Passed", "Failed", "Not Executed")})


if __name__ == "__main__":
    main()
