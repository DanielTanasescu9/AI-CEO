# AI-CEO — Sales Operations

This is an additive component of the original greenfield AI-CEO application. The only supported database installation mechanism is the complete, canonical `database/AI_CEO_MASTER_DATABASE.sql` for an **empty PostgreSQL database**. There is no migration chain or existing-deployment upgrade. The SQL contains **173 tables** and the disposable SQLite test model is checked for structural parity. No production PostgreSQL installation is claimed.

## What actually works

All of these records are stored in the company-selected, company-owner-scoped backend; users must be logged in, currently own the selected company, present the current company-scope headers and CSRF token, and satisfy strict request validation. AI-CEO reuses the established authorization/session infrastructure, not an independent CRM login.

- **Accounts:** name-normalized, company-scoped deduplication with an idempotency key, industry and geographic notes; a second account with a matching normalized identity is rejected.
- **Contacts/leads:** email-normalized deduplication per company. New leads begin in `consent=unknown`, with outreach denied. Owner may attest to specific **direct opt-in**, record suppression/opt-out, or explicitly attest to new consent after an opt-out. Only the owner-entered evidence is stored; there is no independently authenticated consent vendor. Erasure suppresses reuse of the same normalized email and redacts contact name/email and linked message drafts, while preserving an **unsalted SHA-256 email-derived suppression identity** and audit records. This is intentionally documented as *partial* application redaction, **not** complete GDPR erasure or a legal compliance certificate.
- **Opportunities:** account-bound deals, contact-bound buyer qualification (need, budget, authority, timeline), controlled `lead -> qualified -> proposal -> negotiation -> won/lost` transitions. `won` is owner-reported and requires explicit acknowledgement and a still-current approved proposal. Expired proposals cannot be newly approved, advanced into a qualifying stage, used for linked outreach or support a newly reported win. Won pipeline **never** posts to Finance or becomes recognized cash/revenue.
- **Account plans and proposals:** independently saved and reviewed drafts with exact content digests. Owner may approve, reject or withdraw as permitted; outbound is a separate operation. Proposal records do not constitute an executed agreement.
- **Pipeline dashboard:** stage counts and exact summed minor units, grouped **by currency and stage**. No currency mixing, guessed FX, forecasts, or fabricated external customer outcomes.
- **Sales audit:** append-only company-scoped SHA-256 receipt sequence linked to the exact complete current row state; source tampering, missing receipts and mismatched heads reject subsequent reads or writes under the current trusted-host/database threat model. Not independently notarized.

## External mail: explicit opt-in and one-shot only

The operator may configure a **separate** SMTP account using the following private process environment variables (never place passwords in a public repo):

```dotenv
AI_CEO_SALES_SMTP_HOST=
AI_CEO_SALES_SMTP_PORT=465
AI_CEO_SALES_SMTP_FROM=
AI_CEO_SALES_SMTP_USERNAME=
AI_CEO_SALES_SMTP_PASSWORD=
```

All external sales mail is **disabled by default** without `HOST` and `FROM`. SMTP connects with `SMTP_SSL`, a verified TLS context, a bounded network timeout and one explicit `To` recipient. A configured hostname is trusted operator infrastructure, not a user-entered external endpoint. There are **no automatic sequences, imports with automatic consent, message templates that imply buyer approval, BCC lists, scheduled campaigns, mass-dispatch loops or outbound model actions**.

An outbound message requires: an active contact with an explicitly owner-attested direct opt-in; its exact recipient address; an immutable source/review digest and still-current consent revision; an explicit owner **review**; and a **separate manual dispatch confirmation**. Outbound is capped at **one attempt per contact per rolling 24 hours** and **25 attempted messages per company per rolling 24 hours** (counting `dispatching`, accepted and uncertain attempts). Pre-send reservation is committed **before** any SMTP I/O, so a process crash is an uncertain outcome and never automatically retried. Any socket or SMTP exception yields `delivery_uncertain`. `smtp_accepted` means only that the configured transport accepted the message, **not** successful delivery, recipient engagement or a customer response. The operator must independently verify provider records and handle opt-out, bounce and spam complaints. Limits apply within the current database/locking implementation; multi-host race testing is not completed.

A message whose approved content, linked proposal/deal, recipient, contact state, consent or company owner authority changes is denied at the next guarded step. There is still a narrow unavoidable race between pre-send authorization and SMTP transport for a changed consent in a genuinely distributed deployment; **do not configure live production sending until a multi-host/consent/security review qualifies that boundary**.

## API endpoints

The selected-company API root is `/api/companies/{workspace_id}/sales`. All non-GET endpoints accept strict bounded JSON, current selected-company headers and CSRF. Supported routes:

| Method | Route | Effect |
|---|---|---|
| `GET` | `/` | Owner CRM dashboard and currency-separated pipeline |
| `GET` | `/history` | Company audit receipts |
| `POST` | `/accounts` | New account; dedup and idempotent key |
| `POST` | `/contacts` | New contact, consent defaults to unknown |
| `POST` | `/contacts/{id}/consent` | Owner-attested direct consent or suppression |
| `POST` | `/contacts/{id}/erase` | Suppress and partially redact application records |
| `POST` | `/deals` | Opportunity draft |
| `POST` | `/deals/{id}/qualify` | BANT qualification |
| `POST` | `/deals/{id}/stage` | Authorized pipeline transition |
| `POST` | `/plans` and `/plans/{id}/review` | Account-plan draft and exact review |
| `POST` | `/proposals`, `/proposals/{id}/review` and `/proposals/{id}/withdraw` | Proposal lifecycle |
| `POST` | `/outreach`, `/outreach/{id}/review`, `/outreach/{id}/withdraw`, `/outreach/{id}/dispatch` | Draft/review/withdraw/one-shot mail |

Use the owner UI **Sales Operations** for the supported workflows. Use synthetic customers and a mocked transport during tests; never put real customer emails or credentials in a distributed test fixture.

## Verification

```sh
python -m aiceo.master_sql --check
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone49_sales_operations.py
node tests/milestone49_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone49_http_smoke.py
# Optional offline real-Chromium viewport/rendering probe (requires Playwright + chromium):
python tests/milestone49_browser_offline.py
node --check static/app.js
python -m compileall -q aiceo
```

The full cumulative regression is also exercised module by module and recorded under `evidence/milestone49/`. The HTTP smoke test uses **three distinct local API processes** and a disposable database; it never sends external mail. SMTP is tested using a mocked SSL transport; live provider delivery is **not** verified. UI logic checks use a mocked DOM/API. An optional isolated **real Chromium** rendering probe (1365 px and 390 px, synthetic records, no live backend) checks overflow, console errors and a desktop contact modal; it is **not** authenticated browser E2E or an accessibility certificate. Original baseline payloads and historical evidence are verified before ZIP packaging.

## Explicit open gates

Actual opt-in/opt-out authenticity, consent timestamps and revocation latency, company-scoped GDPR/privacy operations across imported notes/backups, data retention and subject-access rights, contact acquisition legality, anti-spam/marketing-law assessment by jurisdiction, SMTP bounce/delivery tracking, provider and DNS deliverability, manual permission to contact external recipients, concurrent database locking on **real PostgreSQL and multiple hosts**, independent security/penetration review, accessible real-browser workflows, load/performance, provider outages, backups and recovery, **real customer and sales outcomes**. The CRM is functional development software with these limits, not a certified sales/legal/compliance platform. Never conflate owner-attested numbers with independently verified financial accounting.

**Next planned milestone:** 50 — Marketing Operations. Marketing must reuse the existing consent/suppression gate and authorization controls rather than silently treating every CRM contact as an advertising audience.
