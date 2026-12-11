// Ferovia load tests. SCENARIO=baseline|stress|spike|endurance. Target from TARGET_URL (default: local backend).
// Journey per iteration: login (10% of iterations), list batches, batch detail, digital-twin simulate, [create batch if WRITE=1].
import http from 'k6/http';
import { check, sleep } from 'k6';
import { BASE, login, authHeaders, journey } from './common.js';

const S = __ENV.SCENARIO || 'baseline';

function phases() {
  switch (S) {
    case 'baseline':
      return [{ name: 'baseline_100vu', exec: 'steady', executor: 'constant-vus', vus: 100, duration: '1m' }];
    case 'stress': {
      const out = []; let t = 0;
      for (const v of [200, 500, 1000]) {
        out.push({ name: `stress_${v}vu`, exec: 'steady', executor: 'ramping-vus', startVUs: 0, startTime: `${t}s`,
          stages: [{ duration: '15s', target: v }, { duration: '30s', target: v }, { duration: '5s', target: 0 }], gracefulRampDown: '5s' });
        t += 60;
      }
      return out;
    }
    case 'spike':
      return [
        { name: 'spike_pre_50vu', exec: 'steady', executor: 'constant-vus', vus: 50, duration: '20s' },
        { name: 'spike_peak_500vu', exec: 'steady', executor: 'ramping-vus', startTime: '20s', startVUs: 50,
          stages: [{ duration: '2s', target: 500 }, { duration: '30s', target: 500 }, { duration: '2s', target: 50 }] },
        { name: 'spike_recovery_50vu', exec: 'steady', executor: 'constant-vus', vus: 50, startTime: '54s', duration: '30s' },
      ];
    case 'endurance':
      return [{ name: 'endurance_100vu', exec: 'steady', executor: 'constant-vus', vus: 100, duration: __ENV.ENDURANCE_DURATION || '30m' }];
    default:
      throw new Error('unknown SCENARIO ' + S);
  }
}

const scenarios = {}; const thresholds = { http_req_failed: ['rate<1'], http_req_duration: ['p(95)<600000'] };
for (const p of phases()) {
  const { name, ...rest } = p;
  scenarios[name] = { ...rest, tags: { phase: name } };
  // always-true thresholds exist only to make k6 export per-phase sub-metrics in the summary
  thresholds[`http_req_duration{phase:${name}}`] = ['p(95)<600000'];
  thresholds[`http_req_failed{phase:${name}}`] = ['rate<1'];
  thresholds[`http_reqs{phase:${name}}`] = ['count>=0'];
}
export const options = { scenarios, thresholds, summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'] };

let token = null;
export function steady() {
  if (!token || Math.random() < 0.1) {
    const t = login();
    if (t) token = t;
  }
  if (token) journey(token);
  sleep(Math.random() * 0.5 + 0.2);
}
