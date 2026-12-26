import http from 'k6/http';
import { Counter } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8090';
const ENDPOINT = __ENV.ENDPOINT || 'users';
const VUS = parseInt(__ENV.VUS || '1', 10);
const DURATION = __ENV.DURATION || '10s';

const JSON_HEADERS = { 'Content-Type': 'application/json' };

// Dataset sizes from benchmark/db/dataset.py. Valid IDs/offsets only, so every
// variant exercises the same SQL and receives the same success/error statuses.
const USER_COUNT = 2000;
const PRODUCT_COUNT = 1000;
const ORDER_COUNT = 50000;

const statusCounters = {
  s200: new Counter('status_200'),
  s400: new Counter('status_400'),
  s403: new Counter('status_403'),
  s429: new Counter('status_429'),
  s500: new Counter('status_500'),
  other: new Counter('status_other'),
};

export const options = {
  scenarios: {
    load: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      gracefulStop: '30s',
    },
  },
  discardResponseBodies: true,
  noConnectionReuse: false,
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
};

function recordStatus(res) {
  if (res.status === 200) statusCounters.s200.add(1);
  else if (res.status === 400) statusCounters.s400.add(1);
  else if (res.status === 403) statusCounters.s403.add(1);
  else if (res.status === 429) statusCounters.s429.add(1);
  else if (res.status >= 500 && res.status < 600) statusCounters.s500.add(1);
  else statusCounters.other.add(1);
}

function send() {
  let res;
  if (ENDPOINT === 'users') {
    const id = 1 + ((__ITER * 37 + __VU * 101) % USER_COUNT);
    res = http.get(BASE_URL + '/db/users/' + id);
  } else if (ENDPOINT === 'products') {
    const offset = (((__ITER + __VU * 13) % 50) * 20);
    res = http.get(BASE_URL + '/db/products?limit=20&offset=' + offset);
  } else if (ENDPOINT === 'orders_get') {
    const id = 1 + ((__ITER * 7919 + __VU * 104729) % ORDER_COUNT);
    res = http.get(BASE_URL + '/db/orders/' + id);
  } else if (ENDPOINT === 'orders_post') {
    const userId = 1 + ((__ITER * 37 + __VU * 101) % USER_COUNT);
    const productId = 1 + ((__ITER * 53 + __VU * 17) % PRODUCT_COUNT);
    const quantity = 1 + ((__ITER + __VU) % 5);
    const body = JSON.stringify({
      user_id: userId,
      product_id: productId,
      quantity: quantity,
    });
    res = http.post(BASE_URL + '/db/orders', body, { headers: JSON_HEADERS });
  } else if (ENDPOINT === 'dashboard') {
    res = http.get(BASE_URL + '/db/dashboard');
  } else {
    throw new Error('unknown ENDPOINT: ' + ENDPOINT);
  }
  recordStatus(res);
}

export default function () {
  send();
}
