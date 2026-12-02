# company governance and metadata export

the uses the existing `Workspace`, `Membership`, and shared `User` records
as the company boundary. A company is not a copied database or a second identity
system. Its projects, agents, providers, policies, canonical runs, native
workflows, and financial receipts keep their existing workspace provenance.

## Company creation and selection

An authenticated account with a retained owner membership can create another company. Creation
requires a name and an idempotency key. A repeat of the same key and configuration
returns the same company; a different request with that key fails with HTTP 409.
The new company receives its own owner membership, the two generic starter
agents, and the canonical default spend policy. It does not copy projects,
prompts, outputs, provider records, credentials, or other company data.
An owner whose last company is archived or logically deleted can create a fresh
empty company without reviving the old one. Viewer and revoked memberships do
not grant this creation authority. Archived companies, tombstones, and retained
membership rows still count against their respective capacity limits.

Creation does not switch the current session. Selection is explicit through
`POST /api/companies/select` with `workspace_id` and the current `scope_revision`.
The session changes by compare-and-swap, so a stale selection request fails.
Scoped clients send `X-Workspace-ID` and `X-Workspace-Revision` on every subsequent
request. Old tabs cannot silently retarget an implicit workspace request after
another tab selects a different company. Headerless compatibility on existing
workspace APIs is restricted to an account with one current membership.

The Companies interface can select a viewer or archived membership for its
limited governance view. Existing execution and content APIs require the selected
company to be active and the current member to be an owner. Explicit company
paths independently verify membership in the company named in the path.

Installation limits count retained history:

| Resource | Bound |
| --- | ---: |
| Companies, including archives and tombstones | 64 |
| Company memberships per account, including revoked membership rows | 16 |
| Members per company, including revoked membership rows | 100 |
| Unexpired pending invitations per company | 100 |
| Invitation history records per company | 1,000 |
| Company governance receipts | 10,000 |
| Receipt capacity reserved for safety-reducing controls | 128 |
| Company detail timeline | Most recent 100 receipts |

Company creation serializes installation capacity through the canonical oldest
workspace lock. Membership admission also locks the account so two companies
cannot race an account's membership bound. Company mutations serialize on the
workspace lock and re-read current authority after acquiring it.

## Configuration

Configuration accepts only these fields. Unknown keys, duplicate JSON keys,
nonfinite numbers, coercible strings in integer fields, and boolean integers
are rejected. A replacement configuration is reviewed against the current
company revision. Existing resource counts and queued/running work cannot
already exceed a newly requested lower limit.

| Field | Default | Accepted values |
| --- | --- | --- |
| `description` | Empty string | Up to 1,000 characters; no null character |
| `locale` | `en` | Bounded language tag, such as `en` or `da-DK` |
| `timezone` | `UTC` | Valid IANA timezone, such as `Europe/Copenhagen` |
| `model_privacy` | `ANY` | `ANY` or `LOCAL_ONLY` |
| `max_projects` | 1,000 | Integer 1–1,000 |
| `max_agents` | 1,000 | Integer 2–1,000; two starter agents are retained |
| `max_providers` | 200 | Integer 1–200 |
| `max_queued_runs` | 1,000 | Integer 1–1,000 |
| `max_running_runs` | 64 | Integer 1–64 |

The existing spend policy remains the money authority. Company configuration
does not create a second budget ledger or bypass canonical holds. Local-only
privacy and operator secret bindings are rechecked at native admission and the
actual dispatch boundary. Creating another company never transfers an old
company's secret authority.

## Membership and ownership

Owners can review the company membership list, grant an existing active viewer
owner authority, demote an owner, revoke membership, and transfer ownership.
Each change includes both the current company revision and target membership
revision. The workspace lock and last-owner check prevent two simultaneous
demotions from leaving the company without an owner.

Ownership transfer promotes another active company member in the same
transaction. It demotes the initiating owner to viewer unless the exact request
sets `retain_owner: true`. A revoked membership cannot be reactivated through a
role-edit shortcut: that account must accept a fresh invitation.

Demotion from owner or revocation records an authority cutoff. Regranting owner
authority retains that cutoff, so previously admitted work and invitations do
not recover authority merely because the role becomes owner again. Membership
rows and their user identifiers remain for historical provenance. Revoking a
member does not delete their account, other company memberships, or records.

