# Competitive Benchmarking

This guide describes the benchmarking tools and recorded workloads. It does not claim comparative superiority.

## Purpose and evidence policy

the creates a **reproducible, bounded comparison framework**, not a claim that AI-CEO has outperformed Paperclip, LangGraph, CrewAI, OpenHands, Hermes, OpenClaw, or other products. No such frameworks are bundled, installed, or executed automatically. The shipped sample system named `reference-fixture` is **entirely synthetic** and must never be attributed to an actual competitor. Success on a fixed text rubric is not proof of factual accuracy, reasoning quality, business autonomy, setup time, cost, recovery, security, or independence of the evidence.

A complete external benchmark requires independent reference-version validation, operator-run equivalent tasks on actual supported environments, permission/tool/model/budget parity, independently logged raw outputs and costs, repeated randomized trials, known hardware and workload, negative cases, failure accounting, independent review, reproducibility, and publication authorization. **These exit gates are not complete.**

## Owner dashboard

Choose a company and open **Competitive Benchmarking**. Only its authorized owner can access the new routes: `GET /api/companies/{company_id}/benchmarks`, `POST .../campaigns`, `POST .../{id}/activate`, `POST .../{id}/observations`, `POST .../{id}/finalize`, `GET .../{id}` and `GET .../{id}/audit`. Session selection and revision, CSRF, company membership and owner role are checked by the existing controls. The application adds no new execution scheduler, network tools, external connector, marketing publication, or delegated authorization.

An owner creates a **private** frozen campaign with 2–5 named system profiles and 2–12 task prompts, recording model, tools, permissions, environment, budgets, version and implementation notes. AI-CEO must appear explicitly as a profile. Each task contains 1–8 **deterministic** checks (`exact_text`, `contains_literal`, `json_valid`, `json_field_equals`). No arbitrary Python, regex, shell, sandbox, LLM judgement or external network access is executed by a check. Activation requires an explicit acknowledgement of the lack of independent verification.

Each task/system observation is appended only once under an idempotency key and stores an output, a status, manual provenance/reference, limitations and **optional owner-reported** latency, cost, setup, recovery and security fields. Empty values stay unknown, never zero or passed by inference. The service hashes the frozen specification and individual records, builds a per-campaign chained receipt log, and checks its continuity before presenting or finalizing. Deletion or alteration of stored observations or receipts causes a `409` integrity failure. An owner may finalize only a digest-matched snapshot with at least one complete task/system pair and a limitation acknowledgement. Finalization **never** sets a superiority, independent evidence or publication-qualified flag.

`declared_configuration_matched` only means the declared parity fields match as strings/values; **it does not attest physical equivalence or true vendor configuration**. Failed criteria, errors, timeouts, missing system observations and nonmatching configuration are visible. A comparison can be finalized with limited paired tasks but clearly discloses incomplete coverage.

## Reproducible operator CLI

From the extracted `AI_CEO/` folder, after `python -m pip install -r requirements.txt`:

```bash
python -m aiceo.competitive_benchmark \
  --suite benchmarks/milestone63_example_suite.json \
  --fixture benchmarks/milestone63_synthetic_outputs.json \
  --output /tmp/ai_ceo_milestone63_fixture_report.json
```

The sample output is explicitly labelled **fixture replay, no execution**. Its latency, cost, setup, recovery and security data are unknown. The output path must not already exist. On supported POSIX filesystems the runner creates a private `0600` report file. The report can contain sensitive model output and **must not be put into a public repository** unless reviewed and redacted.

An opt-in local inference comparison can use explicit model-serving endpoints via a private JSON file mapping every system ID to a URL, for example:

```json
{
  "ai-ceo": "http://127.0.0.1:8001/v1/chat/completions",
  "reference-fixture": "http://127.0.0.1:8002/v1/chat/completions"
}
```

```bash
python -m aiceo.competitive_benchmark \
  --suite /private/actual_matching_suite.json \
  --local-endpoints /private/local_endpoint_map.json \
  --output /private/milestone63_actual_local_report.json
```

These URLs are examples, not services bundled by AI-CEO. **Both endpoints must already be running.** The runner uses literal loopback IPs (not DNS), HTTP only, the exact chat completions path, no redirects and `trust_env=False`. It requires all five declared model/permission/budget/environment/tool parity fields to match before sending requests. It captures local HTTP elapsed wall-clock time, provider-reported token counts, output or error class and rubric checks for the exact shared prompts. It does **not** measure a competitor's full agent orchestration, real provider billing, quality in the wild, recovery, security, setup, p95 confidence or a real installed benchmark system. Reports explicitly state these limits and do not claim model or platform superiority.

## Reproduction and acceptance

```bash
python -m aiceo.master_sql
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone63_benchmarking.py
PYTHONPATH=.:tests python tests/milestone63_local_http_smoke.py
PYTHONPATH=.:tests python tests/milestone63_http_smoke.py
node tests/milestone63_ui_checks.mjs
node --check static/app.js
```

The HTTP smoke scripts run only local synthetic endpoints and an isolated disposable SQLite instance; they prove transport wiring and persistence, not real provider or competitor outcomes. The DOM tests simulate UI and network interactions and are not real browser acceptance. Refer to `evidence/milestone63_verification.json` and `evidence/milestone63/` for exact current-run outcomes, failures and limitations. The canonical fresh-install database `database/AI_CEO_MASTER_DATABASE.sql` contains **203 tables** (three new benchmarking tables), generated from application models, not a sequence of migrations.

## Operational considerations

- No installed or separately licensed competitor agent frameworks or independently verified comparison results.
- No true matched-agent task evaluation, model/permission/compute parity audit, representative workloads or significance testing.
- Manual provenance is not proof; a SHA-256 chain detects simple accidental/tampered edits but is not a trusted external notarization or immutable database enforcement.
- No live PostgreSQL contention tests for benchmark writes, independent security/SSRF review, true browser accessibility check or end-to-end production validation.
- No published benchmarks, no comparative superiority claims, no externally verified cost/recovery/security metrics, and no new external benchmark authority.


**Next:** the Full System Qualification, not automatic publication.
