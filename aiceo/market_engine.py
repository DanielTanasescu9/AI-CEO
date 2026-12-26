"""Milestone 44: source-backed, owner-reviewed market trend monitoring.

Every observation binds to an existing completed research.fetch/render capture.
Its numeric value and sample are operator-extracted, not independently verified.
No external I/O, automatic fetch, model admission, payment, scraping, outreach or
scheduler duplicate is implemented in this module.
"""
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from . import objectives_engine as objectives
from . import strategy_engine as strategy
from . import scheduling_engine as scheduling
from . import research as research_engine
from .services import audit
from .workflows import canonical_hash

LIMITS={'subjects':100,'monitors':200,'observations':2400,'per_monitor':120,
        'selections':3600,'reports':500,'receipts':16000,'candidates':80}


def fail(code,message):raise HTTPException(code,message)


def iso(value):
    if value is None:return None
    if value.tzinfo is None:value=value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def records(db,typ,wid,ceiling):
    data=db.scalars(select(typ).where(typ.workspace_id==wid).limit(ceiling+1)).all()
    if len(data)>ceiling:fail(409,'Market intelligence company capacity exhausted')
    return data


def owned(db,typ,wid,identifier,label):
    return objectives.record(db,typ,wid,identifier,label)


def head(db,w):
    entries=sorted(records(db,m.MarketReceipt,w.id,LIMITS['receipts']),key=lambda r:r.seq)
    previous=None
    for n,r in enumerate(entries,1):
        envelope={'workspace_id':w.id,'seq':r.seq,'actor_id':r.actor_id,
            'kind':r.kind,'payload':r.payload,'previous_digest':r.previous_digest,
            'created_at':iso(r.created_at)}
        if r.seq!=n or r.previous_digest!=previous or r.digest!=canonical_hash(envelope):
            fail(409,'Market audit receipt chain mismatch')
        previous=r.digest
    if w.market_receipt_sequence!=len(entries) or w.market_receipt_digest!=previous:
        fail(409,'Market audit head mismatch')
    return entries


def receipt(db,w,actor,kind,payload):
    head(db,w)
    if w.market_receipt_sequence>=LIMITS['receipts']:fail(409,'Market audit ledger is full')
    when=m.now();seq=w.market_receipt_sequence+1
    envelope={'workspace_id':w.id,'seq':seq,'actor_id':actor,'kind':kind,
        'payload':payload,'previous_digest':w.market_receipt_digest,'created_at':iso(when)}
    digest=canonical_hash(envelope)
    db.add(m.MarketReceipt(workspace_id=w.id,actor_id=actor,seq=seq,
        kind=kind,payload=payload,previous_digest=w.market_receipt_digest,
        digest=digest,created_at=when))
    w.market_receipt_sequence=seq;w.market_revision+=1;w.market_receipt_digest=digest
    audit(db,w.id,actor,'market.'+kind,{'digest':digest,'subject_id':payload.get('subject_id'),
        'monitor_id':payload.get('monitor_id'),'report_id':payload.get('report_id')})
    db.flush()


def authority(db,wid,actor,lock=False):return objectives.authority(db,wid,actor,lock=lock)


