"""Owner workflow authoring, validation, versioning, execution and inspection."""
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .models import GraphDefinition,GraphExecution,Project,Agent,Provider,ModelCard,now
from .security import identity,get_db
from .services import within,audit
from .workflows import canonical_hash
from .graph_definition import compile_graph
from . import graph_engine as ge
from .gateway import PreflightError
from . import durability as du
from .modelhub import eligible

router=APIRouter(prefix='/api/graphs')

class Definition(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=100)
    version:int=Field(ge=1,le=1000000,strict=True)
    graph:dict

class Start(BaseModel):
    model_config=ConfigDict(extra='forbid')
    definition_id:str
    idempotency_key:str=Field(min_length=8,max_length=128,pattern=r'^[A-Za-z0-9._:-]+$')
    project_id:str
    agent_id:str
    provider_id:str
    privacy_class:Literal['PUBLIC','CONFIDENTIAL','LOCAL_ONLY']='LOCAL_ONLY'
    tools:list[Literal['project.status','knowledge.search','knowledge.read','mailbox.send','mailbox.read','mailbox.ack','mailbox.peers','memory.search']]=Field(default_factory=list,max_length=8)
    require_evidence:bool=True
    max_steps:int=Field(default=4,ge=1,le=12)
    max_seconds:int=Field(default=300,ge=10,le=1800)
    max_output_tokens:int=Field(default=512,ge=128,le=2048)
    node_token_cap:int=Field(default=30000,ge=512,le=200000)
    node_cost_micro:int=Field(default=100000,ge=0,le=100000000)
    total_token_cap:int=Field(default=120000,ge=512,le=9600000)
    total_cost_micro:int=Field(default=400000,ge=0,le=100000000)
    parallelism:int=Field(default=2,ge=1,le=4)
    max_retries:int=Field(default=2,ge=0,le=4,strict=True)
    retry_backoff_seconds:int=Field(default=2,ge=1,le=60,strict=True)


def checked(graph,db,workspace):
    def resolve(id):
        row=db.scalar(select(GraphDefinition).where(GraphDefinition.id==id,GraphDefinition.workspace_id==workspace))
        if row is None or canonical_hash(row.definition)!=row.digest:raise ValueError('Referenced workflow unavailable or integrity mismatch')
        return row.definition
    try:return compile_graph(graph,resolve)
    except (ValueError,TypeError,KeyError,RecursionError) as exc:raise HTTPException(422,'Invalid graph: '+str(exc)[:300]) from None


def def_view(row):return {k:getattr(row,k) for k in ('id','name','version','definition','digest','created_at')}

@router.post('/validate')
def validate(payload:Definition,ctx=Depends(identity),db=Depends(get_db)):
    plan=checked(payload.graph,db,ctx['workspace_id']);return {'valid':True,'plan':plan,'expanded_nodes':len(plan['nodes']),'agent_nodes':sum(n['kind']=='agent' for n in plan['nodes'].values())}

@router.get('/definitions')
def definitions(ctx=Depends(identity),db=Depends(get_db)):
    return [def_view(row) for row in db.scalars(select(GraphDefinition).where(GraphDefinition.workspace_id==ctx['workspace_id']).order_by(GraphDefinition.created_at.desc()).limit(100)).all()]

@router.post('/definitions',status_code=201)
def create(payload:Definition,ctx=Depends(identity),db=Depends(get_db)):
    checked(payload.graph,db,ctx['workspace_id'])
    row=GraphDefinition(workspace_id=ctx['workspace_id'],name=payload.name,version=payload.version,definition=payload.graph,digest=canonical_hash(payload.graph))
    try:
        db.add(row);db.flush();audit(db,row.workspace_id,ctx['user'].id,'graph.definition_created',{'definition_id':row.id,'digest':row.digest});db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,'This graph name/version already exists; choose a new version') from None
    return def_view(row)

@router.get('/definitions/{id}')
def definition(id:str,ctx=Depends(identity),db=Depends(get_db)):
    return def_view(within(db,GraphDefinition,id,ctx['workspace_id']))

