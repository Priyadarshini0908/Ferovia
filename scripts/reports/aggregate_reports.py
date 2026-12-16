"""Builds "ferovia-all-test-reports" from test artifacts.

Usage (CI):  GH_TOKEN=... GITHUB_REPOSITORY=owner/repo python scripts/reports/aggregate_reports.py --out all-reports
             add --current-run (all-tests.yml) to use only the artifacts of this run; without it, the newest ones on main
Offline:     python scripts/reports/aggregate_reports.py --out all-reports --local <dir with one folder per suite>

Only recorded results are reported. A suite without a usable artifact is "Not executed", never "Passed".
"""
import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
# key: (title, workflow file, artifact name pattern)
SUITES = {
    "login": ("Selenium login-tests.js", "login-tests.yml", r"selenium-login-report"),
    "selenium": ("Selenium (web, Python)", "deploy-and-test.yml", r"selenium-reports-build-\d+"),
    "android": ("Appium (appium-tests)", "android-e2e.yml", r"test-results-merged"),
    "security": ("Security Review", "security-review.yml", r"security-reports"),
    "load": ("Load Test (performance)", "load-test.yml", r"load-test-results"),
}
PASSED, FAILED, SKIPPED, NOT_EXECUTED = "Passed", "Failed", "Skipped", "Not executed"
FILLS = {PASSED: "C6EFCE", FAILED: "FFC7CE", SKIPPED: "D9D9D9", NOT_EXECUTED: "D9D9D9"}
DETAIL_HEAD = ["Test ID", "Module", "Test name", "Description", "Expected", "Actual / error", "Status", "Duration (s)"]
NOT_RECORDED = "Not recorded by this suite"


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def fetch(key: str, dest: Path) -> dict | None:
    """Download the artifact of the newest successful or failed run on main that has one. Returns run info or None."""
    _, workflow, pattern = SUITES[key]
    repo = os.environ["GITHUB_REPOSITORY"]
    runs = json.loads(gh("api", f"repos/{repo}/actions/workflows/{workflow}/runs?branch=main&status=completed&per_page=20"))["workflow_runs"]
    for run in runs:
        if run["conclusion"] not in ("success", "failure"):
            continue
        arts = json.loads(gh("api", f"repos/{repo}/actions/runs/{run['id']}/artifacts?per_page=100"))["artifacts"]
        name = next((a["name"] for a in arts if re.fullmatch(pattern, a["name"]) and not a["expired"]), None)
        if name:
            gh("run", "download", str(run["id"]), "-R", repo, "-n", name, "-D", str(dest))
            return {"date": run["run_started_at"], "commit": run["head_sha"][:7], "url": run["html_url"],
                    "number": run["run_number"], "conclusion": run["conclusion"]}
    return None


def fetch_current(key: str, dest: Path) -> dict | None:
    """Download this run's own artifact for the suite. No artifact means the suite is "Not executed"."""
    pattern = SUITES[key][2]
    repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
    arts = json.loads(gh("api", f"repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100"))["artifacts"]
    name = next((a["name"] for a in arts if re.fullmatch(pattern, a["name"]) and not a["expired"]), None)
    if not name:
        return None
    gh("run", "download", run_id, "-R", repo, "-n", name, "-D", str(dest))
    run = json.loads(gh("api", f"repos/{repo}/actions/runs/{run_id}"))
    return {"date": run["run_started_at"], "commit": run["head_sha"][:7], "url": run["html_url"], "number": run["run_number"]}


# k6 summary numbers for the load sheet
LOAD_HEAD = ["Scenario", "Total requests", "Requests / s (RPS)", "Average (ms)", "Min (ms)", "Max (ms)", "p95 (ms)", "Error %", "Status"]
SCENARIOS = ("baseline", "stress", "spike", "endurance")


def load_metrics(folder: Path) -> list:
    rows = []
    for name in SCENARIOS:
        p = first(folder, f"{name}.json")
        try:
            m = json.loads(p.read_text(encoding="utf-8"))["metrics"]
            d = m["http_req_duration"]
            rows.append([name, m["http_reqs"]["count"], round(m["http_reqs"]["rate"], 2), round(d["avg"], 2), round(d["min"], 2),
                         round(d["max"], 2), round(d["p(95)"], 2), round(100 * m["http_req_failed"]["value"], 2), "Executed"])
        except (AttributeError, KeyError, ValueError):   # no summary file from this run: no numbers
            rows.append([name] + [None] * 7 + [NOT_EXECUTED])
    return rows


def first(folder: Path, pattern: str) -> Path | None:
    found = sorted(folder.rglob(pattern), key=lambda p: len(p.parts))
    return found[0] if found else None


def parse_time(text: str) -> datetime:
    text = text.replace(" UTC", "+00:00").replace("Z", "+00:00")
    d = datetime.fromisoformat(text)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ one parser per suite: (rows, note) ; rows=None -> no results
