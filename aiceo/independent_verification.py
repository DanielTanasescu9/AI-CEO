"""Milestone 57: evidence-bound independent quality reviews of completed AI runs.

Verification is an additional label, never a rewrite of native run status or
an authorization to execute, publish, spend, contact or deploy. Machine checks
are deterministic and intentionally bounded; a reviewer still evaluates task
quality, and none of these checks proves factual correctness or safety.
"""
from hashlib import sha256
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from .services import audit
from .workflows import canonical_hash
from .company_authority import lock as company_lock, owner_http

MAX_CASES = 1500
MAX_CHECKS = 3000
MAX_RECEIPTS = 9000
MAX_CRITERIA = 8
EVALUATOR_VERSION = 'fixed-run-evaluator-v1'
CHECK_TYPES = ('run_completed', 'output_min_chars', 'output_contains', 'output_sha256', 'no_error')


def fail(status, message):
    raise HTTPException(status, message)


def canonical_id(value):
    try:
        if str(UUID(value)) == value:
            return value
    except (TypeError, ValueError, AttributeError):
        pass
    fail(422, 'Canonical UUID required')


def stamp(value):
    if value is None:
        return None
    from datetime import timezone
    return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()


def owner(db, wid, actor, lock=False):
    if lock:
        company_lock(db, wid)
    owner_http(db, wid, actor)
    return db.get(m.Workspace, wid, populate_existing=True)


def member(db, wid, uid):
    r = db.scalar(select(m.Membership).where(m.Membership.workspace_id == wid,
        m.Membership.user_id == uid).execution_options(populate_existing=True))
    if not r or r.role != 'owner':
        fail(403, 'An active independent company owner is required')
    return r


def source(db, wid, source_id):
    """Re-read the canonical run; never trust a submitted output or status."""
    canonical_id(source_id)
    r = db.get(m.Run, source_id, populate_existing=True)
    if r is None or r.workspace_id != wid:
        fail(404, 'AI run not found in this company')
    # Exclude content from audit receipts. The digest includes exact text hashes
    # and lifecycle fields; alteration invalidates any issued attestation.
    raw = {'run_id':r.id,'workspace_id':r.workspace_id,'project_id':r.project_id,
           'agent_id':r.agent_id,'provider_id':r.provider_id,'actor_id':r.actor_id,
           'kind':r.kind,'objective_sha256':sha256(r.objective.encode()).hexdigest(),
           'status':r.status,'output_sha256':sha256((r.output or '').encode()).hexdigest(),
           'output_present':r.output is not None, 'error_sha256':sha256((r.error or '').encode()).hexdigest(),
           'error_present':r.error is not None,'created_at':stamp(r.created_at),
           'finished_at':stamp(r.finished_at)}
    return r, canonical_hash(raw)


def validate_criteria(criteria):
    if not isinstance(criteria, list) or not 2 <= len(criteria) <= MAX_CRITERIA:
        fail(422, 'Require 2–8 immutable typed acceptance criteria')
    names = []
    for i, item in enumerate(criteria):
        if not isinstance(item, dict) or set(item) != {'kind', 'expected'} or item['kind'] not in CHECK_TYPES:
            fail(422, 'Unsupported acceptance criterion or extra fields')
        kind, expected = item['kind'], item['expected']
        if kind in {'run_completed', 'no_error'} and expected is not True:
            fail(422, 'Run lifecycle checks require expected=true')
        if kind == 'output_min_chars' and (type(expected) is not int or not 1 <= expected <= 100000):
            fail(422, 'Minimum output length must be 1–100000 characters')
        if kind == 'output_contains' and (type(expected) is not str or not 3 <= len(expected) <= 160 or expected.strip() != expected):
            fail(422, 'Literal expectation must be 3–160 nonpadding characters')
        if kind == 'output_sha256' and (type(expected) is not str or len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected)):
            fail(422, 'Expected output hash must be lowercase SHA-256')
        names.append(kind)
    if names.count('run_completed') != 1 or not any(x in names for x in ('output_min_chars','output_contains','output_sha256')):
        fail(422, 'Require run_completed and a substantive output assertion')
    if len(set((x['kind'],str(x['expected'])) for x in criteria)) != len(criteria):
        fail(422, 'Repeated identical criteria are not independent checks')
    return criteria