@router.get('/executions')
def executions(ctx=Depends(identity),db=Depends(get_db)):
    return [ge.view(db,row) for row in db.scalars(select(GraphExecution).where(GraphExecution.workspace_id==ctx['workspace_id']).order_by(GraphExecution.created_at.desc()).limit(100)).all()]

@router.get('/executions/{id}')
def execution(id:str,ctx=Depends(identity),db=Depends(get_db)):
    return ge.view(db,within(db,GraphExecution,id,ctx['workspace_id']),True)

@router.post('/executions',status_code=201)
def start(payload:Start,response:Response,ctx=Depends(identity),db=Depends(get_db)):
    ws=ctx['workspace_id'];actor=ctx['user'].id
    if payload.idempotency_key.startswith(('schedule:','event:')):raise HTTPException(422,'Reserved internal request key namespace')
    request=payload.model_dump(mode='json',exclude={'idempotency_key'});request['tools']=sorted(set(request['tools']))
    fingerprint=canonical_hash(request)
    def existing():return db.scalar(select(GraphExecution).where(GraphExecution.workspace_id==ws,GraphExecution.request_key==payload.idempotency_key))
    def replay(old):
        legacy=canonical_hash({k:v for k,v in request.items() if k not in ('max_retries','retry_backoff_seconds')})
        if old.request_hash!=fingerprint and not ('max_retries' not in old.config and payload.max_retries==2 and payload.retry_backoff_seconds==2 and old.request_hash==legacy):raise HTTPException(409,'Idempotency key already used with different parameters')
        response.status_code=200;return ge.view(db,old,True)
    old=existing()
    if old:return replay(old)
    definition=within(db,GraphDefinition,payload.definition_id,ws)
    if canonical_hash(definition.definition)!=definition.digest:raise HTTPException(409,'Definition integrity mismatch')
    plan=checked(definition.definition,db,ws)
    for cls,id in ((Project,payload.project_id),(Agent,payload.agent_id),(Provider,payload.provider_id)):within(db,cls,id,ws)
    agents=sum(n['kind']=='agent' for n in plan['nodes'].values())
    if agents*payload.node_cost_micro>payload.total_cost_micro or agents*payload.node_token_cap>payload.total_token_cap:
        raise HTTPException(409,'Worst-case sum of all expanded agent node caps exceeds graph budget')
    child={k:request[k] for k in ('privacy_class','tools','require_evidence','max_steps','max_seconds','max_output_tokens')}
    child.update(max_cost_micro=payload.node_cost_micro,max_total_tokens=payload.node_token_cap)
    config={'max_retries':payload.max_retries,'retry_backoff_seconds':payload.retry_backoff_seconds,'child':child,'parallelism':payload.parallelism,'total_token_cap':payload.total_token_cap,'total_cost_micro':payload.total_cost_micro,'allocated_micro':agents*payload.node_cost_micro,'allocated_tokens':agents*payload.node_token_cap}
    g=GraphExecution(workspace_id=ws,actor_id=actor,definition_id=definition.id,project_id=payload.project_id,agent_id=payload.agent_id,provider_id=payload.provider_id,request_key=payload.idempotency_key,request_hash=fingerprint,config=config,plan=plan,plan_hash=canonical_hash(plan),nodes={k:{'state':'pending'} for k in plan['nodes']},events=[],deadline=now()+timedelta(seconds=payload.max_seconds))
    try:
        db.add(g);db.flush();ge.check_scope(db,g);du.checkpoint(db,g,'admission',actor);audit(db,ws,actor,'graph.execution_admitted',{'graph_id':g.id,'plan_hash':g.plan_hash});db.commit();return ge.view(db,g,True)
    except (IntegrityError,PreflightError,HTTPException) as exc:
        db.rollback();old=existing()
        if old:return replay(old)
        if isinstance(exc,HTTPException):raise
        raise HTTPException(409,str(exc) if isinstance(exc,PreflightError) else 'Graph admission conflict') from None

