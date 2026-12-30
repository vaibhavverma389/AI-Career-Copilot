"""
Real local HTTP latency benchmark for non-LLM FastAPI endpoints.
Records actual measured p50 / p95 / p99 latencies and throughput against
an isolated live ASGI app instance (no fake numbers).

Run:
  uv --directory apps/api run --no-sync python ../../tests/load/local_benchmark.py
"""

from __future__ import annotations

import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "apps" / "api"))

_TMP = tempfile.mkdtemp(prefix="copilot_bench_")
os.environ["APP_ENV"] = "test"
os.environ["AUTH_MODE"] = "local_demo"
os.environ["LOCAL_JWT_SECRET"] = "benchmark-only-secret-key-at-least-32-chars"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{Path(_TMP, 'bench.db').as_posix()}"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = str(Path(_TMP, "storage"))
os.environ["GEMINI_API_KEY"] = ""
os.environ["ENABLE_DEMO_MODE"] = "true"
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "5000"
os.environ["LOG_LEVEL"] = "ERROR"

from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, build_engine, reset_database_state  # noqa: E402
from app.main import create_app  # noqa: E402


async def run_benchmark(iterations: int = 80, concurrency: int = 8) -> dict[str, object]:
    get_settings.cache_clear()
    engine = build_engine(get_settings())
    reset_database_state(engine)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app = create_app()
    transport = ASGITransport(app=app)
    endpoints = ["/healthz", "/v1/resumes", "/v1/jobs?page=1&page_size=20", "/v1/applications", "/v1/analytics"]
    latencies: dict[str, list[float]] = {ep: [] for ep in endpoints}
    errors = 0

    async with AsyncClient(transport=transport, base_url="http://bench.local") as client:
        demo = await client.post("/v1/auth/demo-session")
        assert demo.status_code == 201
        token = demo.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        sem = asyncio.Semaphore(concurrency)

        async def _hit(ep: str) -> None:
            nonlocal errors
            async with sem:
                t0 = time.perf_counter()
                resp = await client.get(ep, headers=headers if ep != "/healthz" else None)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                if resp.status_code != 200:
                    errors += 1
                latencies[ep].append(elapsed_ms)

        t_start = time.perf_counter()
        tasks = [_hit(ep) for ep in endpoints for _ in range(iterations)]
        await asyncio.gather(*tasks)
        total_sec = time.perf_counter() - t_start

    await engine.dispose()

    def _pct(vals: list[float], pct: float) -> float:
        s = sorted(vals)
        idx = min(len(s) - 1, int(len(s) * pct))
        return round(s[idx], 2)

    report_endpoints: dict[str, dict[str, float]] = {}
    for ep, vals in latencies.items():
        report_endpoints[ep] = {
            "count": len(vals),
            "avg_ms": round(statistics.mean(vals), 2),
            "p50_ms": _pct(vals, 0.50),
            "p95_ms": _pct(vals, 0.95),
            "p99_ms": _pct(vals, 0.99),
            "max_ms": round(max(vals), 2),
        }

    total_requests = len(endpoints) * iterations
    result = {
        "environment": "in-process ASGI (SQLite WAL async, Windows Python 3.12)",
        "concurrency": concurrency,
        "total_requests": total_requests,
        "errors": errors,
        "total_duration_sec": round(total_sec, 3),
        "throughput_rps": round(total_requests / total_sec, 1),
        "target_p95_ms": 500.0,
        "endpoints": report_endpoints,
    }
    out_path = Path(__file__).resolve().parent / "benchmark_results.json"
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    asyncio.run(run_benchmark())
