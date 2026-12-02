# Organizational Optimization


## What the module does

The selected company owner can establish a bounded hypothesis about a particular process, capture a reproducible baseline from existing company records, review an advisory optimization plan, later record a separately executed human intervention, and inspect owner-reviewed before/after observations. There are no endpoints which apply process changes, alter organizational structures, change provider selections, increase budgets, rank or terminate people, run an agent, edit source code, email staff, or rollback work automatically.

All recommendations are heuristic, not verified diagnoses. The platform records advice, source fingerprints, relative recorded changes and owner attestations. It does **not** claim that the recommendation caused a result or that self-reported operational records have been independently audited. Material interventions require a **separate existing-system authorization**; plan approval here is not that authorization.

## Four source-linked observation categories

| Focus | Canonical records | Observed value | Qualification |
|---|---|---|---|
| `run_cycle_seconds` | completed AI `Run` rows | elapsed time between run creation and finish, seconds | Internal timestamps, not independent task quality verification |
| `model_settled_micro_usd` | `ModelUsage` with `settled` status and same-company `Run` lineage | recorded settled micro-USD per usage | Not externally reconciled with provider invoices; unsettled rows excluded |
| `human_task_cycle_seconds` | completed `HumanTask` rows | elapsed time between task creation and owner-accepted completion | Process-level metrics only; no employee ranking or inference |
| `ticket_resolution_seconds` | closed `CustomerTicket` rows | elapsed time between manual intake and owner-recorded resolution | Internal manual ticket state, not independent SLA/customer verification |

Optional project filtering applies where canonical records have project lineage; tickets have no project attribution and reject the filter. Source scans are bounded to 5,000 company rows per selected source. Source records that are in-window but nonterminal are fingerprinted and excluded from averages. The baseline and follow-up are two **equal-length, disjoint calendar-date windows**, each up to 90 days. Follow-up can only be evaluated once its window is completely past. No external data or live telemetry is collected by .

Reported statistics are sample count, exact sum, rational average, integer median, nearest-rank p95, maximum, and count above twice median. For nonempty before/after samples, the relative improvement is exact integer arithmetic in basis points, with `null` when the baseline denominator is zero. Lower recorded values are conventionally preferable within the selected metric, but case mix, quality, selection effects, unrecorded costs and omitted outcomes can reverse that interpretation. These comparisons are **noncausal** and not randomized A/B experiments.

## Authorized workflow

1. Owner opens **Organizational Optimization** in the selected-company dashboard, selects focus, optional project, dated equal windows, hypothesis, proposed intervention, mandatory manual rollback plan and a capped estimate of any additional spending (default zero).
2. The backend captures an immutable baseline snapshot and hashed exact source references; a draft is inert.
3. The owner approves or rejects the **exact source-fresh advisory plan** with revision and digest checks. Empty baselines and stale evidence cannot be approved. This does not grant authorization for implementation or spending.
4. After the owner separately performs any change under the original tool/policy/approval workflow, they can attest the intervention, record its limitations and reference its external evidence. The platform computes a follow-up snapshot and noncausal comparison. Both windows must contain observations; missing results are not silently represented as zero.
5. The owner reviews the exact evidence and source freshness. Changes in either window block follow-up approval. A reviewed follow-up is required to close an active case.
6. The owner can pause, resume if baseline remains current, or withdraw a case. Withdrawal records a **manual** rollback state and evidence reference where applicable; no rollback is executed. All lifecycle operations generate scoped chained audit receipts.

The follow-up case UI distinguishes `draft`, `approved`, `paused`, `rejected`, `withdrawn`, `closed` and `unreviewed/reviewed` evaluation states. Failed/stale transitions must be retried by creating new cases or by using the permitted review path; existing receipts are not rewritten.

## HTTP interfaces and access

```
GET  /api/companies/{workspace_id}/optimization
GET  /api/companies/{workspace_id}/optimization/history
GET  /api/companies/{workspace_id}/optimization/cases/{case_id}
POST /api/companies/{workspace_id}/optimization/cases
POST /api/companies/{workspace_id}/optimization/cases/{case_id}/review
POST /api/companies/{workspace_id}/optimization/cases/{case_id}/evaluations
POST /api/companies/{workspace_id}/optimization/cases/{case_id}/evaluations/{evaluation_id}/review
POST /api/companies/{workspace_id}/optimization/cases/{case_id}/control
```

All interfaces require the session-selected company, active company owner, scope revision, CSRF authorization for writes, bounded strict JSON contracts and canonical UUID IDs. A candidate, customer or private employee record is not an allowed source type; public dashboard data omits personnel names and task descriptions. Company-specific idempotency keys protect creations. The optimization ledger has its own monotonic revision and local SHA-256 chain; it detects ordinary row edits but is not a cryptographic signature, off-site immutable ledger, or proof against privileged DBA rewriting both data and hashes.

## Database and integration

- One **new complete canonical** fresh-install PostgreSQL SQL at `database/AI_CEO_MASTER_DATABASE.sql`, with **191 mapped tables**; no migration chains, copied SQLite databases, customer datasets or infrastructure activation.
- Three new business tables: `optimization_cases`, `optimization_evaluations`, `optimization_receipts`; and three Workspace revision/audit fields. All existing model/table definitions are retained.
- `aiceo/organizational_optimization.py` implements read-only source scan, exact arithmetic, lifecycle and audit.
- `aiceo/organizational_optimization_api.py` implements strict authenticated routes.
- `aiceo/api.py`, `aiceo/models.py` and `static/app.js` integrate capabilities, schema and the owner dashboard.

## Verification and release limits

- the authenticated backend: **13/13** cases, including all four source categories, precise spend, stale source denial, two-company boundaries, employee-data minimization, human review and rollback audit.
- Previous 54 authenticated backend suites: **74/74** individually, **not** one full end-to-end global regression verdict.
- , 49, 51, 52, 53, 54, 55 simulated DOM/HTTP checks: **144/144**; simulation, not real browser acceptance.
- New three-process localhost HTTP smoke: PASS for persistence and source-linked owner review on disposable SQLite.
- Python compilation, JavaScript syntax, master SQL/model parity and cumulative ZIP checksum/manifest verification: see `evidence/milestone55_verification.json`.

**Open acceptance gates:** actual PostgreSQL fresh-install/locking and multi-host concurrency, real authenticated browser and accessibility, full previous 47 regression, independent security/privacy/retention assessment, source-data quality and model-provider billing reconciliation, external systems and objectively validated workflow improvement. No production authorization is implied. Next the is **Advanced Governance**, including policy-as-code, scoped delegations and separation-of-duties tests.

## Reproduction

```sh
python -m aiceo.master_sql
PYTHONPATH=.:tests pytest -q tests/test_milestone55_organizational_optimization.py
PYTHONPATH=.:tests python tests/milestone55_http_smoke.py
node tests/milestone55_ui_checks.mjs
node --check static/app.js
python -m compileall -q aiceo
```
