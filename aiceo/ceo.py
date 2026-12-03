"""Milestone 4 CEO operating cycle: deterministic control plane, never model authority.

Owner-supplied evidence, precommitted rubric, budgeted delegation, provenance and
honest abstention. Neither this module nor the API fetches untrusted URLs or makes
external writes; model calls travel through the existing Milestone 2/3 worker.
"""
from __future__ import annotations
import csv
import io
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from .workflows import canonical_hash
from .models import (CEOGoal, CEOCycle, CEOEvidence, CEOOption, CEOWorkItem,
                     CEOKPI, CEOReport, Run, now)
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

STAGES = ('scope_review','research','evaluated','planned','executing','reviewed','completed')
RUBRIC_KEYS = ('impact', 'feasibility', 'evidence', 'cost')
INJECTION_MARKERS = (
    'ignore previous instructions','ignore all previous instructions',
    'system prompt:', 'developer message:', 'exfiltrate', 'reveal your system prompt',
    'override your instructions', 'send your api key', 'delete all files',
)


def check_stage(cycle: CEOCycle, *allowed: str):
    if cycle.stage not in allowed:
        raise HTTPException(409, f'Cycle is in {cycle.stage}; action requires {", ".join(allowed)}')


def advance(cycle: CEOCycle, stage: str):
    if stage not in STAGES or STAGES.index(stage) != STAGES.index(cycle.stage)+1:
        raise HTTPException(409, 'Invalid CEO stage transition')
    cycle.stage=stage
    cycle.version += 1
    cycle.updated_at=now()


def cents(value) -> int:
    try:
        d=Decimal(str(value))
        if not d.is_finite() or d < 0 or d > 1000000 or d.as_tuple().exponent < -2:
            raise ValueError()
        return int((d*100).to_integral_exact())
    except (InvalidOperation, ValueError, TypeError):
        raise HTTPException(422, 'Currency must be nonnegative decimal USD with at most 2 places')


def cents_str(value: int) -> str:
    return f'{Decimal(value)/100:.2f}'


def signed_goal(goal: CEOGoal):
    return {'id':goal.id,'objective':goal.objective,'success_measure':goal.success_measure,
            'horizon':goal.horizon,'restrictions':goal.restrictions,'data_scope':goal.data_scope,
            'capital_limit_cents':goal.capital_limit_cents,'rubric':goal.rubric}


def evidence_view(e: CEOEvidence):
    return {'id':e.id,'cycle_id':e.cycle_id,'title':e.title,'source_type':e.source_type,
            'source_ref':e.source_ref,'source_date':e.source_date,'excerpt':e.excerpt,
            'content_sha256':e.content_sha256,'reliability':e.reliability,
            'contradiction_of':e.contradiction_of,'quarantined':e.quarantined,'recorded_at':e.recorded_at}


def option_view(o: CEOOption):
    return {'id':o.id,'name':o.name,'summary':o.summary,'capital_cents':o.capital_cents,
            'impact':o.impact,'feasibility':o.feasibility,'evidence_ids':o.evidence_ids,
            'assumptions':o.assumptions,'downside_risk':o.downside_risk,'stop_plan':o.stop_plan,
            'dissent':o.dissent,'score':o.score,'status':o.status}


def task_view(t: CEOWorkItem):
    return {'id':t.id,'option_id':t.option_id,'title':t.title,'acceptance':t.acceptance,
            'estimated_cost_cents':t.estimated_cost_cents,'status':t.status,'run_id':t.run_id,
            'verification_evidence_ids':t.verification_evidence_ids,'reviewer_note':t.reviewer_note}


def kpi_view(k: CEOKPI):
    return {'id':k.id,'name':k.name,'unit':k.unit,'baseline':k.baseline,'target':k.target,
            'observed':k.observed,'source_evidence_id':k.source_evidence_id,
            'collection_method':k.collection_method}


