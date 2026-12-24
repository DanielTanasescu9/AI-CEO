"""Milestone 45 Financial Intelligence: deterministic, source-fenced, advisory ONLY.

Every source is an existing Milestone-40 internal record with locally verified artifact
bytes and company-scoped finance receipt-chain proof. No bank, settlement, FX,
tax, payroll, receivables, audited margin, real cash or automatic capital use.
"""
from __future__ import annotations
import calendar
from collections import defaultdict
from datetime import date, datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from . import corporate_finance as fin
from .services import audit
from .workflows import canonical_hash

MAX_ANALYSES=200
MAX_SCENARIOS=700
MAX_PROPOSALS=700
MAX_RECEIPTS=16000
MAX_ENTRIES=5000
MAX_PERIODS=12
MAX_FORECAST=6
MAX_MINOR=1_000_000_000_000


def fail(code,message):raise HTTPException(code,message)


def utc(value):
    if value is None:return None
    if value.tzinfo is None:value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def authority(db,wid,actor,lock=False):return fin.authority(db,wid,actor,lock)


def record(db,cls,wid,ident,label):return fin.record(db,cls,wid,ident,label)


def rows(db,cls,wid,limit):
    data=db.scalars(select(cls).where(cls.workspace_id==wid).limit(limit+1)).all()
    if len(data)>limit:fail(409,'Financial intelligence source capacity exceeded; reconcile or archive before continuing')
    return data


def chain(db,w):
    data=rows(db,m.FinancialIntelligenceReceipt,w.id,MAX_RECEIPTS)
    data.sort(key=lambda x:x.seq);prev=None
    for number,r in enumerate(data,1):
        envelope={'workspace_id':w.id,'seq':r.seq,'actor_id':r.actor_id,'kind':r.kind,
            'payload':r.payload,'previous_digest':r.previous_digest,'created_at':utc(r.created_at)}
        if r.seq!=number or r.previous_digest!=prev or r.digest!=canonical_hash(envelope):
            fail(409,'Financial intelligence audit-chain integrity failed')
        prev=r.digest
    if w.financial_intelligence_sequence!=len(data) or w.financial_intelligence_digest!=prev:
        fail(409,'Financial intelligence receipt head mismatch')
    return data


def receipt(db,w,actor,kind,payload):
    chain(db,w)
    if w.financial_intelligence_sequence>=MAX_RECEIPTS:fail(409,'Financial intelligence audit capacity exhausted')
    at=m.now();seq=w.financial_intelligence_sequence+1
    envelope={'workspace_id':w.id,'seq':seq,'actor_id':actor,'kind':kind,
        'payload':payload,'previous_digest':w.financial_intelligence_digest,'created_at':utc(at)}
    digest=canonical_hash(envelope)
    db.add(m.FinancialIntelligenceReceipt(workspace_id=w.id,actor_id=actor,seq=seq,
        kind=kind,payload=payload,previous_digest=w.financial_intelligence_digest,
        digest=digest,created_at=at))
    w.financial_intelligence_sequence=seq
    w.financial_intelligence_digest=digest
    w.financial_intelligence_revision+=1
    audit(db,w.id,actor,'financial_intelligence.'+kind,
        {'object_id':payload.get('id'),'receipt_digest':digest})
    db.flush()


def period_range(start,end):
    a=fin.calendar_month(start);b=fin.calendar_month(end)
    i=int(a[:4])*12+int(a[5:])-1;j=int(b[:4])*12+int(b[5:])-1
    if j<i or j-i+1>MAX_PERIODS:fail(422,'Financial period must be chronological and at most 12 calendar months')
    return [f'{(x//12):04d}-{x%12+1:02d}' for x in range(i,j+1)]


def month_after(month,step):
    j=int(month[:4])*12+int(month[5:])-1+step
    if not 1<=j//12<=9999:fail(422,'Financial forecast crosses the supported YYYY-MM calendar range')
    return f'{j//12:04d}-{j%12+1:02d}'


def days_of(month):return calendar.monthrange(int(month[:4]),int(month[5:]))[1]


def current(db,row,revision):
    if type(revision)!=int or row.revision!=revision:fail(409,'Financial intelligence revision changed; refresh and review again')


