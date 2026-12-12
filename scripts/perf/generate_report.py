"""Build 'Vulnerability Test Results/performance-report.md' from REAL k6 summary exports (load-tests/results/*.json)."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

RES = Path(sys.argv[1] if len(sys.argv) > 1 else "load-tests/results")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "Vulnerability Test Results/performance-report.md")
ENV = sys.argv[3] if len(sys.argv) > 3 else "(not specified)"


# Wall-clock length of each phase (matches load-tests/scenarios.js). k6's per-phase "rate" divides by the WHOLE test
# duration, so throughput is computed here as count / phase length.
PHASE_SECONDS = {"baseline_100vu": 60, "stress_200vu": 50, "stress_500vu": 50, "stress_1000vu": 50,
                 "spike_pre_50vu": 20, "spike_peak_500vu": 34, "spike_recovery_50vu": 30}


def phase_rows(js):
    m, rows = js["metrics"], []
    for k in m:
        if k.startswith("http_req_duration{phase:"):
            ph = k[len("http_req_duration{phase:"):-1]
            d = m[k]
            reqs = m.get(f"http_reqs{{phase:{ph}}}", {})
            fail = m.get(f"http_req_failed{{phase:{ph}}}", {})
            secs = PHASE_SECONDS.get(ph) or 1800 if ph.startswith("endurance") else PHASE_SECONDS.get(ph)
            rows.append(dict(phase=ph, rps=(reqs.get("count", 0) / secs) if secs else reqs.get("rate", 0), count=reqs.get("count", 0), avg=d.get("avg"), mn=d.get("min"), med=d.get("med"),
                             mx=d.get("max"), p95=d.get("p(95)"), p99=d.get("p(99)"), err=100 * fail.get("value", 0)))
    return rows


def fmt(v):
    return "-" if v is None else (f"{v:.0f} ms" if v < 10000 else f"{v / 1000:.1f} s")


sections, seen = [], []
for name, title in (("baseline", "Baseline (100 VUs, 1 min)"), ("stress", "Stress (200 -> 500 -> 1000 VUs)"), ("spike", "Spike (50 -> 500 -> 50 VUs)"), ("endurance", "Endurance (100 VUs)")):
    p = RES / f"{name}.json"
    if not p.exists():
        sections.append(f"## {title}\n**Not executed in this run.**" + (" Runs on workflow_dispatch only (30 min)." if name == "endurance" else "") + "\n")
        continue
    seen.append(name)
    rows = phase_rows(json.loads(p.read_text(encoding="utf-8")))
    t = "| Phase | Requests | Throughput (req/s) | avg | min | median | max | p95 | p99 | Error rate |\n|---|---|---|---|---|---|---|---|---|---|\n"
    t += "\n".join(f"| {r['phase']} | {r['count']} | {r['rps']:.1f} | {fmt(r['avg'])} | {fmt(r['mn'])} | {fmt(r['med'])} | {fmt(r['mx'])} | {fmt(r['p95'])} | {fmt(r['p99'])} | {r['err']:.2f}% |" for r in rows)
    sections.append(f"## {title}\n{t}\n")

best = None
if (RES / "baseline.json").exists():
    r = phase_rows(json.loads((RES / "baseline.json").read_text(encoding="utf-8")))[0]
    best = f"In the baseline, the API handled about **{r['rps']:.0f} requests every second** with 100 simulated users; half of the requests finished within {fmt(r['med'])} and 95% within {fmt(r['p95'])}."
import csv, statistics

def computed_observations():
    out = []
    for name in ("baseline", "stress", "spike", "endurance"):
        p = RES / f"{name}.json"
        if not p.exists():
            continue
        rows = phase_rows(json.loads(p.read_text(encoding="utf-8")))
        for r in rows:
            flag = []
            if r["err"] > 1: flag.append(f"error rate {r['err']:.2f}%")
            if r["p95"] and r["p95"] > 2000: flag.append(f"p95 {fmt(r['p95'])} (> 2 s)")
            out.append(f"- {name}/{r['phase']}: {r['rps']:.1f} req/s, p95 {fmt(r['p95'])}, errors {r['err']:.2f}%" + (f"  **<- {'; '.join(flag)}**" if flag else ""))
    return "\n".join(out) or "- No k6 scenario was executed in this run."


def artillery_md():
    f = RES / "artillery.json"
    if not f.exists():
        return "**Not executed in this run.**", "not executed"
    try:
        a = json.loads(f.read_text(encoding="utf-8"))["aggregate"]
        c, sm, rt = a.get("counters", {}), a.get("summaries", {}), a.get("rates", {})
        rtm = sm.get("http.response_time", {})
        codes = {k.split(".")[-1]: v for k, v in c.items() if k.startswith("http.codes.")}
        errs = {k: v for k, v in c.items() if k.startswith("errors.")}
        return (f"| Requests | Request rate | Response time mean / median / p95 / p99 / max (ms) | HTTP codes | VUs created / failed | Errors |\n|---|---|---|---|---|---|\n"
                f"| {c.get('http.requests', 0)} | {rt.get('http.request_rate', '-')} /s | {rtm.get('mean', '-')} / {rtm.get('median', '-')} / {rtm.get('p95', '-')} / {rtm.get('p99', '-')} / {rtm.get('max', '-')} | {codes} | {c.get('vusers.created', 0)} / {c.get('vusers.failed', 0)} | {errs or 'none'} |"), "executed"
    except Exception as e:
        return f"**Executed but the result file could not be parsed:** {e}", "executed (unparsed)"


def jmeter_md():
    f = RES / "jmeter.jtl"
    if not f.exists():
        return "**Not executed in this run.**", "not executed"
    try:
        rows = list(csv.DictReader(f.open(encoding="utf-8")))
        el = sorted(int(r["elapsed"]) for r in rows)
        ts = [int(r["timeStamp"]) for r in rows]
        dur = max(1, (max(ts) - min(ts)) / 1000)
        bad = sum(1 for r in rows if r["success"] != "true")
        pct = lambda q: el[min(len(el) - 1, int(q * len(el)))]
        by = {}
        for r in rows: by.setdefault(r["label"], []).append(int(r["elapsed"]))
        t = ("| Samples | Throughput | avg | median | p95 | p99 | max | Error rate |\n|---|---|---|---|---|---|---|---|\n"
             f"| {len(rows)} | {len(rows) / dur:.1f} req/s | {statistics.mean(el):.0f} ms | {pct(.5)} ms | {pct(.95)} ms | {pct(.99)} ms | {el[-1]} ms | {100 * bad / len(rows):.2f}% |\n\n")
        t += "| Sampler | Samples | avg (ms) |\n|---|---|---|\n" + "\n".join(f"| {k} | {len(v)} | {statistics.mean(v):.0f} |" for k, v in by.items())
        return t, "executed"
    except Exception as e:
        return f"**Executed but the result file could not be parsed:** {e}", "executed (unparsed)"


obs = computed_observations()
art_md, art_state = artillery_md()
jm_md, jm_state = jmeter_md()

now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
OUT.write_text(f"""# Performance Report
Generated {now} from real k6 summary exports (`load-tests/results/*.json`). Nothing here is estimated.

