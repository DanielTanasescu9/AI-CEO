"""Milestone 54: finite, source-labelled executive reporting for a single company.

No generative or hidden narrative, synthetic KPI, automated decision, external
notification, email or expense. Scheduled deliveries are private, UNREVIEWED
in-app inbox entries created by the native worker (never push messages).
"""
from __future__ import annotations
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from . import corporate_finance as fin
from . import business_intelligence as bi
from . import executive_engine as decision
from . import risk_intelligence as risk
from .scheduling_engine import _lock_workspace
from .workflows import canonical_hash
from .services import audit

LIMITS = {'policies':80, 'briefings':800, 'receipts':16000, 'bi':6,
          'finance_entries':5000, 'model_usage':3500, 'decisions':160, 'risks':160}


def fail(code, message):
    raise HTTPException(code, message)


def iso(t):
    if t is None: return None
    if t.tzinfo is None: t=t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).isoformat()


def utc(t):
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def authority(db, wid, actor, lock=False):
    return fin.authority(db,wid,actor,lock=lock)


def rows(db,typ,wid,key):
    r=db.scalars(select(typ).where(typ.workspace_id==wid).limit(LIMITS[key]+1)).all()
    if len(r)>LIMITS[key]: fail(409,'Executive reporting source capacity exceeded; archive or review data')
    return r


def lookup(db,cls,wid,rid,label):
    return fin.record(db,cls,wid,rid,label)


def chain(db,w):
    rec=sorted(rows(db,m.ExecutiveReportReceipt,w.id,'receipts'),key=lambda a:a.seq)
    previous=None
    for pos,x in enumerate(rec,1):
        envelope={'workspace_id':w.id,'seq':x.seq,'actor_id':x.actor_id,
            'kind':x.kind,'payload':x.payload,'previous_digest':x.previous_digest,
            'created_at':iso(x.created_at)}
        if x.seq!=pos or x.previous_digest!=previous or x.digest!=canonical_hash(envelope):
            fail(409,'Executive reporting audit chain mismatch')
        previous=x.digest
    if w.executive_reporting_sequence!=len(rec) or w.executive_reporting_digest!=previous:
        fail(409,'Executive reporting audit head mismatch')
    return rec


def receipt(db,w,actor,kind,payload):
    chain(db,w)
    if w.executive_reporting_sequence>=LIMITS['receipts']:
        fail(409,'Executive reporting receipt limit reached')
    at=m.now();seq=w.executive_reporting_sequence+1
    envelope={'workspace_id':w.id,'seq':seq,'actor_id':actor,'kind':kind,
        'payload':payload,'previous_digest':w.executive_reporting_digest,
        'created_at':iso(at)}
    digest=canonical_hash(envelope)
    db.add(m.ExecutiveReportReceipt(workspace_id=w.id,actor_id=actor,seq=seq,
        kind=kind,payload=payload,previous_digest=w.executive_reporting_digest,
        digest=digest,created_at=at))
    w.executive_reporting_sequence=seq
    w.executive_reporting_digest=digest
    w.executive_reporting_revision+=1
    audit(db,w.id,actor,'executive_reporting.'+kind,
          {'receipt_digest':digest,'record_id':payload.get('id'),'seq':seq})
    db.flush()


def anchors(rs,kind,rid):
    return [r for r in rs if r.kind==kind and r.payload.get('id')==rid]


