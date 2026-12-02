# Event Automation owner interface

## What the owner can do

The **Event Automation** navigation entry opens four working views: **Rules**, **Events**, **Deliveries / dead letters**, and **Sources**. They read the authenticated `/api/automation` endpoints. Metrics show the persisted event and delivery counts for the signed-in owner, along with the worker heartbeat. An offline worker is displayed explicitly; waiting does not extend an event's original TTL.

**Rules** lists immutable versions, their source and native target type, observed match/admission/ignored/dead-letter counts, and the lifetime allowance with actual spent and held amounts. A rule detail shows the condition, pinned source snapshot, fixed native template, limits, definition hash, recent deliveries and chained receipts. Paged delivery history is available through the delivery view and rule filter.

**Events** presents an immutable journal with occurrence and receipt times, source receipt identity, the envelope hash, causal root/parent/path/depth, and any rejection reason. External strings are escaped before HTML rendering. Viewing an event performs no admission. If its source authority no longer validates, the interface explains the restricted event body while preserving historical hashes and provenance.

**Deliveries / dead letters** provides state and rule filters, a 50-record keyset page, a return-to-newest action and an older-record action. Filters remain active across pages. The server's unresolved entries remain visible even when they fall outside the current page. Delivery review links to the native agent execution or workflow/approval view when those records exist, and exposes the exact event/rule hashes, attempts, original provenance and native settlement receipt.

**Sources** lists only sources eligible under the current owner's live authority. It shows identity and pinned project/agent/provider/privacy scope without credential material. Source types are authenticated application callbacks, owner-reviewed channel imports, schedule terminal metadata and automation terminal metadata. A source appearing in this inventory is not a permanent grant: source authority and definitions are checked again by the engine.

## Authoring a rule

The form chooses an eligible source and pins its project and agent scope. Channel, schedule and automation sources also pin provider/privacy when the source supplies them. Application callbacks require the owner to choose a configured provider and privacy class for the fixed template.

The owner writes a bounded condition in a JSON editor. A **synthetic preview envelope** is editable, and **Use selected source sample** fills an illustrative envelope for the selected source. **Preview condition** calls the pure evaluator and reports the normalized condition, match result and check count. The preview never writes an event, creates a delivery, reserves budget or starts native work. It tests the predicate against the supplied sample; it is not a promise that a future source receipt or native admission will be eligible.

The condition grammar supports `all`, `any`, `not` and leaf predicates containing `path`, `op` and `value`. Supported operators are `eq`, `ne`, `in`, `exists`, `gt`, `gte`, `lt`, `lte` and `contains`. Paths begin at `event_type`, `source_kind`, `source_id`, `subject` or `data`. Missing/incompatible values do not become matches through negation; `exists` with `false` explicitly tests absence. The form documents predicate bounds. There is no expression interpreter, regex engine or code execution in preview.

A fixed native **agent** template includes the owner-authored objective, configured provider/privacy, bounded steps/deadline/output, total tokens/cost, allowed tool choices, optional pinned skill trial and evidence requirement. A fixed native **workflow** template references a saved definition version and supplies node and total allocations, bounded parallelism and native retry controls. Hidden fields are disabled when switching template type, and tools unsupported by the workflow contract are excluded. Native retry settings and event pre-admission retry settings have distinct form fields.

The **retain application callback payload** checkbox is unchecked by default and available only for application sources. It authorizes bounded callback data in the event journal for predicate matching. Channel message text is not retained in an automation envelope. The target always receives the fixed owner-authored template; event values are not substituted into objectives or instructions.

The owner sets finite TTL, evaluated-event and admitted-delivery limits, concurrency, lifetime cost allowance, pre-admission attempts/backoff, ordering, cascade depth and optional expiration. The form exposes the established native tool grant, privacy, budget and approval boundaries. **Enable future events when saved** is unchecked by default. A disabled definition can be inspected before it is enabled. Enable/resume uses future eligible receipts without historical backfill.

One generated create request key is retained for the lifetime of the form. A failed network request leaves the form and its key intact, so retrying cannot silently create a second rule. Changing an already accepted request under the same key remains a server conflict.

## Controls and exact replay

Enable, pause, resume and cancel send the exact revision observed in the rule detail. A stale revision produces a conflict; the interface does not automatically fetch a newer revision and repeat the mutation. Exhausted/expired rules still expose cancellation so any already admitted work can receive a cancellation request. Cancelling does not undo in-flight effects.

A replay action appears only when the engine returns `replayable: true`. The owner must review the frozen event, frozen rule, hashes and failure evidence in the current delivery dialog. The request then contains the observed delivery revision, exact event hash, exact rule hash and strict Boolean `confirm_same_event: true`.

