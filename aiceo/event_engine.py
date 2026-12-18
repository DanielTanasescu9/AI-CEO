"""Durable event automation over authenticated receipts and the native worker.

Rules never turn source data into prompts, identity, grants or approvals. Every
native admission is atomic with one delivery and uses its permanent event: key.
These counters are conservative allowances over canonical billing receipts, not
a second money ledger. No helper below sends an external request or commits a
caller's transaction. Workspace locks use the scheduler's existing lock order.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, or_, select, func
from sqlalchemy.exc import IntegrityError

from . import event_rules as conditions
from . import event_sources as sources
from . import scheduling_admission as admission
from .gateway import PreflightError
from .models import (EventRule, EventRecord, EventDelivery, EventReceipt, Schedule,
                     ScheduleOccurrence, ApplicationConnector, MessageChannel,
                     ConversationSession, AgentExecution, GraphExecution,
                     GraphAgentLink, Membership, SchedulerWorker, now)
from .scheduling_engine import utc, iso, _lock_workspace
from .services import audit, within
from .workflows import canonical_hash

POLICY = {'max_rules_per_workspace': 500, 'max_enabled_per_workspace': 64,
          'max_pending_events_per_rule': 32, 'max_pending_events_per_workspace': 256,
          'max_pending_per_workspace': 128, 'max_pending_per_rule': 32,
          'max_inflight_per_workspace': 8, 'tick_batch': 10, 'evaluation_batch': 20,
          'claim_lease_seconds': 30, 'max_manual_replays': 3, 'max_cascade_depth': 4,
          'worker_offline_seconds': 45}
WAITING = ('pending', 'retry_wait', 'claimed')
LIVE = (*WAITING, 'admitted')
TERMINAL = ('ignored', 'completed', 'failed', 'cancelled', 'dead_letter', 'uncertain')
DELIVERY_STATES = (*LIVE, *TERMINAL)
EMIT_STATES = ('completed', 'failed', 'cancelled', 'uncertain')


def _reason(exc):
    return (str(exc.detail) if isinstance(exc, HTTPException) else str(exc))[:300]


def _owner(db, workspace_id, actor_id):
    from .company_authority import owner
    owner(db,workspace_id,actor_id)
    if not db.scalar(select(Membership.id).where(Membership.workspace_id == workspace_id,
            Membership.user_id == actor_id, Membership.role == 'owner')):
        raise PreflightError('Event automation initiating owner authority revoked')


def _definition(r):
    return {k: getattr(r, k) for k in ('id', 'workspace_id', 'actor_id', 'project_id',
        'agent_id', 'provider_id', 'name', 'version', 'source_kind', 'source_id',
        'source_snapshot', 'condition', 'target_kind', 'template', 'limits',
        'store_payload', 'ordering')}


def _verify(r):
    try:
        if canonical_hash(_definition(r)) != r.definition_hash:
            raise ValueError()
        if conditions.normalize(r.condition) != r.condition or iso(r.expires_at) != r.limits['expires_at']:
            raise ValueError()
        request = r.template['request']
        if any(getattr(r, k) != request[k] for k in ('project_id', 'agent_id', 'provider_id')):
            raise ValueError()
        if any(r.source_snapshot[k] != getattr(r, k) for k in ('workspace_id', 'actor_id', 'project_id', 'agent_id')):
            raise ValueError()
        if r.source_snapshot['kind'] != r.source_kind or r.source_snapshot['id'] != r.source_id:
            raise ValueError()
        if r.source_snapshot.get('provider_id') not in (None, r.provider_id):
            raise ValueError()
        if r.source_snapshot.get('privacy_class') not in (None, request['privacy_class']):
            raise ValueError()
    except (ValueError, TypeError, KeyError, RecursionError, AttributeError):
        raise PreflightError('Event rule configuration integrity mismatch') from None


def _event_data(e):
    value = {k: getattr(e, k) for k in ('id', 'workspace_id', 'actor_id', 'project_id',
        'agent_id', 'seq', 'source_kind', 'source_id', 'source_receipt_id', 'source_snapshot',
        'source_evidence', 'envelope', 'state', 'reason', 'parent_id', 'root_id', 'depth', 'rule_path')}
    value.update(occurred_at=iso(e.occurred_at), received_at=iso(e.received_at))
    return value


def _verify_event(e):
    try:
        if e is None or canonical_hash(_event_data(e)) != e.envelope_hash:
            raise ValueError()
        if conditions.validate_envelope(e.envelope) != e.envelope:
            raise ValueError()
        if (type(e.depth) is not int or not 0 <= e.depth <= POLICY['max_cascade_depth'] + 1 or
                type(e.rule_path) is not list or len(e.rule_path) != e.depth or
                e.state not in ('accepted', 'rejected') or
                e.envelope['source_kind'] != e.source_kind or e.envelope['source_id'] != e.source_id or
                e.envelope['source_receipt_id'] != e.source_receipt_id or
                e.envelope['occurred_at'] != iso(e.occurred_at)):
            raise ValueError()
        if any(e.source_snapshot[k] != getattr(e, k) for k in ('workspace_id', 'actor_id', 'project_id', 'agent_id')):
            raise ValueError()
        if any(e.envelope['subject'][k] != getattr(e, k) for k in ('actor_id', 'project_id', 'agent_id')):
            raise ValueError()
        if e.source_kind == 'automation':
            if not e.parent_id or not e.depth:
                raise ValueError()
        elif e.parent_id is not None or e.root_id != e.id or e.depth or e.rule_path:
            raise ValueError()
    except (ValueError, TypeError, KeyError, RecursionError, AttributeError):
        raise PreflightError('Event envelope or provenance integrity mismatch') from None


def _delivery_binding(d):
    value = {k: getattr(d, k) for k in ('id', 'workspace_id', 'actor_id', 'rule_id',
                                      'event_id', 'rule_hash', 'event_hash')}
    value.update(authorized_at=iso(d.authorized_at), expires_at=iso(d.expires_at), created_at=iso(d.created_at))
    return canonical_hash(value)


def _verify_delivery(r, d, e):
    _verify(r)
    _verify_event(e)
    if (d.rule_id != r.id or d.event_id != e.id or d.rule_hash != r.definition_hash or
            d.event_hash != e.envelope_hash or d.workspace_id != r.workspace_id or
            d.actor_id != r.actor_id or e.workspace_id != r.workspace_id or e.actor_id != r.actor_id or
            e.source_kind != r.source_kind or e.source_id != r.source_id or
            e.source_snapshot != r.source_snapshot or
            not isinstance(d.receipt, dict) or d.receipt.get('binding_hash') != _delivery_binding(d)):
        raise PreflightError('Event delivery binding integrity mismatch')
    if d.attempts > 0 and d.allocated_micro != admission.cap_micro(r.target_kind, r.template):
        raise PreflightError('Event delivery allowance differs from its immutable native template')
    if (utc(d.authorized_at) > utc(d.created_at) or utc(e.received_at) < utc(d.authorized_at) or
            e.source_kind != 'application' and utc(e.occurred_at) < utc(d.authorized_at)):
        raise PreflightError('Event source receipt predates the original subscription activation')


def _receipt(db, r, kind, data, at, d=None, e=None):
    r.event_sequence += 1
    payload = {'rule_id': r.id, 'seq': r.event_sequence, 'revision': r.revision,
               'at': iso(at), **data}
    digest = canonical_hash({'kind': kind, 'payload': payload, 'previous': r.event_hash})
    db.add(EventReceipt(rule_id=r.id, event_id=e.id if e else (d.event_id if d else None),
        delivery_id=d.id if d else None, seq=r.event_sequence, kind=kind, payload=payload,
        digest=digest, previous_digest=r.event_hash, created_at=at))
    r.event_hash, r.updated_at = digest, at


def _selected(r, at):
    r.last_selected_at = max(at, utc(r.last_selected_at) + timedelta(microseconds=1))


def _rotate(r, field, at):
    setattr(r, field, max(at, utc(getattr(r, field)) + timedelta(microseconds=1)))


def _max_seq(db, workspace_id):
    return int(db.scalar(select(func.coalesce(func.max(EventRecord.seq), 0)).where(
        EventRecord.workspace_id == workspace_id)))


def _expired(r, at):
    return r.expires_at is not None and utc(r.expires_at) <= at


def _count(db, r, states, *, workspace=False):
    scope = EventDelivery.workspace_id == r.workspace_id if workspace else EventDelivery.rule_id == r.id
    count = int(db.scalar(select(func.count()).select_from(EventDelivery).where(
        scope, EventDelivery.state.in_(states))))
    if workspace:
        # The workspace row is held by every caller that consumes capacity.
        native_states = ('pending', 'claimed') if set(states) == set(WAITING) else (
            ('claimed', 'admitted') if set(states) == {'claimed', 'admitted'} else ())
        if native_states:
            count += int(db.scalar(select(func.count()).select_from(ScheduleOccurrence).where(
                ScheduleOccurrence.workspace_id == r.workspace_id,
                ScheduleOccurrence.state.in_(native_states))))
    return count


def _recount(db, r):
    db.flush()
    spent, held = db.execute(select(func.coalesce(func.sum(EventDelivery.spent_micro), 0),
        func.coalesce(func.sum(EventDelivery.held_micro), 0)).where(EventDelivery.rule_id == r.id)).one()
    r.spent_micro, r.held_micro = int(spent), int(held)
    r.dead_letter_count = _count(db, r, ('dead_letter',))


def _prepare_source(db, workspace_id, actor_id, kind, source_id):
    if kind != 'automation':
        return sources.prepare_source(db, workspace_id, actor_id, kind, source_id)
    parent = within(db, EventRule, source_id, workspace_id)
    if parent.actor_id != actor_id:
        raise HTTPException(403, 'Automation source belongs to another owner')
    _verify(parent)
    admission.validate_template(db, workspace_id, actor_id, parent.target_kind, parent.template)
    return {'kind': kind, 'id': source_id, 'workspace_id': workspace_id, 'actor_id': actor_id,
        'project_id': parent.project_id, 'agent_id': parent.agent_id, 'provider_id': parent.provider_id,
        'privacy_class': parent.template['request']['privacy_class'],
        'authority': {'definition_hash': parent.definition_hash, 'target_kind': parent.target_kind}}


def _validate_source(db, r):
    from .company_authority import owner
    owner(db,r.workspace_id,r.actor_id,r.created_at)
    if _prepare_source(db, r.workspace_id, r.actor_id, r.source_kind, r.source_id) != r.source_snapshot:
        raise PreflightError('Event source authority or scope changed after authorization')
    if r.source_kind == 'operations':
        from .operations_playbooks import validate_rule
        validate_rule(db, r)


def _current_event(db, r, e, at, *, check_ttl=True, chain=0):
    _verify(r)
    _verify_event(e)
    if (e.workspace_id != r.workspace_id or e.actor_id != r.actor_id or
            e.source_kind != r.source_kind or e.source_id != r.source_id or e.source_snapshot != r.source_snapshot):
        raise PreflightError('Event source does not match the authorized subscription')
    if chain > POLICY['max_cascade_depth'] + 1:
        raise PreflightError('Event provenance exceeds bounded causal depth')
    if e.state != 'accepted':
        raise PreflightError(e.reason or 'Event source retention was rejected')
    if check_ttl and (utc(e.occurred_at) + timedelta(seconds=r.limits['event_ttl_seconds']) <= at or
            utc(e.received_at) > at + timedelta(seconds=5) or utc(e.occurred_at) > at + timedelta(seconds=5)):
        raise PreflightError('Event TTL expired or its timestamp is in the future')
    _validate_source(db, r)
    if r.source_kind == 'automation':
        expected, parent_event, parent_rule = _automation_bundle(db, r.source_id, e.source_receipt_id, chain=chain + 1)
        if (expected['envelope'] != e.envelope or expected['evidence'] != e.source_evidence or
                e.parent_id != parent_event.id or e.root_id != parent_event.root_id or
                e.depth != parent_event.depth + 1 or e.rule_path != [*parent_event.rule_path, parent_rule.id]):
            raise PreflightError('Automation event causal provenance changed')
    else:
        sources.revalidate_event(db, r.workspace_id, r.actor_id, r.source_kind, r.source_id,
            e.source_receipt_id, e.envelope, e.source_evidence, e.source_snapshot)
        if r.source_kind == 'operations':
            from .operations_playbooks import validate_rule_event
            validate_rule_event(db, r, e, at)


def _automation_bundle(db, source_id, receipt_id, *, chain=0):
    parent = db.get(EventRule, source_id)
    d = db.get(EventDelivery, receipt_id)
    e = db.get(EventRecord, d.event_id) if d else None
    if parent is None or d is None or e is None:
        raise PreflightError('Automation terminal source is unavailable')
    _verify_delivery(parent, d, e)
    if d.state not in EMIT_STATES or not d.settled_at or not (d.execution_id or d.graph_id):
        raise PreflightError('Automation source has no terminal native delivery')
    _current_event(db, parent, e, now(), check_ttl=False, chain=chain)
    _native_binding(db, parent, d)
    if d.state != 'uncertain':
        result = admission.inspect_execution(db, execution_id=d.execution_id, graph_id=d.graph_id)
        if (not result.get('integrity') or result['state'] != d.state or
                result['spent_micro'] != d.spent_micro or result['held_micro'] != d.held_micro or
                d.receipt.get('settlement', {}).get('at') != iso(d.settled_at)):
            raise PreflightError('Automation source disagrees with canonical native settlement')
    snapshot = _prepare_source(db, parent.workspace_id, parent.actor_id, 'automation', parent.id)
    receipt = {'id': d.id, 'rule_id': parent.id, 'rule_hash': d.rule_hash, 'event_hash': d.event_hash,
        'state': d.state, 'execution_id': d.execution_id, 'graph_id': d.graph_id,
        'settled_at': iso(d.settled_at), 'spent_micro': d.spent_micro, 'held_micro': d.held_micro,
        'settlement_hash': canonical_hash(d.receipt.get('settlement'))}
    envelope = {'event_type': 'automation.terminal', 'source_kind': 'automation', 'source_id': parent.id,
        'source_receipt_id': d.id, 'occurred_at': iso(d.settled_at),
        'subject': {k: snapshot[k] for k in ('project_id', 'agent_id', 'actor_id', 'provider_id')},
        'data': {k: receipt[k] for k in ('state', 'execution_id', 'graph_id', 'spent_micro', 'held_micro')}}
    evidence = {'source_snapshot_hash': canonical_hash(snapshot), 'receipt': receipt,
        'receipt_hash': canonical_hash(receipt), 'payload_hash': None}
    return {'envelope': conditions.validate_envelope(envelope), 'evidence': evidence}, e, parent


def _capacity_enabled(db, workspace_id):
    if db.scalar(select(func.count()).select_from(EventRule).where(EventRule.workspace_id == workspace_id,
            EventRule.state == 'enabled')) >= POLICY['max_enabled_per_workspace']:
        raise PreflightError('Workspace enabled event rule limit reached')


def create_rule(db, workspace_id, actor_id, payload, at=None, *, operations_monitor=None):
    at = utc(at or now())
    from .event_api import New
    schema = New
    if operations_monitor is not None:
        # Internal binding is deliberately absent from the public request schema.
        # Only a configured OperationsMonitor can create its one fixed rule.
        from .models import OperationsMonitor
        from .operations_playbooks import InternalOperationsRule
        if (not isinstance(operations_monitor, OperationsMonitor) or
                db.get(OperationsMonitor, operations_monitor.id) is not operations_monitor or
                operations_monitor.workspace_id != workspace_id or operations_monitor.actor_id != actor_id or
                payload.get('source_kind') != 'operations' or payload.get('source_id') != operations_monitor.id):
            raise PreflightError('Internal operations rule requires its exact owner-scoped monitor')
        schema = InternalOperationsRule
    payload = schema.model_validate(payload).model_dump(mode='json')
    payload['name'] = payload['name'].strip()
    payload['condition'] = conditions.normalize(payload['condition'])
    if payload['store_payload'] and payload['source_kind'] != 'application':
        raise ValueError('Only application callbacks support explicit payload retention')
    _lock_workspace(db, workspace_id)
    _owner(db, workspace_id, actor_id)
    request_hash = canonical_hash(payload)
    old = db.scalar(select(EventRule).where(EventRule.workspace_id == workspace_id,
        EventRule.request_key == payload['idempotency_key']))
    if old is not None:
        if old.actor_id != actor_id or old.request_hash != request_hash:
            raise HTTPException(409, 'Event rule request key already used with different parameters')
        return old
    if db.scalar(select(func.count()).select_from(EventRule).where(
            EventRule.workspace_id == workspace_id)) >= POLICY['max_rules_per_workspace']:
        raise PreflightError('Workspace event rule definition limit reached')
    if payload['enabled']:
        _capacity_enabled(db, workspace_id)
    expiry = utc(payload['expires_at']) if payload['expires_at'] else None
    if expiry is not None and (expiry <= at or expiry > at + timedelta(days=5 * 366)):
        raise ValueError('Event rule expiry must be in the next five years')
    snapshot = _prepare_source(db, workspace_id, actor_id, payload['source_kind'], payload['source_id'])
    frozen = admission.prepare_template(db, workspace_id, actor_id, payload['target_kind'], payload['template'])
    request = frozen['request']
    if (any(snapshot[k] != request[k] for k in ('project_id', 'agent_id')) or
            snapshot['provider_id'] not in (None, request['provider_id']) or
            snapshot['privacy_class'] not in (None, request['privacy_class'])):
        raise PreflightError('Event target must preserve the source project, agent, provider and privacy scope')
    if admission.cap_micro(payload['target_kind'], frozen) > payload['max_lifetime_cost_micro']:
        raise PreflightError('Event rule lifetime allowance cannot cover one configured execution cap')
    limits = {k: payload[k] for k in ('event_ttl_seconds', 'max_events', 'max_deliveries',
        'max_concurrency', 'max_lifetime_cost_micro', 'max_attempts', 'retry_backoff_seconds',
        'max_cascade_depth', 'expires_at')}
    limits['expires_at'] = iso(expiry)
    sequence = _max_seq(db, workspace_id)
    r = EventRule(id=str(uuid4()), workspace_id=workspace_id, actor_id=actor_id,
        project_id=request['project_id'], agent_id=request['agent_id'], provider_id=request['provider_id'],
        name=payload['name'], version=payload['version'], request_key=payload['idempotency_key'],
        request_hash=request_hash, source_kind=payload['source_kind'], source_id=payload['source_id'],
        source_snapshot=snapshot, condition=payload['condition'], target_kind=payload['target_kind'],
        template=frozen, limits=limits, store_payload=payload['store_payload'], ordering=payload['ordering'],
        state='enabled' if payload['enabled'] else 'disabled', revision=0,
        enabled_at=at if payload['enabled'] else None, expires_at=expiry,
        start_sequence=sequence, scan_sequence=sequence, source_cursor_at=at, source_cursor_id='',
        last_collected_at=at, last_evaluated_at=at, last_selected_at=at,
        evaluated_count=0, matched_count=0, ignored_count=0, admitted_count=0,
        dead_letter_count=0, spent_micro=0, held_micro=0, event_sequence=0, created_at=at, updated_at=at)
    r.definition_hash = canonical_hash(_definition(r))
    db.add(r)
    db.flush()
    _receipt(db, r, 'created', {'definition_hash': r.definition_hash, 'state': r.state}, at)
    audit(db, workspace_id, actor_id, 'event_rule.created', {'rule_id': r.id, 'definition_hash': r.definition_hash})
    return r


def _terminal(db, r, d, state, reason, at, *, code=None):
    d.state, d.reason, d.error_code = state, str(reason)[:300], code
    d.revision += 1
    d.lease_until, d.claim_token, d.settled_at = None, None, at
    if state != 'uncertain':
        d.held_micro = 0
    else:
        d.held_micro = max(0, d.allocated_micro - d.spent_micro)
    d.receipt = {**d.receipt, 'terminal': {'at': iso(at), 'state': state, 'reason': d.reason, 'code': code}}
    d.emit_pending = state in EMIT_STATES and bool(d.execution_id or d.graph_id)
    _receipt(db, r, 'delivery_' + state, {'delivery_id': d.id, 'reason': d.reason, 'code': code}, at, d)


def _stop(db, r, state, reason, at):
    r.state, r.last_error = state, str(reason)[:300]
    for d in db.scalars(select(EventDelivery).where(EventDelivery.rule_id == r.id,
            EventDelivery.state.in_(WAITING))).all():
        _terminal(db, r, d, 'cancelled', reason, at, code='rule_stopped')
    _recount(db, r)
    _receipt(db, r, 'rule_' + state, {'reason': r.last_error}, at)


def _finish(db, r, at):
    if r.state != 'enabled':
        return
    if r.admitted_count >= r.limits['max_deliveries']:
        for d in db.scalars(select(EventDelivery).where(EventDelivery.rule_id == r.id,
                EventDelivery.state.in_(WAITING))).all():
            _terminal(db, r, d, 'dead_letter', 'Rule lifetime delivery count reached', at, code='delivery_limit')
    if ((r.evaluated_count >= r.limits['max_events'] or r.admitted_count >= r.limits['max_deliveries'])
            and not _count(db, r, LIVE)):
        r.state = 'exhausted'
        _receipt(db, r, 'rule_exhausted', {'reason': 'Configured event or delivery limit reached'}, at)
    _recount(db, r)


def control_rule(db, workspace_id, actor_id, id, action, revision, at=None):
    at = utc(at or now())
    _lock_workspace(db, workspace_id)
    _owner(db, workspace_id, actor_id)
    r = within(db, EventRule, id, workspace_id)
    db.refresh(r)
    if r.actor_id != actor_id:
        raise HTTPException(403, 'Initiating owner required for event rule control')
    if type(revision) is not int or revision != r.revision:
        raise HTTPException(409, 'Event rule revision changed; refresh before control')
    if action not in ('enable', 'pause', 'resume', 'cancel'):
        raise ValueError('Unknown event rule control')
    if action == 'cancel':
        if r.state == 'cancelled':
            return r
        r.revision += 1
        _stop(db, r, 'cancelled', 'Owner cancelled event rule', at)
        for d in db.scalars(select(EventDelivery).where(EventDelivery.rule_id == r.id,
                EventDelivery.state == 'admitted')).all():
            try:
                _native_binding(db, r, d)
                if not admission.inspect_execution(db, execution_id=d.execution_id, graph_id=d.graph_id)['integrity']:
                    raise PreflightError('Canonical receipts do not authorize cancellation')
                admission.cancel(db, execution_id=d.execution_id, graph_id=d.graph_id)
            except (PreflightError, HTTPException, ValueError, TypeError, KeyError) as exc:
                _terminal(db, r, d, 'uncertain', 'Native cancellation binding failed: ' + _reason(exc), at)
        _recount(db, r)
    elif action == 'pause':
        if r.state != 'enabled':
            raise HTTPException(409, 'Only an enabled event rule can pause')
        r.revision += 1
        _stop(db, r, 'paused', 'Owner paused future event admissions', at)
    else:
        allowed = ('disabled',) if action == 'enable' else ('paused', 'blocked')
        if r.state not in allowed:
            raise HTTPException(409, 'Event rule cannot enable or resume from this state')
        _verify(r)
        _validate_source(db, r)
        admission.validate_template(db, workspace_id, actor_id, r.target_kind, r.template)
        if _expired(r, at) or r.evaluated_count >= r.limits['max_events'] or r.admitted_count >= r.limits['max_deliveries']:
            raise PreflightError('Event rule has no remaining lifetime; create a new bounded version')
        if _count(db, r, ('uncertain',)):
            raise PreflightError('Uncertain native outcome prevents automatic rule resumption')
        _capacity_enabled(db, workspace_id)
        r.revision += 1
        r.state, r.last_error, r.enabled_at = 'enabled', None, at
        r.start_sequence = r.scan_sequence = _max_seq(db, workspace_id)
        r.source_cursor_at, r.source_cursor_id = at, ''
        _receipt(db, r, 'rule_' + action, {'start_sequence': r.start_sequence}, at)
    audit(db, workspace_id, actor_id, 'event_rule.' + action, {'rule_id': r.id, 'revision': r.revision})
    return r


def _unscanned(db, r):
    if r.admitted_count >= r.limits['max_deliveries']:
        return 0
    count = int(db.scalar(select(func.count()).select_from(EventRecord).where(
        EventRecord.workspace_id == r.workspace_id, EventRecord.actor_id == r.actor_id,
        EventRecord.source_kind == r.source_kind, EventRecord.source_id == r.source_id,
        EventRecord.seq > max(r.start_sequence, r.scan_sequence))))
    return min(count, max(0, r.limits['max_events'] - r.evaluated_count))


def _subscribers(db, workspace_id, actor_id, kind, source_id, at):
    rows = db.scalars(select(EventRule).where(EventRule.workspace_id == workspace_id,
        EventRule.actor_id == actor_id, EventRule.source_kind == kind, EventRule.source_id == source_id,
        EventRule.state == 'enabled').order_by(EventRule.id).limit(POLICY['max_enabled_per_workspace'])).all()
    active = []
    for r in rows:
        if _expired(r, at):
            _stop(db, r, 'expired', 'Event rule expiry reached', at)
            continue
        try:
            _verify(r)
            _validate_source(db, r)
        except (PreflightError, HTTPException, ValueError) as exc:
            _stop(db, r, 'blocked', _reason(exc), at)
            continue
        if r.evaluated_count + _unscanned(db, r) < r.limits['max_events'] and r.admitted_count < r.limits['max_deliveries']:
            active.append(r)
    return active


def _capture(db, workspace_id, actor_id, kind, source_id, receipt_id, *, body=None, at=None):
    at = utc(at or now())
    _lock_workspace(db, workspace_id)
    existing = db.scalar(select(EventRecord).where(EventRecord.workspace_id == workspace_id,
        EventRecord.source_kind == kind, EventRecord.source_id == source_id, EventRecord.source_receipt_id == receipt_id))
    if existing is not None:
        _verify_event(existing)
        return existing
    subscribers = _subscribers(db, workspace_id, actor_id, kind, source_id, at)
    if kind == 'automation':
        terminal = db.get(EventDelivery, receipt_id)
        if terminal is None or terminal.settled_at is None:
            raise PreflightError('Automation source has no terminal receipt')
        subscribers = [r for r in subscribers if r.enabled_at and utc(r.enabled_at) <= utc(terminal.settled_at)]
    if not subscribers:
        return None
    # Count only source-matching, unevaluated receipts; unrelated source cursors
    # cannot pin the entire bus. A rejected callback transaction leaves no receipt
    # and can be retried by its sender with the same event ID and a fresh HMAC.
    all_active = db.scalars(select(EventRule).where(EventRule.workspace_id == workspace_id,
        EventRule.state == 'enabled').limit(POLICY['max_enabled_per_workspace'])).all()
    # A shared record also advances the source cursor of a newer subscription
    # that must reject an older polled receipt. Count those bounded evaluations
    # too, even though they can never authorize native work.
    affected = [r for r in all_active if r.actor_id == actor_id and r.source_kind == kind and
        r.source_id == source_id and r.admitted_count < r.limits['max_deliveries'] and
        _unscanned(db, r) < max(0, r.limits['max_events'] - r.evaluated_count)]
    if any(_unscanned(db, r) >= POLICY['max_pending_events_per_rule'] for r in affected):
        raise HTTPException(429, 'Event automation queue is full; retry the same source event later')
    if sum(_unscanned(db, r) for r in all_active) + len(affected) > POLICY['max_pending_events_per_workspace']:
        raise HTTPException(429, 'Workspace event automation queue is full; retry the same source event later')
    snapshot = subscribers[0].source_snapshot
    rejected = None
    parent = parent_rule = None
    if kind == 'automation':
        bundle, parent, parent_rule = _automation_bundle(db, source_id, receipt_id)
        subscribers = [r for r in subscribers if r.enabled_at and utc(r.enabled_at) <= utc(bundle['envelope']['occurred_at'])]
        if not subscribers:
            return None
    else:
        retain = body is not None and any(r.store_payload for r in subscribers)
        try:
            bundle = sources.make_envelope(db, workspace_id, actor_id, kind, source_id,
                receipt_id, body=body if retain else None, snapshot=snapshot)
        except (ValueError, HTTPException) as exc:
            if not retain or isinstance(exc, HTTPException) and exc.status_code not in (413, 422):
                raise
            bundle = sources.make_envelope(db, workspace_id, actor_id, kind, source_id, receipt_id, snapshot=snapshot)
            rejected = 'Retained callback payload exceeded bounds or contained an operator credential'
    id = str(uuid4())
    e = EventRecord(id=id, workspace_id=workspace_id, actor_id=actor_id,
        project_id=snapshot['project_id'], agent_id=snapshot['agent_id'], seq=_max_seq(db, workspace_id) + 1,
        source_kind=kind, source_id=source_id, source_receipt_id=receipt_id,
        source_snapshot=deepcopy(snapshot), source_evidence=bundle['evidence'], envelope=bundle['envelope'],
        occurred_at=utc(bundle['envelope']['occurred_at']), received_at=at,
        state='rejected' if rejected else 'accepted', reason=rejected,
        parent_id=parent.id if parent else None, root_id=parent.root_id if parent else id,
        depth=parent.depth + 1 if parent else 0,
        rule_path=[*parent.rule_path, parent_rule.id] if parent else [])
    e.envelope_hash = canonical_hash(_event_data(e))
    _verify_event(e)
    db.add(e)
    db.flush()
    return e


def capture_callback(db, connector, receipt, body):
    """Called inside the verified callback transaction, after receipt flush."""
    return _capture(db, connector.workspace_id, connector.actor_id, 'application', connector.id,
                    receipt.id, body=body)


def collect_sources(factory, at=None):
    at = utc(at or now())
    with factory() as db:
        candidates = [(r.id, r.workspace_id) for r in db.scalars(select(EventRule).where(
            EventRule.state == 'enabled', EventRule.source_kind.in_(('channel', 'schedule')))
            .order_by(EventRule.last_collected_at, EventRule.id).limit(POLICY['tick_batch'])).all()]
    total = 0
    for rid, ws in candidates:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            r = db.get(EventRule, rid, populate_existing=True)
            if r.state != 'enabled':
                continue
            _rotate(r, 'last_collected_at', at)
            try:
                _verify(r)
                _validate_source(db, r)
                records = sources.source_records(db, r.source_kind, r.source_id,
                    utc(r.source_cursor_at), r.source_cursor_id, limit=POLICY['evaluation_batch'])
                for stamp, receipt_id in records:
                    try:
                        e = _capture(db, ws, r.actor_id, r.source_kind, r.source_id, receipt_id, at=at)
                    except HTTPException as exc:
                        if exc.status_code == 429:
                            break  # Leave the durable source cursor before this receipt.
                        raise
                    if e is not None:
                        total += 1
                    r.source_cursor_at, r.source_cursor_id = stamp, receipt_id
            except (PreflightError, HTTPException, ValueError) as exc:
                _stop(db, r, 'blocked', _reason(exc), at)
    return total


def _new_delivery(db, r, e, at):
    expiry = min(utc(e.occurred_at), utc(e.received_at)) + timedelta(seconds=r.limits['event_ttl_seconds'])
    if r.expires_at:
        expiry = min(expiry, utc(r.expires_at))
    d = EventDelivery(id=str(uuid4()), workspace_id=r.workspace_id, actor_id=r.actor_id,
        rule_id=r.id, event_id=e.id, rule_hash=r.definition_hash, event_hash=e.envelope_hash,
        state='pending', revision=0, rule_revision=r.revision, attempts=0, cycle_attempts=0,
        replay_count=0, next_attempt_at=at, authorized_at=r.enabled_at, expires_at=expiry,
        allocated_micro=0, spent_micro=0,
        held_micro=0, receipt={}, emit_pending=False, created_at=at, last_checked_at=at)
    d.receipt = {'binding_hash': _delivery_binding(d)}
    db.add(d)
    db.flush()
    return d


def evaluate_events(factory, at=None):
    at = utc(at or now())
    with factory() as db:
        candidates = [(r.id, r.workspace_id) for r in db.scalars(select(EventRule).where(
            EventRule.state == 'enabled').order_by(EventRule.last_evaluated_at, EventRule.id)
            .limit(POLICY['tick_batch'])).all()]
    evaluated = 0
    for rid, ws in candidates:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            r = db.get(EventRule, rid, populate_existing=True)
            if r.state != 'enabled':
                continue
            _rotate(r, 'last_evaluated_at', at)
            try:
                _verify(r)
                if _expired(r, at):
                    _stop(db, r, 'expired', 'Event rule expiry reached', at)
                    continue
                events = db.scalars(select(EventRecord).where(EventRecord.workspace_id == ws,
                    EventRecord.actor_id == r.actor_id, EventRecord.source_kind == r.source_kind,
                    EventRecord.source_id == r.source_id, EventRecord.seq > max(r.scan_sequence, r.start_sequence))
                    .order_by(EventRecord.seq).limit(POLICY['evaluation_batch'])).all()
                for e in events:
                    if r.evaluated_count >= r.limits['max_events']:
                        break
                    if (_count(db, r, WAITING) >= POLICY['max_pending_per_rule'] or
                            _count(db, r, WAITING, workspace=True) >= POLICY['max_pending_per_workspace']):
                        break
                    old = db.scalar(select(EventDelivery.id).where(EventDelivery.rule_id == r.id, EventDelivery.event_id == e.id))
                    if old:
                        r.scan_sequence = e.seq
                        continue
                    d = _new_delivery(db, r, e, at)
                    r.scan_sequence, r.evaluated_count = e.seq, r.evaluated_count + 1
                    evaluated += 1
                    try:
                        _verify_delivery(r, d, e)
                        _current_event(db, r, e, at)
                        if e.depth > min(POLICY['max_cascade_depth'], r.limits['max_cascade_depth']) or r.id in e.rule_path:
                            raise PreflightError('Event causal depth or repeated-rule cycle limit reached')
                        if r.enabled_at is None or utc(e.received_at) < utc(r.enabled_at):
                            raise PreflightError('Event predates this explicit subscription activation')
                        if r.ordering == 'reject_older' and r.last_occurred_at and utc(e.occurred_at) < utc(r.last_occurred_at):
                            result = {'matched': False, 'checks': 0, 'reason': 'Out-of-order older source receipt ignored'}
                        else:
                            r.last_occurred_at = max(utc(e.occurred_at), utc(r.last_occurred_at)) if r.last_occurred_at else e.occurred_at
                            envelope = deepcopy(e.envelope)
                            if not r.store_payload:
                                envelope['data'].pop('payload', None)
                            result = conditions.evaluate(r.condition, envelope)
                        d.receipt = {**d.receipt, 'evaluation': {'at': iso(at), **result}}
                        if result['matched']:
                            r.matched_count += 1
                            if r.admitted_count >= r.limits['max_deliveries']:
                                _terminal(db, r, d, 'dead_letter', 'Rule lifetime delivery count reached', at, code='delivery_limit')
                        else:
                            r.ignored_count += 1
                            _terminal(db, r, d, 'ignored', result.get('reason', 'Condition did not match'), at, code='condition_false')
                        _receipt(db, r, 'evaluated', {'delivery_id': d.id, 'event_hash': e.envelope_hash,
                            'matched': result['matched'], 'checks': result['checks']}, at, d, e)
                    except (PreflightError, HTTPException, ValueError) as exc:
                        _terminal(db, r, d, 'dead_letter', _reason(exc), at, code='source_rejected')
                _finish(db, r, at)
            except (PreflightError, HTTPException, ValueError) as exc:
                _stop(db, r, 'blocked', _reason(exc), at)
    return evaluated


def _native_exists(db, d):
    key = 'event:' + d.id
    return bool(d.execution_id or d.graph_id or
        db.scalar(select(AgentExecution.id).where(AgentExecution.workspace_id == d.workspace_id,
            AgentExecution.request_key == key)) or
        db.scalar(select(GraphExecution.id).where(GraphExecution.workspace_id == d.workspace_id,
            GraphExecution.request_key == key)))


def _ready(db, r, d, e, at):
    _verify_delivery(r, d, e)
    if r.state != 'enabled' or _expired(r, at) or utc(d.expires_at) <= at:
        raise PreflightError('Event rule or original delivery TTL no longer permits admission')
    _current_event(db, r, e, at)
    _matched(r, d, e)
    if e.depth > min(POLICY['max_cascade_depth'], r.limits['max_cascade_depth']) or r.id in e.rule_path:
        raise PreflightError('Event causal depth or repeated-rule cycle limit reached')
    if r.admitted_count >= r.limits['max_deliveries']:
        raise PreflightError('Rule lifetime delivery count reached')
    admission.validate_template(db, r.workspace_id, r.actor_id, r.target_kind, r.template)


def _matched(r, d, e):
    envelope = deepcopy(e.envelope)
    if not r.store_payload:
        envelope['data'].pop('payload', None)
    if (d.receipt.get('evaluation', {}).get('matched') is not True or
            not conditions.evaluate(r.condition, envelope)['matched']):
        raise PreflightError('Event delivery lacks a matching immutable condition evaluation')


def claim_next(factory, at=None, excluded=()):
    at = utc(at or now())
    with factory() as db:
        query = select(EventRule).where(EventRule.state == 'enabled', EventRule.id.not_in(excluded),
            EventRule.id.in_(select(EventDelivery.rule_id).where(
                EventDelivery.state.in_(('pending', 'retry_wait')), EventDelivery.next_attempt_at <= at)))
        candidates = [(r.id, r.workspace_id) for r in db.scalars(query.order_by(
            EventRule.last_selected_at, EventRule.id).limit(POLICY['tick_batch'])).all()]
    for rid, ws in candidates:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            r = db.get(EventRule, rid, populate_existing=True)
            if r.state != 'enabled':
                continue
            _selected(r, at)
            if _expired(r, at):
                _stop(db, r, 'expired', 'Event rule expiry reached', at)
                continue
            try:
                _verify(r)
            except PreflightError as exc:
                _stop(db, r, 'blocked', str(exc), at)
                continue
            if (_count(db, r, ('claimed', 'admitted')) >= r.limits['max_concurrency'] or
                    _count(db, r, ('claimed', 'admitted'), workspace=True) >= POLICY['max_inflight_per_workspace']):
                continue
            d = db.scalar(select(EventDelivery).where(EventDelivery.rule_id == rid,
                EventDelivery.state.in_(('pending', 'retry_wait')), EventDelivery.next_attempt_at <= at)
                .order_by(EventDelivery.created_at, EventDelivery.id).limit(1))
            if d is None:
                continue
            e = db.get(EventRecord, d.event_id)
            try:
                _ready(db, r, d, e, at)
                if _native_exists(db, d):
                    d.allocated_micro = admission.cap_micro(r.target_kind, r.template)
                    _terminal(db, r, d, 'uncertain', 'Unexpected native receipt prevents admission replay', at,
                              code='unexpected_native')
                    _stop(db, r, 'blocked', 'Uncertain native outcome; replay is forbidden', at)
                    continue
                cap = admission.cap_micro(r.target_kind, r.template)
                _recount(db, r)
                if r.spent_micro + r.held_micro + cap > r.limits['max_lifetime_cost_micro']:
                    if not _count(db, r, ('claimed', 'admitted')):
                        _terminal(db, r, d, 'dead_letter', 'Rule lifetime cost allowance exhausted', at, code='cost_limit')
                        _stop(db, r, 'exhausted', 'Rule lifetime cost allowance exhausted', at)
                    continue
                if d.cycle_attempts >= r.limits['max_attempts']:
                    _terminal(db, r, d, 'dead_letter', 'Bounded admission attempt limit reached', at, code='attempt_limit')
                    _recount(db, r)
                    continue
                token = str(uuid4())
                d.state, d.claim_token, d.claimed_at = 'claimed', token, at
                d.rule_revision, d.lease_until = r.revision, at + timedelta(seconds=POLICY['claim_lease_seconds'])
                d.attempts, d.cycle_attempts, d.revision = d.attempts + 1, d.cycle_attempts + 1, d.revision + 1
                d.allocated_micro, d.held_micro, d.reason = cap, cap, None
                claim = {'at': iso(at), 'attempt': d.attempts, 'replay_count': d.replay_count,
                    'token_hash': sha256(token.encode()).hexdigest(), 'rule_revision': r.revision}
                d.receipt = {**d.receipt, 'claims': [*d.receipt.get('claims', []), claim]}
                _receipt(db, r, 'claimed', {'delivery_id': d.id, **claim}, at, d)
                _recount(db, r)
                return d.id, token, r.id
            except (PreflightError, HTTPException, ValueError, TypeError, KeyError) as exc:
                _terminal(db, r, d, 'dead_letter', _reason(exc), at, code='preadmission_denied')
                _recount(db, r)
    return None


def _retry_or_dead(db, r, d, reason, at, *, transient):
    d.held_micro, d.lease_until, d.claim_token = 0, None, None
    delay = r.limits['retry_backoff_seconds'] * 2 ** max(0, d.cycle_attempts - 1)
    next_at = at + timedelta(seconds=delay)
    if (transient and d.cycle_attempts < r.limits['max_attempts'] and next_at < utc(d.expires_at)
            and r.state == 'enabled' and r.revision == d.rule_revision and not _expired(r, next_at)):
        d.state, d.reason, d.error_code = 'retry_wait', str(reason)[:300], 'safe_admission_retry'
        d.next_attempt_at, d.revision = next_at, d.revision + 1
        d.receipt = {**d.receipt, 'retry': {'at': iso(at), 'next_attempt_at': iso(next_at), 'reason': d.reason}}
        _receipt(db, r, 'retry_scheduled', {'delivery_id': d.id, 'next_attempt_at': iso(next_at), 'reason': d.reason}, at, d)
    else:
        _terminal(db, r, d, 'dead_letter', reason, at, code='admission_denied')
    _recount(db, r)


def admit_claim(factory, delivery_id, token, at=None):
    at = utc(at or now())
    with factory() as db:
        old = db.get(EventDelivery, delivery_id)
        if old is None:
            return False
        ws = old.workspace_id
    with factory.begin() as db:
        _lock_workspace(db, ws)
        d = db.get(EventDelivery, delivery_id, populate_existing=True)
        if d is None or d.state != 'claimed' or d.claim_token != token or not d.lease_until or utc(d.lease_until) <= at:
            return False
        r = db.get(EventRule, d.rule_id, populate_existing=True)
        e = db.get(EventRecord, d.event_id)
        if r.state != 'enabled' or r.revision != d.rule_revision:
            _terminal(db, r, d, 'cancelled', 'Rule authority changed before native admission', at, code='claim_fenced')
            _recount(db, r)
            return False
        try:
            _ready(db, r, d, e, at)
            if _native_exists(db, d):
                _terminal(db, r, d, 'uncertain', 'Native receipt exists outside atomic event admission', at,
                          code='unexpected_native')
                _stop(db, r, 'blocked', 'Uncertain native outcome; replay is forbidden', at)
                return False
            # Canonical queue writes, budget/quota reservations and this admission
            # receipt share one savepoint and commit. No provider call occurs here.
            with db.begin_nested():
                result = admission.admit(db, ws, r.actor_id, r.target_kind, r.template,
                    'event:' + d.id, at, origin='event')
                d.execution_id, d.graph_id = result['execution_id'], result['graph_id']
                d.state, d.admitted_at, d.lease_until, d.claim_token = 'admitted', at, None, None
                d.revision += 1
                d.receipt = {**d.receipt, 'admission': {'at': iso(at), **result,
                    'native_request_key': 'event:' + d.id, 'allocation_micro': d.allocated_micro}}
                db.flush()
            r.admitted_count += 1
            _receipt(db, r, 'admitted', {'delivery_id': d.id, **result}, at, d)
            _finish(db, r, at)
            return True
        except (HTTPException, PreflightError, ValueError, IntegrityError) as exc:
            reason = 'Native admission integrity conflict' if isinstance(exc, IntegrityError) else _reason(exc)
            _retry_or_dead(db, r, d, reason, at,
                transient=isinstance(exc, HTTPException) and exc.status_code in (429, 503))
            return False


def recover_claims(factory, at=None):
    at = utc(at or now())
    with factory() as db:
        ids = [(d.id, d.workspace_id) for d in db.scalars(select(EventDelivery).where(
            EventDelivery.state == 'claimed', EventDelivery.lease_until <= at)
            .order_by(EventDelivery.lease_until, EventDelivery.id).limit(64)).all()]
    recovered = 0
    for did, ws in ids:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            d = db.get(EventDelivery, did, populate_existing=True)
            if d.state != 'claimed' or not d.lease_until or utc(d.lease_until) > at:
                continue
            r = db.get(EventRule, d.rule_id, populate_existing=True)
            if _native_exists(db, d):
                _terminal(db, r, d, 'uncertain', 'Native receipt exists outside atomic event admission', at,
                          code='unexpected_native')
                _stop(db, r, 'blocked', 'Uncertain native outcome; replay is forbidden', at)
            elif r.state != 'enabled' or r.revision != d.rule_revision:
                _terminal(db, r, d, 'cancelled', 'Rule no longer enables this expired claim', at, code='claim_fenced')
            else:
                try:
                    _ready(db, r, d, db.get(EventRecord, d.event_id), at)
                    _retry_or_dead(db, r, d, 'Recovered expired claim before native admission', at, transient=True)
                except (PreflightError, HTTPException, ValueError, TypeError, KeyError) as exc:
                    _terminal(db, r, d, 'dead_letter', _reason(exc), at, code='claim_expired')
            _recount(db, r)
            recovered += 1
    return recovered


def _native_binding(db, r, d):
    e = db.get(EventRecord, d.event_id)
    _verify_delivery(r, d, e)
    proof = d.receipt.get('admission', {})
    stamp = proof.get('at')
    if not stamp or d.admitted_at is None or iso(d.admitted_at) != stamp:
        raise PreflightError('Event native admission receipt is missing or changed')
    if (proof.get('native_request_key') != 'event:' + d.id or
            proof.get('execution_id') != d.execution_id or proof.get('graph_id') != d.graph_id or
            proof.get('allocation_micro') != d.allocated_micro):
        raise PreflightError('Event native admission receipt differs from its delivery')
    admission.check_native(db, r.workspace_id, r.actor_id, r.target_kind, r.template, 'event:' + d.id,
        execution_id=d.execution_id, graph_id=d.graph_id, admitted_at=utc(stamp))


def settle(factory, at=None):
    at = utc(at or now())
    with factory() as db:
        ids = [(d.id, d.workspace_id) for d in db.scalars(select(EventDelivery).where(
            EventDelivery.state == 'admitted').order_by(EventDelivery.last_checked_at,
                EventDelivery.created_at, EventDelivery.id).limit(128)).all()]
    settled = 0
    for did, ws in ids:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            d = db.get(EventDelivery, did, populate_existing=True)
            if d.state != 'admitted':
                continue
            r = db.get(EventRule, d.rule_id, populate_existing=True)
            d.last_checked_at = max(at, utc(d.last_checked_at) + timedelta(microseconds=1))
            try:
                _native_binding(db, r, d)
                result = admission.inspect_execution(db, execution_id=d.execution_id, graph_id=d.graph_id)
            except (PreflightError, HTTPException, ValueError, TypeError, KeyError) as exc:
                result = {'state': 'uncertain', 'integrity': False, 'reason': _reason(exc),
                    'spent_micro': d.spent_micro, 'held_micro': d.held_micro, 'used_tokens': 0, 'run_receipts': []}
            state = result['state']
            spent = max(d.spent_micro, result['spent_micro'])
            if not result.get('integrity') or spent > d.allocated_micro:
                state = 'uncertain'
                result = {**result, 'integrity': False,
                    'reason': result.get('reason') or 'Canonical receipts exceed the event allocation'}
            d.spent_micro = spent
            d.held_micro = max(0, d.allocated_micro - spent) if state in ('active', 'uncertain') else result['held_micro']
            if state != 'active':
                state = state if state in EMIT_STATES else 'uncertain'
                _terminal(db, r, d, state, result.get('reason') or result.get('native_state') or state, at)
                d.receipt = {**d.receipt, 'settlement': {'at': iso(at), **result}}
                _receipt(db, r, 'settled', {'delivery_id': d.id, 'state': d.state,
                    'canonical_receipt_hash': canonical_hash(result)}, at, d)
                settled += 1
                if state == 'uncertain' and r.state != 'cancelled':
                    _stop(db, r, 'blocked', 'Uncertain native outcome; automatic replay is forbidden', at)
            _recount(db, r)
            _finish(db, r, at)
    return settled


def emit_terminals(factory, at=None):
    """Durable metadata emission retries only enqueueing, never native effects."""
    at = utc(at or now())
    with factory() as db:
        ids = [(d.id, d.workspace_id) for d in db.scalars(select(EventDelivery).where(
            EventDelivery.emit_pending == True).order_by(EventDelivery.last_checked_at,
            EventDelivery.settled_at, EventDelivery.id).limit(64)).all()]
    emitted = 0
    for did, ws in ids:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            d = db.get(EventDelivery, did, populate_existing=True)
            if not d.emit_pending:
                continue
            r = db.get(EventRule, d.rule_id)
            d.last_checked_at = max(at, utc(d.last_checked_at) + timedelta(microseconds=1))
            try:
                e = _capture(db, ws, r.actor_id, 'automation', r.id, did, at=at)
            except HTTPException as exc:
                if exc.status_code == 429:
                    continue  # Keep the durable terminal emission marker.
                d.receipt = {**d.receipt, 'emission': {'state': 'rejected', 'reason': _reason(exc), 'at': iso(at)}}
            except (PreflightError, ValueError, TypeError, KeyError) as exc:
                d.receipt = {**d.receipt, 'emission': {'state': 'rejected', 'reason': _reason(exc), 'at': iso(at)}}
            else:
                d.receipt = {**d.receipt, 'emission': {'state': 'recorded' if e else 'no_subscriber',
                    'event_id': e.id if e else None, 'at': iso(at)}}
                emitted += int(e is not None)
            d.emit_pending, d.emitted_at = False, at
    return emitted


def expire(factory, at=None):
    at = utc(at or now())
    with factory() as db:
        rules = [(r.id, r.workspace_id) for r in db.scalars(select(EventRule).where(
            EventRule.state.in_(('enabled', 'disabled', 'paused', 'blocked')), EventRule.expires_at <= at)
            .order_by(EventRule.expires_at, EventRule.id).limit(256)).all()]
        deliveries = [(d.id, d.workspace_id) for d in db.scalars(select(EventDelivery).where(
            EventDelivery.state.in_(WAITING), EventDelivery.expires_at <= at)
            .order_by(EventDelivery.expires_at, EventDelivery.id).limit(256)).all()]
    for rid, ws in rules:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            r = db.get(EventRule, rid, populate_existing=True)
            if r.state in ('enabled', 'disabled', 'paused', 'blocked') and _expired(r, at):
                _stop(db, r, 'expired', 'Event rule expiry reached', at)
    for did, ws in deliveries:
        with factory.begin() as db:
            _lock_workspace(db, ws)
            d = db.get(EventDelivery, did, populate_existing=True)
            if d.state in WAITING and utc(d.expires_at) <= at:
                r = db.get(EventRule, d.rule_id)
                if _native_exists(db, d):
                    _terminal(db, r, d, 'uncertain', 'Expired waiting delivery has an unexpected native receipt', at)
                    _stop(db, r, 'blocked', 'Uncertain native outcome; replay is forbidden', at)
                else:
                    _terminal(db, r, d, 'dead_letter', 'Original event TTL expired before admission', at, code='event_expired')
                _recount(db, r)
                _finish(db, r, at)
    return len(rules) + len(deliveries)


def replay_delivery(db, workspace_id, actor_id, id, payload, at=None):
    at = utc(at or now())
    from .event_api import Replay
    payload = Replay.model_validate(payload).model_dump(mode='json')
    _lock_workspace(db, workspace_id)
    _owner(db, workspace_id, actor_id)
    d = within(db, EventDelivery, id, workspace_id)
    db.refresh(d)
    if d.actor_id != actor_id:
        raise HTTPException(403, 'Initiating owner required for event delivery replay')
    if (payload['revision'] != d.revision or payload['event_hash'] != d.event_hash or
            payload['rule_hash'] != d.rule_hash):
        raise HTTPException(409, 'Reviewed delivery revision or exact source hashes changed')
    r, e = db.get(EventRule, d.rule_id), db.get(EventRecord, d.event_id)
    if (d.state != 'dead_letter' or d.replay_count >= POLICY['max_manual_replays'] or
            _native_exists(db, d) or d.receipt.get('evaluation', {}).get('matched') is not True):
        raise HTTPException(409, 'Only a matched, known pre-admission dead letter can be replayed')
    _ready(db, r, d, e, at)
    if (_count(db, r, WAITING) >= POLICY['max_pending_per_rule'] or
            _count(db, r, WAITING, workspace=True) >= POLICY['max_pending_per_workspace']):
        raise HTTPException(429, 'Event delivery queue capacity reached')
    envelope = deepcopy(e.envelope)
    if not r.store_payload:
        envelope['data'].pop('payload', None)
    if not conditions.evaluate(r.condition, envelope)['matched']:
        raise PreflightError('The exact retained event no longer satisfies its immutable rule')
    d.replay_count, d.revision, d.cycle_attempts = d.replay_count + 1, d.revision + 1, 0
    d.state, d.rule_revision, d.next_attempt_at = 'pending', r.revision, at
    d.settled_at, d.reason, d.error_code = None, None, None
    review = {'at': iso(at), 'actor_id': actor_id, 'replay_count': d.replay_count,
              'event_hash': d.event_hash, 'rule_hash': d.rule_hash, 'original_expiry': iso(d.expires_at)}
    d.receipt = {**d.receipt, 'replays': [*d.receipt.get('replays', []), review]}
    _receipt(db, r, 'reviewed_replay', {'delivery_id': d.id, **review}, at, d)
    _recount(db, r)
    audit(db, workspace_id, actor_id, 'event_delivery.replayed', {'delivery_id': d.id, **review})
    return d


def tick(factory, at=None, worker_id=None):
    """Bounded queue work performed by the existing canonical worker loop."""
    at = utc(at or now())
    from .scheduling_engine import heartbeat
    heartbeat(factory, worker_id, at)
    result = {'recovered': recover_claims(factory, at), 'settled': settle(factory, at),
              'expired': expire(factory, at), 'emitted': emit_terminals(factory, at)}
    result['collected'] = collect_sources(factory, at)
    result['evaluated'] = evaluate_events(factory, at)
    admitted, visited = 0, set()
    for _ in range(POLICY['tick_batch']):
        claim = claim_next(factory, at, excluded=visited)
        if claim is None:
            break
        did, token, rid = claim
        visited.add(rid)
        admitted += int(admit_claim(factory, did, token, at))
    result['admitted'] = admitted
    return result


def _origin(db, job, *, graph=False):
    column = EventDelivery.graph_id if graph else EventDelivery.execution_id
    d = db.scalar(select(EventDelivery).where(column == job.id))
    if d is None and job.request_key.startswith('event:'):
        d = db.get(EventDelivery, job.request_key[len('event:'):])
    return d


def _guard(db, job, d, *, graph=False):
    r, e = db.get(EventRule, d.rule_id), db.get(EventRecord, d.event_id)
    if r is None:
        raise PreflightError('Event execution origin is unavailable')
    from .workforce import guard_origin as workforce_guard_origin
    workforce_guard_origin(db,r.workspace_id,r.agent_id,r.created_at)
    _verify_delivery(r, d, e)
    at = now()
    if (d.state not in ('claimed', 'admitted') or r.state == 'cancelled' or
            _expired(r, at) or utc(d.expires_at) <= at or
            any(getattr(r, k) != getattr(job, k) for k in ('workspace_id', 'actor_id', 'project_id', 'agent_id', 'provider_id'))):
        raise PreflightError('Event execution authority, expiry or delivery scope changed')
    if d.state == 'claimed':
        if r.state != 'enabled' or r.revision != d.rule_revision or not d.lease_until or utc(d.lease_until) <= at:
            raise PreflightError('Initial event admission lease or generation is no longer valid')
    elif (d.graph_id if graph else d.execution_id) != job.id:
        raise PreflightError('Event native execution linkage mismatch')
    _current_event(db, r, e, at)
    _matched(r, d, e)
    if e.depth > min(POLICY['max_cascade_depth'], r.limits['max_cascade_depth']) or r.id in e.rule_path:
        raise PreflightError('Event causal depth or repeated-rule cycle limit reached')
    admission.validate_template(db, r.workspace_id, r.actor_id, r.target_kind, r.template)
    if d.state == 'admitted':
        _native_binding(db, r, d)
    else:
        admission.check_native(db, r.workspace_id, r.actor_id, r.target_kind, r.template, 'event:' + d.id,
            execution_id=None if graph else job.id, graph_id=job.id if graph else None)


def guard_graph(db, g, require_origin=False):
    d = _origin(db, g, graph=True)
    if d is not None:
        _guard(db, g, d, graph=True)
    elif require_origin and g.request_key.startswith('event:'):
        raise PreflightError('Event workflow delivery receipt is missing')


def guard_agent(db, job, require_origin=False):
    from .workforce import guard_origin
    guard_origin(db,job.workspace_id,job.agent_id,job.created_at)
    link = db.get(GraphAgentLink, job.id)
    if link is None and job.request_key.startswith('graph:'):
        parts = job.request_key.split(':', 2)
        g = db.get(GraphExecution, parts[1]) if len(parts) == 3 else None
        if g is not None and (_origin(db, g, graph=True) is not None or g.request_key.startswith('event:')):
            raise PreflightError('Event workflow child origin link is missing')
    if link is not None:
        g = db.get(GraphExecution, link.graph_id)
        if g is not None:
            guard_graph(db, g, require_origin=require_origin)
            if _origin(db, g, graph=True) is not None or g.request_key.startswith('event:'):
                node = g.plan.get('nodes', {}).get(link.node_id, {})
                if (node.get('kind') != 'agent' or job.config != g.config['child'] or
                        job.objective != node.get('objective') or utc(job.deadline) != utc(g.deadline) or
                        any(getattr(job, k) != getattr(g, k) for k in (
                            'workspace_id', 'actor_id', 'project_id', 'agent_id', 'provider_id'))):
                    raise PreflightError('Event workflow child differs from the authorized fixed template')
        return
    d = _origin(db, job)
    if d is not None:
        _guard(db, job, d)
    elif require_origin and job.request_key.startswith('event:'):
        raise PreflightError('Event agent delivery receipt is missing')


def rule_view(db, r, detail=False, at=None):
    data = {k: getattr(r, k) for k in ('id', 'name', 'version', 'state', 'revision', 'source_kind',
        'source_id', 'source_snapshot', 'condition', 'target_kind', 'template', 'limits', 'store_payload',
        'ordering', 'definition_hash', 'evaluated_count', 'matched_count', 'ignored_count',
        'admitted_count', 'dead_letter_count', 'spent_micro', 'held_micro', 'last_error')}
    data.update(created_at=iso(r.created_at), updated_at=iso(r.updated_at), enabled_at=iso(r.enabled_at),
        accounting='Derived lifetime allowance; canonical billing remains authoritative')
    if detail:
        data['deliveries'] = [delivery_view(db, d, at=at) for d in db.scalars(select(EventDelivery).where(
            EventDelivery.rule_id == r.id).order_by(EventDelivery.created_at.desc(), EventDelivery.id.desc()).limit(100)).all()]
        data['receipts'] = [{'seq': item.seq, 'kind': item.kind, 'payload': item.payload,
            'digest': item.digest, 'previous_digest': item.previous_digest} for item in db.scalars(
            select(EventReceipt).where(EventReceipt.rule_id == r.id).order_by(EventReceipt.seq.desc()).limit(100)).all()]
        data['history_limit'] = 100
    return data


def event_view(db, e):
    envelope = deepcopy(e.envelope)
    visible = True
    try:
        _verify_event(e)
        current = _prepare_source(db, e.workspace_id, e.actor_id, e.source_kind, e.source_id)
        if current != e.source_snapshot:
            raise PreflightError('Source authority changed')
        if e.source_kind != 'automation':
            sources.revalidate_event(db, e.workspace_id, e.actor_id, e.source_kind, e.source_id,
                e.source_receipt_id, e.envelope, e.source_evidence, e.source_snapshot)
    except (PreflightError, HTTPException, ValueError, TypeError, KeyError):
        if not isinstance(envelope, dict):
            envelope = {'source_kind': e.source_kind, 'source_id': e.source_id}
        envelope['data'] = {'restricted': True}
        visible = False
    data = {k: getattr(e, k) for k in ('id', 'seq', 'envelope_hash', 'source_kind', 'source_id',
        'source_receipt_id', 'depth', 'parent_id', 'root_id', 'rule_path', 'state', 'reason')}
    data.update(envelope=envelope, occurred_at=iso(e.occurred_at), received_at=iso(e.received_at),
                source_visible=visible, source_receipt_hash=e.source_evidence.get('receipt_hash')
                    if isinstance(e.source_evidence, dict) else None)
    return data


def _replayable(db, r, d, at):
    if (r.source_kind == 'operations' or d.state != 'dead_letter' or r.state != 'enabled' or utc(d.expires_at) <= at or _expired(r, at)
            or d.replay_count >= POLICY['max_manual_replays'] or _native_exists(db, d)
            or d.receipt.get('evaluation', {}).get('matched') is not True):
        return False
    try:
        _ready(db, r, d, db.get(EventRecord, d.event_id), at)
        return True
    except (PreflightError, HTTPException, ValueError, TypeError, KeyError):
        return False


def delivery_view(db, d, detail=False, at=None):
    at = utc(at or now())
    r = db.get(EventRule, d.rule_id)
    data = {k: getattr(d, k) for k in ('id', 'rule_id', 'event_id', 'state', 'revision', 'attempts',
        'replay_count', 'reason', 'error_code', 'execution_id', 'graph_id', 'event_hash', 'rule_hash',
        'allocated_micro', 'spent_micro', 'held_micro', 'receipt')}
    data.update({k: iso(getattr(d, k)) for k in ('next_attempt_at', 'authorized_at', 'expires_at', 'created_at',
        'claimed_at', 'admitted_at', 'settled_at')})
    data['replayable'] = bool(r and _replayable(db, r, d, at))
    if detail:
        e = db.get(EventRecord, d.event_id)
        event_owned = e is not None and e.workspace_id == d.workspace_id and e.actor_id == d.actor_id
        rule_owned = r is not None and r.workspace_id == d.workspace_id and r.actor_id == d.actor_id
        data['event'] = event_view(db, e) if event_owned else {'id': d.event_id,
            'source_visible': False, 'envelope': {'data': {'restricted': True}}}
        data['rule'] = rule_view(db, r) if rule_owned else {'id': d.rule_id, 'state': 'restricted'}
    return data


def list_events(db, workspace_id, before=None, limit=50, actor_id=None):
    if type(limit) is not int or not 1 <= limit <= 100 or before is not None and (type(before) is not int or before < 1):
        raise ValueError('Invalid event page bounds')
    query = select(EventRecord).where(EventRecord.workspace_id == workspace_id)
    if actor_id is not None:
        query = query.where(EventRecord.actor_id == actor_id)
    if before is not None:
        query = query.where(EventRecord.seq < before)
    rows = db.scalars(query.order_by(EventRecord.seq.desc()).limit(limit + 1)).all()
    return {'events': [event_view(db, e) for e in rows[:limit]],
            'next_before': rows[limit - 1].seq if len(rows) > limit else None}


def list_deliveries(db, workspace_id, rule_id=None, state=None, before=None, limit=50, actor_id=None):
    if type(limit) is not int or not 1 <= limit <= 100 or state is not None and state not in DELIVERY_STATES:
        raise ValueError('Invalid delivery state or page bounds')
    scope = [EventDelivery.workspace_id == workspace_id]
    if actor_id is not None:
        scope.append(EventDelivery.actor_id == actor_id)
    if rule_id is not None:
        scope.append(EventDelivery.rule_id == rule_id)
    query = select(EventDelivery).where(*scope)
    if state is not None:
        query = query.where(EventDelivery.state == state)
    if before is not None:
        cursor = db.scalar(select(EventDelivery).where(*scope, EventDelivery.id == before))
        if cursor is None:
            raise HTTPException(404, 'Delivery page cursor not found')
        query = query.where(or_(EventDelivery.created_at < cursor.created_at,
            and_(EventDelivery.created_at == cursor.created_at, EventDelivery.id < cursor.id)))
    rows = db.scalars(query.order_by(EventDelivery.created_at.desc(), EventDelivery.id.desc()).limit(limit + 1)).all()
    unresolved_query = select(EventDelivery).where(*scope, EventDelivery.state.in_(('dead_letter', 'uncertain')))
    unresolved = db.scalars(unresolved_query.order_by(EventDelivery.created_at.desc(),
        EventDelivery.id.desc()).limit(100)).all()
    unresolved_count = int(db.scalar(select(func.count()).select_from(EventDelivery).where(*scope,
        EventDelivery.state.in_(('dead_letter', 'uncertain')))))
    return {'deliveries': [delivery_view(db, d) for d in rows[:limit]],
            'next_before': rows[limit - 1].id if len(rows) > limit else None,
            'unresolved': [delivery_view(db, d) for d in unresolved], 'unresolved_count': unresolved_count}


def list_sources(db, workspace_id, actor_id):
    candidates = []
    for c in db.scalars(select(ApplicationConnector).where(ApplicationConnector.workspace_id == workspace_id,
            ApplicationConnector.actor_id == actor_id).order_by(ApplicationConnector.id).limit(500)).all():
        candidates.append(('application', c.id, c.contract.get('name', 'Application callback')))
    for c, s in db.execute(select(MessageChannel, ConversationSession).join(
            ConversationSession, MessageChannel.session_id == ConversationSession.id).where(
            ConversationSession.workspace_id == workspace_id, ConversationSession.actor_id == actor_id)
            .order_by(MessageChannel.id).limit(500)).all():
        candidates.append(('channel', c.id, s.title))
    for model, kind in ((Schedule, 'schedule'), (EventRule, 'automation')):
        for row in db.scalars(select(model).where(model.workspace_id == workspace_id,
                model.actor_id == actor_id).order_by(model.id).limit(500)).all():
            candidates.append((kind, row.id, row.name))
    result = []
    for kind, source_id, name in candidates:
        try:
            snapshot = _prepare_source(db, workspace_id, actor_id, kind, source_id)
        except (PreflightError, HTTPException, ValueError, TypeError, KeyError):
            continue
        result.append({'kind': kind, 'id': source_id, 'name': str(name)[:120],
            **{k: snapshot[k] for k in ('project_id', 'agent_id', 'provider_id', 'privacy_class')}})
    return result


def status(db, workspace_id, at=None, actor_id=None):
    at = utc(at or now())
    scope = [EventDelivery.workspace_id == workspace_id]
    event_scope = [EventRecord.workspace_id == workspace_id]
    if actor_id is not None:
        scope.append(EventDelivery.actor_id == actor_id)
        event_scope.append(EventRecord.actor_id == actor_id)
    latest = db.scalar(select(func.max(SchedulerWorker.last_seen_at)))
    def count(states):
        return int(db.scalar(select(func.count()).select_from(EventDelivery).where(*scope, EventDelivery.state.in_(states))))
    return {'server_time': iso(at), 'worker_online': bool(latest and
        max(0, (at - utc(latest)).total_seconds()) <= POLICY['worker_offline_seconds']),
        'active_deliveries': count(('claimed', 'admitted')), 'pending_deliveries': count(('pending', 'retry_wait')),
        'dead_letters': count(('dead_letter', 'uncertain')),
        'event_count': int(db.scalar(select(func.count()).select_from(EventRecord).where(*event_scope))),
        'limits': POLICY}
