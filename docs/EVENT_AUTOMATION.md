# Event Automation operator guide

**Application v0.31.0; fresh schema 0031.** Event Automation subscribes to existing authenticated source receipts, evaluates a bounded condition and admits a fixed owner-authorized agent execution or workflow. It uses the existing canonical worker, model routes, tool grants, approval gates, financial reservations and settlement receipts.

The owner chooses the source, condition, native template and finite limits before enabling the rule. Event data never supplies an owner identity, changes a model route, expands tools, interpolates a prompt or approves an external action. The application has no general public event-ingestion endpoint or executable event-expression language.

This guide describes the implemented [event engine](../aiceo/event_engine.py) and [owner API](../aiceo/event_api.py). Companion references cover the [condition language](RULES.md), [verified source adapters](SOURCES.md) and [owner interface](UI.md).

## 1. Runtime and installation

Use the existing application installation and private configuration:

```bash
python -m pip install -r requirements.txt
python -m aiceo.dev
```

The developer launcher starts the API and canonical worker. When running them independently, start the worker with:

```bash
python -m aiceo.worker
```

Event automation adds no mandatory dependency, broker, subscription, external account or separate daemon. Python 3.11+ and the existing application requirements remain the baseline. A trusted compatible local model can provide inference without a paid model API. Operators still supply their own model runtime, hardware and any optional service credentials; those resources can have costs.

Private development uses SQLite. The optional PostgreSQL configuration uses `AI_CEO_DATABASE_URL` and requires a provisioned fresh database initialized with `python -m aiceo.migrate`, at schema `0031`. Schema creation and local SQLite integration do not establish real PostgreSQL concurrency or operational qualification. Preserve the existing cookie, bootstrap, credential and network restrictions when deploying outside a private loopback installation.

There are no new event-engine environment variables. Source-specific variables remain optional and retain their existing meaning: application bindings and callback secrets, channel/provider bindings, and the chosen model configuration. Secrets belong in the operator's environment; rules store identifiers, contracts and credential fingerprints rather than secret values. See the existing [installation README](../README.md), [configuration](../aiceo/config.py), [application integrations](../aiceo/application_integrations.py) and [channel setup](CHANNELS.md).

## 2. Eligible sources

Each rule subscribes to one exact source kind and source ID. The source inventory reflects the initiating owner's current authority.

| Source kind | Source ID | Event type | Eligibility boundary and retained content |
|---|---|---|---|
| `application` | Application connector UUID | `application.callback` | Existing raw-body HMAC, timestamp, schema, operator binding and tool-grant checks must pass. The event contains receipt metadata and hashes. Bounded parsed callback JSON is retained only when explicitly authorized. |
| `channel` | Message channel UUID | `channel.reviewed` | The owner must import the exact incoming quotation through the existing conversation review path. The event contains IDs, assurance metadata and hashes; channel text and conversation/model output are omitted. |
| `schedule` | Schedule UUID | `schedule.terminal` | A terminal occurrence must have valid source and settlement evidence. The event contains occurrence state, native IDs and observed spent/held amounts. Native-backed non-uncertain outcomes must agree with canonical settlement. |
| `automation` | Parent event rule UUID | `automation.terminal` | A parent delivery must have eligible terminal native evidence. The event contains bounded terminal metadata and causal ancestry; depth and repeated-rule checks still apply. |

Source and target share the workspace, initiating owner, project and agent. Channel, schedule and automation sources also pin provider/privacy when supplied by their source contract. An application connector does not choose a model; its owner explicitly chooses an eligible provider and privacy class in the native template.

Authenticated source metadata preserves its assurance level. A reviewed operator-relay message does not acquire the same provenance as a provider-authenticated callback simply by entering this engine. Current channel opt-out, session state, exact quotation provenance, connector generation, credential binding, grant and model restrictions remain authoritative. A valid signature proves the accepted protocol evidence; it does not prove the truth of a remote business claim. Source behavior is implemented in [event_sources.py](../aiceo/event_sources.py).