def policy_view(p,rs):
    if canonical_hash(p.spec)!=p.spec_digest: fail(409,'Executive schedule policy changed')
    created=anchors(rs,'policy.created',p.id)
    reviewed=anchors(rs,'policy.reviewed',p.id)
    controls=anchors(rs,'policy.controlled',p.id)
    if len(created)!=1 or created[0].actor_id!=p.actor_id or created[0].payload.get('digest')!=p.spec_digest:
        fail(409,'Executive policy creation evidence mismatch')
    if (p.state=='draft' and (p.revision!=0 or reviewed or controls)) or (
        p.state!='draft' and (len(reviewed)!=1 or p.revision!=1+len(controls) or
        not p.reviewed_by or p.state not in ('active','paused','rejected'))):
        fail(409,'Executive policy review state inconsistent')
    if p.state=='active' and p.next_due_at is None: fail(409,'Active executive schedule has no due time')
    if p.state!='active' and p.next_due_at is not None:fail(409,'Inactive schedule is still due')
    delivered=anchors(rs,'policy.delivered',p.id)
    if delivered and (iso(p.last_due_at)!=delivered[-1].payload.get('due_at') or any(
        d.payload.get('channel')!='private_in_app_unreviewed' for d in delivered)):
        fail(409,'Executive schedule delivery receipts inconsistent')
    if not delivered and p.last_due_at is not None:fail(409,'Schedule has unrecorded previous delivery')
    return {'id':p.id,'spec':p.spec,'spec_digest':p.spec_digest,'state':p.state,
        'revision':p.revision,'next_due_at':iso(p.next_due_at),'last_due_at':iso(p.last_due_at),
        'created_at':iso(p.created_at),'in_app_only':True,'external_dispatch':False}


def briefing_view(r,rs,include=False):
    if canonical_hash(r.snapshot)!=r.snapshot_digest or r.snapshot.get('source_digest')!=r.source_digest:
        fail(409,'Executive briefing content or evidence changed')
    created=anchors(rs,'briefing.created',r.id)
    reviewed=anchors(rs,'briefing.reviewed',r.id)
    if len(created)!=1 or created[0].actor_id!=r.actor_id or created[0].payload.get('digest')!=r.snapshot_digest or created[0].payload.get('source_digest')!=r.source_digest:
        fail(409,'Executive briefing receipt mismatched')
    if r.policy_id is None and r.state=='unreviewed' and r.inbox_at is not None:
        fail(409,'Unreviewed manual briefing cannot be delivered')
    if r.policy_id is not None and (r.inbox_at is None or r.scheduled_for is None):
        fail(409,'Scheduled executive briefing missing internal inbox receipt')
    if r.state=='approved' and r.inbox_at is None:fail(409,'Approved briefing missing internal inbox delivery')
    if r.state=='unreviewed':
        if r.revision!=0 or reviewed or r.reviewed_by or r.reviewed_at:fail(409,'Unreviewed briefing lifecycle changed')
    elif r.state in ('approved','rejected'):
        if r.revision!=1 or len(reviewed)!=1 or reviewed[0].actor_id!=r.reviewed_by or reviewed[0].payload.get('decision')!=r.state or reviewed[0].payload.get('digest')!=r.snapshot_digest or not r.reviewed_at:
            fail(409,'Reviewed briefing lifecycle mismatch')
    else:fail(409,'Unknown briefing state')
    out={'id':r.id,'policy_id':r.policy_id,'scheduled_for':iso(r.scheduled_for),
        'state':r.state,'revision':r.revision,'snapshot_digest':r.snapshot_digest,
        'source_digest':r.source_digest,'title':r.snapshot['title'],
        'unknown_count':len(r.snapshot['unknowns']), 'exception_count':len(r.snapshot['exceptions']),
        'created_at':iso(r.created_at),'inbox_at':iso(r.inbox_at),
        'reviewed_at':iso(r.reviewed_at),'in_app_only':True,'external_dispatch':False}
    if include:out['snapshot']=r.snapshot
    return out


def next_due(spec,after):
    """Strictly future UTC wall-clock recurrence, never drifted from last tick."""
    after=utc(after)
    for i in range(9):
        day=(after+timedelta(days=i)).date()
        candidate=datetime(day.year,day.month,day.day,spec['hour_utc'],spec['minute_utc'],tzinfo=timezone.utc)
        if candidate>after and (spec['frequency']=='daily' or candidate.weekday()==spec['weekday_utc']):
            return candidate
    fail(409,'Invalid executive reporting recurrence')


