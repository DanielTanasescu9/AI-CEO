# Project and Portfolio Management


## Product workflow

1. In **Companies**, select your active company. Existing company owner permissions are required for all portfolio reads and writes. Existing Projects remain authoritative; create a project there first.
2. In **Project Portfolio**, create a plan for the canonical project and choose an accountable human company membership or active/available AI identity, priority 1 (critical) to 5 (deferred), start/target dates and optional linked active department and corporate objective. Changing a plan does not change the project's approved execution budget.
3. Add project milestones and explicit dependencies between any two reviewed project or milestone nodes. The project automatically depends on every non-cancelled milestone in that same project; explicit duplicate/cycles, including cross-project cycles, are rejected. Milestone acceptance requires a note and exact owner-attestation or validated canonical source. Sources must belong to this company and exact project. Invalidation or drift marks the evidence quality unknown until re-reviewed.
4. View blocked projects and overdue milestones, record dated planning allocations for one human company member or active AI agent, inspect 100%+ overlapping resource percentages, and note unverified HR capacity or currently unavailable assignments. These estimates are not time-sheet data, capacity predictions or staff availability guarantees.
5. Create risks and escalate/resolve them with owner-reviewed notes; a successful AI task never closes a business risk automatically. Suggestions for decreasing entered capacity or rescheduling overdue milestones are deterministic proposals, not autonomous optimizations. Creating a proposal makes no change. Applying requires unchanged snapshot SHA-256, target revision, policy/owner/CSRF checks and is one-time; rejection is auditable.
6. Inspect persistent portfolio history, retained per-company monotonic revisions and SHA-256 receipt hashes. A full historical chain is revalidated before mutation and audit reads, but a database-administrator adversary could change both data and hashes; it is not an external digital signature.

## API and implementation

- `aiceo/portfolio_engine.py`: canonical resource references, parent/milestone graph, current source eligibility, owner-only revisioned admission, capacity-overlap sweeps, bounded incident risks, snapshot-bound recommendations and historic receipt verification.
- `aiceo/portfolio_api.py`: strict Pydantic request bodies for `/api/companies/{workspace_id}/portfolio/...`; current company-session revision, owner check, active company and CSRF are enforced by the existing authentication/control plane.
- `aiceo/models.py` and `migrations/versions/0038_portfolio_management.py`: workspace portfolio revision/head columns and seven additional domain tables (plans, milestones, dependency links, allocation records, risks, proposals, receipts). Fresh schema check uses Alembic 0038, 117 domain tables. New schema extends the application; there is no data import/migration of a different deployed product.
- `static/app.js`: a Project Portfolio workspace with live scoped list refresh, editable forms, manual review paths, status/risk panels, dependency graph, conflict/warning display, and clearing on company switch. No separate frontend framework or paid provider is required.

## Boundaries

- Company owners alone review portfolio planning; plan-level accountable owners are informational and gain **no administrative or executable permissions** from that label. Earlier project/worker/action/budget controls remain authoritative; no `Run`, tool grant, workflow step, human HR, or financial ledger is created by a portfolio review.
- 200 plans/company, 40 milestones/plan, 600 dependency links, 600 allocation rows, 30 allocations/plan, 400 risks, 500 retained proposals, 16,000 retained receipts/company. Actions reject capacity overflow; no background pruning or anonymizing purge.
- Owner-attested outcomes are human assertions. Canonical run/task/artifact evidence establishes existing record eligibility, not economic outcomes or business causality. Missing/stale evidence is explicitly unknown; current capacity percentages are manually entered, not measured.
- PostgreSQL multi-host locking, real browser/accessibility, external live providers, cross-company adversarial infrastructure, realistic workforce/time-sheets, load and production security are still unqualified. Full resource optimization, productivity analytics and financial operations belong to future roadmap milestones.

## Local verification

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone38_portfolio.py
node tests/milestone38_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone38_http_smoke.py
PYTHONPATH=.:tests python tests/milestone37_regression_runner.py --jobs 6 --timeout 240 --out evidence/milestone38/checks
```

The local HTTP test uses three distinct Uvicorn processes and a fresh disposable SQLite schema. Its synthetic company creates two projects, verifies dependency blocking across restart, checks an overlapping 135% owner-entered allocation, creates and applies a reviewed reduction once, rejects duplicate approval, and verifies that the dependent project becomes ready only after the owner's acceptance and completion of its prerequisite. Zero model calls/spend are expected. Separate Node tests mock the DOM/transport; they are not browser E2E qualification. See `evidence/milestone38_verification.json` and `evidence/milestone38/` for exact current-run results.
