# AI-CEO — Executive Decision Engine


## Purpose and safe authority boundary

the adds a native, evidence-linked decision-and-execution review loop to the same selected-company control plane used by Corporate Objectives (37), Project Portfolio (38), Workforce Intelligence (39), Corporate Finance (40), the canonical AI model gateway and the existing the native admission/worker. It is an owner-supervised decision assistant, **not an autonomous CEO authorized to alter policy or spend money outside the existing executor**. Options and scores are deterministic scheduling heuristics. Neither uploaded evidence, manual owner measurement, a completed model request, nor the owner's acceptance of an AI draft establishes independently verified commercial or financial success.

The implementation operates on two to six separate **research-type** canonical projects associated with one **active company-scoped corporate objective**. Each assignment pins a current company agent, an enabled model provider, an explicitly phrased deliverable, privacy class, step/token limits and a maximum canonical model cost in integer microUSD. An owner supplies restrictions and optional exact existing internal finance-budget references. The projects need actionable portfolio plans and non-expired execution dates, no outstanding dependencies, feasible owner-entered agent allocation and adequate existing canonical model budget. A measured objective needs valid non-contradictory key-result evidence; absence or disagreement remains an approval blocker, never invented as zero progress. The assigned agent must be active and available, and the canonical admission path enforces the final existing model route, tool/grant, budget, token, identity and privacy permissions.

## Functional workflow

1. In **Companies**, sign in and select the active company **as its current owner**. Complete a company-level active Objective with a current measurable key result; add at least two eligible research Projects with portfolio plans and explicit AI-agent allocations; configure an enabled model route, agent grants and sufficient per-project microUSD budgets. Financial references, when selected, are owner-maintained internal records with verified local receipt/balance conservation, **not** bank balances or permission to fund model usage.
2. Open **Executive Decision Engine**. Create a cycle for the objective with 2–6 distinct project/agent/provider deliverables, explicit per-assignment exposure limits, owner restrictions and optional finance-budget IDs. Creation is idempotent on a company-specific `request_key`; same key with changed mandate is refused. Source inspection captures scoped objective measurement quality, project plan/priority/date, portfolio dependencies and unresolved risk severity, owner-entered allocation percentages, canonical project model spent/held/available figures, and relevant internal finance reports with owner attestation disclosures. Snapshot digest and audit receipts fence revisions and provenance. The list and details show blockers instead of silently turning unknown evidence into authorization.
3. Compare two alternatives: **priority-first sequential** (one project admitted at a time; each prior draft explicitly accepted before next) and **balanced bounded parallel** (up to three simultaneous current delegations). Both disclose a per-assignment sum of **worst-case model-run exposure** in microUSD; this is neither actual settled spend nor an ROI prediction. Duration is explicitly unknown; score is a reproducible formula using owner-entered priority, risk weights and planning allocations, not a financial or quality forecast.
4. Review the exact still-current source digest and option digest. Only the current company owner can approve. Both options remain drafts until approved. Approval previews each eligible native executor template under the existing policy; it creates no execution itself. Editing the observed objective, portfolio, allocation, finance chain/balances or model budget outside a verified native delegation invalidates approval or subsequent admission; the owner must observe/replan and review the new hash. Blocking source discrepancies prevent approval outright.
5. The owner explicitly **delegates** a selected project. The existing native admission computes an immutable scoped template, generates a canonical `AgentExecution` and reserves model budget under a dedicated internal `executive:` idempotency namespace. Client-supplied native `executive:` keys are prohibited. The real worker, not the executive module, settles model cost and generates its output. Sequential admission requires prior draft acceptance, and parallel admissions remain subject to the existing native worker/provider quotas and each project's available budget.
6. The owner **verifies** the native execution by exact saved execution/template identity, canonical work-result digest and settlement integrity. An active execution stays pending. Completed model output is shown as a **model-generated draft**, never business success; acceptance/rejection is an independent owner decision over the exact output hash. Failed, cancelled, or uncertain outcomes cannot be replayed as if they never ran. A completed project accepted in a prior wave remains excluded from the next wave.
7. **Cancel** asks the native executor to cancel unfinished work. Cancellation does not erase its real or uncertain costs. **Replan** is available only when there are no active, unreviewed or unsettled/uncertain operations; it carries forward verifiable previous outcomes and creates a fresh observation, two fresh alternatives and a new review requirement. The audit remains append-only within the current database, subject to the documented administrator-tampering limitation.

## Current-provenance contract

- **Objective:** the current key-result quality, owner attestation or source-linked canonical record with its source digest. No independent proof of market value is implied.
- **Portfolio:** the owner-reviewed plan, due dates, dependency readiness, risk severity and explicit planning allocation percentage. Planning capacity is not measured employee uptime or available engineering hours.
- **Workforce:** the capacities and reviews remain the authoritative separate observational layer; they do not grant executor permission or approve AI output. the does not automatically assess employee performance, hiring, salary or workforce decisions.
- **Corporate finance:** the verified **internal owner-maintained** budget references and receipt/balance checks. No external invoice authenticity, bank transaction, settlement, currency conversion or payment authority is claimed. These records are not added to the canonical model spending ledger.
- **Native worker:** Immutable request template, canonical owner-scoped admission, per-project `held_micro_usd` and `spent_micro_usd` accounting, worker receipts and the result JSON; unknown or unsettled native effects block replan/re-admission. External model output truth is not independently verified.
- **Audit:** Per-company contiguous SHA-256 chain over actor, event, prior digest and timestamp, combined with workspace receipt head. A database administrator can still rewrite this internal history; it is not an independently witnessed immutable log.