def evidence(kind,ident,revision=None,digest=None):
    return {'kind':kind,'id':ident,'revision':revision,'digest':digest}


def bounded_ids(items,limit=12):
    return items[:limit]


def capture(db,wid,actor,store=None):
    """Read and validate canonical sources; no invented metrics or cross-currency sum.

    This is also the freshness fingerprint input for later review. The persisted
    text is frozen historical *internal* evidence, never verified real-world truth.
    """
    w,_=authority(db,wid,actor)
    finance=fin.dashboard(db,wid,actor)  # verifies original ledger receipts/balances
    entries=rows(db,m.FinanceEntry,wid,'finance_entries')
    # The complete bounded source fingerprint includes rows outside the most
    # recent dashboard page, even though its UI only displays the latest 250.
    posted=[x for x in entries if x.state=='posted']
    posted.sort(key=lambda x:x.id)
    revenue=defaultdict(int);expense=defaultdict(int)
    for x in posted:
        if x.kind=='revenue':revenue[x.currency]+=x.amount_minor
        elif x.kind=='expense':expense[x.currency]+=x.amount_minor
    budgets=rows(db,m.FinanceBudget,wid,'finance_entries')
    finance_evidence=bounded_ids([evidence('finance_entry',x.id,x.revision,x.entry_digest) for x in posted])
    finance_evidence.append(evidence('finance_receipt_head',wid,w.finance_revision,w.finance_receipt_digest))
    finance_claim={'id':'finance','title':'Posted corporate ledger','quality':'owner_reviewed_internal_not_bank_verified',
        'value':{'revenue_minor_by_currency':dict(sorted(revenue.items())) or None,
                 'expense_minor_by_currency':dict(sorted(expense.items())) or None,
                 'posted_entries':len(posted)},
        'evidence':finance_evidence,
        'limitations':['Missing revenue and expenses are unknown, not zero','No FX mixing or external payment/bank verification']}
    use=sorted(rows(db,m.ModelUsage,wid,'model_usage'),key=lambda x:x.id)
    model=finance['model_ledger_separate']
    model_claim={'id':'model_costs','title':'Separately settled model usage','quality':'internal_usage_ledger_not_provider_invoice',
        'value':{'currency':'USD','unit':'microUSD','settled_micro':model['settled_micro_usd'] if model['settled_records'] else None,
                 'settled_records':model['settled_records'],'unsettled_or_unknown_records':model['unsettled_or_unknown_records']},
        'evidence':bounded_ids([evidence('model_usage',u.id,None,canonical_hash({
           'run_id':u.run_id,'status':u.status,'settled_micro':u.settled_micro,'reserved_micro':u.reserved_micro})) for u in use]),
        'limitations':['Not part of posted corporate finance','Unsettled usage is unknown, not zero']}
    # The BI reader re-verifies current source lineage. Stale/unverified BI
    # pipelines are counted as exceptions, never silently reported as KPIs.
    bi_reports=sorted(rows(db,m.BIPipelineRun,wid,'briefings'),key=lambda p:(p.created_at,p.id),reverse=True)
    approved=[p for p in bi_reports if p.state=='approved'][:LIMITS['bi']]
    kpi_values=[];kpi_invalid=[];bi_fingerprint=[]
    for p in approved:
        bi.pipeline_view(p)
        source_status='unverified'
        if store is not None:
            info=bi.read_pipeline(db,wid,actor,p.id,store)
            source_status=info['source_freshness']
        if source_status!='current':
            kpi_invalid.append(p.id)
        else:
            # Summary of actual typed KPI rows, no extrapolated KPI targets.
            kpi_values.append({'report_id':p.id,'result_digest':p.result_digest,
               'series':p.result.get('series',[])[:18], 'quality':'current_internal_calculation'})
        bi_fingerprint.append({'id':p.id,'status':source_status,'digest':p.result_digest,
                               'source':p.source_digest,'state':p.state})
    kpi_claim={'id':'kpis','title':'Reviewed BI KPIs','quality':'current_internal_only' if kpi_values else 'unknown',
        'value':{'current_reports':kpi_values,'unverified_or_stale_count':len(kpi_invalid)},
        'evidence':[evidence('bi_pipeline',p.id,p.revision,p.result_digest) for p in approved],
        'limitations':['Only current owner-reviewed BI reports; owner-entered/external source truth is not independently verified']}
    decision.check_chain(db,w)
    cycles=sorted(rows(db,m.ExecutiveCycle,wid,'decisions'),key=lambda p:p.id)
    decisions=[{'id':c.id,'state':c.state,'revision':c.revision,
                'selected_option':c.selected_option,'source_digest':c.source_digest} for c in cycles]
    decision_claim={'id':'decisions','title':'Executive decision cycles','quality':'internal_status_not_business_outcome',
        'value':{'cycles':len(cycles),'states':dict(sorted(Counter(c.state for c in cycles).items()))},
        'evidence':bounded_ids([evidence('executive_cycle',c.id,c.revision,c.source_digest) for c in cycles]),
        'limitations':['An approved/admitted decision does not prove execution or a business outcome']}
    risk_report=risk.dashboard(db,wid,actor)
    warnings=sorted(rows(db,m.RiskWarning,wid,'risks'),key=lambda a:a.id)
    open_warnings=[x for x in warnings if x.state=='open']
    risk_claim={'id':'risk','title':'Internal risk and escalation','quality':'owner_reviewed_internal_not_continuous_monitoring',
        'value':{'active_risk_cases':risk_report['counts']['active'],
                'open_escalations':len(open_warnings),'recorded_warnings':len(warnings)},
        'evidence':bounded_ids([evidence('risk_warning',x.id,x.revision,x.observation_digest) for x in open_warnings])+
            [evidence('risk_receipt_head',wid,w.risk_intelligence_revision,w.risk_intelligence_digest)],
        'limitations':['Risk monitoring requires manual evaluations; no independent early-warning service']}
    unknowns=['Actual bank balances, external revenue and cash movements have not been independently verified',
              'Business decisions and risk reports are not independent outcome measurements']
    if not posted:unknowns.append('No posted finance transactions; revenue and expenses unknown')
    if not any(x.kind=='revenue' for x in posted):unknowns.append('No posted revenue records')
    if not any(x.kind=='expense' for x in posted):unknowns.append('No posted expense records')
    if not approved:unknowns.append('No approved BI pipelines for KPI reporting')
    elif not kpi_values:unknowns.append('No approved BI KPI report has currently revalidated source data')
    if not cycles:unknowns.append('No recorded executive decision cycles')
    if not use:unknowns.append('No model usage records; actual model costs unknown')
    exceptions=[]
    if open_warnings:exceptions.append({'kind':'risk_escalation','count':len(open_warnings),'source_ids':bounded_ids([x.id for x in open_warnings])})
    if model['unsettled_or_unknown_records']:exceptions.append({'kind':'unsettled_model_usage',
        'count':model['unsettled_or_unknown_records'],'source_ids':[]})
    if kpi_invalid:exceptions.append({'kind':'stale_or_unverified_kpis','count':len(kpi_invalid),'source_ids':kpi_invalid})
    ledger_data=[(x.id,x.kind,x.state,x.currency,x.amount_minor,x.entry_digest,x.revision) for x in sorted(entries,key=lambda r:r.id)]
    budget_data=[(b.id,b.currency,b.period,b.limit_minor,b.posted_minor,b.committed_minor,b.held_minor,b.revision) for b in sorted(budgets,key=lambda r:r.id)]
    use_data=[(u.id,u.run_id,u.status,u.settled_micro,u.reserved_micro) for u in use]
    risk_data=[(a.id,a.revision,a.state,a.observation_digest) for a in warnings]
    basis={'finance_head':w.finance_receipt_digest,'finance_revision':w.finance_revision,'finance_entries':ledger_data,
        'finance_budgets':budget_data,'model_usage':use_data,
        'bi_receipt_head':w.business_intelligence_digest,'bi_reports':bi_fingerprint,
        'executive_receipt_head':w.executive_receipt_digest,'executive_decisions':decisions,
        'risk_receipt_head':w.risk_intelligence_digest,'risk_warnings':risk_data,
        'risk_case_counts':risk_report['counts']}
    return {'claims':[finance_claim,model_claim,kpi_claim,decision_claim,risk_claim],
        'unknowns':unknowns,'exceptions':exceptions},canonical_hash(basis)


