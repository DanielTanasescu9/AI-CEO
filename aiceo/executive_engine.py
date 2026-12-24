"""Milestone 41: evidence-fenced, owner-reviewed native executive decisions.

This engine does not model a fictional CEO with autonomous permission. It observes
canonical company records, creates two transparent deterministic alternatives,
then can submit *one reviewed step at a time* to the existing native execution
admission and worker. Actual results remain drafts until separately reviewed;
no business/financial success, payment, HR decision or external effect is claimed.
"""
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from . import objectives_engine as obj
from . import portfolio_engine as pf
from . import corporate_finance as fin
from . import scheduling_admission as native
from .scheduling_engine import _lock_workspace
from .services import audit
from .workflows import canonical_hash
from .gateway import PreflightError

LIMITS={'cycles':160,'delegations':800,'receipts':16000,'projects':6,'max_waves':5}
RISK={'low':1,'medium':2,'high':4,'critical':8}
DONE={'accepted','rejected','failed','cancelled','uncertain'}


def fail(code,detail):raise HTTPException(code,detail)


def iso(value):
    if value is None:return None
    if value.tzinfo is None:value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def scope(db,wid,actor,lock=False):
    return obj.authority(db,wid,actor,lock=lock)


def row(db,typ,wid,identifier,label):
    return obj.record(db,typ,wid,identifier,label)


def bounded(db,typ,wid,limit):
    rows=db.scalars(select(typ).where(typ.workspace_id==wid).limit(limit+1)).all()
    if len(rows)>limit:fail(409,'Executive source record bound reached; manual review required')
    return rows


def current(x,revision):
    if type(revision) is not int or x.revision!=revision:
        fail(409,'Executive decision revision changed; refresh before retrying')


def check_chain(db,w):
    chain=bounded(db,m.ExecutiveReceipt,w.id,LIMITS['receipts'])
    chain.sort(key=lambda r:r.seq)
    previous=None
    for n,r in enumerate(chain,1):
        envelope={'workspace_id':w.id,'seq':r.seq,'actor_id':r.actor_id,'kind':r.kind,
            'payload':r.payload,'previous_digest':r.previous_digest,'created_at':iso(r.created_at)}
        if r.seq!=n or r.previous_digest!=previous or r.digest!=canonical_hash(envelope):
            fail(409,'Executive decision audit chain integrity failure')
        previous=r.digest
    if w.executive_receipt_sequence!=len(chain) or w.executive_receipt_digest!=previous:
        fail(409,'Executive decision audit head mismatch')
    return chain


def receipt(db,w,actor,kind,payload):
    check_chain(db,w)
    if w.executive_receipt_sequence>=LIMITS['receipts']:
        fail(409,'Executive audit capacity exhausted')
    seq=w.executive_receipt_sequence+1;at=m.now()
    envelope={'workspace_id':w.id,'seq':seq,'actor_id':actor,'kind':kind,
        'payload':payload,'previous_digest':w.executive_receipt_digest,'created_at':iso(at)}
    digest=canonical_hash(envelope)
    db.add(m.ExecutiveReceipt(workspace_id=w.id,actor_id=actor,seq=seq,kind=kind,
        payload=payload,previous_digest=w.executive_receipt_digest,digest=digest,created_at=at))
    w.executive_receipt_sequence=seq;w.executive_receipt_digest=digest;w.executive_revision+=1
    audit(db,w.id,actor,'executive.'+kind,{'cycle_id':payload.get('cycle_id'),
        'wave':payload.get('wave'),'receipt_digest':digest})
    db.flush()


def mandate_valid(db,wid,mandate):
    goal=row(db,m.CorporateObjective,wid,mandate['objective_id'],'Corporate objective')
    if goal.scope!='company':fail(422,'Multi-project executive mandate requires a company-scoped objective')
    if len(mandate['assignments'])<2 or len(mandate['assignments'])>LIMITS['projects']:
        fail(422,'Executive mandate requires two to six separate projects')
    project_ids=[a['project_id'] for a in mandate['assignments']]
    if len(set(project_ids))!=len(project_ids):fail(422,'An executive mandate cannot repeat a project')
    for assignment in mandate['assignments']:
        for cls,key in ((m.Project,'project_id'),(m.Agent,'agent_id'),(m.Provider,'provider_id')):
            row(db,cls,wid,assignment[key],cls.__name__)
    if len(set(mandate['finance_budget_ids']))!=len(mandate['finance_budget_ids']):
        fail(422,'Duplicate financial reference budget')
    for bid in mandate['finance_budget_ids']:
        row(db,m.FinanceBudget,wid,bid,'Corporate budget')
    return goal


