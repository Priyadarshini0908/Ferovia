"""Turn results/raw/*.jsonl into the Excel / HTML / JSON / Markdown reports. Only real recorded outcomes are used."""
import glob, html, json, os, shutil, sys, time
from collections import Counter, OrderedDict, defaultdict
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
OUT = os.path.join(HERE, "report-out")
BUILD = os.environ.get("BUILD_NUMBER", "local")
SHA = os.environ.get("GITHUB_SHA", "")[:7]
URL = os.environ.get("BASE_URL", "")
HIST = os.environ.get("HISTORY_FILE", os.path.join(OUT, "history.json"))
DEPLOY = os.environ.get("DEPLOY_STATUS", "not recorded")

recs = OrderedDict()
for f in sorted(glob.glob(os.path.join(RES, "raw", "*.jsonl"))):
    for line in open(f, encoding="utf8"):
        r = json.loads(line); recs[r["id"]] = r          # last attempt wins (retry once)
rows = list(recs.values())
if not rows:
    print("no results recorded"); sys.exit(2)

for sub in ("Excel", "HTML", "JSON", "Logs", "Screenshots", "Summary"):
    os.makedirs(os.path.join(OUT, sub), exist_ok=True)
for kind in ("screenshots", "logs"):
    src = os.path.join(RES, kind)
    if os.path.isdir(src):
        shutil.copytree(src, os.path.join(OUT, "Screenshots" if kind == "screenshots" else "Logs"), dirs_exist_ok=True)

P = [r for r in rows if r["outcome"] == "passed"]; F = [r for r in rows if r["outcome"] == "failed"]; S = [r for r in rows if r["outcome"] == "skipped"]
executed = len(P) + len(F)
crit = [r for r in rows if r["critical"] and r["outcome"] != "skipped"]; crit_fail = [r for r in crit if r["outcome"] == "failed"]
dur = round(sum(r["duration"] for r in rows), 1)
rate = round(100 * len(P) / executed, 2) if executed else 0.0
crit_fail_pct = round(100 * len(crit_fail) / len(crit), 2) if crit else 0.0
cats = defaultdict(Counter)
for r in rows: cats[r["category"]][r["outcome"]] += 1
reruns = sum(1 for r in rows if r.get("rerun"))
metrics = OrderedDict([("Build", BUILD), ("Commit", SHA), ("Target URL", URL), ("Deployment", DEPLOY), ("Total test cases", len(rows)), ("Executed", executed),
                       ("Passed", len(P)), ("Failed", len(F)), ("Skipped / Not executed", len(S)), ("Pass rate % (of executed)", rate),
                       ("Critical tests executed", len(crit)), ("Critical tests failed", len(crit_fail)), ("Critical failure %", crit_fail_pct),
                       ("Tests that needed a retry", reruns), ("Total test time (s, summed over workers)", dur),
                       ("Generated (UTC)", time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()))])
open(os.path.join(OUT, "JSON", "execution-results.json"), "w").write(json.dumps({"metrics": metrics, "categories": {k: dict(v) for k, v in cats.items()}, "tests": rows}, indent=1))
shutil.copy(os.path.join(OUT, "JSON", "execution-results.json"), os.path.join(OUT, "execution-results.json"))

HDR = ["ID", "Test name", "Category", "Module", "Critical", "Result", "Duration (s)", "Reason / error", "Screenshot", "Console log"]
def line(r): return [r["id"], r["name"], r["category"], r["module"], "Yes" if r["critical"] else "No", r["outcome"].upper() if r["outcome"] != "skipped" else "SKIPPED (Not Executed)",
                     r["duration"], r["reason"], r["screenshot"], r["console_log"]]
def sheet(wb, title, header, data, first=False):
    ws = wb.active if first else wb.create_sheet(); ws.title = title; ws.append(header)
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3A5F"); c.alignment = Alignment(wrap_text=True)
    for d in data: ws.append(d)
    for i, h in enumerate(header, 1):
        ws.column_dimensions[get_column_letter(i)].width = min(70, max(12, max([len(str(h))] + [len(str(x[i - 1])) for x in data[:200] if len(x) >= i]) + 2))
    ws.freeze_panes = "A2"; return ws
def defects():
    g = defaultdict(list)
    for r in F: g[(r["reason"] or "unknown")[:120]].append(r)
    return [[i + 1, k, "High" if any(x["critical"] for x in v) else "Medium", len(v), ", ".join(sorted({x["category"] for x in v})), "; ".join(x["name"] for x in v[:5]), "Open"]
            for i, (k, v) in enumerate(sorted(g.items(), key=lambda kv: -len(kv[1])))]