def create_briefing(db,wid,actor,title,request_key,store=None,policy=None,due=None):
    w,_=authority(db,wid,actor,lock=True)
    rs=chain(db,w)
    existing=next((x for x in rows(db,m.ExecutiveBriefing,wid,'briefings') if x.request_key==request_key),None)
    if existing:
        view=briefing_view(existing,rs,include=True)
        if existing.snapshot['title']!=title or existing.policy_id!=(policy.id if policy else None) or iso(existing.scheduled_for)!=iso(due):
            fail(409,'Executive report idempotency key already used with different request')
        return view
    claims,source_digest=capture(db,wid,actor,store)
    at=m.now()
    finance_claim=claims['claims'][0]['value']
    line='Posted ledger: '+str(finance_claim['posted_entries'])+' records; amounts separated by currency.'
    risk_count=claims['claims'][-1]['value']['open_escalations']
    narrative=(f'{title}. Internal executive briefing generated {iso(at)}. '
        f'{line} {claims["claims"][3]["value"]["cycles"]} decision cycles recorded; '
        f'{risk_count} open recorded risk escalations; '
        f'{len(claims["exceptions"])} internal exception categories. '
        f'{len(claims["unknowns"])} unknown/disclosure items. '
        'No figures represent independently verified sales, bank balances, market truth or business outcomes. '
        'Review claim source references in the text report before acting.')
    snap={'title':title,'generated_at':iso(at),'scheduled_for':iso(due),
        'source_digest':source_digest,'claims':claims['claims'],
        'unknowns':claims['unknowns'],'exceptions':claims['exceptions'],
        'briefing_text':narrative[:1100],'data_classification':'private_company_owner_only',
        'review_required':True,'external_delivery':False,'automatic_actions':False,
        'external_outcomes_verified':False,
        'disclosure':'Internal owner-entered and canonical software records. A report is not an audit or independent verification.'}
    digest=canonical_hash(snap)
    item=m.ExecutiveBriefing(workspace_id=wid,actor_id=actor,request_key=request_key,
        policy_id=policy.id if policy else None,scheduled_for=due,snapshot=snap,
        snapshot_digest=digest,source_digest=source_digest,
        inbox_at=at if policy else None,created_at=at)
    db.add(item);db.flush()
    receipt(db,w,actor,'briefing.created',{'id':item.id,'digest':digest,'source_digest':source_digest,
        'scheduled':bool(policy),'due_at':iso(due),'delivered_in_app_unreviewed':bool(policy)})
    return briefing_view(item,chain(db,w),include=True)


