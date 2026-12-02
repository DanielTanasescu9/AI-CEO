# Proactive Operations

the adds explicitly configured operational monitors, bounded observations, incident records, internal escalation, owner controls and fixed response playbooks. The Operations navigation entry provides the complete review flow. The API is under `/api/operations`.

Monitoring reads canonical local AI-CEO receipts. It does not open arbitrary monitoring URLs, probe external vendors, diagnose a root cause from a missing heartbeat, or create permission to send a message. Corrective work uses the existing event engine, native workflow engine, model worker, grants, approval checkpoints and financial ledgers.

## Configure a monitor

1. Create or select a project. For monitoring alone, a model provider is not required.
2. Open **Operations → Create monitor**.
3. Select a canonical source and metric. Source project identity is pinned when the source already belongs to a project; a worker heartbeat monitor requires an explicit project choice.
4. Set warning and critical thresholds, collection interval, observation freshness and the consecutive breach/recovery counts.
5. Set finite observation, incident, response and escalation limits. Choose an expiry within the next year if the monitor is temporary.
6. Optionally bind a fixed, saved workflow playbook. Review its exact definition, agent, provider, privacy policy, tools and caps.
7. Enable the monitor explicitly, either when saving or later from its detail view.

Monitor definitions are immutable. Creating a new version is the way to change a source, policy or playbook. `enable`, `pause`, `resume` and `cancel` carry the currently reviewed revision; a conflicting or stale revision returns an error instead of silently applying a new decision.

### Supported sources

| Source | Source identifier | Metrics |
|---|---|---|
| Canonical worker service | `runtime` | `heartbeat_age_seconds` |
| Project | Exact project UUID | `failed_count`, `uncertain_count`, `waiting_count`, `held_micro` |
| Schedule | Owned schedule UUID in the selected project | `failed_count`, `uncertain_count`, `waiting_count`, `held_micro` |
| Event automation | Owned event-rule UUID in the selected project | `failed_count`, `uncertain_count`, `waiting_count`, `held_micro` |

Operations-generated event rules are excluded from the operational source picker to avoid recursive operational authority. Schedule and automation sources preserve their pinned definitions and existing source/grant validation. Project observations use canonical ownership provenance; another owner's task data does not become a monitor's evidence.

Warning and critical comparisons are inclusive. A warning threshold of zero therefore matches a metric value of zero; choose thresholds deliberately. Missing, malformed or future heartbeat evidence produces an unknown condition, not healthy status. The configured time window applies to terminal failures. Outstanding waiting work, uncertain work and financial holds remain visible regardless of age.

A source sample inspects at most 200 receipts and includes at most 20 receipt references. An oversized or inconsistent cohort is reported conservatively as unknown. Observation evidence is bounded to 16 KiB and contains metadata and receipt references rather than model prompts, external message bodies or credentials.

### Worker outage boundary

The canonical worker performs periodic collection. If the worker itself is stopped, periodic collection stops too. The API's **Check now** control can collect the same canonical local observation while the API remains available. It still enforces the configured collection interval. Observation freshness remains visible independently of the last reported health value.

Starting a worker again can produce a new healthy heartbeat. This does not establish the reason for the earlier outage, reconstruct every missing observation, or automatically close an incident. An external watchdog is a separate deployment concern; this module does not claim an independent monitoring service.

## Review incidents and escalation

The **Incidents** tab supports monitor and state filters. **Observations** and **Responses** have independent bounded pages. A page contains at most 100 records through the API, and the UI requests 50. Filters remain active when moving between pages.

An incident retains its episode identity while the observed condition persists. Repeated samples link to the incident instead of opening duplicate incidents. The monitor's breach/recovery counts, cooldown, suppression and finite escalation limit govern repeated alerts and escalation. A recovered observation and an owner-closed incident remain separate facts.

From **Evidence and actions**, the initiating owner can:

- **Acknowledge** an incident with an optional bounded note.
- **Assign owner** to an existing owner in the same workspace. Assignment records responsibility; it sends no notification or invitation.
- **Suppress alerts** until an explicit instant, for at most 24 hours. Collection remains active. Suppression blocks new response dispatch while it applies.
- **Remove suppression** while preserving the monitor's other limits.
- **Propose fixed playbook** from the exact current observation when a playbook is configured and the condition remains eligible.
- **Review closure** with a fresh healthy observation and a resolution note.

Escalation is represented by internal incident records and timeline receipts. No email, chat, SMS, webhook or other external notification route is introduced. Existing fixed channel notifications retain their own independent recipient, template, standing-authority and current-grant requirements.

The evidence panel displays observation time, original valid-until time, source metric, bounded value, reason, SHA-256 and canonical evidence. Unavailable source authority or invalid evidence is shown as unavailable. An unknown financial amount is displayed as unavailable, not zero. Timelines display the verified segment status and are bounded to 100 entries per detail view.

## Fixed response playbooks

A response playbook is a frozen native workflow Start template without an execution `idempotency_key`. Each runnable agent must follow an unconditional approval root. A workflow that can bypass approval is rejected. Agent objectives live in the saved workflow definition; incident text is never substituted into those objectives.

A minimal saved graph can contain an unconditional review node followed by a bounded diagnostic agent:

