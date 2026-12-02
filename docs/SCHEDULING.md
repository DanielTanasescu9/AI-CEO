# Scheduling Engine

AI-CEO v0.30.0 adds durable, owner-configured schedules over the existing agent and workflow engines. The same model gateway, database worker, permissions, approvals, quota reservations and financial settlement remain authoritative. No additional service, paid account, model runtime or mandatory Python dependency is introduced.

## Start and use

Install the supplied requirements and run `python -m aiceo.dev` for the private development launcher. It starts the API and canonical worker. Operators running separate processes use `python -m aiceo.worker`; an API process alone stores schedules but does not execute them. Fresh database initialization is `python -m aiceo.migrate`, schema `0030`. This release adds four domain tables, bringing the fresh schema to 83. It is the evolving schema of this greenfield application.

1. Configure a project budget, enabled agent and eligible provider/model. Local inference can use accurate zero pricing without a paid provider account. Provider capacity, route eligibility and privacy settings still apply.
2. Grant every tool the scheduled agent or workflow is allowed to use through existing Tool Control. A schedule cannot grant a tool. No tools are selected by default in the new form.
3. Open **Scheduling**. Choose the explicit project, agent and provider, and an agent objective or a saved workflow definition. Configure native execution limits and privacy. Workflow versions and all referenced sub-workflow versions are pinned at schedule creation.
4. Choose one-shot, elapsed interval or numeric cron timing, a named IANA timezone, and an offset-aware anchor. Preview shows UTC instants and their representation in the named zone. Date strings without an explicit offset are rejected.
5. Set a finite occurrence count, lifetime cost allowance, concurrency, missed-run policy and priority. Creation defaults to disabled; **Enable immediately** is an explicit form choice. Disabled creation does not queue native work or reserve model money.
6. Enable, pause, resume or cancel from the schedule detail. Definitions are immutable: create a replacement to change the objective, scope, timing or limits. Controls carry the observed revision and reject stale updates. Only the initiating owner controls a schedule; workspace owners can inspect scoped records.
7. Inspect next due time, worker heartbeat, missed counts, occurrence receipts and links to native agent/workflow execution. Workflow approval nodes still require the existing explicit owner decision.

The UI displays the newest 100 occurrences and newest 100 schedule events. Older records remain in the database and backups. The UI is not a physical deletion or comprehensive export interface.

## Timing contract

| Kind | Required timing fields | Meaning |
|---|---|---|
| One-shot | `kind: "once"`, `timezone`, offset-aware `at` | One UTC instant; no implicit local-time interpretation. |
| Interval | `kind: "interval"`, `timezone`, offset-aware `start_at`, integer `seconds` | Anchored elapsed UTC intervals, 60–31,536,000 seconds. DST does not shift the elapsed period. |
| Cron | `kind: "cron"`, `timezone`, offset-aware `start_at`, `expression` | Numeric five-field minute/hour/day-of-month/month/day-of-week cron, bounded to a five-year next-occurrence search. |

Cron accepts `*`, numeric values, lists, ranges and steps. It has no arbitrary expressions, seconds field, names, macros, shell command, `L`, `W`, `#` or random jitter. Sunday is 0 or 7. When both day-of-month and day-of-week are restricted, standard OR matching applies. A malformed or unsupported expression is rejected.

The only cron DST policy is `skip_gap_first_fold`: nonexistent local wall times are skipped; a repeated wall time runs once at its earliest UTC occurrence. For example, Copenhagen's repeated 02:30 in autumn runs at the first 02:30 only. Half-hour changes and skipped dates are handled through `zoneinfo` round trips. An anchor with an explicit offset specifies an instant even if that offset differs from the named zone's offset; preview makes the conversion visible.

Cron's five-year search limit is explicit. If a valid current occurrence exists but the next one is outside that horizon, the current occurrence is allowed to settle and the schedule then reports a horizon block. A `None` result is not a claim that the cron can never match again. This matters for a 2096 leap-day occurrence followed by the non-leap century year 2100.

Creation accepts anchors at most 366 days in the past and five years in the future; optional expiry must be in the next five years and after the first occurrence. Automatic recovery blocks due cursors, old pending occurrences and expired claims more than 366 days late. The owner must inspect the record and create a new bounded definition instead of silently replaying an unbounded history.