def current_source(db,wid,actor,brief,store=None):
    _,observed=capture(db,wid,actor,store)
    return observed==brief.source_digest


def read_briefing(db,wid,actor,rid,store=None):
    w,_=authority(db,wid,actor)
    rs=chain(db,w)
    item=lookup(db,m.ExecutiveBriefing,wid,rid,'Executive briefing')
    data=briefing_view(item,rs,include=True)
    try:
        data['source_freshness']='current' if current_source(db,wid,actor,item,store) else 'changed_since_generation'
    except HTTPException:
        data['source_freshness']='source_verification_failed'
    return data


def dashboard(db,wid,actor):
    w,_=authority(db,wid,actor)
    rs=chain(db,w)
    pol=sorted(rows(db,m.ExecutiveReportPolicy,wid,'policies'),key=lambda x:(x.created_at,x.id),reverse=True)
    items=sorted(rows(db,m.ExecutiveBriefing,wid,'briefings'),key=lambda x:(x.created_at,x.id),reverse=True)
    return {'company_id':wid,'revision':w.executive_reporting_revision,'receipt_head':w.executive_reporting_digest,
        'policies':[policy_view(p,rs) for p in pol],
        'briefings':[briefing_view(x,rs) for x in items[:75]],
        'inbox_count':sum(x.inbox_at is not None for x in items),
        'pending_review':sum(x.state=='unreviewed' for x in items),
        'scheduled_delivery':'worker_to_private_in_app_inbox_only','external_delivery':False,
        'independent_business_outcome_verification':False,
        'voice_available_only_with_local_adapter':True}