The engine remains authoritative: only eligible dead letters from known failures before native admission may be retried, within the original event TTL and bounded replay policy. Replay preserves the same delivery/native request identity. Admitted work, uncertain native effects and cancelled/expired work do not acquire replay authority from the interface. A different/closed dialog cannot reuse a previous delivery selection. Conflicts release the pending button guard and are displayed without issuing a second mutation.

## HTTP contract and owner privacy

All endpoints require an authenticated owner session. POST requests also use the existing CSRF dependency. Rule, event and delivery details are scoped by workspace and initiating owner: another workspace receives 404 and a co-owner receives 403. Lists, counts and source inventory filter by the initiating owner, protecting retained callback payloads and private source snapshots.

| Endpoint | Behavior |
|---|---|
| `GET /api/automation/sources` | Eligible owner-scoped source inventory |
| `GET /api/automation/status` | Owner-scoped event/delivery counts and runtime status |
| `GET /api/automation/rules` | Latest at most 500 owner rule versions |
| `POST /api/automation/rules` | Create an immutable rule; idempotent request key; 201 |
| `POST /api/automation/preview` | Pure bounded condition evaluation |
| `GET /api/automation/rules/{id}` | Definition, limits, provenance and recent receipts |
| `POST /api/automation/rules/{id}/{enable,pause,resume,cancel}` | Revision-guarded control |
| `GET /api/automation/events` | Event page, optional sequence cursor and limit 1–100 |
| `GET /api/automation/events/{id}` | Immutable envelope and causal provenance |
| `GET /api/automation/deliveries` | Delivery page, optional rule/state/UUID cursor and limit 1–100 |
| `GET /api/automation/deliveries/{id}` | Exact review evidence and native settlement links |
| `POST /api/automation/deliveries/{id}/replay` | Exact same-event review under engine replay policy |

Request bodies are streamed with limits of 64 KiB for rule creation, 32 KiB for preview and 2 KiB for state controls/replay. Duplicate JSON keys, nonfinite JSON values and unknown schema fields are rejected. Booleans and integer control fields are strict, with explicit finite bounds. Optional expiration must include a time-zone offset. Revision and event sequence cursor values also fit signed 64-bit storage, preventing database integer overflow from authorized input. Replay hashes are exactly 64 lowercase hexadecimal characters, and false/coerced replay confirmation is rejected before record lookup.

The interface suppresses stale responses when owner/workspace changes, when a newer request has superseded them, or when a review dialog has been closed/replaced. Automation caches are cleared on sign-out and scope change. Preview responses are invalidated on typing and form changes. Errors from untrusted sources are rendered as text.

## Verification scope

`tests/milestone31_ui_checks.mjs` executes the actual exported-by-slicing functions from `static/app.js` in Node's VM, with explicit mock DOM/API objects. It tests owner-scoped endpoint wiring, views, escaping, source/template pinning, paging/filter persistence, unresolved records, state controls, CAS conflicts, exact reviewed replay, non-replayable native outcomes, fixed templates, disabled defaults, preview races, request-key reuse and owner/workspace response guards. These checks do not constitute a real-browser layout or accessibility qualification.

The inherited the and the UI logic suites are preserved. the suite initially failed only its hard-coded current-release label assertion after the product label correctly advanced to . That expected label and its result description were updated; all 18 behavioral/wiring checks remain. The first the mock run exposed a test harness omission: its textarea helper did not render help text. The harness was corrected to match the real helper; the product did not need to change for that assertion.

`tests/test_milestone31_api.py` exercises real authenticated ASGI requests and temporary SQLite persistence. It covers strict schemas, request body/JSON bounds, pure preview, CSRF/authentication, immutable native definitions, idempotent create, owner/source scope, revision controls, bounded pagination parameters and replay review schema. Worker execution, live callback transport, durable event evaluation and native model settlement are separate engine/source acceptance responsibilities.

No real browser is available in this validation environment. No external callback, outbound message, model request or production deployment is performed by the Node UI checks. Exact executed test counts/results belong in the cumulative the acceptance report after the integrated suite runs.

### Executed results

| Verification | Result |
|---|---|
| `python -m pytest tests/test_milestone31_api.py -q --tb=short` | **83 passed** in 31.46 seconds; one dependency deprecation warning |
| `node tests/milestone29_ui_checks.mjs` | **9 passed** |
| `node tests/milestone30_ui_checks.mjs` | **18 passed**, all checks retained |
| `node tests/milestone31_ui_checks.mjs` | **31 passed** |
| `node --check static/app.js` | Passed |
| Python compilation of the API and API test module | Passed |

The first integrated API run found one response-contract mismatch: `unresolved` was an integer count where the review interface expected delivery rows. The engine now returns a bounded owner-scoped row list and a separate `unresolved_count`. A fresh-process rerun passed all 83 cases. The UI shows this bounded unresolved overview and retains state-filtered paging for complete history. The Python warning is Starlette's use of AnyIO's deprecated `BlockingPortal` import alias; it is not a failed assertion.