def _objective(db,wid,goal,blockers):
    report=obj.objective_dashboard(db,wid,goal.id)
    quality=[]
    for k in report['key_results']:
        measurement=k['measurement']
        q=measurement['quality']
        quality.append({'key_result_id':k['id'],'revision':k['revision'],'source':k['source'],
            'quality':q,'source_digest':measurement['source_digest'],
            'progress_bps':measurement['progress_bps'],
            'provenance':measurement.get('provenance'),
            'calculated_at':measurement.get('calculated_at')})
        if q not in ('attested','source_linked','canonical_records') or measurement['progress_bps'] is None:
            blockers.append('Objective key result '+k['id']+' has missing, stale or contradictory evidence ('+q+')')
    if report['unknown'] or not quality or report['children'] and report['progress_bps'] is None:
        blockers.append('Corporate objective has unknown or unmeasured outcomes')
    if goal.state!='active':blockers.append('Corporate objective is not active')
    if not (goal.start_date<=m.now().date().isoformat()<=goal.end_date):
        blockers.append('Corporate objective period is outside the current date')
    return {'id':goal.id,'title':goal.title,'description':goal.description,'revision':goal.revision,
        'state':goal.state,'scope':goal.scope,'start_date':goal.start_date,'end_date':goal.end_date,
        'progress_bps':report['progress_bps'],'unknown':report['unknown'],
        'key_results':quality,'children':report['children'],
        'source_label':'canonical source-linked/owner-attested measurements, not independently verified business impact'}


def _project(db,wid,a,all_allocations,blockers,at):
    pid=a['project_id']
    p=row(db,m.Project,wid,pid,'Project')
    agent=row(db,m.Agent,wid,a['agent_id'],'Assigned agent')
    provider=row(db,m.Provider,wid,a['provider_id'],'Assigned provider')
    plan=db.get(m.PortfolioProjectPlan,pid,populate_existing=True)
    if not plan or plan.workspace_id!=wid:
        blockers.append('Project '+pid+' has no current portfolio plan')
    elif plan.state not in ('active','planned'):
        blockers.append('Project '+pid+' portfolio plan is not actionable')
    if plan and plan.due_date<at:
        blockers.append('Project '+pid+' portfolio due date has passed')
    available=p.budget_micro_usd-p.spent_micro_usd-p.held_micro_usd
    if available<a['max_cost_micro']:
        blockers.append('Project '+pid+' has insufficient canonical model budget, including unsettled holds')
    if p.kind!='research':blockers.append('Project '+pid+' cannot use the bounded research native executor')
    if not agent.enabled or agent.lifecycle_state!='active' or agent.availability!='available':
        blockers.append('Assigned AI agent '+agent.id+' is not available for new work')
    if not provider.enabled:blockers.append('Model provider '+provider.id+' is disabled')
    allocations=[];occupancy=0;mine=0
    for x in all_allocations:
        if x.agent_id==agent.id and x.state=='active' and x.start_date<=at<=x.end_date:
            occupancy+=x.capacity_pct
            if x.project_id==pid:mine+=x.capacity_pct
            allocations.append({'id':x.id,'project_id':x.project_id,'revision':x.revision,
                'capacity_pct':x.capacity_pct,'period':[x.start_date,x.end_date],
                'label':'owner-attested allocation percentage, not measured available time'})
    if mine==0:blockers.append('AI agent '+agent.id+' lacks a current owner-planned allocation for project '+pid)
    if occupancy>100:blockers.append('AI agent '+agent.id+' is overallocated across company projects')
    if plan and (plan.start_date>at or plan.due_date<at):
        blockers.append('Project '+pid+' is outside its planned execution interval')
    deps=pf.blocked_dependencies(db,wid,('project',pid)) if plan else []
    if deps:blockers.append('Project '+pid+' has unresolved portfolio prerequisites')
    risk_rows=db.scalars(select(m.PortfolioRisk).where(m.PortfolioRisk.workspace_id==wid,
        m.PortfolioRisk.project_id==pid).limit(401)).all()
    if len(risk_rows)>400:fail(409,'Project risk observation limit reached')
    risks=[{'id':r.id,'revision':r.revision,'severity':r.severity,'state':r.state,
        'source':'reviewed portfolio risk, not predictive risk probability'} for r in risk_rows]
    high=sum(RISK.get(r['severity'],8) for r in risks if r['state']!='resolved')
    milestones=db.scalars(select(m.PortfolioMilestone).where(m.PortfolioMilestone.workspace_id==wid,
        m.PortfolioMilestone.project_id==pid).limit(41)).all()
    if len(milestones)>40:fail(409,'Project milestone observation limit reached')
    return {'project_id':pid,'project_name':p.name,'agent_id':agent.id,'agent_revision':agent.lifecycle_revision,
        'provider_id':provider.id,'provider_enabled':provider.enabled,
        'project_kind':p.kind,'model_budget_micro':p.budget_micro_usd,'model_spent_micro':p.spent_micro_usd,
        'model_held_micro':p.held_micro_usd,'model_available_micro':available,
        'maximum_exposure_micro':a['max_cost_micro'],'priority':plan.priority if plan else None,
        'plan':pf.plan_view(plan) if plan else None,'allocations':allocations,
        'subject_allocation_pct':mine,'subject_planned_total_pct':occupancy,
        'unresolved_dependencies':deps,
        'risks':sorted(risks,key=lambda r:r['id']),'risk_points':high,
        'milestones':sorted([{'id':s.id,'state':s.state,'revision':s.revision,
            'evidence_digest':s.evidence_digest,'evidence_kind':s.evidence_kind}
            for s in milestones],key=lambda s:s['id']),
        'provenance':'canonical project/budget and owner-entered portfolio capacity and risks'}


