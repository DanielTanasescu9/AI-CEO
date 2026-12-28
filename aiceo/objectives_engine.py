"""Milestone 37: owner-reviewed OKRs, non-executing objectives and evidence-backed KPIs.

This domain observes existing canonical records; it NEVER schedules work, changes
budgets or treats an organizational role as an execution permission. Snapshots
are explicit, bounded, and have source provenance. A missing, conflicting or
stale observation is UNKNOWN, not zero or completion.
"""
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal, InvalidOperation
from fastapi import HTTPException
from sqlalchemy import select, func
from . import models as m
from .organization_engine import clean_name, clean_description, path as org_path
from .scheduling_engine import _lock_workspace
from .workflows import canonical_hash
from .services import audit

LIMITS = {'objectives': 250, 'depth': 16, 'key_results': 16, 'milestones': 30,
          'evidence': 100, 'snapshots': 200, 'receipts': 15000,
          'metric_source_rows': 5000}
METRICS = {'manual', 'completed_runs', 'completed_human_tasks'}
SOURCES = {'owner_attestation', 'run', 'human_task', 'artifact'}


def fail(code, message):
    raise HTTPException(code, message)


def iso(x):
    if x is None: return None
    if x.tzinfo is None: x=x.replace(tzinfo=timezone.utc)
    return x.isoformat()


def as_utc(value):
    if value.tzinfo is None: return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def date_iso(raw):
    if type(raw) is not str or len(raw)!=10:
        fail(422,'Date must use YYYY-MM-DD')
    try: value=date.fromisoformat(raw)
    except ValueError: fail(422,'Date is invalid')
    if value.isoformat()!=raw or value.year<2000 or value.year>2200:
        fail(422,'Date must be canonical, between 2000 and 2200')
    return raw


def value_milli(raw):
    try:
        v=Decimal(str(raw))
        if not v.is_finite() or abs(v)>Decimal('1000000000') or v.as_tuple().exponent < -3:
            raise InvalidOperation()
        scaled=v*1000
        if scaled!=scaled.to_integral_value():raise InvalidOperation()
        return int(scaled)
    except (InvalidOperation, ValueError, TypeError):
        fail(422,'Metric numbers require at most three decimals, within 1 billion')


def number(v):
    return f'{Decimal(v)/1000:.3f}' if v is not None else None


def text(value, label, size=160):
    return clean_name(value,label,size)


def record(db, typ, wid, identifier, label='Record'):
    obj=db.get(typ,identifier,populate_existing=True) if identifier else None
    if not obj or obj.workspace_id!=wid:
        fail(404,label+' not found in current company')
    return obj


def authority(db, wid, uid, *, lock=False):
    if lock:_lock_workspace(db,wid)
    w=db.get(m.Workspace,wid,populate_existing=True)
    if w is None:fail(404,'Company not found')
    if w.state!='active':fail(409,'Company is not active')
    member=db.scalar(select(m.Membership).where(m.Membership.workspace_id==wid,
        m.Membership.user_id==uid).execution_options(populate_existing=True))
    if member is None or member.role!='owner':fail(403,'Company owner required for corporate objectives')
    return w,member


def reference(db, wid, kind, identifier, *, project_id=None):
    # Validation before storing a source link. Owner attestation cannot be
    # represented as independently verified evidence.
    if kind=='owner_attestation':
        if identifier is not None:fail(422,'Attestation cannot link a record ID')
        return {'source_kind':kind,'source_id':None,'provenance':'owner_attested'}
    table={'run':m.Run,'human_task':m.HumanTask,'artifact':m.StoredArtifact}.get(kind)
    if not table:fail(422,'Unsupported evidence source type')
    ref=record(db,table,wid,identifier,'Evidence source')
    if project_id and getattr(ref,'project_id',None)!=project_id:
        fail(409,'Evidence source belongs to a different project')
    if kind=='run' and ref.status!='completed':fail(409,'Run has not completed')
    if kind=='human_task' and ref.state!='completed':fail(409,'Human task has not been owner-reviewed as complete')
    return {'source_kind':kind, 'source_id':ref.id, 'provenance':'canonical_record'}


def ownership(db,wid,member_id,agent_id):
    if bool(member_id)==bool(agent_id):fail(422,'Choose one current human member or AI agent owner')
    if member_id:
        mem=record(db,m.Membership,wid,member_id,'Member owner')
        if mem.role not in ('owner','viewer'):fail(409,'Member owner is currently revoked')
    if agent_id:
        agent=record(db,m.Agent,wid,agent_id,'AI owner')
        if agent.lifecycle_state=='retired':fail(409,'Retired AI agents cannot receive new objectives')


