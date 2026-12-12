"""Owner-scoped disposable desktop batches over the canonical authenticated runner."""
from datetime import timedelta,timezone
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select,update,func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .security import identity,get_db
from .services import within,audit
from .models import ComputerSession,Agent,Project,Workspace,Membership,ToolGrant,ToolInvocation,EnvironmentExecution,now
from .knowledge_ingest import lock_project
from .execution_protocol import ExecutionDenied,RunnerClient,digest,validate_spec
from .execution_api import new_receipt,dispatch,settle
from .desktop import APP,TOOL,image_config,observation,actions_valid

router=APIRouter(prefix='/api/computer')
class Prepare(BaseModel):
    model_config=ConfigDict(extra='forbid')
    project_id:str
    agent_id:str
    request_key:str=Field(min_length=8,max_length=100,pattern=r'^[A-Za-z0-9._:-]+$')
    objective:str=Field(min_length=2,max_length=500)
    actions:list[dict]=Field(min_length=1,max_length=12)
    minutes:int=Field(default=10,ge=1,le=15)
class Approval(BaseModel):
    model_config=ConfigDict(extra='forbid')
    plan_hash:str=Field(pattern=r'^[0-9a-f]{64}$')
    confirm_local_nonsensitive:Literal[True]


def aware(t):return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
def get_session(db,sid,ctx):
    s=within(db,ComputerSession,sid,ctx['workspace_id'])
    if s.actor_id!=ctx['user'].id:raise HTTPException(403,'Desktop owner mismatch')
    return s

def authority(db,s):
    from .company_authority import owner_http
    owner_http(db,s.workspace_id,s.actor_id,s.created_at)
    within(db,Project,s.project_id,s.workspace_id)
    a=within(db,Agent,s.agent_id,s.workspace_id)
    if not a.enabled or not db.scalar(select(Membership.id).where(Membership.workspace_id==s.workspace_id,Membership.user_id==s.actor_id,Membership.role=='owner')):raise HTTPException(403,'Desktop authority revoked')
    if not db.scalar(select(ToolGrant.id).where(ToolGrant.workspace_id==s.workspace_id,ToolGrant.project_id==s.project_id,ToolGrant.agent_id==s.agent_id,ToolGrant.tool_id==TOOL,ToolGrant.enabled==True)):raise HTTPException(403,'Desktop tool grant required')

def check_plan(s):
    if not isinstance(s.plan,dict) or s.plan_hash!=digest(s.plan) or any(s.plan.get(k)!=getattr(s,k) for k in ('workspace_id','project_id','agent_id','actor_id')):raise HTTPException(409,'Desktop plan integrity mismatch')
    try:validate_spec(s.plan['spec'])
    except (ExecutionDenied,KeyError,ValueError,TypeError):raise HTTPException(409,'Desktop plan invalid') from None
    return s.plan['spec']

def environment(db,s):
    if not s.invocation_id:return None
    return db.scalar(select(EnvironmentExecution).where(EnvironmentExecution.workspace_id==s.workspace_id,EnvironmentExecution.project_id==s.project_id,EnvironmentExecution.actor_id==s.actor_id,EnvironmentExecution.tool_invocation_id==s.invocation_id))

def view(db,s):
    spec=check_plan(s);env=environment(db,s);result=None;state=s.state
    if state=='pending' and aware(s.expires_at)<=now():state='expired'
    if state=='completed' and env:
        try:result=observation(env,spec)
        except ExecutionDenied:raise HTTPException(409,'Desktop observation integrity mismatch') from None
    return {'id':s.id,'project_id':s.project_id,'agent_id':s.agent_id,'plan':s.plan,'plan_hash':s.plan_hash,'state':state,'created_at':s.created_at,'expires_at':s.expires_at,'environment_execution_id':env.id if env else None,'environment_state':env.state if env else None,'result':result,'requires_inspection':state in ('running','uncertain','stopping'),'runtime_qualified':False}

