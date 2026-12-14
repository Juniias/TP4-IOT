import http from 'k6/http';
import { check } from 'k6';

const N = parseInt(__ENV.N || '300');
const BASE = __ENV.BASE || 'http://host.docker.internal:8080';
const DEV = __ENV.DEV || 'esp32-g01-01';

export const options = {
  scenarios: {
    api: { executor: 'shared-iterations', vus: 10, iterations: N, maxDuration: '3m' },
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  const r = http.get(`${BASE}/api/v1/raw?device_id=${DEV}&start=-5m&limit=100`, { timeout: '5s' });
  check(r, { 'status 200': (x) => x.status === 200 });
}
