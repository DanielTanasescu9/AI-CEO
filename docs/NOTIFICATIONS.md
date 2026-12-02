# Conversation status notifications

Notification routes deliver a fixed status summary from the existing conversation
to one explicitly configured communication channel. They use the canonical
conversation, run state, owner identity, worker and channel transport receipts.
They do not create another model executor, scheduler or billing ledger.

## Owner setup

Open an active **PUBLIC** conversation, select **Communication Gateway**, inspect
an enabled, privately configured channel, and select **Configure notification
route**. Review the exact account, contact and group/chat destination. Choose the
statuses to report: `completed`, `failed`, `uncertain` or `cancelled`.

- **Review mode** is the default. The worker prepares a local durable draft; the
  owner must inspect its exact text/destination and approve sending within fifteen
  minutes.
- **Automatic mode** requires a separate unchecked consent box. It authorizes
  the worker to send only the fixed template below, within the exact route's
  source, recipient, expiry, lifetime and hourly limits. It never forwards a
  model-generated answer or arbitrary text automatically.

```text
AI-CEO notification: conversation turn {sequence} {status}. Review the result in AI-CEO.
```

Only a bounded integer turn number and one of the selected canonical statuses
replace the placeholders. No user prompt, model reply, title, error detail,
personal name, credential or arbitrary URL is a template input. A `completed`
notice reports the canonical run's terminal state; it is not an independent claim
that the answer is correct. A status such as `uncertain` remains uncertain.

The owner must authorize disclosure of these status fields and verify recipient
consent. A group-channel destination includes its members, not only the contact
whose identity is accepted for inbound messages. External provider fees can apply;
they are not charged to or estimated by the model inference ledger.

## Limits and lifecycle

Each route allows 1–100 notices for its entire lifetime, 1–10 admitted sends per
rolling hour, and 1–43,200 minutes of validity, additionally bounded by the channel
and conversation's expiry. A channel allows at most 20 route records. Existing
limits of 20 channels per conversation, 1,000 receipts per channel and 10 admitted
sends per channel per rolling hour also apply. Creating several routes does not
bypass the shared channel send limit. Cancelled, expired and uncertain notice
receipts still consume the route's creation limit; it is not recycled on resume.

New routes begin after the conversation's current turn sequence. They do not
forward historical completions or an already-existing in-progress turn. Each
future turn yields at most one notice per route, using the selected terminal
status observed when it is first collected. A later reconciliation does not
re-send a second notice for that same turn. The unique channel request key binds
route and turn identity, even after a restart or concurrent worker attempt.

Disabling a route cancels its pending receipts. Re-enabling requires current
public/recipient consent and, in automatic mode, renewed standing permission. It
captures current authority and skips earlier turns; its original expiry and
lifetime count remain in force. Changed credentials, channel generation, source
scope or privacy invalidate the previous grant. Expired routes require a new
explicit route. Contact opt-out remains terminal under channel consent policy.

Automatic fixed notices may wait for an hourly slot until the route/channel
expires. Review drafts retain the fifteen-minute deadline. At dispatch, both
modes revalidate the source turn, canonical run status, public classification,
owner membership, project/agent/provider scope, channel consent, exact recipient,
credential binding, route generation/configuration and limits. Deleted/redacted
or changed source data cannot be released under a stale notice. Expired or
cancelled receipts are never silently regenerated.

**Collect available notifications** performs local preparation only. It does not
send, even for an automatic route. The existing `python -m aiceo.worker` loop
performs delivery. The developer launcher already starts that worker. With the
worker offline, terminal run records and existing pending receipts persist;
bounded collection resumes when it returns, subject to current expiry and scope.
There is no cron schedule or event-rule language in this module.

## Delivery and uncertainty

The worker checks at most ten routes per pass in oldest-checked order, prepares
at most ten notices per route, and admits at most one external request per pass.
It runs this bounded transport maintenance before and after canonical model work.
An admission is committed before network I/O. Concurrent workers share the same
conversation/workspace/channel locks and unique receipt keys.

A crash before admission leaves a pending receipt. A crash after admission
leaves `started`, or `uncertain` after an ambiguous transport result; neither is
automatically replayed. One unresolved external operation blocks further sends
on that channel. The owner sees it on every receipt-history page, inspects actual
provider evidence and may close the unknown operation without a retry. After
120 seconds, a stranded `started` operation can also be reconciled. Already
admitted messages cannot be recalled by disabling a route.

An accepted provider/relay acknowledgement is recorded as **accepted**, not
independently delivered or read. Authenticated delivery reports retain their
provider/relay provenance. The full receipt history uses stable keyset pagination;
new receipts do not displace an unresolved operation from the reconciliation UI.

Route status and last-check time are visible. Invalid authority, exhausted receipt
capacity, the hourly limit and unresolved earlier sends produce visible status.
These records support inspection; they are not a continuous monitoring service.

## API and persistence

All owner endpoints require the existing session authentication, owner scope and
CSRF protections. No callback can create or enable a notification route.

| Endpoint | Purpose |
|---|---|
| `GET /api/channels/{cid}/notification-routes` | Inspect definitions, exact configuration hashes, counts and status |
| `POST /api/channels/{cid}/notification-routes` | Create a bounded route with explicit public/recipient/automatic confirmations |
| `POST /api/channels/{cid}/notification-routes/{rid}/state` | Generation-checked disable or reviewed re-enable |
| `POST /api/channels/{cid}/notifications/collect` | Prepare local notices; response always reports `dispatched: 0` |
| Existing `/{cid}/drafts/{mid}/send` | Exact owner send, with notification-source/grant checks when applicable |

Create body:

```json
{
  "mode": "review",
  "statuses": ["completed", "uncertain"],
  "max_notifications": 10,
  "max_per_hour": 3,
  "minutes": 1440,
  "confirm_public": true,
  "confirm_recipient": true,
  "confirm_automatic": false
}
```

Choose `automatic` and explicitly set `confirm_automatic: true` only after the
owner has reviewed that authority. The exact definition includes an immutable
hash of its source/credential snapshot and fixed template. It cannot accept
arbitrary templates, recipients, run IDs or model text from the request.

Schema revision `0029` adds `channel_notification_routes` with the existing
channel foreign key, exact configuration/hash, lifecycle and fair-consumer status.
The existing `channel_messages` table stores notification drafts and delivery
receipts, including source-turn foreign keys and the unique route/turn request
key. This remains a fresh-install greenfield schema mechanism. Historical schema
revisions and earlier release evidence are retained.

## Validation scope

`python -m pytest -q tests/test_milestone29_notifications.py` exercises real canonical
model admission/settlement, actual local HTTP relay transport, exact review and
standing grants, public-only routing, invalid scope/CSRF, source revocation,
rate/lifetime limits, durable pending queues, concurrency, process-death admission,
restart deduplication and no replay after ambiguous outcomes. The application
HTTP smoke verifies the integrated native-input-to-notification path separately.
Controlled inference/relay endpoints do not qualify live vendor or model behavior.

The master handover records exact results and unexecuted target gates. PostgreSQL
locking and public service operation still need their own target-environment
evidence. No production readiness, independent answer verification or comprehensive
data-loss-prevention claim follows from these tests.