def node_path(db,wid,node_id):
    seen=set(); chain=[]
    while node_id:
        if node_id in seen or len(chain)>=LIMITS['depth']:
            fail(409,'Objective hierarchy contains a cycle or exceeds the depth limit')
        seen.add(node_id)
        n=record(db,m.CorporateObjective,wid,node_id,'Objective parent')
        chain.append(n)
        node_id=n.parent_id
    return chain


def scope_check(db,wid,scope,dep_id,proj_id):
    if scope not in ('company','department','project'):fail(422,'Invalid objective scope')
    if scope=='company' and (dep_id or proj_id):fail(422,'Company objective has no department/project binding')
    if scope=='department':
        if not dep_id or proj_id:fail(422,'Department objective requires only a department')
        dep=record(db,m.OrgDepartment,wid,dep_id,'Department')
        if dep.state!='active':fail(409,'Department is retired')
    if scope=='project':
        if not proj_id or dep_id:fail(422,'Project objective requires only a project')
        record(db,m.Project,wid,proj_id,'Project')


def parent_check(db,wid,identifier,scope,dep_id,proj_id,start,end,current_id=None):
    if not identifier:return
    chain=node_path(db,wid,identifier)
    if current_id and any(n.id==current_id for n in chain):fail(409,'Objective hierarchy cycle rejected')
    parent=chain[0]
    if parent.state not in ('draft','active'):fail(409,'Parent objective cannot accept children')
    if not (parent.start_date <= start <= end <= parent.end_date):
        fail(409,'Child measurement period must fit within its parent')
    if parent.scope=='company':return
    if parent.scope=='department' and scope=='department':
        if parent.department_id not in {d.id for d in org_path(db,m.OrgDepartment,wid,dep_id)}:
            fail(409,'Department objective hierarchy must follow the actual department tree')
        return
    if parent.scope=='project' and scope=='project' and parent.project_id==proj_id:return
    fail(409,'Objective parent cannot own this scope')


def no_children_outside(db,wid,obj,start,end):
    children=db.scalars(select(m.CorporateObjective).where(m.CorporateObjective.workspace_id==wid,
        m.CorporateObjective.parent_id==obj.id)).all()
    if any(n.start_date<start or n.end_date>end for n in children):
        fail(409,'Child objective period would lie outside the edited parent')


def receipt(db,w,actor,kind,payload):
    prior=db.scalar(select(m.ObjectiveReceipt).where(m.ObjectiveReceipt.workspace_id==w.id)
        .order_by(m.ObjectiveReceipt.seq.desc()).limit(1))
    if (prior is None and (w.objective_receipt_sequence or w.objective_receipt_hash)) or (
        prior is not None and (prior.seq != w.objective_receipt_sequence or prior.digest != w.objective_receipt_hash)):
        fail(409,'Corporate objectives audit head is inconsistent')
    # Fail closed on any historical tampering, not merely a forged head.
    chain=db.scalars(select(m.ObjectiveReceipt).where(m.ObjectiveReceipt.workspace_id==w.id)
        .order_by(m.ObjectiveReceipt.seq).limit(LIMITS['receipts']+1)).all()
    head=None
    for seq, row_ in enumerate(chain,1):
        envelope_={'company_id':w.id,'seq':row_.seq,'actor_id':row_.actor_id,
            'kind':row_.kind,'payload':row_.payload,'previous_digest':row_.previous_digest,
            'created_at':iso(row_.created_at)}
        if row_.seq!=seq or row_.previous_digest!=head or row_.digest!=canonical_hash(envelope_):
            fail(409,'Corporate objectives audit chain integrity failure')
        head=row_.digest
    if head!=w.objective_receipt_hash or len(chain)!=w.objective_receipt_sequence:
        fail(409,'Objectives audit head verification failed')
    if w.objective_receipt_sequence >= LIMITS['receipts']:
        fail(409,'Objectives audit history limit reached')
    at=m.now();seq=w.objective_receipt_sequence+1
    envelope={'company_id':w.id,'seq':seq,'actor_id':actor,'kind':kind,
              'payload':payload,'previous_digest':w.objective_receipt_hash,'created_at':iso(at)}
    digest=canonical_hash(envelope)
    db.add(m.ObjectiveReceipt(workspace_id=w.id,actor_id=actor,seq=seq,kind=kind,
        payload=payload,previous_digest=w.objective_receipt_hash,digest=digest,created_at=at))
    w.objective_receipt_sequence=seq;w.objective_receipt_hash=digest;w.objective_revision+=1
    audit(db,w.id,actor,'objectives.'+kind,{'id':payload.get('id'),
        'objective_revision':w.objective_revision,'receipt_digest':digest})
    db.flush()