The host must have current IANA timezone data for the requested zone. Unknown/unavailable zones fail closed. Future calculations use the installed timezone rules; already persisted UTC due identities are never shifted to a new instant. A configuration/rule mismatch can block admission for review. The application does not synchronize host clocks or qualify distributed clock skew. Clock rollback does not rewind the persisted due cursor or remove uniqueness constraints.

See `TIME.md` for the complete pure-clock API and grammar.

## Missed occurrences and resource limits

**Skip** drops instants older than the configured grace period. It records exact skipped ranges/counts without materializing one row per missed minute. A pending occurrence that has become stale before claim is also skipped. Due instants still within grace are materialized in a bounded batch; any overflow is explicitly recorded as skipped.

**Catch up** retains the oldest bounded cohort, at most `catch_up_limit` pending/claimed occurrences per schedule. Already persisted unadmitted work consumes this same recovery capacity. New overdue cursor work cannot open an extra batch behind a full retained cohort; excess instants receive exact range-skip receipts. Each tick admits at most one occurrence per schedule, subject to all remaining limits. This avoids an unlimited replay loop after downtime.

| Limit | Implemented bound |
|---|---:|
| Total definitions per workspace | 500 |
| Enabled schedules per workspace | 64 |
| Admitted occurrences over one schedule's lifetime | 1–10,000 |
| Concurrent claimed/admitted occurrences per schedule | 1–4 |
| Concurrent claimed/admitted scheduled occurrences per workspace | 8 |
| Pending/claimed materialization capacity per schedule / workspace | 32 / 128 |
| Catch-up cohort | 1–10 |
| Grace period | 1–3,600 seconds |
| Schedules materialized / admitted per worker tick | At most 10 / 10 |
| Initial schedule claim lease | 30 seconds |
| Safe pre-admission claim attempts | At most 3 |
| Worker heartbeat considered offline after | 45 seconds |
| Priority | 0–9; 9 highest |
| Lifetime cost allowance | 0–1,000,000,000 micro-USD |

Priority controls schedule occurrence admission. Candidates age by waiting time; each priority point contributes five seconds, and each tick visits each selected schedule once. Persisted selection/check times rotate bounded cohorts so concurrency-blocked schedules or long-running executions cannot indefinitely hide later work. Existing canonical model dispatch remains FIFO. This is not a CPU reservation, real-time guarantee, global GPU scheduler or a priority override for already queued model calls.

The separate existing native execution limits remain enforced: agent step, token, per-execution cost and deadline bounds; graph parallelism, total/node budgets, approval waits and bounded known-safe pre-admission retries; provider context and quota limits; and project/workspace/agent financial admission. An approval wait occupies the schedule's occurrence slot and allowance. Schedule expiration and finite counts do not grant an approval or create an external effect.

## Durable admission and accounting

`Schedule` stores the immutable definition and hash, initiating owner and scope, next UTC cursor, control revision, limits and derived counters. `ScheduleOccurrence` identifies one exact UTC due instant with a unique `(schedule_id, due_at)` constraint. `ScheduleEvent` records due, skipped-range, claim, admission, control and settlement receipts with a hash chain. `SchedulerWorker` stores liveness only.

The scheduler acquires the workspace row before mutation, so schedule controls, claims, allowances and admission share a lock order. A claim receives a random token, generation and short lease. Native admission uses the internal request key `schedule:<occurrence UUID>`. The occurrence's admitted state, native execution ID, canonical initial run/queue record and any financial/quota reservations commit in the same database transaction. A savepoint rolls back all partial native writes when admission rejects a budget, quota, source or permission.

A crashed claim is safe to reclaim only when there is no committed native execution receipt. An expired or superseded token cannot admit. If an unexpected native receipt exists, recovery records uncertainty instead of replaying. Once native admission commits, API or worker restart does not create a second native execution. Provider dispatch and settlement use the existing canonical fenced worker; a stale or uncertain provider call is not automatically retried.

The schedule's `spent_micro` and `held_micro` are **derived lifetime-allowance figures**, not another financial ledger. While an occurrence is claimed or active, its entire configured native cost cap consumes allowance. Confirmed terminal settlement frees unused allowance and adds actual canonical spend. Unknown or corrupt receipts retain the unused cap and block further automatic admissions. The canonical project and provider reservations continue to account for money. This conservative allowance can be larger than the currently reserved individual model step.

