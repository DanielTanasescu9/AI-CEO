"""Owner-reviewed integration operations; callbacks authenticate independently of login."""
import hashlib,hmac,time,json,re
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from pydantic import BaseModel,ConfigDict,Field,ValidationError
from sqlalchemy import select,update,func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .security import identity,get_db
from .services import within,audit
from .models import ApplicationConnector as Connector,ApplicationOperation as Operation,ApplicationCallback as Callback,ToolInvocation,ToolRequestReceipt,ToolGrant,Project,Agent,now
from .workflows import canonical_hash
from .knowledge_ingest import lock_project
from .external_transport import strict_json
from . import application_integrations as e
router=APIRouter(prefix='/api/integrations')

class Strict(BaseModel):model_config=ConfigDict(extra='forbid')
class Create(Strict):
    project_id:str
    agent_id:str
    name:str=Field(min_length=2,max_length=100)
    endpoint:str=Field(min_length=10,max_length=600)
    method:Literal['GET','POST','PUT','PATCH','DELETE']='GET'
    auth:Literal['none','bearer']='none'
    input_schema:dict
    output_schema:dict
    webhook_schema:dict|None=None
    minutes:int=Field(default=1440,ge=1,le=43200)
class Toggle(Strict):
    enabled:bool
    generation:int=Field(ge=0)
class Prepare(Strict):
    arguments:dict
    request_key:str=Field(min_length=8,max_length=100,pattern=r'^[A-Za-z0-9._:-]+$')
class Approve(Strict):
    plan_hash:str=Field(pattern=r'^[a-f0-9]{64}$')
    confirm_public:Literal[True]
    confirm_external_operation:Literal[True]
class Resolve(Strict):
    confirm_no_replay:Literal[True]
    evidence_reference:str=Field(min_length=10,max_length=300)

def bounded(model,limit):
    async def parse(request:Request):
        raw=bytearray()
        async for part in request.stream():
            if len(raw)+len(part)>limit:e.fail(413,'Integration request exceeds body limit')
            raw.extend(part)
        try:
            data=strict_json(raw)
            json.dumps(data,ensure_ascii=False,allow_nan=False).encode("utf-8")
            return model.model_validate(data)
        except (ValidationError,ValueError,TypeError,UnicodeError,RecursionError):e.fail(422,'Invalid integration request fields')
    return parse

def lock(db,c):
    db.execute(update(Connector).where(Connector.id==c.id).values(generation=Connector.generation));db.refresh(c)
def own(db,model,id,ctx):
    r=within(db,model,id,ctx['workspace_id'])
    if r.actor_id!=ctx['user'].id:e.fail(403,'Integration owner mismatch')
    return r
def cview(c):
    if not e.contract_valid(c):e.fail(409,'Connector contract integrity mismatch')
    try:e.operator_binding(c);bound=True
    except HTTPException:bound=False
    return {'id':c.id,'project_id':c.project_id,'agent_id':c.agent_id,'contract':c.contract,'contract_hash':c.contract_hash,'tool_id':e.tool_id(c),'enabled':c.enabled,'generation':c.generation,'expires_at':c.expires_at,'expired':e.aware(c.expires_at)<=now(),'operator_bound':bound}
def oview(o):
    if o.plan_hash!=canonical_hash(o.plan) or (o.result is not None and o.result_hash!=canonical_hash(o.result)):e.fail(409,'Operation integrity mismatch')
    return {'id':o.id,'connector_id':o.connector_id,'plan':o.plan,'plan_hash':o.plan_hash,'state':o.state,'result':o.result,'result_hash':o.result_hash,'invocation_id':o.invocation_id,'expires_at':o.expires_at,'requires_inspection':o.state in ('started','uncertain')}
def finish(db,o,state,result=None):
    o.state=state;o.result=result;o.result_hash=canonical_hash(result) if result is not None else None;o.finished_at=now()
    if o.invocation_id:
        t=db.get(ToolInvocation,o.invocation_id);t.state={'uncertain':'outcome_unknown','closed_unknown':'outcome_unknown'}.get(state,state);t.result={'operation_id':o.id,'result_sha256':o.result_hash} if result is not None else None;t.finished_at=o.finished_at
    audit(db,o.workspace_id,o.actor_id,'integration.'+state,{'operation_id':o.id,'connector_id':o.connector_id});db.commit()
