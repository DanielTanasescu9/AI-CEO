"""Business Intelligence: bounded deterministic read-only analyses.

Sources remain owned by their original modules. A frozen report is historical data,
not approval to execute AI, change an objective, contact anyone, or move money.
Every current-source check repeats upstream receipt and artifact verification.
"""
from __future__ import annotations
from datetime import timezone
from collections import defaultdict
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from . import financial_intelligence as fi
from . import corporate_finance as finance
from . import market_engine as market
from . import objectives_engine as objectives
from .services import audit
from .workflows import canonical_hash

LIMITS={'datasets':150,'kpis':300,'pipelines':700,'receipts':16000,'usage':3500}
FIELDS={
 'finance_monthly':{'revenue_minor':'sum','expense_minor':'sum','net_minor':'sum',
                    'budget_minor':'sum','unspent_minor':'sum','margin_basis_points':'last'},
 'market_monthly':{'metric_milli':'last','sample_size':'last'},
 'model_cost_monthly':{'settled_micro_usd':'sum','settled_run_count':'sum'},
}
MAX_REPORT_KPIS=8
MAX_ATTEMPTS=3


def fail(code,message):raise HTTPException(code,message)


def iso(t):
    if t is None:return None
    if t.tzinfo is None:t=t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).isoformat()


def authority(db,wid,actor,lock=False):return finance.authority(db,wid,actor,lock)


def row(db,typ,wid,key):return finance.record(db,typ,wid,key,'Business intelligence item')


def bounded(db,typ,wid,limit):
    data=db.scalars(select(typ).where(typ.workspace_id==wid).limit(limit+1)).all()
    if len(data)>limit:fail(409,'Business intelligence company capacity reached')
    return data


def chain(db,w):
    data=sorted(bounded(db,m.BIReceipt,w.id,LIMITS['receipts']),key=lambda r:r.seq)
    prev=None
    for number,r in enumerate(data,1):
        envelope={'workspace_id':w.id,'seq':r.seq,'actor_id':r.actor_id,
            'kind':r.kind,'payload':r.payload,'previous_digest':r.previous_digest,
            'created_at':iso(r.created_at)}
        if r.seq!=number or r.previous_digest!=prev or r.digest!=canonical_hash(envelope):
            fail(409,'Business intelligence audit chain mismatch')
        prev=r.digest
    if w.business_intelligence_sequence!=len(data) or w.business_intelligence_digest!=prev:
        fail(409,'Business intelligence audit head mismatch')
    return data


def receipt(db,w,actor,kind,payload):
    chain(db,w)
    if w.business_intelligence_sequence>=LIMITS['receipts']:
        fail(409,'Business intelligence receipts have reached their bound')
    at=m.now();seq=w.business_intelligence_sequence+1
    envelope={'workspace_id':w.id,'seq':seq,'actor_id':actor,'kind':kind,
        'payload':payload,'previous_digest':w.business_intelligence_digest,'created_at':iso(at)}
    digest=canonical_hash(envelope)
    db.add(m.BIReceipt(workspace_id=w.id,actor_id=actor,seq=seq,kind=kind,
        payload=payload,previous_digest=w.business_intelligence_digest,digest=digest,created_at=at))
    w.business_intelligence_sequence=seq;w.business_intelligence_digest=digest
    w.business_intelligence_revision+=1
    audit(db,w.id,actor,'business_intelligence.'+kind,
        {'record_id':payload.get('id'),'receipt_digest':digest})
    db.flush()


def dataset_view(d):
    if canonical_hash(d.spec)!=d.spec_digest:fail(409,'BI dataset definition changed')
    return {'id':d.id,'spec':d.spec,'spec_digest':d.spec_digest,'created_at':iso(d.created_at)}


def kpi_view(k):
    if canonical_hash({'dataset':k.dataset_id,'spec':k.spec})!=k.spec_digest:fail(409,'BI KPI definition changed')
    return {'id':k.id,'dataset_id':k.dataset_id,'spec':k.spec,'spec_digest':k.spec_digest,
        'created_at':iso(k.created_at)}