def check_results(r, criteria):
    results = []
    for item in criteria:
        kind, expected = item['kind'], item['expected']
        if kind == 'run_completed':
            passed = r.status == 'completed' and r.finished_at is not None and r.output is not None and r.error is None
        elif kind == 'no_error':
            passed = r.error is None
        elif kind == 'output_min_chars':
            passed = r.output is not None and len(r.output) >= expected
        elif kind == 'output_contains':
            passed = r.output is not None and expected in r.output
        elif kind == 'output_sha256':
            passed = r.output is not None and sha256(r.output.encode()).hexdigest() == expected
        else:
            fail(409, 'Stored acceptance contract is invalid')
        # Do not echo arbitrary output text (including literal expectations) into
        # the immutable audit log. The owner can inspect the reviewed contract.
        results.append({'index':len(results), 'kind':kind, 'passed':bool(passed)})
    return results


def case_state(case):
    return {'id':case.id,'workspace_id':case.workspace_id,'creator_id':case.creator_id,
        'subject_kind':case.subject_kind,'subject_id':case.subject_id,
        'subject_actor_id':case.subject_actor_id,'source_digest':case.source_digest,
        'criteria_digest':case.criteria_digest,'state':case.state,'revision':case.revision,
        'generation':case.generation,'check_id':case.check_id,'reviewer_id':case.reviewer_id,
        'reviewer_membership_revision':case.reviewer_membership_revision,
        'review_note':case.review_note}


def check_state(c):
    return {'id':c.id,'workspace_id':c.workspace_id,'case_id':c.case_id,
        'generation':c.generation,'executor_id':c.executor_id,
        'executor_membership_revision':c.executor_membership_revision,
        'source_digest':c.source_digest,'criteria_digest':c.criteria_digest,
        'results':c.results,'passed':c.passed,'created_at':stamp(c.created_at)}


def check_log(db,w):
    receipts = db.scalars(select(m.VerificationReceipt).where(m.VerificationReceipt.workspace_id == w.id)
        .order_by(m.VerificationReceipt.seq).limit(MAX_RECEIPTS+1)).all()
    if len(receipts) > MAX_RECEIPTS:
        fail(409, 'Verification receipt limit reached')
    prev = None
    for n, r in enumerate(receipts,1):
        body = {'company':w.id,'seq':n,'actor':r.actor_id,'kind':r.kind,
            'payload':r.payload,'previous':r.previous_digest,'at':stamp(r.created_at)}
        if r.seq != n or r.previous_digest != prev or canonical_hash(body) != r.digest:
            fail(409, 'Verification audit chain mismatch')
        prev = r.digest
    if w.verification_sequence != len(receipts) or w.verification_digest != prev:
        fail(409, 'Verification audit head mismatch')
    return receipts


