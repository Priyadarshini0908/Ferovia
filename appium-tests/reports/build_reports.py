"""Merge shard results and generate Excel / HTML / JSON / Markdown reports from REAL pytest output.

Usage:
  PYTHONPATH=appium-tests python -m reports.build_reports --shards "Test Results/JSON/shards" --out "Test Results" \
      [--catalog catalog.json] [--history-in history/index.json] [--history-out index.json] [--meta meta.json]
"""
from __future__ import annotations

import argparse
import html
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from reports import gate as gate_mod

ORDER = {"Failed": 0, "Blocked": 1, "Skipped": 2, "Passed": 3}
COLORS = {"Passed": "C6EFCE", "Failed": "FFC7CE", "Skipped": "FFEB9C", "Blocked": "D9D9D9"}


def load_results(shards_dir: Path, catalog_path: Path | None):
    results, shard_meta = [], []
    for p in sorted(shards_dir.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        shard_meta.append({"shard": d["shard"], "duration_s": d["duration_s"], "exit_status": d["exit_status"],
                           "tests": len(d["results"])})
        for r in d["results"]:
            r["shard"] = d["shard"]
            results.append(r)
    if catalog_path and catalog_path.exists():
        seen = {r["id"] for r in results}
        for c in json.loads(catalog_path.read_text(encoding="utf-8")):
            if c["id"] not in seen:
                results.append({**c, "status": "Blocked", "duration_s": 0.0, "screenshot": "", "reruns": 0, "metrics": {},
                                "shard": "-", "reason": "Not executed: no result recorded (shard crashed or was not run)"})
    results.sort(key=lambda r: r["id"])
    return results, shard_meta


def actual_text(r):
    if r["status"] == "Passed":
        return r.get("expected") or "Behaved as expected"
    first = (r.get("reason") or "").strip().splitlines()
    return (first[-1] if first else "") or r["status"]


def write_xlsx(path: Path, sheets: dict[str, tuple[list[str], list[list]]]):
    wb = Workbook()
    wb.remove(wb.active)
    for name, (head, rows) in sheets.items():
        ws = wb.create_sheet(name[:31])
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F2A5A")
        for row in rows:
            ws.append(row)
        for i, h in enumerate(head, 1):
            width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:200] if i - 1 < len(r)])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 60)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for i, h in enumerate(head, 1):
            if h in ("Status", "Pass/Fail"):
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    v = str(row[0].value)
                    if v in COLORS or v.upper() in ("PASS", "FAIL"):
                        row[0].fill = PatternFill("solid", fgColor=COLORS.get(v, "C6EFCE" if v.upper() == "PASS" else "FFC7CE"))
        ws.freeze_panes = "A2"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def per_module(results):
    m = defaultdict(list)
    for r in results:
        m[r["module"]].append(r)
    rows = []
    for name, rs in sorted(m.items()):
        c = gate_mod.counts(rs)
        rows.append((name, c))
    return rows


def esc(s):
    return html.escape(str(s))


CSS = """body{font-family:Segoe UI,Arial,sans-serif;background:#060d26;color:#f8fafc;margin:0;padding:24px}
h1,h2{color:#2dd4bf}a{color:#38bdf8}table{border-collapse:collapse;width:100%;margin:12px 0}
th,td{border:1px solid #24346e;padding:6px 8px;text-align:left;vertical-align:top;font-size:13px}th{background:#16224d}
.card{display:inline-block;background:#0e1738;border:1px solid #24346e;border-radius:10px;padding:12px 18px;margin:4px;min-width:110px}
.card b{display:block;font-size:22px;color:#2dd4bf}.Passed{color:#22c55e}.Failed{color:#ef4444}.Skipped{color:#f59e0b}.Blocked{color:#94a3b8}
.PASS{color:#22c55e}.FAIL{color:#ef4444}pre{white-space:pre-wrap;background:#0e1738;padding:8px;border-radius:6px;font-size:12px}
.bar{height:14px;background:#24346e;border-radius:7px;overflow:hidden;min-width:200px}.bar>i{display:block;height:100%;background:#22c55e}
nav a{margin-right:16px}"""