@router.post('/executions/{id}/cancel')
def cancel(id:str,ctx=Depends(identity),db=Depends(get_db)):
    within(db,GraphExecution,id,ctx['workspace_id']);g=ge.lock(db,id,ctx['workspace_id'])
    if g is None:raise HTTPException(409,'Graph is terminal')
    try:du.verify(db,g);valid=True
    except PreflightError:valid=False
    ge.stop(g,'Owner cancellation');ge.cancel_children(db,g)
    if valid:du.checkpoint(db,g,'owner_cancel',ctx['user'].id)
    db.commit();return ge.view(db,g,True)


class Control(BaseModel):
    model_config=ConfigDict(extra='forbid')
    checkpoint_id:str=Field(min_length=36,max_length=36)

class Decision(Control):
    node_id:str=Field(min_length=1,max_length=240)
    decision:Literal['approve','reject']


def control_graph(db,id,ctx,token):
    within(db,GraphExecution,id,ctx['workspace_id']);g=ge.lock(db,id,ctx['workspace_id'])
    if g is None:raise HTTPException(409,'Graph is terminal')
    if g.actor_id!=ctx['user'].id:raise HTTPException(403,'Initiating owner required')
    du.expect(db,g,token)
    try:ge.check_scope(db,g);ge.check_sources(db,g)
    except (PreflightError,HTTPException):raise HTTPException(409,'Graph authority or source changed') from None
    if ge.expired(g):raise HTTPException(409,'Graph deadline reached')
    return g


def check_resume_model(db,g):
    if not any(n['state'] in ('pending','retry_wait') and g.plan['nodes'][k]['kind']=='agent' for k,n in g.nodes.items()):return
    p=within(db,Provider,g.provider_id,g.workspace_id);card=db.get(ModelCard,p.id)
    if card is None or card.workspace_id!=g.workspace_id:raise HTTPException(409,'Model policy unavailable')
    child=g.config['child'];ok,why=eligible(p,card,child['privacy_class'],['chat'],child['max_output_tokens'])
    if not ok:raise HTTPException(409,'Model policy prevents resumption: '+why)
    # Full cost, quotas and token bounds are recalculated by canonical admission.


def commit_control(db,g,kind,actor):
    du.checkpoint(db,g,kind,actor);audit(db,g.workspace_id,actor,'graph.'+kind,{'graph_id':g.id})
    db.commit();return ge.view(db,g,True)

@router.post('/executions/{id}/pause')
def pause(id:str,payload:Control,ctx=Depends(identity),db=Depends(get_db)):
    g=control_graph(db,id,ctx,payload.checkpoint_id)
    if g.state!='active':raise HTTPException(409,'Only an active graph can pause')
    g.state='pausing' if any(n['state']=='running' for n in g.nodes.values()) else 'paused'
    return commit_control(db,g,'owner_pause',ctx['user'].id)

@router.post('/executions/{id}/resume')
def resume(id:str,payload:Control,ctx=Depends(identity),db=Depends(get_db)):
    g=control_graph(db,id,ctx,payload.checkpoint_id)
    if g.state!='paused':raise HTTPException(409,'Graph is not paused')
    check_resume_model(db,g);g.state='active'
    return commit_control(db,g,'owner_resume',ctx['user'].id)

@router.post('/executions/{id}/decision')
def decision(id:str,payload:Decision,ctx=Depends(identity),db=Depends(get_db)):
    g=control_graph(db,id,ctx,payload.checkpoint_id)
    n=g.nodes.get(payload.node_id,{})
    if g.state!='interrupted' or n.get('state')!='waiting_approval':raise HTTPException(409,'Approval is not pending')
    if du.utc(n['expires_at'])<=now():raise HTTPException(409,'Approval expired')
    actor=ctx['user'].id
    if payload.decision=='approve':
        check_resume_model(db,g)
        ge.transition(g,payload.node_id,'completed',output={'approved':True},approval_status='approved',decided_by=actor,decided_at=now().isoformat());g.state='active'
    else:
        ge.transition(g,payload.node_id,'failed',reason='Owner rejected approval',approval_status='rejected',decided_by=actor,decided_at=now().isoformat());ge.stop(g,'Owner rejected approval');ge.cancel_children(db,g)
    return commit_control(db,g,'owner_'+payload.decision,actor)