def all_cases(db,w,receipts=None):
    receipts = receipts if receipts is not None else check_log(db,w)
    cases = db.scalars(select(m.VerificationCase).where(m.VerificationCase.workspace_id == w.id)
        .order_by(m.VerificationCase.created_at,m.VerificationCase.id).limit(MAX_CASES+1)).all()
    checks = db.scalars(select(m.VerificationCheck).where(m.VerificationCheck.workspace_id == w.id)
        .order_by(m.VerificationCheck.created_at,m.VerificationCheck.id).limit(MAX_CHECKS+1)).all()
    if len(cases)>MAX_CASES or len(checks)>MAX_CHECKS:
        fail(409,'Verification evidence capacity reached')
    snapshots,openings,check_receipts = {},{},{}
    for receipt in receipts:
        payload=receipt.payload
        if not isinstance(payload,dict) or not isinstance(payload.get('case_id'),str):
            fail(409,'Verification audit has invalid payload')
        cid=payload['case_id']
        if receipt.kind=='case.opened':
            openings[cid]=openings.get(cid,0)+1
        if receipt.kind=='checks.executed':
            check_receipts[payload.get('check_id')] = payload.get('check_digest')
        snapshots[cid]=payload.get('case_digest')
    if len(cases)!=len(openings) or any(v!=1 for v in openings.values()) or set(openings)!={x.id for x in cases}:
        fail(409,'Verification cases differ from audit creation records')
    if len(checks)!=len(check_receipts) or any(check_receipts.get(c.id)!=canonical_hash(check_state(c)) or c.digest!=canonical_hash(check_state(c)) for c in checks):
        fail(409,'Verification check evidence differs from audit records')
    by_id={c.id:c for c in checks}
    for c in cases:
        if snapshots.get(c.id)!=canonical_hash(case_state(c)):
            fail(409,'Verification case differs from latest signed-by-hash audit state')
        if canonical_hash(c.criteria)!=c.criteria_digest:
            fail(409,'Immutable acceptance criteria changed')
        if c.subject_kind!='run' or c.generation<1 or c.revision<0 or c.state not in ('pending','rejected','verified'):
            fail(409,'Unsupported verification case state')
        if c.check_id is not None:
            x=by_id.get(c.check_id)
            if not x or x.case_id!=c.id or x.generation!=c.generation or x.source_digest!=c.source_digest or x.criteria_digest!=c.criteria_digest:
                fail(409,'Verification case references invalid check evidence')
        if c.state=='verified' and (not c.check_id or not c.reviewer_id):
            fail(409,'Verification completion lacks an independent reviewer')
    return cases,checks


def receipt(db,w,actor,kind,case,extra=None):
    check_log(db,w)
    if w.verification_sequence>=MAX_RECEIPTS:
        fail(409,'Verification audit capacity reached')
    at=m.now();seq=w.verification_sequence+1
    p={'case_id':case.id,'case_digest':canonical_hash(case_state(case)),**(extra or {})}
    body={'company':w.id,'seq':seq,'actor':actor,'kind':kind,
          'payload':p,'previous':w.verification_digest,'at':stamp(at)}
    digest=canonical_hash(body)
    db.add(m.VerificationReceipt(workspace_id=w.id,actor_id=actor,seq=seq,kind=kind,
        payload=p,previous_digest=w.verification_digest,digest=digest,created_at=at))
    w.verification_sequence=seq;w.verification_digest=digest;w.verification_revision+=1
    audit(db,w.id,actor,'independent_verification.'+kind,
        {'case_id':case.id,'audit_sha256':digest,'sequence':seq})
    db.flush()


def current_case(db,w,cid,receipts=None):
    cases,_=all_cases(db,w,receipts)
    item=next((x for x in cases if x.id==cid),None)
    if not item:
        fail(404,'Verification case not found in selected company')
    return item


def view_case(db,w,case, include_checks=False):
    r,current=source(db,w.id,case.subject_id)
    checked=None
    if case.check_id:
        c=db.get(m.VerificationCheck,case.check_id)
        checked={'id':c.id,'generation':c.generation,'executor_id':c.executor_id,
            'passed':c.passed,'results':c.results,'digest':c.digest,
            'source_digest':c.source_digest,'created_at':stamp(c.created_at)}
    reason='not_reviewed'
    attested=False
    if case.state=='verified':
        rev=db.scalar(select(m.Membership).where(m.Membership.workspace_id==w.id,
            m.Membership.user_id==case.reviewer_id).execution_options(populate_existing=True))
        same=(case.source_digest==current)
        check=db.get(m.VerificationCheck,case.check_id)
        sound=(check is not None and check.passed and check.executor_id==case.reviewer_id and
            check.executor_membership_revision==case.reviewer_membership_revision and
            check.source_digest==case.source_digest and check.criteria_digest==case.criteria_digest)
        independent=case.reviewer_id not in {case.creator_id,case.subject_actor_id}
        eligible=rev is not None and rev.role=='owner' and rev.revision==case.reviewer_membership_revision
        attested=bool(same and sound and independent and eligible)
        reason=('current_independently_reviewed' if attested else
                'source_changed' if not same else 'reviewer_authority_changed' if not eligible else 'evidence_invalid')
    return {'id':case.id,'subject_kind':case.subject_kind,'subject_id':case.subject_id,
        'creator_id':case.creator_id,'subject_actor_id':case.subject_actor_id,
        'source_digest':case.source_digest,'current_source_digest':current,
        'source_current':case.source_digest==current,'criteria':case.criteria,
        'criteria_digest':case.criteria_digest,'state':case.state,
        'revision':case.revision,'generation':case.generation,'reviewer_id':case.reviewer_id,
        'review_note':case.review_note,'created_at':stamp(case.created_at),
        'updated_at':stamp(case.updated_at), 'check':checked,
        'attestation':{'verified':attested,'reason':reason,
            'meaning':'Independent owner-reviewed fixed acceptance checks, not independent factual correctness or authority to act'},
        'run':{'id':r.id,'project_id':r.project_id,'status':r.status,
            'output_length':len(r.output or ''),'finished_at':stamp(r.finished_at)} if include_checks else None}