Agent and workflow source/configuration/scope bindings are checked before later native dispatches and graph child actions. Scheduled graph children must retain the approved objective, child configuration, owner/scope and deadline. Missing source, tampered pointers or native receipts cannot be used to cancel or settle an unrelated execution. Unknown outcomes require inspection through the established canonical reconciliation controls; an uncertain schedule occurrence remains non-replayable and cannot be resumed to repeat the effect.

## Control and permission semantics

| Operation/state | Future admissions | Already admitted native work |
|---|---|---|
| Disabled | None | Creation starts no work. |
| Pause | Stops admission; pending/claimed receipts are cancelled and fenced | Drains under its existing native deadline and policy. |
| Resume | Revalidates definition, owner, source and grants; applies configured missed-run policy | Does not replay cancelled, failed or uncertain receipts. |
| Cancel | Permanent stop, with stale-token fencing | Uses cooperative canonical cancellation. A request already received by a provider may finish and incur a real charge. |
| Expiry | Stops new admissions | Preserves native deadlines for work already admitted. |
| Count exhausted | Stops new admissions and cancels excess waiting receipts | Drains admitted work. |
| Lifetime allowance exhausted | Stops new admissions when no active allowance can be freed | Does not fabricate a billing settlement. |
| Blocked | Requires owner inspection and, where valid, explicit resume | Revoked authority still blocks later model/tool dispatch. |

Time, worker presence or a model-generated instruction never creates authority. Every admission rechecks the initiating owner, workspace/project/agent/provider scope, enabled agent/provider, privacy, model policy and all requested tool grants. Native admission rechecks actual budgets, quotas and capacity. Revocation before dispatch prevents use even after a run was queued. The reserved `schedule:` execution-key namespace is rejected by direct native agent/graph APIs.

The existing the fixed conversation-status route consumer still runs on the same worker before/after canonical work. Scheduling does not create, widen or renew a route, change its recipient or template, convert an agent result into a conversation turn, or authorize arbitrary outbound text. Existing notices still require their original standing grant or exact review. Scheduled agent/workflow outcomes are visible in Scheduling and the native execution interfaces. General event subscriptions and event-triggered actions belong to planned .

## API

| Method/path | Behavior |
|---|---|
| `GET /api/schedules` | Workspace-scoped definitions, counters and next due time. |
| `POST /api/schedules` | Strict immutable definition, explicit scope/template/allowance and workspace idempotency key. Exact replay returns the same record; changed payload returns 409. |
| `POST /api/schedules/preview` | Strict timing, optional aware `after`, count 1–10; returns actual UTC instants and DST policy. |
| `GET /api/schedules/status` | Worker liveness and scoped overdue/active counts. |
| `GET /api/schedules/{id}` | Detail, native links, newest 100 occurrences/events and integrity receipts. |
| `POST /api/schedules/{id}/{enable,pause,resume,cancel}` | Initiating-owner action with integer `revision`; stale revision returns 409. |

All endpoints use existing owner authentication; mutations and preview require existing CSRF validation. Create/preview/control JSON is bounded to 32 KiB / 4 KiB / 1 KiB. Unknown fields, duplicate JSON keys, non-finite numbers and coercions of strict controls are rejected. The nested template uses the existing native schemas and cannot supply its own execution idempotency key. Schedule names and native objectives are not inserted into external notification templates.

## Validation and operational limits

the test modules exercise pure time rules, authenticated API/UI contracts, native admission and settlement, concurrency, crash recovery, missed runs, scope/revocation, allowances, source integrity, graph approval and bounded scan fairness. `tests/milestone30_http_smoke.py` starts actual Uvicorn and independent workers against a controlled loopback model HTTP endpoint, restarts them, checks exactly matched requests/occurrences and verifies fresh schema parity.

Pure clock fixtures and controlled model replies do not establish real LLM quality. Node checks use a mocked DOM/API, not a provisioned browser. This environment cannot run the inherited AF_UNIX-dependent fixtures, a usable Chromium executable, PostgreSQL or Docker. No environment permission was weakened. The master and `evidence/milestone30_verification.json` record exact final counts, initial corrected fixture/version assertions and unrun gates. Production scheduling reliability, multi-host PostgreSQL concurrency, clock skew, overload/latency objectives, target browser and platform installation remain unqualified. Preserve B01–B34 and all unfinished earlier milestone obligations.

No external account is provisioned, real recipient contacted, code published or production deployment performed by this release. Source, definition and receipt hashes aid integrity checks; they are not signatures or protection from a privileged database rewrite. Keep the database, configured credentials and backups private.