def snapshot(db,wid,actor,mandate,prior_outcomes=None):
    """Live scoped observation; no model, external calls or database writes."""
    w,_=scope(db,wid,actor)
    mandate_valid(db,wid,mandate)
    at=m.now().date().isoformat();blockers=[]
    goal=row(db,m.CorporateObjective,wid,mandate['objective_id'],'Corporate objective')
    objective=_objective(db,wid,goal,blockers)
    allocations=bounded(db,m.PortfolioAllocation,wid,600)
    # The budget list is only an internal owner-maintained reference, and must
    # pass finance's own chain and balance conservation before it can be read.
    financial=[]
    if mandate['finance_budget_ids']:
        fin.verify_chain(db,w)
        fin.verify_balances(db,wid)
        for bid in mandate['finance_budget_ids']:
            b=row(db,m.FinanceBudget,wid,bid,'Financial reference budget')
            financial.append({**fin.budget_view(b),'provenance':'owner-maintained internal corporate finance',
                'external_authenticity':'unverified','bank_payment':'not authorized',
                'may_fund_model_ledger':False})
    projects=[_project(db,wid,a,allocations,blockers,at) for a in mandate['assignments']]
    # A legitimate native worker may have consumed, held or released project
    # cost since the previous observation. Those mutable amounts must be fenced.
    source={'protocol':'executive-observation-v1','workspace_id':wid,'observed_utc_date':at,
        'objective':objective,'projects':projects,
        'prior_outcomes':prior_outcomes or [],
        'financial_references':sorted(financial,key=lambda r:r['id']),
        'finance_receipt_digest':w.finance_receipt_digest if financial else None,
        'restrictions':mandate['restrictions'],
        'disclosure':{'external_source_verification':False,
            'portfolio_capacity':'owner attestation, not measured spare capacity',
            'financial_records':'owner-maintained; not payments, cash or verified invoices',
            'model_cost':'maximum possible admitted microUSD exposure, not forecast or settlement',
            'business_success':'unknown until independently validated by separate evidence',
            'agent_output':'model-generated draft requiring owner review'},
        'blockers':sorted(set(blockers))}
    return source,canonical_hash(source)


def alternatives(observed):
    """Two reproducible scheduling trade-offs; no imaginary ROI/probability."""
    completed={r['project_id'] for r in observed['prior_outcomes'] if r['review_state']=='accepted'}
    p=[x for x in observed['projects'] if x['project_id'] not in completed]
    total=sum(x['maximum_exposure_micro'] for x in p)
    # Priority numbers are explicit owner planning levels (1 highest).
    prioritized=sorted(p,key=lambda x:(x['priority'] if x['priority'] is not None else 9,
        -x['risk_points'],x['project_id']))
    balanced=sorted(p,key=lambda x:(x['risk_points'],
        x['subject_planned_total_pct'],x['project_id']))
    risk=sum(x['risk_points'] for x in p)
    scores={'sequential':1000+risk*5-15*(len(p)-1),
            'parallel':1000+25*(len(p)-1)-risk*7}
    options=[]
    for name,sequence,parallelism in [('sequential',prioritized,1),('parallel',balanced,min(3,len(p)))]:
        entry={'id':name,'label':('Priority-first sequential' if name=='sequential' else 'Balanced bounded parallel'),
            'project_order':[x['project_id'] for x in sequence],
            'parallelism':parallelism,'maximum_exposure_micro':total,'already_reviewed_projects':sorted(completed),
            'score':scores[name],
            'score_basis':'deterministic heuristic (portfolio priority, attested allocation and open-risk severity), not predicted ROI',
            'estimated_duration':'unknown: not enough verified delivery-time data',
            'cost_basis':'sum of owner-set per-project model-run hard caps; actual spend determined by canonical settlement',
            'limitations':observed['blockers'],
            'tradeoff':('Lowest simultaneous execution exposure; higher sequential latency' if name=='sequential' else
                'More simultaneous admission pressure; could encounter quota, availability or grant changes')}
        entry['digest']=canonical_hash({k:v for k,v in entry.items() if k!='digest'})
        options.append(entry)
    return options


