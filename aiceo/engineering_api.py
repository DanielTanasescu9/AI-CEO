"""Owner controls for reviewed, revision-bound engineering work."""
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select,update
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from .security import identity,get_db
from .services import within,audit,create_run,cancel_queued
from .models import EngineeringIssue,EngineeringAttempt,StudioWorkspace,StudioProposal,Run,Reservation,now
from .studio_core import StudioFiles,safe_path
from .studio_api import _create_proposal
from . import engineering as eng
from . import repository as repo
from .workflows import cancel_request
router=APIRouter(prefix='/api/engineering')

class Strict(BaseModel):model_config=ConfigDict(extra='forbid')
class Scope(Strict):
    path:str=Field(min_length=1,max_length=160)
    operation:str=Field(pattern='^(upsert|delete)$')
class Issue(Strict):
    title:str=Field(min_length=3,max_length=120)
    requirements:str=Field(min_length=10,max_length=3500)
    constraints:str=Field(default='',max_length=1500)
    acceptance:list[str]=Field(min_length=1,max_length=12)
    tree_sha256:str=Field(pattern='^[a-f0-9]{64}$')
    context_paths:list[str]=Field(min_length=1,max_length=8)
    edit_scope:list[Scope]=Field(min_length=1,max_length=12)
    max_attempts:int=Field(default=4,ge=2,le=8)
    max_cost_micro:int=Field(default=100000,ge=0,le=1000000000)
    max_total_tokens:int=Field(default=100000,ge=2048,le=800000)
class Transition(Strict):
    expected_generation:int=Field(ge=0)
class Start(Transition):
    stage:str=Field(pattern='^(plan|patch)$')
    agent_id:str
    provider_id:str|None=None
    max_output_tokens:int=Field(default=2048,ge=256,le=8192)
    feedback:str=Field(default='',max_length=2000)
    plan_id:str|None=None
    plan_sha256:str|None=Field(default=None,pattern='^[a-f0-9]{64}$')
class Stage(Transition):
    result_sha256:str=Field(pattern='^[a-f0-9]{64}$')

def get_issue(db,ctx,iid):return within(db,EngineeringIssue,iid,ctx['workspace_id'])
def get_attempt(db,issue,aid):
    a=within(db,EngineeringAttempt,aid,issue.workspace_id)
    if a.issue_id!=issue.id:eng.fail('Attempt not found',404)
    return a

def attempt_view(db,issue,a):
    r=eng.linked(db,issue,a);p=db.get(StudioProposal,a.proposal_id) if a.proposal_id else None
    res=db.scalar(select(Reservation).where(Reservation.run_id==r.id))
    return {'id':a.id,'ordinal':a.ordinal,'stage':a.stage,'run_id':r.id,'run_status':r.status,'error':r.error,'validation_error':a.validation_error,'parent_id':a.parent_id,'result':a.result,'result_sha256':a.result_sha256,'proposal_id':a.proposal_id,'proposal_status':p.status if p else None,'reserved_micro_usd':res.maximum_micro_usd if res else None,'actual_micro_usd':res.actual_micro_usd if res else None,'reservation_status':res.status if res else None}

def view(db,issue):
    aa=[attempt_view(db,issue,a) for a in eng.attempts(db,issue)]
    state=issue.state
    if any(a['proposal_status']=='applied' for a in aa):state='applied'
    elif state=='open':
        try:eng.checked(db,issue)
        except HTTPException:state='stale_or_unsafe'
    return {'id':issue.id,'studio_workspace_id':issue.studio_workspace_id,'project_id':issue.project_id,'spec':issue.spec,'spec_sha256':issue.spec_sha256,'generation':issue.generation,'state':state,'attempts':aa,'created_at':issue.created_at}