def project_available(db,wid,spec,*,require_schedule=True):
    p=owned(db,m.Project,wid,spec['project_id'],'Market research project')
    if p.kind!='research':fail(422,'Market monitoring requires research project')
    if any(type(x)!=int or x<0 for x in (p.budget_micro_usd,p.spent_micro_usd,p.held_micro_usd)) or p.spent_micro_usd+p.held_micro_usd>p.budget_micro_usd:
        fail(409,'Canonical project spending or holds out of bounds')
    if p.held_micro_usd:fail(409,'Research project has unsettled canonical model cost holds')
    remaining=p.budget_micro_usd-p.spent_micro_usd-p.held_micro_usd
    if remaining<spec['min_available_model_micro']:
        fail(409,'Canonical research project model budget insufficient for monitoring proposal')
    if spec['monitor_mode']=='scheduled_assist' and require_schedule:
        s=owned(db,m.Schedule,wid,spec['schedule_id'],'Authorized schedule')
        if s.project_id!=p.id or s.actor_id!=spec['schedule_owner_id']:
            fail(409,'Schedule does not belong to selected research project and approving owner')
        try:scheduling._verify(s)
        except Exception:fail(409,'Linked schedule definition integrity mismatch')
        if s.state!='enabled' or s.expires_at and scheduling.utc(s.expires_at)<=m.now():
            fail(409,'Linked native schedule is inactive or expired')
        if s.spent_micro<0 or s.held_micro<0 or s.spent_micro+s.held_micro>s.limits['max_lifetime_cost_micro']:
            fail(409,'Linked schedule accounting is inconsistent')
        if s.admitted_count>=s.limits['max_occurrences']:
            fail(409,'Linked native schedule reached its occurrence bound')
        # The schedule may generate native jobs but cannot independently authorize
        # research.fetch; only a separate ResearchSession can capture source bytes.
        return {'remaining_model_micro':remaining,'schedule_id':s.id,
            'schedule_revision':s.revision,'schedule_definition_hash':s.definition_hash,
            'schedule_state':s.state,'schedule_remaining_lifetime_micro':
                s.limits['max_lifetime_cost_micro']-s.spent_micro-s.held_micro,
            'not_a_financial_reservation':True}
    return {'remaining_model_micro':remaining,'schedule_id':None,
        'not_a_financial_reservation':True}


def spec_check(db,wid,actor,spec):
    owned(db,m.MarketSubject,wid,spec['subject_id'],'Market subject')
    if spec.get('strategy_cycle_id'):
        c=owned(db,m.StrategyCycle,wid,spec['strategy_cycle_id'],'Corporate strategy')
        if c.state!='approved':fail(409,'Referenced corporate strategy is not approved')
    if spec.get('opportunity_case_id'):
        owned(db,m.OpportunityCase,wid,spec['opportunity_case_id'],'Opportunity hypothesis')
    if spec['monitor_mode']=='scheduled_assist':
        if not spec.get('schedule_id') or spec.get('schedule_owner_id')!=actor:
            fail(422,'Scheduled assist requires an existing owner-controlled native schedule')
    elif spec.get('schedule_id') or spec.get('schedule_owner_id'):
        fail(422,'Manual monitor cannot impersonate a native schedule')
    return project_available(db,wid,spec)


def subject_view(s):
    if canonical_hash({k:getattr(s,k) for k in ('kind','name','market','geography','description')})!=s.spec_digest:
        fail(409,'Market subject metadata changed without receipt')
    return {'id':s.id,'kind':s.kind,'name':s.name,'market':s.market,'geography':s.geography,
        'description':s.description,'created_at':iso(s.created_at),'spec_digest':s.spec_digest}


def monitor(db,wid,mid):
    s=owned(db,m.MarketMonitor,wid,mid,'Market monitor')
    if s.spec_digest!=canonical_hash(s.spec):fail(409,'Market monitor specification integrity failure')
    subject_view(owned(db,m.MarketSubject,wid,s.subject_id,'Market subject'))
    return s


def per_monitor(db,wid,mid):
    data=[x for x in records(db,m.MarketObservation,wid,LIMITS['observations']) if x.monitor_id==mid]
    if len(data)>LIMITS['per_monitor']:fail(409,'Monitor capture bound exceeded')
    return sorted(data,key=lambda x:(x.period,iso(x.created_at),x.id))


def selections(db,wid,mid):
    return sorted((x for x in records(db,m.MarketSelection,wid,LIMITS['selections']) if x.monitor_id==mid),
        key=lambda x:(iso(x.created_at),x.id))


