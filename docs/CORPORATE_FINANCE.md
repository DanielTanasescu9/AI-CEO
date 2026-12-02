# Corporate Financial Control

## Scope and trust boundary

This module implements a **local, evidence-linked internal financial register** per selected AI-CEO company. Company owners can define accountable cost centers and expense/revenue categories, impose monthly spending caps, draft evidence-backed entries, reserve and approve expenses, reconcile approved entries to the **same immutable uploaded source**, and inspect independently verifiable hash-chained receipts. An optional **owner-uploaded UTF-8 CSV** imports **drafts only**. All provider connectors are **disabled and unconfigured**.

This is not a bookkeeping, bank, cash settlement, payroll, tax, invoice verification, general ledger or payment service. An `approved` or `posted` entry means **owner review and internal source-backed bookkeeping intent**, **not** a vendor being paid or money received. No code makes a bank transfer, card charge, vendor disbursement, automatic compensation adjustment or provider API call. The user's uploaded documents are hash-checked for integrity, **not externally authenticated**.

The corporate finance register is **separate** from the original Project/Reservation/SpendAllocation/ModelUsage model-compute ledger. The dashboard exposes the latter **read-only**, in canonical microUSD with unknown/unsettled observations explicitly counted, **never** silently allocated to a company expense or blended through an implicit currency exchange. the human worklog attestations and the planned allocations are not payroll invoices. No corporate finance workflow creates a model run, grants an AI tool, changes employee rights or modifies legacy financial obligations.

## Operating in the interface

1. Sign in, select an **active company** for which you are the **current owner**, open **Corporate Finance**, and create an accountable cost center (code, display name, exact currency and current company member) plus an `expense` category. Cost center ownership is an accountability label **not** a new authorization grant. Create one monthly `YYYY-MM` integer-minor-unit budget for this cost center. An active budget permits at most `limit_minor` in total **held + committed + posted** expenses for that exact cost center, currency and period.
2. In **Projects**, create or choose a project and use the finance view's source upload to save an invoice, quote, contract, receipt, or CSV as a canonical **content-addressed project artifact**. The project is used to establish source provenance; the artifact's SHA-256 and exact bytes are validated on each subsequent state transition. All sources must belong to the selected company, and if an entry includes `project_id` it must match the source artifact's project.
3. Create an evidence-linked expense or revenue **draft**. Currency follows its cost center; amount is a **positive integer minor unit** (not a floating-point major-unit number), period is derived from the exact occurrence date, and source reference is unique within that company and source system. For example `10000` DKK minor units means DKK 100.00; `10000` JPY means JPY 10,000; `10000` KWD means KWD 10.000. Other supported codes/exponents are enumerated in `aiceo/corporate_finance.py`; unsupported codes fail instead of guessing decimal places.
4. **Submit** the draft. Expense submission obtains a per-company transactional lock, checks the exact monthly budget and reserves the amount in `held_minor` atomically; insufficient headroom is a conflict, not a partial reservation. A **reviewed approve** moves held -> committed; **reject** releases the hold and makes the entry terminal. An **approved** entry can be **posted internally** only on reconfirmation of the exact source SHA-256, with fresh ownership, immutable bytes, entry fingerprint and source project/category/period checks. Posting moves committed -> posted, but does **not** create an actual external payment.
5. The dashboard displays spent/reserved/committed/available and **per-currency** revenue separately; revenue **never expands** spending headroom. It includes a read-only model-usage reconciliation note and verified audit history. Archiving a cost center/category is rejected while any submitted or approved entry references it, avoiding stranded budget commitments; once settled or rejected, archival prevents new submissions without destroying history. Closing a window or switching companies clears all cached finance/project/source state from the interface.

### Owner CSV import contract

Save the CSV as a project artifact first. In the finance view, select the uploaded artifact and a unique **batch key**, preview the actual rows, then explicitly confirm draft creation. Exactly eight UTF-8 headers are required (order may vary):

```csv
external_ref,kind,cost_center_code,category_code,incurred_on,amount_minor,description,project_id
INV-0001,expense,OPS,SUBS,2026-11-27,1200,Monthly subscription,
```

`kind` must match the active named category; center/category codes must exist within the current company; `YYYY-MM-DD` must be a real calendar date; `amount_minor` is positive decimal **integer text**; `project_id` is an optional canonical UUID of the **source artifact's project only**. A file can contain at most **100 rows** and **100 kB**; no duplicate source references or duplicate/extra/missing headers. All rows are validated before any entry is created. The preview digest binds company, source artifact, SHA-256, all parsed row values and protocol version. The commit is atomic; a repeated matching batch key returns its original result, while different content with the same key fails. A new key cannot reimport the same source references. An accepted import generates only unapproved drafts and a single receipt, not any budget commitment or disbursement.

