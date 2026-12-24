"""Milestone 36 human workforce: existing company login, immutable ID/number, auditable HR records.

Human employees are NOT AI agents. An HR title, position, task or linked membership
never adds owner/model/tool/finance approval. Ordinary tasks are records, not model
prompts or executable instructions. Only existing company membership controls grant
access; offboarding revokes such membership using the canonical company engine.
"""
from datetime import timezone
from fastapi import HTTPException
from sqlalchemy import select, func

from . import models as m
from . import company_engine
from . import organization_engine as org
from .scheduling_engine import _lock_workspace
from .workflows import canonical_hash
from .services import audit

LIMITS = {'employees': 500, 'tasks': 4000, 'receipts_per_employee': 1500,
          'history_page': 100, 'listing': 500, 'task_page': 200}
ACTIVE_TASKS = frozenset({'assigned', 'in_progress', 'submitted'})
TASK_STATES = frozenset({'assigned', 'in_progress', 'submitted', 'completed', 'blocked', 'cancelled'})


def fail(code, message):
    raise HTTPException(code, message)


def iso(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def cleaned(value, title='Name', limit=160):
    if not isinstance(value, str):
        fail(422, title + ' must be text')
    v = value.strip()
    if not v or len(v) > limit or any(ord(c) < 32 or ord(c) == 127 for c in v):
        fail(422, title + ' must contain visible characters within the size limit')
    return v


def description(value):
    if not isinstance(value, str) or len(value) > 1600 or any(ord(c) < 32 and c not in '\t\n' for c in value):
        fail(422, 'Invalid task description')
    return value.strip()


def owner(db, workspace_id, actor_id):
    _lock_workspace(db, workspace_id)
    w = db.get(m.Workspace, workspace_id, populate_existing=True)
    mem = db.scalar(select(m.Membership).where(m.Membership.workspace_id == workspace_id,
        m.Membership.user_id == actor_id).execution_options(populate_existing=True))
    if not mem or mem.role != 'owner':
        fail(403, 'Current company owner authority required for HR records')
    if not w or w.state != 'active':
        fail(409, 'Company is not active')
    return w, mem


def member(db, w, member_id, active=False):
    record = db.get(m.Membership, member_id, populate_existing=True) if member_id else None
    if record is None or record.workspace_id != w or (active and record.role not in ('owner', 'viewer')):
        fail(404, 'Company member is unavailable')
    return record


def employee(db, w, identifier):
    record = db.get(m.HumanEmployee, identifier, populate_existing=True)
    if record is None or record.workspace_id != w:
        fail(404, 'Human employee not found in company')
    return record


def task(db, w, identifier):
    record = db.get(m.HumanTask, identifier, populate_existing=True)
    if record is None or record.workspace_id != w:
        fail(404, 'Human task not found in company')
    e = employee(db, w, record.employee_id)
    if e.workspace_id != record.workspace_id:
        fail(409, 'Human task ownership requires review')
    if record.project_id:
        p = db.get(m.Project, record.project_id)
        if p is None or p.workspace_id != w:
            fail(409, 'Human task has a foreign project reference')
    return record, e


def exact(record, revision):
    if type(revision) is not int or record.revision != revision:
        fail(409, 'Human workforce record revision changed; refresh the exact review')


def count(db, entity, workspace_id):
    return db.scalar(select(func.count()).select_from(entity).where(entity.workspace_id == workspace_id)) or 0


def _receipts(db, e):
    rows = db.scalars(select(m.HumanReceipt).where(m.HumanReceipt.employee_id == e.id,
        m.HumanReceipt.workspace_id == e.workspace_id)
        .order_by(m.HumanReceipt.sequence).limit(LIMITS['receipts_per_employee'] + 1)).all()
    if len(rows) > LIMITS['receipts_per_employee']:
        fail(409, 'Human workforce evidence capacity exceeded')
    previous = None
    for n, r in enumerate(rows, 1):
        envelope = {'workspace_id': e.workspace_id, 'employee_id': e.id,
            'actor_id': r.actor_id, 'sequence': r.sequence,
            'kind': r.kind, 'payload': r.payload,
            'previous_digest': r.previous_digest, 'created_at': iso(r.created_at)}
        if r.sequence != n or r.previous_digest != previous or canonical_hash(envelope) != r.digest:
            fail(409, 'Human workforce history integrity mismatch')
        previous = r.digest
    if e.receipt_sequence != len(rows) or e.receipt_hash != previous:
        fail(409, 'Human workforce evidence head requires inspection')
    return rows


def record(db, w, e, actor_id, kind, payload, *, critical=False):
    # Payloads contain only opaque IDs, revision and states. No employee names,
    # task bodies, account emails or secrets enter the permanent evidence chain.
    if any(key in payload for key in ('full_name', 'name', 'email', 'title', 'description')):
        fail(500, 'Sensitive profile data cannot be written to the evidence chain')
    rows = _receipts(db, e)
    if len(rows) >= LIMITS['receipts_per_employee']:
        # Emergency account revocation must still be possible if audit storage
        # reached capacity; the global company membership receipt is authoritative.
        if not critical:
            fail(409, 'Human workforce evidence capacity reached')
        audit(db, w.id, actor_id, 'human_workforce.emergency_control',
              {'employee_id': e.id, 'kind': kind, 'revision': e.revision})
        w.human_revision += 1
        return None
    at = m.now()
    envelope = {'workspace_id': w.id, 'employee_id': e.id, 'actor_id': actor_id,
        'sequence': e.receipt_sequence + 1, 'kind': kind, 'payload': payload,
        'previous_digest': e.receipt_hash, 'created_at': iso(at)}
    h = canonical_hash(envelope)
    db.add(m.HumanReceipt(workspace_id=w.id, employee_id=e.id, actor_id=actor_id,
        sequence=envelope['sequence'], kind=kind, payload=payload,
        previous_digest=e.receipt_hash, digest=h, created_at=at))
    e.receipt_sequence += 1
    e.receipt_hash = h
    w.human_revision += 1
    audit(db, w.id, actor_id, 'human_workforce.' + kind,
        {'employee_id': e.id, 'employee_number': e.employee_number,
         'revision': e.revision, 'receipt_digest': h})
    db.flush()
    return h


def _employee_view(db, e, *, detail=False, owner_access=False):
    mem = member(db, e.workspace_id, e.member_id) if e.member_id else None
    role = mem.role if mem else None
    pos = db.scalar(select(m.OrgAssignment).where(m.OrgAssignment.workspace_id == e.workspace_id,
        m.OrgAssignment.member_id == e.member_id)) if mem else None
    if pos and pos.workspace_id != e.workspace_id:
        fail(409, 'Foreign organizational position reference')
    result = {'id': e.id, 'workspace_id': e.workspace_id, 'employee_number': e.employee_number,
        'name': e.full_name, 'state': e.state, 'revision': e.revision,
        'member_id': e.member_id, 'member_role': role,
        'account_access': bool(e.state == 'active' and role in ('owner', 'viewer')),
        'position': {'id': pos.id, 'title': pos.title,
                     'department_id': pos.department_id, 'role_id': pos.role_id,
                     'state': pos.state} if pos and pos.state == 'active' else None,
        'created_at': iso(e.created_at), 'onboarded_at': iso(e.onboarded_at),
        'offboarded_at': iso(e.offboarded_at), 'redacted_at': iso(e.redacted_at),
        'authority_cutoff': iso(e.authority_cutoff)}
    if detail:
        rows = db.scalars(select(m.HumanTask).where(m.HumanTask.workspace_id == e.workspace_id,
            m.HumanTask.employee_id == e.id).order_by(m.HumanTask.created_at.desc(),m.HumanTask.id.desc())
            .limit(LIMITS['task_page'] + 1)).all()
        if len(rows) > LIMITS['task_page']:
            result['tasks_truncated'] = True
        result['tasks'] = [task_view(t) for t in rows[:LIMITS['task_page']]]
        if owner_access:
            history = _receipts(db, e)
            result.update(receipt_head=e.receipt_hash, receipt_sequence=e.receipt_sequence,
                history=[{'sequence': r.sequence, 'kind': r.kind, 'payload': r.payload,
                          'digest': r.digest, 'previous_digest': r.previous_digest,
                          'created_at': iso(r.created_at)} for r in history[-LIMITS['history_page']:]])
    return result


def task_view(t):
    return {'id': t.id, 'workspace_id': t.workspace_id, 'employee_id': t.employee_id,
            'project_id': t.project_id, 'title': t.title, 'description': t.description,
            'state': t.state, 'revision': t.revision,
            'created_at': iso(t.created_at), 'updated_at': iso(t.updated_at),
            'submitted_at': iso(t.submitted_at), 'completed_at': iso(t.completed_at)}


def staff_for(db, w, actor_id):
    mem = db.scalar(select(m.Membership).where(m.Membership.workspace_id == w,
        m.Membership.user_id == actor_id, m.Membership.role.in_(('owner', 'viewer'))))
    if not mem:
        fail(403, 'Current company membership required')
    e = db.scalar(select(m.HumanEmployee).where(m.HumanEmployee.workspace_id == w,
        m.HumanEmployee.member_id == mem.id))
    return mem, e


def inventory(db, w, actor_id):
    mem, own = staff_for(db, w, actor_id)
    if mem.role == 'owner':
        rows = db.scalars(select(m.HumanEmployee).where(m.HumanEmployee.workspace_id == w)
            .order_by(m.HumanEmployee.employee_number).limit(LIMITS['employees'] + 1)).all()
        if len(rows) > LIMITS['employees']:
            fail(409, 'Human workforce inventory bound exceeded')
        members = db.scalars(select(m.Membership).where(m.Membership.workspace_id == w,
            m.Membership.role.in_(('owner', 'viewer'))).limit(101)).all()
        return {'workspace_id': w, 'role': 'owner',
                'employees': [_employee_view(db, e) for e in rows],
                'members': [{'id': mem.id, 'role': mem.role, 'current_user': mem.user_id == actor_id,
                    'label': db.get(m.User, mem.user_id).email} for mem in members],
                'policy': dict(LIMITS),
                'authority_boundary': 'Human workforce titles, tasks and positions do not grant AI, model, tools, billing or protected approvals.'}
    return {'workspace_id': w, 'role': 'viewer',
            'employees': [_employee_view(db, own)] if own else [], 'members': [],
            'policy': dict(LIMITS),
            'authority_boundary': 'Only tasks assigned to the current linked employee are visible.'}


def detail(db, w, actor_id, identifier):
    mem, own = staff_for(db, w, actor_id)
    e = employee(db, w, identifier)
    if mem.role != 'owner' and (not own or own.id != e.id):
        fail(404, 'Human employee not found in company')
    return _employee_view(db, e, detail=True, owner_access=mem.role == 'owner')


def _bound_member(db, w, member_id):
    if not member_id:
        return None
    mem = member(db, w, member_id, active=True)
    if db.scalar(select(m.HumanEmployee.id).where(m.HumanEmployee.workspace_id == w,
        m.HumanEmployee.member_id == mem.id).limit(1)):
        fail(409, 'Company member is already linked to a different human employee')
    return mem


def create(db, w, actor, data):
    company, _ = owner(db, w, actor)
    if count(db, m.HumanEmployee, w) >= LIMITS['employees']:
        fail(409, 'Human employee capacity reached')
    name = cleaned(data['full_name'])
    mem = _bound_member(db, w, data.get('member_id'))
    # Company creator reserves employee number 1. Owner must explicitly add a
    # named profile; no hardcoded person, email or seeded HR record is created.
    founder = bool(mem and mem.user_id == company.created_by)
    if founder and not db.scalar(select(m.HumanEmployee.id).where(m.HumanEmployee.workspace_id == w,
            m.HumanEmployee.employee_number == 1).limit(1)):
        number = 1
    else:
        number = max(company.human_number_counter, 1) + 1
        company.human_number_counter = number
    e = m.HumanEmployee(workspace_id=w, employee_number=number,
        full_name=name, member_id=mem.id if mem else None)
    db.add(e); db.flush()
    record(db, company, e, actor, 'created', {'employee_number':number,
        'linked_member_id':e.member_id, 'state':'draft'})
    return _employee_view(db, e, detail=True, owner_access=True)


def link(db, w, actor, identifier, data):
    company, _ = owner(db, w, actor)
    e = employee(db, w, identifier); exact(e, data['revision'])
    if e.state == 'offboarded' or e.redacted_at or e.member_id:
        fail(409, 'Member links are one-time and cannot be replaced or revived on this identity')
    mem = _bound_member(db, w, data['member_id'])
    e.member_id = mem.id
    e.revision += 1; e.updated_at = m.now()
    record(db, company, e, actor, 'member_linked', {'member_id': mem.id, 'revision':e.revision})
    return _employee_view(db, e, detail=True, owner_access=True)


def rename(db, w, actor, identifier, data):
    company, _ = owner(db, w, actor)
    e = employee(db, w, identifier); exact(e, data['revision'])
    if e.state == 'offboarded' or e.redacted_at:
        fail(409, 'Historical identity cannot be renamed after offboarding')
    name = cleaned(data['full_name'])
    if name == e.full_name:
        fail(409, 'No identity change to record')
    cleaned(data['reason'], 'Correction rationale', 240)
    e.full_name = name; e.revision += 1; e.updated_at = m.now()
    record(db, company, e, actor, 'name_corrected', {'revision':e.revision, 'identity_id':e.id})
    return _employee_view(db, e, detail=True, owner_access=True)


def _retire_position(db, company, e, actor):
    if not e.member_id:
        return
    pos = db.scalar(select(m.OrgAssignment).where(m.OrgAssignment.workspace_id == company.id,
        m.OrgAssignment.member_id == e.member_id))
    if not pos or pos.state != 'active':
        return
    children = db.scalars(select(m.OrgAssignment).where(m.OrgAssignment.workspace_id == company.id,
        m.OrgAssignment.reports_to_id == pos.id, m.OrgAssignment.state == 'active').limit(org.LIMITS['assignments'] + 1)).all()
    if len(children) > org.LIMITS['assignments']:
        fail(409, 'Organizational reporting capacity exceeded')
    for child in children:
        child.reports_to_id = None; child.revision += 1; child.updated_at = m.now()
        org.receipt(db, company, actor, 'assignment.reporting_detached',
            {'id': child.id, 'removed_manager_id': pos.id, 'revision':child.revision})
    pos.state = 'retired'; pos.revision += 1; pos.updated_at = m.now()
    org.receipt(db, company, actor, 'assignment.offboarded',
        {'id': pos.id, 'revision':pos.revision, 'employee_id':e.id})


def _freeze_tasks(db, company, e, actor):
    rows = db.scalars(select(m.HumanTask).where(m.HumanTask.workspace_id == company.id,
        m.HumanTask.employee_id == e.id, m.HumanTask.state.in_(tuple(ACTIVE_TASKS)))
        .limit(LIMITS['tasks'] + 1)).all()
    if len(rows) > LIMITS['tasks']:
        fail(409, 'Human task capacity exceeded during employee suspension')
    for t in rows:
        t.state = 'blocked'; t.revision += 1; t.updated_at = m.now()
    if rows:
        # One bounded metadata receipt covers the complete set of affected task
        # identities and post-freeze revisions. Per-task receipts could exhaust
        # the finite history before emergency account offboarding completed.
        digest = canonical_hash(sorted((t.id, t.revision) for t in rows))
        record(db, company, e, actor, 'tasks_blocked_on_exit',
            {'count':len(rows), 'task_revisions_digest':digest}, critical=True)
    return len(rows)


def transition(db, w, actor, identifier, data, action):
    company, _ = owner(db, w, actor)
    e = employee(db, w, identifier); exact(e, data['revision'])
    cleaned(data['reason'], 'Owner review rationale', 240)
    if e.redacted_at or e.state == 'offboarded':
        fail(409, 'Offboarded or redacted records cannot be reactivated')
    if action == 'activate':
        if e.state not in ('draft', 'suspended'):
            fail(409, 'Activation requires an exact draft or suspended identity')
        # Activating a person never restores a revoked login membership or org role.
        e.state = 'active'; e.onboarded_at = e.onboarded_at or m.now()
    elif action in ('suspend', 'offboard'):
        if e.state not in ('draft', 'active', 'suspended'):
            fail(409, 'Employee cannot enter this lifecycle state')
        if e.state == 'suspended' and action == 'suspend':
            fail(409, 'Employee is already suspended')
        mem = member(db, w, e.member_id) if e.member_id else None
        if mem and mem.role in ('owner', 'viewer'):
            company_engine.change_member(db, w, actor, mem.id, {'revision':company.revision,
                'member_revision':mem.revision, 'role':'revoked'})
        _retire_position(db, company, e, actor)
        blocked = _freeze_tasks(db, company, e, actor)
        e.authority_cutoff = m.now()
        e.state = 'offboarded' if action == 'offboard' else 'suspended'
        if action == 'offboard':
            e.offboarded_at = m.now()
    else:
        fail(422, 'Unknown human employee transition')
    e.revision += 1; e.updated_at = m.now()
    payload = {'revision':e.revision, 'state':e.state}
    if action != 'activate':
        payload.update(blocked_tasks=blocked, login_revoked=bool(mem and mem.role == 'revoked'))
    record(db, company, e, actor, action, payload, critical=action in ('suspend', 'offboard'))
    return _employee_view(db, e, detail=True, owner_access=True)


def new_task(db, w, actor, data):
    company, _ = owner(db, w, actor)
    if count(db, m.HumanTask, w) >= LIMITS['tasks']:
        fail(409, 'Human task capacity reached')
    e = employee(db, w, data['employee_id'])
    if e.state != 'active':
        fail(409, 'Human tasks require an active employee')
    if data['project_id']:
        project = db.get(m.Project, data['project_id'])
        if project is None or project.workspace_id != w:
            fail(404, 'Company project not found')
    t = m.HumanTask(workspace_id=w, employee_id=e.id, project_id=data['project_id'],
        title=cleaned(data['title'], 'Task title'),
        description=description(data['description']), created_by=actor)
    db.add(t); db.flush()
    record(db, company, e, actor, 'task_assigned',
        {'task_id':t.id, 'project_id':t.project_id, 'task_revision':t.revision})
    return task_view(t)


def modify_task(db, w, actor, identifier, data):
    _lock_workspace(db, w)
    company = db.get(m.Workspace, w, populate_existing=True)
    if company is None or company.state != 'active':
        fail(409, 'Company is not active')
    mem, current_employee = staff_for(db, w, actor)
    t, e = task(db, w, identifier)
    if mem.role != 'owner' and (not current_employee or current_employee.id != t.employee_id):
        fail(404, 'Human task not found in this employee scope')
    exact(t, data['revision'])
    desired = data['state']
    if desired not in TASK_STATES:
        fail(422, 'Unknown task state')
    if t.state == desired:
        fail(409, 'No task transition to record')
    if mem.role == 'owner':
        valid = {'assigned':{'blocked','cancelled'}, 'in_progress':{'blocked','cancelled'},
            'submitted':{'completed','blocked','cancelled'}, 'blocked':{'assigned','cancelled'},
            'completed':set(), 'cancelled':set()}
        if desired not in valid.get(t.state, set()):
            fail(409, 'Owner must review a submitted task before accepting completion')
        if desired in ('assigned','completed') and e.state != 'active':
            fail(409, 'Cannot restart or accept tasks for a suspended employee')
    else:
        if e.state != 'active' or not e.member_id or mem.id != e.member_id or mem.role == 'revoked':
            fail(403, 'Current active human employee required')
        valid = {'assigned':{'in_progress','submitted','blocked'},
                 'in_progress':{'submitted','blocked'}}
        if desired not in valid.get(t.state, set()):
            fail(403, 'Human employees can report progress, not approve completion or reopen tasks')
    t.state = desired; t.revision += 1; t.updated_at = m.now()
    if desired == 'submitted': t.submitted_at = m.now()
    if desired == 'completed': t.completed_at = m.now()
    record(db, company, e, actor, 'task_' + desired,
        {'task_id': t.id, 'task_revision':t.revision, 'state':desired})
    return task_view(t)


def redact(db, w, actor, identifier, data):
    company, _ = owner(db, w, actor)
    e = employee(db, w, identifier); exact(e, data['revision'])
    if e.state != 'offboarded' or e.redacted_at:
        fail(409, 'Only an unredacted offboarded employee is eligible')
    if data['confirm_employee_id'] != e.id or data['confirm_employee_number'] != e.employee_number:
        fail(409, 'Exact employee identity review required for irreversible redaction')
    cleaned(data['reason'], 'Redaction review rationale', 240)
    e.full_name = 'Redacted employee ' + str(e.employee_number)
    e.redacted_at = m.now(); e.revision += 1; e.updated_at = m.now()
    rows = db.scalars(select(m.HumanTask).where(m.HumanTask.workspace_id == w,
        m.HumanTask.employee_id == e.id).limit(LIMITS['tasks'] + 1)).all()
    if len(rows) > LIMITS['tasks']: fail(409, 'Task history capacity exceeded')
    for t in rows:
        t.title = 'Redacted task'; t.description = ''
        t.revision += 1; t.updated_at = m.now()
    record(db, company, e, actor, 'redacted',
        {'employee_id':e.id, 'revision':e.revision, 'redacted_tasks':len(rows)}, critical=True)
    return _employee_view(db, e, detail=True, owner_access=True)


def metadata_export(db, w, actor, revision, company_id):
    company, _ = owner(db, w, actor)
    if company_id != w or type(revision) is not int or company.human_revision != revision:
        fail(409, 'Human workforce export must confirm exact company and revision')
    rows = db.scalars(select(m.HumanEmployee).where(m.HumanEmployee.workspace_id == w)
        .order_by(m.HumanEmployee.employee_number).limit(LIMITS['employees'] + 1)).all()
    if len(rows) > LIMITS['employees']: fail(409, 'Human workforce export capacity exceeded')
    items = []
    for e in rows:
        assigned = count_tasks(db, e, 'assigned') + count_tasks(db, e, 'in_progress') + count_tasks(db, e, 'submitted')
        items.append({'id':e.id,'employee_number':e.employee_number,'state':e.state,
            'member_linked':bool(e.member_id), 'active_task_count':assigned,
            'redacted':bool(e.redacted_at), 'receipt_head':e.receipt_hash})
    return {'company_id':w,'revision':company.human_revision, 'kind':'reviewed_hr_metadata_only',
        'contains_private_names':False, 'contains_emails':False,
        'contains_task_text':False,'restorable_backup':False,'employees':items}


def count_tasks(db, e, state):
    return db.scalar(select(func.count()).select_from(m.HumanTask).where(
        m.HumanTask.workspace_id == e.workspace_id, m.HumanTask.employee_id == e.id,
        m.HumanTask.state == state)) or 0