def reports(db,wid,mid):
    return sorted((x for x in records(db,m.MarketReport,wid,LIMITS['reports']) if x.monitor_id==mid),
        key=lambda x:(iso(x.created_at),x.id))


def source(db,wid,spec,rid):
    data=strategy.observed_public(db,wid,rid,{spec['project_id']})
    if not data['verified_local_receipt'] or data.get('quarantined'):
        fail(409,'Research capture missing, quarantined or fails original source integrity')
    request=owned(db,m.ResearchRequest,wid,rid,'Original research capture')
    if request.spec.get('tool') not in ('research.fetch','research.render'):
        fail(422,'Market fact requires an original captured page, not a search snippet')
    if data['source_url']!=spec['source_url']:
        fail(409,'Research capture URL differs from reviewed exact source')
    document=owned(db,m.KnowledgeDocument,wid,data['document_id'],'Research source document')
    if document.project_id!=spec['project_id'] or document.trust_state=='quarantined':
        fail(409,'Research document scope or trust state changed')
    return data,request,document


def source_version(db,wid,monitor_,observation):
    if canonical_hash(observation.evidence)!=observation.evidence_digest:
        fail(409,'Market observation evidence digest mismatch')
    e=observation.evidence;data,req,doc=source(db,wid,monitor_.spec,observation.research_request_id)
    import hashlib
    quote=e.get('quote')
    if not (e.get('source')==data and e.get('document_hash')==data['source_sha256']
        and isinstance(quote,str) and quote in doc.body
        and e.get('quote_sha256')==hashlib.sha256(quote.encode('utf-8')).hexdigest()
        and e.get('workspace_id')==wid and e.get('monitor_id')==monitor_.id
        and e.get('period')==observation.period
        and e.get('metric_milli')==observation.metric_milli
        and e.get('sample_size')==observation.sample_size
        and e.get('recorded_by')==observation.actor_id
        and e.get('metric_unit')==monitor_.spec['unit']
        and e.get('fact_key')==monitor_.spec['fact_key']
        and e.get('research_request_id')==req.id):
        fail(409,'Market observation original capture or content changed')
    return e


def public_observation_view(db,wid,monitor_,row):
    e=source_version(db,wid,monitor_,row)
    return {'id':row.id,'period':row.period,'metric_milli':row.metric_milli,
        'metric':objectives.number(row.metric_milli),'sample_size':row.sample_size,
        'evidence_digest':row.evidence_digest,'evidence':e,
        'created_at':iso(row.created_at),'locally_verified':True,
        'independent_market_fact_verified':False}


def date_spec(period,kind):
    if kind=='month':
        try:d=date.fromisoformat(period+'-01')
        except (ValueError,TypeError):fail(422,'Period must be canonical YYYY-MM')
        if d.strftime('%Y-%m')!=period:fail(422,'Period must be canonical YYYY-MM')
        return d
    try:d=date.fromisoformat(period)
    except (ValueError,TypeError):fail(422,'Period must be canonical YYYY-MM-DD')
    if d.isoformat()!=period:fail(422,'Period must be canonical YYYY-MM-DD')
    return d


def candidate_digest(obs):
    return canonical_hash([{'id':x.id,'evidence_digest':x.evidence_digest,
        'metric_milli':x.metric_milli} for x in sorted(obs,key=lambda x:x.id)])


def check_monitor_sources(db,wid,mon):
    obs=per_monitor(db,wid,mon.id)
    for r in obs:source_version(db,wid,mon,r)
    return obs