@router.get('/policy')
def policy(ctx=Depends(identity)):
    return {'allowed_hosts':sorted(e.hosts()),'max_body_bytes':e.MAX_BODY,'owner_only':True,'webhook_window_seconds':300}
@router.get('/connectors')
def list_connectors(ctx=Depends(identity),db:Session=Depends(get_db)):
    return [cview(c) for c in db.scalars(select(Connector).where(Connector.workspace_id==ctx['workspace_id'],Connector.actor_id==ctx['user'].id).order_by(Connector.created_at.desc()).limit(100)).all()]
@router.post('/connectors',status_code=201)
def create(ctx=Depends(identity),db:Session=Depends(get_db),p:Create=Depends(bounded(Create,42000))):
    w=ctx['workspace_id'];lock_project(db,w,p.project_id);a=within(db,Agent,p.agent_id,w)
    if not a.enabled:e.fail(403,'Agent disabled')
    for s in (p.input_schema,p.output_schema,p.webhook_schema):
        if s is not None:e.schema_check(s)
    e.endpoint_check(p.endpoint)
    if db.scalar(select(func.count()).select_from(Connector).where(Connector.workspace_id==w))>=100:e.fail(409,'Connector capacity reached')
    contract=p.model_dump(exclude={'project_id','agent_id','minutes'})
    c=Connector(workspace_id=w,project_id=p.project_id,agent_id=p.agent_id,actor_id=ctx['user'].id,contract=contract,contract_hash=canonical_hash(contract),expires_at=now()+timedelta(minutes=p.minutes));db.add(c);db.flush();audit(db,w,c.actor_id,'integration.created',{'connector_id':c.id,'contract_hash':c.contract_hash});db.commit();return cview(c)
