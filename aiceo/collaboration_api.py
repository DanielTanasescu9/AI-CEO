"""Owner controls for configurable, local-only collaboration teams."""
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .security import identity,get_db
from .models import CollaborationTeam as Team,TeamAssignment as Task,Project,Agent,Provider,now
from .services import within,audit
from .workflows import canonical_hash
from .gateway import PreflightError
from .team_tools import Offer,TOOLS
from .read_tools import READ_TOOLS
from . import collaboration as co

router=APIRouter(prefix='/api/teams')

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid')

class Member(Strict):
    agent_id:str=Field(min_length=1,max_length=36)
    provider_id:str=Field(min_length=1,max_length=36)
    role:Literal['manager','participant']='participant'
    workload:int=Field(default=1,ge=1,le=4)
    tools:list[Literal['project.status','knowledge.search','knowledge.read','team.status','team.respond','team.delegate','team.review','team.result','memory.search']]=Field(default_factory=lambda:['team.respond'],max_length=9)
    require_evidence:bool=True
    max_steps:int=Field(default=4,ge=2,le=12)
    max_seconds:int=Field(default=300,ge=10,le=1800)
    max_output_tokens:int=Field(default=512,ge=128,le=2048)
    max_total_tokens:int=Field(default=30000,ge=512,le=200000)
    max_cost_micro:int=Field(default=100000,ge=0,le=100000000)

class NewTeam(Strict):
    idempotency_key:str=Field(pattern=r'^[A-Za-z0-9._:-]{8,128}$')
    name:str=Field(min_length=1,max_length=100)
    project_id:str=Field(min_length=1,max_length=36)
    members:list[Member]=Field(min_length=1,max_length=12)
    parallelism:int=Field(default=2,ge=1,le=4)
    max_depth:int=Field(default=2,ge=0,le=3)
    cost_cap_micro:int=Field(default=300000,ge=0,le=100000000)
    token_cap:int=Field(default=120000,ge=512,le=4800000)
    max_seconds:int=Field(default=1800,ge=10,le=86400)

class Enabled(Strict):
    enabled:bool

class Resolution(Strict):
    decision:Literal['accept','reject']
    reason:str=Field(min_length=1,max_length=1000)
    result_hash:str=Field(pattern=r'^[a-f0-9]{64}$')


def converted(exc):
    if isinstance(exc,PreflightError):raise HTTPException(409,str(exc)) from exc
    if isinstance(exc,IntegrityError):raise HTTPException(409,'Concurrent team update conflict') from exc
    raise exc


def locked(db,id,w):
    t=co.lock(db,id,w)
    if not t:raise HTTPException(404,'Team not found')
    return t


@router.get('')
def listing(ctx=Depends(identity),db:Session=Depends(get_db)):
    return [co.view(db,t) for t in db.scalars(select(Team).where(Team.workspace_id==ctx['workspace_id']).order_by(Team.created_at.desc()).limit(50))]