def history(db,wid,actor,limit=100):
    w,_=authority(db,wid,actor)
    all_rows=db.scalars(select(m.ObjectiveReceipt).where(m.ObjectiveReceipt.workspace_id==wid)
        .order_by(m.ObjectiveReceipt.seq).limit(LIMITS['receipts']+1)).all()
    if len(all_rows)>LIMITS['receipts']:fail(409,'Objectives history exceeds its configured capacity')
    head=None
    for seq,r in enumerate(all_rows,1):
        content={'company_id':wid,'seq':r.seq,'actor_id':r.actor_id,'kind':r.kind,
                 'payload':r.payload,'previous_digest':r.previous_digest,'created_at':iso(r.created_at)}
        if r.seq!=seq or r.previous_digest!=head or r.digest!=canonical_hash(content):
            fail(409,'Objectives audit chain verification failed')
        head=r.digest
    if len(all_rows)!=w.objective_receipt_sequence or head!=w.objective_receipt_hash:
        fail(409,'Objectives audit head verification failed')
    return {'revision':w.objective_revision,'head':head,
            'receipts':[{'seq':r.seq,'kind':r.kind,'actor_id':r.actor_id,'digest':r.digest,
                'previous_digest':r.previous_digest,'payload':r.payload,'created_at':iso(r.created_at)}
                for r in all_rows[-limit:][::-1]]}


def check_revision(obj, revision):
    if type(revision)!=int or obj.revision!=revision:fail(409,'Objective record changed; refresh its revision')


def count(db,table,wid,max_count,**extra):
    q=select(func.count()).select_from(table).where(table.workspace_id==wid)
    for key,value in extra.items():q=q.where(getattr(table,key)==value)
    if (db.scalar(q) or 0)>=max_count:fail(409,'Objective record bound reached')


def dates(start,end):
    start=date_iso(start);end=date_iso(end)
    if end<start:fail(422,'Objective period end must be after its start')
    if (date.fromisoformat(end)-date.fromisoformat(start)).days>3652:
        fail(422,'Objective period exceeds ten years')
    return start,end


def create(db,wid,actor,p):
    w,_=authority(db,wid,actor,lock=True)
    count(db,m.CorporateObjective,wid,LIMITS['objectives'])
    start,end=dates(p['start_date'],p['end_date'])
    scope_check(db,wid,p['scope'],p.get('department_id'),p.get('project_id'))
    ownership(db,wid,p.get('owner_member_id'),p.get('owner_agent_id'))
    parent_check(db,wid,p.get('parent_id'),p['scope'],p.get('department_id'),p.get('project_id'),start,end)
    n=m.CorporateObjective(workspace_id=wid,parent_id=p.get('parent_id'),scope=p['scope'],
        department_id=p.get('department_id'),project_id=p.get('project_id'),
        owner_member_id=p.get('owner_member_id'),owner_agent_id=p.get('owner_agent_id'),
        title=text(p['title'],'Objective title'),description=clean_description(p.get('description','')),
        start_date=start,end_date=end,state='draft',revision=0)
    db.add(n);db.flush();receipt(db,w,actor,'objective.create',{'id':n.id,'scope':n.scope,
        'parent_id':n.parent_id,'owner_member_id':n.owner_member_id,'owner_agent_id':n.owner_agent_id})
    return objective_view(n)


def edit(db,wid,actor,oid,p):
    w,_=authority(db,wid,actor,lock=True)
    n=record(db,m.CorporateObjective,wid,oid,'Objective');check_revision(n,p['revision'])
    if n.state in ('completed','archived'):fail(409,'Completed/archived objective is immutable')
    start,end=dates(p['start_date'],p['end_date'])
    scope_check(db,wid,p['scope'],p.get('department_id'),p.get('project_id'))
    ownership(db,wid,p.get('owner_member_id'),p.get('owner_agent_id'))
    parent_check(db,wid,p.get('parent_id'),p['scope'],p.get('department_id'),p.get('project_id'),start,end,n.id)
    no_children_outside(db,wid,n,start,end)
    children=db.scalars(select(m.CorporateObjective).where(
        m.CorporateObjective.workspace_id==wid,
        m.CorporateObjective.parent_id==n.id)).all()
    if children and (p['scope']!=n.scope or p.get('project_id')!=n.project_id or
                     p.get('department_id')!=n.department_id):
        fail(409,'Reparent dependent child objectives before changing parent scope')
    krs=db.scalars(select(m.ObjectiveKeyResult).where(m.ObjectiveKeyResult.objective_id==n.id)).all()
    if krs and (p['scope']!=n.scope or p.get('project_id')!=n.project_id or
                p.get('department_id')!=n.department_id):
        fail(409,'Remove active KR dependencies before changing objective scope')
    for key in ('parent_id','scope','department_id','project_id','owner_member_id','owner_agent_id'):
        setattr(n,key,p.get(key))
    n.title=text(p['title'],'Objective title');n.description=clean_description(p.get('description',''))
    n.start_date=start;n.end_date=end;n.revision+=1;n.updated_at=m.now()
    receipt(db,w,actor,'objective.edit',{'id':n.id,'revision':n.revision,'scope':n.scope})
    return objective_view(n)