## 3. Create and activate a fixed rule

In **Event Automation**, inspect **Sources**, then create a rule from an eligible source. Rules are immutable versions. Use a new version and request key when changing the condition, source binding, template, retention choice or limits. Existing control actions change lifecycle state, not the frozen definition.

Start with a small TTL, count, concurrency and lifetime allowance that suit the authorized work. Preview the condition against a synthetic envelope before saving. Preview has no persistence or admission effect and does not authenticate the supplied sample. A true preview result does not promise that future source authority, quotas or native execution checks will pass.

Creation defaults to `enabled: false`, `store_payload: false` and `ordering: "arrival"`. Save the definition, inspect its pinned scope and enable it explicitly. The API can create an enabled definition only when the owner explicitly supplies `enabled: true`.

The following is an illustrative `POST /api/automation/rules` body for a metadata-only application subscription. Replace every UUID with a real eligible source/project/agent/provider ID. Grant `project.status` to the selected agent/project before using this template, and configure an eligible local provider for `LOCAL_ONLY`.

```json
{
  "name": "Reviewed callback project draft",
  "version": 1,
  "idempotency_key": "callback-project-draft-v1",
  "source_kind": "application",
  "source_id": "11111111-1111-4111-8111-111111111111",
  "condition": {
    "path": ["event_type"],
    "op": "eq",
    "value": "application.callback"
  },
  "target_kind": "agent",
  "template": {
    "project_id": "22222222-2222-4222-8222-222222222222",
    "agent_id": "33333333-3333-4333-8333-333333333333",
    "provider_id": "44444444-4444-4444-8444-444444444444",
    "objective": "Read current project status and prepare an evidence-linked draft for owner review.",
    "privacy_class": "LOCAL_ONLY",
    "tools": ["project.status"],
    "require_evidence": true,
    "max_steps": 3,
    "max_seconds": 300,
    "max_output_tokens": 256,
    "max_total_tokens": 4000,
    "max_cost_micro": 100000
  },
  "enabled": false,
  "store_payload": false,
  "event_ttl_seconds": 3600,
  "max_events": 100,
  "max_deliveries": 20,
  "max_concurrency": 1,
  "max_lifetime_cost_micro": 1000000,
  "max_attempts": 3,
  "retry_backoff_seconds": 5,
  "max_cascade_depth": 2
}
```

The native template cannot contain its own `idempotency_key`. The engine assigns the permanent key `event:<delivery UUID>`. An agent template uses the existing native agent schema. A workflow template uses the existing graph-start schema, including its saved definition ID, node/total allocations, parallelism and native retry limits. Expanded workflow source and referenced definition digests are pinned when the rule is created. Native workflow retry settings and event admission retry settings control different boundaries.

The create request's idempotency key is scoped to the workspace. Repeating the exact request retrieves the same rule; reusing its key with different parameters or owner identity produces a conflict. Keep the same request key after an ambiguous create-response timeout. No API operation edits an accepted definition in place. The contracts are in [event_api.py](../aiceo/event_api.py) and the shared [native admission adapter](../aiceo/scheduling_admission.py).

## 4. Conditions and retained data

A condition is a strict JSON tree of `all`, `any`, `not` and leaves containing exactly `path`, `op` and `value`. Supported operators are `eq`, `ne`, `in`, `exists`, `gt`, `gte`, `lt`, `lte` and `contains`. Paths use dictionary keys beneath `event_type`, `source_kind`, `source_id`, `subject` or `data`.

There are no regular expressions, attribute reads, array-index expressions, arithmetic, callbacks or code execution. Unknown keys and ambiguous nodes are rejected. Numeric equality follows JSON types: `1` and `1.0` are equal; `true` and `1` are distinct. Strings are not converted to numbers. Missing or incompatible values remain unknown through ordinary negation and do not match. Use an explicit `exists` comparison with Boolean `false` when absence is intended.