def history(db,wid,actor):
    w,_=authority(db,wid,actor)
    return {'company_id':wid,'head':w.executive_reporting_digest,
        'receipts':[{'seq':x.seq,'kind':x.kind,'actor_id':x.actor_id,'payload':x.payload,
            'digest':x.digest,'previous_digest':x.previous_digest,'created_at':iso(x.created_at)}
            for x in chain(db,w)[-150:][::-1]]}


def policy_create(db,wid,actor,p):
    w,_=authority(db,wid,actor,lock=True);rs=chain(db,w)
    spec={k:p[k] for k in ('name','frequency','hour_utc','minute_utc','weekday_utc')}
    if spec['frequency']=='daily' and spec['weekday_utc'] is not None:fail(422,'Daily schedule cannot specify weekday')
    if spec['frequency']=='weekly' and spec['weekday_utc'] is None:fail(422,'Weekly schedule requires weekday')
    digest=canonical_hash(spec)
    existing=next((x for x in rows(db,m.ExecutiveReportPolicy,wid,'policies') if x.request_key==p['request_key']),None)
    if existing:
        if existing.spec_digest!=digest:fail(409,'Schedule request key reused')
        return policy_view(existing,rs)
    item=m.ExecutiveReportPolicy(workspace_id=wid,actor_id=actor,request_key=p['request_key'],
        spec=spec,spec_digest=digest)
    db.add(item);db.flush()
    receipt(db,w,actor,'policy.created',{'id':item.id,'digest':digest})
    return policy_view(item,chain(db,w))


def policy_review(db,wid,actor,rid,p):
    w,_=authority(db,wid,actor,lock=True);rs=chain(db,w)
    item=lookup(db,m.ExecutiveReportPolicy,wid,rid,'Executive schedule')
    policy_view(item,rs)
    if item.state!='draft' or item.revision!=p['revision'] or item.spec_digest!=p['spec_digest']:
        fail(409,'Exact draft schedule and revision required')
    if not p['confirm_internal_inbox_only']:
        fail(409,'Owner must acknowledge in-app-only scheduled delivery')
    item.state='active' if p['decision']=='approve' else 'rejected'
    item.next_due_at=next_due(item.spec,m.now()) if item.state=='active' else None
    item.revision=1;item.reviewed_by=actor
    receipt(db,w,actor,'policy.reviewed',{'id':item.id,'digest':item.spec_digest,
        'decision':item.state,'revision':item.revision})
    return policy_view(item,chain(db,w))


def policy_control(db,wid,actor,rid,p):
    w,_=authority(db,wid,actor,lock=True);rs=chain(db,w)
    item=lookup(db,m.ExecutiveReportPolicy,wid,rid,'Executive schedule')
    policy_view(item,rs)
    if item.revision!=p['revision'] or item.state not in ('active','paused') or (
        p['action']=='pause' and item.state!='active') or (
        p['action']=='resume' and item.state!='paused'):
        fail(409,'Schedule revision or control state changed')
    item.state='paused' if p['action']=='pause' else 'active'
    item.next_due_at=None if item.state=='paused' else next_due(item.spec,m.now())
    item.revision+=1
    receipt(db,w,actor,'policy.controlled',{'id':item.id,'action':p['action'],
        'revision':item.revision,'due_at':iso(item.next_due_at)})
    return policy_view(item,chain(db,w))