def finish(db,sid,*,cancelled=False):
    # All actual runner results live in the canonical environment receipt; never replay.
    db.rollback();s=db.get(ComputerSession,sid);env=environment(db,s);spec=check_plan(s)
    if s.state not in ('running','uncertain','stopping'):return view(db,s)
    before=s.state;state='uncertain';result=None
    if env and env.state=='finished':
        if before=='stopping' or cancelled:state='cancelled'
        else:
            try:
                authority(db,s)
                if aware(s.expires_at)<=now() or image_config()!=spec['expected_image']:raise HTTPException(403,'Desktop authority changed')
                result=observation(env,spec);state='completed'
            except (ExecutionDenied,HTTPException):state='failed'
    elif env and env.state=='not_dispatched':state='cancelled'
    elif before=='stopping':state='stopping'
    won=db.execute(update(ComputerSession).where(ComputerSession.id==sid,ComputerSession.state==before).values(state=state)).rowcount
    if won:
        call=db.get(ToolInvocation,s.invocation_id)
        if call:
            call.state='completed' if state=='completed' else ('outcome_unknown' if state in ('uncertain','stopping') else 'denied')
            call.result={'environment_execution_id':env.id,'screen_sha256':result['final_sha256'],'classification':'LOCAL_ONLY'} if result else None
            call.error=None if result else 'Desktop '+state
            if state not in ('uncertain','stopping'):call.finished_at=now()
        audit(db,s.workspace_id,s.actor_id,'desktop.'+state,{'session_id':sid,'environment_execution_id':env.id if env else None})
    db.commit();db.expire_all();return view(db,db.get(ComputerSession,sid))

@router.get('/policy')
def policy(ctx=Depends(identity)):
    return {'configured':bool(image_config()),'qualified':False,'applications':[APP],'mode':'disposable_offline_batch','max_actions':12,'viewport':[640,360],'host_desktop':False,'external_model_transfer':False}