The condition is limited to 8,192 encoded bytes, depth five, 64 nodes and 32 predicate leaves. Individual scalar lists have at most 16 entries, predicate string literals at most 512 UTF-8 bytes, and paths at most eight segments. The event envelope has a separate 16,384-byte budget with depth, collection, string and total-node limits. [RULES.md](RULES.md) specifies the full grammar, missing-value semantics and exact bounds.

`store_payload` is available only for application callbacks. If at least one eligible same-owner application rule explicitly enables it, the shared event can contain bounded parsed JSON under `data.payload`. A rule that did not authorize retention has that field removed before its condition is evaluated. For example, a retained-payload rule may compare:

```json
{
  "all": [
    {"path": ["event_type"], "op": "eq", "value": "application.callback"},
    {"path": ["data", "payload", "event"], "op": "eq", "value": "ready"}
  ]
}
```

These values choose whether the fixed template may run. They are not copied into its objective, instruction, model messages, tool arguments or approval decision. The native agent still sees its ordinary owner-authored objective, authorized project context and native observations.

Retention rejects payloads that exceed the event bounds or reflect an exact current connector credential. An otherwise valid legacy callback can still be acknowledged while a metadata-only rejected event records the retention failure; its evaluation becomes a dead letter without native admission. This exact credential check is not general-purpose data-loss prevention. Do not send secrets to a callback intended for retention.

Rule, event and delivery reads are scoped to the initiating owner, including other owners in the same workspace. Source revocation can hide an event body while preserving its hashes and historical metadata. TTL, pause, expiry and cancellation are authorization controls, not physical deletion or a backup purge. Retained event JSON and audit evidence remain database content; hashes are also sensitive metadata. See [source retention behavior](SOURCES.md).

## 5. Activation, cursors, ordering and TTL

Enable and resume establish a new activation boundary using the current event sequence and source cursor. They do not import application callbacks already acknowledged without a subscription, old event records, or earlier terminal receipts. Pausing does not queue an unlimited historical backlog for later resume.

Application callbacks are captured synchronously after their existing authentication checks. Channel and schedule sources are polled from durable `(timestamp, receipt ID)` cursors, with stable ordering for equal timestamps. Channel cursors use the owner's review time, so an older incoming message explicitly reviewed after activation remains discoverable. Schedule cursors use terminal settlement time. On source-queue backpressure the collector leaves its cursor before the unaccepted receipt and tries again later.

Automation terminal emission uses a durable `emit_pending` marker. If downstream capture returns 429, the marker stays pending; retry attempts enqueue metadata only and never repeat the parent native execution. Terminal receipts predating a subscriber's activation are excluded. Capturing the same source receipt again returns the same event identity.

Each delivery pins the rule's original activation time in `authorized_at`, covered by its immutable binding hash. A shared channel, schedule or automation event published late cannot authorize a rule enabled after the underlying review/completion occurred: evaluation records a dead letter, and admission, dispatch and replay check the same original boundary. Application callbacks use their verified ingress receipt time for activation, while their source timestamp still participates in TTL and ordering. The pinned boundary preserves authorization for an already admitted job when the owner later pauses or resumes future admissions.

`ordering: "arrival"` evaluates captured events by their persisted workspace sequence. `reject_older` also maintains the greatest observed source occurrence time: an older source timestamp is recorded as ignored instead of matched. Equal source timestamps remain eligible. There is no distributed event-time reorder window or reconstruction of a remote system's total order.

The delivery's expiry is fixed when evaluated: the earlier of its original occurrence/receipt time plus the rule TTL, further limited by any rule expiry. TTL defaults to 3,600 seconds and may be 60–86,400 seconds. Optional rule expiry must be offset-aware, in the future and within the engine's five-year bound at creation. Events more than five seconds ahead of the evaluation clock are rejected. Operators must maintain suitable host/source clocks; this release does not synchronize them.

