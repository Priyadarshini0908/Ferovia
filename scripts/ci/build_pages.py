"""Publishes reports into a gh-pages working tree.

  reports/latest/                       replaced every run
  reports/history/build-<run>/          one folder per run (never deleted; oldest dropped only past --max-builds)
  reports/history/index.json            one entry per run
  reports/index.html                    latest link + history table (the site ROOT belongs to the web app, see web/)
Usage: python scripts/ci/build_pages.py --site <gh-pages checkout> --results "Test Results" --run 42 --base-url <PAGES_BASE_URL>
"""
import argparse
import html
import json
import shutil
from pathlib import Path


def copy_report(results: Path, dest: Path):
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for f in ("execution-report.html", "dashboard.html", "trends.html"):
        shutil.copy(results / "HTML" / f, dest / f)
    shutil.copy(results / "Summary" / "summary.md", dest / "summary.md")
    shutil.copy(results / "JSON" / "execution-results.json", dest / "execution-results.json")
    for sub, name in (("Screenshots", "screenshots"), ("Logs", "logs"), ("Excel", "excel")):
        if (results / sub).exists():
            shutil.copytree(results / sub, dest / name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--base-url", default="")
    ap.add_argument("--max-builds", type=int, default=50)
    a = ap.parse_args()
    site, results = Path(a.site), Path(a.results)
    rep = site / "reports"
    copy_report(results, rep / "latest")
    copy_report(results, rep / "history" / f"build-{a.run}")
    (rep / "history").mkdir(parents=True, exist_ok=True)
    new_index = results / "JSON" / "history-index.json"
    history = json.loads(new_index.read_text(encoding="utf-8"))
    # cap folders (index keeps all entries)
    builds = sorted((p for p in (rep / "history").glob("build-*") if p.is_dir()), key=lambda p: int(p.name.split("-")[1]) if p.name.split("-")[1].isdigit() else 0)
    for old in builds[:-a.max_builds]:
        shutil.rmtree(old)
    (rep / "history" / "index.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    base = a.base_url.rstrip("/")
    rows = "".join(
        f"<tr><td><a href='history/build-{html.escape(h['run'])}/execution-report.html'>#{html.escape(h['run'])}</a></td>"
        f"<td>{html.escape(h['date'])}</td><td>{html.escape(h['commit'])}</td><td>{html.escape(h['branch'])}</td>"
        f"<td>{h['executed']}</td><td>{h['passed']}</td><td>{h['failed']}</td><td>{h['skipped']}</td><td>{h['pass_pct']}%</td>"
        f"<td style='color:{'#22c55e' if h['verdict'] == 'PASS' else '#ef4444'}'>{h['verdict']}</td></tr>"
        for h in reversed(history))
    (rep / "index.html").write_text(f"""<!doctype html><html><head><meta charset="utf-8"><title>Ferovia test reports</title>
<style>body{{font-family:Segoe UI,Arial;background:#060d26;color:#f8fafc;padding:24px}}a{{color:#38bdf8}}h1{{color:#2dd4bf}}
table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #24346e;padding:6px 10px;text-align:left}}th{{background:#16224d}}</style></head>
<body><h1>Ferovia Android E2E reports</h1>
<p><a href="../">Ferovia web app</a> | <a href="latest/execution-report.html">Latest execution report</a> |
<a href="latest/dashboard.html">Dashboard</a> | <a href="latest/trends.html">Trends</a>{(' | ' + html.escape(base)) if base else ''}</p>
<h2>History</h2><table><tr><th>Build</th><th>Date</th><th>Commit</th><th>Branch</th><th>Executed</th><th>Passed</th><th>Failed</th><th>Skipped</th><th>Pass %</th><th>Gate</th></tr>{rows}</table>
</body></html>""", encoding="utf-8")
    (site / ".nojekyll").write_text("", encoding="utf-8")
    print(f"published build {a.run}; {len(history)} history entries")


if __name__ == "__main__":
    main()