def pipeline_view(p):
    if canonical_hash(p.spec)!=p.spec_digest or canonical_hash(p.result)!=p.result_digest or p.result['source_digest']!=p.source_digest:
        fail(409,'BI pipeline specification or historical result changed')
    if p.check_count<1 or p.check_count>MAX_ATTEMPTS:fail(409,'BI pipeline attempt counter is invalid')
    return {'id':p.id,'spec':p.spec,'spec_digest':p.spec_digest,'result':p.result,
        'result_digest':p.result_digest,'source_digest':p.source_digest,
        'state':p.state,'revision':p.revision,'check_count':p.check_count,
        'reviewed_by':p.reviewed_by,'reviewed_at':iso(p.reviewed_at),'created_at':iso(p.created_at)}


def anchors(db,w,p):
    rs=chain(db,w)
    creates=[r for r in rs if r.kind=='pipeline.created' and r.payload.get('id')==p.id]
    reviews=[r for r in rs if r.kind=='pipeline.reviewed' and r.payload.get('id')==p.id]
    checks=[r for r in rs if r.kind=='pipeline.rechecked' and r.payload.get('id')==p.id]
    if len(creates)!=1 or creates[0].actor_id!=p.actor_id or creates[0].payload.get('spec_digest')!=p.spec_digest or creates[0].payload.get('result_digest')!=p.result_digest:
        fail(409,'BI original pipeline receipt mismatch')
    if p.check_count!=1+len(checks) or any(x.payload.get('result_digest')!=p.result_digest for x in checks):
        fail(409,'BI pipeline verification attempts do not match receipts')
    if p.state=='draft':
        if p.revision!=0 or reviews or p.reviewed_by or p.reviewed_at:fail(409,'BI draft review state corrupt')
    elif p.state in ('approved','rejected'):
        if p.revision!=1 or len(reviews)!=1 or reviews[0].actor_id!=p.reviewed_by or not p.reviewed_at or reviews[0].payload.get('result_digest')!=p.result_digest or reviews[0].payload.get('decision')!=p.state:
            fail(409,'BI reviewed pipeline state or audit receipt corrupt')
    else:fail(409,'Unknown BI pipeline state')


def anchored_catalog(db,w,kind,item):
    # A rewritten catalog row with a recalculated digest cannot change the
    # original review receipt anchored in the company BI audit chain.
    candidates=[r for r in chain(db,w) if r.kind==kind+'.created' and r.payload.get('id')==item.id]
    if len(candidates)!=1 or candidates[0].actor_id!=item.actor_id or candidates[0].payload.get('spec_digest')!=item.spec_digest:
        fail(409,'Original BI catalog receipt missing or changed')
    if kind=='kpi' and candidates[0].payload.get('dataset_id')!=item.dataset_id:
        fail(409,'BI KPI original dataset identity changed')


def validated_dataset(db,wid,ds):
    d=row(db,m.BIDataset,wid,ds)
    dataset_view(d)
    anchored_catalog(db,db.get(m.Workspace,wid),'dataset',d)
    source=d.spec['source']
    if source=='finance_monthly':finance.currency(d.spec['currency'])
    elif source=='market_monthly':
        mon=market.monitor(db,wid,d.spec['monitor_id'])
        if mon.spec['period_kind']!='month':fail(422,'Only monthly market monitors can be charted')
        if mon.state not in ('active','paused'):fail(409,'Market monitor must have owner review')
    elif source=='model_cost_monthly':pass
    else:fail(422,'Unknown canonical BI source type')
    return d