def selenium_docs() -> dict:
    """Docstrings of the Selenium tests, keyed by (file name, function name)."""
    docs = {}
    for f in (ROOT / "selenium-tests" / "tests").glob("test_*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and ast.get_docstring(node):
                docs[(f.name, node.name)] = ast.get_docstring(node)
    return docs


def selenium(folder: Path, run: dict):
    p = first(folder, "execution-results.json")
    if not p:
        return None, "artifact has no execution-results.json"
    docs, rows = selenium_docs(), []
    for t in json.loads(p.read_text(encoding="utf-8"))["tests"]:
        func = t["name"].split("[")[0]
        status = {"passed": PASSED, "failed": FAILED, "skipped": SKIPPED}.get(t["outcome"], NOT_EXECUTED)
        readable = t["name"].replace("test_", "", 1).replace("_", " ", t["name"].count("_"))
        rows.append([t["id"], t["category"], t["name"], docs.get((t["module"], func), readable), NOT_RECORDED,
                     t.get("reason") or ("As asserted by the test" if status == PASSED else ""), status, t.get("duration")])
    return rows, "Selenium records no expected values; the description is the test's docstring, or its name."


def login(folder: Path, run: dict):
    p = first(folder, "login-results.json")
    if not p:
        return None, "artifact has no login-results.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    rows = [[t["id"], t["module"], t["name"], t["steps"], t["expected"], t["actual"],
             t["status"], t["duration"] if t["status"] != NOT_EXECUTED else None] for t in doc["tests"]]
    return rows, f"Target: {doc['summary']['api']}"


def android(folder: Path, run: dict):
    p = first(folder, "execution-results.json")
    if not p:
        return None, "artifact has no execution-results.json (the report job produced no results)"
    rows = []
    for r in json.loads(p.read_text(encoding="utf-8"))["results"]:
        status = {"Passed": PASSED, "Failed": FAILED, "Skipped": SKIPPED}.get(r["status"], NOT_EXECUTED)
        reason = (r.get("reason") or "").strip()
        actual = r.get("expected", "") if status == PASSED else (reason.splitlines()[-1] if reason else "")
        desc = " | ".join(str(x) for x in (r.get("preconditions"), r.get("steps"), r.get("test_data")) if x) or r.get("name", "")
        rows.append([r["id"], r.get("module", ""), r.get("name", ""), desc, r.get("expected", ""), actual, status,
                     r.get("duration_s") if status in (PASSED, FAILED) else None])
    return rows, ""


def catalogue(folder: Path, run: dict, category: str | None):
    """Rows from catalog-results.json, only if that file was written by this very run (the repo holds an old copy)."""
    p = first(folder, "catalog-results.json")
    if not p:
        return None, "artifact has no catalog-results.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    if parse_time(data["at"]) < parse_time(run["date"]):
        return None, f"catalog-results.json is older than the run ({data['at']}): not results of this run"
    rows = []
    for c in data["cases"]:
        if category and c["cat"] != category:
            continue
        status = {"Passed": PASSED, "Failed": FAILED, "Skipped": SKIPPED}.get(c["status"], NOT_EXECUTED)
        rows.append([c["id"], c["cat"], c["title"], c.get("objective", ""), c.get("expected", ""), c.get("actual", ""), status, None])
    return (rows or None), (f"Target: {data.get('target', 'unknown')}" if rows else "no test cases in the file")


def security(folder: Path, run: dict):
    return catalogue(folder, run, None)


def load(folder: Path, run: dict):
    rows, note = catalogue(folder, run, "Performance")
    if rows is not None:
        note += ". Only the performance cases; the security cases are counted under Security Review."
    return rows, note


PARSERS = {"login": login, "selenium": selenium, "android": android, "security": security, "load": load}


# ------------------------------------------------------------------ copying the suites' own Excel files
def copy_excels(key: str, folder: Path, dest: Path, usable: bool) -> int:
    n = 0
    for x in sorted(folder.rglob("*.xlsx")):
        if x.name == "test-cases.xlsx" and not usable:
            continue          # would be the old committed copy, not a result of this run
        target = dest / key / x.name
        if target.exists():
            continue          # the artifact holds some reports twice
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(x, target)
        n += 1
    return n


# ------------------------------------------------------------------ workbook
def clean(v):
    if isinstance(v, str):
        return ILLEGAL_CHARACTERS_RE.sub("", v)[:32000]
    return v


def append(ws, values):
    ws.append([clean(v) for v in values])
    for cell in ws[ws.max_row]:
        if isinstance(cell.value, str):
            cell.data_type = "s"   # test payloads such as "=1+1" are text, never formulas


def header(ws, names, widths):
    append(ws, names)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def fill(cell, status):
    cell.fill = PatternFill("solid", fgColor=FILLS[status])


def summarise(rows: list) -> dict:
    c = {s: sum(1 for r in rows if r[6] == s) for s in (PASSED, FAILED, SKIPPED, NOT_EXECUTED)}
    executed = c[PASSED] + c[FAILED]
    c["total"] = len(rows)
    c["pass_pct"] = round(100.0 * c[PASSED] / executed, 2) if executed else None
    return c