def _list(db,wid,cycle_id):
    rows=db.scalars(select(m.ExecutiveDelegation).where(m.ExecutiveDelegation.workspace_id==wid,
        m.ExecutiveDelegation.cycle_id==cycle_id).order_by(m.ExecutiveDelegation.wave,
        m.ExecutiveDelegation.created_at,m.ExecutiveDelegation.project_id)).all()
    if len(rows)>LIMITS['delegations']:fail(409,'Executive delegation history exceeded')
    return rows


def delegation_view(d):
    return {k:getattr(d,k) for k in ('id','cycle_id','project_id','wave','execution_id','request_key',
        'source_digest','template_digest','state','result_digest','result','revision','reviewed_by')}


def cycle_view(db,c,detail=False):
    r={k:getattr(c,k) for k in ('id','workspace_id','objective_id','request_key','mandate_digest',
        'source_digest','options','selected_option','state','revision','wave','created_at','updated_at')}
    r['blockers']=c.observed.get('blockers',[])
    r['fresh']=False
    try:
        _current_sources(db,c)
        r['fresh']=True
    except (HTTPException,PreflightError):pass
    if detail:
        r['mandate']=c.mandate;r['observed']=c.observed
        r['delegations']=[delegation_view(d) for d in _list(db,c.workspace_id,c.id)]
    else:
        r['project_count']=len(c.mandate['assignments'])
        r['executed_count']=len(_list(db,c.workspace_id,c.id))
    return r


def _cycle(db,wid,cid):
    c=row(db,m.ExecutiveCycle,wid,cid,'Executive cycle')
    if canonical_hash(c.mandate)!=c.mandate_digest or not c.observed or (
        canonical_hash(c.observed)!=c.source_digest):
        fail(409,'Executive cycle mandate or source snapshot integrity mismatch')
    if c.options!=alternatives(c.observed):
        fail(409,'Executive alternative comparison integrity mismatch')
    return c


def _past_outcomes(db,c,including_current=False):
    """Immutable terminal native receipts from earlier decision waves only."""
    outcomes=[]
    for d in _list(db,c.workspace_id,c.id):
        if d.wave>=c.wave and not (including_current and d.wave==c.wave):continue
        job=_check_native(db,c.workspace_id,c,d)
        n=native.inspect_execution(db,execution_id=d.execution_id)
        if not n['integrity'] or n['state'] in ('active','uncertain') or d.state in ('admitted','needs_review','uncertain'):
            fail(409,'An unresolved native effect prevents evidence-linked replanning')
        if d.result is not None and canonical_hash(d.result)!=d.result_digest:
            fail(409,'Prior executive decision draft evidence has changed')
        outcomes.append({'wave':d.wave,'delegation_id':d.id,'project_id':d.project_id,
            'execution_id':d.execution_id,'source_digest':d.source_digest,
            'review_state':d.state,'reviewed_by':d.reviewed_by,
            'result_digest':d.result_digest,'native_state':n['state'],
            'native_receipts_digest':canonical_hash(n),'spent_micro':n['spent_micro'],
            'held_micro':n['held_micro'],
            'interpretation':'canonical native effect only; model draft is not independent business success'})
    return outcomes