@router.get('/connectors/{cid}')
def detail(cid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    c=own(db,Connector,cid,ctx);ops=db.scalars(select(Operation).where(Operation.connector_id==c.id,Operation.workspace_id==c.workspace_id).order_by(Operation.created_at.desc()).limit(100)).all();callbacks=db.scalars(select(Callback).where(Callback.connector_id==c.id).order_by(Callback.created_at.desc()).limit(100)).all()
    return {**cview(c),'health':{'last_operation_state':ops[0].state if ops else 'not_checked','last_completed_at':next((o.finished_at for o in ops if o.state=='completed'),None),'continuous_monitoring':False},'operations':[oview(o) for o in ops],'callbacks':[{'event_id':x.event_id,'body_sha256':x.body_hash,'signed_at':x.signed_at,'received_at':x.created_at} for x in callbacks]}
@router.post('/connectors/{cid}/state')
def toggle(cid:str,ctx=Depends(identity),db:Session=Depends(get_db),p:Toggle=Depends(bounded(Toggle,2048))):
    c=own(db,Connector,cid,ctx);lock(db,c)
    if c.generation!=p.generation:e.fail(409,'Connector generation changed')
    if p.enabled:
        if e.aware(c.expires_at)<=now() or not e.contract_valid(c):e.fail(409,'Connector expired or invalid')
        e.endpoint_check(c.contract['endpoint']);e.operator_binding(c)
    c.enabled=p.enabled;c.generation+=1
    if not p.enabled:
        db.execute(update(ToolGrant).where(ToolGrant.workspace_id==c.workspace_id,ToolGrant.tool_id==e.tool_id(c)).values(enabled=False))
        db.execute(update(Operation).where(Operation.connector_id==c.id,Operation.state=='pending').values(state='cancelled',finished_at=now()))
    audit(db,c.workspace_id,c.actor_id,'integration.state',{'connector_id':c.id,'enabled':c.enabled,'generation':c.generation});db.commit();return cview(c)
@router.post('/connectors/{cid}/operations',status_code=201)
def prepare(cid:str,response:Response,ctx=Depends(identity),db:Session=Depends(get_db),p:Prepare=Depends(bounded(Prepare,16000))):
    c=own(db,Connector,cid,ctx);lock(db,c)
    old=db.scalar(select(Operation).where(Operation.workspace_id==c.workspace_id,Operation.request_key==p.request_key))
    if old:
        if old.connector_id!=c.id or old.actor_id!=c.actor_id or canonical_hash(old.plan.get('arguments'))!=canonical_hash(p.arguments):e.fail(409,'Operation key conflict')
        response.status_code=200;return oview(old)
    binding,secrets=e.authority(db,c);e.validate_args(c,p.arguments);e.check_secrets(p.arguments,secrets)
    if db.scalar(select(func.count()).select_from(Operation).where(Operation.connector_id==c.id,Operation.state=='pending'))>=50:e.fail(409,'Pending operation limit reached')
    plan={'connector_id':c.id,'contract_hash':c.contract_hash,'generation':c.generation,'binding_hash':binding,'method':c.contract['method'],'endpoint':c.contract['endpoint'],'arguments':p.arguments,'classification':'PUBLIC'}
    o=Operation(workspace_id=c.workspace_id,connector_id=c.id,actor_id=c.actor_id,request_key=p.request_key,plan=plan,plan_hash=canonical_hash(plan),expires_at=min(e.aware(c.expires_at),now()+timedelta(minutes=15)));db.add(o)
    try:db.flush();audit(db,c.workspace_id,c.actor_id,'integration.prepared',{'operation_id':o.id,'plan_hash':o.plan_hash});db.commit()
    except IntegrityError:db.rollback();e.fail(409,'Operation key conflict')
    return oview(o)
@router.get('/operations/{oid}')
def operation(oid:str,ctx=Depends(identity),db:Session=Depends(get_db)):return oview(own(db,Operation,oid,ctx))
@router.post('/operations/{oid}/execute')
def execute(oid:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db),p:Approve=Depends(bounded(Approve,2048))):
    o=own(db,Operation,oid,ctx);c=own(db,Connector,o.connector_id,ctx);lock(db,c);db.refresh(o);oview(o)
    if p.plan_hash!=o.plan_hash:e.fail(409,'Approval does not match exact operation')
    if o.state!='pending':return {**oview(o),'replayed':True}
    if e.aware(o.expires_at)<=now():e.fail(409,'Operation approval expired')
    binding,secrets=e.authority(db,c);e.validate_args(c,o.plan['arguments']);e.check_secrets(o.plan['arguments'],secrets)
    if o.plan['contract_hash']!=c.contract_hash or o.plan['generation']!=c.generation or o.plan['binding_hash']!=binding:e.fail(409,'Connector or operator binding changed after review')
    if db.scalar(select(Operation.id).where(Operation.connector_id==c.id,Operation.state.in_(['started','uncertain'])).limit(1)):e.fail(409,'Previous outcome requires reconciliation')
    if db.scalar(select(ToolRequestReceipt.id).where(ToolRequestReceipt.workspace_id==c.workspace_id,ToolRequestReceipt.request_key==o.request_key)):e.fail(409,'Canonical request key already used')
    t=ToolInvocation(workspace_id=c.workspace_id,project_id=c.project_id,agent_id=c.agent_id,tool_id=e.tool_id(c),args_hash=canonical_hash(o.plan['arguments']),state='started');db.add(t);db.flush();o.invocation_id=t.id;o.state='started';db.add(ToolRequestReceipt(workspace_id=c.workspace_id,actor_id=c.actor_id,invocation_id=t.id,request_key=o.request_key,request_hash=o.plan_hash,capability_hash=c.contract_hash));audit(db,c.workspace_id,c.actor_id,'integration.dispatched',{'operation_id':o.id,'plan_hash':o.plan_hash})
    try:db.commit()
    except IntegrityError:db.rollback();e.fail(409,'Concurrent operation admission conflict')
    # Already admitted: no lock/transaction held during I/O. Revocation cannot recall an in-flight call.
    try:
        result,body=e.call(c,o.plan['arguments'],secrets,o.id,getattr(request.app.state,'application_test_transport',None))
    except Exception:
        lock(db,c);db.refresh(o)
        if o.state=='started':finish(db,o,'uncertain')
        return oview(o)
    lock(db,c);db.refresh(o)
    if o.state!='started':return oview(o)
    finish(db,o,'completed',result);return {**oview(o),'response':body,'response_untrusted':True,'replayed':False}
