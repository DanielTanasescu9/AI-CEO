# Corporate Objectives

This module introduces an owner-reviewed OKR and KPI register for **company**, **department**, and **project** scope. It observes canonical activity; it is **not an autonomous execution authority**. No organizational title, goal owner, progress score or milestone review grants access to models, tools, billing, company ownership, the approval engine, external messages or the filesystem.

## Using the application

1. Start a fresh AI-CEO installation (`python -m aiceo.dev`) and log in as the company owner.
2. Select the company explicitly, then open **Corporate Objectives** in navigation. All reads and writes require the selected company scope and current session-revision headers. Stale company tabs fail closed.
3. Create an objective with a title, period, owner (one current human member **or** one current non-retired AI agent), optional parent objective, and company/department/project scope. A company objective cannot have a department or project binding; the other scopes require their exact binding.
4. Create key results with a baseline, target, weight and freshness interval. Metrics may be **manual observations** or automatic counts of **completed native runs** or **owner-accepted human tasks**. The latter two can filter to an exact company project. Department objectives require reviewed manual evidence because a run/task has no trustworthy native department attribution.
5. For manual measures, add timestamped observations with a source and explanatory note. Owner attestations are labelled `attested`, never independently verified. Existing canonical run/task/artifact references are labelled `source_linked` only while the link remains eligible. Conflicting observations with identical latest timestamps, source loss and stale measurements result in **unknown**, never zero or success.
6. Use **Recompute** to persist a deterministic measurement snapshot and canonical source IDs (where relevant). The dashboard revalidates snapshot input evidence on reads. Changed source records or changed targets invalidate old progress until recomputed. Repeated recomputation of unchanged input within freshness returns the same snapshot.
7. Add due-dated milestones and record an explicit owner-reviewed evidence source and note when marking each achieved. Activate and complete only when all current KRs (or measured children), milestones and children satisfy the completion gates.
8. Inspect the owner-only bounded, hash-chained change history. Historical receipts do not erase or amend past events. The hash chain detects accidental/unauthorized database edits; it is **not** a digitally signed audit service, and an administrator controlling the DB can rewrite data and hashes.

The dashboard shows goal and child progress in basis points (0–10,000), with `null` progress on unknown, stale, contradictory or changed evidence. Parent goals roll up measured child progress alongside their own measurable KRs. A child must also be explicitly completed before its parent may be marked complete. Progress is an arithmetic measure, **not** independent evidence that a goal caused a business outcome.

## API summary

All paths are scoped under `/api/companies/{workspace_id}/objectives`, with existing authenticated session cookies, CSRF token for writes, `X-Workspace-ID`, `X-Workspace-Revision` and current owner membership. Request models reject unexpected keys; ID parameters are canonical UUIDs, and optimistic record revisions reject stale edits.

| Method | Path | Purpose |
|---|---|---|
| `GET` | base | Company-scoped objective dashboard and filters |
| `GET` | `/{objective_id}` | Objective, child and measurement detail |
| `GET` | `/history` | Audited change chain (bounded) |
| `POST` | base | Create a reviewed draft goal |
| `POST` | `/{objective_id}/edit` | Revise title, dates, owner and valid scope/parent |
| `POST` | `/{objective_id}/activate`, `/pause`, `/complete`, `/archive` | Owner state transitions |
| `POST` | `/{objective_id}/key-results` | Create key result |
| `POST` | `/key-results/{kr_id}/edit`, `/retire` | Revise/retire key result |
| `POST` | `/key-results/{kr_id}/observations` | Add timestamped manual evidence |
| `POST` | `/observations/{evidence_id}/retract` | Audited retraction |
| `POST` | `/key-results/{kr_id}/recompute` | Persist deterministic KPI snapshot |
| `POST` | `/{objective_id}/milestones` | Create milestone |
| `POST` | `/milestones/{milestone_id}/state` | Review milestone status and evidence |

## Persistence and bounds

The fresh-install Alembic revision is **0037**, extending existing 104 domain tables to **110**. Six new tables: `corporate_objectives`, `objective_key_results`, `objective_evidence`, `objective_snapshots`, `objective_milestones`, `objective_receipts`. The canonical workspace receives objective history head/revision columns; no other company’s data is used. Values use scaled integer thousandths, not floating-point arithmetic.

Per company (or per objective where noted) the explicit bounds are 250 objectives, 16 hierarchy levels, 16 key results/objective, 30 milestones/objective, 100 evidence observations/key result, 200 saved snapshots/key result, 15,000 audit receipts/company, and at most 5,000 rows scanned per canonical metric. Quota exhaustion returns a clear error rather than silently truncating evidence. Dates are canonical YYYY-MM-DD and measurement times must be timezone aware.

## Validation / operational limits

Use:

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone37_objectives.py
node tests/milestone37_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone37_http_smoke.py
```

The acceptance tests also exercise actual human-task acceptance and AI-agent ownership without granting execution authority. They cover multi-scope hierarchy, cycle and invalid move rejection, manual and canonical KPIs, conflicting/retracted/stale/outdated evidence, lineage, owner/foreign company denial, exact revisions, audited history integrity, source expiry, parent rollup, API restart and a fresh schema. The separate real HTTP test starts three Uvicorn processes with a local temporary SQLite database; it never contacts an external model. Node UI tests use mocked DOM/network, **not a real browser**. See the canonical master and `evidence/milestone37_verification.json` for actual final test outcomes and remaining gates.

**Operational testing:** check PostgreSQL concurrency, integrations, accessibility, data accuracy, privacy, sandbox isolation and load in the target environment. This module manages objectives; execution remains within the existing authorization model.