DH = ["#", "Failure reason", "Severity", "Count", "Categories", "Example tests", "Status"]
MH = ["Metric", "Value"]
wb = Workbook()
sheet(wb, "Executed", HDR, [line(r) for r in rows if r["outcome"] != "skipped"], True)
sheet(wb, "Passed", HDR, [line(r) for r in P]); sheet(wb, "Failed", HDR, [line(r) for r in F]); sheet(wb, "Skipped", HDR, [line(r) for r in S])
sheet(wb, "Execution Metrics", MH, [[k, v] for k, v in metrics.items()] + [[], ["Category", "Passed / Failed / Skipped"]] + [[k, f"{v['passed']} / {v['failed']} / {v['skipped']}"] for k, v in sorted(cats.items())])
sheet(wb, "Defect Summary", DH, defects() or [["–", "No failures recorded in this run", "–", 0, "–", "–", "–"]])
wb.save(os.path.join(OUT, "Excel", "Automation_Test_Report.xlsx"))
for name, data in (("Failed_Test_Cases.xlsx", F), ("Passed_Test_Cases.xlsx", P)):
    w = Workbook(); sheet(w, name[:-5][:31], HDR, [line(r) for r in data], True); w.save(os.path.join(OUT, "Excel", name))
w = Workbook(); sheet(w, "Summary", MH, [[k, v] for k, v in metrics.items()], True)
sheet(w, "By category", ["Category", "Passed", "Failed", "Skipped", "Total"], [[k, v["passed"], v["failed"], v["skipped"], sum(v.values())] for k, v in sorted(cats.items())]); w.save(os.path.join(OUT, "Excel", "Summary_Report.xlsx"))
for n in ("Automation_Test_Report.xlsx", "Failed_Test_Cases.xlsx", "Passed_Test_Cases.xlsx", "Summary_Report.xlsx"): shutil.copy(os.path.join(OUT, "Excel", n), os.path.join(OUT, n))

# history / trend
hist = json.load(open(HIST)) if os.path.exists(HIST) else []
hist = [h for h in hist if str(h.get("build")) != str(BUILD)] + [{"build": BUILD, "date": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "total": len(rows), "passed": len(P), "failed": len(F), "skipped": len(S), "pass_rate": rate}]
hist = hist[-30:]; json.dump(hist, open(os.path.join(OUT, "history.json"), "w"), indent=1)
def trend_svg():
    W, H, pad = 640, 220, 34; n = len(hist)
    pts = [(pad + (i * (W - 2 * pad) / max(1, n - 1)), H - pad - h["pass_rate"] / 100 * (H - 2 * pad)) for i, h in enumerate(hist)]
    grid = "".join(f'<line x1="{pad}" x2="{W-pad}" y1="{H-pad-v/100*(H-2*pad)}" y2="{H-pad-v/100*(H-2*pad)}" stroke="#ddd"/><text x="4" y="{H-pad-v/100*(H-2*pad)+4}" font-size="10">{v}%</text>' for v in (0, 50, 100))
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#1F3A5F"><title>build {h["build"]}: {h["pass_rate"]}% ({h["passed"]}/{h["passed"]+h["failed"]})</title></circle>' for (x, y), h in zip(pts, hist))
    lab = "".join(f'<text x="{x:.0f}" y="{H-12}" font-size="10" text-anchor="middle">#{h["build"]}</text>' for (x, y), h in zip(pts, hist) if n <= 12 or h is hist[-1])
    return f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Pass-rate trend">{grid}<polyline fill="none" stroke="#1F3A5F" stroke-width="2" points="{poly}"/>{dots}{lab}</svg>'
def bar(p, f, s):
    t = max(1, p + f + s); return f'<div style="display:flex;height:14px;border-radius:7px;overflow:hidden;min-width:160px"><div style="width:{100*p/t}%;background:#2e9e5b"></div><div style="width:{100*f/t}%;background:#d64545"></div><div style="width:{100*s/t}%;background:#aaa"></div></div>'