def register_dataset(db,wid,actor,p):
    w,_=authority(db,wid,actor,lock=True);chain(db,w)
    spec={k:p[k] for k in ('title','source','currency','monitor_id')}
    if spec['source']=='finance_monthly':
        finance.currency(spec['currency'])
        if spec['monitor_id']:fail(422,'Finance dataset cannot bind a market monitor')
    elif spec['source']=='market_monthly':
        if spec['currency']:fail(422,'Market source unit must not be interpreted as currency')
        validated_dataset_monitor(db,wid,spec['monitor_id'])
    elif spec['source']=='model_cost_monthly':
        if spec['currency'] or spec['monitor_id']:fail(422,'Model spending is canonical microUSD, not a financial currency')
    else:fail(422,'Unsupported BI source')
    digest=canonical_hash(spec)
    existing=next((x for x in bounded(db,m.BIDataset,wid,LIMITS['datasets']) if x.request_key==p['request_key']),None)
    if existing:
        if existing.spec_digest!=digest:fail(409,'BI dataset request key reused with different content')
        anchored_catalog(db,w,'dataset',existing)
        return dataset_view(existing)
    d=m.BIDataset(workspace_id=wid,actor_id=actor,request_key=p['request_key'],spec=spec,spec_digest=digest)
    db.add(d);db.flush();receipt(db,w,actor,'dataset.created',{'id':d.id,'spec_digest':digest})
    return dataset_view(d)


def validated_dataset_monitor(db,wid,mid):
    if not mid:fail(422,'Market dataset needs a selected monitor UUID')
    mon=market.monitor(db,wid,mid)
    if mon.spec['period_kind']!='month':fail(422,'Market BI requires a monthly monitor')
    if mon.state not in ('active','paused'):fail(409,'Market monitor requires owner review')
    return mon


def register_kpi(db,wid,actor,p):
    w,_=authority(db,wid,actor,lock=True);chain(db,w)
    dataset=validated_dataset(db,wid,p['dataset_id'])
    src=dataset.spec['source'];field=p['field'];agg=p['aggregation']
    if field not in FIELDS[src] or agg!=FIELDS[src][field]:
        fail(422,'KPI must use an allowed typed field and its canonical aggregation')
    spec={'name':p['name'],'field':field,'aggregation':agg,'description':p['description']}
    digest=canonical_hash({'dataset':dataset.id,'spec':spec})
    existing=next((x for x in bounded(db,m.BIKPI,wid,LIMITS['kpis']) if x.request_key==p['request_key']),None)
    if existing:
        if existing.spec_digest!=digest:fail(409,'BI KPI request key reused')
        anchored_catalog(db,w,'kpi',existing)
        return kpi_view(existing)
    k=m.BIKPI(workspace_id=wid,dataset_id=dataset.id,actor_id=actor,
        request_key=p['request_key'],spec=spec,spec_digest=digest)
    db.add(k);db.flush();receipt(db,w,actor,'kpi.created',{'id':k.id,'dataset_id':dataset.id,'spec_digest':digest})
    return kpi_view(k)


def source_finance(db,wid,actor,spec,months,store):
    snap=fi.snapshot(db,wid,actor,{'currency':spec['currency'],'start_period':months[0],
        'end_period':months[-1]},store)
    series=[]
    for r in snap['periods']:
        missing=list(r['missing_data']);rev_ok=bool(r['posted_revenue_count']);exp_ok=bool(r['posted_expense_count'])
        series.append({'period':r['period'],'revenue_minor':r['posted_revenue_minor'] if rev_ok else None,
            'expense_minor':r['posted_expense_minor'] if exp_ok else None,
            'net_minor':r['margin_minor'], 'budget_minor':r['authorized_budget_minor'],
            'unspent_minor':r['unspent_budget_authority_minor'],
            'margin_basis_points':r['margin_basis_points'],
            'quality':'complete_internal' if not missing else 'incomplete_internal',
            'missing':missing,'source_count':r['posted_revenue_count']+r['posted_expense_count']})
    return series,{'source_kind':'finance_monthly','currency':spec['currency'],
        'source_digest':snap['source_digest'],'finance_revision':snap['source']['finance_revision'],
        'receipt_head':snap['source']['finance_receipt_digest'],
        'entry_ids':[e['id'] for e in snap['source']['entries']],
        'externally_verified':False,'model_spend_ledger_included':False},spec['currency'],'currency_minor'