@router.post('/operations/{oid}/cancel')
def cancel(oid:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    o=own(db,Operation,oid,ctx);c=own(db,Connector,o.connector_id,ctx);lock(db,c);db.refresh(o);oview(o)
    if o.state!='pending':e.fail(409,'Only pending operations can be cancelled')
    finish(db,o,'cancelled');return oview(o)
@router.post('/operations/{oid}/reconcile')
def reconcile(oid:str,ctx=Depends(identity),db:Session=Depends(get_db),p:Resolve=Depends(bounded(Resolve,2048))):
    o=own(db,Operation,oid,ctx);c=own(db,Connector,o.connector_id,ctx);lock(db,c);db.refresh(o);oview(o)
    if o.state=='started':
        t=db.get(ToolInvocation,o.invocation_id)
        if not t or e.aware(t.created_at)>now()-timedelta(seconds=120):e.fail(409,'Allow in-flight request to settle first')
    elif o.state!='uncertain':e.fail(409,'Operation is not uncertain')
    finish(db,o,'closed_unknown',{'owner_reference_sha256':canonical_hash({'reference':p.evidence_reference}),'remote_outcome_verified':False,'never_replayed':True});return oview(o)
@router.post('/callbacks/{cid}')
async def callback(cid:str,request:Request,db:Session=Depends(get_db)):
    # No login required; HMAC authenticates exact connector, event, timestamp and raw body.
    c=db.get(Connector,cid)
    if not c:e.fail(404,'Callback unavailable')
    try:
        if not e.contract_valid(c) or not c.enabled or e.aware(c.expires_at)<=now():e.fail(403,'Callback unavailable')
        _,secrets=e.operator_binding(c);secret=secrets['webhook_env']
    except (HTTPException,KeyError):e.fail(403,'Callback unavailable')
    ts=request.headers.get('x-aiceo-timestamp','');event=request.headers.get('x-aiceo-event-id','');sig=request.headers.get('x-aiceo-signature','')
    if not ts.isascii() or not ts.isdigit() or len(ts)>10 or abs(int(time.time())-int(ts))>300 or not e.KEY_RE.fullmatch(event) or not re.fullmatch(r'[a-f0-9]{64}',sig):e.fail(401,'Invalid callback envelope')
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>e.MAX_BODY:e.fail(413,'Callback exceeds body limit')
        raw.extend(chunk)
    expected=hmac.new(secret.encode(),f'{cid}\n{ts}\n{event}\n'.encode()+raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig,expected):e.fail(401,'Invalid callback signature')
    try:body=strict_json(raw);e.validate_input({'schema':c.contract['webhook_schema'],'input_max_bytes':e.MAX_BODY},body)
    except (ValueError,TypeError,UnicodeError,RecursionError):e.fail(422,'Invalid callback JSON')
    lock(db,c);_,current=e.authority(db,c)
    if abs(int(time.time())-int(ts))>300:e.fail(401,'Callback timestamp expired')
    if current.get('webhook_env')!=secret:e.fail(403,'Callback credential changed')
    digest=hashlib.sha256(raw).hexdigest();old=db.scalar(select(Callback).where(Callback.connector_id==c.id,Callback.event_id==event))
    if old:
        if old.body_hash!=digest:e.fail(409,'Callback event ID conflict')
        return {'accepted':True,'duplicate':True,'event_id':event}
    r=Callback(connector_id=c.id,event_id=event,body_hash=digest,signed_at=int(ts));db.add(r)
    try:
        db.flush()
        # Only this verified callback gate can supply subscription data. With
        # no enabled subscription the legacy callback receipt is unchanged.
        from .event_engine import capture_callback
        capture_callback(db,c,r,body)
        audit(db,c.workspace_id,None,'integration.callback',{'connector_id':c.id,'event_id':event,'body_sha256':digest});db.commit()
    except IntegrityError:db.rollback();e.fail(409,'Concurrent callback conflict')
    return {'accepted':True,'duplicate':False,'event_id':event}