## API and implementation

All paths begin `/api/companies/{company_uuid}/executive`. Every request requires authentication, matching `X-Workspace-ID`, current `X-Workspace-Revision` and current owner status. Mutations also require `X-CSRF-Token`. Canonical UUIDs, strict Pydantic payloads, bounded inputs, one-time revision checks and database transactions protect owner-reviewed state changes.

| Method | Route | Meaning |
|---|---|---|
| `GET` | `/` | Bounded current company decision list and executive revision |
| `GET` | `/history` | Validate and return bounded latest audit receipts |
| `POST` | `/cycles` | Owner creates source-linked decision cycle with request-key idempotency |
| `GET` | `/cycles/{id}` | See exact observed snapshot, alternatives, blockers and delegations |
| `POST` | `/cycles/{id}/observe` | Refresh an unapproved draft from current sources (revision) |
| `POST` | `/cycles/{id}/review` | Approve/reject exact source and option digests (revision) |
| `POST` | `/cycles/{id}/delegate` | Authorize one exact project via canonical native agent admission |
| `POST` | `/cycles/{id}/delegations/{id}/verify` | Reconcile existing canonical execution without new model calls |
| `POST` | `/cycles/{id}/delegations/{id}/review` | Accept/reject exact verified model draft output digest |
| `POST` | `/cycles/{id}/cancel` | Cancel a current cycle and request native cancellation |
| `POST` | `/cycles/{id}/replan` | New review wave only after reconciliation; preserve prior verified receipts |

Creation uses `request_key`, `objective_id`, `assignments` (each with `project_id`, `agent_id`, `provider_id`, `deliverable`, `privacy_class`, `max_steps`, `max_output_tokens`, `max_total_tokens`, `max_cost_micro`), a nontrivial `restrictions` string and optional `finance_budget_ids`. Review requires `revision`, `source_digest`, `decision` (`approve` or `reject`), plus `option_id` and `option_digest` on approval. Delegation requires `revision`, `project_id`, `source_digest`. Verification, cancellation and replan require `revision`. Draft review requires `revision`, `decision` (`accept_draft` or `reject_draft`), `result_digest` from the exact observed canonical worker response. Replays and stale revisions fail closed. 160 cycles, 800 delegations, 16,000 receipts, 2–6 projects per initial mandate, five total decision waves (initial plus at most four replans) and other source-row caps apply per company; see engine constants and source validators for complete limits.

New and modified source paths: `aiceo/executive_engine.py`, `aiceo/executive_api.py`, `aiceo/models.py`, `aiceo/api.py`, `aiceo/db.py`, `aiceo/scheduling_admission.py`, `aiceo/scheduling_engine.py`, `aiceo/agent_api.py`, `migrations/versions/0041_executive_decisions.py`, `static/app.js`, and this document. Prior native worker and external effect authorization remain in force. Install into a **fresh** SQLite or appropriately provisioned PostgreSQL database using the standard `python -m aiceo.migrate` flow; the head is `0041` with **131 mapped SQLAlchemy domain tables**, plus the Alembic version table. No existing deployed application migration is presumed.

## Test evidence and reproducibility

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone41_executive.py
node --check static/app.js
node tests/milestone41_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone41_http_smoke.py
PYTHONPATH=.:tests python tests/milestone41_regression_runner.py
```

The focused backend cases exercise clean schema/foreign-key parity, strict company/CSRF/revision/UUID authority, idempotent and distinct mandates, deterministic alternatives, exact owner option/draft digest reviews, source drift, per-project budget holds and model settlement, simultaneous and serial native work, failed/cancelled/uncertain admission boundaries, replan no-replay and tamper checks. The DOM/UI tests use mocked controls and network interactions and **do not substitute for a real browser**. The multi-process HTTP scenario runs three independent Uvicorn processes and two workers against one persistent disposable SQLite database and a controlled local model endpoint; it checks two real native model calls, verification and explicit draft acceptance, source/ledger fencing, company scope and restart durability. For actual outcomes and command logs see `evidence/milestone41/`, `evidence/milestone41_verification.json`, and the canonical master handover.

**Unqualified gates:** cross-host PostgreSQL transactional concurrency, real-browser accessibility/UX and malicious-content handling, live external model/provider quality or outages, independent real-world business source evaluation, independent audit immutability, legal/financial/HR constraints, enterprise load and retention, Docker isolation, security review, disaster recovery and production deployment. the Corporate Strategy must preserve the evidence provenance and owner/admission gates rather than treating a heuristic plan as a binding strategic authorization.