**Event TTL and rule expiry are rechecked before admission and later native dispatch.** Waiting for capacity, retry, owner replay or a workflow approval does not extend them. This differs from the retained scheduling behavior where schedule expiry stops future admissions while admitted work keeps its native deadline. For an event-origin workflow, approval must still occur early enough for the event, rule and native deadline to permit later work. A provider request already transmitted cannot be recalled by expiry.

| Rule state/control | Waiting and future deliveries | Already admitted native work |
|---|---|---|
| `disabled` | No subscription capture or admission until explicit enable. | Creation starts none. |
| Pause | Cancels pending/retry/claimed deliveries and fences existing claims. | May drain while source authority, event TTL, rule expiry and native limits remain valid. |
| Resume | Revalidates the immutable source/template and starts from a new activation boundary. | Does not recreate previous deliveries or reset their deadlines. |
| Cancel | Permanently stops future work and cancels waiting deliveries. | Requests cooperative canonical cancellation after validating the exact native binding. |
| `expired` | Stops new work; waiting deliveries become terminal. | Later dispatch is denied by event-origin expiry checks. |
| `exhausted` | Finite event, delivery or lifetime allowance limits prevent further admission. | Existing valid native work may settle under its original limits. |
| `blocked` | Requires owner inspection; resume rechecks current authority and remaining lifetime. | Invalid authority still prevents dispatch; uncertain effects are not replayed. |

Controls require the observed integer revision. A stale revision returns 409; refresh and review the current record before issuing another deliberate control. A pinned credential, source generation or definition change may require a new immutable rule version rather than resuming the old authorization. Lifecycle code and cursor checks are in [event_engine.py](../aiceo/event_engine.py).

## 6. Durable admission and financial accounting

`EventRule` stores the fixed authorization and limits. `EventRecord` binds one authenticated source receipt to an immutable envelope, source snapshot and causal ancestry. `EventDelivery` uniquely pairs one rule with one event, carrying evaluation, claim, admission, retry/replay and settlement evidence. `EventReceipt` appends the rule's chained lifecycle history. The schema enforces unique source receipts and rule/event deliveries; a match does not create multiple native identities.

Workspace mutation uses the same row lock as scheduling. A claim reserves a conservative allowance and records a random token, rule revision and 30-second lease. At native admission the token, lease, generation, original TTL, source authority, positive evaluation and actual immutable condition are checked again. Native admission, its canonical run/queue writes, quota and financial holds, and the delivery's native receipt commit together. Rejected admission rolls back the nested transaction's native effects.

Later agent dispatch and graph advancement check the event origin again. Native IDs, request key, fixed configuration, scope, admission timestamp, deadline and allocation must agree. Event workflows also preserve the exact authorized child objective/configuration/scope and retain their origin linkage. Removing an origin receipt, changing the admitted timestamp or changing a nonmatching delivery to `pending` cannot authorize execution.

The rule's `spent_micro` and `held_micro` are lifetime allowance counters over canonical receipts. They are not another charge ledger. A claimed or active delivery consumes its entire configured native cost cap; confirmed settlement records actual canonical spend and frees unused allowance. An uncertain or inconsistent outcome retains the remaining conservative cap and blocks automatic rule resumption. Existing project/provider reservations remain the money authority.

A native approval gate can leave a workflow awaiting the initiating owner's exact checkpoint decision. Its delivery still consumes concurrency and allowance while waiting. Event matching cannot approve the gate. Application connector operations, publication and external channel sends retain their own authorization and approval controls. An event rule does not create or widen a the notification route, choose a recipient or convert arbitrary event/model text into an outbound message. Existing fixed conversation-status notifications run independently under their original grants.

See the [native admission adapter](../aiceo/scheduling_admission.py), [agent guards](../aiceo/agent_engine.py), [graph guards](../aiceo/graph_engine.py) and [notification boundaries](NOTIFICATIONS.md).

## 7. Retries, exact replay and uncertainty

