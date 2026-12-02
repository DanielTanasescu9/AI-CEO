# AI-CEO AI Workforce Lifecycle

Application v0.35.0 • Development implementation with validation limitations • 65 roadmap remains in the single root `docs/ARCHITECTURE.md`.

## Identity and authority

Every AI employee is the existing canonical `Agent` row and retains the original UUID across onboarding, active employment, suspension, reassignment, availability changes and retirement.  `Workspace` is the tenant boundary. A the organizational position is an optional presentation/reporting assignment, never an authorization grant. Existing owned `User`, `Membership`, `Project`, `Provider`, `ToolGrant`, `Run`, `Reservation`, `AgentExecution`, `CollaborationTeam`, `TeamAssignment` and `SkillVersion` remain canonical; no separate model or finance ledger exists.

- New `POST /api/agents` and `/api/companies/{company_id}/workforce/agents` create unprivileged disabled drafts. Existing bootstrap agents remain legacy active until the owner explicitly adopts them.
- `workforce_managed` is a boolean compatibility fence for legacy profiles; once adopted, an employee can leave suspension only through a currently authorized owner approval. Retired IDs cannot be recycled or reactivated.
- An active managed employee must have an eligible pinned provider with reviewed chat capability, one or more active company projects, explicit owner approval, available status and a finite parallel-run limit. A compatible agent-specific or project-wide skill version can be assigned only when current and reviewed.
- Current execution, tool, provider, privacy, budget and company policy remain the authority. Role titles, team membership, staff availability and skill allocations cannot override them.

## Operations and API

The owner-only endpoint root is `/api/companies/{company_id}/workforce`. Use current company selection and `X-Workspace-ID`, `X-Workspace-Revision`, and anti-CSRF cookie/header for write requests. The server requires active company ownership; it does not trust UI-only role checks. JSON inputs use strict fixed schemas and bounded sizes.

| Method | Path | Exact operation |
|---|---|---|
| GET | `/` | Company AI employees, projects and providers, with bounded lists |
| GET | `/agents/{id}` | Owner-only detailed employee status, authority, assignments, run counts, verified history |
| POST | `/agents` | Create disabled unprivileged draft |
| POST | `/agents/{id}/adopt` | Adopt historical legacy identity; disable standing privileges until explicit reauthorization |
| POST | `/agents/{id}/configure` | Review instructions/model/capacity; changed active policy requires suspension |
| POST | `/agents/{id}/projects` | Assign or revoke exact company project |
| POST | `/agents/{id}/skills` | Assign or revoke eligible exact active skill version |
| POST | `/agents/{id}/activate` | Owner reason and current reviewed policy required |
| POST | `/agents/{id}/availability` | Mark available or unavailable; unavailability seals old authorization |
| POST | `/agents/{id}/suspend` | Revoke live authority, grants and pending team participation |
| POST | `/agents/{id}/retire` | Irreversible retirement, historical ID preserved, direct-report safeguard |

Every non-create mutation expects the exact current `revision`; no best-effort revision override. A received `409` requires a fresh owner review. The browser does not cache protected company data in local/session storage and clears its workforce detail on company switch/sign-out.

## Persistence and bounds

the fresh schema revision is `0035`, with 101 domain tables. It adds 11 columns to `agents` and three company-scoped tables: `workforce_projects`, `workforce_skills`, `workforce_receipts`. The receipt sequence and SHA-256 chain head stay on the original agent, with an exact company/actor/agent identity and timestamp in each event. This detects certain unauthorized edits; it is **not** an append-only external log or protection from database administrator compromise. An employee's full bounded 400-receipt chain is verified when a detail is opened or a new change is committed; only the last 100 are displayed in the UI. Other limits: 40 project assignments, 40 skill allocations, 1,000 agent inventory entries per company, 100 live team inventories, 1,000 active execution cancellation requests and at most 16 running calls per employee. Reach a limit and the operation fails closed instead of silently truncating data.

## Native execution and safety

Model admission and dispatch, autonomous execution, team coordination, schedule/event origin checks, and skill invocation use the existing canonical worker. Revocation is checked again before an external model call. Suspending an employee disables its current tool grants and team participation, cancels pending offers and cooperatively requests cancellation of active autonomous work. Already dispatched, uncertain, cancelled and completed runs remain in their original ledger with original agent and owner identity. The application does not claim that a dispatched provider call can be rolled back, nor does it release uncertain holds without reconciliation.

Authority cutoffs mean reactivating a previously suspended/unavailable employee does not automatically reauthorize an earlier frozen agent execution, schedule, event rule or team context. Reviewed new work is admitted with the new cutoff. Project/model/skill scope changes also require fresh activation; no automatic role-based privilege inheritance exists.

An existing the active organizational position remains linked by canonical agent ID during suspension. Permanent retirement attempts to retire the position under the organization module's exact reporting-line checks; direct reports must be reassigned before retirement when appropriate. the will provide separate human employee records; this implementation is not a human HR/payroll/PII module.

## Validation and release limitations

- the focused test module: `python -m pytest -q tests/test_milestone35_workforce.py`.
- Combined inherited modules: `bash run_tests.sh` (each historical module isolated to avoid a known combined-process teardown stall); `node tests/milestone35_ui_checks.mjs` mocks DOM/API, not actual browser layout.
- Fresh SQLite migration, actual loopback HTTP, three API process starts, two worker starts, suspension before external request, exact reactivation, one controlled model request and conserved money: `PYTHONPATH=. python tests/milestone35_http_smoke.py`. The master and `evidence/milestone35_verification.json` record final executed results.
- Important remaining qualification: PostgreSQL multi-host transaction isolation and real provider accounts, browser navigation/accessibility, Docker/rootless sandbox isolation, public network ingress, scale, live model quality, disaster recovery, independent security audit and rights/CI/release gates. SQLite local test evidence is not a production safety guarantee.

## Implementation paths

- `aiceo/workforce.py`, `aiceo/workforce_api.py`: canonical lifecycle, model/skill/project/owner checks and audit.
- `aiceo/models.py`, `migrations/versions/0035_workforce.py`, `aiceo/db.py`, `aiceo/initdb.py`: fresh schema and persistent identity extensions.
- `aiceo/services.py`, `aiceo/worker.py`, `aiceo/agent_engine.py`, `aiceo/collaboration.py`, `aiceo/scheduling_engine.py`, `aiceo/event_engine.py`, `aiceo/skills.py`: unchanged canonical execution authority and new cutoff checks.
- `aiceo/api.py`, `static/app.js`: owner API and working AI Workforce UI.
- `tests/test_milestone35_workforce.py`, `tests/milestone35_ui_checks.mjs`, `tests/milestone35_http_smoke.py`: contract tests, interface logic and real-process restart fixture.
