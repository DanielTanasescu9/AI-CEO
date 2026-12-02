# Market Intelligence

Market Intelligence is a built-in AI-CEO module, not a separately hosted or paid market data service.

## Purpose and boundaries

The **Market Intelligence** view records selected-company competitor, customer-segment and market subjects, quantitative facts extracted by a company owner from **original existing** the Research `research.fetch` or `research.render` captures, and owner-reviewed version comparisons. The exact captured bytes, ResearchRequest/tool invocation/Knowledge source receipts, source URL, request ID, SHA-256, retrieval time, source-declared publication date (when available), quotation, sample size and fact are required or explicitly labelled unknown. A stored, byte-integrity-checked webpage can still be false, stale, manipulated or unrepresentative. Reports say **owner-extracted, not independently verified market information**, with source conflict and statistical limitations disclosed.

This component **does not automatically scrape the web, verify market truth, start research sessions, contact prospects, publish commercial claims, reserve AI tokens, create model runs, authorize spending, change enterprise strategy or update opportunity outcomes**. The report is for a human company's interpretation. All actual external captures require an independently authorized, allowlisted the Research session and its existing request grants. An optional `scheduled_assist` monitor links an **already enabled native the schedule**, validates its project, actor, limits and integrity, but does **not** make this schedule fetch pages or grant network/tools. Pausing/resuming a market monitor changes only its own state, not the underlying canonical schedule.

## Using the application

1. Sign in, select an active company, and ensure the signed-in user is its owner. Create a research-kind Project with adequate canonical available AI budget; no model spend is incurred by creating Market records.
2. In **Market Intelligence**, create a named *competitor*, *market*, or *customer segment* subject. These are owner-maintained entity labels, not independently checked identities.
3. Create a reviewed monitoring policy referencing the subject, research Project, **exact canonical source URL**, fact key and unit, day/month period type, retention/freshness window and required current project budget headroom. Optional strategy/opportunity UUIDs are references only. If linking an existing schedule, select `scheduled_assist` and the already-approved enabled native schedule. The selected owner must control that schedule.
4. Review the exact draft specification digest and revision, then approve or reject it. No actual fetch happens on approval. In the existing **Web Research** workspace, independently authorize and perform the source capture with the proper research project, agent, URL and host allowlist.
5. Open **Find captured source versions** to list only locally captured eligible Research requests for the exact policy URL and project. Record an observation by selecting its canonical Research request UUID, report period, up-to-three-decimal numeric metric, exact quotation containing that metric, optional sample size, and explicit publication provenance (`source_declared`, `owner_entered`, or `unknown`). Unknown publication dates must remain null. Retrieval dates always come from the original capture receipt. Duplicate requests and identical document hashes cannot count as new market versions.
6. Review each period's candidate evidence. New captures invalidate earlier candidate-set selections if they affect the same period. Resolve contradictory numbers by choosing an exact observation and recording a rationale. Source verification checks the **original** the receipts every time.
7. Generate an immutable comparative report from at least two selected distinct periods and at least two unique captured source byte versions. The report includes exact source UUIDs, SHA-256, quotations, retrieval/publication dates, units, sample sizes, per-period source-conflict labels, observed delta and percentage change (undefined from zero baseline), limitations and owner-selected source digests. Reopen a historical report to revalidate its original sources; new current data does not silently rewrite old reports. Search is bounded to the current company's stored register.
8. Use **Verify market audit** to inspect the chain of company-local state-change receipts. These are tamper-evident *inside the database trust boundary*, not externally notarized.

## API contract

All paths use `/api/companies/{workspace_uuid}/market`. Every request requires an authenticated current company **owner**, selected company session, `X-Workspace-ID`, `X-Workspace-Revision` and CSRF header on writes. Mutations validate strict Pydantic payloads, optimistic revision, source digest or candidate-set digest where applicable, bounded limits and scoped database records; `request_key` handles retries on creations/reports without replicating records.

| Method | Relative path | Purpose |
|---|---|---|
| GET | `/` | Company subject/monitor dashboard |
| POST | `/subjects` | Idempotent company-scoped market/competitor/segment subject creation |
| POST | `/monitors` | Idempotent draft source policy with exact URL/project/bounds |
| GET | `/monitors/{uuid}` | Verified monitor and current source versions, periods and reports |
| POST | `/monitors/{uuid}/review` | Approve/reject exact draft specification and revision |
| GET | `/monitors/{uuid}/candidates` | Inspect eligible *already-captured* the original source receipts, no fetch |
| POST | `/monitors/{uuid}/observations` | Add one sourced numeric owner-extracted observation |
| POST | `/monitors/{uuid}/selections` | Select exact source for a reporting period and digest the candidate set |
| POST | `/monitors/{uuid}/reports` | Freeze reproducible historical trend report with idempotent key |
| GET | `/monitors/{uuid}/reports/{uuid}` | Revalidate source and source-selection receipts and read report |
| POST | `/monitors/{uuid}/pause` / `/resume` | Stop/restart recording subject to current authority, project and schedule checks |
| GET | `/history` | Verify/read append-only local audit chain |
| GET | `/search?term=...` | Search only selected company's stored register, never external sites |

## Data, limits and provenance

Alembic revision **`0044`** adds six domain tables (`market_subjects`, `market_monitors`, `market_observations`, `market_selections`, `market_reports`, `market_receipts`) and the company market audit head/revision fields on the canonical Workspace. The complete mapped SQLite schema contains **145 tables**, in addition to the Alembic version table. No new standalone credential store, user identity, schedule engine or financial ledger is introduced.

Server bounds limit 100 subjects, 200 monitors, 2,400 observations (120 per monitor), 3,600 selections, 500 reports, 16,000 market receipts and 80 eligible capture candidates per company. A project with any unsettled canonical AI-cost hold, exhausted budget or inconsistent counters blocks new observations/review/report generation. Owner changes, company changes, source quarantine, source alteration or source-integrity defects block stale reads. Reports are immutable snapshots with tamper checks; the authoritative Research content remains in existing  / Knowledge systems. No independent publication/third-party signing, legal retention policy, web browser verification or multi-host PostgreSQL concurrency qualification is claimed.

## Reproduction and target gaps

```bash
python -m pip install -r requirements.txt -r requirements-test.txt
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone44_market.py
node --check static/app.js
node tests/milestone44_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone44_http_smoke.py
python tests/milestone44_regression_runner.py
```

The focused backend fixture runs an actual local HTTP source with changing text through original the Research captures. The UI tester is mocked DOM/HTTP logic, **not** a browser/accessibility test. The HTTP restart test runs three separate real Uvicorn processes with one fresh SQLite file to verify company owner session, policy review, idempotency, audit persistence, and unaffected canonical model economics. It does not purport to run a production external source or live financial/model provider. Confirm outputs in `evidence/milestone44/`, `evidence/milestone44_verification.json`, and the canonical master handover; the reports include any original failures and subsequent rechecks.

**Open before production:** real-browser accessibility, independent verification of external factual claims and customer demand, real-source/publication terms and acquisition rights, multi-host PostgreSQL and transaction race/throughput testing, secrets/network/privacy/penetration review, safe retention/deletion, live providers, vendor integrations and real deployment/backup/restore. the must remain a separate owner-reviewed financial intelligence implementation and reuse the corporate finance sources rather than claiming the has measured actual prices, revenue, payments or profit.