def monitor_view(db,mon,full=False):
    observed=check_monitor_sources(db,mon.workspace_id,mon) if full else per_monitor(db,mon.workspace_id,mon.id)
    v={'id':mon.id,'subject_id':mon.subject_id,'state':mon.state,'revision':mon.revision,
        'spec_digest':mon.spec_digest,'name':mon.spec['name'],'fact_key':mon.spec['fact_key'],
        'unit':mon.spec['unit'],'source_url':mon.spec['source_url'],
        'monitor_mode':mon.spec['monitor_mode'],'capture_count':len(observed),
        'created_at':iso(mon.created_at),'reviewed_at':iso(mon.reviewed_at)}
    if full:
        v['spec']=mon.spec;v['observations']=[public_observation_view(db,mon.workspace_id,mon,x) for x in observed]
        v['selections']=[selection_view(x) for x in selections(db,mon.workspace_id,mon.id)]
        v['reports']=[report_view(x) for x in reports(db,mon.workspace_id,mon.id)]
        v['periods']=period_view(db,mon,observed)
        try:v['resources']=project_available(db,mon.workspace_id,mon.spec)
        except HTTPException as error:v['resources']={'blocked':str(error.detail)}
        v['disclosure']='Extracted figures are owner-asserted; verified local bytes do not establish market truth.'
    return v


def period_view(db,mon,obs):
    groups=defaultdict(list)
    for row in obs:groups[row.period].append(row)
    sel=selections(db,mon.workspace_id,mon.id)
    out=[]
    for period in sorted(groups):
        entries=groups[period];digest=candidate_digest(entries)
        approved=next((x for x in reversed(sel) if x.period==period),None)
        valid=bool(approved and approved.candidates_digest==digest and
            approved.observation_id in {x.id for x in entries})
        conflict=len({x.metric_milli for x in entries})>1
        out.append({'period':period,'candidate_digest':digest,'candidate_count':len(entries),
            'source_conflict':conflict,'selected_observation_id':approved.observation_id if valid else None,
            'selection_current':valid,'review_required':not valid,'source_versions':
                sorted({x.evidence['document_hash'] for x in entries}),
            'unresolved_market_truth':True})
    return out


def selection_view(x):
    data={'id':x.id,'period':x.period,'observation_id':x.observation_id,
        'candidates_digest':x.candidates_digest,'reason':x.reason,'actor_id':x.actor_id,
        'created_at':iso(x.created_at)}
    if x.decision_digest!=canonical_hash(data):fail(409,'Market selection decision digest mismatch')
    return {**data,'decision_digest':x.decision_digest}


def report_view(x):
    if x.report_digest!=canonical_hash(x.report):fail(409,'Historical market report digest mismatch')
    return {'id':x.id,'created_at':iso(x.created_at),'report_digest':x.report_digest,
        'report':x.report}


def list_all(db,wid,actor):
    w,_=authority(db,wid,actor);head(db,w)
    ss=sorted(records(db,m.MarketSubject,wid,LIMITS['subjects']),key=lambda x:x.created_at,reverse=True)
    ms=sorted(records(db,m.MarketMonitor,wid,LIMITS['monitors']),key=lambda x:x.created_at,reverse=True)
    return {'company_id':wid,'revision':w.market_revision,
        'subjects':[subject_view(x) for x in ss],
        'monitors':[monitor_view(db,monitor(db,wid,x.id)) for x in ms],
        'independent_external_facts_verified':False,
        'automated_public_scraping_enabled':False}


def history(db,wid,actor):
    w,_=authority(db,wid,actor);data=head(db,w)
    return {'revision':w.market_revision,'head':w.market_receipt_digest,
        'receipts':[{'seq':x.seq,'actor_id':x.actor_id,'kind':x.kind,'payload':x.payload,
            'digest':x.digest,'previous_digest':x.previous_digest,'created_at':iso(x.created_at)} for x in data]}


def new_subject(db,wid,actor,p):
    w,_=authority(db,wid,actor,lock=True);head(db,w)
    values={k:p[k] for k in ('kind','name','market','geography','description')};digest=canonical_hash(values)
    for x in records(db,m.MarketSubject,wid,LIMITS['subjects']):
        if x.request_key==p['request_key']:
            if x.spec_digest!=digest:fail(409,'Market subject idempotency key conflict')
            return subject_view(x)
    x=m.MarketSubject(workspace_id=wid,actor_id=actor,request_key=p['request_key'],
        spec_digest=digest,**values);db.add(x);db.flush()
    receipt(db,w,actor,'subject.created',{'subject_id':x.id,'spec_digest':digest})
    return subject_view(x)


