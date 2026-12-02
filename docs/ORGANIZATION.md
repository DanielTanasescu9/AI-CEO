# AI-CEO — Organizational Management

the implements a **durable organizational chart inside the existing the company boundary**. It is not a second company, authentication, financial, runtime or permission system. No department, role, reporting structure or employee is installed by default. A company owner configures its own structure.

## Start and operate

From the cumulative application root:

```bash
python -m pip install -r requirements.txt
python -m aiceo.dev
```

Open **Companies** and select an active company; open **Organization**. The first chart is empty. The owner can create, rename and reparent departments; create/edit/retire roles; assign a current company member or an enabled AI agent to a role in a department; set a position title, written responsibilities and a managerial `reports_to` reference; reassign or retire a position. A position has exactly one subject (member or AI agent). All structural changes require current company ownership. Departments and role hierarchy have independent parent relationships. The reporting line relates positions, not company membership or worker authority.

The chart shows nested departments, assigned positions and manager links. Other tabs offer inventories for departments, roles and positions, and an owner-only immutable change history view. Owners may export a deliberately allowlisted organization-metadata snapshot after confirming the currently displayed revision. That export is JSON with an integrity hash, not a restorable backup, a physical purge or an export of private messages and canonical work.

Only an owner can grant an organizational role one or both of:

- `organization.read` — read a bounded, currently assigned department subtree.
- `organization.department.edit` — edit the written description and responsibilities of a department inside that subtree; read is implicit.

Role inheritance follows the currently active parent-role chain, subject to department scope. Neither roles nor titles ever grant company ownership, model/provider access, financial authority, secrets, tools, source ownership, workflow gates or protected-action approvals. Company membership and existing native authorization remain authoritative. A viewer with no active assignment/grant cannot read the chart. Disabling a member or assigning a different organizational role takes effect on the next request. Org roles do **not** make an AI agent an authenticated human API caller.

## HTTP API (current company scope)

Root `/api/companies/{company_uuid}/organization`. Read endpoints use signed-in current company context; write requests use JSON and CSRF, a current session selection and the same company scope on every request.

| Method / path relative to root | Who | What |
|---|---|---|
| `GET /` | owner or viewer with `organization.read` | Current chart; viewer only sees its permitted subtree. Owner also sees company subject choices and receipt-head metadata. |
| `GET /history` | owner | Bounded recent receipts; server validates the **entire** per-company hash chain first. |
| `POST /departments` | owner | Create a custom department. |
| `POST /departments/{id}/structure` | owner | Rename, move or change department details at exact revision. |
| `POST /departments/{id}/details` | owner or scoped `organization.department.edit` | Edit description/duties only; no hierarchy or authority change. |
| `POST /departments/{id}/archive` | owner | Archive an empty department after reassigning current children, roles and members. |
| `POST /roles` | owner | Create a bounded role, optional parent and optional department scope. |
| `POST /roles/{id}/update` | owner | Replace role fields/authorities with exact revision; revalidate inherited scopes. |
| `POST /roles/{id}/archive` | owner | Archive once no active child roles/assignments remain. |
| `POST /assignments` | owner | Assign one existing member or enabled AI agent, current role, department and optional reporting manager. |
| `POST /assignments/{id}/update` | owner | Change position/role/manager or explicitly reactivate a retired record; exact revision. |
| `POST /assignments/{id}/retire` | owner | Retire after reassigning all current direct reports. Retired identity is retained. |
| `POST /export` | owner | `{ "revision": <current-organization-revision> }`; owner-reviewed allowlisted metadata snapshot and SHA-256 digest. |

Responses and invalid requests use the established native FastAPI/SQLAlchemy permission, conflict and validation contracts: 403 for denied authority; 404 for missing/foreign resources; 409 for conflicting revisions, cycles, scope or lifecycle restrictions; 422 for invalid strict payloads. Revision conflicts require the user to refresh and review again, not a blind retry.

## Data, limits, authority, failure behavior

Fresh installation schema version `0034` adds `org_departments`, `org_roles`, `org_assignments`, `org_receipts`, plus three organization counters/head fields on existing `workspaces`. All records carry the canonical company ID. Foreign keys and unique constraints are backed by explicit same-company checks because ordinary single-column foreign keys alone do not prove tenant alignment. Each change increments an exact record revision, the company organization revision, and a per-company hash-chained receipt with existing application audit metadata. The chain is **tamper-evident during application reads**, not tamper-proof against database-admin compromise.

Boundaries per company: at most **200 retained departments, 200 retained roles, 500 retained assignments, 5,000 audit receipts, 32 hierarchy levels and 20 responsibilities per record**; the read-only history page displays at most 100 records while verifying the full retained chain. The chart and export reject oversized or inconsistent underlying records. Record retirement remains logical; capacity is not recycled or physically purged. There is one assignment per company member/AI agent, including after retirement; explicit reactivation retains the original identity. Owners cannot archive a role or department still needed by active dependents, or retire a manager with direct reports. Department, role and reporting cycles are denied. Changing hierarchy also revalidates existing inherited department scopes.

Organization changes do not revise frozen schedules, event rules, Operations playbooks, tool grants, native queue identities, billing records or workflow approvals. Thus newly granted organizational titles cannot authorize or expand an old execution. Company archive, membership revocation, provider policy and existing financial holds remain enforced at their original native boundaries; in-flight effects may settle or remain uncertain under those controls.

Exports retain company scoped department/role/position metadata and stable subject IDs. They explicitly **exclude user email addresses, agent prompt/output bodies, credentials, private messages, run contents and financial records**, plus all other companies. They are authenticated, owner-reviewed, revision-bound and audited. Organizational names, titles and duty descriptions are user-entered and may themselves contain personal information: export only to trusted destinations. The data is not a general portability or recovery format.

## Validation and release limitations

Use `python -m pytest -q tests/test_milestone34_organization.py`, `node tests/milestone34_ui_checks.mjs`, and `PYTHONPATH=.:tests python tests/milestone34_http_smoke.py` to reproduce scoped behavior, mocked DOM forms and actual local HTTP process restarts. `python evidence/milestone34/run_qualification.py` executes per-module isolated inherited and new tests, compares inherited case IDs, records known environmental failures, checks the fresh schema and Node cases. See the root `docs/ARCHITECTURE.md` and `evidence/milestone34/qualification/summary.json` for measured results. Historical evidence is retained unmodified.

This is a **development implementation**. Actual provisioned-browser interaction/accessibility, PostgreSQL and multi-host concurrent locking, real enterprise identity-provider integration, Docker isolation, real model/vendor behavior and production security/load remain unqualified. Human workforce HR/PII retention workflows, AI workforce lifecycle, budgets, advanced governance and independent verification remain future stages. No live model or HR decision is performed by configuring the organizational chart.
