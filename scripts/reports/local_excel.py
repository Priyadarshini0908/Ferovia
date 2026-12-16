"""Excel report (Summary + Details) and totals for run_tests.ps1. Only recorded results are used.

  python local_excel.py junit  <junit.xml>    <out.xlsx> <suite name> <target>
  python local_excel.py smoke  <smoke.json>   <out.xlsx> <suite name> <target>
  python local_excel.py totals <results.json>            (login-results.json or an Appium shard: print totals only)
"""
import json
import sys
import time
import xml.etree.ElementTree as ET


def from_junit(path):
    rows = {}   # a retried test is listed more than once: keep one row each, and keep the failure if any attempt failed
    rank = {"Passed": 0, "Skipped": 1, "Failed": 2}
    for c in ET.parse(path).getroot().iter("testcase"):
        bad = c.find("failure") if c.find("failure") is not None else c.find("error")
        skip = c.find("skipped")
        status = "Failed" if bad is not None else "Skipped" if skip is not None else "Passed"
        node = bad if bad is not None else skip
        key = (c.get("classname", ""), c.get("name", ""))
        if key not in rows or rank[status] >= rank[rows[key][2]]:
            rows[key] = [*key, status, float(c.get("time") or 0), (node.get("message") or "")[:1000] if node is not None else ""]
    return list(rows.values())


def from_smoke(path):
    with open(path, encoding="utf-8") as f:
        return [["smoke", r["check"], "Passed" if r["ok"] else "Failed", "", "" if r["ok"] else r["detail"]]
                for r in json.load(f)["results"]]


def totals(statuses):
    p, f = statuses.count("passed"), statuses.count("failed")
    n = statuses.count("blocked") + statuses.count("not executed")   # never ran (e.g. the phone disconnected)
    s = len(statuses) - p - f - n
    print(f"\n  PASSED: {p}   FAILED: {f}   SKIPPED: {s}" + (f"   NOT RUN: {n}" if n else "") + f"   (total {len(statuses)})")
    return p, f, s


def write(path, suite, target, rows):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    p, f, s = totals([r[2].lower() for r in rows])
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    for row in (["Metric", "Value"], ["Suite", suite], ["Target", target], ["Total", len(rows)], ["Passed", p], ["Failed", f],
                ["Skipped", s], ["Pass % (of executed)", round(100 * p / (p + f), 2) if p + f else 0],
                ["Date", time.strftime("%Y-%m-%d %H:%M:%S")]):
        ws.append(row)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 24, 70
    d = wb.create_sheet("Details")
    d.append(["Module", "Test", "Result", "Duration (s)", "Message"])
    for row in rows:
        d.append(row)
        d.cell(d.max_row, 3).fill = PatternFill("solid", fgColor={"Passed": "C6EFCE", "Failed": "FFC7CE", "Skipped": "FFEB9C"}[row[2]])
    for col, width in zip("ABCDE", (38, 70, 10, 13, 90)):
        d.column_dimensions[col].width = width
    for sheet in (ws, d):
        for c in sheet[1]:
            c.font = Font(bold=True)
        sheet.freeze_panes = "A2"
    wb.save(path)


if __name__ == "__main__":
    kind = sys.argv[1]
    if kind == "totals":
        with open(sys.argv[2], encoding="utf-8") as fh:
            data = json.load(fh)
        totals([str(t.get("status") or t.get("result") or "").lower() for t in data.get("results") or data.get("tests") or []])
    else:
        rows = (from_junit if kind == "junit" else from_smoke)(sys.argv[2])
        if not rows:
            sys.exit("no results recorded")
        write(sys.argv[3], sys.argv[4], sys.argv[5], rows)