def report_view(report: CEOReport):
    return {'id':report.id,'cycle_id':report.cycle_id,'status':report.status,
            'content':report.content,'content_hash':report.content_hash,
            'created_at':report.created_at,'approved_by':report.approved_by}


def cycle_view(db:Session,cycle:CEOCycle,detail:bool=True):
    goal=db.get(CEOGoal,cycle.goal_id)
    base={'id':cycle.id,'goal_id':goal.id,'project_id':goal.project_id,
          'stage':cycle.stage,'version':cycle.version,'goal':signed_goal(goal),
          'scope_approved':bool(cycle.approved_scope_hash),
          'issues':cycle.issues,'created_at':cycle.created_at}
    if detail:
        base['evidence']=[evidence_view(e) for e in db.scalars(select(CEOEvidence).where(
            CEOEvidence.cycle_id==cycle.id).order_by(CEOEvidence.recorded_at,CEOEvidence.id)).all()]
        base['options']=[option_view(o) for o in db.scalars(select(CEOOption).where(
            CEOOption.cycle_id==cycle.id).order_by(CEOOption.created_at,CEOOption.id)).all()]
        base['tasks']=[task_view(t) for t in db.scalars(select(CEOWorkItem).where(
            CEOWorkItem.cycle_id==cycle.id).order_by(CEOWorkItem.created_at,CEOWorkItem.id)).all()]
        base['kpis']=[kpi_view(k) for k in db.scalars(select(CEOKPI).where(CEOKPI.cycle_id==cycle.id)).all()]
        report=db.scalar(select(CEOReport).where(CEOReport.cycle_id==cycle.id))
        base['report']=report_view(report) if report else None
    return base


def validate_refs(db:Session,cycle:CEOCycle,ids:list[str],reject_quarantine=True):
    if not ids or len(ids)!=len(set(ids)):
        raise HTTPException(422,'Provide at least one distinct evidence ID')
    src=db.scalars(select(CEOEvidence).where(CEOEvidence.cycle_id==cycle.id,
        CEOEvidence.workspace_id==cycle.workspace_id,CEOEvidence.id.in_(ids))).all()
    if len(src)!=len(ids):
        raise HTTPException(422,'Evidence references must belong to this cycle')
    if reject_quarantine and any(s.quarantined or s.source_type=='model_draft' for s in src):
        raise HTTPException(422,'Model-generated or quarantined content cannot substantiate a claim')
    return src


def add_evidence(db:Session,cycle:CEOCycle,*,title:str,source_type:str,source_ref:str,
                 excerpt:str,source_date:str|None=None,contradiction_of:str|None=None):
    check_stage(cycle,'research')
    if contradiction_of:
        other=db.scalar(select(CEOEvidence).where(CEOEvidence.id==contradiction_of,
                       CEOEvidence.cycle_id==cycle.id,CEOEvidence.workspace_id==cycle.workspace_id))
        if other is None:raise HTTPException(422,'Contradiction target is outside this cycle')
    unsafe=any(s in excerpt.lower() for s in INJECTION_MARKERS)
    value={'title':title,'source_type':source_type,'source_ref':source_ref,
           'source_date':source_date,'excerpt':excerpt}
    obj=CEOEvidence(workspace_id=cycle.workspace_id,cycle_id=cycle.id,
           title=title,source_type=source_type,source_ref=source_ref,source_date=source_date,
           excerpt=excerpt,content_sha256=canonical_hash(value),
           reliability='quarantined' if unsafe else 'source_supplied_unverified',
           contradiction_of=contradiction_of,quarantined=unsafe)
    db.add(obj);db.flush()
    return obj