def dashboard(db,wid,actor):
    w=owner(db,wid,actor)
    cases,_=all_cases(db,w)
    return {'company_id':wid,'cases':[view_case(db,w,x) for x in cases[-200:]],
        'audit':{'count':w.verification_sequence,'head':w.verification_digest},
        'limits':{'source_kinds':['run'],'executor':'fixed_checks_only',
            'reviewer_must_differ_from_requester_and_source_actor':True,
            'verified_source_mutation_fails_closed':True,
            'legacy_run_status_is_not_a_verification':True,
            'arbitrary_scripts_or_shell_tests':False,'automatic_external_actions':False}}


def detail(db,wid,actor,cid):
    w=owner(db,wid,actor);c=current_case(db,w,cid)
    obj=view_case(db,w,c,include_checks=True)
    # No raw output in the audit: authenticated owners must fetch the original
    # run using existing purpose-scoped endpoints if full content is needed.
    return obj


def new_case(db,wid,actor,spec):
    w=owner(db,wid,actor,lock=True)
    cases,_=all_cases(db,w)
    if len(cases)>=MAX_CASES:fail(409,'Verification case capacity reached')
    prior=next((c for c in cases if c.request_key==spec['request_key']),None)
    r,digest=source(db,wid,spec['source_id'])
    if r.status != 'completed' or not r.output or r.finished_at is None or r.error is not None:
        fail(409, 'Only completed AI runs with a nonempty output and no runtime error may enter independent verification')
    criteria=validate_criteria(spec['criteria'])
    if prior:
        if (prior.subject_id==r.id and prior.criteria_digest==canonical_hash(criteria) and prior.creator_id==actor):
            return view_case(db,w,prior)
        fail(409,'Verification request key conflicts with an earlier case')
    case=m.VerificationCase(id=m.uid(),workspace_id=wid,creator_id=actor,
        request_key=spec['request_key'],subject_kind='run',subject_id=r.id,
        subject_actor_id=r.actor_id,source_digest=digest,criteria=criteria,
        criteria_digest=canonical_hash(criteria),state='pending',revision=0,generation=1)
    db.add(case);db.flush();receipt(db,w,actor,'case.opened',case)
    return view_case(db,w,case)


def independent_owner(db,wid,actor,case):
    eligible=member(db,wid,actor)
    if actor in (case.creator_id,case.subject_actor_id):
        fail(403,'Verification reviewer must differ from the case author and run initiator')
    return eligible


def execute_checks(db,wid,actor,cid,revision):
    w=owner(db,wid,actor,lock=True)
    c=current_case(db,w,cid)
    current=independent_owner(db,wid,actor,c)
    if c.revision!=revision or c.state!='pending' or c.check_id:
        fail(409,'Verification must be pending and unchecked at the current revision')
    r,snapshot=source(db,wid,c.subject_id)
    if snapshot!=c.source_digest or r.actor_id!=c.subject_actor_id:
        fail(409,'Run source changed; original author must request rework before checking')
    results=check_results(r,validate_criteria(c.criteria))
    at=m.now()
    check=m.VerificationCheck(id=m.uid(),workspace_id=wid,case_id=c.id,
        generation=c.generation,executor_id=actor,executor_membership_revision=current.revision,
        source_digest=c.source_digest,criteria_digest=c.criteria_digest,
        results=results,passed=all(x['passed'] for x in results),created_at=at)
    check.digest=canonical_hash(check_state(check))
    db.add(check);db.flush()
    c.check_id=check.id;c.revision+=1;c.updated_at=at
    receipt(db,w,actor,'checks.executed',c,{'check_id':check.id,'check_digest':check.digest,
        'all_passed':check.passed})
    return view_case(db,w,c,include_checks=True)


