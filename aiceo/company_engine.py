"""Bounded company governance over the canonical Workspace and Membership rows.

This module never dispatches work, copies another company's records, purges
history, or settles money. Every mutation holds the common workspace write lock.
"""
import hashlib
import re
import secrets
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update

from . import models as m
from .modelhub import ensure_policy
from .scheduling_engine import _lock_workspace
from .workflows import canonical_hash


POLICY = {'max_companies': 64, 'max_memberships_per_user': 16,
          'max_members_per_company': 100, 'max_pending_invitations': 100,
          'max_invitations': 1000, 'max_receipts': 10000,
          'reserved_stop_receipts': 128, 'max_invitation_seconds': 604800,
          'timeline_limit': 100}


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def iso(value):
    return utc(value).isoformat() if value else None


def fail(status, message):
    raise HTTPException(status, message)


def count(db, cls, *clauses):
    return db.scalar(select(func.count()).select_from(cls).where(*clauses)) or 0


def valid_name(value):
    if not isinstance(value, str):
        fail(422, 'Company name must be text')
    value = value.strip()
    if not 1 <= len(value) <= 120 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        fail(422, 'Company name must contain 1 to 120 visible characters')
    return value


def valid_email(value):
    if not isinstance(value, str):
        fail(422, 'An exact email address is required')
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(r'[^\s@\x00-\x1f]+@[^\s@\x00-\x1f]+\.[^\s@\x00-\x1f]+', value):
        fail(422, 'An exact email address is required')
    return value


def configuration(value):
    defaults = m.company_config_defaults()
    if not isinstance(value, dict) or set(value) != set(defaults):
        fail(422, 'Company configuration must contain exactly the supported fields')
    text_limits = {'description': 1000, 'locale': 35, 'timezone': 64}
    for key, limit in text_limits.items():
        if not isinstance(value[key], str) or len(value[key]) > limit or '\x00' in value[key]:
            fail(422, 'Invalid company configuration field: ' + key)
    if not re.fullmatch(r'[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}', value['locale']):
        fail(422, 'Locale must use a bounded language tag')
    try:
        ZoneInfo(value['timezone'])
    except (ZoneInfoNotFoundError, ValueError):
        fail(422, 'Timezone must be an IANA timezone name')
    if value['model_privacy'] not in ('ANY', 'LOCAL_ONLY'):
        fail(422, 'Model privacy must be ANY or LOCAL_ONLY')
    for key, low, high in (('max_projects', 1, 1000), ('max_agents', 2, 1000),
                           ('max_providers', 1, 200), ('max_queued_runs', 1, 1000),
                           ('max_running_runs', 1, 64)):
        if type(value[key]) is not int or not low <= value[key] <= high:
            fail(422, 'Invalid company configuration limit: ' + key)
    return dict(value)


def member(db, workspace_id, actor_id):
    return db.scalar(select(m.Membership).where(m.Membership.workspace_id == workspace_id,
        m.Membership.user_id == actor_id).execution_options(populate_existing=True))


def locked(db, workspace_id, actor_id, revision=None, *, allow_inactive=False):
    _lock_workspace(db, workspace_id)
    w = db.get(m.Workspace, workspace_id, populate_existing=True)
    own = member(db, workspace_id, actor_id)
    if w is None or own is None or own.role != 'owner':
        fail(403, 'Current company owner authority is required')
    if w.state == 'deleted' or (not allow_inactive and w.state != 'active'):
        fail(409, 'Company is not active')
    if revision is not None:
        check_revision(w, revision)
    return w, own


def check_revision(w, revision):
    if type(revision) is not int or revision != w.revision:
        fail(409, 'Company revision changed; refresh the review')


def review(w, payload):
    check_revision(w, payload['revision'])
    if payload['confirm_company_id'] != w.id or payload['confirm_name'] != w.name:
        fail(409, 'Review must confirm the exact current company ID, name and revision')