def _current_sources(db,c):
    """Fence mutable sources, allowing exactly our own verifiable native ledger deltas.

    This is essential for sequential execution: native admission itself creates a
    canonical budget reservation. Unrelated holds or spending still invalidate
    the old owner's decision, never silently consume the remaining allocation.
    """
    prior=_past_outcomes(db,c)
    live,_=snapshot(db,c.workspace_id,c.actor_id,c.mandate,prior)
    wave=[d for d in _list(db,c.workspace_id,c.id) if d.wave==c.wave]
    if wave:
        own=defaultdict(lambda:{'spent':0,'held':0})
        for d in wave:
            _check_native(db,c.workspace_id,c,d)
            n=native.inspect_execution(db,execution_id=d.execution_id)
            if not n['integrity'] or n['state']=='uncertain':
                fail(409,'Native execution financial or checkpoint integrity requires manual reconciliation')
            own[d.project_id]['spent']+=n['spent_micro']
            own[d.project_id]['held']+=n['held_micro']
        original={x['project_id']:x for x in c.observed['projects']}
        for row in live['projects']:
            old=original[row['project_id']]
            spent=own[row['project_id']]['spent'];held=own[row['project_id']]['held']
            if (row['model_spent_micro']-old['model_spent_micro']!=spent or
                row['model_held_micro']-old['model_held_micro']!=held):
                fail(409,'Unreviewed project model spend/holds changed outside verified executive executions')
            row['model_spent_micro']=old['model_spent_micro']
            row['model_held_micro']=old['model_held_micro']
            row['model_available_micro']=old['model_available_micro']
            if row['model_available_micro']>=row['maximum_exposure_micro']:
                live['blockers']=[b for b in live['blockers'] if b!=
                    'Project '+row['project_id']+' has insufficient canonical model budget, including unsettled holds']
    if live!=c.observed:
        fail(409,'Executive evidence, objective, capacity, finance or model budget changed; replan and reapprove')
    return live


def _new_observation(db,w,actor,c,*,new_wave=False):
    prior=[]
    if new_wave:
        if c.wave>=LIMITS['max_waves']-1:fail(409,'Executive replan limit reached')
        prior=_past_outcomes(db,c,including_current=True)
        c.wave+=1
    else:
        prior=_past_outcomes(db,c)
    observed,digest=snapshot(db,w.id,actor,c.mandate,prior)
    c.observed=observed;c.source_digest=digest;c.options=alternatives(observed)
    c.selected_option=None;c.state='draft';c.revision+=1;c.updated_at=m.now()
    receipt(db,w,actor,'cycle.observe',{'cycle_id':c.id,'wave':c.wave,'source_digest':digest,
        'blockers':len(observed['blockers']),
        'option_digests':[v['digest'] for v in c.options]})


def create(db,wid,actor,p):
    w,_=scope(db,wid,actor,lock=True)
    old=db.scalar(select(m.ExecutiveCycle).where(m.ExecutiveCycle.workspace_id==wid,
        m.ExecutiveCycle.request_key==p['request_key']))
    mand={'objective_id':p['objective_id'],'assignments':p['assignments'],
        'restrictions':p['restrictions'].strip(),'finance_budget_ids':sorted(p['finance_budget_ids'])}
    digest=canonical_hash(mand)
    if old:
        if old.mandate_digest!=digest or old.mandate!=mand:fail(409,'Decision idempotency key already has a different mandate')
        return cycle_view(db,_cycle(db,wid,old.id),True)
    mandate_valid(db,wid,mand)
    if len(bounded(db,m.ExecutiveCycle,wid,LIMITS['cycles']))>=LIMITS['cycles']:
        fail(409,'Executive decision cycle limit reached')
    c=m.ExecutiveCycle(workspace_id=wid,objective_id=mand['objective_id'],actor_id=actor,
        request_key=p['request_key'],mandate=mand,mandate_digest=digest)
    db.add(c);db.flush()
    _new_observation(db,w,actor,c)
    return cycle_view(db,c,True)


def history(db,wid,actor):
    w,_=scope(db,wid,actor)
    chain=check_chain(db,w)
    return {'revision':w.executive_revision,'head':w.executive_receipt_digest,'receipts':[
        {'seq':r.seq,'kind':r.kind,'actor_id':r.actor_id,'payload':r.payload,
         'previous_digest':r.previous_digest,'digest':r.digest,'created_at':iso(r.created_at)}
        for r in chain[-120:][::-1]]}


def list_cycles(db,wid,actor):
    scope(db,wid,actor)
    cycles=bounded(db,m.ExecutiveCycle,wid,LIMITS['cycles'])
    return {'company_id':wid,'cycles':[cycle_view(db,c) for c in sorted(cycles,
        key=lambda x:(x.created_at,x.id),reverse=True)],
        'disclosure':'Decision comparisons are internal heuristics; owner approval gates canonical native execution.'}


def detail(db,wid,actor,cid):
    scope(db,wid,actor)
    return cycle_view(db,_cycle(db,wid,cid),True)


