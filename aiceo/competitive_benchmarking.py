"""Milestone 63: bounded comparative benchmark evidence, not a superiority claim.

Every task/rubric is frozen. Submitted observations are **operator supplied**:
passing a deterministic check does not verify how an external agent produced it.
The separate operator CLI can measure local HTTP inference, with explicit limits.
No code path in this service calls external systems or executes arbitrary code.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from .services import audit
from .workflows import canonical_hash

MAX_CAMPAIGNS = 120
MAX_OBSERVATIONS = 2400
MAX_RECEIPTS_PER_CAMPAIGN = 100
FAIRNESS_FIELDS = ('model_id', 'permission_profile', 'budget_cap_micro_usd', 'environment_profile', 'tool_profile')


def error(code: int, msg: str):
    raise HTTPException(code, msg)


def iso(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def score_text(output: str, checks: list[dict], succeeded: bool = True) -> list[dict]:
    """Fixed deterministic rubric; no regex, code, LLM judgement or network."""
    if not isinstance(output, str) or len(output) > 8000:
        raise ValueError('Benchmark output must be text no longer than 8000 characters')
    if not isinstance(checks, list) or not 1 <= len(checks) <= 8:
        raise ValueError('Benchmark checks must contain 1–8 fixed tests')
    results = []
    for i, check in enumerate(checks):
        kind = check['kind']
        expected = check.get('expected')
        passed = False
        if succeeded:
            if kind == 'exact_text':
                passed = output == expected
            elif kind == 'contains_literal':
                passed = expected in output
            elif kind == 'json_valid':
                try:
                    json.loads(output)
                    passed = True
                except (ValueError, TypeError):
                    pass
            elif kind == 'json_field_equals':
                try:
                    document = json.loads(output)
                    field = check['field']
                    passed = (isinstance(document, dict) and field in document and
                              type(document[field]) is type(expected) and document[field] == expected)
                except (ValueError, TypeError):
                    pass
            else:
                raise ValueError('Unsupported benchmark criterion')
        results.append({'index': i, 'kind': kind, 'passed': bool(passed)})
    return results


def validate_spec(spec: dict):
    tasks = spec['tasks']
    systems = spec['systems']
    tids = [x['id'] for x in tasks]
    sids = [x['id'] for x in systems]
    if len(set(tids)) != len(tids) or len(set(sids)) != len(sids):
        error(422, 'Benchmark task and system identifiers must be unique')
    if not any(s['id'] == 'ai-ceo' for s in systems):
        error(422, 'A benchmark must identify an AI-CEO system profile')
    for t in tasks:
        if not t['prompt'].strip():
            error(422, 'Benchmark prompt cannot be blank')
        for check in t['checks']:
            if check['kind'] == 'json_field_equals' and not check.get('field'):
                error(422, 'JSON equality check requires a field name')
            if check['kind'] in ('exact_text','contains_literal') and not isinstance(check.get('expected'), str):
                error(422, 'Text criterion requires a literal string')
            if check['kind'] == 'contains_literal' and not check['expected']:
                error(422, 'Literal substring may not be blank')
        score_text('', t['checks'], False)
    return spec


def get_campaign(db, wid, cid, *, lock=False):
    query = select(m.BenchmarkCampaign).where(
        m.BenchmarkCampaign.id == cid, m.BenchmarkCampaign.workspace_id == wid)
    if lock:
        query = query.with_for_update()
    row = db.scalar(query)
    if row is None:
        error(404, 'Benchmark not found in selected company')
    return row


def observations(db, campaign):
    rows = db.scalars(select(m.BenchmarkObservation).where(
        m.BenchmarkObservation.workspace_id == campaign.workspace_id,
        m.BenchmarkObservation.campaign_id == campaign.id)
        .order_by(m.BenchmarkObservation.created_at, m.BenchmarkObservation.id)
        .limit(MAX_OBSERVATIONS + 1)).all()
    if len(rows) > MAX_OBSERVATIONS:
        error(409, 'Benchmark observation limit exceeded')
    return rows


def validate_audit(db, row):
    if canonical_hash(row.spec) != row.spec_digest:
        error(409, 'Benchmark frozen task specification has changed')
    receipts = db.scalars(select(m.BenchmarkReceipt).where(
        m.BenchmarkReceipt.workspace_id == row.workspace_id,
        m.BenchmarkReceipt.campaign_id == row.id).order_by(m.BenchmarkReceipt.seq)
        .limit(MAX_RECEIPTS_PER_CAMPAIGN + 1)).all()
    previous = None
    for number, item in enumerate(receipts, 1):
        expected = {'company': row.workspace_id, 'campaign': row.id, 'seq': number,
                    'actor': item.actor_id, 'kind': item.kind, 'data': item.payload,
                    'previous': previous, 'at': iso(item.created_at)}
        if (item.seq != number or item.previous_digest != previous or
                item.digest != canonical_hash(expected)):
            error(409, 'Benchmark receipt chain mismatch')
        previous = item.digest
    if row.receipt_head != previous or row.receipt_seq != len(receipts) or row.revision != len(receipts):
        error(409, 'Benchmark receipt head/revision mismatch')
    expected_state = {'create':'draft','activate':'active','observe':'active','finalize':'final'}.get(receipts[-1].kind) if receipts else None
    if row.state != expected_state or (row.state == 'final') != (row.final_digest is not None):
        error(409, 'Benchmark state does not match signed event history')
    if row.state == 'final' and row.final_digest != receipts[-1].payload.get('comparison_digest'):
        error(409, 'Final benchmark evidence differs from finalization receipt')
    obs = observations(db, row)
    tasks = {x['id']: x for x in row.spec['tasks']}
    systems = {x['id'] for x in row.spec['systems']}
    for item in obs:
        if not isinstance(item.entry, dict) or not isinstance(item.checks, list):
            error(409, 'Benchmark observation structure invalid')
        if (item.task_id not in tasks or item.system_id not in systems or
            item.entry.get('task_id') != item.task_id or
            item.entry.get('system_id') != item.system_id or
            item.entry_digest != canonical_hash({'entry': item.entry, 'checks': item.checks}) or
            item.entry.get('status') not in ('success', 'error', 'timeout') or
            not isinstance(item.entry.get('output_text'), str) or
            item.checks != score_text(item.entry['output_text'], tasks[item.task_id]['checks'],
                                      item.entry['status'] == 'success')):
            error(409, 'Benchmark recorded observation integrity mismatch')
    # Signed observations must be present in both the record store and the audit log.
    # Otherwise a deleted row could produce a misleading complete comparison.
    signed = [r.payload for r in receipts if r.kind == 'observe']
    if len(signed) != len(obs):
        error(409, 'Benchmark observation audit count mismatch')
    actual = {item.id: item for item in obs}
    seen = set()
    for payload in signed:
        oid = payload.get('observation_id') if isinstance(payload, dict) else None
        item = actual.get(oid)
        if item is None or oid in seen or payload.get('digest') != item.entry_digest or \
           payload.get('task_id') != item.task_id or payload.get('system_id') != item.system_id:
            error(409, 'Benchmark observation missing or contradicts signed receipt')
        seen.add(oid)
    if not receipts or receipts[0].kind != 'create' or \
       receipts[0].payload.get('spec_digest') != row.spec_digest or \
       (len(receipts) > 1 and receipts[1].kind != 'activate') or \
       (row.state != 'draft' and len(receipts) < 2):
        error(409, 'Benchmark lifecycle event history invalid')
    return receipts, obs


def append_receipt(db, row, actor, kind, payload):
    if row.receipt_seq >= MAX_RECEIPTS_PER_CAMPAIGN:
        error(409, 'Benchmark receipt limit exceeded')
    at = m.now()
    n = row.receipt_seq + 1
    envelope = {'company': row.workspace_id, 'campaign': row.id, 'seq': n,
                'actor': actor, 'kind': kind, 'data': payload,
                'previous': row.receipt_head, 'at': iso(at)}
    digest = canonical_hash(envelope)
    db.add(m.BenchmarkReceipt(workspace_id=row.workspace_id, campaign_id=row.id,
                              actor_id=actor, seq=n, kind=kind, payload=payload,
                              previous_digest=row.receipt_head, digest=digest, created_at=at))
    row.receipt_seq = n
    row.receipt_head = digest
    row.revision += 1
    audit(db, row.workspace_id, actor, 'benchmark.' + kind,
          {'campaign_id': row.id, 'digest': digest, 'sequence': n})
    db.flush()


def create_campaign(db, wid, actor, spec, request_key):
    existing = db.scalar(select(m.BenchmarkCampaign).where(
        m.BenchmarkCampaign.workspace_id == wid,
        m.BenchmarkCampaign.request_key == request_key))
    if existing:
        if existing.spec_digest != canonical_hash(spec):
            error(409, 'Benchmark request key already used for different content')
        validate_audit(db, existing)
        return campaign_dict(existing, len(observations(db, existing)))
    count = len(db.scalars(select(m.BenchmarkCampaign.id).where(
        m.BenchmarkCampaign.workspace_id == wid).limit(MAX_CAMPAIGNS + 1)).all())
    if count >= MAX_CAMPAIGNS:
        error(409, 'Company benchmark campaign capacity reached')
    row = m.BenchmarkCampaign(workspace_id=wid, creator_id=actor, request_key=request_key,
                              spec=validate_spec(spec), spec_digest=canonical_hash(spec))
    db.add(row)
    db.flush()
    append_receipt(db, row, actor, 'create', {'spec_digest': row.spec_digest})
    return campaign_dict(row, 0)


def campaign_dict(row, count):
    return {'id':row.id,'company_id':row.workspace_id,'state':row.state,'revision':row.revision,
            'spec':row.spec,'spec_digest':row.spec_digest,'receipt_head':row.receipt_head,
            'observations_count':count,'final_digest':row.final_digest,
            'finalized_at':iso(row.finalized_at),'created_at':iso(row.created_at),
            'provenance':'owner_entered_comparison_not_independently_verified'}


def activate(db, wid, actor, cid, revision, acknowledge):
    row = get_campaign(db, wid, cid, lock=True)
    validate_audit(db, row)
    if row.state != 'draft' or row.revision != revision or not acknowledge:
        error(409, 'Draft/revision mismatch or required acknowledgement absent')
    row.state = 'active'
    append_receipt(db, row, actor, 'activate', {'spec_digest':row.spec_digest,
        'acknowledges_external_execution_not_proven': True})
    return campaign_dict(row, len(observations(db, row)))


def record(db, wid, actor, cid, revision, request_key, p):
    row = get_campaign(db, wid, cid, lock=True)
    _, prior = validate_audit(db, row)
    item = next((o for o in prior if o.request_key == request_key), None)
    entry = {'task_id':p['task_id'],'system_id':p['system_id'],
             'status':p['status'], 'output_text':p['output_text'],
             'reported_latency_ms':p['reported_latency_ms'],
             'reported_cost_micro_usd':p['reported_cost_micro_usd'],
             'reported_setup_seconds':p['reported_setup_seconds'],
             'recovery_test_result':p['recovery_test_result'],
             'security_test_result':p['security_test_result'],
             'origin':p['origin'], 'source_reference':p['source_reference'],
             'limitations':p['limitations']}
    task = next((x for x in row.spec['tasks'] if x['id'] == p['task_id']), None)
    if task is None or not any(s['id'] == p['system_id'] for s in row.spec['systems']):
        error(422, 'Task and system must be included in the frozen benchmark contract')
    checks = score_text(p['output_text'], task['checks'], p['status'] == 'success')
    h = canonical_hash({'entry':entry,'checks':checks})
    if item:
        if item.entry_digest != h:
            error(409, 'Observation request key reused for different content')
        return observation_dict(item)
    if row.state != 'active' or row.revision != revision:
        error(409, 'Benchmark must be active with current revision')
    if any(x.task_id == p['task_id'] and x.system_id == p['system_id'] for x in prior):
        error(409, 'Task/system pair already recorded; start a new campaign for a new run')
    if len(prior) >= MAX_OBSERVATIONS:
        error(409, 'Benchmark observation capacity reached')
    new = m.BenchmarkObservation(workspace_id=wid,campaign_id=cid,actor_id=actor,
           request_key=request_key, task_id=p['task_id'], system_id=p['system_id'],
           entry=entry, checks=checks, entry_digest=h)
    db.add(new)
    db.flush()
    append_receipt(db,row,actor,'observe',{'observation_id':new.id,'digest':h,
                                           'task_id':p['task_id'],'system_id':p['system_id']})
    return observation_dict(new)


def observation_dict(row):
    return {'id':row.id,'task_id':row.task_id,'system_id':row.system_id,
            'entry':row.entry,'checks':row.checks,'digest':row.entry_digest,
            'submitted_at':iso(row.created_at),'quality_checks_passed':sum(x['passed'] for x in row.checks),
            'quality_checks_total':len(row.checks),
            'independent_source_verified':False}


def comparison(row, obs):
    task_ids = [x['id'] for x in row.spec['tasks']]
    systems = row.spec['systems']
    comparator = [{key: system[key] for key in FAIRNESS_FIELDS} for system in systems]
    fairness = all(x == comparator[0] for x in comparator[1:])
    by_pair = {(x.task_id,x.system_id):x for x in obs}
    results = []
    for tid in task_ids:
        results.append({'task_id':tid,'systems':[
            {'id':s['id'],'status':by_pair[(tid,s['id'])].entry['status'],
             'rubric_passed':all(x['passed'] for x in by_pair[(tid,s['id'])].checks),
             'checks_passed':sum(x['passed'] for x in by_pair[(tid,s['id'])].checks),
             'checks_total':len(by_pair[(tid,s['id'])].checks),
             'reported_latency_ms':by_pair[(tid,s['id'])].entry['reported_latency_ms'],
             'reported_cost_micro_usd':by_pair[(tid,s['id'])].entry['reported_cost_micro_usd'],
             'reported_setup_seconds':by_pair[(tid,s['id'])].entry['reported_setup_seconds'],
             'recovery_test_result':by_pair[(tid,s['id'])].entry['recovery_test_result'],
             'security_test_result':by_pair[(tid,s['id'])].entry['security_test_result'],
             'origin':by_pair[(tid,s['id'])].entry['origin'],
             'source_reference':by_pair[(tid,s['id'])].entry['source_reference']}
            if (tid,s['id']) in by_pair else
            {'id':s['id'],'status':'not_recorded','rubric_passed':None,
             'reported_latency_ms':None,'reported_cost_micro_usd':None,
             'reported_setup_seconds':None,'origin':None}
            for s in systems]})
    paired = sum(all((tid,s['id']) in by_pair for s in systems) for tid in task_ids)
    snapshot = {'schema':'aiceo.competitive-comparison.v1',
       'spec_digest':row.spec_digest,'task_count':len(task_ids),'system_count':len(systems),
       'paired_task_count':paired,'all_tasks_paired':paired == len(task_ids),
       'declared_configuration_matched':fairness,
       'comparability':'declared_match_only_unverified' if fairness else 'NOT_COMPARABLE_CONFIGURATION_MISMATCH',
       'measurements_provenance':'owner_imported_unverified_even_if_local_harness_claimed',
       'independently_verified_competitor_outcomes':False,
       'competitor_superiority_established':False,
       'scope_notes':[
           'Deterministic rubric assesses only submitted output text, not factual correctness.',
           'Elapsed, cost, recovery, security and setup data are explicitly operator-reported and may be absent.',
           'Declared matched model, tools, hardware, permission profile and budget are not independently validated.',
           'No automated competitor installation, execution, network access or vendor credentials are used.'
       ], 'tasks':results}
    snapshot['digest']=canonical_hash(snapshot)
    return snapshot


def detail(db,wid,cid):
    row = get_campaign(db,wid,cid)
    receipts,obs = validate_audit(db,row)
    snapshot = comparison(row,obs)
    if row.state == 'final' and snapshot['digest'] != row.final_digest:
        error(409, 'Finalized benchmark comparison evidence has changed')
    return {'campaign':campaign_dict(row,len(obs)),
            'observations':[observation_dict(x) for x in obs],
            'comparison':snapshot,
            'audit':{'head':row.receipt_head,'count':len(receipts)}}


def dashboard(db,wid):
    rows=db.scalars(select(m.BenchmarkCampaign).where(
        m.BenchmarkCampaign.workspace_id == wid).order_by(
        m.BenchmarkCampaign.created_at.desc(),m.BenchmarkCampaign.id).limit(MAX_CAMPAIGNS+1)).all()
    if len(rows)>MAX_CAMPAIGNS:
        error(409,'Too many benchmark campaigns')
    result=[]
    for row in rows:
        validate_audit(db,row)
        count=len(observations(db,row))
        result.append(campaign_dict(row,count))
    return {'company_id':wid,'schema':'aiceo.benchmark-center.v1',
      'campaigns':result,'publication_qualified':False,
      'live_external_benchmarks_performed_by_dashboard':False,
      'evidence_warning':'Comparisons are operator-submitted, not independently verified. Do not claim superiority.'}


def history(db,wid,cid):
    row=get_campaign(db,wid,cid)
    receipts,_=validate_audit(db,row)
    return {'head':row.receipt_head,'receipts':[{'seq':r.seq,'kind':r.kind,
            'actor_id':r.actor_id,'payload':r.payload,'digest':r.digest,
            'previous_digest':r.previous_digest,'at':iso(r.created_at)} for r in receipts]}


def finalize(db,wid,actor,cid,revision,snapshot_digest,acknowledge):
    row=get_campaign(db,wid,cid,lock=True)
    _,obs=validate_audit(db,row)
    compare=comparison(row,obs)
    if (row.state!='active' or row.revision!=revision or not acknowledge or
            snapshot_digest!=compare['digest'] or compare['paired_task_count']==0):
        error(409,'Exact comparison digest, current revision, paired task and limitations acknowledgement required')
    row.final_digest=compare['digest']
    row.state='final'
    row.finalized_at=m.now()
    append_receipt(db,row,actor,'finalize',{'comparison_digest':compare['digest'],
       'source_claims_not_independently_verified':True,'all_paired':compare['all_tasks_paired']})
    return campaign_dict(row,len(obs))