def transition(db,wid,actor,oid,revision,action):
    w,_=authority(db,wid,actor,lock=True)
    n=record(db,m.CorporateObjective,wid,oid,'Objective');check_revision(n,revision)
    states={'activate':('draft','active'),'pause':('active','draft'),
            'complete':('active','completed'),'archive':('draft','archived')}
    if action not in states or (n.state!=states[action][0] and not (action=='archive' and n.state=='completed')):
        fail(409,'Objective state transition not allowed')
    if action=='complete':
        report=objective_dashboard(db,wid,n.id)
        if report['progress_bps']!=10000 or report['unknown'] or not (report['key_results'] or report['children']):
            fail(409,'Cannot complete an objective without current fully measured KRs')
        if report['open_milestones'] or any(c.state!='completed' for c in db.scalars(
            select(m.CorporateObjective).where(m.CorporateObjective.workspace_id==wid,
             m.CorporateObjective.parent_id==n.id)).all()):
            fail(409,'Milestones or children remain unresolved')
    if action=='archive':
        if db.scalar(select(func.count()).select_from(m.CorporateObjective).where(
           m.CorporateObjective.workspace_id==wid,
           m.CorporateObjective.parent_id==n.id,
           m.CorporateObjective.state!='archived')):
            fail(409,'Archive child objectives before their parent')
    n.state=states[action][1];n.revision+=1;n.updated_at=m.now()
    receipt(db,w,actor,'objective.'+action,{'id':n.id,'state':n.state,'revision':n.revision})
    return objective_view(n)


def objective_view(n):
    return {k:getattr(n,k) for k in ('id','workspace_id','parent_id','scope','department_id',
        'project_id','owner_member_id','owner_agent_id','title','description','start_date','end_date','state','revision')}


def kr_view(k):
    return {'id':k.id,'objective_id':k.objective_id,'name':k.name,'source':k.source,
        'filter_project_id':k.filter_project_id,'unit':k.unit,'baseline':number(k.baseline_milli),
        'target':number(k.target_milli),'weight':k.weight,'freshness_days':k.freshness_days,
        'state':k.state,'revision':k.revision}


def add_kr(db,wid,actor,oid,p):
    w,_=authority(db,wid,actor,lock=True)
    n=record(db,m.CorporateObjective,wid,oid,'Objective')
    check_revision(n,p['objective_revision'])
    if n.state not in ('draft','active'):fail(409,'Objective is not editable')
    count(db,m.ObjectiveKeyResult,wid,LIMITS['key_results'],objective_id=oid)
    source=p['source'];filter_id=p.get('filter_project_id')
    if source not in METRICS:fail(422,'Metric source unsupported')
    if n.scope=='department' and source!='manual':
        fail(422,'Department measurements require reviewed evidence; run/task records have no department mapping')
    if n.scope=='project' and filter_id!=n.project_id:fail(422,'Project metric must use that exact project')
    if filter_id:record(db,m.Project,wid,filter_id,'Metric project')
    baseline=value_milli(p['baseline']);target=value_milli(p['target'])
    if baseline==target:fail(422,'Target must differ from the baseline')
    if source!='manual' and (baseline<0 or target<0 or baseline%1000 or target%1000):
        fail(422,'Native completed-record counts require nonnegative integer targets')
    unit=text(p['unit'],'Metric unit',32)
    if source!='manual' and unit!='count':fail(422,'Canonical completion metrics use unit count')
    k=m.ObjectiveKeyResult(workspace_id=wid,objective_id=oid,name=text(p['name'],'Key result'),
        source=source,filter_project_id=filter_id,unit=unit,baseline_milli=baseline,
        target_milli=target,weight=p['weight'],freshness_days=p['freshness_days'])
    db.add(k);db.flush();n.revision+=1;n.updated_at=m.now()
    receipt(db,w,actor,'key_result.create',{'id':k.id,'objective_id':oid,'source':source,
        'filter_project_id':filter_id,'target_milli':target})
    return kr_view(k)