def review_briefing(db,wid,actor,rid,p,store=None):
    w,_=authority(db,wid,actor,lock=True);rs=chain(db,w)
    item=lookup(db,m.ExecutiveBriefing,wid,rid,'Executive briefing')
    briefing_view(item,rs)
    if item.state!='unreviewed' or item.revision!=p['revision'] or item.snapshot_digest!=p['snapshot_digest']:
        fail(409,'Executive briefing already reviewed or changed')
    if not current_source(db,wid,actor,item,store):
        fail(409,'Underlying executive reporting source changed; generate a new report')
    if item.snapshot['unknowns'] and not p['acknowledge_unknowns']:
        fail(409,'Unknown data and source limitations require explicit owner acknowledgement')
    item.state='approved' if p['decision']=='approve' else 'rejected'
    item.revision=1;item.reviewed_by=actor;item.reviewed_at=m.now()
    if item.state=='approved':item.inbox_at=m.now()
    receipt(db,w,actor,'briefing.reviewed',{'id':item.id,'decision':item.state,
        'digest':item.snapshot_digest,'revision':1,'unknowns_acknowledged':p['acknowledge_unknowns'],
        'delivery_channel':'private_in_app' if item.inbox_at else None})
    return briefing_view(item,chain(db,w),include=True)


def tick(factory,store=None,limit=4):
    """Worker-only, bounded scheduled in-app report delivery; no external calls.

    The single company row is serialized with the existing PostgreSQL lock.
    SQLite's local worker is single-process only; real multi-host behavior
    requires PostgreSQL validation before a production claim.
    """
    done=0
    for _ in range(limit):
        with factory.begin() as db:
            current=m.now()
            ids=db.scalars(select(m.ExecutiveReportPolicy.id).where(
                m.ExecutiveReportPolicy.state=='active',
                m.ExecutiveReportPolicy.next_due_at<=current)
                .order_by(m.ExecutiveReportPolicy.next_due_at,m.ExecutiveReportPolicy.id).limit(12)).all()
            if not ids:break
            completed=False
            for pid in ids:
                p=db.get(m.ExecutiveReportPolicy,pid,populate_existing=True)
                _lock_workspace(db,p.workspace_id)
                db.refresh(p)
                if p.state!='active' or p.next_due_at is None or utc(p.next_due_at)>m.now():continue
                w=db.get(m.Workspace,p.workspace_id)
                if w is None or w.state!='active':continue
                owner=db.scalar(select(m.Membership).where(
                    m.Membership.workspace_id==p.workspace_id,
                    m.Membership.user_id==p.actor_id,m.Membership.role=='owner'))
                if owner is None:
                    p.state='paused';p.next_due_at=None;p.revision+=1
                    receipt(db,w,p.actor_id,'policy.controlled',{'id':p.id,'action':'pause',
                        'revision':p.revision,'due_at':None,'reason':'owner_role_revoked'})
                    completed=True;break
                due=utc(p.next_due_at)
                req='scheduled:'+p.id+':'+due.strftime('%Y%m%dT%H%MZ')
                # Scheduled reports are marked unreviewed on delivery.
                create_briefing(db,p.workspace_id,p.actor_id,p.spec['name'],req,store,p,due)
                p.last_due_at=due;p.next_due_at=next_due(p.spec,m.now())
                receipt(db,w,p.actor_id,'policy.delivered',{'id':p.id,
                    'due_at':iso(due),'processed_at':iso(m.now()),'channel':'private_in_app_unreviewed'})
                completed=True;done+=1;break
            if not completed:break
    return done
