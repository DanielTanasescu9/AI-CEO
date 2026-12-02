# Recruitment Center

AI-CEO is a greenfield, never-deployed, self-hostable application. the adds an owner-operated, company-isolated recruitment register using the existing canonical company identity, authorization, CSRF and scope-revision fences; no new parallel accounts, AI agents, funding ledger or external applicant system.

## Working workflows

1. **Reviewed vacancy.** Owner creates a bounded job draft with title, description, location, employment type, 1–8 distinct objective criteria, privacy-notice reference and 7–180-day proposed applicant-data retention. A conservative pattern rejects several explicitly named protected-characteristic criteria; it cannot detect every discriminatory proxy or certify that a job description is legal. Owner must inspect the exact immutable-spec digest and affirm a human fairness/notice review before approving. Rejected drafts cannot accept applicants. Active approved roles can be closed by direct owner action.
2. **External posting disclosure.** Owner can attest they personally posted a reviewed job externally and supply a channel/reference. This is a manual history record only: AI-CEO has **no job-board posting integration, outbound request, independent posting verification, or candidate-facing vacancy listing** in this module.
3. **Manual applicant intake.** Owner records an applicant reference, contact reference, plain-text CV up to 10,000 characters, submission/source reference, declared processing-basis category and confirmation that the **exact approved job privacy notice** was given. This is an owner attestation, not a lawful-basis determination or independently verified consent. The register is not a public application form and does not fetch files, CVs or email. Duplicate request keys are idempotent and changed-content replays are rejected.
4. **Literal CV navigation hints.** The server detects only case-insensitive literal mentions of the exact reviewed job criteria in CV text and records a CV hash. These indicators are **unverified text matches, not CV understanding, proof of competence, candidate ranking, screening decisions or model inferences**. No protected traits, emotional assessment, scores or candidate recommendations are inferred.
5. **Explicit human evidence review.** Owner opens a private applicant detail and records a finding for each approved job criterion: documented (exact CV quote), not documented or follow-up, plus rationale, current CV digest, reviewer and timestamp. Owner-recorded stages include screening, planned interview, prepared offer, rejection, withdrawal and reported selection. Rejection/selection is blocked until each job criterion has a current explicit human review and the owner affirms their direct decision. No automatic employment contract, hiring, job-board action, message, rejection email or interview scheduling is performed.
6. **Data-subject workflows (internal records).** Owner may generate an access copy after attesting an independent identity check, record candidate-requested corrections (which invalidate old criterion reviews and prior decisions), restrict/lift processing after explicit lawful-basis review, erase active applicant personal data with confirmation and manually purge expired active applicant records. No automatically sent access export, proven requester identity, external system deletion, backup purge or independent regulatory-rights fulfillment is claimed. Erased records retain a PII-redacted tombstone so receipt continuity remains checkable.
7. **Privacy-minimal status and audit.** Workspace dashboards omit contact details, full CVs, evidence quotes and private decision/rights notes. Those fields are available only in the authenticated owner-only detail route. SHA-256 linked receipts store identifiers and snapshot hashes but not CV/contact/notes, with consistency checked on read and write. These are local tamper-evidence checks, **not immutable independently notarized evidence**, and do not defend against an actor with full database control.

## API and authorization

All paths are scoped under `/api/companies/{workspace_id}/recruitment`; owner authentication, current company selection and scope revision are required. Mutations also require the existing CSRF token. Strict Pydantic request contracts deny extra fields; mutations require current object revision where applicable. Access to other company IDs is denied, and viewer/non-owners cannot use recruitment operations.

| Method | Path (relative to recruitment prefix) | Purpose |
|---|---|---|
| GET | `/` | Company dashboard, privacy-minimal applicant list, owner-entered metrics |
| GET | `/history` | Receipt hashes and non-PII action metadata |
| POST | `/jobs` | Job draft |
| POST | `/jobs/{job_id}/review` | Approve/reject exact human-reviewed job |
| POST | `/jobs/{job_id}/report-post` | Attest posting already performed elsewhere |
| POST | `/jobs/{job_id}/close` | Close approved role |
| POST | `/jobs/{job_id}/applications` | Manual candidate intake |
| GET | `/applications/{application_id}` | Private owner-only profile and criterion details |
| POST | `/applications/{application_id}/criterion` | Human job-criterion review |
| POST | `/applications/{application_id}/human-stage` | Owner-only candidate stage/final decision record |
| POST | `/applications/{application_id}/subject-access` | Produce owner-visible candidate data-rights copy |
| POST | `/applications/{application_id}/rectify` | Correct active applicant data and invalidate reviews |
| POST | `/applications/{application_id}/restrict` | Restrict/unrestrict internal processing |
| POST | `/applications/{application_id}/erase` | Erase candidate's active records |
| POST | `/purge-expired` | Owner-triggered expired-record purge |

## Database and code locations

`aiceo/recruitment.py` owns bounded mutation/state rules, workspace tamper checks, review/rights controls and privacy-minimal projections. `aiceo/recruitment_api.py` owns HTTP validation, revision and session/company/owner fences. The models `RecruitmentJob`, `RecruitmentApplication` and `RecruitmentReceipt` correspond to three new tables `recruitment_jobs`, `recruitment_applications` and `recruitment_receipts`. The deterministic **single canonical fresh-install** schema at `database/AI_CEO_MASTER_DATABASE.sql` contains **183 tables** (180 at the plus 3), and there is **no data migration or partial-schema upgrade path**. Install against an empty PostgreSQL database only. The application defaults to disposable local SQLite for development; never ship a prepopulated `data/ai_ceo.db` in a release archive.

`static/app.js` adds the functional company-owner Recruitment Center with job creation/review/manual publication log, private applications, candidate human assessment/stage forms and privacy rights. UI is tested in a synthetic DOM/HTTP harness, **not a real browser**.

## Tests and recorded evidence

From the application root with dependencies installed:

```sh
PYTHONPATH=.:foundation_contracts python -m aiceo.master_sql
PYTHONPATH=.:foundation_contracts pytest -q tests/test_milestone52_recruitment.py
PYTHONPATH=.:foundation_contracts python tests/milestone52_http_smoke.py
node --check static/app.js
node tests/milestone52_ui_checks.mjs
```

The three-process localhost test uses fresh SQLite and real Uvicorn processes, proving local restart persistence, a reviewed job, an applicant, owner erasure and PII-minimal receipts, with **zero external publishing or hiring actions**. The test stores fictional data in a disposable temporary directory. 51 module tests and simulated UI fixtures also run independently. See `evidence/milestone52_verification.json` and `evidence/milestone52/` for exact pass counts, initial errors, final reruns and incomplete full-suite coverage. No result from another milestone is silently represented as a new the test run.

## Operational considerations

Before a real candidate-data deployment: independently review GDPR/privacy notices, controller/processor agreements, lawful basis, role-specific retention and deletion across **all** databases/backups/logging, security and encryption at rest, credential rotation and access controls, retention automation, identity verification and data-subject communications, employment/non-discrimination and AI employment rules by jurisdiction, transparency and fairness testing including protected-attribute proxies, real-browser/accessibility, high-concurrency PostgreSQL and transaction isolation, security/penetration assessments and incident responses. Validate actual application intake and optional job-board integrations only when explicitly authorized and with external-provider credentials/terms. No job-board posting, independent fairness qualification, AI CV assessment, interview automation, candidate communications, real hiring execution or automatic consequential decision is part of .

**Next planned milestone: Interview Engine.** Explicit candidate consent, transparent assistive interviews, accessible human-led scheduling and transcript evidence are prospective only; not implemented by .