def edit_kr(db,wid,actor,kid,p):
    w,_=authority(db,wid,actor,lock=True)
    k=record(db,m.ObjectiveKeyResult,wid,kid,'Key result');check_revision(k,p['revision'])
    n=record(db,m.CorporateObjective,wid,k.objective_id,'Objective')
    if n.state not in ('draft','active') or k.state!='active':fail(409,'Key result is locked')
    baseline=value_milli(p['baseline']);target=value_milli(p['target'])
    if baseline==target:fail(422,'Target must differ from baseline')
    if k.source!='manual' and (min(baseline,target)<0 or baseline%1000 or target%1000):
        fail(422,'Canonical completion metrics require whole nonnegative counts')
    k.name=text(p['name'],'Key result');k.baseline_milli=baseline;k.target_milli=target
    k.weight=p['weight'];k.freshness_days=p['freshness_days'];k.revision+=1;k.updated_at=m.now()
    receipt(db,w,actor,'key_result.edit',{'id':k.id,'revision':k.revision,'target_milli':target})
    return kr_view(k)


def revoke_kr(db,wid,actor,kid,revision):
    w,_=authority(db,wid,actor,lock=True)
    k=record(db,m.ObjectiveKeyResult,wid,kid,'Key result');check_revision(k,revision)
    n=record(db,m.CorporateObjective,wid,k.objective_id,'Objective')
    if n.state not in ('draft','active') or k.state!='active':fail(409,'Key result cannot be retired')
    k.state='retired';k.revision+=1;k.updated_at=m.now()
    receipt(db,w,actor,'key_result.retire',{'id':k.id,'objective_id':n.id})
    return kr_view(k)


def observe(db,wid,actor,kid,p):
    w,_=authority(db,wid,actor,lock=True)
    k=record(db,m.ObjectiveKeyResult,wid,kid,'Key result')
    if k.source!='manual' or k.state!='active':fail(409,'Only active manually measured key results accept observations')
    n=record(db,m.CorporateObjective,wid,k.objective_id,'Objective')
    if n.state not in ('draft','active'):fail(409,'Objective cannot accept observations')
    if p['revision']!=k.revision:fail(409,'Key result revision changed')
    count(db,m.ObjectiveEvidence,wid,LIMITS['evidence'],key_result_id=k.id)
    try:
        observed=datetime.fromisoformat(p['observed_at'])
        if observed.tzinfo is None or observed.utcoffset() is None:raise ValueError()
        observed=as_utc(observed)
    except (ValueError,TypeError):fail(422,'Evidence observation requires timezone-aware ISO 8601 time')
    if observed>m.now()+timedelta(minutes=1):fail(422,'Future-dated evidence cannot be measured')
    if not (n.start_date<=observed.date().isoformat()<=n.end_date):
        fail(409,'Observation is outside the objective measurement period')
    link=reference(db,wid,p['source_kind'],p.get('source_id'),project_id=n.project_id)
    note=text(p['note'],'Evidence note',600)
    if len(note)<10:fail(422,'Evidence note must explain the measurement')
    value=value_milli(p['value'])
    # Same canonical record may be referenced for different evidence claims, but
    # never counted twice for the same key result without explicit retraction.
    if link['source_id']:
        conflict=db.scalar(select(m.ObjectiveEvidence).where(m.ObjectiveEvidence.workspace_id==wid,
            m.ObjectiveEvidence.key_result_id==kid,m.ObjectiveEvidence.source_kind==p['source_kind'],
            m.ObjectiveEvidence.source_id==link['source_id'],m.ObjectiveEvidence.state=='active'))
        if conflict:fail(409,'This key result already has an active observation for that source')
    e=m.ObjectiveEvidence(workspace_id=wid,key_result_id=kid,actor_id=actor,
        source_kind=p['source_kind'],source_id=link['source_id'],note=note,
        value_milli=value,observed_at=observed,state='active')
    db.add(e);db.flush()
    receipt(db,w,actor,'evidence.observe',{'id':e.id,'key_result_id':kid,'value_milli':value,
        'source_kind':e.source_kind,'source_id':e.source_id,'observed_at':iso(observed)})
    return evidence_view(e)


def evidence_view(e):
    return {'id':e.id,'key_result_id':e.key_result_id,'source_kind':e.source_kind,
        'source_id':e.source_id,'note':e.note,'value':number(e.value_milli),
        'observed_at':iso(e.observed_at),'created_at':iso(e.created_at),'state':e.state,
        'actor_id':e.actor_id}


def retract(db,wid,actor,eid,revision):
    w,_=authority(db,wid,actor,lock=True)
    e=record(db,m.ObjectiveEvidence,wid,eid,'Observation')
    k=record(db,m.ObjectiveKeyResult,wid,e.key_result_id,'Key result')
    check_revision(k,revision)
    n=record(db,m.CorporateObjective,wid,k.objective_id,'Objective')
    if n.state not in ('draft','active') or e.state!='active':fail(409,'Observation cannot be retracted')
    e.state='retracted';e.retracted_at=m.now()
    receipt(db,w,actor,'evidence.retract',{'id':eid,'key_result_id':k.id})
    return evidence_view(e)


