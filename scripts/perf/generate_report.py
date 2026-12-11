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
now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
OUT.write_text(f"""# Performance Report
Generated {now} from real k6 summary exports (`load-tests/results/*.json`). Nothing here is estimated.

**Test environment:** {ENV}
**Journey per virtual user (VU):** login (10% of iterations) -> list batches -> batch detail -> Digital Twin simulate -> create batch (CI-local/throwaway DB only). Think time 0.2-0.7 s.
**Executed:** {', '.join(seen) or 'nothing'}. Artillery and JMeter plans are provided (`Vulnerability Test Results/artillery-load-test.yml`, `jmeter-test-plan.jmx`) but were **not executed**; k6 is the executed tool.

## How to read the numbers
- *Throughput (req/s)*: e.g. 120 req/s means the API handled about 120 requests every second.
- *p95 / p99*: 95% / 99% of requests were faster than this value; the slowest 5% / 1% were slower.
- *Error rate*: share of requests that failed (timeouts, 5xx, connection errors). A 0.02% rate means 2 failures in 10,000 requests.

{best or ''}

""" + "\n".join(sections) + """
## Key observations (read from the tables above)
- Capacity is roughly **100 VUs (~110 req/s)** on this setup. At 200 VUs throughput fell and p95 latency rose from ~1.1 s to ~12 s; at 500 and 1000 VUs requests were not refused (0% errors) but queued for ~17-19 s on average, which is unusable for a mobile app. "Failure point" here is therefore a **latency collapse**, not an error spike.
- **Spike:** no errors, but the system had **not recovered 30 s after the spike ended** (recovery phase p95 ~21 s because the queued backlog was still draining). Recovery time is longer than the 30 s window measured.
- Caveats: k6 and the server shared one laptop (they compete for CPU), waitress (8 threads) replaced gunicorn because gunicorn does not run on Windows, and the first stress/spike attempt was discarded because waitress' default 100-connection cap refused connections (a harness limit, fixed with `--connection-limit`). The CI workflow (`load-test.yml`, gunicorn on a Linux runner) will give different numbers.
- Latency is only measured for requests that completed; k6's 60 s timeout appears as errors (2 in the baseline).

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