def page(title, body, nav=True):
    n = '<nav><a href="execution-report.html">Execution report</a><a href="dashboard.html">Dashboard</a><a href="trends.html">Trends</a><a href="../../index.html">All builds</a></nav>' if nav else ""
    return f"<!doctype html><html><head><meta charset='utf-8'><title>{esc(title)}</title><style>{CSS}</style></head><body>{n}<h1>{esc(title)}</h1>{body}</body></html>"


def cards(c, extra=()):
    items = [("Total", c["total"]), ("Executed", c["executed"]), ("Passed", c["passed"]), ("Failed", c["failed"]),
             ("Skipped", c["skipped"]), ("Blocked", c["blocked"]), ("Pass %", c["pass_pct"]), ("Fail %", c["fail_pct"])] + list(extra)
    return "".join(f"<div class='card'>{esc(k)}<b>{esc(v)}</b></div>" for k, v in items)


def trend_svg(history):
    pts = [(h.get("run"), h.get("pass_pct", 0)) for h in history][-50:]
    if len(pts) < 1:
        return "<p>No history yet.</p>"
    w, h, pad = 760, 220, 34
    xs = [pad + i * (w - 2 * pad) / max(len(pts) - 1, 1) for i in range(len(pts))]
    ys = [h - pad - (p[1] / 100.0) * (h - 2 * pad) for p in pts]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    dots = "".join(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='3' fill='#2dd4bf'><title>build {esc(p[0])}: {p[1]}%</title></circle>" for x, y, p in zip(xs, ys, pts))
    grid = "".join(f"<line x1='{pad}' x2='{w - pad}' y1='{h - pad - v / 100 * (h - 2 * pad):.1f}' y2='{h - pad - v / 100 * (h - 2 * pad):.1f}' stroke='#24346e'/>"
                   f"<text x='4' y='{h - pad - v / 100 * (h - 2 * pad) + 4:.1f}' fill='#94a3b8' font-size='11'>{v}%</text>" for v in (0, 50, 95, 100))
    return f"<svg width='{w}' height='{h}' role='img' aria-label='Pass rate trend'>{grid}<polyline fill='none' stroke='#2dd4bf' stroke-width='2' points='{line}'/>{dots}</svg>"


def build(args):
    out = Path(args.out)
    results, shard_meta = load_results(Path(args.shards), Path(args.catalog) if args.catalog else None)
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8")) if args.meta and Path(args.meta).exists() else {}
    infra = meta.get("infra", {})
    verdict = gate_mod.evaluate(results, infra)
    c = verdict["counts"]
    now = datetime.now(timezone.utc)
    run_no = meta.get("run_number") or os.getenv("GITHUB_RUN_NUMBER", "local")
    duration = round(sum(s["duration_s"] for s in shard_meta), 1)
    wall = meta.get("wall_clock_s")

    doc = {"generated_at": now.isoformat(), "run_number": run_no, "meta": meta, "infra": infra, "shards": shard_meta,
           "counts": c, "gate": {"verdict": verdict["verdict"], "reasons": verdict["reasons"]}, "results": results}
    (out / "JSON").mkdir(parents=True, exist_ok=True)
    (out / "JSON" / "execution-results.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---------- history / trends ----------
    history = []
    if args.history_in and Path(args.history_in).exists():
        history = json.loads(Path(args.history_in).read_text(encoding="utf-8"))
    entry = {"run": str(run_no), "date": now.strftime("%Y-%m-%d %H:%M UTC"), "commit": (meta.get("commit") or "")[:7],
             "branch": meta.get("branch", ""), "total": c["total"], "executed": c["executed"], "passed": c["passed"],
             "failed": c["failed"], "skipped": c["skipped"], "blocked": c["blocked"], "pass_pct": c["pass_pct"],
             "verdict": verdict["verdict"]}
    history = [h for h in history if h.get("run") != entry["run"]] + [entry]
    if args.history_out:
        Path(args.history_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.history_out).write_text(json.dumps(history, indent=2), encoding="utf-8")

    # ---------- Excel ----------
    head = ["Test ID", "Module", "Test Name", "Priority", "Critical", "Status", "Execution Time (s)", "Preconditions", "Steps",
            "Test Data", "Expected", "Actual", "Pass/Fail", "Reruns", "Shard"]

    def row(r):
        return [r["id"], r["module"], r["name"], r.get("priority", ""), "Yes" if r.get("critical") else "No", r["status"],
                r["duration_s"], r.get("preconditions", ""), r.get("steps", ""), r.get("test_data", ""), r.get("expected", ""),
                actual_text(r), "PASS" if r["status"] == "Passed" else ("FAIL" if r["status"] == "Failed" else "N/A"),
                r.get("reruns", 0), r.get("shard", "")]
    executed = [r for r in results if r["status"] in ("Passed", "Failed")]
    passed = [r for r in results if r["status"] == "Passed"]
    failed = [r for r in results if r["status"] == "Failed"]
    not_run = [r for r in results if r["status"] in ("Skipped", "Blocked")]
    metrics = [["Total test cases", c["total"]], ["Executed (passed+failed)", c["executed"]], ["Passed", c["passed"]],
               ["Failed", c["failed"]], ["Skipped", c["skipped"]], ["Blocked", c["blocked"]], ["Pass %", c["pass_pct"]],
               ["Fail %", c["fail_pct"]], ["Critical executed", c["critical_executed"]], ["Critical failed", c["critical_failed"]],
               ["Critical fail %", c["critical_fail_pct"]], ["Tests re-run at least once", sum(1 for r in results if r.get("reruns"))],
               ["Sum of shard durations (s)", duration], ["Gate verdict", verdict["verdict"]]]
    defects = [[r["id"], r["module"], r["name"], "High" if r.get("critical") else "Medium", actual_text(r), r.get("screenshot", "")]
               for r in failed]
    pr = [[m, cc["total"], cc["executed"], cc["passed"], cc["failed"], cc["skipped"], cc["blocked"], cc["pass_pct"]]
          for m, cc in per_module(results)]
    # first two sheets: the headline numbers, then every test case (Blocked = never ran)
    summary = [["Total", c["total"]], ["Passed", c["passed"]], ["Failed", c["failed"]], ["Skipped", c["skipped"]],
               ["Not executed", c["blocked"]], ["Pass %", c["pass_pct"]], ["Duration (s, sum of shards)", duration],
               ["Date (UTC)", now.strftime("%Y-%m-%d %H:%M")]]
    details = [[r["id"], r["module"], r["name"], r.get("steps") or r["name"], r.get("expected", ""),
                "" if r["status"] == "Blocked" else actual_text(r),
                "Not executed" if r["status"] == "Blocked" else r["status"], r["duration_s"]] for r in results]
    sheets = {
        "Summary": (["Metric", "Value"], summary),
        "Details": (["ID", "Module", "Name", "Steps", "Expected", "Actual", "Status", "Duration (s)"], details),
        "Executed Test Cases": (head, [row(r) for r in executed]),
        "Passed Tests": (head, [row(r) for r in passed]),
        "Failed Tests": (head, [row(r) for r in failed]),
        "Skipped Tests": (head[:2] + ["Test Name", "Status", "Reason"], [[r["id"], r["module"], r["name"], r["status"], r.get("reason", "")] for r in not_run]),
        "Execution Metrics": (["Metric", "Value"], metrics),
        "Defect Summary": (["Test ID", "Module", "Test Name", "Severity", "Failure", "Screenshot"], defects),
        "Pass Rate Summary": (["Module", "Total", "Executed", "Passed", "Failed", "Skipped", "Blocked", "Pass %"], pr),
    }
    ex = out / "Excel"
    write_xlsx(ex / "Automation_Test_Report.xlsx", sheets)
    write_xlsx(ex / "Passed_Test_Cases.xlsx", {"Passed": (head, [row(r) for r in passed])})
    write_xlsx(ex / "Failed_Test_Cases.xlsx", {"Failed": (head, [row(r) for r in failed])})
    write_xlsx(ex / "Execution_Summary.xlsx", {"Summary": (["Metric", "Value"], metrics), "By Module": sheets["Pass Rate Summary"],
                                              "Shards": (["Shard", "Tests", "Duration (s)", "Exit status"], [[s["shard"], s["tests"], s["duration_s"], s["exit_status"]] for s in shard_meta])})

    # ---------- HTML ----------
    dev = meta.get("device", {})
    info = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in [
        ("Build number", run_no), ("Date", now.strftime("%Y-%m-%d %H:%M UTC")), ("Commit", meta.get("commit", "")),
        ("Branch", meta.get("branch", "")), ("APK version", meta.get("apk_version", "")), ("Device", dev.get("name", "")),
        ("Android version", dev.get("android_version", "")), ("API level", dev.get("api_level", "")),
        ("Sum of shard durations", f"{duration}s"), ("Wall-clock", f"{wall}s" if wall else "n/a")])
    info += (f"<tr><th>Gate verdict</th><td><span class='{verdict['verdict']}'>{verdict['verdict']}</span> "
             f"{esc('; '.join(verdict['reasons']))}</td></tr>")
    fails = ""
    for r in failed + [x for x in results if x["status"] == "Blocked"]:
        shot = f"<br><a href='screenshots/{esc(r['screenshot'])}'><img src='screenshots/{esc(r['screenshot'])}' width='160'></a>" if r.get("screenshot") else ""
        fails += f"<tr><td>{esc(r['id'])}</td><td>{esc(r['module'])}</td><td>{esc(r['name'])}</td><td class='{r['status']}'>{r['status']}</td><td><pre>{esc((r.get('reason') or '')[-1500:])}</pre>{shot}</td></tr>"
    skips = "".join(f"<tr><td>{esc(r['id'])}</td><td>{esc(r['name'])}</td><td>{esc(r.get('reason', ''))}</td></tr>" for r in results if r["status"] == "Skipped")
    allrows = "".join(f"<tr><td>{esc(r['id'])}</td><td>{esc(r['module'])}</td><td>{esc(r['name'])}</td><td>{esc(r.get('priority', ''))}</td><td class='{r['status']}'>{r['status']}</td><td>{r['duration_s']}</td><td>{r.get('reruns', 0)}</td></tr>" for r in results)
    perf = [(r["id"], r["name"], r["metrics"].get("seconds"), r["metrics"].get("threshold_s")) for r in results if r.get("metrics", {}).get("seconds") is not None]
    perf_html = ("<h2>Performance smoke timings</h2><table><tr><th>ID</th><th>Test</th><th>Measured (s)</th><th>Threshold (s)</th></tr>" +
                 "".join(f"<tr><td>{esc(a)}</td><td>{esc(b)}</td><td>{esc(c_)}</td><td>{esc(d)}</td></tr>" for a, b, c_, d in perf) + "</table>") if perf else ""
    body = (cards(c) + f"<h2>Environment</h2><table>{info}</table>"
            f"<h2>Failures &amp; blocked tests</h2><table><tr><th>ID</th><th>Module</th><th>Name</th><th>Status</th><th>Details</th></tr>{fails or '<tr><td colspan=5>None</td></tr>'}</table>"
            f"<h2>Skipped tests</h2><table><tr><th>ID</th><th>Name</th><th>Reason</th></tr>{skips or '<tr><td colspan=3>None</td></tr>'}</table>"
            f"{perf_html}<h2>Pass-rate trend</h2>{trend_svg(history)}"
            f"<h2>All test cases</h2><table><tr><th>ID</th><th>Module</th><th>Name</th><th>Priority</th><th>Status</th><th>Time (s)</th><th>Reruns</th></tr>{allrows}</table>")
    (out / "HTML").mkdir(parents=True, exist_ok=True)
    (out / "HTML" / "execution-report.html").write_text(page("Ferovia Android E2E - Execution Report", body), encoding="utf-8")

    mods = "".join(f"<tr><td>{esc(m)}</td><td>{cc['executed']}</td><td>{cc['passed']}</td><td>{cc['failed']}</td><td>{cc['skipped']}</td><td>{cc['blocked']}</td>"
                   f"<td><div class='bar'><i style='width:{cc['pass_pct']}%'></i></div> {cc['pass_pct']}%</td></tr>" for m, cc in per_module(results))
    top = sorted(per_module(results), key=lambda x: -x[1]["failed"])[:5]
    topf = "".join(f"<li>{esc(m)}: {cc['failed']} failed</li>" for m, cc in top if cc["failed"]) or "<li>No failing modules</li>"
    (out / "HTML" / "dashboard.html").write_text(page("Ferovia Android E2E - Dashboard", cards(c) + "<h2>By module</h2><table><tr><th>Module</th><th>Executed</th><th>Passed</th><th>Failed</th><th>Skipped</th><th>Blocked</th><th>Pass rate</th></tr>" + mods + f"</table><h2>Top failing modules</h2><ul>{topf}</ul>"), encoding="utf-8")
    hrows = "".join(f"<tr><td>{esc(h['run'])}</td><td>{esc(h['date'])}</td><td>{esc(h['commit'])}</td><td>{esc(h['branch'])}</td><td>{h['executed']}</td><td>{h['passed']}</td><td>{h['failed']}</td><td>{h['pass_pct']}%</td><td class='{h['verdict']}'>{h['verdict']}</td></tr>" for h in reversed(history))
    (out / "HTML" / "trends.html").write_text(page("Ferovia Android E2E - Trends", trend_svg(history) + f"<table><tr><th>Build</th><th>Date</th><th>Commit</th><th>Branch</th><th>Executed</th><th>Passed</th><th>Failed</th><th>Pass %</th><th>Gate</th></tr>{hrows}</table>"), encoding="utf-8")

    # ---------- Markdown (summary.md + step summary) ----------
    def lst(rs, fmt, limit=60):
        lines = [fmt(r) for r in rs[:limit]]
        if len(rs) > limit:
            lines.append(f"- ... and {len(rs) - limit} more (see execution-report.html)")
        return "\n".join(lines) or "- None"
    link = meta.get("report_url", "")
    md = f"""# Android Appium E2E Execution Summary

| Field | Value |
|---|---|
| Build Number | {run_no} |
| Execution Date | {now.strftime('%Y-%m-%d %H:%M UTC')} |
| Git Commit | {meta.get('commit', '')} |
| Branch | {meta.get('branch', '')} |
| APK Version | {meta.get('apk_version', '')} |
| Device | {dev.get('name', '')} |
| Android Version | {dev.get('android_version', '')} |
| Total / Executed | {c['total']} / {c['executed']} |
| Passed / Failed | {c['passed']} / {c['failed']} |
| Skipped / Blocked | {c['skipped']} / {c['blocked']} |
| Pass % / Fail % | {c['pass_pct']}% / {c['fail_pct']}% |
| Critical failures | {c['critical_failed']} of {c['critical_executed']} ({c['critical_fail_pct']}%) |
| Duration (sum of shards) | {duration}s |
| **Gate** | **{verdict['verdict']}** {'- ' + '; '.join(verdict['reasons']) if verdict['reasons'] else ''} |

## PASSED TESTS
{lst(passed, lambda r: f"- ✓ {r['id']} - {r['name']}", 400)}

## FAILED TESTS
{lst(failed, lambda r: f"- ✗ {r['id']} - {r['name']} - {actual_text(r)[:160]}")}

## SKIPPED / BLOCKED TESTS
{lst(not_run, lambda r: f"- {r['id']} ({r['status']}) - {(r.get('reason') or '')[:200]}")}

## Top failing modules
{topf.replace('<li>', '- ').replace('</li>', '')}

{('Live report: ' + link) if link else ''}
"""
    (out / "Summary").mkdir(parents=True, exist_ok=True)
    (out / "Summary" / "summary.md").write_text(md, encoding="utf-8")
    (out / "Summary" / "gate.json").write_text(json.dumps({"verdict": verdict["verdict"], "reasons": verdict["reasons"], "counts": c}, indent=2), encoding="utf-8")
    print(json.dumps({"verdict": verdict["verdict"], "reasons": verdict["reasons"], "counts": c}, indent=2))
    return 0 if verdict["verdict"] == "PASS" else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--catalog")
    ap.add_argument("--meta")
    ap.add_argument("--history-in")
    ap.add_argument("--history-out")
    args = ap.parse_args()
    raise SystemExit(build(args))


if __name__ == "__main__":
    main()