Viewers receive the company name, lifecycle state, revision, their own membership
metadata, and description/locale/timezone. They cannot inspect owner membership
lists, governance timelines, invitations, company exports, or existing owner
workspace APIs.

## Invitations and account registration

An owner explicitly chooses an exact email address, `owner` or `viewer`, an
expiry between 60 seconds and seven days, and an idempotency key. The response
contains a one-use token once. The database stores only its SHA-256 digest.
Idempotent replays return `token: null`; listing invitations never returns the
token or its digest. No email or other external message is sent by these routes.
The owner can copy the token for the intended recipient.

An existing account must sign in and use the acceptance endpoint with its own
CSRF-protected session. The account email must exactly match the normalized
invited email. An unauthenticated caller cannot grant membership to an existing
account merely by presenting that email. New-account registration requires a
valid token for the exact email and a password; it refuses existing accounts.
The resulting new session leaves company selection unset.

Acceptance checks expiry, pending state, company activity, current inviter owner
authority, authority cutoffs, company/account capacities, and the intended email
under the workspace lock. Concurrent acceptance has one winner. An archived
company cannot accept an invitation, and restoring the company does not revive
an invitation created before archival. Revoking and then regranting the inviter
also does not revive their old tokens. Accepted invitations are retained as
receipts; later access is controlled through the resulting membership.
An authorization timestamp must be strictly later than both cutoffs; equality
is conservatively denied as well.

## Archive, restore, and logical deletion

Archive, restore, and deletion require the exact current company ID, name, and
revision. Archive changes the company to `archived` and records a company
authority cutoff. It prevents fresh admission and dispatch without claiming
that a request already sent to an external system has been undone.

Restore returns an archived company to `active` and retains the authority cutoff.
Old native work must still satisfy its original authority and current canonical
guards. Restoring a company is not a replay, retry, or financial reconciliation.
Owners can restore a company to use the existing cancellation and reconciliation
interfaces. If an external outcome remains unknown, its uncertainty and holds
remain visible.

Deletion is a logical tombstone and requires an archived company. It is blocked
by unresolved canonical records, including project/spend/quota holds, queued or
running/uncertain model runs, live or uncertain agent/graph executions,
environment and tool outcomes, native scheduling/event/operations work,
application/browser/desktop work, voice work, or pending/in-flight/uncertain
outbound messages. Archived detail reports bounded blocker counts. The company
module never releases a hold or invents a successful terminal state to enable
deletion. An unresolvable external outcome can therefore keep deletion blocked.

Deletion retains the company, memberships, shared accounts, canonical records,
and receipts. It does not claim physical deletion, cryptographic erasure,
secret destruction, or deletion from an external service. A tombstone cannot be
restored or selected for execution, and it retains its installation capacity
slot. Owner company metadata remains available for historical inspection.

## Receipts and finite control history

Company creation, renaming, configuration, lifecycle, membership, invitations,
and exports append governance receipts. The digest binds company ID, actor,
sequence, action, controlled metadata payload, timestamp, and previous digest.
The company row records the current chain head. There is no API to update or
delete receipts. Export verifies the complete bounded chain before returning
data; a mismatch fails closed.

Normal controls stop before the reserved safety tail. Archive, logical deletion,
demotion, membership revocation, and invitation revocation can consume the
reserved tail. Once the absolute receipt bound is exhausted, a safety-reducing
control still changes its revision/state/cutoff without exceeding storage bounds;
the detail response exposes `receipt_recording_exhausted: true`. This exception
does not allow a restore, new grant, export, or ordinary edit to grow history
without limit.

## Reviewed metadata export

An owner reviews the exact company ID, name, and revision before requesting an
export. Archived companies are eligible. The result contains an `export` JSON
object, a SHA-256 over its canonical JSON, an explicit exclusion list, and the
updated company detail. The server validates the receipt chain first and records
the resulting snapshot hash in a new export receipt outside the snapshot itself.

The snapshot includes company configuration, membership governance metadata,
project budgets and spend/hold totals, agent identifiers, safe provider and model
capability metadata, the canonical spend policy, receipt envelopes/digests, and
allowlisted native execution summaries. Private run, native, and financial
summaries belong only to the requesting actor. Runs with ambiguous legacy actor
identity are omitted. Shared project financial totals remain company metadata;
they are not attributed to the requesting actor.