def observe(db,wid,actor,cid,revision):
    w,_=scope(db,wid,actor,lock=True)
    c=_cycle(db,wid,cid);current(c,revision)
    ds=_list(db,wid,c.id)
    if c.state not in ('draft','needs_replan') or any(x.wave==c.wave for x in ds):
        fail(409,'An already-reviewed/executed decision requires explicit replan or cancellation')
    _new_observation(db,w,actor,c)
    return cycle_view(db,c,True)


def _template(c,a):
    objective=c.observed['objective']
    message=('Corporate objective: '+objective['title']+'. Project deliverable: '+a['deliverable']+
        '. Owner restriction: '+c.mandate['restrictions']+
        '. Produce a bounded, evidence-labelled draft only. Do not claim externally verified '
        'business outcomes, money movement, hiring, staffing or completed tasks without native evidence.')
    return {'project_id':a['project_id'],'agent_id':a['agent_id'],'provider_id':a['provider_id'],
        'objective':message[:6000],'privacy_class':a['privacy_class'],'tools':[],
        'require_evidence':False,'max_steps':a['max_steps'],'max_seconds':300,
        'max_output_tokens':a['max_output_tokens'],'max_total_tokens':a['max_total_tokens'],
        'max_cost_micro':a['max_cost_micro']}


def review(db,wid,actor,cid,p):
    w,_=scope(db,wid,actor,lock=True)
    c=_cycle(db,wid,cid);current(c,p['revision'])
    if c.state!='draft':fail(409,'Only a current draft can be owner reviewed')
    if p['source_digest']!=c.source_digest:fail(409,'Owner-reviewed source digest mismatch')
    _current_sources(db,c)
    if c.observed['blockers']:
        fail(409,'Missing or contradictory sources prevent executive authorization: '+c.observed['blockers'][0])
    if p['decision']=='reject':
        c.state='needs_replan';c.selected_option=None
        event='cycle.reject';chosen=None
    else:
        option=next((x for x in c.options if x['id']==p['option_id']),None)
        if not option or option['digest']!=p['option_digest']:
            fail(409,'Executive option digest or selection mismatch')
        if not option['project_order']:
            fail(409,'All reviewed project drafts already accepted; open a new mandate for new work')
        # Preview all proposed canonical templates with existing admission policy,
        # NOT a fabricated permission from an organizational job title.
        remaining=set(option['project_order'])
        for a in c.mandate['assignments']:
            if a['project_id'] not in remaining:continue
            try:native.prepare_template(db,wid,actor,'agent',_template(c,a))
            except PreflightError as exc:fail(409,'Native delegation policy denied: '+str(exc))
        c.state='approved';c.selected_option=option['id'];chosen=option
        event='cycle.approve'
    c.revision+=1;c.updated_at=m.now()
    receipt(db,w,actor,event,{'cycle_id':c.id,'wave':c.wave,'source_digest':c.source_digest,
        'option_id':c.selected_option,'option_digest':chosen['digest'] if chosen else None})
    return cycle_view(db,c,True)