def compute(db,wid,k):
    n=record(db,m.CorporateObjective,wid,k.objective_id,'Objective')
    if k.source=='manual':
        rows=db.scalars(select(m.ObjectiveEvidence).where(m.ObjectiveEvidence.workspace_id==wid,
            m.ObjectiveEvidence.key_result_id==k.id,m.ObjectiveEvidence.state=='active')
            .order_by(m.ObjectiveEvidence.observed_at.desc(),m.ObjectiveEvidence.id)
            .limit(LIMITS['evidence']+1)).all()
        if len(rows)>LIMITS['evidence']:fail(409,'Too many active objective observations')
        if rows:
            # Newest observed date, not newest entry, defines the current state.
            best=as_utc(rows[0].observed_at)
            top=[r for r in rows if as_utc(r.observed_at)==best]
            conflict=len({r.value_milli for r in top})>1
            stale=m.now()-best>timedelta(days=k.freshness_days)
            if conflict:quality='conflict'
            elif stale:quality='stale'
            elif rows[0].source_kind=='owner_attestation':quality='attested'
            else:quality='source_linked'
            # Recheck source validity at measurement time. A run/task that
            # ceased to be canonical, or a removed artifact, cannot substantiate
            # progress just because its historical link remains on an observation.
            source_unavailable=False
            if not (conflict or stale):
                for candidate in top:
                    if candidate.source_kind!='owner_attestation':
                        try:reference(db,wid,candidate.source_kind,candidate.source_id,
                            project_id=n.project_id)
                        except HTTPException:source_unavailable=True
            if source_unavailable:quality='source_unavailable'
            value=rows[0].value_milli if not (conflict or stale or source_unavailable) else None
            evidence=[{'id':r.id,'source_kind':r.source_kind,'source_id':r.source_id,
                       'observed_at':iso(r.observed_at),'value':number(r.value_milli)} for r in rows]
            provenance={'source':'manual','evidence':evidence,'latest_observed_at':iso(best),
                'conflicting_latest':conflict,'stale':stale}
        else:quality='unknown';value=None;provenance={'source':'manual','evidence':[]}
    else:
        if n.scope=='department':fail(409,'Department canonical records cannot be attributed safely')
        cls=m.Run if k.source=='completed_runs' else m.HumanTask
        state_col=cls.status if cls is m.Run else cls.state
        query=select(cls).where(cls.workspace_id==wid,state_col=='completed')
        if k.filter_project_id:query=query.where(cls.project_id==k.filter_project_id)
        # Only records inside the explicit objective window count. Run *finished*
        # time is the terminal event; human tasks require reviewed completed_at.
        t1=datetime.combine(date.fromisoformat(n.start_date),datetime.min.time(),timezone.utc)
        t2=datetime.combine(date.fromisoformat(n.end_date)+timedelta(days=1),datetime.min.time(),timezone.utc)
        event_col=cls.finished_at if cls is m.Run else cls.completed_at
        rows=db.scalars(query.where(event_col>=t1,event_col<t2).order_by(cls.id)
            .limit(LIMITS['metric_source_rows']+1)).all()
        if len(rows)>LIMITS['metric_source_rows']:
            fail(409,'Metric source exceeds bounded evidence limit; narrow its project or measurement period')
        value=len(rows)*1000
        quality='canonical_records'
        provenance={'source':k.source,'company_id':wid,'project_filter':k.filter_project_id,
            'period':{'start':n.start_date,'end':n.end_date},
            'record_count':len(rows),'record_ids':[r.id for r in rows],
            'record_times':[iso(getattr(r,'finished_at' if cls is m.Run else 'completed_at')) for r in rows]}
    digest=canonical_hash({'kr_id':k.id,'revision':k.revision,'objective_period':[n.start_date,n.end_date],
        'quality':quality,'value_milli':value,'provenance':provenance})
    if value is None:progress=None
    else:
        num=(value-k.baseline_milli)*10000
        den=k.target_milli-k.baseline_milli
        progress=min(10000,max(0,num//den)) if den>0 else min(10000,max(0,(-num)//(-den)))
    return {'source_digest':digest,'value_milli':value,'progress_bps':progress,
            'quality':quality,'provenance':provenance}


def recompute(db,wid,actor,kid,revision):
    w,_=authority(db,wid,actor,lock=True)
    k=record(db,m.ObjectiveKeyResult,wid,kid,'Key result');check_revision(k,revision)
    if k.state!='active':fail(409,'Retired key result cannot be measured')
    n=record(db,m.CorporateObjective,wid,k.objective_id,'Objective')
    if n.state=='archived':fail(409,'Archived objective is read-only')
    computed=compute(db,wid,k)
    latest=db.scalar(select(m.ObjectiveSnapshot).where(m.ObjectiveSnapshot.workspace_id==wid,
        m.ObjectiveSnapshot.key_result_id==kid).order_by(m.ObjectiveSnapshot.calculated_at.desc(),
        m.ObjectiveSnapshot.id.desc()).limit(1))
    if latest and latest.source_digest==computed['source_digest'] and (
        m.now()-as_utc(latest.calculated_at))<timedelta(days=k.freshness_days):
        return snapshot_view(latest,k)
    count(db,m.ObjectiveSnapshot,wid,LIMITS['snapshots'],key_result_id=k.id)
    obj=m.ObjectiveSnapshot(workspace_id=wid,key_result_id=k.id,actor_id=actor,**computed)
    db.add(obj);db.flush()
    receipt(db,w,actor,'key_result.recompute',{'id':obj.id,'key_result_id':kid,
        'quality':obj.quality,'source_digest':obj.source_digest,'progress_bps':obj.progress_bps})
    return snapshot_view(obj,k)


def snapshot_view(s,k):
    stale=m.now()-as_utc(s.calculated_at)>timedelta(days=k.freshness_days)
    return {'id':s.id,'key_result_id':k.id,'quality':'stale' if stale else s.quality,
        'recorded_quality':s.quality,'value':number(s.value_milli) if not stale else None,
        'progress_bps':s.progress_bps if not stale else None,
        'source_digest':s.source_digest,'provenance':s.provenance,
        'calculated_at':iso(s.calculated_at),'stale':stale}


def milestones(db,wid,oid):
    return db.scalars(select(m.ObjectiveMilestone).where(m.ObjectiveMilestone.workspace_id==wid,
        m.ObjectiveMilestone.objective_id==oid).order_by(m.ObjectiveMilestone.due_date,
        m.ObjectiveMilestone.id)).all()


def milestone_view(x):
    return {k:getattr(x,k) for k in ('id','objective_id','title','due_date','state','revision',
        'evidence_kind','evidence_id','evidence_note')}


def new_milestone(db,wid,actor,oid,p):
    w,_=authority(db,wid,actor,lock=True)
    n=record(db,m.CorporateObjective,wid,oid,'Objective');check_revision(n,p['objective_revision'])
    if n.state not in ('draft','active'):fail(409,'Objective milestones are locked')
    count(db,m.ObjectiveMilestone,wid,LIMITS['milestones'],objective_id=oid)
    due=date_iso(p['due_date'])
    if not n.start_date<=due<=n.end_date:fail(409,'Milestone due date outside objective period')
    x=m.ObjectiveMilestone(workspace_id=wid,objective_id=oid,title=text(p['title'],'Milestone'),due_date=due)
    db.add(x);db.flush();n.revision+=1
    receipt(db,w,actor,'milestone.create',{'id':x.id,'objective_id':oid,'due_date':due})
    return milestone_view(x)


def milestone_state(db,wid,actor,mid,p):
    w,_=authority(db,wid,actor,lock=True)
    x=record(db,m.ObjectiveMilestone,wid,mid,'Milestone');check_revision(x,p['revision'])
    n=record(db,m.CorporateObjective,wid,x.objective_id,'Objective')
    if n.state not in ('draft','active'):fail(409,'Objective milestones are locked')
    desired=p['state']
    if desired not in ('planned','blocked','achieved') or desired==x.state:
        fail(409,'Milestone state does not change')
    if desired=='achieved':
        ref=reference(db,wid,p['evidence_kind'],p.get('evidence_id'),project_id=n.project_id)
        note=text(p['evidence_note'],'Milestone review',600)
        if len(note)<10:fail(422,'Milestone review needs supporting reasoning')
        x.evidence_kind=ref['source_kind'];x.evidence_id=ref['source_id'];x.evidence_note=note
    else:x.evidence_kind=None;x.evidence_id=None;x.evidence_note=None
    x.state=desired;x.revision+=1;x.updated_at=m.now()
    receipt(db,w,actor,'milestone.state',{'id':x.id,'state':desired,
        'evidence_kind':x.evidence_kind,'evidence_id':x.evidence_id})
    return milestone_view(x)


def objective_dashboard(db,wid,oid, *, include_history=False, _cache=None, _visiting=None):
    """Evidence-backed KPI view, with bounded hierarchy rollups.

    A missing or stale KR or child is unknown, never silently zero. When an
    objective has both own KRs and child objectives each child contributes one
    equally weighted unit alongside the weighted own-KR aggregate.
    """
    if _cache is None:_cache={}
    if _visiting is None:_visiting=set()
    if oid in _visiting or len(_visiting)>=LIMITS['depth']:
        fail(409,'Objective hierarchy is cyclic or beyond maximum depth')
    if oid in _cache:return _cache[oid]
    _visiting.add(oid)
    try:
        n=record(db,m.CorporateObjective,wid,oid,'Objective')
        rows=db.scalars(select(m.ObjectiveKeyResult).where(m.ObjectiveKeyResult.workspace_id==wid,
            m.ObjectiveKeyResult.objective_id==oid).order_by(m.ObjectiveKeyResult.created_at,
            m.ObjectiveKeyResult.id)).all()
        report=[];weighted=0;total=0;unknown=0
        for k in rows:
            if k.state!='active':continue
            snap=db.scalar(select(m.ObjectiveSnapshot).where(m.ObjectiveSnapshot.workspace_id==wid,
                m.ObjectiveSnapshot.key_result_id==k.id).order_by(m.ObjectiveSnapshot.calculated_at.desc(),
                m.ObjectiveSnapshot.id.desc()).limit(1))
            metric=snapshot_view(snap,k) if snap else {'quality':'unknown','progress_bps':None,
                'value':None,'source_digest':None,'provenance':None,'calculated_at':None,'stale':False}
            if snap and not metric['stale']:
                current=compute(db,wid,k)
                if current['source_digest']!=snap.source_digest:
                    metric={**metric,'quality':'changed','value':None,'progress_bps':None,
                            'stale':True,'provenance':None}
            report.append({**kr_view(k),'measurement':metric})
            if metric['progress_bps'] is None:unknown+=1
            else:weighted+=metric['progress_bps']*k.weight;total+=k.weight
        ms=[milestone_view(x) for x in milestones(db,wid,oid)]
        children=db.scalars(select(m.CorporateObjective).where(m.CorporateObjective.workspace_id==wid,
            m.CorporateObjective.parent_id==oid).order_by(m.CorporateObjective.id)).all()
        child_views=[]
        for child in children:
            child_data=objective_dashboard(db,wid,child.id,_cache=_cache,_visiting=_visiting)
            child_views.append({'id':child.id,'title':child.title,'state':child.state,
                'scope':child.scope,'progress_bps':child_data['progress_bps'],
                'unknown':child_data['unknown']})
            if child_data['progress_bps'] is None:unknown+=1
            else:weighted+=child_data['progress_bps'];total+=1
        if not report and not children:unknown+=1
        progress=weighted//total if total and not unknown else None
        own=weighted if not children else weighted-sum(
            child['progress_bps'] or 0 for child in child_views)
        own_total=total-len([child for child in child_views if child['progress_bps'] is not None])
        data={**objective_view(n),'key_results':report,'milestones':ms,
            'open_milestones':sum(x['state']!='achieved' for x in ms),
            'own_progress_bps':own//own_total if own_total and not any(
                kr['measurement']['progress_bps'] is None for kr in report) else None,
            'progress_bps':progress,'unknown':unknown,'children':child_views}
        _cache[oid]=data
        return data
    finally:_visiting.remove(oid)


def dashboard(db,wid,actor, *, scope=None,department_id=None,project_id=None,state=None,owner_id=None):
    w,_=authority(db,wid,actor)
    q=select(m.CorporateObjective).where(m.CorporateObjective.workspace_id==wid)
    for field,value in [('scope',scope),('department_id',department_id),('project_id',project_id),
                        ('state',state)]:
        if value is not None:q=q.where(getattr(m.CorporateObjective,field)==value)
    if owner_id:q=q.where((m.CorporateObjective.owner_member_id==owner_id)|
                           (m.CorporateObjective.owner_agent_id==owner_id))
    rows=db.scalars(q.order_by(m.CorporateObjective.created_at,m.CorporateObjective.id)
        .limit(LIMITS['objectives']+1)).all()
    if len(rows)>LIMITS['objectives']:fail(409,'Objectives dashboard exceeds configured limit')
    cache={}
    items=[objective_dashboard(db,wid,r.id,_cache=cache) for r in rows]
    # All company identifiers are returned as data, never grant information
    # about another company or authority through this response.
    return {'workspace_id':wid,'revision':w.objective_revision,'receipt_head':w.objective_receipt_hash,
        'objectives':items,'counts':{'total':len(items),'completed':sum(x['state']=='completed' for x in items),
        'unknown_or_stale':sum(bool(x['unknown']) for x in items)}}
