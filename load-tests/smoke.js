import { sleep } from 'k6';
import { login, journey } from './common.js';

export const options = {
  vus: 2,
  duration: '20s',
  thresholds: { http_req_failed: ['rate<0.05'], http_req_duration: ['p(95)<2000'] },
};

export function setup() {
  const t = login();
  if (!t) throw new Error('login failed in setup');
  return { token: t };
}

export default function (data) {
  journey(data.token);
  sleep(0.5);
}