def _receipt_head(db, w):
    tail = db.scalar(select(m.CompanyReceipt).where(m.CompanyReceipt.workspace_id == w.id)
                     .order_by(m.CompanyReceipt.seq.desc()).limit(1))
    if ((tail is None and (w.receipt_sequence != 0 or w.receipt_hash is not None)) or
            (tail is not None and (tail.seq != w.receipt_sequence or tail.digest != w.receipt_hash))):
        fail(409, 'Company receipt head requires inspection')


def receipt(db, w, actor_id, kind, payload, *, stopping=False):
    _receipt_head(db, w)
    limit = POLICY['max_receipts'] if stopping else POLICY['max_receipts'] - POLICY['reserved_stop_receipts']
    if w.receipt_sequence >= limit:
        if stopping and w.receipt_sequence >= POLICY['max_receipts']:
            # Exhausted storage may not prevent a safety-reducing control. The
            # revision and cutoff still change; callers expose exhaustion.
            return None
        fail(409, 'Company receipt limit reached; only safety-reducing controls remain')
    at = m.now()
    envelope = {'company_id': w.id, 'actor_id': actor_id, 'seq': w.receipt_sequence + 1,
                'kind': kind, 'payload': payload, 'previous_digest': w.receipt_hash,
                'created_at': iso(at)}
    digest = canonical_hash(envelope)
    row = m.CompanyReceipt(workspace_id=w.id, actor_id=actor_id, seq=envelope['seq'],
        kind=kind, payload=payload, previous_digest=w.receipt_hash, digest=digest, created_at=at)
    db.add(row)
    w.receipt_sequence = row.seq
    w.receipt_hash = digest
    db.flush()
    return row


def verify_receipts(db, w):
    rows = db.scalars(select(m.CompanyReceipt).where(m.CompanyReceipt.workspace_id == w.id)
        .order_by(m.CompanyReceipt.seq).limit(POLICY['max_receipts'] + 1)).all()
    if len(rows) > POLICY['max_receipts']:
        fail(413, 'Company receipt bound exceeded')
    previous = None
    for seq, row in enumerate(rows, 1):
        envelope = {'company_id': w.id, 'actor_id': row.actor_id, 'seq': row.seq,
                    'kind': row.kind, 'payload': row.payload, 'previous_digest': row.previous_digest,
                    'created_at': iso(row.created_at)}
        if row.seq != seq or row.previous_digest != previous or row.digest != canonical_hash(envelope):
            fail(409, 'Company receipt integrity check failed')
        previous = row.digest
    if w.receipt_sequence != len(rows) or w.receipt_hash != previous:
        fail(409, 'Company receipt head requires inspection')
    return rows


def member_view(row, user=None):
    return {'id': row.id, 'user_id': row.user_id, 'email': user.email if user else None,
            'role': row.role, 'revision': row.revision, 'authority_cutoff': iso(row.authority_cutoff)}


def company_view(db, w, actor_id, *, detail=False):
    own = member(db, w.id, actor_id)
    if own is None or own.role not in ('owner', 'viewer'):
        fail(404, 'Company not found')
    result = {'id': w.id, 'name': w.name, 'state': w.state, 'revision': w.revision,
              'role': own.role, 'created_at': iso(w.created_at), 'authority_cutoff': iso(w.authority_cutoff),
              'configuration': dict(w.configuration or m.company_config_defaults()) if own.role == 'owner' else
                  {key: (w.configuration or m.company_config_defaults())[key] for key in ('description', 'locale', 'timezone')},
              'your_membership': member_view(own), 'retention': 'logical'}
    if detail and own.role == 'owner':
        rows = db.scalars(select(m.CompanyReceipt).where(m.CompanyReceipt.workspace_id == w.id)
            .order_by(m.CompanyReceipt.seq.desc()).limit(POLICY['timeline_limit'])).all()
        result.update(receipt_sequence=w.receipt_sequence, receipt_hash=w.receipt_hash,
            receipt_recording_exhausted=w.receipt_sequence >= POLICY['max_receipts'],
            timeline=[{'id': r.id, 'seq': r.seq, 'kind': r.kind, 'actor_id': r.actor_id,
                       'payload': r.payload, 'digest': r.digest, 'previous_digest': r.previous_digest,
                       'created_at': iso(r.created_at)} for r in rows],
            deletion_blockers=deletion_blockers(db, w.id) if w.state == 'archived' else {})
    return result


