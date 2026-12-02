# Advanced Governance.


## Purpose and authority boundary

the adds a second, explicit policy-as-code permission layer at selected **native service effect boundaries**. It does **not** substitute for company-owner checks, CSRF/session company selection, native role permissions, budget reservations, risk policies, provider allowlists, finance reconciliations, or existing approval requirements. A governance review is permission to attempt an exact operation; it is **not execution** or a guarantee of success. All approvals are private to the selected company.

Four effect types are currently enforced **when their matching policy is activated**:

| Action | Exact resource | Native effect gated |
|---|---|---|
| `run.admit` | Project UUID or `*` | Admission of a native task run via the central service, including standard and runtime-submission routes |
| `finance.approve` | Finance entry UUID or `*` | Transition of a submitted entry to approved |
| `finance.post` | Finance entry UUID or `*` | Posting an approved entry after original source/financial checks |
| `company.member.change` | Member UUID or `*` | Native role change, including company ownership transfer, which binds transfer-specific fields |

**Other legacy operations are not covered by a blanket governance gate.** In particular invitation creation, messaging, customer/recruitment actions, Studio merge/deploy, spending configuration, secret changes and external provider actions still rely on their previously existing controls. The capabilities endpoint reports `governance_global_all_actions_enforced=false` expressly. There is no unattended discretionary delegation or unrestricted agent self-authorization.

## Policy lifecycle and rules

In the selected company, an active owner creates a policy with an immutable action and resource scope, expiry between 2 minutes and 90 days ahead, 60–86,400-second request TTL, one to three **ordered, distinct active owner reviewers**, and an option requiring reviewer/initiator separation. Separate initiator is enabled by default. Reviewers must be valid company owners at setup and again at request/review/consumption. Only one active policy may cover the same action and resource (`*` overlaps every explicit resource). Existing and expired active policies **fail closed**. No request may silently bypass an expired policy.

Requests have an idempotency key and bind the **initiating owner, policy digest, action, exact resource, exact effect SHA-256 digest and expiry**. A requester first previews the exact effect using the authorized API, then creates the request with that digest. The exact JSON payload keys are validated to prevent arbitrary field omission/addition. Ordered reviewers approve sequentially; an early/unknown/duplicate reviewer cannot approve. Denial, revocation and expiry block execution. A reviewer whose membership authorization changes after review invalidates the grant. Approval checks membership revision and revocation cutoff again immediately before use.

An approved request is single-use. The **same database transaction** reserves/consumes the one-use request and attempts the native operation; failure to perform the effect rolls back consumption. A replay, mismatched actor/resource, changed effect payload/revision/finance digest, inactive/replaced policy or stale reviewer fails. Request revocation is available before consumption; withdrawing a policy itself uses a separate `policy.revoke` request reviewed through the original policy's reviewer chain. This is intentionally strict and may require out-of-band administrator recovery when all reviewers become unavailable. No unapproved emergency bypass endpoint exists.

## Operator workflow

1. Select the intended company. Open **Governance** and verify the owner list. Independent review needs a second active company owner.
2. Define a scoped policy with the action, `*` or an exact UUID, reviewer order, independence requirement, TTL and expiration. Creating a policy does not take the protected business action.
3. Prepare the native operation in its owning module (run, Finance or company membership). Use the Governance **effect preview** to calculate the SHA-256 for the exact typed effect payload. Submit an approval request with the returned digest and idempotency key.
4. Reviewers inspect the request, exact digest, actor and scope. Each approves in order using the latest request revision; an owner may reject. The status changes to `approved` only after the final required review.
5. The initiating owner submits the unchanged native operation with `governance_request_id`. The normal service checks its original authorization and consumes the grant once in the same transaction. The policy does not automatically invoke a service.
6. Inspect request state and export the local linked audit record as needed. Cancel unused grants or request reviewed policy revocation instead of leaving unneeded policies active.

**HTTP endpoints:** `GET /api/companies/{workspace_id}/governance`, `GET .../audit/export`, `POST .../policies`, `POST .../effects/preview`, `POST .../requests`, `POST .../requests/{id}/decision`, `POST .../requests/{id}/revoke`, and `POST .../policies/{id}/revoke`. Scope headers, selected-company revision, authenticated owner role, bounded strict JSON and CSRF are mandatory as appropriate. For a transfer, include the exact fields `operation="transfer"` and `retain_owner` in the preview; a standard membership change instead binds role, membership revision and company revision. No client should calculate a different digest algorithm than the server's own preview.

## Audit and database

The new company-scoped models are `governance_policies`, `governance_requests`, `governance_votes`, `governance_receipts`, alongside a Workspace governance revision/sequence/digest head. Every lifecycle event records a SHA-256 linked receipt and an entry in the existing generic audit trail; event integrity is checked before reads and writes, and request/vote records are cross-checked against immutable-opening/review receipts. Export retains only IDs, decisions, revisions, digest and scope information, rather than raw prompt text, applicant data, finance contents or credentials. **This is a local hash chain, not an external timestamp, notarized log, digital signature or protection against a privileged actor rewriting the whole database.**

The canonical full fresh-install PostgreSQL schema at `database/AI_CEO_MASTER_DATABASE.sql` contains **195 ORM-mapped tables** (four more than ). This is a new application, not a deployed product: **no migration chains or copied runtime SQLite databases**. Database concurrency tests on a real PostgreSQL server are still required.

## Verification and release limits

New focused owner-authenticated HTTP tests cover: exact run admission gating, deterministic digest mismatch and replay rejection, owner separation and two-reviewer order, review expiry/authority changes, grant/policy revocation, tampered receipts, company isolation, CSRF, native finance approve/post, membership change and ownership transfer. The simulated DOM/HTTP checks validate navigation, forms, scoping, reviewer UI and safe encoding; **they are not real browser E2E tests**. Precise results, test logs and incomplete runs are recorded in `evidence/milestone56_verification.json` and `evidence/milestone56/`.

Reproduce:

```sh
python -m aiceo.master_sql
PYTHONPATH=.:tests pytest -q tests/test_milestone56_governance.py
node tests/milestone56_ui_checks.mjs
node --check static/app.js
python -m compileall -q aiceo
```

**Operational checks:** independent authorization/permission-bypass penetration review, full inherited application regression, live PostgreSQL concurrent consumes/locking and rollback, actual authenticated Chrome/Safari/Firefox E2E and accessibility testing, multi-host configuration, tamper-resilient external audit anchoring, recovery and quorum-loss procedures, retention/privacy review, and coverage of other consequential native actions. Approval authorization must never be treated as an independently verified real-world outcome.
