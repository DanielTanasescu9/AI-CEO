# Human Workforce Management

## Canonical identities

- HumanEmployee is a separate company-scoped record from canonical AI Agent, account User/Membership and organizational position; linking is explicit and one-time.
- Employee UUID and numeric employee number never change. The founding company creator reserves number 1 for explicit owner-reviewed enrollment; other employees use 2 onward, with no reuse after offboarding or redaction.
- Name spelling corrections preserve the immutable UUID/number and increment the employee revision and tamper-evident metadata receipt chain. Receipts omit names, private tasks and emails.
- One company identity and account/authorization source remains authoritative; no independent HR login or HR-based model/tool/finance privilege is introduced.

## Owner/employee control flows

1. Create company using normal bootstrap, then explicitly select it. Company owner enrolls a human draft. Company members can be linked only once and must be current in the selected company; the founder only gains number 1 on explicit record creation.
2. Owner reviews and activates employee status. They use Companies for separate invitations/access, Organization for organizational positions, and Human Workforce for personnel records/tasks.
3. Owner assigns a manual human task, optionally associated with an existing company project. The linked employee may mark their own task in progress/submitted/blocked; only the owner can accept submitted work as completed. This never dispatches an AI run or creates a payment.
4. Owner suspension or offboarding calls canonical membership revocation, retires the current organizational assignment, detaches reporting dependencies and freezes unfinished human tasks in a single transaction. Current company owner count is guarded against dropping to zero; account authentication is checked on every request and worker dispatch.
5. Offboarding is irreversible for the HR identity. Owner-reviewed post-offboarding redaction requires exact UUID, employee number and revision and minimizes HR name/task text. Immutable IDs and metadata audit remain; backups, company audit, invoices, and Member/User records may require independent legal retention/deletion action.

## Security and privacy boundaries

- Company-selected, authenticated, CSRF-checked bounded JSON API at `/api/companies/{workspace_id}/human-workforce`, with per-company membership and strict revision conflict checks.
- `owner` sees the company HR inventory; a current linked `viewer` sees only their own record and task progress. No listing or mutation of colleagues' personnel records is available to viewers.
- Do not use this as a regulated HRIS without appropriate employee notice, lawful basis, configurable retention/erasure procedure, backup purge review, data-at-rest encryption, audit controls, and a production privacy/security qualification. Current receipts hash a local chain but are not independent third-party signatures.
- Metadata export is owner-confirmed and excludes names, emails and task bodies; it is not a restorable backup.
- A suspended person's previous membership/permissions cannot be restored by re-activating an HR record. A fresh company invitation is required where applicable.

## Source and verification

- `aiceo/human_workforce.py`, `aiceo/human_workforce_api.py`, `aiceo/models.py`, `aiceo/api.py`, `aiceo/db.py`, `aiceo/scheduling_engine.py`, `static/app.js`, `migrations/versions/0036_human_workforce.py`.
- Focused backend contract `tests/test_milestone36_human_workforce.py`; mocked UI checks `tests/milestone36_ui_checks.mjs`; real local HTTP/API restart `tests/milestone36_http_smoke.py`.
- Other company/worker tests must continue passing; test environments with missing external vendors or PostgreSQL do not qualify those targets.

**Next planned milestone:** 37 — Corporate Objectives. See the sole root `docs/ARCHITECTURE.md` for authoritative statuses and evidence paths.