def list_companies(db, actor_id):
    rows = db.scalars(select(m.Workspace).join(m.Membership, m.Membership.workspace_id == m.Workspace.id)
        .where(m.Membership.user_id == actor_id, m.Membership.role.in_(('owner', 'viewer')))
        .order_by(m.Workspace.name, m.Workspace.id).limit(POLICY['max_memberships_per_user'] + 1)).all()
    if len(rows) > POLICY['max_memberships_per_user']:
        fail(413, 'Company membership bound exceeded')
    return [company_view(db, w, actor_id) for w in rows]


def _installation_lock(db):
    first = db.scalar(select(m.Workspace.id).order_by(m.Workspace.created_at, m.Workspace.id).limit(1))
    if first is None:
        fail(409, 'Bootstrap registration must create the first company')
    _lock_workspace(db, first)


def create_company(db, actor, payload):
    actor_id = actor.id if isinstance(actor, m.User) else actor
    name = valid_name(payload['name'])
    config = configuration(payload.get('configuration') or m.company_config_defaults())
    key = payload['idempotency_key']
    request_hash = canonical_hash({'name': name, 'configuration': config})
    _installation_lock(db)
    duplicate = db.scalar(select(m.Workspace).where(m.Workspace.created_by == actor_id,
        m.Workspace.request_key == key).execution_options(populate_existing=True))
    if duplicate:
        if duplicate.request_hash != request_hash:
            fail(409, 'Company creation key was already used for a different request')
        return duplicate, True
    db.execute(update(m.User).where(m.User.id == actor_id).values(email=m.User.email)
               .execution_options(synchronize_session=False))
    if not db.scalar(select(m.Membership.id).join(m.Workspace,
            m.Membership.workspace_id == m.Workspace.id).where(m.Membership.user_id == actor_id,
            m.Membership.role == 'owner').limit(1)):
        fail(403, 'A retained company owner must create a company')
    if count(db, m.Workspace) >= POLICY['max_companies']:
        fail(409, 'Installation company capacity reached; tombstones retain their slot')
    if count(db, m.Membership, m.Membership.user_id == actor_id) >= POLICY['max_memberships_per_user']:
        fail(409, 'Account company membership capacity reached')
    w = m.Workspace(name=name, configuration=config, created_by=actor_id,
                    request_key=key, request_hash=request_hash)
    db.add(w)
    db.flush()
    db.add(m.Membership(workspace_id=w.id, user_id=actor_id, role='owner'))
    db.add_all([m.Agent(workspace_id=w.id, name='General analyst',
        instruction='Analyze the objective carefully, distinguish facts and assumptions, propose practical next steps.'),
        m.Agent(workspace_id=w.id, name='Software planner',
        instruction='Produce a realistic software implementation plan, risks, proposed changes and test cases.')])
    ensure_policy(db, w.id)
    receipt(db, w, actor_id, 'company.created', {'revision': w.revision,
        'name': name, 'configuration_hash': canonical_hash(config)})
    return w, False


def configure(db, workspace_id, actor_id, payload):
    w, _ = locked(db, workspace_id, actor_id, payload['revision'])
    config = configuration(payload['configuration'])
    for cls, key in ((m.Project, 'max_projects'), (m.Agent, 'max_agents'), (m.Provider, 'max_providers')):
        if count(db, cls, cls.workspace_id == w.id) > config[key]:
            fail(409, 'Configured capacity is below existing company records: ' + key)
    for state, key in (('queued', 'max_queued_runs'), ('running', 'max_running_runs')):
        if count(db, m.Run, m.Run.workspace_id == w.id, m.Run.status == state) > config[key]:
            fail(409, 'Configured capacity is below current company work: ' + key)
    if config == w.configuration:
        return w
    before = canonical_hash(w.configuration)
    w.configuration = config
    w.revision += 1
    receipt(db, w, actor_id, 'company.configured', {'revision': w.revision,
        'previous_configuration_hash': before, 'configuration_hash': canonical_hash(config)})
    return w