def source_market(db,wid,actor,spec,months,store):
    w,_=authority(db,wid,actor)
    market.head(db,w)
    mon=validated_dataset_monitor(db,wid,spec['monitor_id'])
    detail=market.monitor_view(db,mon,full=True)  # verifies original captured document bytes
    obs={x['id']:x for x in detail['observations']}
    per={x['period']:x for x in detail['periods']}
    # Current source checks include the market review chain, selection digests,
    # full capture content and all non-selected conflicting observations.
    data=[]
    for period in months:
        item=per.get(period)
        selection_id=item.get('selected_observation_id') if item else None
        obs_row=obs.get(selection_id)
        unresolved=bool(item and (item['source_conflict'] or item['candidate_count']) and not selection_id)
        notes=['No selected original capture for this month'] if not obs_row else []
        if item and item['source_conflict']:
            notes.append('Conflicting owner-extracted facts; selected interpretation is not external truth')
        if obs_row and obs_row['sample_size'] is None:notes.append('Source sample size unknown')
        data.append({'period':period,'metric_milli':obs_row['metric_milli'] if obs_row else None,
            'sample_size':obs_row['sample_size'] if obs_row else None,
            'quality':'unresolved_conflict' if unresolved else ('owner_selected_conflict' if item and item['source_conflict'] else 'owner_selected_unverified') if obs_row else 'missing',
            'missing':notes,'source_count':item['candidate_count'] if item else 0})
    lineage={'source_kind':'market_monthly','monitor_id':mon.id,'monitor_revision':mon.revision,
        'monitor_spec_digest':mon.spec_digest,'receipt_head':w.market_receipt_digest,
        'source_observation_digests':sorted([x['evidence_digest'] for x in detail['observations']]),
        'selection_digests':sorted([x['decision_digest'] for x in detail['selections']]),
        'externally_verified':False,'claims_are_owner_extracted':True}
    return data,lineage,mon.spec['unit'],'metric_milli'


def source_model(db,wid,actor,spec,months,store):
    w,_=authority(db,wid,actor)
    from .financial_scope import require_run,FinancialScopeError
    rows=bounded(db,m.ModelUsage,wid,LIMITS['usage'])
    runids={u.run_id for u in rows}
    runs={r.id:r for r in db.scalars(select(m.Run).where(m.Run.id.in_(runids))).all()} if runids else {}
    reservations={r.run_id:r for r in db.scalars(select(m.Reservation).where(m.Reservation.run_id.in_(runids))).all()} if runids else {}
    selected=defaultdict(list);provenance=[]
    for u in rows:
        run=runs.get(u.run_id);r=reservations.get(u.run_id)
        if (run is None or r is None or run.workspace_id!=wid or run.project_id!=u.project_id or
            run.provider_id!=u.provider_id or r.project_id!=u.project_id or
            u.reserved_micro!=r.maximum_micro_usd or u.reserved_micro<0):
            fail(409,'Canonical AI usage source scope or reservation is inconsistent')
        if r.status=='settled' and u.status in ('completed','reconciled_charged'):
            try:
                original=require_run(db,run)
                if any(a.status!='settled' for a in original['allocations']):fail(409,'Canonical cost allocations are not settled')
            except FinancialScopeError:fail(409,'Canonical AI financial provenance invalid')
            if u.settled_micro is None or r.actual_micro_usd!=u.settled_micro or u.settled_micro<0 or u.settled_micro>r.maximum_micro_usd:
                fail(409,'Canonical model settlement mismatch')
            # Original cost allocation always belongs to the AI model ledger, not Finance.
            period=iso(run.finished_at or u.created_at)[:7]
            if period in months:selected[period].append(u)
        elif r.status in ('held','uncertain','released'):
            if u.status not in ('failed','uncertain','reconciled_no_charge','completed'):
                fail(409,'Unrecognized unsettled AI cost source')
        else:fail(409,'Unknown canonical AI cost settlement state')
        provenance.append({'usage_id':u.id,'run_id':run.id,'run_status':run.status,
            'reservation_state':r.status,'actual_micro':r.actual_micro_usd,
            'usage_state':u.status,'settled_micro':u.settled_micro,
            'finished_at':iso(run.finished_at),'created_at':iso(u.created_at)})
    series=[]
    for month in months:
        values=selected[month]
        series.append({'period':month,'settled_micro_usd':sum(u.settled_micro for u in values),
            'settled_run_count':len(values),'quality':'canonical_settlements_only',
            'missing':['No settled model call observed; does not prove no activity'] if not values else [],
            'source_count':len(values)})
    lineage={'source_kind':'model_cost_monthly','currency':'USD','unit':'microUSD',
        'usage_sources':sorted(provenance,key=lambda x:x['usage_id']),
        'scope':'canonical_model_spend_only','externally_audited':False}
    return series,lineage,'USD','microUSD'