```json
{
  "name": "Review operational condition",
  "version": 1,
  "graph": {
    "nodes": [
      {
        "id": "review",
        "kind": "approval",
        "depends_on": [],
        "prompt": "Review the fixed operational draft workflow and its current evidence.",
        "expires_seconds": 300
      },
      {
        "id": "diagnostic",
        "kind": "agent",
        "depends_on": ["review"],
        "objective": "Produce a bounded operational draft using the configured project context. State uncertainty and the evidence needed for verification."
      }
    ]
  }
}
```

Create that definition through **Workflow graphs** or `POST /api/graphs/definitions`. The Operations form lists saved definition, agent and provider IDs so the owner can configure the exact native template. Tools require current grants, and model/privacy policy remains authoritative. A playbook without tools may generate a diagnostic draft; a draft is not evidence that a condition was fixed.

A manual proposal binds the incident revision, observation UUID, observation hash and a stable request key. Optional automatic proposals must be explicitly configured in the monitor. Both paths create a bounded response through the existing event worker. Neither path approves the workflow. Open the response record, select **Review native workflow and approvals**, and use the normal native workflow decision controls.

Response stages distinguish the proposal, queued event delivery, admitted native workflow, native outcome and uncertain effect. Expiry is bounded by both the response TTL and the original observation freshness. A later sample does not renew the original response authorization. Current source authority, incident eligibility, suppression, frozen template and grants are rechecked before admission and actual dispatch.

There is no direct response-replay control. Failed or uncertain effects require inspection. An uncertain native call retains the canonical reservation until supported reconciliation. The event engine preserves original activation, idempotency, queue and allowance limits; Operations creates no alternate billing ledger or model dispatcher.

## Close an incident with evidence

Collect a current healthy observation and satisfy the configured recovery count. Inspect response records, native results and any uncertain effects. Closure requires the exact latest observation UUID/hash plus an owner resolution note. Active responses and uncertain or unresolved financial effects cannot be treated as a confirmed recovery.

Successful native completion alone does not close an incident. A completed diagnostic draft, a failed probe or a missing heartbeat cannot establish a root cause. The owner note should explain the linked evidence and remaining uncertainty.

## API reference

Every route requires a current owner identity. Mutations require the existing session CSRF token. JSON bodies reject extra fields, duplicate keys, nonfinite numbers and invalid types. Operations records and cursor lookups are scoped to the initiating owner and workspace.

| Method and path | Purpose / body |
|---|---|
| `GET /status` | State counts and implemented monitoring boundaries |
| `GET /sources` | Canonical source/metric catalog; no credentials or message text |
| `GET /members` | Existing workspace owners for explicit internal assignment |
| `GET /monitors` | At most 500 owner-scoped monitor views |
| `POST /monitors` | Create an immutable monitor version with a stable `idempotency_key` |
| `GET /monitors/{id}` | Policy, source, latest health, fixed playbook and timeline |
| `POST /monitors/{id}/enable`, `/pause`, `/resume`, `/cancel` | `{ "revision": 0 }` using the actual reviewed revision |
| `POST /monitors/{id}/observe` | Same revision body; collects canonical state, accepts no supplied observation |
| `GET /observations` | Optional `monitor_id`, `before`, `limit` |
| `GET /observations/{id}` | Exact observation, integrity, freshness and authorized evidence |
| `GET /incidents` | Optional `monitor_id`, `state`, `before`, `limit` |
| `GET /incidents/{id}` | Incident evidence, owner controls, bounded timeline and responses |
| `POST /incidents/{id}/ack` | `revision`, optional `note` |
| `POST /incidents/{id}/assign` | `revision`, exact existing owner `user_id` |
| `POST /incidents/{id}/suppress` | `revision`, timezone-aware `until`, optional `note` |
| `POST /incidents/{id}/unsuppress` | `revision` |
| `POST /incidents/{id}/close` | `revision`, `observation_id`, `observation_hash`, `resolution_note` |
| `POST /incidents/{id}/responses` | `revision`, `idempotency_key`, `observation_id`, `observation_hash` |
| `GET /responses` | Optional `monitor_id`, `incident_id`, `before`, `limit` |
| `GET /responses/{id}` | Bound proposal, event/native links, outcome and approval metadata |

All paths in this table are relative to `/api/operations`. Monitor creation bodies are limited to 64 KiB; control bodies are limited to 2 or 4 KiB according to their schema. Minimum collection interval is 15 seconds. Observation/incident/response limits are finite and immutable for the monitor version. `GET /status` exposes additional worker-cohort, queue and receipt bounds from the installed implementation.

## Validation boundary

`tests/test_milestone32_api.py` exercises real FastAPI/SQLite routes, strict JSON and schema boundaries, owner/tenant isolation, revision controls, CSRF, observation creation, incident review, bounded pagination, recovery closure and invalid evidence masking. `tests/milestone32_ui_checks.mjs` executes UI logic against a mocked DOM/API, including fixed proposal hashes, stable request keys, stale responses, owner/workspace changes, escaping, form errors and canonical workflow links.

Node UI checks do not qualify a real browser. No live external vendor probe, email/chat delivery, PostgreSQL deployment, multihost concurrency or production-scale throughput claim follows from these tests. The master handover and release evidence contain the actual executed counts and environment limitations.