def rename(db, workspace_id, actor_id, payload):
    w, _ = locked(db, workspace_id, actor_id, payload['revision'])
    name = valid_name(payload['name'])
    if name != w.name:
        previous = w.name
        w.name = name
        w.revision += 1
        receipt(db, w, actor_id, 'company.renamed', {'revision': w.revision, 'previous_name': previous, 'name': name})
    return w


def deletion_blockers(db, workspace_id):
    """Canonical unresolved receipts are evidence, never treated as completed."""
    blockers = {}
    queries = {
        'project_holds': select(m.Project.id).where(m.Project.workspace_id == workspace_id, m.Project.held_micro_usd > 0),
        'model_runs': select(m.Run.id).where(m.Run.workspace_id == workspace_id,
            m.Run.status.in_(('queued', 'running', 'uncertain'))),
        'reservations': select(m.Reservation.id).outerjoin(m.Run, m.Run.id == m.Reservation.run_id)
            .outerjoin(m.Project, m.Project.id == m.Reservation.project_id).where(
                or_(m.Run.workspace_id == workspace_id, m.Project.workspace_id == workspace_id),
                m.Reservation.status.in_(('held', 'uncertain'))),
        'spend_allocations': select(m.SpendAllocation.id).join(m.Run, m.Run.id == m.SpendAllocation.run_id)
            .where(m.Run.workspace_id == workspace_id, m.SpendAllocation.status.in_(('held', 'uncertain'))),
        'quota_reservations': select(m.ModelQuotaReservation.run_id).join(m.Run, m.Run.id == m.ModelQuotaReservation.run_id)
            .where(m.Run.workspace_id == workspace_id, m.ModelQuotaReservation.status.in_(('held', 'uncertain'))),
        'spend_buckets': select(m.SpendBucket.id).where(m.SpendBucket.held_micro > 0, or_(
            (m.SpendBucket.scope == 'workspace') & (m.SpendBucket.scope_id == workspace_id),
            (m.SpendBucket.scope == 'agent') & m.SpendBucket.scope_id.in_(
                select(m.Agent.id).where(m.Agent.workspace_id == workspace_id)))),
        'channel_messages': select(m.ChannelMessage.id).join(m.MessageChannel,
            m.MessageChannel.id == m.ChannelMessage.channel_id).join(m.ConversationSession,
            m.ConversationSession.id == m.MessageChannel.session_id).where(
            m.ConversationSession.workspace_id == workspace_id, m.ChannelMessage.direction == 'outbound',
            m.ChannelMessage.state.in_(('pending', 'started', 'uncertain'))),
        'voice_receipts': select(m.VoiceReceipt.id).join(m.ConversationSession,
            m.ConversationSession.id == m.VoiceReceipt.session_id).where(
            m.ConversationSession.workspace_id == workspace_id,
            m.VoiceReceipt.state.in_(('running', 'cancel_requested', 'uncertain'))),
    }
    state_queries = (
        ('agent_executions', m.AgentExecution, ('active', 'uncertain')),
        ('graph_executions', m.GraphExecution, ('active', 'pausing', 'paused', 'interrupted', 'stopping', 'uncertain')),
        ('environment_executions', m.EnvironmentExecution, ('admitted', 'running', 'stopping', 'unknown', 'uncertain')),
        ('application_operations', m.ApplicationOperation, ('pending', 'started', 'uncertain', 'closed_unknown')),
        ('research_requests', m.ResearchRequest, ('started', 'uncertain')),
        ('computer_sessions', m.ComputerSession, ('pending', 'running', 'stopping', 'uncertain')),
        ('tool_invocations', m.ToolInvocation, ('started', 'running', 'outcome_unknown', 'uncertain')),
        ('schedule_occurrences', m.ScheduleOccurrence, ('pending', 'claimed', 'admitted', 'uncertain')),
        ('event_deliveries', m.EventDelivery, ('pending', 'retry_wait', 'claimed', 'admitted', 'uncertain')),
        ('operations_responses', m.OperationsResponse, ('proposed', 'queued', 'admitted', 'uncertain')),
        ('outbox_messages', m.OutboxMessage, ('pending', 'leased', 'claimed', 'started', 'uncertain')),
    )
    for label, cls, states in state_queries:
        queries[label] = select(cls.id).where(cls.workspace_id == workspace_id, cls.state.in_(states))
    for label, query in queries.items():
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        if total:
            blockers[label] = total
    for cls in (m.Schedule, m.ScheduleOccurrence, m.EventRule, m.EventDelivery):
        if hasattr(cls, 'held_micro'):
            total = count(db, cls, cls.workspace_id == workspace_id, cls.held_micro > 0)
            if total:
                blockers[cls.__tablename__ + '_holds'] = total
    return blockers