@router.post('/sessions',status_code=201)
def prepare(p:Prepare,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=ctx['workspace_id'];actor=ctx['user'].id;lock_project(db,w,p.project_id)
    a=within(db,Agent,p.agent_id,w)
    if not a.enabled:raise HTTPException(403,'Agent disabled')
    image=image_config()
    if not image:raise HTTPException(503,'Experimental desktop runner not configured')
    spec={'operation':'desktop_batch','application':APP,'actions':p.actions,'expected_image':image}
    try:validate_spec(spec)
    except (ExecutionDenied,ValueError,TypeError):raise HTTPException(422,'Invalid desktop action batch') from None
    plan={'workspace_id':w,'project_id':p.project_id,'agent_id':p.agent_id,'actor_id':actor,'objective':p.objective,'minutes':p.minutes,'spec':spec,'classification':'LOCAL_ONLY'};h=digest(plan)
    def prior():return db.scalar(select(ComputerSession).where(ComputerSession.workspace_id==w,ComputerSession.request_key==p.request_key))
    def replay(s):
        if s.actor_id!=actor or s.plan_hash!=h:raise HTTPException(409,'Desktop request key conflict')
        return view(db,s)
    old=prior()
    if old:return replay(old)
    if db.scalar(select(func.count()).select_from(ComputerSession).where(ComputerSession.workspace_id==w,ComputerSession.state=='pending',ComputerSession.expires_at>now()))>=10:raise HTTPException(409,'Too many pending desktop sessions')
    s=ComputerSession(workspace_id=w,project_id=p.project_id,agent_id=p.agent_id,actor_id=actor,request_key=p.request_key,plan=plan,plan_hash=h,expires_at=now()+timedelta(minutes=p.minutes));authority(db,s);db.add(s)
    try:db.flush();audit(db,w,actor,'desktop.prepared',{'session_id':s.id,'plan_hash':h});db.commit()
    except IntegrityError:
        db.rollback();old=prior()
        if old:return replay(old)
        raise HTTPException(409,'Desktop admission conflict') from None
    return view(db,s)

@router.get('/sessions')
def list_sessions(project_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,project_id,ctx['workspace_id'])
    return [view(db,s) for s in db.scalars(select(ComputerSession).where(ComputerSession.workspace_id==ctx['workspace_id'],ComputerSession.actor_id==ctx['user'].id,ComputerSession.project_id==project_id).order_by(ComputerSession.created_at.desc()).limit(50)).all()]

@router.get('/sessions/{sid}')
def detail(sid:str,ctx=Depends(identity),db:Session=Depends(get_db)):return view(db,get_session(db,sid,ctx))

@router.post('/sessions/{sid}/execute')
def execute(sid:str,p:Approval,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=get_session(db,sid,ctx);spec=check_plan(s)
    if p.plan_hash!=s.plan_hash:raise HTTPException(409,'Approval must match exact plan')
    if s.state!='pending':return view(db,s)
    if aware(s.expires_at)<=now() or image_config()!=spec['expected_image']:raise HTTPException(409,'Desktop plan expired or image changed')
    db.execute(update(Workspace).where(Workspace.id==s.workspace_id).values(name=Workspace.name));lock_project(db,s.workspace_id,s.project_id);authority(db,s)
    if db.scalar(select(ComputerSession.id).where(ComputerSession.workspace_id==s.workspace_id,ComputerSession.state.in_(['running','uncertain','stopping']))):raise HTTPException(409,'Resolve previous desktop session first')
    if db.execute(update(ComputerSession).where(ComputerSession.id==sid,ComputerSession.state=='pending',ComputerSession.plan_hash==p.plan_hash).values(state='running')).rowcount!=1:raise HTTPException(409,'Desktop admission conflict')
    call=ToolInvocation(workspace_id=s.workspace_id,project_id=s.project_id,agent_id=s.agent_id,tool_id=TOOL,args_hash=digest(spec),state='started');db.add(call);db.flush();s.invocation_id=call.id
    eid=new_receipt(db,s.workspace_id,s.project_id,s.actor_id,'desktop:'+sid,spec,tool=call.id).id
    audit(db,s.workspace_id,s.actor_id,'desktop.approved',{'session_id':sid,'plan_hash':s.plan_hash});db.commit()
    db.expire_all();s=get_session(db,sid,ctx)
    try:
        if s.state!='running' or aware(s.expires_at)<=now() or image_config()!=spec['expected_image']:raise HTTPException(409,'Desktop authority changed before dispatch')
        authority(db,s);check_plan(s)
    except HTTPException:
        db.get(EnvironmentExecution,eid).state='not_dispatched';db.commit();return finish(db,sid,cancelled=True)
    try:dispatch(db,eid,spec)
    except ExecutionDenied:pass
    return finish(db,sid)

@router.post('/sessions/{sid}/stop')
def stop(sid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=get_session(db,sid,ctx);check_plan(s);before=s.state
    if before not in ('pending','running','uncertain','stopping'):return view(db,s)
    target='cancelled' if before=='pending' else 'stopping'
    if db.execute(update(ComputerSession).where(ComputerSession.id==sid,ComputerSession.state==before).values(state=target)).rowcount!=1:raise HTTPException(409,'Desktop state changed')
    env=environment(db,s);eid=env.id if env else None;audit(db,s.workspace_id,s.actor_id,'desktop.stop_requested',{'session_id':sid});db.commit()
    if eid:
        db.rollback()
        try:settle(db,eid,RunnerClient().call('cancel',run_id=eid))
        except (ExecutionDenied,ValueError,TypeError):db.rollback()
        return finish(db,sid,cancelled=True)
    return view(db,get_session(db,sid,ctx))

@router.post('/sessions/{sid}/reconcile')
def reconcile(sid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=get_session(db,sid,ctx);check_plan(s);env=environment(db,s)
    if s.state not in ('running','uncertain','stopping') or not env:return view(db,s)
    if env.state in ('admitted','unknown'):
        eid=env.id;db.rollback()
        try:settle(db,eid,RunnerClient().call('status',run_id=eid))
        except (ExecutionDenied,ValueError,TypeError):db.rollback();raise HTTPException(503,'Desktop outcome unavailable; no replay') from None
    return finish(db,sid)