@router.get('/{id}')
def detail(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    return co.view(db,within(db,Team,id,ctx['workspace_id']))

@router.post('',status_code=201)
def create(p:NewTeam,response:Response,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=ctx['workspace_id'];actor=ctx['user'].id
    config=p.model_dump(mode='json',exclude={'name','project_id','idempotency_key','members'})
    members={}
    for m in p.members:
        if m.agent_id in members:raise HTTPException(422,'Duplicate team member')
        if 'team.respond' not in m.tools or (m.role!='manager' and 'team.delegate' in m.tools):raise HTTPException(422,'Team response required; only managers may delegate')
        ex=m.model_dump(mode='json',exclude={'agent_id','provider_id','role','workload'})
        ex['privacy_class']='LOCAL_ONLY';ex['tools']=sorted(set(ex['tools']))
        members[m.agent_id]={'provider_id':m.provider_id,'role':m.role,'workload':m.workload,'enabled':True,'execution':ex}
    config['members']=members
    fingerprint=canonical_hash({'name':p.name,'project_id':p.project_id,'config':config})
    def existing():return db.scalar(select(Team).where(Team.workspace_id==w,Team.request_key==p.idempotency_key))
    def replay(t):
        if t.request_hash!=fingerprint:raise HTTPException(409,'Team key reused with changed request')
        response.status_code=200;return co.view(db,t)
    old=existing()
    if old:return replay(old)
    try:
        within(db,Project,p.project_id,w)
        for id,m in members.items():
            a=within(db,Agent,id,w);provider=within(db,Provider,m['provider_id'],w)
            if not a.enabled or not provider.enabled or provider.category!='local':raise HTTPException(409,'Teams require enabled agents and local providers')
        t=Team(workspace_id=w,project_id=p.project_id,actor_id=actor,name=p.name,config=config,request_key=p.idempotency_key,request_hash=fingerprint,deadline=now()+timedelta(seconds=p.max_seconds))
        db.add(t);db.flush();audit(db,w,actor,'team.created',{'team_id':t.id,'request_hash':fingerprint});db.commit();return co.view(db,t)
    except (IntegrityError,HTTPException,PreflightError) as exc:
        db.rollback();old=existing()
        if old:return replay(old)
        converted(exc)

@router.post('/{id}/assignments',status_code=201)
def assign(id:str,p:Offer,response:Response,ctx=Depends(identity),db:Session=Depends(get_db)):
    try:
        t=locked(db,id,ctx['workspace_id']);a,created=co.offer(db,t,p);db.commit()
        if not created:response.status_code=200
        return co.view_task(a)
    except (IntegrityError,PreflightError,HTTPException) as exc:db.rollback();converted(exc)

@router.post('/{id}/members/{agent_id}')
def set_member(id:str,agent_id:str,p:Enabled,ctx=Depends(identity),db:Session=Depends(get_db)):
    t=locked(db,id,ctx['workspace_id']);m=t.config['members'].get(agent_id)
    if not m:raise HTTPException(404,'Team member not found')
    if t.state!='active':raise HTTPException(409,'Team stopped')
    # Revocation is permanent within this team; create a new team for a new grant.
    if p.enabled and not m['enabled']:raise HTTPException(409,'Revoked membership cannot be restored in the same team')
    t.config={**t.config,'members':{**t.config['members'],agent_id:{**m,'enabled':p.enabled}}}
    audit(db,t.workspace_id,ctx['user'].id,'team.membership',{'team_id':id,'agent_id':agent_id,'enabled':p.enabled});db.commit();return co.view(db,t)

@router.post('/{id}/assignments/{assignment_id}/resolve')
def resolve(id:str,assignment_id:str,p:Resolution,ctx=Depends(identity),db:Session=Depends(get_db)):
    t=locked(db,id,ctx['workspace_id']);a=co.scoped(db,t,assignment_id)
    if a.state!='completed' or not a.review or a.review['verdict']!='revise' or a.result_hash!=p.result_hash:raise HTTPException(409,'No matching completed review conflict')
    if a.resolution:
        if any(a.resolution[k]!=v for k,v in p.model_dump().items()):raise HTTPException(409,'Conflict resolution is immutable')
    else:
        a.resolution={**p.model_dump(),'owner_id':ctx['user'].id,'at':now().isoformat()}
        audit(db,t.workspace_id,ctx['user'].id,'team.conflict_resolution',{'team_id':id,'assignment_id':a.id,'decision':p.decision,'result_hash':p.result_hash})
    db.commit();return co.view_task(a)

@router.post('/{id}/stop')
def stop(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    t=locked(db,id,ctx['workspace_id'])
    if t.state=='active':t.state='stopping';audit(db,t.workspace_id,ctx['user'].id,'team.stop',{'team_id':id})
    for a in co.rows(db,t):
        if a.state=='pending':a.state='cancelled';a.reason='Owner stopped team'
    db.commit();return co.view(db,t)


@router.post('/{id}/assignments/{assignment_id}/cancel')
def cancel_assignment(id:str,assignment_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    t=locked(db,id,ctx['workspace_id']);a=co.scoped(db,t,assignment_id)
    if a.state not in co.ACTIVE:
        if a.cancel_requested or a.state=='cancelled':return co.view_task(a)
        raise HTTPException(409,'Assignment is already terminal')
    if not a.cancel_requested:
        a.cancel_requested=True
        if a.state=='pending':a.state='cancelled';a.reason='Owner cancelled assignment'
        audit(db,t.workspace_id,ctx['user'].id,'team.assignment_cancel_requested',{'team_id':id,'assignment_id':a.id})
    db.commit();return co.view_task(a)