def lifecycle(db, workspace_id, actor_id, action, payload):
    w, _ = locked(db, workspace_id, actor_id, allow_inactive=True)
    review(w, payload)
    if action == 'archive':
        if w.state == 'archived':
            return w
        target = 'archived'
    elif action == 'restore':
        if w.state != 'archived':
            fail(409, 'Only an archived company can be restored')
        target = 'active'
    elif action == 'delete':
        if w.state != 'archived':
            fail(409, 'Archive the company before logical deletion')
        blockers = deletion_blockers(db, w.id)
        if blockers:
            fail(409, {'message': 'Resolve canonical work and financial holds before logical deletion',
                       'blockers': blockers})
        target = 'deleted'
    else:
        fail(422, 'Unknown company lifecycle control')
    previous = w.state
    w.state = target
    w.revision += 1
    if target in ('archived', 'deleted'):
        w.authority_cutoff = m.now()
    receipt(db, w, actor_id, 'company.' + action, {'revision': w.revision,
        'from_state': previous, 'state': target, 'retention': 'logical'}, stopping=action in ('archive', 'delete'))
    return w


def members(db, workspace_id):
    rows = db.execute(select(m.Membership, m.User).join(m.User, m.User.id == m.Membership.user_id)
        .where(m.Membership.workspace_id == workspace_id).order_by(m.User.email)
        .limit(POLICY['max_members_per_company'] + 1)).all()
    if len(rows) > POLICY['max_members_per_company']:
        fail(413, 'Company membership bound exceeded')
    return [member_view(mem, user) for mem, user in rows]


def change_member(db, workspace_id, actor_id, member_id, payload):
    w, _ = locked(db, workspace_id, actor_id, payload['revision'], allow_inactive=True)
    target = db.scalar(select(m.Membership).where(m.Membership.id == member_id,
        m.Membership.workspace_id == w.id).execution_options(populate_existing=True))
    if target is None:
        fail(404, 'Company member not found')
    if target.revision != payload['member_revision']:
        fail(409, 'Membership revision changed; refresh the member review')
    role = payload['role']
    if role not in ('owner', 'viewer', 'revoked'):
        fail(422, 'Unknown membership role')
    if target.role == role:
        return w
    if target.role == 'revoked' and role != 'revoked':
        fail(409, 'A revoked member must accept a fresh invitation')
    if w.state != 'active' and role == 'owner':
        fail(409, 'Restore the company before granting owner authority')
    if target.role == 'owner' and role != 'owner' and count(db, m.Membership,
            m.Membership.workspace_id == w.id, m.Membership.role == 'owner') <= 1:
        fail(409, 'A company must retain at least one owner')
    from .governance import authorize_effect
    authorize_effect(db,workspace_id,actor_id,'company.member.change',member_id,
        {'member_id':member_id,'revision':payload['revision'],
         'member_revision':payload['member_revision'],'role':role},
        payload.get('governance_request_id'))
    previous = target.role
    if previous == 'owner' or role == 'revoked':
        target.authority_cutoff = m.now()
    target.role = role
    target.revision += 1
    w.revision += 1
    receipt(db, w, actor_id, 'membership.changed', {'revision': w.revision,
        'member_id': target.id, 'user_id': target.user_id, 'member_revision': target.revision,
        'previous_role': previous, 'role': role}, stopping=role in ('viewer', 'revoked'))
    return w