Automatic retry applies only to a known failure before native admission: a completely rolled-back HTTP 429 or 503 admission failure, or recovery of an expired claim with no committed native execution. Permanent denials become dead letters. Provider-side errors and ambiguous dispatched calls are not retried by the event engine.

`max_attempts` is 1–3 per attempt cycle, default three. The backoff base is 1–300 seconds, default five; delays double with the cycle's attempt count. The default first and second retry waits are five and ten seconds. A retry is scheduled only if it still fits the original delivery TTL, unchanged rule generation and enabled rule lifetime. A stale claim token cannot admit after recovery or control changes.

Manual replay is an exact same-event review operation, available only when all checks still pass:

- The delivery is a `dead_letter` with a positive original evaluation and a condition that still matches its immutable event.
- No native agent/workflow receipt exists, including lookup by the permanent `event:` request key.
- The initiating owner reviews the current delivery revision, exact event hash and exact rule hash, and explicitly confirms the same event.
- Source authority, rule state, original TTL, lifetime count/allowance and queue capacity still permit admission.
- Fewer than three manual replays have been recorded for that delivery.

Replay resets the bounded attempt cycle but preserves the delivery ID, native request key, original event and original expiry. Total attempts and replay history remain visible. It does not create a new event or a fresh TTL. Cancelled/ignored deliveries, native failures after admission, completed work, expired work and uncertain effects do not become replayable through this route.

For example, after inspecting `GET /api/automation/deliveries/{id}`, an eligible replay request contains:

```json
{
  "revision": 4,
  "event_hash": "<exact 64-character lowercase event hash from the delivery>",
  "rule_hash": "<exact 64-character lowercase rule hash from the delivery>",
  "confirm_same_event": true
}
```

Replace these illustrative strings and revision with the exact current values. The API rejects malformed hashes and non-Boolean or false confirmation. `replayable: true` is an advisory current view; the mutation rechecks every condition under the workspace lock.

An unexpected native receipt during claim/recovery, a corrupt settlement binding or an unknown provider outcome becomes `uncertain`. Investigate the existing native run and billing reconciliation evidence. Financial reconciliation does not automatically clear the event's conservative allowance or authorize repetition. A rule with an uncertain delivery cannot be resumed for automatic replay. Recovery, retries and reviewed replay are implemented in [event_engine.py](../aiceo/event_engine.py).

## 8. Resource bounds and worker fairness

The limits below are enforced separately. A free source backlog slot does not imply a free delivery slot, model quota, financial allowance or provider request slot.

| Resource | Implemented bound |
|---|---:|
| Event rule definitions per workspace | 500 |
| Enabled event rules per workspace | 64 |
| Eligible unevaluated source backlog per rule | 32 |
| Workspace unevaluated backlog, counted across subscriber fanout | 256 |
| Waiting event deliveries per rule (`pending`, `retry_wait`, `claimed`) | 32 |
| Shared workspace waiting capacity | 128 |
| Shared workspace inflight capacity (`claimed`, `admitted`) | 8 |
| Concurrent event deliveries per rule | 1–4; default 1 |
| Evaluated events over a rule's lifetime | 1–10,000; default 1,000 |
| Native admitted deliveries over a rule's lifetime | 1–1,000; default 100 |
| Lifetime cost allowance | Required; 0–1,000,000,000 micro-USD; must cover one configured native cap |
| Event TTL | 60–86,400 seconds; default 3,600 |
| Rule cascade depth | 0–4; default 2; global maximum 4 |
| Safe admission attempts per cycle | 1–3; default 3 |
| Reviewed manual replays per delivery | At most 3 |
| Claim lease | 30 seconds |
| Rules visited per collector/evaluator/claim cohort | At most 10 |
| Source receipts or events read per selected rule/pass | At most 20 |
| Worker heartbeat treated as offline after | 45 seconds |