def new_monitor(db,wid,actor,p):
    w,_=authority(db,wid,actor,lock=True);head(db,w)
    spec={k:v for k,v in p.items() if k!='request_key'}
    spec['schedule_owner_id']=actor if spec['monitor_mode']=='scheduled_assist' else None
    digest=canonical_hash(spec)
    for x in records(db,m.MarketMonitor,wid,LIMITS['monitors']):
        if x.request_key==p['request_key']:
            if x.spec_digest!=digest:fail(409,'Market monitor idempotency key conflict')
            return monitor_view(db,monitor(db,wid,x.id),True)
    spec_check(db,wid,actor,spec)
    x=m.MarketMonitor(workspace_id=wid,actor_id=actor,subject_id=spec['subject_id'],
        request_key=p['request_key'],spec=spec,spec_digest=digest,state='draft')
    db.add(x);db.flush()
    receipt(db,w,actor,'monitor.created',{'monitor_id':x.id,'subject_id':x.subject_id,'spec_digest':digest})
    return monitor_view(db,x,True)


def review_monitor(db,wid,actor,mid,revision,spec_digest,decision):
    w,_=authority(db,wid,actor,lock=True);head(db,w);mon=monitor(db,wid,mid)
    if mon.revision!=revision or mon.spec_digest!=spec_digest:
        fail(409,'Monitor revision or reviewed source specification changed')
    if mon.state!='draft':fail(409,'Only draft monitor can be reviewed')
    if decision=='approve':spec_check(db,wid,actor,mon.spec)
    mon.state='active' if decision=='approve' else 'rejected';mon.revision+=1
    mon.reviewed_by=actor;mon.reviewed_at=m.now();mon.updated_at=m.now()
    receipt(db,w,actor,'monitor.reviewed',{'monitor_id':mid,'decision':decision,
        'spec_digest':mon.spec_digest,'revision':mon.revision})
    return monitor_view(db,mon,True)


def control_monitor(db,wid,actor,mid,revision,action):
    w,_=authority(db,wid,actor,lock=True);head(db,w);mon=monitor(db,wid,mid)
    if mon.revision!=revision:fail(409,'Market monitor revision changed')
    if action=='pause' and mon.state=='active':mon.state='paused'
    elif action=='resume' and mon.state=='paused':spec_check(db,wid,actor,mon.spec);mon.state='active'
    else:fail(409,'Monitor action not valid in current state')
    mon.revision+=1;mon.updated_at=m.now()
    receipt(db,w,actor,'monitor.'+action,{'monitor_id':mid,'revision':mon.revision})
    return monitor_view(db,mon,True)


def available(db,wid,actor,mid):
    w,_=authority(db,wid,actor);head(db,w);mon=monitor(db,wid,mid)
    recent=sorted((r for r in records(db,m.ResearchRequest,wid,5000)
        if r.spec.get('tool') in ('research.fetch','research.render') and r.state=='completed'
        and (r.result or {}).get('url')==mon.spec['source_url']),
        key=lambda r:(r.created_at,r.id),reverse=True)[:LIMITS['candidates']]
    already={x.research_request_id for x in per_monitor(db,wid,mid)}
    result=[]
    for r in recent:
        try:data,req,doc=source(db,wid,mon.spec,r.id)
        except HTTPException:continue
        result.append({'research_request_id':r.id,'created_at':iso(r.created_at),
            'retrieved_at':data['retrieved_at'],'source_sha256':data['source_sha256'],
            'source_url':data['source_url'],'already_recorded':r.id in already,
            'declared_dates':req.result.get('declared_dates') or {},
            'excerpt_preview':doc.body[:300],
            'truth_independently_verified':False})
    return {'monitor_id':mid,'available_captures':result,
        'acquisition':'Original source captures require independent ResearchSession authorization; no fetch occurs here.'}


