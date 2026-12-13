"""Resolves the Android E2E "tests" input to test-case ids and writes test_ids=... to GITHUB_OUTPUT.

TESTS_INPUT: empty (= whole suite), "failed" (failed and not-run cases of the last full run on main),
or test-case ids separated by commas or spaces. Needs gh and GH_TOKEN for "failed".
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def last_full_failures():
    repo = os.environ["GITHUB_REPOSITORY"]
    runs = json.loads(gh("api", f"repos/{repo}/actions/workflows/android-e2e.yml/runs?branch=main&status=completed&per_page=20"))
    for run in runs["workflow_runs"]:
        arts = json.loads(gh("api", f"repos/{repo}/actions/runs/{run['id']}/artifacts?per_page=100"))["artifacts"]
        if any(a["name"] == "test-results-merged" and not a["expired"] for a in arts):
            with tempfile.TemporaryDirectory() as tmp:
                gh("run", "download", str(run["id"]), "-R", repo, "-n", "test-results-merged", "-D", tmp)
                doc = json.loads(next(Path(tmp).rglob("execution-results.json")).read_text(encoding="utf-8"))
            print(f"failed and not-run cases of run #{run['run_number']}", file=sys.stderr)
            return [r["id"] for r in doc["results"] if r["status"] in ("Failed", "Blocked")]
    sys.exit("no full run with results found")


def main():
    text = os.getenv("TESTS_INPUT", "").strip()
    ids = last_full_failures() if text.lower() == "failed" else [t for t in re.split(r"[,\s]+", text) if t]
    bad = [t for t in ids if not re.fullmatch(r"TC_[A-Z0-9_]+", t)]
    if bad or (text and not ids):
        sys.exit(f"not test-case ids: {bad}" if bad else "nothing to run")
    print(f"selected: {len(ids) or 'whole suite'}", file=sys.stderr)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"test_ids={' '.join(ids)}\n")


if __name__ == "__main__":
    main()