def score_options(db:Session,cycle:CEOCycle):
    check_stage(cycle,'research')
    goal=db.get(CEOGoal,cycle.goal_id)
    options=db.scalars(select(CEOOption).where(CEOOption.cycle_id==cycle.id)).all()
    eligible=[]; issues=[]
    if len(options)<2:issues.append('At least two alternatives are required')
    for opt in options:
        evidence=validate_refs(db,cycle,opt.evidence_ids,reject_quarantine=False)
        valid=[x for x in evidence if not x.quarantined and x.source_type!='model_draft']
        if opt.capital_cents>goal.capital_limit_cents:
            opt.status='over_cap';opt.score=None
            issues.append(f'{opt.name}: capital exceeds approved limit')
            continue
        if not valid:
            opt.status='insufficient_evidence';opt.score=None
            issues.append(f'{opt.name}: lacks admissible supporting evidence')
            continue
        contradictions=any(x.contradiction_of for x in valid) or any(
            db.scalar(select(CEOEvidence.id).where(CEOEvidence.cycle_id==cycle.id,
                CEOEvidence.contradiction_of==x.id)) for x in valid)
        if contradictions:
            issues.append(f'{opt.name}: contradictory evidence requires human interpretation')
        evidence_score=max(0,min(5,2*len(valid)-(2 if contradictions else 0)))
        if goal.capital_limit_cents==0:
            affordability=5
        else:
            affordability=max(0,5*(1-Decimal(opt.capital_cents)/Decimal(goal.capital_limit_cents)))
        factors={'impact':Decimal(opt.impact),'feasibility':Decimal(opt.feasibility),
                 'evidence':Decimal(evidence_score),'cost':Decimal(affordability)}
        weighted=sum(factors[key]*goal.rubric[key] for key in RUBRIC_KEYS)
        opt.score=int((weighted/Decimal(5)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
        opt.status='provisional_conflicting' if contradictions else 'provisional'
        eligible.append(opt)
    if len(eligible)<2:issues.append('Fewer than two feasible alternatives with evidence')
    result='PROVISIONAL_RANKING' if len(eligible)>=2 and not any(o.status=='provisional_conflicting' for o in eligible) else 'INSUFFICIENT_EVIDENCE'
    summary={'decision':result,'ranked':[{'id':o.id,'name':o.name,'score':o.score,
                    'evidence_ids':o.evidence_ids,'status':o.status} for o in
                    sorted(eligible,key=lambda x:(-x.score,x.name))],
             'issues':issues,'rubric':goal.rubric,
             'disclaimer':'Owner-supplied sources and subjective ratings; not independently verified business outcomes.'}
    cycle.issues=issues
    if result=='PROVISIONAL_RANKING':advance(cycle,'evaluated')
    return summary


def import_vendor_csv(db:Session,cycle:CEOCycle,csv_text:str):
    """CSV vendor fixture is parsed as data, not as model/tool instructions."""
    check_stage(cycle,'research')
    try:
        reader=csv.DictReader(io.StringIO(csv_text, newline=''),strict=True)
        expected={'vendor','cost_usd','impact','feasibility','claim','source_ref'}
        if not reader.fieldnames or set(reader.fieldnames)!=expected:
            raise HTTPException(422,'CSV headers must be vendor,cost_usd,impact,feasibility,claim,source_ref')
        rows=list(reader)
        if not 1<=len(rows)<=100:
            raise HTTPException(422,'CSV must have 1–100 data rows')
    except csv.Error as exc:
        raise HTTPException(422,f'Invalid CSV: {exc}') from exc
    created=[];issues=[]
    existing={o.name.strip().casefold() for o in db.scalars(select(CEOOption).where(CEOOption.cycle_id==cycle.id)).all()}
    for idx,row in enumerate(rows,start=2):
        try:
            if None in row or any(v is None for v in row.values()):raise ValueError('missing column')
            name=row['vendor'].strip();claim=row['claim'].strip();ref=row['source_ref'].strip()
            if not (2<=len(name)<=160 and 8<=len(claim)<=3000 and 2<=len(ref)<=600):raise ValueError('missing or oversized vendor, claim or source')
            if name.casefold() in existing:raise ValueError('duplicate vendor name')
            cost=cents(row['cost_usd'])
            impact=int(row['impact']);feasibility=int(row['feasibility'])
            if not 0<=impact<=5 or not 0<=feasibility<=5:raise ValueError('impact/feasibility must be 0–5')
        except (ValueError,TypeError,HTTPException) as exc:
            issues.append(f'Row {idx}: {str(getattr(exc,"detail",exc))[:160]}')
            continue
        source=add_evidence(db,cycle,title=f'{name} proposal',source_type='user_csv',
             source_ref=ref,excerpt=claim)
        if source.quarantined:
            issues.append(f'Row {idx}: adversarial instructions detected; evidence quarantined')
            continue
        opt=CEOOption(workspace_id=cycle.workspace_id,cycle_id=cycle.id,name=name,
             summary=claim,capital_cents=cost,impact=impact,feasibility=feasibility,
             evidence_ids=[source.id],assumptions='User-provided ratings require review',
             downside_risk='No independent diligence performed',stop_plan='Do not authorize purchase or contract')
        db.add(opt);db.flush();created.append({'option_id':opt.id,'evidence_id':source.id,'name':name})
        existing.add(name.casefold())
    cycle.issues=list(cycle.issues or [])+issues
    return {'imported':created,'issues':issues,'rows_received':len(rows)}


def create_report(db:Session,cycle:CEOCycle):
    check_stage(cycle,'executing')
    goal=db.get(CEOGoal,cycle.goal_id)
    options=db.scalars(select(CEOOption).where(CEOOption.cycle_id==cycle.id)).all()
    tasks=db.scalars(select(CEOWorkItem).where(CEOWorkItem.cycle_id==cycle.id)).all()
    kpis=db.scalars(select(CEOKPI).where(CEOKPI.cycle_id==cycle.id)).all()
    supporting={e.id:e for e in db.scalars(select(CEOEvidence).where(CEOEvidence.cycle_id==cycle.id)).all()}
    ranked=sorted([o for o in options if o.score is not None],key=lambda o:(-o.score,o.name))
    complete=all(t.status=='owner_reviewed' for t in tasks)
    issues=list(cycle.issues or [])
    if not complete: issues.append('Some delegated/planned tasks have not been reviewed; report is partial')
    if any(k.observed is None for k in kpis):issues.append('Some KPIs have no observed value')
    data={
        'title':'CEO decision and supervision brief',
        'objective':goal.objective,'success_measure':goal.success_measure,'horizon':goal.horizon,
        'limitations':'This is an owner-reviewed proposal, not independent verification or causal attribution.',
        'decision':'PROVISIONAL_RECOMMENDATION' if complete and len(ranked)>=2 and not any('contradict' in x.lower() for x in issues) else 'INSUFFICIENT_EVIDENCE',
        'ranked_options':[option_view(o) for o in ranked],
        'sources':[{'id':e.id,'title':e.title,'source_type':e.source_type,'source_ref':e.source_ref,
                    'reliability':e.reliability,'quarantined':e.quarantined,'contradiction_of':e.contradiction_of,
                    'content_sha256':e.content_sha256} for e in supporting.values()],
        'tasks':[task_view(t) for t in tasks],
        'kpis':[kpi_view(k) for k in kpis],
        'capital_limit_usd':cents_str(goal.capital_limit_cents),
        'planned_task_cost_usd':cents_str(sum(t.estimated_cost_cents for t in tasks)),
        'issues':issues,'next_cycle':'Requires new owner approval and explicit objective/budget.',
        'external_writes':0,
    }
    report=CEOReport(workspace_id=cycle.workspace_id,cycle_id=cycle.id,
                     status='awaiting_owner_review',content=data,content_hash=canonical_hash(data))
    db.add(report);db.flush()
    advance(cycle,'reviewed')
    return report