Workspace source-backlog accounting includes the full affected source-cursor fanout before accepting a new event: one source receipt evaluated by two rules consumes two positions, including a newer rule that must reject an older delayed receipt. Remaining finite lifetime capacity is respected in that census. Shared waiting capacity combines schedule `pending`/`claimed` occurrences with event `pending`/`retry_wait`/`claimed` deliveries. Shared inflight capacity combines both origins' `claimed`/`admitted` work. Schedule-local counts and unrelated lifecycle counters stay local.

Collection, evaluation and claims maintain independent persisted selection times. A busy collector therefore does not reset the evaluator's or claimant's place in its rotation. Each admission tick claims at most one delivery per selected rule, up to ten claims overall, while rule/workspace concurrency and remaining allowance remain enforced. Settlement and terminal emission rotate their bounded read cohorts as well.

The canonical worker alternates which coordinator runs first on successive iterations. This lets an event claim a released shared slot even while scheduled work remains queued, and vice versa. The preference is per process and resets on restart; durable identities, claims and quotas remain authoritative. This is bounded admission fairness, not a throughput, wall-clock latency or multi-host service-level guarantee. Native model dispatch retains the existing canonical queue behavior.

Automation ancestry records root event, parent event, rule path and depth. Repeating a rule in the causal path or exceeding the subscriber/global depth limit denies delivery. Rejected over-depth evidence may still be journaled for inspection; it cannot authorize another native effect. Causal checks do not make a parent outcome more certain than its canonical receipts.

Policy constants and accounting are defined in [event_engine.py](../aiceo/event_engine.py), shared schedule accounting in [scheduling_engine.py](../aiceo/scheduling_engine.py), and coordinator order in [worker.py](../aiceo/worker.py).

## 9. API and callback operation

All `/api/automation` routes use the existing authenticated owner session. Mutations and preview require CSRF validation. Lists/counts are owner-scoped; another workspace cannot read a record, and a co-owner cannot inspect the initiating owner's retained data. Creation/preview/control bodies are bounded and reject unknown fields, duplicate JSON keys, nonfinite values and coerced strict control fields.

| Method and path | Contract |
|---|---|
| `GET /api/automation/sources` | Current eligible source inventory and pinned scope. |
| `GET /api/automation/status` | Scoped event/delivery counts, worker liveness and policy limits. |
| `GET /api/automation/rules` | Up to 500 owner rule versions. |
| `POST /api/automation/rules` | Immutable creation; 64 KiB body limit; idempotent request key. |
| `POST /api/automation/preview` | Pure condition evaluation; 32 KiB body limit. |
| `GET /api/automation/rules/{id}` | Definition, source snapshot, limits and recent delivery/receipt history. |
| `POST /api/automation/rules/{id}/{enable,pause,resume,cancel}` | Exact observed revision; 2 KiB body limit. |
| `GET /api/automation/events` | Sequence-keyset page; `before` and `limit` 1–100. |
| `GET /api/automation/events/{id}` | Event envelope, hashes and causal provenance, subject to current visibility. |
| `GET /api/automation/deliveries` | Optional `rule_id`, `state`, UUID `before` cursor and `limit` 1–100. |
| `GET /api/automation/deliveries/{id}` | Review evidence, attempts, eligibility and native links. |
| `POST /api/automation/deliveries/{id}/replay` | Exact same-event review; 2 KiB body limit. |

Delivery pages also return a bounded unresolved-row overview and a separate unresolved count. Use state-filtered paging to inspect complete history; an overview limited to 100 unresolved rows is not the whole journal. A cursor is a page position, not an authorization token. Preview responses contain the normalized condition, `matched` and leaf `checks`; ordering-based ignores may have zero checks in the durable evaluation receipt.

Application events enter through the existing `POST /api/integrations/callbacks/{connector_id}`. Sign the exact raw body with the configured callback secret using the established connector ID, timestamp and event ID envelope. Keep the source event ID stable when retrying. The transport signature's five-minute acceptance window and the event's configured TTL are separate controls.

