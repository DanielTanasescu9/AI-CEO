# verified event sources and callback operation

Event rules subscribe to existing authenticated receipts and admit a fixed, owner-authorized agent or workflow template through the canonical worker. A source event does not create an owner identity, grant tools, approve a workflow, change a provider or send an external message.

## Source boundaries

| Source kind | Subscription identifies | Event is eligible after | Retained event data |
| --- | --- | --- | --- |
| `application` | Application connector ID | The existing the callback endpoint verifies the raw-body HMAC, schema, timestamp, current connector credentials and scoped tool grant | Event ID, raw-body SHA-256 and original signed timestamp; optionally bounded parsed JSON in `data.payload` |
| `channel` | Message channel ID | The conversation owner explicitly imports the exact incoming message quotation into an active conversation turn | Message/turn IDs, channel kind, identity assurance, authentication method when present and payload hash |
| `schedule` | Schedule ID | An occurrence reaches a terminal state with its durable settlement evidence | Occurrence ID, state, native execution/graph ID, spent amount and held amount |
| `automation` | Parent event rule ID | The parent delivery has eligible terminal evidence | Bounded terminal metadata and causal ancestry; the engine enforces depth and cycle limits |

Application source authority pins the connector contract hash, generation and operator binding fingerprint. That fingerprint includes credential rotation proofs without storing credentials. The current connector must remain enabled and unexpired, its initiating owner must remain an owner, its agent must remain enabled, and its exact application tool grant must remain enabled.

Channel sources reuse the  `source_for_turn` check. The quotation, linked native run, active turn, source expiry, channel generation, private binding, contact consent and any provider-native ingress fingerprint must remain valid. Redaction, context revocation, session closure/deletion, opt-out or credential rotation prevents a pending event from authorizing new work. Both operator-relay-attested and provider-authenticated sources retain their distinct assurance labels. Native Telegram, Slack, WhatsApp and Discord checks remain authoritative.

A channel cursor uses the owner's review time. Receiving a message does not emit an automation event; reviewing an older message later remains discoverable. Channel text, account/contact names and model output are not copied into the event journal.

Schedule sources pin their immutable definition, provider and privacy scope. A completed or cancelled schedule may still supply terminal metadata, but current initiating-owner, model and tool-grant checks remain required. Non-uncertain native-backed terminal metadata must agree with the native settlement state, timestamp and accounting receipts. An uncertain observation remains uncertain and does not authorize replay of the previous execution.

The target template must share the source's workspace, initiating owner, project and agent. Channel and schedule sources also pin the provider and privacy class. Application connectors have no model provider; their event rule selects one explicitly through the normal native template controls.

## Callback admission, duplicates and backpressure

the adds a narrow hook inside the existing endpoint:

```text
POST /api/integrations/callbacks/{connector_id}
```

The existing callback authentication contract remains:

```text
x-aiceo-timestamp: original Unix timestamp
x-aiceo-event-id: stable source event identity
x-aiceo-signature: lowercase SHA-256 HMAC
```

The signed bytes are the connector ID, timestamp and event ID separated by newlines, followed by the exact raw request body. Signature acceptance, the five-minute transport window, schema checks and current-credential checks occur before the new event hook. An already accepted matching event ID returns the existing duplicate response; a changed body under that identity remains a conflict. Duplicate callbacks never create another event or native execution.

An enabled, valid subscription must already exist when a new application callback is accepted. With no subscriber, the existing callback receipt is preserved without storing a the event or the parsed body. Creating a rule later does not import old acknowledged callbacks. The synthetic condition-preview endpoint also does not ingest events or admit executions.

The engine bounds unevaluated event receipts per rule and workspace, and separately bounds waiting deliveries and native concurrency. If an opted-in callback would exceed its event queue bound, the endpoint returns HTTP 429 before its transaction commits. Its newly flushed the callback receipt is rolled back as well. The sender can retry the same event ID with an appropriate backoff and a fresh valid timestamp/signature; that retry can still be accepted as new work once capacity is available. A connector without an eligible subscription retains the original callback path.

After acceptance, the event's configured TTL governs eligibility. Revalidation checks the original receipt and current authority without applying the original five-minute signature window a second time.

## Explicit payload retention

`store_payload` defaults to `false` and is available only for application subscriptions. When enabled, callback JSON is retained under `data.payload` so a rule can compare values. Native prompts, objectives, tools, identity and grants still come exclusively from the fixed template and current native authority checks. Event fields are not interpolated into that template.

For example, this condition compares a retained callback value:

```json
{
  "all": [
    {"path": ["event_type"], "op": "eq", "value": "application.callback"},
    {"path": ["data", "payload", "event"], "op": "eq", "value": "ready"}
  ]
}
```

The condition evaluator accepts bounded declarative JSON, not executable expressions. A callback value that resembles an instruction, URL, owner ID or grant remains ordinary untrusted data.

Event JSON has its own limits in addition to the existing 12,000-byte callback body limit: at most 16,384 encoded bytes, depth eight, 1,024 JSON nodes, 64 members/items per collection and 8,192 bytes per string. These event bounds may reject JSON that the connector's schema otherwise accepts. Retention also rejects exact reflection of a current connector credential.

Such a retention rejection does not discard an otherwise valid legacy callback acknowledgment. The engine retains a bounded `rejected` event containing only metadata and hashes, with a fixed reason that does not echo the body. Subscribed evaluations become dead letters without native admission. No rejected payload or credential value is persisted in the event envelope or diagnostic reason.

## Evidence and execution identity

Source snapshots, exact receipt metadata, raw-body hashes and any retained normalized-payload hash are covered by the event's immutable digest. The rule/event delivery records bind that event digest to the rule's immutable definition. Before admission and native dispatch, the engine rechecks these bindings and current source authority.

Each delivery pins the original subscription activation time in its immutable binding. A shared event published late for an older subscriber does not authorize a newer channel, schedule or automation subscription to consume an earlier source receipt. This activation evidence remains stable when an owner pauses and resumes future admissions, so already-admitted work retains its original authorization boundary.

Each delivery has one permanent native request key:

```text
event:{delivery_id}
```

The event admission receipt and native execution are committed atomically. Restarts, duplicate source callbacks and repeated evaluation do not create a new identity for the same delivery. Canonical native reservations, usage and settlement remain the billing authority. Event allowance counters are conservative limits over those receipts and do not charge a second ledger.

Native workflow approval nodes remain approval boundaries. A matched event can create an interrupted workflow awaiting owner review; it cannot approve that workflow. The pending approval and delivery survive API and worker restarts.

## Terminal chains and durable emission

An automation subscription identifies the parent rule. Each emitted terminal event binds the parent delivery, its exact event/rule hashes and canonical native settlement. It also retains the root event ID, immediate parent event ID, depth and ordered rule ancestry. Current source authority is checked recursively: revoking the root application's grant can stop a descendant even after the descendant's native job was admitted but before provider dispatch.

Every descendant still uses its own fixed template and native execution identity. A subscription whose maximum depth is zero accepts root events only; a maximum of one permits a first descendant event. The global maximum depth is four; the next event is retained as a dead letter instead of admitting another native job. Repeated rules in the ancestry are rejected. Pausing or cancelling future admissions for a completed parent does not erase its valid native completion evidence or revive that parent execution.

An uncertain native outcome may produce explicitly uncertain metadata for a separate, fixed diagnostic rule. That diagnostic has its own delivery and native identity. The original uncertain execution and reservation remain subject to canonical reconciliation and are never automatically replayed.

Terminal emission has a durable `emit_pending` marker. If the downstream event queue is full, the completed native delivery remains completed and its emission marker stays pending. When evaluation frees event capacity, emission retries only the metadata publication. It does not execute the parent again. A successful publication records the emitted event ID and clears the marker, making later emission attempts idempotent. Subscribers must have been enabled before the source terminal timestamp; creating a subscription later does not create authority to backfill old completions.

Collection, evaluation and admission rotate their own bounded cohorts. Advancing one stage does not move another stage's fairness cursor, including when repeated ticks use the same clock instant.

## Reproducible checks

From the application root, use the installed application interpreter:

```bash
python -m pytest -q tests/test_milestone31_sources.py tests/test_milestone31.py tests/test_milestone31_cascades.py
PYTHONPATH=. python tests/milestone31_http_smoke.py --evidence-dir evidence/milestone31/http
```

The source tests exercise existing callback cryptography and reviewed channel imports, including native ingress rotation and settlement tampering. The integration and cascade tests use the actual API, event engine and native worker, with controlled model completions. They check exact ancestry, depth limits, recursive source revocation, fixed diagnostics, durable emission under real queue pressure and collection/evaluation across multiple bounded cohorts. The HTTP smoke starts independent Uvicorn and canonical worker processes against a fresh database, uses actual signed callback requests and a controlled loopback model server, and checks persistence and approval behavior across restarts. All test accounts and credentials are synthetic. These checks do not claim live external-provider, real-recipient, browser, PostgreSQL or Docker validation.
