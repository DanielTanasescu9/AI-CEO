# Independent Verification


## Purpose and boundary

AI task execution and owner approval are distinct from an independently checked completion claim. the introduces an additional **source-bound, expiring-by-evidence validity** quality gate. The original task remains in its native state; only the separate verification gate can report `independently_verified`. This gate does not grant execution, publishing, spending, contacting customers or hiring authority and does not override the governance, existing identity, budget, or action authorization.

The first integration applies to **completed native `Run` records**, not all historical task types, entire projects, external tool outcomes or arbitrary software test suites. A source must have native status `completed`, a finished timestamp, nonempty output and no runtime error **before a verification case may open**. An independent owner then runs a bounded evaluator against the same source and writes a reasoned human review. Source facts are read from the database, never trusted from the form payload.

## Data model and canonical SQL

Three new company-scoped models/tables: `verification_cases`, `verification_checks` and `verification_receipts`. The existing workspace has a verification audit sequence/head/revision. One **complete greenfield fresh-install PostgreSQL schema** remains in `database/AI_CEO_MASTER_DATABASE.sql`, with **198 mapped tables**; there is no migration chain and no runtime SQLite database in the release.

A case fixes its source run, original run actor, creator, source SHA-256 digest, typed criteria, criterion digest, revision and generation. Machine-check evidence fixes evaluator identity, membership revision, source digest, criterion digest, pass/fail results and its own digest. Company-local event receipts form a chronological SHA-256 chain, binding each state transition to the resulting case digest. Receipts omit full run output, notes and applicant/customer fields. **This chain is tamper-evident under application checks, not cryptographic proof against an administrator who can replace both database and chain or externally notarized evidence.**

## Acceptance criteria and quality gate

Accepted fixed check types:

| Criterion | Bounded behavior |
|---|---|
| `run_completed` | Run must be completed, have an actual finish timestamp and non-null output, with no error. Required exactly once. |
| `output_min_chars` | Literal output length of at least 1-100,000 characters; not semantic quality. |
| `output_contains` | Required 3-160 character case-sensitive literal substring; not a citation or factual proof. |
| `output_sha256` | Exact lowercase SHA-256 of the entire output. |
| `no_error` | Native runtime error must be absent. |

Each case has **2-8 immutable criteria**, including `run_completed` and at least one substantive output assertion. Checks must be run deliberately by a **different active company owner** from both case creator and run initiator. Approval additionally requires a passed check suite, **the same currently authorized independent reviewer who executed those checks**, current source digest and membership revision, and a 15-1,200 character written inspection rationale. All reviewer decisions are preserved as auditable transitions. A failed check cannot be overridden through the review endpoint. Rejection permits author-led rework **only when underlying source evidence actually changes**; the next generation must be independently rechecked and reviewed. Replaying a request key or a used revision cannot create another approval.

A prior approval becomes invalid in the computed gate whenever output or bound source metadata changes, or the reviewing owner loses or changes authority. Case state `verified` remains historical, while the returned **current attestation** is `verified=false` if evidence is no longer current. Native `Run.status='completed'` is never rewritten into a verified state.

**Important limitation:** The checks execute deterministic, in-process read-only assertions. They do **not** run arbitrary external test suites, isolated code, shell commands, a separate machine, browser tests, factual-source cross-checking or third-party verification. "Independent" means a separate authorized human reviewer, not external test infrastructure. A human statement and these checks are not a guarantee of output quality or business correctness. An external independent test executor is a future acceptance gap.

## API and interface

All routes enforce authenticated selected-company scope and owner authorization. All mutating routes use scoped CSRF and strict typed bodies with optimistic revision guards.

- `GET /api/companies/{company_id}/verification` - owner dashboard and source-validity summaries.
- `POST .../verification/cases` - create an immutable criteria contract for a completed run.
- `POST .../verification/cases/{case_id}/checks` - record per-criterion results with independent owner identity.
- `POST .../verification/cases/{case_id}/decision` - independent written approval/rejection.
- `POST .../verification/cases/{case_id}/rework` - record changed-source evidence for rechecking.
- `GET .../verification/cases/{case_id}` - review evidence and current source validity.
- `GET .../verification/runs/{run_id}/gate` - separate current verification decision, never permission to execute.
- `GET .../verification/audit/export` - owner-only locally chained event receipts.

The company UI has an Independent Verification page, criteria authoring with explicit typed JSON, an owner review/evidence view, audit inspection, and a button on eligible native run summaries. Raw source output is not included in verification audit records. The interface explicitly calls out its quality boundaries.

## Tests and operational evidence

- `PYTHONPATH=.:tests pytest -q tests/test_milestone57_independent_verification.py`
- `node tests/milestone57_ui_checks.mjs`
- `PYTHONPATH=.:tests python tests/milestone57_http_smoke.py`
- `python -m aiceo.master_sql` and `python -m aiceo.master_sql` source-parity verification, `python -m compileall`, `node --check static/app.js`.

Authoritative results and raw available logs are in `evidence/milestone57_verification.json` and `evidence/milestone57/`. Current source is checked against the exact canonical install schema, not a series of schema upgrades.

## Operational considerations

1. No real PostgreSQL transactional/race test for independent concurrent reviewers or multi-host operation.
2. No independently isolated test executor or external/factual correctness assessment. Current checks are fixed assertions over stored native output.
3. No real Chrome/Safari/Firefox E2E/accessibility or screen-reader review; only simulated DOM/HTTP checks.
4. No full historical 47 backend regression in this module; real provider tasks, sandbox/tool security and production workloads are unqualified.
5. No external audit anchoring, independent security/privacy/retention assessment or malicious administrator defense.
6. Verification currently covers completed native `Run` only, not workflows, agent-run subactivities, code diff correctness, real-world assertions, complete project deliverables or an automatic release/merge protection barrier.
7. Record the results of verification in the evidence directory.