def transfer(db, workspace_id, actor_id, payload):
    w, own = locked(db, workspace_id, actor_id, payload['revision'])
    target = db.scalar(select(m.Membership).where(m.Membership.id == payload['member_id'],
        m.Membership.workspace_id == w.id).execution_options(populate_existing=True))
    if target is None or target.role not in ('owner', 'viewer') or target.user_id == actor_id:
        fail(409, 'Choose another active member of this company')
    if target.revision != payload['member_revision']:
        fail(409, 'Membership revision changed; refresh the transfer review')
    from .governance import authorize_effect
    authorize_effect(db,workspace_id,actor_id,'company.member.change',target.id,
        {'member_id':target.id,'revision':payload['revision'],
         'member_revision':payload['member_revision'],'role':'owner',
         'operation':'transfer','retain_owner':payload.get('retain_owner',False)},
        payload.get('governance_request_id'))
    if target.role != 'owner':
        target.role = 'owner'
        target.revision += 1
    if not payload.get('retain_owner', False):
        own.role = 'viewer'
        own.revision += 1
        own.authority_cutoff = m.now()
    w.revision += 1
    receipt(db, w, actor_id, 'membership.transferred', {'revision': w.revision,
        'from_member_id': own.id, 'to_member_id': target.id, 'retain_owner': own.role == 'owner'})
    return w


def invitation_view(invitation):
    state = invitation.state
    if state == 'pending' and utc(invitation.expires_at) <= m.now():
        state = 'expired'
    return {'id': invitation.id, 'workspace_id': invitation.workspace_id, 'email': invitation.email,
            'role': invitation.role, 'state': state, 'expires_at': iso(invitation.expires_at),
            'created_at': iso(invitation.created_at), 'updated_at': iso(invitation.updated_at)}


def invitations(db, workspace_id):
    rows = db.scalars(select(m.CompanyInvitation).where(m.CompanyInvitation.workspace_id == workspace_id)
        .order_by(m.CompanyInvitation.created_at.desc(), m.CompanyInvitation.id)
        .limit(POLICY['max_invitations'] + 1)).all()
    if len(rows) > POLICY['max_invitations']:
        fail(413, 'Company invitation bound exceeded')
    return [invitation_view(row) for row in rows]


def invite(db, workspace_id, actor_id, payload):
    w, _ = locked(db, workspace_id, actor_id)
    email = valid_email(payload['email'])
    request_hash = canonical_hash({key: value for key, value in payload.items() if key not in ('revision', 'idempotency_key')} | {'email': email})
    existing = db.scalar(select(m.CompanyInvitation).where(m.CompanyInvitation.workspace_id == w.id,
        m.CompanyInvitation.request_key == payload['idempotency_key']))
    if existing:
        if existing.request_hash != request_hash or existing.actor_id != actor_id:
            fail(409, 'Invitation key was already used for a different request')
        return w, existing, None, True
    check_revision(w, payload['revision'])
    if payload['role'] not in ('owner', 'viewer') or type(payload['expires_seconds']) is not int or not 60 <= payload['expires_seconds'] <= POLICY['max_invitation_seconds']:
        fail(422, 'Invitation role or expiry is outside its allowed bounds')
    if count(db, m.CompanyInvitation, m.CompanyInvitation.workspace_id == w.id) >= POLICY['max_invitations']:
        fail(409, 'Company invitation history capacity reached')
    pending = (m.CompanyInvitation.workspace_id == w.id, m.CompanyInvitation.state == 'pending', m.CompanyInvitation.expires_at > m.now())
    if count(db, m.CompanyInvitation, *pending) >= POLICY['max_pending_invitations']:
        fail(409, 'Pending invitation capacity reached')
    if db.scalar(select(m.CompanyInvitation.id).where(*pending, m.CompanyInvitation.email == email).limit(1)):
        fail(409, 'An unexpired invitation already exists for this email')
    if db.scalar(select(m.Membership.id).join(m.User, m.User.id == m.Membership.user_id).where(
            m.Membership.workspace_id == w.id, m.Membership.role.in_(('owner', 'viewer')), m.User.email == email).limit(1)):
        fail(409, 'This email already belongs to an active company member')
    token = secrets.token_urlsafe(32)
    row = m.CompanyInvitation(workspace_id=w.id, actor_id=actor_id, email=email,
        role=payload['role'], token_hash=hashlib.sha256(token.encode()).hexdigest(),
        request_key=payload['idempotency_key'], request_hash=request_hash,
        expires_at=m.now() + timedelta(seconds=payload['expires_seconds']))
    db.add(row)
    db.flush()
    w.revision += 1
    receipt(db, w, actor_id, 'invitation.created', {'revision': w.revision,
        'invitation_id': row.id, 'role': row.role, 'expires_at': iso(row.expires_at)})
    return w, row, token, False


