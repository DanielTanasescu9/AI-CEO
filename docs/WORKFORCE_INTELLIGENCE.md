# Workforce Intelligence


## Operating workflow

1. Select the active company you own. Open **Workforce Intelligence**; choose an exact 1–93 day period. The dashboard loads canonical human and AI employee identities, currently entered project allocations, completed source records, owner reviews and company-scoped verified audit history.
2. **Attest capacity** for one active, authorized human or AI identity, selecting explicit dates and minutes per week. The record is labelled `owner_attested_capacity_not_measured`; it does not imply actual staffing hours or automated AI availability. Overlapping active capacity attestations are rejected; retract a prior entry and record a new one instead of silently rewriting history. Unknown capacity and absent accepted human worklogs remain unknown, not zero.
3. **Record an optional human task worklog** with the exact existing employee, task, project, date and minutes. This is an *owner attestation*, not a verified timesheet, payroll entry or observed productivity. It must reference the real assigned task/project, cannot be future dated, and includes a source hash. Changing the source makes earlier worklog evidence stale until explicitly corrected.
4. Review the outcomes of genuinely completed canonical AI runs or owner-accepted human tasks. Accepted/rejected quality is a separate **owner review**, not model self-evaluation or an inferred personal rating. AI runs must have correct company/project/agent identity and conserved canonical financial records before review. Source revisions/changes invalidate the earlier review's current validity.
5. The dashboard shows actual canonical completed output records, current owner reviews, missing or invalid provenance, configured AI parallel slots, planned workload estimates, and settled model cost/cost per accepted reviewed output **only when underlying settlement evidence is complete**. An absent cost is *unknown*, never automatically zero. Paid employee wages, infrastructure, downstream business returns and time-on-task are not model settlement costs.
6. Overlapping entered portfolio allocations exceeding 100% cause **planning conflicts**. Deterministic recommendations prioritize preserving more urgent project plans while reducing a lower-priority *planned percentage*. Create a proposal against the exact company snapshot and allocation revision; nothing happens until current company owner explicitly reviews and applies it. On approval only the existing portfolio allocation changes. It never hires, terminates, ranks, reassigns staff identities, pays compensation, changes a company member's role, performs a model/tool action or changes spending limits.
7. Use **Verified audit** to inspect the bounded hash-chained metadata history. Every write checks the full previous chain; inconsistencies block new writes until reviewed. A malicious database administrator who can replace both records and hashes is outside the threat model. The history contains IDs and bounded metadata, not HR names, prompts or raw output.

## Architecture

- `aiceo/workforce_intelligence.py`: exact company/owner scope and canonical-source checks, owner attestations, source digests, cost/quality provenance, conservative unknown handling, capped conflict report, snapshot-bound recommendations and immutable review history.
- `aiceo/workforce_intelligence_api.py`: strict Pydantic parameters and bounded bodies at `/api/companies/{workspace_uuid}/workforce-intelligence` and its `capacity`, `worklogs`, `outputs/review`, `recommendations`, `history` and related revocation/review routes; current company selection/revision headers, session authorization and CSRF enforced by existing services.
- `aiceo/models.py` and `migrations/versions/0039_workforce_intelligence.py`: five additive tables for capacity, worklog, output review, portfolio proposal and chain receipts, with company revision/sequence/digest columns. Does not create new model cost or financial ledgers.
- `static/app.js`: company-scoped Workforce Intelligence view, time-window selection, human/AI cards, evidence disclosures, independent owner reviews, conflict/suggestion panels, real form mutations, retractions and persistent audit. Cached company-specific state is removed on company switch.
- Configured source safeguards: up to 500 capacity records, 1,200 worklogs, 1,200 output reviews, 500 retained allocation proposals, 16,000 receipts, 600 allocation rows, 3,000 runs/tasks and a 93-day analytical horizon. Capacity overflow rejects the request; it does not truncate selected source data or silently invent certainty.

## Verification

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone39_intelligence.py
node --check static/app.js
node tests/milestone39_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone39_http_smoke.py
bash run_tests.sh
```

The local HTTP test starts three distinct Uvicorn processes against a fresh disposable SQLite database. It records an actual owner-linked human identity and capacity attestation, two canonical portfolio project plans with a combined 135% planning assignment, a persistent reviewed allocation proposal, one successful owner decision after restart, replay rejection, a valid metadata audit chain, and zero model or financial changes. Earlier backend tests exercise an actual canonical worker fixture and ledger settlement of a completed AI run, with an independent owner quality review. Mocked DOM tests do not establish browser-end-to-end behavior; a synthetic local model completion does not qualify a production provider or model output quality. Full regression counts appear in `evidence/milestone39_verification.json`.

## Qualification limitations

Real individual work hours, independently measured available capacity, human compensation, real-world deliverable quality and organizational causality are not inferred from entered planning percentages or task/AI receipts. Skill assignment metadata remains controlled by the existing AI Workforce and Organization modules; the does not independently verify proficiency, rank employee capabilities, or treat recorded grants as proof of skill. Canonical model settlement amounts do not claim to include all tool-provider charges, infrastructure/electricity, salaries or external accounting costs. No automatic employment or financial decision is permitted. Target browser/accessibility, HR privacy and legal retention, PostgreSQL multi-host locking/isolation, production scale/load, rootless Docker isolation, real provider/network behavior, accounting reconciliation and independent security qualification remain open gates (B01–B43). the is responsible for corporate financial control, not automatic booking of these manually entered workforce attestations.