def checked(db,wid,actor):
    w,_=authority(db,wid,actor)
    chain(db,w)
    fin.verify_chain(db,w)
    fin.verify_balances(db,wid)
    return w


def snapshot(db,wid,actor,spec,store):
    """Re-read the canonical books, and verify every included artifact and row.

    This is a digest of *internal* postings, not an external financial statement.
    Any later finance revision invalidates approval until a new analysis is made.
    """
    w=checked(db,wid,actor)
    ccy=fin.currency(spec['currency']);months=period_range(spec['start_period'],spec['end_period'])
    centers=rows(db,m.FinanceCostCenter,wid,fin.LIMITS['centers'])
    if not any(c.currency==ccy for c in centers):fail(422,'No registered cost center with this currency in the selected company')
    categories=rows(db,m.FinanceCategory,wid,fin.LIMITS['categories'])
    center_map={c.id:c for c in centers};cat_map={x.id:x for x in categories}
    all_entries=rows(db,m.FinanceEntry,wid,MAX_ENTRIES)
    all_budgets=rows(db,m.FinanceBudget,wid,fin.LIMITS['budgets'])
    in_scope=[e for e in all_entries if spec['start_period']<=e.incurred_on[:7]<=spec['end_period']]
    selected=[e for e in in_scope if e.currency==ccy]
    omissions=defaultdict(int)
    for e in in_scope:
        if e.currency!=ccy:omissions[e.currency]+=1
    period_map={p:{'period':p,'days':days_of(p),'posted_revenue_minor':0,
        'posted_expense_minor':0,'posted_revenue_count':0,'posted_expense_count':0,
        'pending_revenue_count':0,'pending_expense_count':0,
        'rejected_or_draft_count':0,'authorized_budget_minor':0,
        'expense_held_minor':0,'expense_committed_minor':0,
        'budget_posted_minor':0,'unspent_budget_authority_minor':0,
        'posted_to_budget_variance_minor':0,
        'margin_minor':None,'margin_basis_points':None,
        'internal_net_posted_delta_minor':0,'actual_cash_flow_minor':None,
        'closing_bank_balance_minor':None,'missing_data':[]} for p in months}
    e_sources=[]
    for e in sorted(selected,key=lambda x:(x.incurred_on,x.id)):
        fin.calendar_day(e.incurred_on)
        center,category=fin.verified_entry(db,wid,e,store)
        if center.id not in center_map or category.id not in cat_map:fail(409,'Finance catalog source is no longer consistent')
        if e.kind not in ('revenue','expense') or e.state not in ('draft','submitted','approved','posted','rejected'):
            fail(409,'Unknown internal financial entry kind or state')
        p=period_map[e.incurred_on[:7]]
        if e.state=='posted':
            p['posted_'+e.kind+'_minor']+=e.amount_minor
            p['posted_'+e.kind+'_count']+=1
        elif e.state in ('submitted','approved'):
            p['pending_'+e.kind+'_count']+=1
        else:p['rejected_or_draft_count']+=1
        e_sources.append({'id':e.id,'entry_digest':e.entry_digest,'revision':e.revision,
            'state':e.state,'source_sha256':e.source_sha256,'source_artifact_id':e.source_artifact_id,
            'kind':e.kind,'currency':e.currency,'minor':e.amount_minor,
            'date':e.incurred_on,'cost_center_id':e.cost_center_id,
            'category_id':e.category_id,'reviewed_at':utc(e.reviewed_at),
            'reconciled_at':utc(e.reconciled_at)})
    b_sources=[]
    for b in sorted(all_budgets,key=lambda x:(x.period,x.cost_center_id)):
        if b.period not in period_map:continue
        c=center_map.get(b.cost_center_id)
        if c is None or c.currency!=b.currency:fail(409,'Finance budget center or currency changed')
        if b.currency!=ccy:continue
        p=period_map[b.period]
        p['authorized_budget_minor']+=b.limit_minor
        p['expense_held_minor']+=b.held_minor
        p['expense_committed_minor']+=b.committed_minor
        p['budget_posted_minor']+=b.posted_minor
        p['unspent_budget_authority_minor']+=b.limit_minor-b.held_minor-b.committed_minor-b.posted_minor
        b_sources.append({'id':b.id,'center_id':b.cost_center_id,'period':b.period,
            'revision':b.revision,'currency':b.currency,'limit_minor':b.limit_minor,
            'held_minor':b.held_minor,'committed_minor':b.committed_minor,'posted_minor':b.posted_minor})
    for p in period_map.values():
        p['internal_net_posted_delta_minor']=p['posted_revenue_minor']-p['posted_expense_minor']
        p['posted_to_budget_variance_minor']=p['authorized_budget_minor']-p['posted_expense_minor']
        if p['posted_revenue_count'] and p['posted_expense_count']:
            p['margin_minor']=p['internal_net_posted_delta_minor']
            p['margin_basis_points']=(p['margin_minor']*10000//p['posted_revenue_minor']) if p['posted_revenue_minor'] else None
        else:
            p['missing_data']+=[kind+' posting evidence missing' for kind in ('revenue','expense') if not p['posted_'+kind+'_count']]
        if p['pending_revenue_count'] or p['pending_expense_count']:
            p['missing_data'].append('Unposted or unsettled internal entries are excluded')
        if p['posted_expense_minor']!=p['budget_posted_minor']:
            # Imported/mismatched sources must not become silently reconciled.
            fail(409,'Posted finance expense entries do not reconcile to budget postings for month and currency')
    sources={'finance_revision':w.finance_revision,'finance_receipt_sequence':w.finance_receipt_sequence,
        'finance_receipt_digest':w.finance_receipt_digest,
        'centers':[{'id':c.id,'code':c.code,'currency':c.currency,'state':c.state,
            'revision':c.revision,'owner_member_id':c.owner_member_id} for c in sorted(centers,key=lambda x:x.id) if c.currency==ccy],
        'categories':[{'id':c.id,'kind':c.kind,'state':c.state,'revision':c.revision}
            for c in sorted(categories,key=lambda x:x.id)],
        'entries':e_sources,'budgets':b_sources,'excluded_other_currency_entries':dict(sorted(omissions.items()))}
    results=list(period_map.values())
    return {'scope':'company_only','company_id':wid,'currency':ccy,
        'minor_unit_digits':fin.CURRENCY_DIGITS[ccy],
        'start_period':months[0],'end_period':months[-1],
        'periods':results,'source':sources,'source_digest':canonical_hash(sources),
        'total_revenue_posted_minor':sum(x['posted_revenue_minor'] for x in results),
        'total_expense_posted_minor':sum(x['posted_expense_minor'] for x in results),
        'internal_net_posted_delta_minor':sum(x['internal_net_posted_delta_minor'] for x in results),
        'actual_cash_flow_minor':None,'bank_balance_minor':None,
        'all_periods_have_margins':all(x['margin_minor'] is not None for x in results),
        'valid_real_world_revenue':False,'externally_reconciled':False,'model_spend_ledger_included':False,
        'disclosure':'Internal owner-posted receipts only. Net posting is NOT bank cash flow, profit, tax, verified revenue, settlement or financial advice. No FX is applied.'}


def anchored_lifecycle(db,wid,kind,entity,creation):
    """Bind mutable record fields to the *unchanged* company receipt chain.

    This rules out rewriting a row and recalculating its local digest without
    also breaking the original hash-chained creation/review receipt. It does not
    protect against an administrator with complete control of every ledger.
    """
    r=m.FinancialIntelligenceReceipt
    evidence=db.scalars(select(r).where(r.workspace_id==wid,
        r.kind.in_((kind+'.create',kind+'.review')),
        r.payload['id'].as_string()==entity.id)).all()
    creates=[x for x in evidence if x.kind==kind+'.create']
    reviews=[x for x in evidence if x.kind==kind+'.review']
    if len(creates)!=1 or creates[0].actor_id!=entity.actor_id or any(
            creates[0].payload.get(k)!=v for k,v in creation.items()):
        fail(409,'Financial intelligence original creation receipt changed or is absent')
    if entity.revision==0:
        if entity.state!='draft' or entity.reviewed_by is not None or entity.reviewed_at is not None or reviews:
            fail(409,'Financial intelligence unreviewed lifecycle evidence is contradictory')
        return
    if entity.revision!=1 or entity.state not in ('approved','rejected') or len(reviews)!=1 or (
        entity.reviewed_by is None or entity.reviewed_at is None or
        reviews[0].actor_id!=entity.reviewed_by or
        reviews[0].payload.get('state')!=entity.state or
        reviews[0].payload.get('revision')!=entity.revision):
        fail(409,'Financial intelligence reviewed lifecycle evidence is contradictory')
    if kind=='scenario' and reviews[0].payload.get('option')!=entity.selected_option:
        fail(409,'Financial scenario receipt does not match chosen alternative')
    key={'analysis':'snapshot_digest','scenario':'forecast_digest',
        'proposal':'proposal_digest'}[kind]
    if reviews[0].payload.get(key)!=getattr(entity,key):
        fail(409,'Financial intelligence owner review receipt does not match frozen source')


def verify_analysis(db,wid,a):
    a=record(db,m.FinancialAnalysis,wid,a.id,'Financial analysis')
    if canonical_hash(a.spec)!=a.spec_digest or canonical_hash(a.snapshot)!=a.snapshot_digest:
        fail(409,'Financial analysis specification or immutable snapshot was modified')
    if (a.spec.get('currency')!=a.snapshot.get('currency') or
        a.spec.get('start_period')!=a.snapshot.get('start_period') or
        a.spec.get('end_period')!=a.snapshot.get('end_period') or
        a.snapshot.get('company_id')!=wid):
        fail(409,'Financial analysis company, period or currency integrity mismatch')
    anchored_lifecycle(db,wid,'analysis',a,{'snapshot_digest':a.snapshot_digest,
        'spec_digest':a.spec_digest,'source_digest':a.snapshot['source_digest'],
        'currency':a.spec['currency']})
    return a


def source_current(db,wid,actor,a,store):
    observed=snapshot(db,wid,actor,a.spec,store)
    if canonical_hash(observed)!=a.snapshot_digest:
        fail(409,'Canonical corporate finance sources changed; create a new analysis and obtain fresh approval')
    return observed


def analysis_view(a):
    return {'id':a.id,'request_key':a.request_key,'spec':a.spec,'spec_digest':a.spec_digest,
        'snapshot':a.snapshot,'snapshot_digest':a.snapshot_digest,'state':a.state,
        'revision':a.revision,'reviewed_by':a.reviewed_by,'reviewed_at':utc(a.reviewed_at),'created_at':utc(a.created_at)}


def scenario_view(s):
    return {'id':s.id,'analysis_id':s.analysis_id,'request_key':s.request_key,
        'assumptions':s.assumptions,'forecast':s.forecast,'forecast_digest':s.forecast_digest,
        'basis_digest':s.basis_digest,'selected_option':s.selected_option,'state':s.state,
        'revision':s.revision,'reviewed_by':s.reviewed_by,'reviewed_at':utc(s.reviewed_at),'created_at':utc(s.created_at)}


def proposal_view(p):
    return {'id':p.id,'scenario_id':p.scenario_id,'request_key':p.request_key,'budget_id':p.budget_id,
        'proposed_minor':p.proposed_minor,'reason':p.reason,'source_digest':p.source_digest,
        'budget_digest':p.budget_digest,'proposal_digest':p.proposal_digest,'state':p.state,
        'revision':p.revision,'reviewed_by':p.reviewed_by,'reviewed_at':utc(p.reviewed_at),
        'created_at':utc(p.created_at),'reserves_funds':False,'transfers_money':False}


def dashboard(db,wid,actor):
    w=checked(db,wid,actor)
    analyses=rows(db,m.FinancialAnalysis,wid,MAX_ANALYSES)
    scenarios=rows(db,m.FinancialScenario,wid,MAX_SCENARIOS)
    proposals=rows(db,m.FinancialProposal,wid,MAX_PROPOSALS)
    for a in analyses:verify_analysis(db,wid,a)
    for s in scenarios:verify_scenario(db,wid,s)
    for p in proposals:verify_proposal(db,wid,p)
    return {'company_id':wid,'revision':w.financial_intelligence_revision,
        'receipt_head':w.financial_intelligence_digest,
        'analyses':[analysis_view(a) for a in sorted(analyses,key=lambda x:(x.created_at,x.id),reverse=True)[:100]],
        'scenarios':[scenario_view(s) for s in sorted(scenarios,key=lambda x:(x.created_at,x.id),reverse=True)[:100]],
        'proposals':[proposal_view(p) for p in sorted(proposals,key=lambda x:(x.created_at,x.id),reverse=True)[:100]],
        'count':{'analyses':len(analyses),'scenarios':len(scenarios),'proposals':len(proposals)},
        'disclosure':{'mode':'reviewed internal finance estimates; no bank/provider validation',
            'currency':'strictly isolated, exact minor units, no implicit FX',
            'cash_flow':'net internal posted amounts only; opening and closing cash unknown',
            'approval_effects':'none: no payments, no budget holds, no AI cost ledger changes',
            'taxes_payroll_bank_links':False,'external_accuracy_verified':False}}


def history(db,wid,actor):
    w=checked(db,wid,actor);rs=chain(db,w)
    return {'company_id':wid,'revision':w.financial_intelligence_revision,
        'head':w.financial_intelligence_digest,'receipts':[{'seq':r.seq,'kind':r.kind,'actor_id':r.actor_id,
            'payload':r.payload,'digest':r.digest,'previous_digest':r.previous_digest,'created_at':utc(r.created_at)}
            for r in rs[-150:][::-1]]}


def create_analysis(db,wid,actor,p,store):
    w,_=authority(db,wid,actor,True)
    checked(db,wid,actor)
    data={'title':p['title'],'currency':p['currency'],
        'start_period':p['start_period'],'end_period':p['end_period']}
    spec_hash=canonical_hash(data)
    existing=db.scalar(select(m.FinancialAnalysis).where(m.FinancialAnalysis.workspace_id==wid,
        m.FinancialAnalysis.request_key==p['request_key']))
    if existing:
        verify_analysis(db,wid,existing)
        if existing.spec_digest!=spec_hash:fail(409,'Analysis request-key replay conflicts with original request')
        return analysis_view(existing)
    if len(rows(db,m.FinancialAnalysis,wid,MAX_ANALYSES))>=MAX_ANALYSES:fail(409,'Analysis capacity reached')
    observed=snapshot(db,wid,actor,data,store)
    a=m.FinancialAnalysis(workspace_id=wid,actor_id=actor,request_key=p['request_key'],
        spec=data,spec_digest=spec_hash,snapshot=observed,snapshot_digest=canonical_hash(observed))
    db.add(a);db.flush()
    receipt(db,w,actor,'analysis.create',{'id':a.id,'snapshot_digest':a.snapshot_digest,
        'spec_digest':a.spec_digest,'source_digest':observed['source_digest'],
        'currency':data['currency']})
    return analysis_view(a)


def review_analysis(db,wid,actor,ident,p,store):
    w,_=authority(db,wid,actor,True)
    a=verify_analysis(db,wid,record(db,m.FinancialAnalysis,wid,ident,'Financial analysis'))
    current(db,a,p['revision']);checked(db,wid,actor)
    if a.state!='draft':fail(409,'Financial analysis has already been reviewed; new evidence needs a new request')
    if p['snapshot_digest']!=a.snapshot_digest:fail(409,'Financial analysis review snapshot digest changed')
    source_current(db,wid,actor,a,store)
    if p['decision']=='approve':
        if not any(x['posted_revenue_count'] for x in a.snapshot['periods']) or not any(x['posted_expense_count'] for x in a.snapshot['periods']):
            fail(409,'Cannot approve a revenue/cost analysis without both posted revenue and posted expense evidence')
        a.state='approved'
    else:a.state='rejected'
    a.reviewed_by=actor;a.reviewed_at=m.now();a.revision+=1
    receipt(db,w,actor,'analysis.review',{'id':a.id,'state':a.state,'snapshot_digest':a.snapshot_digest,'revision':a.revision})
    return analysis_view(a)


def detail(db,wid,actor,ident,store):
    checked(db,wid,actor)
    a=verify_analysis(db,wid,record(db,m.FinancialAnalysis,wid,ident,'Financial analysis'))
    scenarios=[x for x in rows(db,m.FinancialScenario,wid,MAX_SCENARIOS) if x.analysis_id==a.id]
    for s in scenarios:verify_scenario(db,wid,s)
    proposals=[x for x in rows(db,m.FinancialProposal,wid,MAX_PROPOSALS) if x.scenario_id in {s.id for s in scenarios}]
    for p in proposals:verify_proposal(db,wid,p)
    # Historical records stay frozen. A newer finance revision cannot rewrite them.
    # Re-check all old referenced artifact bytes, even when source was superseded.
    for e in a.snapshot['source']['entries']:
        row=record(db,m.FinanceEntry,wid,e['id'],'Financial source entry')
        fin.verified_entry(db,wid,row,store)
    freshness='current' if (a.snapshot['source']['finance_revision']==db.get(m.Workspace,wid,populate_existing=True).finance_revision) else 'superseded'
    return {'analysis':analysis_view(a),'scenarios':[scenario_view(s) for s in scenarios],
        'proposals':[proposal_view(p) for p in proposals],
        'source_freshness':freshness,'frozen_historical_analysis':True}


def forecast(snapshot_,assumptions):
    periods=snapshot_['periods'];last=periods[-1]
    if last['margin_minor'] is None:
        fail(409,'Last historical period lacks posted revenue or expense; assumptions cannot repair an unknown baseline')
    horizon=assumptions['horizon_months']
    if type(horizon)!=int or not 1<=horizon<=MAX_FORECAST:fail(422,'Forecast horizon must be 1..6 calendar months')
    for field in ('additional_revenue_minor','additional_expense_minor'):
        value=assumptions[field]
        if type(value)!=int or not 0<=value<=MAX_MINOR:fail(422,'Scenario assumption must be an integer nonnegative minor-unit amount')
    base_rev=last['posted_revenue_minor'];base_exp=last['posted_expense_minor']
    def variant(name,add_revenue,add_expense):
        forecast_rows=[]
        for step in range(1,horizon+1):
            p=month_after(last['period'],step)
            rev=base_rev+add_revenue;expense=base_exp+add_expense
            if max(rev,expense)>MAX_MINOR:fail(422,'Scenario total exceeds bounded minor-unit value')
            forecast_rows.append({'period':p,'days':days_of(p),'assumed_revenue_minor':rev,
                'assumed_expense_minor':expense,'assumed_margin_minor':rev-expense,
                'bank_cash_flow_minor':None,'realized':False,'source':'owner scenario assumption'})
        return {'id':name,'rows':forecast_rows,
            'total_assumed_margin_minor':sum(x['assumed_margin_minor'] for x in forecast_rows)}
    return {'currency':snapshot_['currency'],'minor_unit_digits':snapshot_['minor_unit_digits'],
        'baseline_period':last['period'],'baseline_revenue_minor':base_rev,'baseline_expense_minor':base_exp,
        'baseline_evidence_digest':snapshot_['source_digest'],
        'options':[variant('unchanged_baseline',0,0),
            variant('owner_assumptions',assumptions['additional_revenue_minor'],assumptions['additional_expense_minor'])],
        'actual_cash_balance':None,'claim':'Illustrative arithmetic only, not validated cash flow or an earnings forecast'}


def verify_scenario(db,wid,s):
    a=verify_analysis(db,wid,record(db,m.FinancialAnalysis,wid,s.analysis_id,'Scenario analysis'))
    if s.basis_digest!=a.snapshot_digest or canonical_hash(s.forecast)!=s.forecast_digest or s.forecast!=forecast(a.snapshot,s.assumptions):
        fail(409,'Financial scenario immutable assumptions or forecast changed')
    if s.selected_option not in (None,'unchanged_baseline','owner_assumptions'):
        fail(409,'Financial scenario selected option corrupted')
    anchored_lifecycle(db,wid,'scenario',s,{'analysis_id':s.analysis_id,
        'forecast_digest':s.forecast_digest})
    return a


def create_scenario(db,wid,actor,aid,p,store):
    w,_=authority(db,wid,actor,True)
    a=verify_analysis(db,wid,record(db,m.FinancialAnalysis,wid,aid,'Financial analysis'))
    checked(db,wid,actor)
    if a.state!='approved':fail(409,'Only approved financial analyses may support planning scenarios')
    if p['basis_digest']!=a.snapshot_digest:fail(409,'Financial scenario source digest changed')
    current(db,a,p['analysis_revision'])
    source_current(db,wid,actor,a,store)
    existing=db.scalar(select(m.FinancialScenario).where(m.FinancialScenario.analysis_id==aid,
        m.FinancialScenario.request_key==p['request_key']))
    assumptions={'horizon_months':p['horizon_months'],
        'additional_revenue_minor':p['additional_revenue_minor'],
        'additional_expense_minor':p['additional_expense_minor']}
    if existing:
        verify_scenario(db,wid,existing)
        if existing.assumptions!=assumptions:fail(409,'Scenario request-key payload conflict')
        return scenario_view(existing)
    if len(rows(db,m.FinancialScenario,wid,MAX_SCENARIOS))>=MAX_SCENARIOS:fail(409,'Scenario capacity reached')
    result=forecast(a.snapshot,assumptions)
    s=m.FinancialScenario(workspace_id=wid,analysis_id=aid,actor_id=actor,
        request_key=p['request_key'],assumptions=assumptions,forecast=result,
        forecast_digest=canonical_hash(result),basis_digest=a.snapshot_digest)
    db.add(s);db.flush()
    receipt(db,w,actor,'scenario.create',{'id':s.id,'analysis_id':aid,'forecast_digest':s.forecast_digest})
    return scenario_view(s)


def review_scenario(db,wid,actor,sid,p,store):
    w,_=authority(db,wid,actor,True)
    s=record(db,m.FinancialScenario,wid,sid,'Financial scenario');a=verify_scenario(db,wid,s)
    checked(db,wid,actor);current(db,s,p['revision'])
    if s.state!='draft':fail(409,'Financial scenario already reviewed')
    if p['forecast_digest']!=s.forecast_digest:fail(409,'Scenario option/source digest changed')
    if a.state!='approved':fail(409,'Source analysis no longer approved')
    source_current(db,wid,actor,a,store)
    if p['decision']=='approve':
        if p['selected_option'] not in ('unchanged_baseline','owner_assumptions'):fail(422,'Select exact bounded scenario alternative')
        s.selected_option=p['selected_option'];s.state='approved'
    else:
        s.state='rejected';s.selected_option=None
    s.revision+=1;s.reviewed_by=actor;s.reviewed_at=m.now()
    receipt(db,w,actor,'scenario.review',{'id':s.id,'state':s.state,
        'option':s.selected_option,'forecast_digest':s.forecast_digest,'revision':s.revision})
    return scenario_view(s)


def budget_fingerprint(db,wid,b,ccy,periods):
    b=record(db,m.FinanceBudget,wid,b.id,'Capital proposal target budget')
    center=record(db,m.FinanceCostCenter,wid,b.cost_center_id,'Capital proposal center')
    if b.currency!=ccy or center.currency!=ccy or b.period not in periods or center.state!='active':
        fail(409,'Proposal target currency, month or cost-center state mismatched')
    available=b.limit_minor-b.held_minor-b.committed_minor-b.posted_minor
    if available<0:fail(409,'Corporate budget conservation failed')
    data={'id':b.id,'workspace_id':b.workspace_id,'center_id':b.cost_center_id,
        'period':b.period,'currency':b.currency,'limit_minor':b.limit_minor,
        'held_minor':b.held_minor,'committed_minor':b.committed_minor,'posted_minor':b.posted_minor,
        'revision':b.revision,'available_authority_minor':available}
    return data,canonical_hash(data)


def verify_proposal(db,wid,p):
    s=record(db,m.FinancialScenario,wid,p.scenario_id,'Proposal scenario')
    a=verify_scenario(db,wid,s)
    fingerprint={'scenario_id':s.id,'budget_id':p.budget_id,'proposed_minor':p.proposed_minor,
        'reason':p.reason,'source_digest':p.source_digest,'budget_digest':p.budget_digest}
    if p.proposal_digest!=canonical_hash(fingerprint) or p.source_digest!=a.snapshot_digest:
        fail(409,'Financial capital proposal fingerprint changed')
    anchored_lifecycle(db,wid,'proposal',p,{'budget_id':p.budget_id,
        'amount_minor':p.proposed_minor,'proposal_digest':p.proposal_digest})
    return s,a


def create_proposal(db,wid,actor,sid,p,store):
    w,_=authority(db,wid,actor,True)
    s=record(db,m.FinancialScenario,wid,sid,'Financial scenario');a=verify_scenario(db,wid,s)
    checked(db,wid,actor);current(db,s,p['scenario_revision'])
    if s.state!='approved':fail(409,'Capital proposal requires owner-approved scenario')
    source_current(db,wid,actor,a,store)
    b=record(db,m.FinanceBudget,wid,p['budget_id'],'Financial budget')
    basis,digest=budget_fingerprint(db,wid,b,a.spec['currency'],period_range(a.spec['start_period'],a.spec['end_period']))
    if p['budget_revision']!=b.revision:fail(409,'Financial budget revision changed')
    if p['proposed_minor']>basis['available_authority_minor']:
        fail(409,'Proposed authority exceeds current uncommitted internal budget')
    if len(rows(db,m.FinancialProposal,wid,MAX_PROPOSALS))>=MAX_PROPOSALS:fail(409,'Proposal capacity reached')
    other=db.scalar(select(m.FinancialProposal).where(m.FinancialProposal.scenario_id==sid,
        m.FinancialProposal.request_key==p['request_key']))
    if other:
        verify_proposal(db,wid,other)
        if (other.budget_id!=b.id or other.proposed_minor!=p['proposed_minor'] or other.reason!=p['reason']):
            fail(409,'Capital proposal replay payload changed')
        return proposal_view(other)
    fingerprint={'scenario_id':sid,'budget_id':b.id,'proposed_minor':p['proposed_minor'],
        'reason':p['reason'],'source_digest':a.snapshot_digest,'budget_digest':digest}
    proposal=m.FinancialProposal(workspace_id=wid,scenario_id=sid,actor_id=actor,
        request_key=p['request_key'],budget_id=b.id,proposed_minor=p['proposed_minor'],
        reason=p['reason'],source_digest=a.snapshot_digest,budget_digest=digest,
        proposal_digest=canonical_hash(fingerprint))
    db.add(proposal);db.flush()
    receipt(db,w,actor,'proposal.create',{'id':proposal.id,'budget_id':b.id,
        'amount_minor':proposal.proposed_minor,'proposal_digest':proposal.proposal_digest})
    return proposal_view(proposal)


def review_proposal(db,wid,actor,pid,p,store):
    w,_=authority(db,wid,actor,True)
    row=record(db,m.FinancialProposal,wid,pid,'Financial proposal')
    s,a=verify_proposal(db,wid,row)
    checked(db,wid,actor);current(db,row,p['revision'])
    if row.state!='draft':fail(409,'Capital proposal already reviewed; no duplicate approvals')
    if p['proposal_digest']!=row.proposal_digest:fail(409,'Capital proposal consent digest changed')
    if s.state!='approved':fail(409,'Scenario no longer approved')
    source_current(db,wid,actor,a,store)
    b=record(db,m.FinanceBudget,wid,row.budget_id,'Financial budget')
    basis,digest=budget_fingerprint(db,wid,b,a.spec['currency'],period_range(a.spec['start_period'],a.spec['end_period']))
    if digest!=row.budget_digest or row.proposed_minor>basis['available_authority_minor']:
        fail(409,'Budget changed after proposal was prepared; obtain a new review')
    row.state='approved' if p['decision']=='approve' else 'rejected'
    row.revision+=1;row.reviewed_by=actor;row.reviewed_at=m.now()
    receipt(db,w,actor,'proposal.review',{'id':row.id,'state':row.state,
        'proposal_digest':row.proposal_digest,'revision':row.revision,
        'allocation_executes':False,'holds_budget':False})
    return proposal_view(row)
