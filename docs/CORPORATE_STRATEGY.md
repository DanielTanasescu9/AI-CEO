# Corporate Strategy

The Strategy screen is a functioning, current-company owner-only corporate planning register. It compares two conditional business market positions against current internal source records. It makes no unapproved financial, personnel, model or external-world action.

## Use the capability

1. Select an active company. Under **Corporate Objectives**, configure at least two active company-scoped objectives with fresh, measurable key results. the owner attestations remain explicitly owner attestations, not independently verified commercial facts.
2. Under **Project Portfolio**, create at least two projects with currently actionable owner-reviewed plans linked to the chosen objectives. Configure truthful resource allocations, priority, model budget, dependencies and risks; these planning shares are not measured labor-time capacity.
3. Open **Corporate Strategy → New strategy**. Name a market/target scope, provide distinct **Focused** and **Balanced** positioning premises, select objectives/projects, enter per-project planning capacity and conditional model exposure ceiling, owner-restrictions, review cadence and the JSON list of bounded premise statements. A `public_capture` premise requires the UUID of an actual completed **Web Research** request for one selected project. Optionally reference company Finance budgets and Executive Decision cycles (up to the bounds below).
4. Review the current source snapshot, explicit unknowns and blockers, two deterministic strategic alternatives, model available headroom, resources, risks, priority handoff suggestions and heuristic tradeoffs. Choose a feasible option and approve its **exact source SHA-256 digest, option digest and current strategy revision**. No projects are edited by approval.
5. Any suggested Portfolio priority adjustment remains **proposed**. To apply it, open **Project Portfolio**, perform a separate current owner/CSRF/revision-controlled edit using Portfolio's own protected API, and return to Strategy to confirm the new canonical revision. Otherwise withdraw the proposal. Resource share recommendations also remain advisory and require separately reviewed Portfolio edits.
6. When canonical objective evidence actually changes, record a measured follow-up. The comparison reports source-linked KPI deltas, never causal proof. Missing/contradictory outcomes require `reconsider`. For a new strategy wave, withdraw/confirm every open old proposal first, then explicitly **Replan** and independently review the new evidence and alternative.

## Authority and provenance

`GET /api/companies/{workspace_id}/strategy` lists company cycles. `/history` verifies the per-company hash-linked receipt head. `POST /cycles`, `GET /cycles/{cycle_id}`, `POST /cycles/{cycle_id}/observe`, `POST /cycles/{cycle_id}/review`, `POST /cycles/{cycle_id}/proposals/{proposal_id}/review`, `POST /cycles/{cycle_id}/followups`, and `POST /cycles/{cycle_id}/replan` implement the full bounded state machine. See `aiceo/strategy_api.py` and the strict JSON/Pydantic contracts for exact request fields.

Company owner role, selected session workspace, matching `X-Workspace-ID`, `X-Workspace-Revision`, authenticated CSRF and canonical UUIDs are checked on all write routes (and scope headers on reads). Review and follow-up use optimistic revision controls. Source snapshots include the actual objective/KR measurement states and quality, the plan/dependencies/risks/current owner-entered allocations, canonical Project model spending/holds, optional the verified *internal* budget receipt/head and the native executive states. Resource allocations from the same owner across all inspected company projects are considered, not just projects in the selected strategy. Different source revisions invalidate an earlier approval. Research receipts prove the **integrity of a local HTTP capture and its stored document bytes**, not truth, legality, freshness of an underlying economic claim or independent market verification. A stale/quarantined/missing/tampered critical source blocks review. Owner-entered hypothetical premises remain unverified; contradictory yes/no statements on the same fact key block review. Heuristic scores are deterministic scenario comparisons, **not ROI, revenue forecasting or evidence of achieved growth**.

The 0.42.0 migration adds 4 SQLAlchemy tables (`strategy_cycles`, `strategy_proposals`, `strategy_followups`, `strategy_receipts`) and the company strategy audit head; **fresh schema `0042`, 135 mapped domain tables**. Limits include 6 objectives, 8 projects, 20 premises, 8 internal finance budgets, 3 previous executive cycles, five review waves, 1000 proposals and follow-ups, 150 cycles and 16,000 internal strategy audit receipts per company. Unknown/current-source conditions fail closed. Local audit chains detect accidental or ordinary row tampering, but cannot resist a database administrator rewriting the full database/history. No independent external timestamp signing.

## How to verify

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone42_strategy.py
node --check static/app.js
node tests/milestone42_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone42_http_smoke.py
PYTHONPATH=.:tests python tests/milestone42_regression_runner.py
```

The local three-process HTTP fixture registers a disposable owner, creates two measured objectives and two linked portfolio projects, compares and approves the two alternatives, verifies separate canonical Priority edits and confirmations, measures a changed KPI, replans and re-reads the source/review chain after two restarts. The research fixture makes a genuine loopback HTTP request but does **not** visit or independently certify real business sources. The frontend check executes JavaScript through a synthetic DOM/HTTP harness, **not** a browser. Evidence, exact test counts, scripts and logs reside under `evidence/milestone42/` and `evidence/milestone42_verification.json`.

## Operational considerations

The module does not perform autonomous market discovery, competitive research, independent validation experiments, resource scheduling, provider calls, marketing publication, financial settlement, recruiting, payroll, policy changes or execution of proposed strategic actions. The existing native Executive Decision Engine remains the owner-reviewed path for any later explicitly authorized AI execution. Production-browser behavior, accessibility, live public-source truth, full market-result quality, actual capacity utilization, PostgreSQL multi-host transaction/replay behavior, external audit durability, scale, privacy/legal/security audits, external banking and deployment operations remain outstanding. These are independent qualification tasks, not hidden capabilities of .
