# Interview Engine

Cumulative greenfield AI-CEO, with all existing modules retained. The implemented interview is a **scripted owner-approved question flow**, not a conversational language-model interviewer. Speech playback and speech-to-text are **optional, separately consented, local-only adapters** when actually installed/configured; there is no configured live voice model by default. AI-CEO **never ranks, scores, rejects, hires, infers emotion or infers protected candidate traits automatically**.

## Integrated, working local workflow

1. The selected company owner approves a Recruitment Center vacancy with 1–8 job-relevant criteria and manually records an active applicant. The Interview Engine reuses these original reviewed records, identity, company boundary, scope-revision fence and applicant retention deadline; it has no separate hiring database.
2. The owner schedules each relevant criterion as one question, confirms the exact ISO instant and IANA-zone wall time, planned length (10–90 minutes), approved job digest, HTTPS privacy notice URL and owner review. The date must be 5 minutes to 60 days ahead; the current applicant must remain eligible. The server requires **actual manual review**, not automatic generation of candidate questions.
3. The owner issues or rotates one opaque invitation credential. Only its SHA-256 digest is persisted, and plaintext is returned once to the authenticated owner. AI-CEO **does not send it**. The owner must securely deliver the link through an outside process. Rotate/revoke/cancel or privacy restrictions immediately invalidate the guest credential; access is also time/retention bounded. A candidate can open `/interview#access=ONE_TIME_TOKEN` without an account. **The fragment is deliberately not transmitted in the HTTP request line**; the web client sends the credential in `X-Interview-Token` over its same-origin API. Treat the full link as a secret and do not paste it into public logs or messages.
4. Before beginning, the guest sees the actual owner-declared schedule, links to the HTTPS notice, machine-facilitated/voice disclosure, human-only evidence use, text alternative and withdrawal options. Four separate mandatory acknowledgements are posted to `/consent` and checked on the server. The candidate may begin within 15 minutes before the schedule through 48 hours after it, subject to token/retention validity.
5. The candidate submits each reviewed job-related answer in order (2–2500 characters), with unique request keys and revision fences. The candidate can inspect and edit prior answers before final submission. Text works by default; optional microphone conversion returns **only an editable transcription draft**, never submits it automatically. The candidate can request a human-led alternative or withdraw; both clear active interview answers and revoke access. Submission revokes access and preserves exact text for authorized human review.
6. The owner opens the private candidate transcript and can enter a finding per answer, with an exact answer digest, literal evidence quote where asserted, and written human rationale. A final human review requires all answer-level reviews and a substantive note. This only records **human evidence review**, never a hiring decision; earlier Recruitment Center human decision authority remains separate.
7. Candidate rectification, processing restriction, erasure and expired-record cleanup propagate into the interview data in the same DB transaction. A candidate data-subject export may include the current transcript and review evidence after the existing **owner-attested independent identity check**. Active interview data are cleared on restriction, rectification and erasure; receipt history retains only IDs and snapshot hashes. This **does not delete database backups, external recipient copies or owner-sent links**.

## Public vs private views and authority

- **Owner UI:** Interview Engine in the selected-company workspace navigation; schedule and edit/revoke invitation, cancel, open exact private transcript, human evidence review, audit receipts and scoped counts. Only a company owner can operate these controls; company selection and CSRF are enforced for mutations. Private details are fetched on demand and cleared on company switch.
- **Guest portal:** `/interview` (separate `static/interview.html`, `static/interview.js`, `static/interview.css`), token-only, no owner session cookies attached. The guest sees *only* approved questions, their own answers, the declared notice/schedule and disclosure. The API does not expose the owner's email, contact details, applicant CV, applicant identity, application ID or other candidates.
- **External services:** No mail, calendar-provider link, job-board action, automated recruitment decision, audio archiving or external voice request is invoked. The HTTPS notice is an owner-declared link, **not** fetched, independently verified or a legal certification. The owner is responsible for a valid candidate-specific privacy notice and lawful processing basis.
- **Speech:** Audio input restricted to canonical mono PCM16 16 kHz WAV, at most 30 seconds; local recognition adapter (`AI_CEO_VOICE_STT_URL` local-only or optional installed FFmpeg/PocketSphinx), optional installed eSpeak TTS (`AI_CEO_VOICE_ESPEAK` absolute path). See `.env.example` and `aiceo/voice.py`. No audio blob is persisted. Speech requests are concurrency- and session-budget limited. Absence, errors or exhaustion fail closed with an available typed-answer path. Real configured speech-adapter quality and acoustic accessibility were **not** validated in .

## HTTP endpoints