Every emitted resource reference must agree with the company and its declared
foreign-key ancestry. Nested native parents belonging to another company or
another initiating owner cause an integrity rejection. Financial usage must
agree with its run, project, provider, and workspace. An export is not assembled
from a broad database dump followed by string filtering.

Exports exclude passwords, session data, invitation tokens and digests, secret
values, environment names, external bindings, provider URLs, prompts,
instructions, model outputs, raw errors, messages, conversation bodies, private
content from other owners, source files, artifact bytes, knowledge text, and
unlisted/raw audit payloads. Governance member emails are included for owner
review. The export is a metadata inventory, not a restorable database backup.
Its hash verifies the exact returned JSON; it is not an external attestation of
financial correctness or third-party service completion.

| Export bound | Maximum |
| --- | ---: |
| Rows in one section | 1,000 |
| Total included rows | 5,000 |
| Canonical JSON bytes | 2,000,000 |

A bound violation returns HTTP 413, with no partial snapshot and no successful
export receipt. The snapshot reports counts, limits, exclusions, and retention
semantics. Raw receipt payloads are excluded, so the exported receipt envelopes
do not purport to be a standalone reconstruction of the full server journal.

## API contract

All mutation bodies use strict JSON and require the `application/json` media
type; an optional charset parameter is accepted. Browser-simple form media
types, including `text/plain`, are rejected before public invitation
registration can create an account or replace a session cookie. All authenticated mutation routes require
the existing CSRF token. UUIDs in review bodies use canonical notation. Common
failures are 401 for missing authentication, 403 for insufficient authority,
404 for an inaccessible company/resource, 409 for stale review or changed
authority, 413 for a finite bound, 415 for a non-JSON transport, and 422 for invalid
typed input.

| Method and route | Body / response |
| --- | --- |
| `GET /api/companies` | Companies, selected workspace, selection revision, policy bounds, configuration defaults |
| `POST /api/companies` | `{name,idempotency_key,configuration?}` → company detail plus `duplicate` |
| `POST /api/companies/select` | `{workspace_id,scope_revision}` → current authenticated selection |
| `GET /api/companies/{id}` | Role-limited company detail |
| `POST /api/companies/{id}/rename` | `{revision,name}` |
| `POST /api/companies/{id}/configure` | `{revision,configuration}` |
| `POST /api/companies/{id}/archive` | `{revision,confirm_company_id,confirm_name}` |
| `POST /api/companies/{id}/restore` | Same exact review |
| `POST /api/companies/{id}/delete` | Same exact review; archived and no unresolved blockers |
| `GET /api/companies/{id}/members` | `{members:[...]}` |
| `POST /api/companies/{id}/members/{member_id}` | `{revision,member_revision,role}` |
| `POST /api/companies/{id}/transfer` | `{revision,member_id,member_revision,retain_owner}` |
| `GET /api/companies/{id}/invitations` | `{invitations:[...]}`; no token/hash |
| `POST /api/companies/{id}/invitations` | `{revision,email,role,expires_seconds,idempotency_key}` → invitation, token once, duplicate flag, company |
| `POST /api/companies/{id}/invitations/{invite_id}/revoke` | `{revision}` |
| `POST /api/company-invitations/accept` | Authenticated `{token,email}` → accepted company and membership |
| `POST /api/company-invitations/register` | Public token proof `{token,email,password}` → new account, membership, session with explicit selection required |
| `POST /api/companies/{id}/export` | Exact review → `{export,sha256,exclusions,company}` |

Most controls return updated company detail. Self-revocation with another owner
returns only company ID, revision, `role: revoked`, and `access_revoked: true`,
because the caller no longer has company inspection authority after that change.

## Verification scope

`tests/test_milestone33_companies.py` exercises company isolation, explicit selection,
stale-tab rejection, idempotency, typed finite configuration, bounded bodies,
viewer restrictions, one-use invitations, exact account proof, cutoff retention,
last-owner protection, ownership transfer, logical retention, receipt capacity,
and real concurrent SQLite control transactions.

`tests/test_milestone33_export.py` exercises content hashes, canonical receipt links,
secret/body exclusions, foreign company isolation, initiating-owner privacy,
ambiguous legacy ownership, cross-company foreign-key corruption, hard row/byte
bounds, exact review, archived export, and receipt-chain tampering.

These tests establish application behavior in the local test database. They do
not establish production availability, live vendor delivery, external secret
erasure, or a qualified PostgreSQL deployment.