SOURCES={'finance_monthly':source_finance,'market_monthly':source_market,
    'model_cost_monthly':source_model}


def advisory_outlook(series,months):
    """Two explicitly illustrative no-ML scenarios; never claim predicted truth."""
    out=[]
    for item in series:
        pts=item['points'];vals=[x['value'] for x in pts]
        if any(v is None for v in vals):
            out.append({'kpi_id':item['kpi_id'],'forecast_available':False,
                'reason':'Missing or unresolved observations; no scenario extrapolation',
                'options':[],'recommendations':['Resolve missing or conflicting source evidence before analysis.']})
            continue
        if len(vals)<2:
            out.append({'kpi_id':item['kpi_id'],'forecast_available':False,
                'reason':'At least two observed calendar periods are needed',
                'options':[],'recommendations':['Collect additional comparable periods and verify source integrity.']})
            continue
        a,b=vals[-2:];delta=b-a
        if abs(a)>10**12 or abs(b)>10**12 or abs(delta)>10**12:
            fail(409,'Forecast bound exceeded')
        future=[fi.month_after(months[-1],i) for i in range(1,4)]
        if any(abs(b+delta*i)>10**12 for i in range(1,4)):
            out.append({'kpi_id':item['kpi_id'],'forecast_available':False,
                'reason':'Linear illustration exceeds conservative numeric limit',
                'options':[],'recommendations':['Review source magnitude before choosing assumptions.']})
            continue
        rec=('Inspect the underlying source for the measured decrease; do not infer a cause.' if delta<0 else
            'Check whether the latest increase persists; not proof of growth.' if delta>0 else
            'Monitor for a change; two equal observations do not prove a trend.')
        out.append({'kpi_id':item['kpi_id'],'forecast_available':True,'observed_periods':months[-2:],
            'observed_values':[a,b],'delta_per_calendar_month':delta,
            'options':[{'name':'unchanged_latest','assumption':'Last observed value stays constant',
                    'rows':[{'period':p,'illustrative_value':b} for p in future]},
                {'name':'linear_difference','assumption':'Last measured month-to-month difference repeats',
                    'rows':[{'period':p,'illustrative_value':b+delta*(i+1)} for i,p in enumerate(future)]}],
            'recommendations':[rec,'Independent causal, seasonal and forecast accuracy validation is absent.']})
    return out