If an enabled subscription's event backlog would exceed capacity, callback capture returns **429 before committing**. The new legacy callback receipt is rolled back with it. Back off, then retry the same event ID and same raw body with a fresh valid signed timestamp. Reusing an already expired signature will fail authentication even after capacity returns. After successful acknowledgment, a duplicate matching event ID returns its existing receipt and does not republish work; changing the body under that identity is a conflict. Callbacks accepted before any eligible subscription are not retroactively imported.

Do not treat every callback error as retryable. Authentication, schema, scope or changed-payload errors need correction or review. Exact signature bytes, credential binding and retention failure behavior are documented in [SOURCES.md](SOURCES.md) and the [application callback contract](../README.md#signed-callback-contract).

## 10. Inspecting a stalled or denied automation

Use **Events** to establish whether a source was captured, **Deliveries / dead letters** for the exact evaluation/admission outcome, and the linked native execution for model/graph behavior. The following distinctions prevent an operator from replaying already admitted work:

| Observation | Inspect and act |
|---|---|
| Callback acknowledged but no event | Check whether a valid subscription was enabled when it arrived. Enabling later does not backfill it. |
| Callback returned 429 | Wait for event backlog capacity, then retry the same event identity/body with a fresh valid signature. |
| Channel message exists but no event | Check explicit owner import, current source authority and the review-time cursor. Receipt alone is insufficient. |
| Event exists but no delivery yet | Check worker liveness, independent evaluation rotation, finite event limits and shared/per-rule waiting capacity. |
| `ignored` delivery | Inspect the exact condition or older-source ordering result. Ignored work is not a replay candidate. |
| `retry_wait` | Inspect `next_attempt_at`, original expiry and the known pre-admission error. Do not create a second source identity to bypass the delay. |
| Matched `dead_letter` | Review the actual reason. Only a currently eligible exact replay with no native receipt is permitted. |
| Admitted workflow is waiting | Open its existing native approval/checkpoint interface. Approval does not extend event TTL or native deadlines. |
| `uncertain` | Inspect canonical run/usage/reservation evidence and reconciliation controls. Retain the conservative allowance; do not replay. |
| Source or definition changed | Review current authority and create a new immutable version when appropriate. Do not rewrite the stored snapshot or hashes. |

The journal and digest chains support ordinary consistency and corruption detection. They are not signatures against a privileged operator rewriting the entire database. Controls cannot undo requests already received by an external provider.

## 11. Verification scope and remaining qualification

The repository provides focused condition, source, API, origin/quota, lifecycle, causal-chain and integration tests. Run them with the application's configured test interpreter and dependencies:

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q \
  tests/test_milestone31_rules.py \
  tests/test_milestone31_sources.py \
  tests/test_milestone31_api.py \
  tests/test_milestone31_origins.py \
  tests/test_milestone31_lifecycle.py \
  tests/test_milestone31_cascades.py \
  tests/test_milestone31.py
PYTHONPATH=. python tests/milestone31_http_smoke.py --evidence-dir evidence/milestone31/http
node tests/milestone31_ui_checks.mjs
```

The HTTP smoke uses independent local API/worker processes, a controlled model endpoint, actual signed callback requests and persisted restart/approval boundaries. UI logic checks use mocked DOM/API objects in Node. Neither establishes real-browser layout, accessibility or browser-to-server qualification. A worker heartbeat reports recent activity, not source health, provider availability or successful delivery.

This development implementation does not claim live vendor-account webhook/message delivery, real recipient communication, live LLM quality, PostgreSQL multi-host concurrency, Docker isolation, high-volume scale, distributed clock synchronization or production availability. Optional externally provisioned services and experimental earlier capabilities retain their own qualification gates. No new subscription or software payment is mandatory; using an external provider or infrastructure may incur costs.

The cumulative root master and the evidence identify the executed checks, source snapshots, corrected findings and remaining gates. Use those records for acceptance; do not infer aggregate pass counts from this guide, treat an unrun check as passed or equate source export with deployment.