def review(db,wid,actor,cid,revision,decision,reason):
    w=owner(db,wid,actor,lock=True);c=current_case(db,w,cid)
    mem=independent_owner(db,wid,actor,c)
    if c.state!='pending' or c.revision!=revision or not c.check_id:
        fail(409,'Run checks first; case revision or state has changed')
    check=db.get(m.VerificationCheck,c.check_id)
    if check.executor_id!=actor or check.executor_membership_revision!=mem.revision:
        fail(403,'Only the original independent check executor with current owner authority can review')
    r,source_digest=source(db,wid,c.subject_id)
    if source_digest!=c.source_digest or check.source_digest!=source_digest:
        fail(409,'Run source changed since machine verification')
    if check.criteria_digest!=c.criteria_digest or check.digest!=canonical_hash(check_state(check)):
        fail(409,'Acceptance evidence no longer matches the original contract')
    if decision=='approve' and not check.passed:
        fail(409,'Failed executable acceptance criteria cannot be approved')
    if decision=='approve' and r.actor_id in (actor,):
        fail(403,'Run initiator cannot review own output')
    if len(reason.strip())<15:
        fail(422,'A written independent inspection and decision rationale is required')
    c.state='verified' if decision=='approve' else 'rejected'
    c.reviewer_id=actor;c.reviewer_membership_revision=mem.revision
    c.review_note=reason.strip();c.revision+=1;c.updated_at=m.now()
    receipt(db,w,actor,'case.reviewed',c,{'decision':decision,'check_id':check.id,
        'check_digest':check.digest,'review_note_sha256':sha256(c.review_note.encode()).hexdigest()})
    return view_case(db,w,c,include_checks=True)


def rework(db,wid,actor,cid,revision,reason):
    w=owner(db,wid,actor,lock=True);c=current_case(db,w,cid)
    if actor!=c.creator_id:fail(403,'Only the original case author may resubmit rework')
    if c.state!='rejected' or revision!=c.revision:
        fail(409,'Only rejected cases may be resubmitted with the exact current revision')
    if len(reason.strip())<15:
        fail(422,'Explain the rework before resubmitting')
    r,current=source(db,wid,c.subject_id)
    if current==c.source_digest:
        fail(409,'Run evidence has not changed; rework must be based on different source evidence')
    if r.actor_id!=c.subject_actor_id:
        fail(409,'Run initiator changed; use a new verification case')
    c.source_digest=current;c.generation+=1;c.revision+=1
    c.check_id=None;c.reviewer_id=None;c.reviewer_membership_revision=None
    c.review_note='';c.state='pending';c.updated_at=m.now()
    receipt(db,w,actor,'case.reworked',c,{'reason_sha256':sha256(reason.strip().encode()).hexdigest()})
    return view_case(db,w,c,include_checks=True)


def gate(db,wid,actor,run_id):
    w=owner(db,wid,actor)
    source(db,wid,run_id)
    cases,_=all_cases(db,w)
    selected=[view_case(db,w,c) for c in cases if c.subject_id==run_id]
    current=[r for r in selected if r['attestation']['verified']]
    return {'company_id':wid,'source_kind':'run','source_id':run_id,
        'independently_verified':bool(current),
        'attestation_ids':[x['id'] for x in current],
        'reason':'current_attestation_found' if current else 'no_current_independent_attestation',
        'not_a_permission_to_execute':True}


def history(db,wid,actor):
    w=owner(db,wid,actor)
    records=check_log(db,w);all_cases(db,w,records)
    return {'company_id':wid,'count':len(records),'head':w.verification_digest,
        'verification':'Company-local SHA-256 chain, not externally notarized',
        'receipts':[{'seq':x.seq,'actor_id':x.actor_id,'kind':x.kind,'payload':x.payload,
            'previous_digest':x.previous_digest,'digest':x.digest,'created_at':stamp(x.created_at)} for x in records]}