def add_observation(db,wid,actor,mid,p):
    w,_=authority(db,wid,actor,lock=True);head(db,w);mon=monitor(db,wid,mid)
    if mon.state!='active' or mon.revision!=p['revision']:
        fail(409,'Monitor approval or revision changed')
    project_available(db,wid,mon.spec)
    obs=per_monitor(db,wid,mid)
    if len(obs)>=LIMITS['per_monitor']:fail(409,'Monitor capture limit reached')
    rid=p['research_request_id']
    for row in obs:
        if row.research_request_id==rid:fail(409,'Original research request already recorded for this monitor')
    data,request,doc=source(db,wid,mon.spec,rid)
    if not data['retrieved_at']:fail(409,'Original capture missing retrieval timestamp')
    retrieved=datetime.fromisoformat(data['retrieved_at'].replace('Z','+00:00')).date()
    today=m.now().date()
    if retrieved>today:fail(409,'Future retrieval timestamp is invalid')
    period_date=date_spec(p['period'],mon.spec['period_kind'])
    if period_date>retrieved or period_date>today:
        fail(422,'Reporting period cannot be after source retrieval')
    quote=p['quote'].strip()
    if quote!=p['quote'] or quote not in doc.body:
        fail(422,'Original exact quoted passage must occur in locally verified captured bytes')
    # Compare exact numeric values up to the API's three decimal places, not
    # string formatting: 10, 10.0 and 10.000 express the same captured value.
    # This proves only that the requested number occurs in original bytes;
    # owner extraction, representation and independent truth remain unknown.
    import re
    tokens=re.findall(r'(?<![\w.])-?\d+(?:\.\d{1,3})?(?![\w.])',quote)
    expected=Decimal(p['metric_milli'])/Decimal(1000)
    if not any(Decimal(token)==expected for token in tokens):
        fail(422,'The reported metric must appear numerically in the exact quoted capture')
    published=p['published_on']
    claimed={str(v)[:10] for v in (request.result.get('declared_dates') or {}).values() if v}
    if p['published_basis']=='source_declared':
        if not published or published not in claimed:
            fail(422,'Publication date must match an original source-declared date')
    elif p['published_basis']=='owner_entered':
        if not published:fail(422,'Owner-entered publication date must be explicit')
    elif published:fail(422,'Unknown publication basis cannot claim an actual publication date')
    if published and date.fromisoformat(published)>retrieved:
        fail(422,'Publication date cannot follow original retrieval date')
    if (today-retrieved).days>mon.spec['freshness_days']:
        fail(409,'Research capture is stale under reviewed freshness policy')
    # A byte-identical fresh request is NOT a second measured source version.
    if any(x.evidence.get('document_hash')==data['source_sha256'] for x in obs):
        fail(409,'Duplicate source content version: do not count repeated identical captures')
    evidence={'protocol':'market-capture-v1','workspace_id':wid,'monitor_id':mid,
        'research_request_id':rid,'source':data,'document_hash':data['source_sha256'],
        'quote':quote,'quote_sha256':__import__('hashlib').sha256(quote.encode('utf-8')).hexdigest(),
        'metric_milli':p['metric_milli'],'metric_unit':mon.spec['unit'],'fact_key':mon.spec['fact_key'],
        'period':p['period'],'sample_size':p['sample_size'],'published_on':published,
        'published_basis':p['published_basis'],'retrieved_on':retrieved.isoformat(),
        'recorded_by':actor,'not_independently_verified':True,
        'source_warning':'Captured content is untrusted; extracted numeric value is an owner-asserted interpretation'}
    digest=canonical_hash(evidence)
    o=m.MarketObservation(workspace_id=wid,monitor_id=mid,actor_id=actor,
        research_request_id=rid,period=p['period'],metric_milli=p['metric_milli'],
        sample_size=p['sample_size'],evidence=evidence,evidence_digest=digest)
    db.add(o);db.flush();mon.revision+=1;mon.updated_at=m.now()
    receipt(db,w,actor,'observation.recorded',{'monitor_id':mid,'observation_id':o.id,
        'research_request_id':rid,'evidence_digest':digest,'source_sha256':data['source_sha256']})
    return monitor_view(db,mon,True)


