# AI-CEO — Business Intelligence

**Database model:** one canonical fresh-install schema; no migration chain.

## What is delivered

The company-owner-only **Business Intelligence** view registers reusable, strictly typed dataset and KPI definitions, generates read-only monthly reports, renders monthly bars and source lineage, and allows an owner to approve/reject an exact historical result or recheck its unchanged sources. Frozen report digests and audit receipts survive application restarts. Source provenance must still be valid for live review; editing original sources requires a new report instead of overwriting history. Each company has a separate bounded BI register and receipt head.

The original functional systems retain authority over their records:

| BI source | Original authoritative source | Supported KPIs and unit | Important limits |
|---|---|---|---|
| `finance_monthly` | the Corporate Finance through verified the Financial Intelligence snapshot | Internally posted revenue, expense, net, authorized and unspent budget in original currency minor units; gross margin basis points | No FX, no independent bank balance, no implied zero for missing posted costs or revenue; owner-uploaded source authenticity unknown |
| `market_monthly` | the Market Intelligence monitor and full original the Research capture | Reviewed selected monthly numeric metric (milli-units), source sample size | Requires reviewed monthly monitor, valid original capture receipts, source integrity and explicit owner selection; source fact truth not verified |
| `model_cost_monthly` | Canonical Run/Reservation/ModelUsage and financial allocations | Settled model costs in microUSD and settled run count | Cannot mix model cost with corporate expenses; zero observed settled calls does not prove no activity or all costs settled |

Allowed KPIs have fixed `sum` or `last` aggregation and unit. No user-defined SQL, arbitrary Python, cross-company joins, schema mutations, paid integrations, external ingestion, direct client outreach or autonomous actions are available from the BI module. A report contains at most eight distinct KPI definitions and respects canonical period limits, per-company caps and audited company owner scope.

### Descriptive scenarios and recommendations

For an unbroken sequence with at least two observed monthly values and within hard numeric bounds, the report also records two explicitly **illustrative** next-three-month alternatives: (1) hold the last observed value constant; (2) repeat the last observed month-to-month difference. These are arithmetic exercises and never independently trained, backtested, seasonal, causal or predictive forecasts. The module shows context-specific source-inspection suggestions; it never schedules or enacts an action based on a trend. Missing values or unselected conflicts disable extrapolation rather than imputing zeros.

### Review, audit and isolation

All dataset, KPI and report creation requires a current **company owner**, current selected company scope revision and CSRF. API models reject extra fields, invalid UUIDs and unsupported field/aggregation pairs. Idempotency keys reject changed-content replays. Every record has an immutable digest and an anchored company-specific audit receipt; approvals bind the exact current report digest, current source status, reviewer's identity and selected decision. Audit receipts detect ordinary accidental/unauthorized database row alteration, **not** a malicious database administrator able to rewrite all rows and receipts. Rechecking can be performed at most twice after report creation, for a total of three checks. A rejected or reviewed report cannot be silently reapproved.

The user interface clears the selected company's BI state when another company is selected and escapes untrusted labels. A mocked DOM/HTTP checker covers creation, report selection, review, source warnings, and scope switching; full real-browser accessibility is **not** yet qualified.

## Fresh-install database (canonical master SQL)

**AI-CEO has never been deployed.** There is exactly one active PostgreSQL DDL document: `database/AI_CEO_MASTER_DATABASE.sql`, which contains **all 153 current application tables**, not only the tables. This file is built from the full model metadata and verified against it before starting. The four the tables are `bi_datasets`, `bi_kpis`, `bi_pipeline_runs`, and `bi_receipts`, plus BI audit-head fields on the existing Workspace table. Historical Alembic files, migration CLI/dependency, version table, and migration run path have been removed from the current application.

To initialize a brand-new PostgreSQL database:

```bash
python -m pip install -r requirements.txt
export AI_CEO_DATABASE_URL='postgresql+psycopg://user:password@localhost:5432/ai_ceo_new'
python -m aiceo.initdb
```

Alternatively, execute the entire `database/AI_CEO_MASTER_DATABASE.sql` **once against an empty PostgreSQL database** using a suitable SQL client. The application rejects a partial/mismatched schema on startup; it does not attempt ALTER-based repair or incremental updates. No customer data migration from another deployment is involved.

For disposable local SQLite development, `python -m aiceo.dev` creates the full same-model schema in an initially empty `.sqlite3` database. SQLite is **not** an alternate PostgreSQL DDL document; its local table creation derives from the verified full application models. The fresh-schema contract and parity with canonical tables/columns are exercised in the tests.

## API summary

All routes under `/api/companies/{company_uuid}/business-intelligence`, with active company scope headers, authenticated company owner and CSRF for writes:

- `GET /`, `GET /history`, `GET /pipelines/{id}`: bounded catalog, company receipts and current-source report detail.
- `POST /datasets`: register a supported canonical source.
- `POST /kpis`: register a compatible typed KPI for one dataset.
- `POST /pipelines`: calculate and freeze a deterministic 1–8 KPI month-window report.
- `POST /pipelines/{id}/review`: owner approve or reject the exact digest; incomplete values require explicit acknowledgement.
- `POST /pipelines/{id}/recheck`: bounded read-only current-source recheck; cannot overwrite the original result.

Creation is idempotent on a company-scoped client request key. HTTP 409 is used for stale/frozen, replay, integrity and source conflicts; malformed identities are rejected; normal owner and company-selection guards still apply. The schema deliberately contains no SQL query execution feature.

## Verification

Run targeted tests:

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone46_business_intelligence.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone46_market_reporting.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone46_cross_company.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone46_model_cost.py
node tests/milestone46_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone46_http_smoke.py
```

Run cumulative tests in isolated modules via `python tests/milestone46_regression_runner.py`; its per-module logs and summary live in `evidence/milestone46/`. The loopback HTTP smoke launches **three separate Uvicorn processes** against one clean database and proves persistent owner/review/source receipts and non-increase of canonical model spending. All finance and market fixtures are synthetic even when genuine local HTTP captures are used. See `evidence/milestone46/http_smoke_result.json`, `evidence/milestone46/regression_summary.json`, and `evidence/milestone46_verification.json` for actual completed results. Never count a timed-out or unrun check as passing.

## Remaining production gates

Full native PostgreSQL clean-install and multi-host concurrency (including SQL lock/transaction behavior), real browser accessibility and screen-reader testing, realistic throughput/load, independently verified external market/accounting claims, verified bank/payment/cash records, live provider cost reconciliation, multi-company penetration testing, source/privacy/retention, DBA-threat mitigation, legal and open-source provenance, reproducible Docker/OS installs, backup/restore and target-environment integration remain **not qualified**. the is **Risk Intelligence** and must preserve every authorization and source-quality boundary above.
