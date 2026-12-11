import http from 'k6/http';
import { check } from 'k6';

export const BASE = (__ENV.TARGET_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const EMAIL = __ENV.SEED_ADMIN_EMAIL || 'admin@ferovia.local';
const PASSWORD = __ENV.SEED_ADMIN_PASSWORD;
const JSON_H = { 'Content-Type': 'application/json' };

export function login() {
  const r = http.post(`${BASE}/api/auth/login/`, JSON.stringify({ email: EMAIL, password: PASSWORD }), { headers: JSON_H, tags: { name: 'login' } });
  check(r, { 'login 200': (x) => x.status === 200 });
  return r.status === 200 ? r.json('access') : null;
}

export function authHeaders(token) {
  return { headers: { ...JSON_H, Authorization: `Bearer ${token}` } };
}

// One iteration of the real user journey: list -> detail -> simulate (-> create when WRITE=1, CI-local only).
export function journey(token) {
  const h = authHeaders(token);
  const list = http.get(`${BASE}/api/batches/`, { ...h, tags: { name: 'list_batches' } });
  check(list, { 'list 200': (x) => x.status === 200 });
  const first = list.status === 200 && list.json('results').length ? list.json('results.0.id') : null;
  if (first) {
    const d = http.get(`${BASE}/api/batches/${first}/`, { ...h, tags: { name: 'batch_detail' } });
    check(d, { 'detail 200': (x) => x.status === 200 });
  }
  const sim = http.post(`${BASE}/api/digital-twin/simulate/`, JSON.stringify({ duration_hours: 24, dt: 0.5 }), { ...h, tags: { name: 'simulate' } });
  check(sim, { 'simulate 200': (x) => x.status === 200 });
  if (__ENV.WRITE === '1') {
    const code = `K6-${__VU}-${__ITER}-${Date.now() % 100000}`;
    const c = http.post(`${BASE}/api/batches/`, JSON.stringify({ batch_code: code, name: 'k6', organism: 'Yeast' }), { ...h, tags: { name: 'create_batch' } });
    check(c, { 'create 201': (x) => x.status === 201 });
  }
}