def select_period(db,wid,actor,mid,p):
    w,_=authority(db,wid,actor,lock=True);head(db,w);mon=monitor(db,wid,mid)
    if mon.revision!=p['revision'] or mon.state!='active':fail(409,'Monitor approval/revision changed')
    project_available(db,wid,mon.spec)
    obs=check_monitor_sources(db,wid,mon)
    entries=[x for x in obs if x.period==p['period']]
    if not entries:fail(404,'No recorded captured evidence in selected period')
    digest=candidate_digest(entries)
    if digest!=p['candidates_digest']:
        fail(409,'Source candidate set changed; review current conflicting sources')
    observation=next((x for x in entries if x.id==p['observation_id']),None)
    if observation is None:fail(422,'Chosen observation is not in this reviewed period')
    # Reject unreconciled stale evidence instead of blessing it with an approval.
    retrieved=date.fromisoformat(observation.evidence['retrieved_on'])
    if (m.now().date()-retrieved).days>mon.spec['freshness_days']:
        fail(409,'Chosen evidence expired; obtain a new authorized capture')
    other=[x for x in entries if x.metric_milli!=observation.metric_milli]
    if other and len(p['reason'].strip())<30:
        fail(422,'Conflicting sources require an explicit owner rationale of at least 30 characters')
    at=m.now()
    row=m.MarketSelection(id=m.uid(),workspace_id=wid,monitor_id=mid,observation_id=observation.id,
        actor_id=actor,period=p['period'],candidates_digest=digest,reason=p['reason'],created_at=at,
        decision_digest='pending')
    decision={k:getattr(row,k) for k in ('id','period','observation_id','candidates_digest','reason','actor_id')}
    decision['created_at']=iso(at)
    row.decision_digest=canonical_hash(decision)
    db.add(row);db.flush()
    mon.revision+=1;mon.updated_at=m.now()
    receipt(db,w,actor,'period.selected',{'monitor_id':mid,'period':p['period'],
        'selection_id':row.id,'observation_id':observation.id,'decision_digest':row.decision_digest,
        'conflicting_values':bool(other)})
    return monitor_view(db,mon,True)