**Test environment:** {ENV}
**Journey per virtual user (VU):** login (10% of iterations) -> list batches -> batch detail -> Digital Twin simulate -> create batch (CI-local/throwaway DB only). Think time 0.2-0.7 s.
**Executed:** k6: {', '.join(seen) or 'nothing'}; Artillery: {art_state}; JMeter: {jm_state}. A tool that did not run in this execution is stated as **not executed** below, never filled in.

## How to read the numbers
- *Throughput (req/s)*: e.g. 120 req/s means the API handled about 120 requests every second.
- *p95 / p99*: 95% / 99% of requests were faster than this value; the slowest 5% / 1% were slower.
- *Error rate*: share of requests that failed (timeouts, 5xx, connection errors). A 0.02% rate means 2 failures in 10,000 requests.

{best or ''}

""" + "\n".join(sections) + f"""
## Key observations (computed from the tables above)
{obs}

## Artillery (journey plan: Vulnerability Test Results/artillery-load-test.yml)
{art_md}

## JMeter (plan: Vulnerability Test Results/jmeter-test-plan.jmx, 100 users / 60 s)
{jm_md}

## Bottlenecks (analysis - hypotheses, not profiled)
- **Password hashing**: Django's default PBKDF2 hasher makes every login CPU-heavy (tens to hundreds of ms of CPU). Under load, login traffic competes with every other request for the same cores.
- **SQLite write lock**: SQLite allows one writer at a time; batch creation under many VUs serialises and surfaces as latency spikes/timeouts.
- **WSGI worker/thread count**: a fixed small pool queues requests when VUs exceed workers; latency grows linearly with queue depth rather than throughput growing.
- **Claude API latency** (only when `ANTHROPIC_API_KEY` is set): the AI endpoint is network-bound on a third party and was not part of these scenarios.
- **Free-tier Render**: sleeping instance (cold start) and shared CPU make Render unsuitable as a load target; do not run heavy tests against it.

## Recommendations
1. Move to PostgreSQL (concurrent writers) before any real production load.
2. Run more gunicorn workers (2-4 x cores) and consider `gthread`; keep the DB connection pool sized to match.
3. Cache the dashboard summary and batch list for a few seconds; add `select_related`/indexes (already used on key paths).
4. Keep PBKDF2 (security) but cap login throttle sensibly; consider an Argon2 hasher tuned for target latency.
5. Add a CDN/static host for photos instead of serving media through the app.
""", encoding="utf-8")
print("wrote", OUT)
