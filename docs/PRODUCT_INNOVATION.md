# AI-CEO Product and Innovation

**Scope:** Company-owner-controlled product discovery, specification, priority triage,
roadmap, bounded observation, feedback and internal release decision records.
This is not a continuous deployment system, a real-world customer research service,
or independent software quality certification.

## Installation and ownership

AI-CEO is a greenfield application. Install an **empty** PostgreSQL database using
`database/AI_CEO_MASTER_DATABASE.sql`, the sole canonical complete fresh-install
SQL. It defines 166 tables and is kept identical to complete SQLAlchemy metadata
by `aiceo.master_sql.ensure_matching()`. There are **no migrations**, conversion
steps, deployed customer schemas or historical data-upgrade paths. For isolated
local testing the SQLite fixture instantiates the equivalent full ORM schema.

All the records are scoped to one selected company and a current member
with owner authority; existing authentication, selected-company revision headers,
CSRF and corporate audit controls apply. Other roles cannot create, review,
modify, or read the owner's Product and Innovation register. No new power is
granted to an AI agent, team, connector, platform owner or scheduler.

## Data model

Eight additions to the canonical SQL and ORM models:

| Table | Contents |
|---|---|
| `product_initiatives` | Company/project-linked problem, audience, hypothesis, KPI, source digest, owner review |
| `product_requirements` | User stories, acceptance criteria, bounded impact/effort/confidence and priority score |
| `product_roadmap_items` | Requirement references, target date, reviewed milestone and explicit completion |
| `product_experiments` | Bounded method/sample/duration, approved plan and owner-reported observations |
| `product_feedback` | Dated channel/classification, reported consent and optional requirement link |
| `product_acceptances` | Requirement, test steps/outcome, source tier, original initiative source digest, exact evidence snapshot and review |
| `product_releases` | Versioned immutable requirement/roadmap manifest and authorization/withdrawal |
| `product_receipts` | Company-scoped SHA-256 linked original and transition receipts |

New Workspace audit-head fields track current receipt sequence, digest and
revision. The chain is **local tamper detection**, not independent notarization or
protection from a fully privileged database administrator. Original creation
receipts bind content digests and association IDs; source and lifecycle revisions
are checked before new approvals. All requests use bounded typed fields and
idempotency keys; replay of changed content or a completed transition is denied.

## Reviewed product workflow

1. Select the company and a preexisting project. Draft an initiative stating a
   product problem, intended audience, unverified hypothesis and success metric.
   Review the exact project and optional Portfolio fingerprint to activate it.
   If that canonical Project/Portfolio source later changes, the company owner can
   use a **separate source-refresh review** (`POST /initiatives/{id}/rebase`) with
   the current initiative revision and source digest, a written rationale, and
   `acknowledge_invalidation=true`. This records an immutable
   `initiative.rebased` audit receipt, replaces the current source fingerprint,
   and invalidates **all prior acceptance evidence for future releases**.
   New acceptance records must be created and approved under the refreshed
   source. Historical release decisions remain visible, marked with their
   `basis_current=false` status when the source/basis is no longer current.
   The refresh does not relabel old acceptance as current and cannot silently
   transfer release authority. It is owner-controlled, capacity-bounded, and
   never changes Portfolio or Finance records.
2. Add requirements with explicit user stories and measurable acceptance criteria.
   Priority is an ordinal **impact x confidence x 100 / effort** score (inputs
   1-5); this is not predicted return, demand, conversion, cost, or business value.
   A company owner must separately review each requirement.
3. Create and approve roadmap milestones linked only to reviewed requirements.
   Create bounded prototype/desk-research/owner-managed-field experiments with
   declared sample caps and durations. Reporting is owner-entered and may not
   exceed the approved sample cap or positive-count total.
4. Capture consent-labelled feedback, without treating owner-entered customer
   reports as verified source records. Customer reports require explicit recorded
   permission. The feature does not contact people or grant consent retroactively.
5. Record an explicit requirement acceptance with repeatable steps, observation,
   pass/fail and one of three source types:
   - **`owner_test`:** owner-only attestation, explicitly unverified; its approval
     requires the additional `acknowledge_unverified=true` flag;
   - **`completed_run`:** a finished same-project canonical AI run with actual
     output hash and timestamp. This proves an internal model completion, **not**
     software correctness, independent QA or external business success;
   - **`portfolio_milestone`:** previously owner-accepted same-project Portfolio
     milestone whose source receipt/evidence remains current, which is not an
     independent test certification.