CSS = "body{font-family:system-ui,Segoe UI,Arial;margin:24px;color:#14213d}h1{margin-bottom:0}.k{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}.c{border:1px solid #dde;border-radius:10px;padding:12px 18px;min-width:130px}.c b{font-size:26px;display:block}table{border-collapse:collapse;width:100%;font-size:13px}td,th{border:1px solid #dde;padding:5px 8px;text-align:left;vertical-align:top}th{background:#1F3A5F;color:#fff}.pass{color:#2e9e5b}.failed{color:#d64545;font-weight:600}.skipped{color:#888}"
cards = "".join(f'<div class="c"><b>{v}</b>{k}</div>' for k, v in [("Total", len(rows)), ("Executed", executed), ("Passed", len(P)), ("Failed", len(F)), ("Skipped / not executed", len(S)), ("Pass rate", f"{rate}%"), ("Critical failed", f"{len(crit_fail)}/{len(crit)}")])
def ev(r):
    return f'<a href="../Screenshots/{os.path.basename(r["screenshot"])}">screenshot</a>' if r["screenshot"] else ""
def trs(data): return "".join(f'<tr><td>{html.escape(r["id"].split("::")[-1])}</td><td>{html.escape(r["category"])}</td><td>{"critical" if r["critical"] else ""}</td><td class="{r["outcome"]}">{r["outcome"]}</td><td>{r["duration"]}</td><td>{html.escape(r["reason"])}</td><td>{ev(r)}</td></tr>' for r in data)
catrows = "".join(f'<tr><td>{html.escape(k)}</td><td>{v["passed"]}</td><td>{v["failed"]}</td><td>{v["skipped"]}</td><td>{bar(v["passed"], v["failed"], v["skipped"])}</td></tr>' for k, v in sorted(cats.items()))
head = f'<!doctype html><meta charset=utf-8><title>Ferovia Selenium report #{BUILD}</title><style>{CSS}</style>'
sub = f'<p>Build #{BUILD} · commit {SHA} · target {html.escape(URL)} · deployment: {html.escape(DEPLOY)} · {metrics["Generated (UTC)"]} UTC</p>'
open(os.path.join(OUT, "HTML", "execution-report.html"), "w", encoding="utf8").write(head + f'<h1>Selenium execution report</h1>{sub}<div class=k>{cards}</div><h2>By category</h2><table><tr><th>Category<th>Passed<th>Failed<th>Skipped<th></tr>{catrows}</table><h2>All tests</h2><table><tr><th>Test<th>Category<th>Critical<th>Result<th>s<th>Reason<th>Evidence</tr>{trs(rows)}</table>')
open(os.path.join(OUT, "HTML", "dashboard.html"), "w", encoding="utf8").write(head + f'<h1>Ferovia web test dashboard</h1>{sub}<div class=k>{cards}</div><h2>Pass-rate trend (last {len(hist)} builds)</h2>{trend_svg()}<h2>By category</h2><table><tr><th>Category<th>Passed<th>Failed<th>Skipped<th></tr>{catrows}</table><h2>Failures</h2><table><tr><th>Test<th>Category<th>Critical<th>Result<th>s<th>Reason<th>Evidence</tr>{trs(F) or "<tr><td colspan=7>No failures in this run</td></tr>"}</table><p><a href="execution-report.html">Full execution report</a></p>')
for n in ("execution-report.html", "dashboard.html"): shutil.copy(os.path.join(OUT, "HTML", n), os.path.join(OUT, n))

md = f"""# Selenium test summary (build #{BUILD}, commit {SHA})

Target: {URL} · Deployment: {DEPLOY}

| Metric | Value |
|---|---|
| Total test cases | {len(rows)} |
| Executed | {executed} |
| Passed | {len(P)} |
| Failed | {len(F)} |
| Skipped / Not executed | {len(S)} |
| Pass rate (of executed) | {rate}% |
| Critical failed | {len(crit_fail)} of {len(crit)} ({crit_fail_pct}%) |
| Retried once | {reruns} |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
""" + "".join(f"| {k} | {v['passed']} | {v['failed']} | {v['skipped']} |\n" for k, v in sorted(cats.items()))
if F: md += "\n## Failed tests\n" + "".join(f"- `{r['name']}` ({r['category']}{', critical' if r['critical'] else ''}): {r['reason']}\n" for r in F[:60])
if S: md += "\n## Skipped (Not Executed)\n" + "".join(f"- {k}: {v} test(s)\n" for k, v in Counter((r['reason'] or 'no reason recorded')[:100] for r in S).most_common(10))
open(os.path.join(OUT, "Summary", "summary.md"), "w", encoding="utf8").write(md); shutil.copy(os.path.join(OUT, "Summary", "summary.md"), os.path.join(OUT, "summary.md"))
open(os.path.join(OUT, "gate.json"), "w").write(json.dumps({"critical_total": len(crit), "critical_failed": len(crit_fail), "critical_failed_pct": crit_fail_pct, "pass_rate": rate, "executed": executed}))
print(json.dumps(dict(metrics))); sys.exit(1 if crit_fail_pct > 5 else 0)