def revoke_invitation(db, workspace_id, actor_id, invitation_id, payload):
    w, _ = locked(db, workspace_id, actor_id, payload['revision'], allow_inactive=True)
    row = db.scalar(select(m.CompanyInvitation).where(m.CompanyInvitation.id == invitation_id,
        m.CompanyInvitation.workspace_id == w.id).execution_options(populate_existing=True))
    if row is None:
        fail(404, 'Company invitation not found')
    if row.state == 'revoked':
        return w
    if row.state != 'pending':
        fail(409, 'Accepted invitations are controlled through their membership')
    row.state = 'revoked'
    row.updated_at = m.now()
    w.revision += 1
    receipt(db, w, actor_id, 'invitation.revoked', {'revision': w.revision,
        'invitation_id': row.id}, stopping=True)
    return w


def invitation_for_acceptance(db, token, email):
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', token):
        fail(409, 'Invitation is unavailable')
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    row = db.scalar(select(m.CompanyInvitation).where(m.CompanyInvitation.token_hash == token_hash))
    if row is None:
        fail(409, 'Invitation is unavailable')
    _lock_workspace(db, row.workspace_id)
    db.refresh(row)
    w = db.get(m.Workspace, row.workspace_id, populate_existing=True)
    inviter = member(db, row.workspace_id, row.actor_id)
    if (row.state != 'pending' or utc(row.expires_at) <= m.now() or row.email != valid_email(email)
            or w is None or w.state != 'active' or inviter is None or inviter.role != 'owner'
            or (w.authority_cutoff and utc(row.created_at) <= utc(w.authority_cutoff))
            or (inviter.authority_cutoff and utc(row.created_at) <= utc(inviter.authority_cutoff))):
        fail(409, 'Invitation is unavailable')
    return w, row


def accept_invitation(db, actor, payload):
    w, invitation = invitation_for_acceptance(db, payload['token'], payload['email'])
    if actor.email != invitation.email:
        fail(403, 'Sign in as the exact invited account')
    # Lock the user too: different-company invitations cannot race the account
    # membership cap. All acceptance paths acquire workspace before user.
    db.execute(update(m.User).where(m.User.id == actor.id).values(email=m.User.email)
               .execution_options(synchronize_session=False))
    own = member(db, w.id, actor.id)
    if own and own.role in ('owner', 'viewer'):
        fail(409, 'Account is already an active company member')
    if own is None:
        if count(db, m.Membership, m.Membership.user_id == actor.id) >= POLICY['max_memberships_per_user']:
            fail(409, 'Account company membership capacity reached')
        if count(db, m.Membership, m.Membership.workspace_id == w.id) >= POLICY['max_members_per_company']:
            fail(409, 'Company membership capacity reached')
        own = m.Membership(workspace_id=w.id, user_id=actor.id, role=invitation.role)
        db.add(own)
    else:
        own.role = invitation.role
        own.revision += 1
    invitation.state = 'accepted'
    invitation.accepted_user_id = actor.id
    invitation.updated_at = m.now()
    w.revision += 1
    db.flush()
    receipt(db, w, actor.id, 'invitation.accepted', {'revision': w.revision,
        'invitation_id': invitation.id, 'member_id': own.id, 'user_id': actor.id, 'role': own.role})
    return w, own
