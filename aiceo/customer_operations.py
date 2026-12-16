"""Milestone 51: company-owned customer operations, reviewed PUBLIC knowledge only.

Ticket intake and replies are internal owner records. Nothing in this module sends
mail, messages, refunds, credits, policy changes or changes a customer account.
An owner may *report* sending a separately approved reply; that statement is
explicitly unverified and is never presented as transport/provider evidence.
"""
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from .corporate_finance import authority
from .knowledge import active, citation, search, sha
from .knowledge_ingest import valid_metadata
from .workflows import canonical_hash

LIMITS = {'ticket': 500, 'response': 2000, 'receipt': 14000}
CLASSES = {'ticket': m.CustomerTicket, 'response': m.CustomerResponse}
# Response and resolution objectives, anchored to first intake. Triage can ONLY
# tighten deadlines; re-prioritization never restarts the SLA clock.
SLA = {'p1': (1, 4), 'p2': (4, 24), 'p3': (24, 72), 'p4': (48, 168)}


def fail(code, detail):
    raise HTTPException(code, detail)


def utc(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def iso(value):
    return utc(value).isoformat() if isinstance(value, datetime) else value


def serial(obj):
    return {col.name: iso(value) if isinstance((value := getattr(obj, col.name)), datetime) else value
            for col in obj.__table__.columns}


def rows(db, cls, wid, cap):
    found = db.scalars(select(cls).where(cls.workspace_id == wid).limit(cap + 1)).all()
    if len(found) > cap:
        fail(409, 'Support capacity exceeded; reviewed retention needed')
    return found


def item(db, cls, wid, ident):
    result = db.get(cls, ident, populate_existing=True)
    if result is None or result.workspace_id != wid:
        fail(404, 'Customer support record not in selected company')
    return result


def check_integrity(db, wid, actor, lock=False):
    authority(db, wid, actor, lock=lock)
    recs = sorted(rows(db, m.CustomerReceipt, wid, LIMITS['receipt']), key=lambda r: r.seq)
    prior = None
    recent = {}
    for i, record in enumerate(recs, 1):
        envelope = {'workspace_id': wid, 'actor_id': record.actor_id, 'seq': record.seq,
                    'event': record.event, 'payload': record.payload,
                    'previous_digest': record.previous_digest, 'at': iso(record.created_at)}
        if (record.seq != i or record.previous_digest != prior or
                record.digest != canonical_hash(envelope)):
            fail(409, 'Customer support audit-chain integrity mismatch')
        p = record.payload
        if p.get('kind') not in CLASSES or not isinstance(p.get('id'), str) or not isinstance(p.get('hash'), str):
            fail(409, 'Malformed customer support audit payload')
        recent[(p['kind'], p['id'])] = p['hash']
        prior = record.digest
    for kind, cls in CLASSES.items():
        for entry in rows(db, cls, wid, LIMITS[kind]):
            if recent.get((kind, entry.id)) != canonical_hash(serial(entry)):
                fail(409, 'Customer support record differs from audit receipt')
    return len(recs), prior


def append(db, wid, actor, count, head, events):
    """Append one or more receipts atomically with the changed records."""
    if count + len(events) > LIMITS['receipt']:
        fail(409, 'Customer support receipt capacity reached')
    for event, kind, entry in events:
        count += 1
        at = m.now()
        p = {'kind': kind, 'id': entry.id, 'hash': canonical_hash(serial(entry))}
        env = {'workspace_id': wid, 'actor_id': actor, 'seq': count,
               'event': event, 'payload': p, 'previous_digest': head, 'at': iso(at)}
        head = canonical_hash(env)
        db.add(m.CustomerReceipt(workspace_id=wid, actor_id=actor, seq=count,
                                 event=event, payload=p, previous_digest=env['previous_digest'],
                                 digest=head, created_at=at))
    return serial(events[-1][2])


def check_revision(obj, revision):
    if obj.revision != revision:
        fail(409, 'Stale support revision; refresh and review current data')


def touch(ticket, at):
    ticket.revision += 1
    ticket.updated_at = at


def create_ticket(db, wid, actor, key, spec):
    count, head = check_integrity(db, wid, actor, lock=True)
    current = rows(db, m.CustomerTicket, wid, LIMITS['ticket'])
    existing = next((t for t in current if t.request_key == key), None)
    if existing:
        if existing.spec != spec:
            fail(409, 'Ticket key already used for different intake')
        return serial(existing)
    if len(current) >= LIMITS['ticket']:
        fail(409, 'Ticket register full')
    at = m.now()
    obj = m.CustomerTicket(workspace_id=wid, actor_id=actor, request_key=key,
        spec=spec, status='new', category='untriaged', priority='p2', revision=0,
        created_at=at, updated_at=at, first_response_due_at=at + timedelta(hours=SLA['p2'][0]),
        resolution_due_at=at + timedelta(hours=SLA['p2'][1]))
    db.add(obj)
    db.flush()
    return append(db, wid, actor, count, head, [('ticket.intake', 'ticket', obj)])


def triage(db, wid, actor, ticket_id, revision, category, priority, note):
    count, head = check_integrity(db, wid, actor, lock=True)
    t = item(db, m.CustomerTicket, wid, ticket_id)
    check_revision(t, revision)
    if t.status not in ('new', 'open', 'escalated'):
        fail(409, 'Only active tickets can be triaged')
    at = m.now()
    t.priority = priority
    t.category = category
    t.triage_note = note
    t.status = 'open' if t.status == 'new' else t.status
    anchor = utc(t.created_at)
    t.first_response_due_at = min(utc(t.first_response_due_at), anchor + timedelta(hours=SLA[priority][0]))
    t.resolution_due_at = min(utc(t.resolution_due_at), anchor + timedelta(hours=SLA[priority][1]))
    touch(t, at)
    db.flush()
    return append(db, wid, actor, count, head, [('ticket.triaged', 'ticket', t)])


def escalate(db, wid, actor, ticket_id, revision, reason):
    count, head = check_integrity(db, wid, actor, lock=True)
    t = item(db, m.CustomerTicket, wid, ticket_id)
    check_revision(t, revision)
    if t.status not in ('new', 'open'):
        fail(409, 'Ticket is already escalated or closed')
    t.status = 'escalated'
    t.escalation_note = reason
    t.escalated_at = m.now()
    touch(t, t.escalated_at)
    db.flush()
    return append(db, wid, actor, count, head, [('ticket.owner_escalation', 'ticket', t)])


def source_current(db, wid, source):
    d = db.get(m.KnowledgeDocument, source['document_id'], populate_existing=True)
    c = db.get(m.KnowledgeChunk, source['chunk_id'], populate_existing=True)
    return bool(d and c and d.workspace_id == wid and c.document_id == d.id and
                d.classification == 'PUBLIC' and d.trust_state == 'reviewed' and
                not d.injection_flag and active(d) and sha(d.body) == d.source_sha256 and
                valid_metadata(db, d) and citation(d, c) is not None and
                source['source_sha256'] == d.source_sha256 and
                source['chunk_sha256'] == c.sha256)


def select_sources(db, wid, references):
    if len(references) > 3 or len(references) != len({(r['document_id'], r['chunk_id']) for r in references}):
        fail(422, 'At most three distinct knowledge citations')
    selected = []
    for r in references:
        if not source_current(db, wid, r):
            fail(409, 'Knowledge source is unreviewed, expired, changed, non-public or outside selected company')
        d = db.get(m.KnowledgeDocument, r['document_id'])
        c = db.get(m.KnowledgeChunk, r['chunk_id'])
        loc = citation(d, c)
        selected.append({**r, 'title': d.title, 'project_id': d.project_id,
                         'line_start': loc['line_start'], 'line_end': loc['line_end'],
                         'source_ref': d.source_ref, 'quote': c.excerpt[:350]})
    return selected


def search_sources(db, wid, actor, ticket_id, project_id, query):
    check_integrity(db, wid, actor)
    item(db, m.CustomerTicket, wid, ticket_id)
    project = db.get(m.Project, project_id)
    if project is None or project.workspace_id != wid:
        fail(404, 'No such project in selected company')
    results = search(db, workspace_id=wid, project_id=project_id, query=query,
                     reviewed_only=True, limit=8, privacy='PUBLIC')
    # Only expose minimal audited PUBLIC source metadata. No other company data.
    return {'verified_externally': False, 'source_review': 'internal', 'results': results}


def response_digest(ticket_id, kind, body, sources):
    return canonical_hash({'ticket_id': ticket_id, 'kind': kind, 'body': body, 'sources': sources})


def draft_response(db, wid, actor, ticket_id, key, kind, body, references):
    count, head = check_integrity(db, wid, actor, lock=True)
    t = item(db, m.CustomerTicket, wid, ticket_id)
    if t.status not in ('open', 'escalated'):
        fail(409, 'Ticket must be triaged and active to prepare an answer')
    all_responses = rows(db, m.CustomerResponse, wid, LIMITS['response'])
    existing = next((r for r in all_responses if r.request_key == key), None)
    if existing:
        if existing.ticket_id != ticket_id or existing.kind != kind or existing.body != body or [
            {k: s[k] for k in ('document_id', 'chunk_id', 'source_sha256', 'chunk_sha256')} for s in existing.sources
        ] != references:
            fail(409, 'Response request key has different content')
        return serial(existing)
    if len(all_responses) >= LIMITS['response']:
        fail(409, 'Support response capacity reached')
    if kind == 'grounded':
        if not references or any(f'[K{n}]' not in body for n in range(1, len(references)+1)):
            fail(422, 'Grounded replies must contain numbered [K1] citations for each source')
        sources = select_sources(db, wid, references)
    else:
        if references:
            fail(422, 'Acknowledgements cannot carry unsupported knowledge sources')
        sources = []
    obj = m.CustomerResponse(workspace_id=wid, ticket_id=ticket_id, actor_id=actor,
        request_key=key, kind=kind, body=body, sources=sources, state='draft',
        content_digest=response_digest(ticket_id, kind, body, sources), revision=0,
        created_at=m.now())
    db.add(obj)
    db.flush()
    return append(db, wid, actor, count, head, [('response.drafted', 'response', obj)])


def review_response(db, wid, actor, rid, revision, digest, decision, reason, confirm):
    count, head = check_integrity(db, wid, actor, lock=True)
    r = item(db, m.CustomerResponse, wid, rid)
    t = item(db, m.CustomerTicket, wid, r.ticket_id)
    check_revision(r, revision)
    if r.state != 'draft':
        fail(409, 'Only exact drafts may be reviewed')
    if r.content_digest != digest or response_digest(r.ticket_id, r.kind, r.body, r.sources) != digest:
        fail(409, 'Support answer changed after selection; re-review exact content')
    if decision == 'approve':
        if t.status not in ('open', 'escalated'):
            fail(409, 'Only active tickets may receive an approved response')
        if not confirm:
            fail(409, 'Explicit human fact, privacy and remedy/consent review required')
        if r.kind == 'grounded' and not all(source_current(db, wid, s) for s in r.sources):
            fail(409, 'Knowledge became stale or was revoked before approval')
    r.state = 'approved' if decision == 'approve' else 'rejected'
    r.reviewed_by = actor
    r.reviewed_at = m.now()
    r.review_note = reason
    r.revision += 1
    db.flush()
    return append(db, wid, actor, count, head, [('response.reviewed', 'response', r)])


def report_response(db, wid, actor, rid, revision, channel, reference, confirmed):
    count, head = check_integrity(db, wid, actor, lock=True)
    r = item(db, m.CustomerResponse, wid, rid)
    t = item(db, m.CustomerTicket, wid, r.ticket_id)
    check_revision(r, revision)
    if not confirmed:
        fail(409, 'Manual external-delivery attestation required; this app will NOT send')
    if r.state != 'approved' or t.status not in ('open', 'escalated'):
        fail(409, 'Current approved response and active ticket required')
    if r.kind == 'grounded' and not all(source_current(db, wid, s) for s in r.sources):
        fail(409, 'Knowledge source changed after approval; external use not authorized')
    at = m.now()
    r.state = 'reported_sent'
    r.reported_at = at
    r.reported_reference = reference
    r.reported_channel = channel
    r.revision += 1
    changes = [('response.manual_delivery_report', 'response', r)]
    if t.first_response_reported_at is None:
        t.first_response_reported_at = at
        touch(t, at)
        changes.append(('ticket.first_response_owner_reported', 'ticket', t))
    db.flush()
    append(db, wid, actor, count, head, changes)
    return serial(r)


def resolve(db, wid, actor, ticket_id, revision, note, reference, confirmed):
    count, head = check_integrity(db, wid, actor, lock=True)
    t = item(db, m.CustomerTicket, wid, ticket_id)
    check_revision(t, revision)
    if t.status not in ('open', 'escalated'):
        fail(409, 'Only triaged active tickets may be closed')
    if not confirmed:
        fail(409, 'Explicit owner attestation required for resolution')
    t.status = 'closed'
    t.resolved_at = m.now()
    t.resolution_note = note
    t.resolution_reference = reference
    touch(t, t.resolved_at)
    db.flush()
    return append(db, wid, actor, count, head, [('ticket.resolved_owner_reported', 'ticket', t)])


def reopen(db, wid, actor, ticket_id, revision, reason):
    count, head = check_integrity(db, wid, actor, lock=True)
    t = item(db, m.CustomerTicket, wid, ticket_id)
    check_revision(t, revision)
    if t.status != 'closed':
        fail(409, 'Only closed tickets may be reopened')
    t.status = 'open'
    t.resolved_at = None
    t.resolution_note = None
    t.resolution_reference = None
    # Original SLA clock and recorded first response are preserved.
    t.triage_note = reason
    touch(t, m.now())
    db.flush()
    return append(db, wid, actor, count, head, [('ticket.reopened', 'ticket', t)])


def ticket_view(t, at):
    data = serial(t)
    response_due = utc(t.first_response_due_at)
    resolution_due = utc(t.resolution_due_at)
    data['sla'] = {
        'response_due': iso(response_due), 'resolution_due': iso(resolution_due),
        'response_breached': (utc(t.first_response_reported_at) if t.first_response_reported_at else at) > response_due,
        'resolution_breached': (utc(t.resolved_at) if t.resolved_at else at) > resolution_due,
        'response_recorded': t.first_response_reported_at is not None,
        'response_recorded_before_deadline': t.first_response_reported_at is not None and utc(t.first_response_reported_at) <= response_due,
        'resolved_before_deadline': t.resolved_at is not None and utc(t.resolved_at) <= resolution_due,
        'external_delivery_verified': False,
    }
    return data


def dashboard(db, wid, actor):
    count, head = check_integrity(db, wid, actor)
    at = m.now()
    tickets = [ticket_view(t, at) for t in sorted(rows(db, m.CustomerTicket, wid, LIMITS['ticket']),
            key=lambda row: utc(row.created_at), reverse=True)]
    responses = [dict(serial(r), sources_current=(r.kind != 'grounded' or all(
            source_current(db, wid, source) for source in r.sources)))
            for r in sorted(rows(db, m.CustomerResponse, wid, LIMITS['response']),
            key=lambda row: utc(row.created_at), reverse=True)]
    statuses = {s: sum(t['status'] == s for t in tickets) for s in ('new', 'open', 'escalated', 'closed')}
    return {'company_id': wid, 'tickets': tickets, 'responses': responses,
            'reports': {'total': len(tickets), 'status_counts': statuses,
                        'open': len(tickets) - statuses['closed'],
                        'response_sla_breaches': sum(t['sla']['response_breached'] for t in tickets),
                        'resolution_sla_breaches': sum(t['sla']['resolution_breached'] for t in tickets),
                        'manual_responses_reported': sum(r['state'] == 'reported_sent' for r in responses),
                        'reviewed_responses': sum(r['state'] in ('approved','reported_sent') for r in responses),
                        'source': 'local owner-entered records', 'independently_verified': False},
            'sla_hours': {p: {'response': pair[0], 'resolution': pair[1]} for p, pair in SLA.items()},
            'audit': {'count': count, 'head': head},
            'external_dispatch_enabled': False, 'automatic_refunds_enabled': False,
            'customer_self_service_enabled': False, 'actual_delivery_verified': False}


def history(db, wid, actor):
    count, head = check_integrity(db, wid, actor)
    return {'head': head, 'count': count,
            'receipts': [serial(r) for r in sorted(rows(db, m.CustomerReceipt, wid, LIMITS['receipt']),
                                                    key=lambda row: row.seq)]}
