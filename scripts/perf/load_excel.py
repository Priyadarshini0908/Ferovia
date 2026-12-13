"""load-test-report.xlsx from the k6 summary files of this run. Usage: python load_excel.py <k6 dir> <out.xlsx> <target>

The first sheet is the baseline scenario (100 virtual users for 1 minute). A scenario without a summary file is
"Not executed"; no number is ever filled in for it.
"""
import json
import sys
import time
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

SCENARIOS = {"baseline": "100 VUs for 1 minute", "stress": "ramp to 200, 500 and 1000 VUs",
             "spike": "50 to 500 VUs and back", "endurance": "100 VUs, 30 minutes"}
HEAD = ["Scenario", "Load", "Total requests", "Requests / s", "Average (ms)", "Min (ms)", "Max (ms)", "p95 (ms)", "Error %", "Status"]


def measure(path: Path):
    m = json.loads(path.read_text(encoding="utf-8"))["metrics"]
    d = m["http_req_duration"]
    return [m["http_reqs"]["count"], round(m["http_reqs"]["rate"], 2), round(d["avg"], 2), round(d["min"], 2),
            round(d["max"], 2), round(d["p(95)"], 2), round(100 * m["http_req_failed"]["value"], 2)]


def style(ws, widths):
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
    for i, w in enumerate(widths):
        ws.column_dimensions["ABCDEFGHIJ"[i]].width = w
    ws.freeze_panes = "A2"


def main() -> None:
    k6, out, target = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    rows = []
    for name, load in SCENARIOS.items():
        f = k6 / f"{name}.json"
        rows.append([name, load] + (measure(f) + ["Executed"] if f.exists() else [None] * 7 + ["Not executed"]))

    wb = Workbook()
    ws = wb.active
    ws.title = "Baseline"
    ws.append(["Metric", "Value"])
    base = rows[0]
    ws.append(["Scenario", "baseline: 100 virtual users for 1 minute"])
    for label, value in zip(HEAD[2:9], base[2:9]):
        ws.append([label, "Not executed" if value is None else value])
    ws.append(["Target", target])
    ws.append(["Report date (UTC)", time.strftime("%Y-%m-%d %H:%M", time.gmtime())])
    style(ws, [24, 44])

    every = wb.create_sheet("All scenarios")
    every.append(HEAD)
    for r in rows:
        every.append(r)
    style(every, [14, 32, 16, 14, 14, 12, 12, 12, 10, 14])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    for r in rows:
        print(dict(zip(HEAD, r)))


if __name__ == "__main__":
    main()
