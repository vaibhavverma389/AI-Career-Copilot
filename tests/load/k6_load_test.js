import http from "k6/http";
import { check, sleep } from "k6";

// Run with:
//   k6 run -e BASE_URL=http://localhost:8000 tests/load/k6_load_test.js
export const options = {
  stages: [
    { duration: "15s", target: 10 },
    { duration: "30s", target: 25 },
    { duration: "15s", target: 0 },
  ],
  thresholds: {
    http_req_duration: ["p(95)<500"], // Non-LLM endpoint target: p95 < 500ms
    http_req_failed: ["rate<0.01"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

export function setup() {
  const res = http.post(`${BASE_URL}/v1/auth/demo-session`, null, {
    headers: { "Content-Type": "application/json" },
  });
  check(res, { "demo session created": (r) => r.status === 201 });
  return { token: res.json("access_token") };
}

export default function (data) {
  const params = {
    headers: {
      Authorization: `Bearer ${data.token}`,
    },
  };

  const health = http.get(`${BASE_URL}/healthz`);
  check(health, { "healthz 200": (r) => r.status === 200 });

  const jobs = http.get(`${BASE_URL}/v1/jobs?page=1&page_size=20`, params);
  check(jobs, { "jobs 200": (r) => r.status === 200 });

  const apps = http.get(`${BASE_URL}/v1/applications`, params);
  check(apps, { "applications 200": (r) => r.status === 200 });

  const analytics = http.get(`${BASE_URL}/v1/analytics`, params);
  check(analytics, { "analytics 200": (r) => r.status === 200 });

  sleep(0.2);
}
