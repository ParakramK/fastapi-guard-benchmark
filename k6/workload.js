import http from 'k6/http';
import { Trend, Counter } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8090';
const MODE = __ENV.MODE || 'normal';
const VUS = parseInt(__ENV.VUS || '1', 10);
const DURATION = __ENV.DURATION || '10s';

const getData = open('./payloads/get_data.json');
const smallPost = open('./payloads/small_post.json');
const largePost = open('./payloads/large_post.json');
const legitText = open('./payloads/legit_suspicious_text.json');
const malicious = open('./payloads/malicious.json');

const JSON_HEADERS = { 'Content-Type': 'application/json' };

// Custom per-endpoint metrics so one mixed workload run still reports each
// endpoint's latency and request count.
const trends = {
  health: new Trend('dur_health', true),
  get_data: new Trend('dur_get_data', true),
  post_data: new Trend('dur_post_data', true),
  post_large: new Trend('dur_post_large', true),
  legit: new Trend('dur_legit', true),
  malicious: new Trend('dur_malicious', true),
};
const counts = {
  health: new Counter('count_health'),
  get_data: new Counter('count_get_data'),
  post_data: new Counter('count_post_data'),
  post_large: new Counter('count_post_large'),
  legit: new Counter('count_legit'),
  malicious: new Counter('count_malicious'),
};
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

// Deterministic mix: health 20%, GET /api/data 30%, POST /api/data 30%,
// POST /api/large 20%.
const NORMAL_CYCLE = [
  'health', 'health',
  'get_data', 'get_data', 'get_data',
  'post_data', 'post_data', 'post_data',
  'post_large', 'post_large',
];

function recordStatus(res) {
  if (res.status === 200) statusCounters.s200.add(1);
  else if (res.status === 400) statusCounters.s400.add(1);
  else if (res.status === 403) statusCounters.s403.add(1);
  else if (res.status === 429) statusCounters.s429.add(1);
  else if (res.status >= 500 && res.status < 600) statusCounters.s500.add(1);
  else statusCounters.other.add(1);
}

function send(kind) {
  let res;
  if (kind === 'health') {
    res = http.get(BASE_URL + '/health');
  } else if (kind === 'get_data') {
    res = http.get(BASE_URL + '/api/data');
  } else if (kind === 'post_data') {
    res = http.post(BASE_URL + '/api/data', smallPost, { headers: JSON_HEADERS });
  } else if (kind === 'post_large') {
    res = http.post(BASE_URL + '/api/large', largePost, { headers: JSON_HEADERS });
  } else if (kind === 'legit') {
    res = http.post(BASE_URL + '/api/data', legitText, { headers: JSON_HEADERS });
  } else if (kind === 'malicious') {
    res = http.post(BASE_URL + '/api/data', malicious, { headers: JSON_HEADERS });
  } else {
    throw new Error('unknown request kind: ' + kind);
  }
  trends[kind].add(res.timings.duration);
  counts[kind].add(1);
  recordStatus(res);
}

export default function () {
  if (MODE === 'normal') {
    send(NORMAL_CYCLE[__ITER % NORMAL_CYCLE.length]);
  } else if (MODE === 'legit_text') {
    send('legit');
  } else if (MODE === 'malicious') {
    send('malicious');
  } else {
    throw new Error('unknown MODE: ' + MODE);
  }
}
