# Performance Engineering

This is a cumulative update to the complete the application. The greenfield master database still has **198 tables** and is generated from SQLAlchemy metadata for a **fresh PostgreSQL install only**. There is no migration chain; the adds four deterministic company-oriented indexes, no new tables.

## Executable scope

1. `aiceo/performance_engineering.py` implements a thread-safe in-memory `PerformanceMeter` with **64 process-local company slots**, **256 most recent observations per company**, **900-second moving window**, fixed operation labels, canonical UUID parsing, nearest-rank p50/p95, no raw URL, token, body or response retention. Only **2xx** company-path requests are recorded *after endpoint authorization*. Internal errors and denied requests are excluded and must not be interpreted as a zero error rate. Fresh observations reclaim stale company slots; busy companies never evict each other. When all 64 company slots are active, a newly observed company is explicitly flagged **unobserved due to capacity** instead of appearing to have complete telemetry. In-memory state resets on API process restart, and observations from other processes/hosts are unavailable. Timing stops when HTTP response headers are ready, not when streamed bodies or browser rendering completes. The middleware explicitly cannot change a business action if an observation fails.
2. An owner-only `GET /api/companies/{workspace_id}/performance` endpoint uses the same canonical company selection, explicit revision headers and company-owner access restrictions as . It reads company-filtered **Run** and **OutboxMessage** status counts, oldest queue age, up to 200 newest internally recorded completed-run elapsed durations, and up to 200 newest **ModelUsage** recorded transport latencies. Unknown/missing observations are `null`, not invented zeros. Server source observations are not provider-confirmed facts or proof of customer latency; other scheduled queues, worker processes and external transport are not covered.
3. Four additional SQL indexes support the bounded company-restricted queries: `ix_runs_company_status_created`, `ix_runs_company_status_finished`, `ix_outbox_company_state_created`, `ix_model_usage_company_created`. Current installed SQLite test schema and fresh-install PostgreSQL SQL are derived from the same model. **These indexes are not applied to already running databases**; the application remains greenfield and deliberately has no migrations.
4. An in-process nonblocking `ScanGate` caps the CPU-intensive **the source qualification scan** at **2 simultaneous requests per API process** by default. `AI_CEO_SECURITY_SCAN_MAX_INFLIGHT` can be set to **1–8** and is validated before startup. A third concurrent scan returns `429` with `Retry-After: 2`, *after* normal authentication and company-owner enforcement. A slot is released on both success and failure. This does not impose a cluster-wide limit, protect other endpoints from saturation, or provide general DoS mitigation.
5. The frontend adds a **Performance Engineering** page and scoped JSON export, displays both known and unknown evidence, refreshes on demand, escapes API-derived strings, and clears previously selected company's diagnostic data when company identity changes. No remote load generator, autonomous model/workflow tuning, budget/staffing changes or external side effect is exposed through the UI.
6. `aiceo/performance_benchmark.py` runs **opt-in local synthetic** concurrent reads against a *new temporary SQLite database*, authenticated via disposable bootstrap credentials. It drives two in-process HTTP workloads (health and current-owner performance), configurable 1–16 threads and 4–500 requests per workload (default: 4 threads × 40 each). It measures request throughput, nearest-rank latency percentiles, CPU time, and Linux/macOS **process peak RSS high-water**. It checks read-only queue integrity and rejects failed requests. It never uses an external LLM, browser, network service, real user data, paid provider or a deployment host. Results are source-recorded **local smoke thresholds**, not an SLA or capacity certificate.

## Local performance methodology, targets and measured evidence

| Local synthetic workload | Requests | Concurrency | Max p95 target | Actual p50 | Actual p95 | Throughput | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/health` | 40 | 4 | 1,500 ms | 9 ms | 13 ms | 398.51 requests/sec | 0 |
| `GET /api/companies/{id}/performance` | 40 | 4 | 3,500 ms | 28 ms | 45 ms | 136.66 requests/sec | 0 |

**Other targets:** each workload ≥1 request/sec, 0 failures, and process high-water RSS ≤1,073,741,824 bytes (1 GiB). **Observed peak RSS:** 316,932,096 bytes. Both synthetic workloads and the overall threshold result were **PASS** in this particular container on **2026-11-28**. CPU time and exact environment details are recorded in `evidence/milestone59/local_benchmark.json`. These deliberately permissive per-environment smoke thresholds are not production acceptance thresholds. Re-run on intended hardware, with PostgreSQL and a realistic tenant mix, then define separate service SLOs before deployment.

**Important distinction:** the benchmark's ASGI clients run inside one Python process. The separate `tests/milestone59_http_smoke.py` exercises **three independent real localhost Uvicorn processes** against a shared disposable SQLite database, with one synthetic data-seed process; it confirms persisted queue reports and that HTTP telemetry resets across server restarts. It does **not** simultaneously drive three API processes, is not a multi-host race test, and is not a PostgreSQL benchmark. The schema indexes are covered by SQLite PRAGMA and query-plan tests, but no real target query-plan tuning has been performed.

## Reproduction

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone59_performance.py
node tests/milestone59_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone59_http_smoke.py
python -m aiceo.performance_benchmark --concurrency 4 --requests-per-workload 40 --output evidence/milestone59/local_benchmark.json
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone58_security_qualification.py
python -m aiceo.security_qualification --strict-secrets
python -m aiceo.master_sql
node --check static/app.js
bash -n run_tests.sh
```

The CI source suite includes the backend, simulated UI and offline synthetic benchmark. The source security scanner remains a signature heuristic, not a penetration test. Full inherited validation must be tracked separately from this module's 11/11 focused tests and 14 simulated UI checks.

## Deployment performance testing

- Execute repeated, statistically significant, staged target-load tests (real PostgreSQL, separate API and worker processes/hosts) at explicit concurrency and tenant mixes; collect p50/p95/p99, throughput, saturation, errors, 429 rates, CPU, RSS, connections and disk, and compare before/after query plans.
- Qualify **native worker** dispatch and failure recovery while running real configured local and external models, with budget/replay/lease/tenant authorization intact under load. Existing in-process read-only tests do not exercise high-contention dispatch or payment ledgers.
- Validate production deployment constraints, reverse proxy, TLS, browser/WebSocket streaming behavior, long-running memory leak profiles, cgroup/runner CPU/GPU/memory enforcement, resource starvation, threadpool saturation, cancellation, and resilience to malformed/adversarial client traffic.
- Establish **tenant fairness and limits across multiple API/worker instances** using actual shared coordination if a fleet-wide limit is required; the current local scan semaphore and telemetry are explicitly process-bound.
- Re-run the complete historical backend and independent security/privacy tests on the exact packaged build and perform real Chrome/Safari/Firefox E2E and accessibility review. this module does **not** establish overall release or security qualification.

**Next: Installation and Configuration**, preserving a single canonical fresh-install database SQL and the complete cumulative application.