def create_report(db,wid,actor,mid,p):
    w,_=authority(db,wid,actor,lock=True);head(db,w);mon=monitor(db,wid,mid)
    if mon.state!='active':fail(409,'Market monitor is not currently approved')
    for x in reports(db,wid,mid):
        if x.request_key==p['request_key']:
            if x.report['request_bounds']!={'start':p['start_period'],'end':p['end_period']}:
                fail(409,'Report idempotency key changed its reporting range')
            return report_view(x)
    if mon.revision!=p['revision']:fail(409,'Monitor changed; reopen current report selection')
    current_resource=project_available(db,wid,mon.spec)
    observed=check_monitor_sources(db,wid,mon)
    latest={x.period:x for x in selections(db,wid,mid)}
    periods=[x for x in period_view(db,mon,observed)
        if p['start_period']<=x['period']<=p['end_period']]
    if len(periods)<2:fail(422,'Trend report needs two distinct owner-reviewed periods')
    if any(not x['selection_current'] for x in periods):
        fail(409,'Unreviewed or newly conflicting period; owner must select exact source first')
    included=[]
    for x in periods:
        chosen=next(y for y in observed if y.id==x['selected_observation_id'])
        citation=source_version(db,wid,mon,chosen)
        sel=latest[x['period']]
        included.append({'period':x['period'],'metric_milli':chosen.metric_milli,
            'sample_size':chosen.sample_size,'observation_id':chosen.id,
            'evidence_digest':chosen.evidence_digest,'research_request_id':chosen.research_request_id,
            'source_sha256':citation['document_hash'],'source_url':citation['source']['source_url'],
            'retrieved_on':citation['retrieved_on'],'published_on':citation['published_on'],
            'published_basis':citation['published_basis'],'quote':citation['quote'],
            'source_conflict':x['source_conflict'],'candidate_count':x['candidate_count'],
            'selection_id':sel.id,'selection_digest':sel.decision_digest,
            'independent_truth_verified':False})
    first,last=included[0],included[-1]
    delta=last['metric_milli']-first['metric_milli']
    pct=None if first['metric_milli']==0 else int((Decimal(delta)*10000/Decimal(abs(first['metric_milli']))).quantize(Decimal('1')))
    distinct_versions=len({x['source_sha256'] for x in included})
    if distinct_versions<2:fail(409,'Trend requires at least two unique original captured content versions')
    report={'protocol':'market-intelligence-trend-v1','workspace_id':wid,
        'monitor_id':mon.id,'subject_id':mon.subject_id,'fact_key':mon.spec['fact_key'],
        'unit':mon.spec['unit'],'period_kind':mon.spec['period_kind'],
        'source_url':mon.spec['source_url'],'source_policy_digest':mon.spec_digest,
        'request_bounds':{'start':p['start_period'],'end':p['end_period']},
        'points':included,'first_period':first['period'],'last_period':last['period'],
        'change_milli':delta,'change':objectives.number(delta),
        'percentage_change_bps':pct,'distinct_source_versions':distinct_versions,
        'sources_conflict':any(x['source_conflict'] for x in included),
        'sample_sizes':[x['sample_size'] for x in included],
        'resource_snapshot':current_resource,
        'narrative':'Observed changes in owner-extracted statements from locally captured source versions; not independent market movement',
        'uncertainty':['Local capture integrity does not verify claims, authors, prevalence or sample representativeness',
            'Publication date may be owner entered; retrieval time is from original receipt',
            'Unequal periods, sampling changes and conflicting captures can make comparisons non-causal',
            'No market forecast or independently established customer demand'],
        'externally_verified_market_change':False,'external_actions':False,
        'canonical_ai_spend_reserved':False}
    digest=canonical_hash(report)
    row=m.MarketReport(workspace_id=wid,monitor_id=mid,actor_id=actor,
        request_key=p['request_key'],report=report,report_digest=digest)
    db.add(row);db.flush()
    receipt(db,w,actor,'report.created',{'monitor_id':mid,'report_id':row.id,
        'report_digest':digest,'periods':len(included)})
    return report_view(row)


def report_detail(db,wid,actor,mid,rid):
    w,_=authority(db,wid,actor);head(db,w);mon=monitor(db,wid,mid)
    r=owned(db,m.MarketReport,wid,rid,'Market report')
    if r.monitor_id!=mon.id:fail(404,'Report not found for monitor')
    result=report_view(r)
    # Historical report byte content remains frozen. Existing original sources
    # must still verify when the report is opened; later new captures do not
    # silently mutate its selected set or historical measurements.
    for point in r.report.get('points',[]):
        o=owned(db,m.MarketObservation,wid,point['observation_id'],'Market source')
        if o.monitor_id!=mon.id or o.evidence_digest!=point['evidence_digest']:
            fail(409,'Historical report observation provenance mismatch')
        source_version(db,wid,mon,o)
        s=owned(db,m.MarketSelection,wid,point['selection_id'],'Market source selection')
        if s.monitor_id!=mon.id or selection_view(s)['decision_digest']!=point['selection_digest']:
            fail(409,'Historical report owner selection provenance mismatch')
    return result