def calculate(db,wid,actor,spec,store):
    months=fi.period_range(spec['start_period'],spec['end_period'])
    if not 1<=len(spec['kpi_ids'])<=MAX_REPORT_KPIS or len(set(spec['kpi_ids']))!=len(spec['kpi_ids']):
        fail(422,'Choose one to eight distinct KPI definitions')
    lineages=[];series=[];source_map={}
    for ident in spec['kpi_ids']:
        k=row(db,m.BIKPI,wid,ident);kpi_view(k)
        anchored_catalog(db,db.get(m.Workspace,wid),'kpi',k)
        d=validated_dataset(db,wid,k.dataset_id)
        ds=dataset_view(d)
        field=k.spec['field'];aggregation=k.spec['aggregation']
        if field not in FIELDS[d.spec['source']] or FIELDS[d.spec['source']][field]!=aggregation:
            fail(409,'KPI source or typed calculation changed')
        if d.id not in source_map:
            observations,lineage,unit,scale=SOURCES[d.spec['source']](db,wid,actor,d.spec,months,store)
            if len(observations)!=len(months) or [x['period'] for x in observations]!=months:
                fail(409,'Non-reproducible canonical source period order')
            source_map[d.id]=(observations,lineage,unit,scale)
            lineages.append({'dataset_id':d.id,'dataset_digest':d.spec_digest,'source':d.spec['source'],
                'lineage':lineage,'source_hash':canonical_hash({'rows':observations,'lineage':lineage})})
        observations,lineage,unit,scale=source_map[d.id]
        points=[{'period':r['period'],'value':r[field], 'quality':r['quality'],
            'missing':r['missing'],'source_count':r['source_count']} for r in observations]
        vals=[x['value'] for x in points if x['value'] is not None]
        # Do not silently aggregate missing revenue, unselected conflicts or
        # quantities with unknown denominators; null is not a measured zero.
        aggregate=sum(vals) if aggregation=='sum' and len(vals)==len(points) else (
            vals[-1] if aggregation=='last' and len(vals)==len(points) else None)
        if any(x['value'] is None for x in points):quality='incomplete'
        elif any(x['quality']=='owner_selected_conflict' for x in points):quality='selected_conflict_unverified'
        elif any(x['quality'] in ('owner_selected_unverified','incomplete_internal') for x in points):quality='unverified_or_incomplete'
        else:quality='locally_consistent'
        series.append({'kpi_id':k.id,'name':k.spec['name'],'dataset_id':d.id,
            'source':d.spec['source'],'field':field,'aggregation':aggregation,
            'unit':unit if d.spec['source']=='market_monthly' else (unit if d.spec['source']=='finance_monthly' else 'microUSD'),
            'scale':scale,'points':points,'aggregate':aggregate,'quality':quality,
            'external_truth_verified':False})
    lineages.sort(key=lambda x:x['dataset_id'])
    source_digest=canonical_hash(lineages)
    outlook=advisory_outlook(series,months)
    return {'company_id':wid,'start_period':months[0],'end_period':months[-1],
        'periods':months,'series':series,'lineage':lineages,'source_digest':source_digest,
        'advisory_outlook':outlook,'forecasts_are_verified_predictions':False,
        'read_only':True,'new_model_spend_micro_usd':0,'external_truth_verified':False,
        'has_missing_values':any(s['quality']=='incomplete' for s in series),
        'warnings':['All values are internal or owner-extracted source observations; no independent auditing.',
            'No FX, no inferred zero for missing facts, no external acquisition or autonomous actions.',
            'Aggregates are null unless every requested period has compatible source evidence.',
            'Forecasts and recommendations require separately reviewed assumptions and are not implied by these descriptive totals.']}


def create_pipeline(db,wid,actor,p,store):
    w,_=authority(db,wid,actor,lock=True);chain(db,w)
    spec={'title':p['title'],'start_period':p['start_period'],'end_period':p['end_period'],
          'kpi_ids':p['kpi_ids']}
    digest=canonical_hash(spec)
    existing=next((x for x in bounded(db,m.BIPipelineRun,wid,LIMITS['pipelines']) if x.request_key==p['request_key']),None)
    if existing:
        if existing.spec_digest!=digest:fail(409,'BI request key replay with different specification')
        anchors(db,w,existing)
        return pipeline_view(existing)
    result=calculate(db,wid,actor,spec,store)
    item=m.BIPipelineRun(workspace_id=wid,actor_id=actor,request_key=p['request_key'],
        spec=spec,spec_digest=digest,result=result,result_digest=canonical_hash(result),
        source_digest=result['source_digest'])
    db.add(item);db.flush()
    receipt(db,w,actor,'pipeline.created',{'id':item.id,'spec_digest':digest,
        'result_digest':item.result_digest,'source_digest':item.source_digest})
    return pipeline_view(item)


def verify_current(db,wid,actor,p,store):
    observed=calculate(db,wid,actor,p.spec,store)
    if canonical_hash(observed)!=p.result_digest or observed['source_digest']!=p.source_digest:
        fail(409,'Current KPI source values or lineage changed; build a new pipeline report')
    return observed