def delegate(db,wid,actor,cid,p):
    w,_=scope(db,wid,actor,lock=True)
    c=_cycle(db,wid,cid);current(c,p['revision'])
    if c.state not in ('approved','running'):fail(409,'Owner must approve an executable current option first')
    if p['source_digest']!=c.source_digest:fail(409,'Approved source fingerprint changed')
    _current_sources(db,c)
    chosen=next((x for x in c.options if x['id']==c.selected_option),None)
    if chosen is None:fail(409,'Reviewed alternative missing')
    # Every old admission stays in the ledger. We never replay an uncertain
    # provider request or let two attempts target a project in one wave.
    ds=[d for d in _list(db,wid,c.id) if d.wave==c.wave]
    project_id=p['project_id']
    if project_id not in chosen['project_order']:fail(422,'Project not in selected executive mandate')
    if any(d.project_id==project_id for d in ds):fail(409,'Project already delegated in this decision wave')
    next_id=next((pid for pid in chosen['project_order'] if pid not in {d.project_id for d in ds}),None)
    if chosen['id']=='sequential':
        if next_id!=project_id:fail(409,'Sequential plan requires reviewed priority order')
        if any(d.state!='accepted' for d in ds):
            fail(409,'Sequential plan requires prior native output and explicit owner acceptance')
    else:
        # Native token/project/provider admission remains the final authority.
        active=sum(d.state in ('admitted','needs_review') for d in ds)
        if active>=chosen['parallelism']:fail(409,'Parallel alternative has reached its bounded execution capacity')
        if any(d.state in ('failed','uncertain','rejected','cancelled') for d in ds):
            fail(409,'A failed, uncertain or rejected delegation must be replanned before more work')
    a=next(x for x in c.mandate['assignments'] if x['project_id']==project_id)
    template=_template(c,a)
    try:
        frozen=native.prepare_template(db,wid,actor,'agent',template)
        key='executive:'+c.id+':'+str(c.wave)+':'+str(chosen['project_order'].index(project_id))
        admitted=native.admit(db,wid,actor,'agent',frozen,key,m.now(),origin='executive')
    except PreflightError as exc:
        fail(409,'Canonical native execution admission denied: '+str(exc))
    execution_id=admitted['execution_id']
    if not execution_id:fail(409,'Native execution admission returned no execution identity')
    d=m.ExecutiveDelegation(workspace_id=wid,cycle_id=c.id,project_id=project_id,wave=c.wave,
        execution_id=execution_id,request_key=key,source_digest=c.source_digest,
        template_digest=frozen['request_hash'],template_payload=frozen,state='admitted')
    db.add(d);db.flush()
    c.state='running';c.revision+=1;c.updated_at=m.now()
    receipt(db,w,actor,'delegation.admit',{'cycle_id':c.id,'wave':c.wave,'project_id':project_id,
        'delegation_id':d.id,'execution_id':execution_id,'source_digest':c.source_digest,
        'native_template_digest':d.template_digest})
    return {'cycle':cycle_view(db,c,True),'delegation':delegation_view(d)}


def _check_native(db,wid,c,d):
    job=row(db,m.AgentExecution,wid,d.execution_id,'Native execution')
    a=next((x for x in c.mandate['assignments'] if x['project_id']==d.project_id),None)
    if not a or d.wave>c.wave or job.request_key!=d.request_key or job.actor_id!=c.actor_id:
        fail(409,'Executive native delegation identity mismatch')
    if any(getattr(job,k)!=a[k] for k in ('project_id','agent_id','provider_id')):
        fail(409,'Executive delegation canonical scope mismatch')
    if d.source_digest!=_source_for_wave(db,c,d.wave):
        fail(409,'Executive delegation immutable source reference changed')
    frozen=d.template_payload
    if not isinstance(frozen,dict) or set(frozen)!={'request','request_hash','source'} or (
        frozen.get('request_hash')!=d.template_digest or
        canonical_hash(frozen.get('request'))!=d.template_digest):
        fail(409,'Executive delegation immutable template changed')
    try:
        native.check_native(db,wid,c.actor_id,'agent',frozen,d.request_key,execution_id=d.execution_id)
    except (PreflightError,KeyError,ValueError,TypeError) as exc:
        fail(409,'Canonical native execution identity or frozen config invalid: '+str(exc))
    if d.wave==c.wave and frozen['request']!=native._request('agent',_template(c,a)):
        fail(409,'Active executive decision template changed')
    return job


def _source_for_wave(db,c,wave):
    if wave==c.wave:return c.source_digest
    # Older wave's source hash is recorded in its immutable admission receipt;
    # a later replan must not relabel old outcomes with newer evidence.
    ds=[d for d in _list(db,c.workspace_id,c.id) if d.wave==wave]
    if not ds:fail(409,'Historical decision wave has no native evidence')
    return ds[0].source_digest


def verify(db,wid,actor,cid,did,p):
    w,_=scope(db,wid,actor,lock=True)
    c=_cycle(db,wid,cid);current(c,p['revision'])
    d=row(db,m.ExecutiveDelegation,wid,did,'Delegation')
    if d.cycle_id!=c.id or d.wave!=c.wave:fail(404,'Current executive delegation not found')
    if d.state!='admitted':fail(409,'Native delegation has already been observed; no terminal replay')
    job=_check_native(db,wid,c,d)
    observation=native.inspect_execution(db,execution_id=d.execution_id)
    if observation['state']=='active':
        return {'pending':True,'native':observation,'cycle':cycle_view(db,c,True)}
    if observation['state']=='uncertain' or not observation['integrity']:
        state='uncertain'
    elif observation['state']=='completed' and job.result is not None:
        state='needs_review'
    else:state='failed' if observation['state']=='completed' else observation['state']
    raw_result=job.result if state=='needs_review' else None
    result_hash=canonical_hash(raw_result) if raw_result is not None else None
    record={'native':observation,'native_state':job.state,'result_digest':result_hash,
        'model_output_provenance':'native completed AI draft; not independent business success',
        'verified_at':iso(m.now())}
    d.result=record;d.result_digest=canonical_hash(record);d.state=state;d.revision+=1
    if state in ('failed','cancelled','uncertain'):
        c.state='needs_replan' if state!='uncertain' else 'uncertain'
    c.revision+=1;c.updated_at=m.now()
    receipt(db,w,actor,'delegation.observe',{'cycle_id':c.id,'wave':c.wave,
        'delegation_id':d.id,'native_state':observation['state'],
        'review_state':state,'result_digest':d.result_digest})
    return {'pending':False,'cycle':cycle_view(db,c,True),'delegation':delegation_view(d),
        'model_draft':raw_result}


