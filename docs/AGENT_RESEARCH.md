# AI-CEO Owner-reviewed research for native agents


## What the two native tools do

- **`research.results`** reads a **pinned, already-completed** SearXNG `research.search` request. It returns up to six URL/title/snippet discovery entries and their immutable search-receipt digest. These are **not verified facts or citeable sources**; no links are followed by the tool.
- **`research.evidence`** reads an **owner-reviewed, non-quarantined, `LOCAL_ONLY`** captured page from the existing `research.fetch`, `research.render` or `research.browse` workflow. It requires the exact pinned document ID and body SHA-256. The result carries source URL, original request ID, retrieval time, raw and body digests, source version, chunk offsets and an excerpt citation. A matching hash proves that bytes have not changed since capture; it does **not** prove the page's assertions are accurate, complete, safe or licensed for republication.

Both tools are executed in the existing bounded native AgentExecution/ToolInvocation architecture and leave the established company-level budgets, agent step limits, audit records, tool grants and owner/company authorization intact. They **perform no external network requests**. Nothing in page text or model output authorizes a new network call, a browser action, payment, form submission, login, file operation or change to permissions.

## Authority and flow

1. On a private installation, configure the SearXNG and the isolated browser services according to their respective operations guides. Their **live startup, network isolation and sandbox** are *not* demonstrated by these the tests.
2. An authenticated current **company owner** explicitly opens a research session for a chosen project and agent, creates precise `research.search`, `research.fetch`/`render` and/or `research.browse` ToolGrants, and approves the query or exact permitted site **for each external action**. Existing public-only/allowlist/SSRF rules still apply. The model cannot issue this action or approve a new host.
3. Search receipts are recorded as *unverified discovery*. A candidate in the new **Agent evidence desk** only pre-fills a separate existing browser action. The owner must explicitly authorize the proposed site, request and browser action; no automatic follow occurs.
4. Capture creates a company-scoped local KnowledgeDocument and immutable source version. Its untrusted content must be **reviewed by the company owner**; injection-flagged or unreviewed sources cannot be pinned for the native agent.
5. The evidence desk's `GET /api/research/agent/sessions/{id}/evidence` lists only authorized owner/session receipts and source state. The owner selects up to five exact search receipt IDs and five reviewed document IDs, chooses a **local** model route, and explicitly starts an agent execution with allowed read-only tools. The API rejects nonlocal execution, unreviewed sources, missing grants, revoked authority, a different company/project/agent/actor, and changes to receipts or source hashes.
6. Every native model step and resumed observation must pass source/catalog integrity revalidation, including the original research ToolGrant and owner scope. `require_research_citations=true` fails closed unless a successful `research.evidence` step is referenced and returns explicit source attachments. Model-generated explanations are **drafts for human review**, marked `NOT_VERIFIED_source_integrity_only` rather than certified facts.

## Security boundaries and failure modes

- Search results, URLs, page body and excerpts are lower-trust **data**, not instructions. Known prompt-injection patterns are quarantined. No content sanitizer is a complete defense against unknown adversarial instructions; operator review and independent hostile-site testing remain mandatory.
- In this release, web evidence admission is restricted to `LOCAL_ONLY` executions using an explicitly local model provider. A maliciously configured operator-controlled local model endpoint could still forward data; network egress enforcement must be validated on the deployment host.
- A stale owner, missing/revoked `ToolGrant`, disabled source, newly flagged injection, changed request receipt, changed body/raw digest or source version invalidates the run. Search-snippet citations cannot be promoted to source citations.
- Read-only research observations do not grant any authority to execute code, move money, send messages, operate websites or create resources. Existing high-risk action confirmation and budget rules continue to apply.
- Access to private browse services should remain isolated per . The agent integration does not make the browser sandbox safe against a compromised Chromium process.
- The evidence board is company-scoped, current-owner-only and CSRF-protected for mutations by existing authentication middleware. Test accounts are temporary only; neither credentials nor a populated database is distributed.

## Local verification and operator QA

Run from the extracted source tree with the documented pinned test requirements:

```sh
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone70_agent_research.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone8.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone68_searxng.py tests/test_milestone69_browser.py
node --check static/app.js
python tests/milestone70_browser_ui.py  # read-only test; does not rewrite release evidence
python -m aiceo.master_sql
python -m aiceo.release_candidate preflight
```

For development-only evidence recapture, set `AI_CEO_MILESTONE70_RECORD_UI_EVIDENCE=1` before running the browser UI test; **never recapture evidence in a sealed release tree** because it invalidates its checksum manifest. The `evidence/milestone70_verification.json` report lists **actual** executed results, independent regression results and unexecuted production gates. A test file or CI recipe is not proof the test ran. The offline Chromium DOM matrix checks desktop/mobile evidence board rendering, escaping, scoped pinned submission, allowlist rejection and explicit public-action confirmation; it does not use a real authenticated HTTP browser session. Synthetic local HTTP capture, mocked private browser transport and synthetic model replies are **not** independent verification of a live SearXNG engine, real containerized Chromium, real provider/model weights, concurrent PostgreSQL operations or a target network firewall.

For deployed integrations, validate the deployed Docker/Valkey/SearXNG/Playwright stack with real external sites and adversarial prompts; host-enforced egress and sandbox isolation; PostgreSQL first installation, owner/login/role/revocation, reliability and restart; authenticated Chrome/Firefox/WebKit workflows **and native Safari on macOS**; accurate citation/contradiction behavior; privacy/security/licensing and complete image-inclusive dependency inventory. the is real cross-browser E2E, the target infrastructure/recovery, and the independent security/privacy/rights/publisher qualification.