def build(results: dict, out: Path, metrics: list) -> list:
    wb = Workbook()
    sm = wb.active
    sm.title = "Summary"
    header(sm, ["Suite", "Total", "Passed", "Failed", "Skipped", "Not executed", "Pass %", "Run date (UTC)", "Commit", "Run link", "Note"],
           [26, 9, 9, 9, 9, 14, 9, 22, 10, 62, 90])
    table, totals = [], []
    for key, (title, _, _) in SUITES.items():
        rows, note, run = results[key]
        c = summarise(rows) if rows is not None else None
        line = [title] + ([c["total"], c[PASSED], c[FAILED], c[SKIPPED], c[NOT_EXECUTED], c["pass_pct"] if c["pass_pct"] is not None else "n/a"]
                          if c else [NOT_EXECUTED, 0, 0, 0, NOT_EXECUTED, "n/a"])
        line += [run["date"].replace("T", " ").replace("Z", "") if run else "", run["commit"] if run else "", run["url"] if run else "", note]
        append(sm, line)
        table.append(line)
        if c:
            totals.append(c)
        if run:
            link = sm.cell(sm.max_row, 10)
            link.hyperlink, link.style = run["url"], "Hyperlink"

        ws = wb.create_sheet(title[:31])
        if key == "load":   # the k6 numbers first, then the test cases below them
            header(ws, LOAD_HEAD, [44, 22, 50, 60, 36, 70, 14, 12, 14])
            for m in metrics:
                append(ws, m)
            ws.append([])
            append(ws, DETAIL_HEAD)
            for cell in ws[ws.max_row]:
                cell.font = Font(bold=True)
        else:
            header(ws, DETAIL_HEAD, [44, 22, 50, 60, 36, 70, 14, 12])
        first_case = ws.max_row
        for r in rows if rows is not None else [["-", "-", title, note, "", "", NOT_EXECUTED, None]]:
            append(ws, r)
            fill(ws.cell(ws.max_row, 7), r[6])
        ws.auto_filter.ref = f"A{first_case}:H{ws.max_row}"

    grand = {k: sum(t[k] for t in totals) for k in ("total", PASSED, FAILED, SKIPPED, NOT_EXECUTED)}
    executed = grand[PASSED] + grand[FAILED]
    append(sm, ["Grand total", grand["total"], grand[PASSED], grand[FAILED], grand[SKIPPED], grand[NOT_EXECUTED],
                round(100.0 * grand[PASSED] / executed, 2) if executed else "n/a"])
    for cell in sm[sm.max_row]:
        cell.font = Font(bold=True)
    for row in range(2, sm.max_row + 1):
        for col, status in ((3, PASSED), (4, FAILED), (5, SKIPPED), (6, NOT_EXECUTED)):
            fill(sm.cell(row, col), status)
    sm.auto_filter.ref = f"A1:K{len(SUITES) + 1}"

    chart = BarChart()
    chart.type, chart.grouping, chart.overlap = "col", "stacked", 100
    chart.title, chart.y_axis.title = "Test results by suite", "Test cases"
    chart.add_data(Reference(sm, min_col=3, max_col=6, min_row=1, max_row=len(SUITES) + 1), titles_from_data=True)
    chart.set_categories(Reference(sm, min_col=1, min_row=2, max_row=len(SUITES) + 1))
    for series, color in zip(chart.series, ("2E9E5B", "D64545", "BFBFBF", "808080")):
        series.graphicalProperties.solidFill = color
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.width, chart.height = 24, 9
    sm.add_chart(chart, f"A{sm.max_row + 3}")
    wb.save(out / "Ferovia_Test_Report.xlsx")
    return table


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--local", help="use already downloaded artifacts: <dir>/<suite>/ with a run.json (date, commit, url)")
    ap.add_argument("--current-run", action="store_true", help="use only this GitHub Actions run's artifacts")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(args.local) if args.local else out.parent / (out.name + "-downloads")

    results = {}
    for key in SUITES:
        folder, run, rows, note = work / key, None, None, ("this run produced no artifact for the suite" if args.current_run
                                                           else "no completed run on main with an unexpired artifact")
        try:
            if args.local:
                info = folder / "run.json"
                run = json.loads(info.read_text(encoding="utf-8")) if info.exists() else None
            else:
                run = (fetch_current if args.current_run else fetch)(key, folder)
            if run:
                rows, note = PARSERS[key](folder, run)
                copy_excels(key, folder, out, rows is not None)
        except Exception as exc:  # noqa: BLE001 - one broken suite must not hide the others, and is never counted as passed
            rows, note = None, f"could not read the results: {type(exc).__name__}: {str(exc)[:200]}"
        results[key] = (rows, note, run)

    table = build(results, out, load_metrics(work / "load"))
    lines = ["| Suite | Total | Passed | Failed | Skipped | Not executed | Pass % | Commit |", "|---|---|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join(str(x) for x in (r[:7] + [r[8]])) + " |" for r in table]
    print("\n".join(lines))
    for r in table:
        print(f"{r[0]}: {r[10]}")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("# Ferovia - All Test Reports\n\n" + "\n".join(lines) + "\n")
    if all(rows is None for rows, _, _ in results.values()):
        sys.exit("no suite had readable results")


if __name__ == "__main__":
    main()