def read_pipeline(db,wid,actor,pid,store):
    w,_=authority(db,wid,actor);chain(db,w)
    p=row(db,m.BIPipelineRun,wid,pid);anchors(db,w,p)
    result=pipeline_view(p)
    try:verify_current(db,wid,actor,p,store);result['source_freshness']='current'
    except HTTPException as error:result['source_freshness']='stale_or_invalid';result['source_issue']=str(error.detail)
    return result


def review_pipeline(db,wid,actor,pid,payload,store):
    w,_=authority(db,wid,actor,lock=True);chain(db,w)
    p=row(db,m.BIPipelineRun,wid,pid);anchors(db,w,p);pipeline_view(p)
    if p.state!='draft' or p.revision!=payload['revision'] or p.result_digest!=payload['result_digest']:
        fail(409,'Pipeline was already reviewed or its exact result changed')
    verify_current(db,wid,actor,p,store)
    if payload['decision']=='approve' and any(x['quality']=='incomplete' for x in p.result['series']):
        if not payload['acknowledge_unknowns']:
            fail(409,'Missing or contradictory facts require explicit owner acknowledgement')
    p.state='approved' if payload['decision']=='approve' else 'rejected'
    p.revision=1;p.reviewed_by=actor;p.reviewed_at=m.now()
    receipt(db,w,actor,'pipeline.reviewed',{'id':p.id,'decision':p.state,
        'result_digest':p.result_digest,'revision':p.revision,
        'unknowns_acknowledged':payload['acknowledge_unknowns']})
    return pipeline_view(p)


def recheck_pipeline(db,wid,actor,pid,payload,store):
    w,_=authority(db,wid,actor,lock=True);chain(db,w)
    p=row(db,m.BIPipelineRun,wid,pid);anchors(db,w,p);pipeline_view(p)
    if p.check_count>=MAX_ATTEMPTS:fail(409,'Read-only pipeline reached its maximum of three verification attempts')
    if p.revision!=payload['revision'] or p.result_digest!=payload['result_digest']:
        fail(409,'Original BI report revision or digest changed')
    verify_current(db,wid,actor,p,store)
    p.check_count+=1
    receipt(db,w,actor,'pipeline.rechecked',{'id':p.id,'check_count':p.check_count,
        'result_digest':p.result_digest})
    return pipeline_view(p)


def dashboard(db,wid,actor):
    w,_=authority(db,wid,actor);chain(db,w)
    datasets=sorted(bounded(db,m.BIDataset,wid,LIMITS['datasets']),key=lambda r:(r.created_at,r.id),reverse=True)
    kpis=sorted(bounded(db,m.BIKPI,wid,LIMITS['kpis']),key=lambda r:(r.created_at,r.id),reverse=True)
    reports=sorted(bounded(db,m.BIPipelineRun,wid,LIMITS['pipelines']),key=lambda r:(r.created_at,r.id),reverse=True)
    for d in datasets:dataset_view(d);anchored_catalog(db,w,'dataset',d)
    for k in kpis:kpi_view(k);anchored_catalog(db,w,'kpi',k)
    for p in reports:anchors(db,w,p)
    return {'company_id':wid,'revision':w.business_intelligence_revision,
        'receipt_head':w.business_intelligence_digest,
        'datasets':[dataset_view(x) for x in datasets],
        'kpis':[kpi_view(x) for x in kpis],
        'pipelines':[pipeline_view(x) for x in reports[:40]],
        'supported_fields':FIELDS,'read_only':True,'external_data_verified':False,
        'forecasts_enabled':True,'forecasts_are_illustrative_only':True,'automatic_data_acquisition':False,
        'disclosure':'Internal data and owner-reviewed research captures only; no external truth or spending authority.'}


def history(db,wid,actor):
    w,_=authority(db,wid,actor)
    rs=chain(db,w)
    return {'company_id':wid,'revision':w.business_intelligence_revision,
        'head':w.business_intelligence_digest,
        'receipts':[{'seq':r.seq,'kind':r.kind,'actor_id':r.actor_id,'payload':r.payload,
            'digest':r.digest,'previous_digest':r.previous_digest,'created_at':iso(r.created_at)} for r in rs]}