### Authenticated owner — `/api/companies/{workspace_id}/interviews`

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Current company sessions and strictly labelled metrics |
| `GET` | `/history` | Local hash-chained, privacy-minimal event receipts |
| `POST` | `/` | Schedule validated owner-reviewed questions for an eligible applicant |
| `GET` | `/{interview_id}` | Private transcript and human evidence |
| `POST` | `/{interview_id}/invite` | Issue/rotate hash-stored candidate access (raw token returned once) |
| `POST` | `/{interview_id}/revoke` | Revoke live bearer access |
| `POST` | `/{interview_id}/reschedule` | Replace reviewed schedule/questions and invalidate invitation |
| `POST` | `/{interview_id}/cancel` | Revoke session / close current internal plan |
| `POST` | `/{interview_id}/review` | Individual exact-answer citation review by a human |
| `POST` | `/{interview_id}/complete-review` | Record completion of all human evidence reviews only |

### Token-bearing candidate — `/api/interviews/guest`

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Limited invitation data and own written transcript |
| `GET` | `/capabilities` | Optional installed local speech capabilities |
| `POST` | `/consent` | Exact notice/disclosure and affirmative consent acknowledgements |
| `POST` | `/answers` | Persist bounded sequential candidate-authored response |
| `POST` | `/edit` | Correct a previous response before final submission |
| `POST` | `/submit` | Finalize and revoke bearer access |
| `POST` | `/withdraw` | Clear active interview content and revoke access |
| `POST` | `/request-human` | Clear active automated interview and request nonautomated alternative |
| `POST` | `/speak` | Optional local TTS of a reviewed question (separate explicit voice opt-in) |
| `POST` | `/transcribe` | Optional local STT of bounded WAV to an **editable, unsaved** draft |

Both routers use strict contracts and current source/authority checks. The guest cannot change an approved question or see anything from a separate session/company. Owner and guest operations produce a locally chained `InterviewReceipt` with a current `InterviewSession` record fingerprint; these are tamper-evident **inside the database**, not external immutable notarization.

## Database and code

- `aiceo/interview_engine.py` — schedule/consent/transcript rules, access/review/privacy/tamper logic.
- `aiceo/interview_api.py` — scoped owner HTTP routes and separate candidate bearer routes.
- `aiceo/recruitment.py` — interview privacy-propagation hooks in candidate rights and retention actions.
- `aiceo/models.py` — **two added tables**: `interview_sessions` and `interview_receipts`.
- `static/app.js`, `static/interview.{html,js,css}` — real owner-side interface and candidate text/optional local speech portal.
- **One complete fresh-install SQL** `database/AI_CEO_MASTER_DATABASE.sql`, now **185 tables** (183). This project has no live database migration chain. Initialize only a brand-new database and never ship a stale SQLite development database.

## Verification commands and scope

```sh
PYTHONPATH=.:foundation_contracts python -c 'from aiceo.master_sql import ensure_matching; ensure_matching()'
PYTHONPATH=.:foundation_contracts pytest -q tests/test_milestone53_interview.py
PYTHONPATH=.:foundation_contracts python tests/milestone53_http_smoke.py
node --check static/app.js
node --check static/interview.js
node tests/milestone53_ui_checks.mjs
```

The 11 the authenticated and bearer HTTP tests cover exact consent, time zone and question validation, replay/idempotency and token hashing, answer correction, human-only reviewed evidence, candidate withdrawal/rights, revocation, tamper, denied routes, company isolation and viewer role denial, and absence of speech adapters. Real loopback HTTP smoke spans **three separately started Uvicorn processes**, and demonstrates a schedule, persisted consent and answers across restarts, token revocation at final submission and privacy-minimal audit state. 52 focused modules and earlier simulated interface checks are run separately.

**Browser qualification caveat:** Headless Chromium was launched in the build environment but refused localhost navigation with `net::ERR_BLOCKED_BY_ADMINISTRATOR`; therefore `tests/milestone53_browser_smoke.py` is an optional unverified browser acceptance harness and there is **no claim of real browser E2E pass**, including accessibility or configured microphone behavior. The mocked owner UI tests are genuine deterministic DOM/HTTP simulations, **not** a substitute for that gate. The full inherited multi-milestone backend suite was attempted but exceeded the run window; independently completed 53 modules do not count as a full regression. Exact contemporary outcomes are recorded at `evidence/milestone53_verification.json`.

## Operational considerations

Before using real applicant information, independently qualify actual PostgreSQL installation, concurrency/races, verified notice and voluntary consent, candidate identity and accessible alternatives, locale/timezone/DST scheduling, retention and deletion across logs/backups, encrypted sensitive storage, GDPR/employment and AI-rule applicability and fairness, security audit and hostile bearer-token testing, browser E2E and assistive-technology accessibility, installed local speech quality, multi-device recovery, generated invitations and privacy-preserving distribution; the full inherited tests and target installation matrix remain open. No promises that interviews, candidates, external communication or actual business operation are production-ready.

**Next planned milestone:** 54 — Executive Reporting (verified, scoped evidence-backed owner briefings, unknowns, exceptions, and scheduled reports, without fabricated external results).