@router.get('/workspaces/{wid}/issues')
def listing(wid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=within(db,StudioWorkspace,wid,ctx['workspace_id'])
    return [view(db,i) for i in db.scalars(select(EngineeringIssue).where(EngineeringIssue.workspace_id==w.workspace_id,EngineeringIssue.studio_workspace_id==w.id).order_by(EngineeringIssue.created_at.desc()).limit(50))]

@router.post('/workspaces/{wid}/issues',status_code=201)
def create(wid:str,payload:Issue,ctx=Depends(identity),db:Session=Depends(get_db)):
    return create_issue(wid,payload,ctx,db)

def create_issue(wid,payload,ctx,db,*,diagnostic_ref=None):
    w=within(db,StudioWorkspace,wid,ctx['workspace_id']);idx,files=repo.checked(db,w)
    if payload.tree_sha256!=idx.tree_sha256:eng.fail('Stale issue revision',409)
    context=list(dict.fromkeys(payload.context_paths));scope={}
    for p in context:
        if safe_path(p)!=p:eng.fail('Noncanonical context path')
        if p not in files:eng.fail('Context file absent')
    for edit in payload.edit_scope:
        p=eng.path_ok(edit.path)
        if p in scope or (edit.operation=='delete' and p not in files):eng.fail('Duplicate scope or absent deletion target')
        if p in files and p not in context:eng.fail('Existing edit targets must be included in selected source context')
        scope[p]=edit.operation
    spec={'title':eng.clean_text(payload.title,120),'requirements':eng.clean_text(payload.requirements,3500),'constraints':payload.constraints,'acceptance':[eng.clean_text(x,400) for x in payload.acceptance],'source':repo.reference(idx),'context_paths':context,'edit_scope':scope,'max_attempts':payload.max_attempts,'max_cost_micro':payload.max_cost_micro,'max_total_tokens':payload.max_total_tokens}
    if diagnostic_ref is not None:spec['diagnostic_reference']=diagnostic_ref
    issue=EngineeringIssue(workspace_id=w.workspace_id,project_id=w.project_id,studio_workspace_id=w.id,actor_id=ctx['user'].id,spec=spec,spec_sha256=eng.digest(spec));eng.context(issue,files)
    db.add(issue);db.flush();audit(db,w.workspace_id,ctx['user'].id,'engineering.issue.created',{'issue_id':issue.id,'spec_sha256':issue.spec_sha256});db.commit();return view(db,issue)

@router.get('/issues/{iid}')
def detail(iid:str,ctx=Depends(identity),db:Session=Depends(get_db)):return view(db,get_issue(db,ctx,iid))

@router.post('/issues/{iid}/attempts',status_code=201)
def start(iid:str,payload:Start,ctx=Depends(identity),db:Session=Depends(get_db)):
    issue=get_issue(db,ctx,iid);eng.fence(db,issue,payload.expected_generation);w,idx,files=eng.checked(db,issue,lock=True)
    aa=eng.attempts(db,issue);parent=None;plan=None;previous=None
    if len(aa)>=issue.spec['max_attempts']:eng.fail('Engineering attempt cap exhausted',409)
    if issue.spec['max_cost_micro'] <= 0:
        eng.fail('Engineering budget exhausted; no inference attempt may start', 409)
    if aa:
        last=aa[-1];r=eng.linked(db,issue,last)
        if r.status not in {'completed','failed','cancelled'}:eng.fail('Previous execution still active or uncertain',409)
        p=db.get(StudioProposal,last.proposal_id) if last.proposal_id else None
        if p and p.status!='rejected':eng.fail('Resolve existing Studio proposal before refinement',409)
        previous={'attempt_id':last.id,'run_status':r.status,'error':(r.error or '')[:1200],'validation_error':last.validation_error,'proposal_status':p.status if p else None,'previous_output_excerpt':(r.output or '')[:5000]}
    if payload.stage=='patch':
        if not payload.plan_id or not payload.plan_sha256:eng.fail('Explicit validated plan hash required')
        parent=get_attempt(db,issue,payload.plan_id)
        if parent.stage!='plan' or parent.result_sha256!=payload.plan_sha256:eng.fail('Plan approval hash mismatch',409)
        plan=eng.validated_result(parent,eng.linked(db,issue,parent))['payload']
        if eng.plan_result(issue,files,eng.decode(eng.linked(db,issue,parent).output))!=plan:eng.fail('Plan evidence changed',409)
        # Only the most recent validated plan may authorize subsequent patch attempts.
        if any(a.stage=='plan' and a.ordinal>parent.ordinal for a in aa):eng.fail('A newer plan supersedes this one',409)
    elif payload.plan_id or payload.plan_sha256:eng.fail('Plan stage cannot accept a parent')
    objective=eng.prompt(issue,files,payload.stage,plan,previous,payload.feedback)
    spec=issue.spec;max_cost=spec['max_cost_micro']//spec['max_attempts'];max_tokens=spec['max_total_tokens']//spec['max_attempts']
    run=create_run(db,issue.workspace_id,ctx['user'].id,issue.project_id,payload.agent_id,payload.provider_id,objective,'studio_plan',payload.max_output_tokens,'LOCAL_ONLY',['chat'],False,max_cost_micro=max_cost,max_total_tokens=max_tokens)
    a=EngineeringAttempt(workspace_id=issue.workspace_id,issue_id=issue.id,run_id=run.id,ordinal=len(aa)+1,stage=payload.stage,prompt_sha256=eng.text_hash(objective),request_sha256=eng.digest(payload.model_dump()),parent_id=parent.id if parent else None)
    db.add(a);db.flush();audit(db,issue.workspace_id,ctx['user'].id,'engineering.attempt.queued',{'issue_id':issue.id,'attempt_id':a.id,'stage':a.stage,'plan_sha256':payload.plan_sha256},run.id);db.commit();return view(db,issue)

@router.post('/issues/{iid}/attempts/{aid}/validate')
def validate(iid:str,aid:str,payload:Transition,ctx=Depends(identity),db:Session=Depends(get_db)):
    issue=get_issue(db,ctx,iid);eng.fence(db,issue,payload.expected_generation);w,idx,files=eng.checked(db,issue,lock=True);a=get_attempt(db,issue,aid);r=eng.linked(db,issue,a)
    if a.id!=eng.attempts(db,issue)[-1].id or r.status!='completed' or a.result is not None or a.proposal_id:eng.fail('Latest completed unvalidated attempt required',409)
    try:
        obj=eng.decode(r.output)
        if a.stage=='plan':result=eng.plan_result(issue,files,obj)
        else:
            parent=get_attempt(db,issue,a.parent_id);plan=eng.validated_result(parent,eng.linked(db,issue,parent))['payload'];result=eng.patch_result(issue,files,plan,obj)
    except HTTPException as exc:
        a.validation_error=str(exc.detail)[:1200]
        audit(db,issue.workspace_id,ctx['user'].id,'engineering.validation.rejected',{'issue_id':iid,'attempt_id':aid,'reason':a.validation_error});db.commit();raise
    a.validation_error=None
    envelope={'payload':result,'source':repo.reference(idx),'output_sha256':eng.text_hash(r.output),'issue_sha256':issue.spec_sha256,'stage':a.stage}
    a.result=envelope;a.result_sha256=eng.digest(envelope)
    audit(db,issue.workspace_id,ctx['user'].id,'engineering.attempt.validated',{'issue_id':iid,'attempt_id':aid,'result_sha256':a.result_sha256});db.commit();return view(db,issue)

@router.post('/issues/{iid}/attempts/{aid}/stage',status_code=201)
def stage(iid:str,aid:str,payload:Stage,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    issue=get_issue(db,ctx,iid);eng.fence(db,issue,payload.expected_generation);w,idx,files=eng.checked(db,issue,lock=True);a=get_attempt(db,issue,aid);r=eng.linked(db,issue,a)
    if a.stage!='patch' or a.proposal_id or a.id!=eng.attempts(db,issue)[-1].id or a.result_sha256!=payload.result_sha256:eng.fail('Latest validated unstaged patch and matching hash required',409)
    result=eng.validated_result(a,r)['payload'];parent=get_attempt(db,issue,a.parent_id);plan=eng.validated_result(parent,eng.linked(db,issue,parent))['payload']
    if eng.patch_result(issue,files,plan,eng.decode(r.output))!=result:eng.fail('Candidate validation changed',409)
    store=StudioFiles(str(request.app.state.artifact_store.root));changes=result['changes']
    planned=store.changes(w.id,changes)
    if planned!=changes:eng.fail('Studio change validation differs',409)
    p=_create_proposal(db,w,store,issue.spec['title'],changes,ctx['user'].id,source_run=r.id,commit=False)
    a.proposal_id=p['id'];audit(db,issue.workspace_id,ctx['user'].id,'engineering.patch.staged',{'issue_id':iid,'attempt_id':aid,'proposal_id':p['id'],'result_sha256':a.result_sha256});db.commit();return view(db,issue)

@router.post('/issues/{iid}/stop')
def stop(iid:str,payload:Transition,ctx=Depends(identity),db:Session=Depends(get_db)):
    issue=get_issue(db,ctx,iid);eng.fence(db,issue,payload.expected_generation)
    for a in eng.attempts(db,issue):
        r=eng.linked(db,issue,a)
        if a.proposal_id:
            p=db.get(StudioProposal,a.proposal_id)
            if not p or p.status not in {'pending','rejected'}:eng.fail('Applied or uncertain write cannot be stopped',409)
            if p.status=='pending' and db.execute(update(StudioProposal).where(StudioProposal.id==p.id,StudioProposal.status=='pending').values(status='rejected',decided_by=ctx['user'].id,decided_at=now())).rowcount!=1:eng.fail('Concurrent proposal decision',409)
        if r.status=='queued':cancel_queued(db,r,ctx['user'].id)
        elif r.status=='running':cancel_request(db,r)
    issue.state='stopped';audit(db,issue.workspace_id,ctx['user'].id,'engineering.issue.stopped',{'issue_id':iid});db.commit();return view(db,issue)
