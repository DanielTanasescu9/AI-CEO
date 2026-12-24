"""Receipt adapters for explicitly authorized, bounded event subscriptions.

An inbound signature authenticates a source, never an owner instruction. These
helpers only read existing authority and receipts. They do not commit, acquire
source write locks, perform network I/O, or interpolate external content into a
native execution template. The event engine owns subscription and TTL policy.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import and_, or_, select

from .gateway import PreflightError
from .models import (Agent, ApplicationCallback, ApplicationConnector,
                     ChannelMessage, ConversationSession, ConversationTurn,
                     Membership, MessageChannel, Project, Schedule,
                     ScheduleOccurrence, ToolGrant, now)
from .workflows import canonical_hash
from .event_rules import normalize_data, validate_envelope

KINDS = ('application', 'channel', 'schedule', 'operations')
EVENT_TYPES = {'application': 'application.callback', 'channel': 'channel.reviewed',
               'schedule': 'schedule.terminal', 'operations': 'operations.response'}


def _utc(value):
    if not isinstance(value, datetime):
        raise PreflightError('Event source receipt clock is unavailable')
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _iso(value):
    return _utc(value).isoformat() if value is not None else None


def _owned(row, workspace_id, actor_id):
    if row is None or row.workspace_id != workspace_id or row.actor_id != actor_id:
        raise HTTPException(404, 'Event source not found')
    return row


def _application_authority(db, connector):
    """Recheck inbound authority locally; an inbound receipt needs no DNS lookup."""
    from . import application_integrations as apps
    if (not apps.contract_valid(connector) or not connector.enabled or
            _utc(connector.expires_at) <= now() or not connector.contract.get('webhook_schema')):
        raise PreflightError('Application callback source disabled, expired or changed')
    project = db.get(Project, connector.project_id)
    agent = db.get(Agent, connector.agent_id)
    owner = db.scalar(select(Membership.id).where(
        Membership.workspace_id == connector.workspace_id, Membership.user_id == connector.actor_id,
        Membership.role == 'owner'))
    if (not owner or not project or project.workspace_id != connector.workspace_id or
            not agent or agent.workspace_id != connector.workspace_id or not agent.enabled):
        raise PreflightError('Application callback source authority revoked')
    if not db.scalar(select(ToolGrant.id).where(
            ToolGrant.workspace_id == connector.workspace_id, ToolGrant.project_id == connector.project_id,
            ToolGrant.agent_id == connector.agent_id, ToolGrant.tool_id == apps.tool_id(connector),
            ToolGrant.enabled == True)):
        raise PreflightError('Application callback scoped tool grant revoked')
    binding_hash, secrets = apps.operator_binding(connector)
    if 'webhook_env' not in secrets:
        raise PreflightError('Application callback credential unavailable')
    return binding_hash


def prepare_source(db, workspace_id, actor_id, kind, source_id):
    """Return detached, immutable scope and revocable authority fingerprints."""
    if kind == 'operations':
        from .operations_playbooks import source_snapshot
        return source_snapshot(db, workspace_id, actor_id, source_id)
    if kind == 'application':
        row = _owned(db.get(ApplicationConnector, source_id), workspace_id, actor_id)
        binding_hash = _application_authority(db, row)
        snapshot = {'kind': kind, 'id': row.id, 'workspace_id': workspace_id, 'actor_id': actor_id,
                    'project_id': row.project_id, 'agent_id': row.agent_id, 'provider_id': None,
                    'privacy_class': None, 'authority': {'contract_hash': row.contract_hash,
                    'generation': row.generation, 'binding_hash': binding_hash,
                    'expires_at': _iso(row.expires_at)}}
    elif kind == 'channel':
        from . import channel_api as channels
        row = db.get(MessageChannel, source_id)
        session = _owned(db.get(ConversationSession, row.session_id) if row else None,
                         workspace_id, actor_id)
        binding_hash, _ = channels.authority(db, row, session)
        snapshot = {'kind': kind, 'id': row.id, 'workspace_id': workspace_id, 'actor_id': actor_id,
                    'project_id': session.project_id, 'agent_id': session.agent_id,
                    'provider_id': session.provider_id, 'privacy_class': session.privacy_class,
                    'authority': {'session_id': session.id, 'contract_hash': row.contract_hash,
                    'generation': row.generation, 'binding_hash': binding_hash,
                    'expires_at': _iso(row.expires_at), 'session_expires_at': _iso(session.expires_at)}}
    elif kind == 'schedule':
        from . import scheduling_engine as schedules
        from . import scheduling_admission as admission
        row = _owned(db.get(Schedule, source_id), workspace_id, actor_id)
        schedules._verify(row)
        # A completed/cancelled schedule still has terminal receipts. Its owner,
        # model policy and scoped grants must remain valid for a new automation.
        admission.validate_template(db, workspace_id, actor_id, row.kind, row.template)
        snapshot = {'kind': kind, 'id': row.id, 'workspace_id': workspace_id, 'actor_id': actor_id,
                    'project_id': row.project_id, 'agent_id': row.agent_id,
                    'provider_id': row.provider_id, 'privacy_class': row.template['request']['privacy_class'],
                    'authority': {'definition_hash': row.definition_hash, 'kind': row.kind}}
    else:
        raise PreflightError('Unsupported event source kind')
    return normalize_data(snapshot)


def validate_source(db, workspace_id, actor_id, kind, source_id, snapshot):
    """Current owner authority and every frozen source field must still match."""
    if prepare_source(db, workspace_id, actor_id, kind, source_id) != snapshot:
        raise PreflightError('Event source scope or authority changed after authorization')


def _application_receipt(db, source_id, receipt_id, body):
    from . import application_integrations as apps
    row = db.get(ApplicationCallback, receipt_id)
    if row is None or row.connector_id != source_id:
        raise HTTPException(404, 'Application callback receipt not found')
    # signed_at proves when the original HMAC gate admitted this exact receipt.
    # Its five-minute transport window is never reapplied to a retained event.
    if (type(row.signed_at) is not int or row.signed_at < 0 or
            not isinstance(row.event_id, str) or not apps.KEY_RE.fullmatch(row.event_id) or
            not isinstance(row.body_hash, str) or len(row.body_hash) != 64 or
            any(char not in '0123456789abcdef' for char in row.body_hash)):
        raise PreflightError('Application callback receipt metadata invalid')
    data = {'event_id': row.event_id, 'body_sha256': row.body_hash, 'signed_at': row.signed_at}
    if body is not None:
        connector = db.get(ApplicationConnector, source_id)
        retained = normalize_data(body)
        apps.validate_input({'schema': connector.contract['webhook_schema'], 'input_max_bytes': apps.MAX_BODY}, retained)
        _, secrets = apps.operator_binding(connector)
        apps.check_secrets(retained, secrets)
        data['payload'] = retained
    receipt = {'id': row.id, 'connector_id': row.connector_id, 'event_id': row.event_id,
               'body_sha256': row.body_hash, 'signed_at': row.signed_at, 'created_at': _iso(row.created_at)}
    return data, receipt, row.created_at


def _channel_receipt(db, source_id, receipt_id):
    from . import channel_api as channels
    from . import conversation
    message = db.get(ChannelMessage, receipt_id)
    channel = db.get(MessageChannel, source_id)
    if message is None or channel is None or message.channel_id != source_id:
        raise HTTPException(404, 'Reviewed channel receipt not found')
    session = db.get(ConversationSession, channel.session_id)
    turn = db.get(ConversationTurn, message.turn_id) if message.turn_id else None
    if (turn is None or turn.session_id != session.id or turn.state != 'active' or
            not isinstance(turn.body, str) or conversation.body_digest(turn.body) != turn.body_hash):
        raise PreflightError('Channel message has no active owner-reviewed import')
    conversation.linked(db, session, turn)
    # This is the same check used by the canonical conversation dispatch: exact
    # quotation, source binding/generation, expiry, consent and native ingress.
    reference = channels.source_for_turn(db, session, turn)
    if not reference or reference['message_id'] != message.id:
        raise PreflightError('Reviewed channel import has ambiguous source linkage')
    data = {'message_id': message.id, 'turn_id': turn.id, 'channel_kind': reference['kind'],
            'identity_assurance': reference['identity_assurance'], 'payload_sha256': message.payload_hash}
    if reference.get('authentication_method'):
        data['authentication_method'] = reference['authentication_method']
    receipt = {'id': message.id, 'channel_id': source_id, 'payload_hash': message.payload_hash,
               'result_hash': message.result_hash, 'state': message.state, 'turn_id': turn.id,
               'run_id': turn.run_id, 'review_body_hash': turn.body_hash, 'request_hash': turn.request_hash,
               'prompt_hash': turn.prompt_hash, 'reviewed_at': _iso(turn.created_at),
               'expires_at': _iso(message.expires_at)}
    # Incoming text, account/contact names and model output never enter events.
    return data, receipt, turn.created_at


def _schedule_receipt(db, source_id, receipt_id):
    from . import scheduling_engine as schedules
    from . import scheduling_admission as admission
    schedule = db.get(Schedule, source_id)
    occurrence = db.get(ScheduleOccurrence, receipt_id)
    if occurrence is None or occurrence.schedule_id != source_id:
        raise HTTPException(404, 'Schedule occurrence receipt not found')
    schedules._verify_occurrence(schedule, occurrence)
    if occurrence.state not in schedules.TERMINAL or occurrence.settled_at is None:
        raise PreflightError('Schedule occurrence is not terminal')
    if not isinstance(occurrence.receipt, dict):
        raise PreflightError('Schedule occurrence receipt is invalid')
    if occurrence.execution_id or occurrence.graph_id:
        schedules._native_binding(db, schedule, occurrence)
        # Completed/failed labels cannot be invented from a still-running or
        # corrupted native row. Uncertain observations stay explicitly uncertain
        # and never become evidence of a zero-cost successful execution.
        if occurrence.state != 'uncertain':
            settlement = occurrence.receipt.get('settlement')
            result = admission.inspect_execution(db, execution_id=occurrence.execution_id,
                                                 graph_id=occurrence.graph_id)
            if (not isinstance(settlement, dict) or settlement.get('state') != occurrence.state or
                    settlement.get('at') != _iso(occurrence.settled_at) or
                    not result.get('integrity') or result.get('state') != occurrence.state or
                    result.get('spent_micro') != occurrence.spent_micro or
                    result.get('held_micro') != occurrence.held_micro):
                raise PreflightError('Schedule terminal metadata disagrees with native settlement')
    elif occurrence.state in ('completed', 'failed'):
        raise PreflightError('Schedule terminal native execution receipt missing')
    if (type(occurrence.spent_micro) is not int or type(occurrence.held_micro) is not int or
            min(occurrence.spent_micro, occurrence.held_micro) < 0):
        raise PreflightError('Schedule occurrence accounting metadata invalid')
    data = {key: getattr(occurrence, key) for key in
            ('state', 'execution_id', 'graph_id', 'spent_micro', 'held_micro')}
    data['occurrence_id'] = occurrence.id
    receipt = {'id': occurrence.id, 'schedule_id': source_id, 'workspace_id': occurrence.workspace_id,
               'definition_hash': occurrence.definition_hash, 'due_hash': occurrence.due_hash,
               'due_at': _iso(occurrence.due_at), 'settled_at': _iso(occurrence.settled_at),
               'state': occurrence.state, 'execution_id': occurrence.execution_id,
               'graph_id': occurrence.graph_id, 'spent_micro': occurrence.spent_micro,
               'held_micro': occurrence.held_micro, 'receipt_hash': canonical_hash(occurrence.receipt)}
    return data, receipt, occurrence.settled_at


def make_envelope(db, workspace_id, actor_id, kind, source_id, receipt_id, *, body=None, snapshot=None):
    """Build a bounded envelope and separate exact receipt/authority evidence.

    Only the verified application callback hook supplies ``body``. Omitting it
    creates metadata-only evidence. Persisted payload and receipt evidence must
    be covered together by the engine's immutable event digest.
    """
    if snapshot is None:
        snapshot = prepare_source(db, workspace_id, actor_id, kind, source_id)
    else:
        validate_source(db, workspace_id, actor_id, kind, source_id, snapshot)
    if kind == 'application':
        data, receipt, occurred_at = _application_receipt(db, source_id, receipt_id, body)
    elif kind == 'channel':
        if body is not None:
            raise PreflightError('Channel events do not retain external text')
        data, receipt, occurred_at = _channel_receipt(db, source_id, receipt_id)
    elif kind == 'schedule':
        if body is not None:
            raise PreflightError('Schedule events contain fixed terminal metadata only')
        data, receipt, occurred_at = _schedule_receipt(db, source_id, receipt_id)
    elif kind == 'operations':
        if body is not None:
            raise PreflightError('Operations responses contain fixed receipt metadata only')
        from .operations_playbooks import response_receipt
        data, receipt, occurred_at = response_receipt(db, source_id, receipt_id)
    else:
        raise PreflightError('Unsupported event source kind')
    subject = {key: snapshot[key] for key in ('project_id', 'agent_id', 'actor_id')}
    if snapshot['provider_id'] is not None:
        subject['provider_id'] = snapshot['provider_id']
    envelope = {'event_type': EVENT_TYPES[kind], 'source_kind': kind, 'source_id': source_id,
                'subject': subject, 'data': data, 'occurred_at': _iso(occurred_at),
                'source_receipt_id': receipt_id}
    evidence = {'source_snapshot_hash': canonical_hash(snapshot), 'receipt': receipt,
                'receipt_hash': canonical_hash(receipt),
                'payload_hash': canonical_hash(data['payload']) if 'payload' in data else None}
    return {'envelope': validate_envelope(envelope), 'evidence': normalize_data(evidence)}


def revalidate_event(db, workspace_id, actor_id, kind, source_id, receipt_id,
                     envelope, evidence, snapshot):
    """Recheck a retained event without renewing or replaying its authentication."""
    if not isinstance(envelope, dict) or not isinstance(envelope.get('data'), dict):
        raise PreflightError('Event source envelope integrity mismatch')
    retained = envelope['data'].get('payload') if kind == 'application' else None
    expected = make_envelope(db, workspace_id, actor_id, kind, source_id, receipt_id,
                             body=retained, snapshot=snapshot)
    if expected['envelope'] != envelope or expected['evidence'] != evidence:
        raise PreflightError('Event source receipt or retained payload changed')


def source_records(db, kind, source_id, after_at, after_id, limit=20):
    """Return bounded receipt cursors in stable time/id order; never raw text.

    Channel cursors use the owner's review time, not external arrival time. A
    delayed explicit import is therefore discoverable after an older cursor.
    Application callbacks are captured synchronously after their HMAC gate.
    """
    if type(limit) is not int or not 1 <= limit <= 20 or not isinstance(after_id, str):
        raise PreflightError('Invalid event source cursor bounds')
    after_at = _utc(after_at)
    if kind in ('application', 'operations'):
        return []
    if kind == 'channel':
        timestamp, key = ConversationTurn.created_at, ChannelMessage.id
        query = select(timestamp, key).join(ChannelMessage, ChannelMessage.turn_id == ConversationTurn.id).where(
            ChannelMessage.channel_id == source_id, ChannelMessage.direction == 'inbound',
            ChannelMessage.state == 'received', ChannelMessage.payload['kind'].as_string() == 'message',
            ConversationTurn.state == 'active')
    elif kind == 'schedule':
        from .scheduling_engine import TERMINAL
        timestamp, key = ScheduleOccurrence.settled_at, ScheduleOccurrence.id
        query = select(timestamp, key).where(ScheduleOccurrence.schedule_id == source_id,
            ScheduleOccurrence.state.in_(TERMINAL), ScheduleOccurrence.settled_at.is_not(None))
    else:
        raise PreflightError('Unsupported event source kind')
    query = query.where(or_(timestamp > after_at, and_(timestamp == after_at, key > after_id)))
    return [(_utc(at), receipt_id) for at, receipt_id in db.execute(
        query.order_by(timestamp, key).limit(limit)).all()]