def review_output(db,wid,actor,cid,did,p):
    w,_=scope(db,wid,actor,lock=True)
    c=_cycle(db,wid,cid);current(c,p['revision'])
    d=row(db,m.ExecutiveDelegation,wid,did,'Delegation')
    if d.cycle_id!=c.id or d.wave!=c.wave or d.state!='needs_review':
        fail(409,'Only one current completed native output can be explicitly reviewed')
    job=_check_native(db,wid,c,d)
    observed=native.inspect_execution(db,execution_id=d.execution_id)
    if observed['state']!='completed' or not observed['integrity'] or job.result is None:
        fail(409,'Canonical completed output or financial receipt is no longer verifiable')
    if not d.result or canonical_hash(d.result)!=d.result_digest or (
        d.result.get('result_digest')!=canonical_hash(job.result) or
        d.result.get('native')!=observed):
        fail(409,'Native output or settlement changed since verification')
    if p['result_digest']!=d.result['result_digest']:
        fail(409,'Owner has not confirmed the exact model draft output digest')
    d.state='accepted' if p['decision']=='accept_draft' else 'rejected'
    d.reviewed_by=actor;d.reviewed_at=m.now();d.revision+=1
    ds=[x for x in _list(db,wid,c.id) if x.wave==c.wave]
    if d.state=='rejected':c.state='needs_replan'
    elif all(x.state=='accepted' for x in ds) and len(ds)==len(c.mandate['assignments']):
        c.state='completed'
    else:c.state='running'
    c.revision+=1;c.updated_at=m.now()
    receipt(db,w,actor,'delegation.review',{'cycle_id':c.id,'wave':c.wave,
        'delegation_id':d.id,'decision':p['decision'],'result_digest':d.result['result_digest'],
        'disclosure':'Owner accepted a model draft, not an independently proven business outcome'})
    return cycle_view(db,c,True)


def cancel(db,wid,actor,cid,p):
    w,_=scope(db,wid,actor,lock=True)
    c=_cycle(db,wid,cid);current(c,p['revision'])
    if c.state in ('cancelled','completed'):fail(409,'Executive cycle is already terminal')
    ds=[x for x in _list(db,wid,c.id) if x.wave==c.wave]
    for d in ds:
        if d.state in ('admitted','needs_review'):
            _check_native(db,wid,c,d)
            try:native.cancel(db,execution_id=d.execution_id)
            except PreflightError as exc:fail(409,'Canonical cancellation denied: '+str(exc))
            d.state='cancelled';d.revision+=1
    c.state='cancelled';c.revision+=1;c.updated_at=m.now()
    receipt(db,w,actor,'cycle.cancel',{'cycle_id':c.id,'wave':c.wave,
        'cancelled_native_ids':[d.execution_id for d in ds if d.state=='cancelled'],
        'warning':'In-flight model charges may remain held/uncertain and must not be replayed'})
    return cycle_view(db,c,True)


def replan(db,wid,actor,cid,p):
    w,_=scope(db,wid,actor,lock=True)
    c=_cycle(db,wid,cid);current(c,p['revision'])
    if c.state not in ('approved','running','needs_replan','cancelled'):
        fail(409,'Only a reviewed, settled or cancelled decision can start another wave')
    ds=[x for x in _list(db,wid,c.id) if x.wave==c.wave]
    if any(d.state in ('admitted','needs_review','uncertain') for d in ds):
        fail(409,'Active, unreviewed or uncertain native effects must be resolved first; never replay held calls')
    for d in ds:
        _check_native(db,wid,c,d)
        observed=native.inspect_execution(db,execution_id=d.execution_id)
        if not observed['integrity'] or observed['state'] in ('active','uncertain'):
            fail(409,'Native execution or financial uncertainty blocks replanning')
    _new_observation(db,w,actor,c,new_wave=True)
    return cycle_view(db,c,True)