6. Mark a reviewed roadmap milestone complete **only after** every referenced
   requirement has a current approved passing acceptance.
7. Create a versioned immutable release manifest referencing reviewed
   requirements, current passing acceptance records and optionally completed
   roadmap milestones. Recheck source digests and exact revision at owner approval.
   An `authorized` release means **only** an internal decision record; it does
   not deploy, publish, advertise, contact customers, spend money, change budgets,
   run agents or override Portfolio/Finance/Risk authorization. Owner withdrawal
   changes the internal release state, not an external deployed environment.

A changed canonical source invalidates new approvals. Source refresh does not
restore old evidence or authorize an old release anew: repeat the requirement
acceptance workflow under the newly approved source. No background watcher or
external user study automatically runs; real customer demand remains unknown
unless independently established by a future, explicitly authorized workflow.

## HTTP API (current selected company)

Root: `/api/companies/{workspace_id}/product-innovation`

| Method | Route | Meaning |
|---|---|---|
| GET | `/` | Owner register dashboard and source-based counts |
| GET | `/history` | Audited receipt chain (last 150 records) |
| GET | `/initiatives/{initiative_id}` | Single initiative and linked records |
| POST | `/initiatives` | Draft one source-linked initiative |
| POST | `/initiatives/{initiative_id}/review` | Approve/reject exact initiative |
| POST | `/initiatives/{initiative_id}/rebase` | Owner-reviewed current Project/Portfolio source refresh; invalidate prior acceptance |
| POST | `/initiatives/{initiative_id}/requirements` | Draft a testable requirement |
| POST | `/initiatives/{initiative_id}/roadmap` | Draft a milestone |
| POST | `/initiatives/{initiative_id}/experiments` | Draft a bounded experiment |
| POST | `/initiatives/{initiative_id}/feedback` | Record consent-labelled feedback |
| POST | `/initiatives/{initiative_id}/acceptances` | Draft a source-linked acceptance |
| POST | `/initiatives/{initiative_id}/releases` | Draft an internal release manifest |
| POST | `/{requirements,roadmap,experiments,acceptances,releases}/{item_id}/review` | Exact owner review of supported record |
| POST | `/experiments/{experiment_id}/outcome` | Report bounded owner observations |
| POST | `/roadmap/{roadmap_id}/complete` | Complete after current passing acceptance |
| POST | `/releases/{release_id}/withdraw` | Withdraw authorized internal record |

Each POST supplies the selected-company headers, CSRF, a validated request body,
current revision and immutable digest where review/transition requires them.
The `/history` and dashboard reads recheck local audit and original record links.
The browser interface provides the same owner operations and clears cached data
on company changes. External deployment capability is explicitly `false`.

## Local verification

Run from the application root:

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone48_product_innovation.py
node --check static/app.js
node tests/milestone48_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone48_http_smoke.py
PYTHONPATH=.:tests python tests/milestone48_regression_runner.py
python -m aiceo.master_sql  # regenerates the canonical full master SQL in development
```

The 3-process Uvicorn smoke test creates **one new SQLite database** and tests
initiative and requirement approval, owner-attested acceptance, roadmap gate,
internal release authorization, duplicate denial, withdrawal after restart,
full audit history, model-spend separation and 166-table fresh-schema parity.
Synthetic records, owner attestations and mock DOM/API interface checks are **not**
real browser acceptance tests or real customers. See exact final per-test results
in `evidence/milestone48/` and `evidence/milestone48_verification.json`.

## Open gates

Full PostgreSQL deployment and multi-host locking/concurrency; real browser and
accessibility testing; permission and adversarial audits; real completed AI run
quality and delivered-product QA; independently verified customer feedback;
privacy rights and retention of customer-submitted data; live model/provider and
external-source tests; actual container deployment, disaster recovery and load;
release infrastructure/rollback, external notifications and commercial outcomes.
Do not treat any of these as completed or infer permission to bypass established
company, finance, provider, or native execution controls.

**Roadmap handoff:** the Sales Operations remains planned (CRM, pipeline,
qualification, consent/opt-out, deduplication and separately authorized outreach).
