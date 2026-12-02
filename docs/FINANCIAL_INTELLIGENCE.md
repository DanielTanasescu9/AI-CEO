# Financial Intelligence

The module uses owner-entered and internally posted corporate-finance records. It does not import from banks, perform payments, hold funds, perform external reconciliation, calculate taxes or payroll, exchange currencies, or modify the canonical AI model spending ledger.

## Sources and calculation rules

In **Corporate Finance**, create a company cost center/category, authorize a monthly internal expense budget, and create evidence-linked owner-posted revenue and expense entries using the canonical the review process. Financial Intelligence reads the same company, owner authority, original uploaded artifact bytes/digests, intact the finance receipt chain, balanced budget counters and exact entry states. Unposted entries are counted as pending, not actual revenue or expenses. **Only internally posted entries** contribute to calculated values; they are not bank-verified payments or income.

Create an analysis for one ISO currency and a chronological, inclusive range of **1–12 calendar months**. Currency digits come from the approved currency table and amounts remain **integers in the smallest currency unit** throughout calculation. Every month records its true Gregorian number of days (including leap February), number and value of posted/pending revenues and expenses, authorization limit, holds, commitments and posted budget totals. A month rejects an expense-postings/budget-postings mismatch; a negative budget availability, corrupt original artifact, altered finance receipt chain or inconsistent catalog reference is rejected. Other-currency entries are counted as explicitly excluded, never converted. No assumed foreign exchange rate exists.

- **Internal net posting for month:** sum of posted internal revenue amounts minus posted internal expense amounts, all in the same currency.
- **Internal margin:** net posting; only displayed when that month contains both posted revenue and posted expense evidence. Margin basis points are `floor(net × 10,000 / posted revenue)` when revenue is nonzero.
- **Budget variance:** authorized monthly internal expense limit minus posted internal expenses (posted-to-budget variance). Separately, **unspent budget authority** subtracts outstanding holds and commitments as well as posted expenses. Neither is cash in a bank account.
- **Cash flow:** real-world cash in/out and opening/closing balances are **unknown**. Internal net postings are shown separately and never labelled as verified actual bank cash flow. Missing invoices, incomplete postings, tax/payroll, external settlement, receivables and non-cash accounting adjustments remain out of scope.

All report specifications, evidence references, snapshots, scenario assumptions/forecasts and recommendation fingerprints carry deterministic SHA-256 digests. The same canonical underlying source is re-read and verified before authorization; subsequent changes require a **new analysis and new approval**. Historical snapshots remain frozen and labelled with current-source freshness. Revisions and a company-owned hash chain make ordinary tampering detectable, but a database administrator can control the underlying system; this is not independently notarized financial evidence.

## Conditional scenarios and capital advice

An owner explicitly approves the exact source digest of an analysis containing at least one posted revenue and one posted expense entry. They can then compare up to six future calendar months under two deterministic conditions: `unchanged_baseline` (repeats the last observed posted month) and `owner_assumptions` (adds owner-entered bounded monthly revenue and expense changes). Scenario approval binds the frozen forecast digest and exact chosen option. These options are **illustrative arithmetic**, not backtested predictive models, probability estimates, financial advice or verified cash-flow forecasts. A month without both kinds of posting cannot become a qualified scenario baseline merely through assumptions.

An approved scenario can support a **non-executing capital-allocation proposal** against a current the corporate-expense budget in the same company, month and currency. The proposed amount cannot exceed verified uncommitted internal budget authority. The proposal captures the budget's complete balance fingerprint, the analysis source digest and the owner explanation. A changed budget invalidates approval; exact revision/digest matching and idempotency prevent double review/replay. **Approving this proposal never transfers funds, changes the budget, creates a reservation, grants agent/model authority, contacts customers or authorizes a payment.** All actual spending still requires a separate existing authorized workflow.

## Company-owner API and interface

All paths require current authenticated selected-company owner authority, company-scope headers, CSRF for mutations, strict request validation, and company-scoped source verification:

| Method | Path suffix below `/api/companies/{company_uuid}/financial-intelligence` | Purpose |
|---|---|---|
| `GET` | `/` | Owner dashboard and immutable reports/scenarios/proposals |
| `GET` | `/history` | Hash-linked company-owned financial intelligence receipts |
| `POST` | `/analyses` | Create immutable posted-source analysis with client request key |
| `GET` | `/analyses/{analysis_uuid}` | Recheck frozen analysis and current source freshness |
| `POST` | `/analyses/{analysis_uuid}/review` | Approve/reject exact source revision and digest |
| `POST` | `/analyses/{analysis_uuid}/scenarios` | Compute two bounded illustrative alternatives |
| `POST` | `/scenarios/{scenario_uuid}/review` | Approve/reject exact reviewed forecast and chosen alternative |
| `POST` | `/scenarios/{scenario_uuid}/proposals` | Create bounded advisory budget proposal |
| `POST` | `/proposals/{proposal_uuid}/review` | Review advisory fingerprint, with no executable side effect |

The **Financial Intelligence** navigation tab displays source-linked month calculations, source freshness and missing evidence, forecast options, authorization forms, proposals and audit history. Company switching clears cached reports; values are escaped before HTML rendering. Currency and scope cannot silently migrate to another company or currency.

## Verification

- Fresh SQLite migration **0045**, **149 mapped tables**, matching mapped columns and no foreign-key violations.
- `PYTHONPATH=.:tests python -m pytest -q tests/test_milestone45_financial_intelligence.py` — focused calculation, source integrity, approval/idempotency and isolation cases (see evidence).
- `node tests/milestone45_ui_checks.mjs` — simulated DOM, HTTP and company switching tests, not real browser/accessibility verification.
- `PYTHONPATH=.:tests python tests/milestone45_http_smoke.py` — three independent Uvicorn processes sharing a fresh local SQLite DB, persistence, approval, forecasts, advisory proposal and unchanged AI spending.
- `python tests/milestone45_regression_runner.py` (isolated module orchestration; output under `evidence/milestone45/`) — inherited Python modules, foundational contracts, inherited and new simulated UI checkers, syntax and bytecode compilation. See `evidence/milestone45/regression_summary.json` and the canonical handover for final reconciled results.

**Open qualification:** externally verified income, actual cash flow, mixed-accounting-ledger reconciliation to bank accounts, historical forecast backtesting and calibrated prediction, live accounting integrations and FX quotes, real-browser/accessibility, multi-host PostgreSQL concurrency, independent security/penetration, deployment/backup/restore, performance/load, tenant audit and regulatory accounting/tax/legal review. These must not be reported as completed.
