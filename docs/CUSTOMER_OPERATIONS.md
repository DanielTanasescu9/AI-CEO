# Customer Operations

## Implemented end-to-end internal workflows

this module adds `aiceo/customer_operations.py`, `aiceo/customer_operations_api.py`, the Customer Operations owner interface, nine support backend tests and 20 simulated DOM/HTTP checks. The module reuses the canonical company identity, selected-company/CSRF fence and reviewed project Knowledge Vault; it **does not** create a second user/permission system, provider connector, email service, AI execution scheduler or financial ledger.

1. The current company owner registers the original request in a bounded support case (`POST /api/companies/{workspace_id}/customer-support/tickets`). Channels are **owner-reported intake metadata**, not an active external inbox or API connector. Request keys reject changed-content replays. Store minimal information: a requester/case reference rather than a full customer profile where possible.
2. Owner triage records a category, priority `p1`–`p4` and factual reason. Intake starts at P2; fixed response/resolution targets are P1 **1/4 hours**, P2 **4/24**, P3 **24/72**, P4 **48/168**. All deadlines anchor to original intake; changing priority can only shorten and never extend them. Dashboard recomputes response and resolution breaches from the current clock and separately indicates when external response is merely owner-reported.
3. An owner can explicitly escalate a new/open case to the **owner-operated escalation state**; this is not an external notification, assignment to a new human identity or automatic action. The case can be closed only after triage and explicit owner attestation of an observed resolution with a traceable reference. Closure is not independent proof of a customer outcome. Reopening retains the original SLA clock and previous reported response.
4. `/tickets/{id}/sources?project_id=...&q=...` searches **reviewed, active, same-company, same-project, PUBLIC** canonical Knowledge Vault chunks. Returned excerpts are labelled untrusted source data, not instructions. Grounded draft responses require 1–3 exact source document/chunk SHA-256 references and matching `[K1]`, `[K2]`, `[K3]` citation markers in the response text. The server verifies review, project-company ownership, source/chunk hash, document body, classification, source metadata, citation offsets and expiry when drafting, approving **and before recording a manual external delivery**. Revocation or tampering invalidates reuse. Fact correctness is not asserted from retrieval alone. A citation-free `acknowledgement` mode is available for holding replies.
5. Draft → reviewed approval/rejection is human-controlled, revision-bound and cryptographically content-digest checked. Approval merely records internal authorization. A separate owner action may **record a message the human already sent externally** with channel, reference and explicit confirmation. No HTTP, SMTP, ticketing API, model gateway or other outbound side effect happens in this module. Such reports are labelled *manually attested; not independently verified*. They set first response tracking; approved but unsent drafts do not.
6. Dashboard aggregates current company tickets by state, overdue response/resolution objectives, and approved/manually reported replies. All figures come from local owner-entered records, not independent vendor data. The chained local SHA-256 receipts and snapshot checks detect many accidental/unauthorized database edits but are not an externally notarized ledger or defense against a malicious DBA. This system has no public portal, automated refund/credit, customer-account mutation or auto-support-agent workflow.

## Routes

`GET /api/companies/{id}/customer-support`, `GET /history`, `POST /tickets`, `POST /tickets/{ticket_id}/triage`, `/escalate`, `/resolve`, `/reopen`, `GET /tickets/{ticket_id}/sources?project_id={canonical-uuid}&q={text}`, `POST /tickets/{ticket_id}/responses`, `POST /responses/{response_id}/review`, `POST /responses/{response_id}/report-delivery`. All require an authenticated active selected **owner** company, matching scope headers; writes additionally require session CSRF. API objects reject extra fields, invalid IDs, unknown state transitions and stale revisions.

## Fresh install and developer verification

The single canonical `database/AI_CEO_MASTER_DATABASE.sql` is regenerated deterministically from the complete ORM and contains **180** tables (177 at the plus 3 the support tables: `customer_tickets`, `customer_responses`, `customer_receipts`). There is no migration chain; this project is an entirely new, never-deployed greenfield application. Run canonical SQL on an **empty** PostgreSQL database only. Do not copy previous milestone's local SQLite `data/ai_ceo.db` into a fresh application install.

Commands from application root (Python dependencies already installed):

```sh
PYTHONPATH=.:foundation_contracts python -m aiceo.master_sql
PYTHONPATH=.:foundation_contracts pytest -q tests/test_milestone51_customer_operations.py
PYTHONPATH=.:foundation_contracts pytest -q tests/test_milestone50_marketing_operations.py
node --check static/app.js
node tests/milestone51_ui_checks.mjs
```

See `evidence/milestone51_verification.json` and `evidence/milestone51/` for the recorded test outcomes and scope.

## Security, privacy and outstanding acceptance boundaries

Support notes and references are stored in the application database, potentially with personal data; retention, legal bases, access rights, redaction/deletion, per-operator HR permissions and customer-visible authorization still need review and implementation. Current owner-only visibility does not constitute a complete privacy implementation. Some historical tickets/backups may retain information. Owner-attested external communications and closure are not independently validated; there is no verified outgoing SLA response. Source snippets are not guaranteed factual, current with the world, or sufficient legal advice, and manual review must avoid disclosing any sensitive customer details.

PostgreSQL real service and multi-host concurrent mutation/race tests, customer-provider live inbox/delivery integrations and permission scopes, automated escalation/notifications, source-to-claim accuracy assessments, hostile knowledge injection, actual browser/keyboard/accessibility tests, load/backups, security/penetration and applicable privacy/regulatory qualification remain OPEN. This module provides internal customer operations; it does not supply an SLA, autonomous customer-service delivery or complete data-subject erasure functionality.