**Providers:** No bank, payment, invoice, ERP, payroll or external accounting connector is implemented or configured. Any later connector requires separate protocol-specific authentication, webhook signature/replay protection, idempotency, external settlement uncertainty treatment, accounting semantics, tax compliance, and owner-authorized effect controls. Do not mark the current CSV importer as a connected accounting provider.

## API, authorization and data limits

The base path is `GET /api/companies/{company_uuid}/finance`; `GET .../history` verifies the receipt chain and `GET .../entries?offset=0&limit=100` pages all retained entry details (up to 250 per request). Malformed finance record path UUIDs fail with a scoped 404 rather than a server error. All requests require the authenticated current selected company, matching `X-Workspace-ID`, `X-Workspace-Revision` and current owner role. State-changing POSTs also require the existing session CSRF token. Request bodies are strict typed bounded Pydantic contracts; UUIDs are canonical, original records retain revision numbers, and stale changes fail closed. Finance routes: `POST .../centers`, `.../centers/{id}/review`, `.../categories`, `.../categories/{id}/review`, `.../budgets`, `.../entries`, `.../entries/{id}/submit`, `.../entries/{id}/review`, `.../entries/{id}/post`, `.../imports/preview`, and `.../imports/commit`. Review `decision` is `approve` or `reject`; no general operator/agent approval endpoint exists.

All workspace finance edits are transactional, with the established SQLite write lock or PostgreSQL `FOR UPDATE` company lock, scoped uniqueness constraints, explicit integer checks, monotonic revisions, reconciliation recomputation, preserved source digest and per-company contiguous SHA-256 receipt sequence. Limits are 250 cost centers, 250 categories, 3,000 budgets, 5,000 entries, 300 imported batches, 16,000 receipts, 100 CSV rows and 150 returned historical receipts. `dashboard` returns the newest 250 entry details and a total count; the separate authenticated, audited `/entries` endpoint and UI Newer/Older controls cover all retained records without hiding earlier entries or truncating the full budget-conservation calculation. A privileged DB administrator can rewrite both data and hashes; hash-chain integrity does **not** replace an independently protected append-only audit log or external accounting controls.

## Fresh install and implementation

- Fresh Alembic head **`0040`**; **128 SQLAlchemy domain tables**, including six additive corporate finance tables. No existing deployed company/user database is presumed or silently imported.
- `aiceo/corporate_finance.py`: deterministic minor-unit/period validator, exact reservation/expense transitions, source re-verification, CSV parsing/idempotency, audit and read-only settlement summary.
- `aiceo/corporate_finance_api.py`: strict current-owner company/CSRF/revision API boundary.
- `migrations/versions/0040_corporate_finance.py`, `aiceo/models.py`: additive finance tables and company audit head; schema parity tested on a clean SQLite installation.
- `static/app.js`: functional dedicated Corporate Finance view, account/category/budget/entry controls, project artifact upload, source-backed review, CSV import and history. Frontend tests are mocked DOM/API checks, **not** a production browser run.

## Reproduction and tests

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone40_finance.py
node --check static/app.js
node tests/milestone40_ui_checks.mjs
PYTHONPATH=. python tests/milestone40_http_smoke.py
bash run_tests.sh
```

The focused backend fixture tests budget conservation (including concurrent reservations), same-entry review races, concurrent duplicate import attempts, currency differences, source bytes changes, stale/revoked authority, budget/receipt tampering, foreign company scope, canonical model-ledger non-interference, no double posting and persistent restart state. The HTTP fixture starts **three independent real Uvicorn processes** against one disposable SQLite DB, exercises owner registration, company-scoped finance/source upload, reserved/approved/posted transitions, owner CSV preview/idempotency, restarted persistence and preserved legacy model-usage totals. Raw logs and test inventory appear under `evidence/milestone40/`, with combined `evidence/milestone40_verification.json`.

**Outstanding target gates:** production/browser accessibility, true bank/provider/accounting integration and settlement, country-specific tax/regulated accounting and double-entry audit requirements, malicious administrator and confidential invoice handling, PostgreSQL multi-host locking/failure-injection, production load and retention, Docker sandbox, external model quality, disaster recovery and independent security/code/license assessment. the Executive Decision Engine must **only** observe this owner-reviewed, source-qualified register and never treat uploaded invoices or internal postings as externally verified cash flow.
