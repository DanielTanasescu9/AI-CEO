"""External channel control; no callback has owner authority or automatically starts work."""
import hashlib,hmac,time,re
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter,Depends,Request,Response,HTTPException,Query
from pydantic import BaseModel,ConfigDict,Field,ValidationError
from sqlalchemy import select,update,func,or_,and_
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from .security import identity,get_db
from .models import MessageChannel as Channel,ChannelMessage as Message,ConversationSession as Chat,ConversationTurn as Turn,Workspace,now
from .services import audit
from .workflows import canonical_hash
from .application_api import bounded
from .external_transport import strict_json,ExternalDenied
from . import channel_transport as t,conversation as conv

router=APIRouter(prefix='/api/channels')
class Strict(BaseModel):model_config=ConfigDict(extra='forbid')
class New(Strict):
    session_id:str
    kind:Literal['email','telegram','discord','slack','whatsapp']
    adapter:Literal['relay','native']='relay'
    endpoint:str=Field(min_length=10,max_length=500)
    sender:str=Field(min_length=1,max_length=254)
    peer:str=Field(min_length=1,max_length=254)
    thread:str=Field(min_length=1,max_length=254)
    minutes:int=Field(default=1440,ge=1,le=43200)
class Toggle(Strict):
    enabled:bool
    generation:int=Field(ge=0)
    confirm_consent:Literal[True]
class Incoming(Strict):
    kind:Literal['message','opt_out','delivery']
    sender:str=Field(min_length=1,max_length=254)
    recipient:str=Field(min_length=1,max_length=254)
    thread:str=Field(min_length=1,max_length=254)
    text:str|None=Field(default=None,max_length=1800)
    operation_id:str|None=Field(default=None,max_length=36)
    provider_message_id:str|None=Field(default=None,max_length=256,pattern=r"^[!-~]+$")
    delivery_state:Literal['delivered','read','failed']|None=None
class Draft(Strict):
    request_key:str=Field(pattern=r'^[A-Za-z0-9._:-]{8,100}$')
    text:str|None=Field(default=None,max_length=1800)
    turn_id:str|None=Field(default=None,max_length=36)
class Approve(Strict):
    payload_hash:str=Field(pattern=r'^[a-f0-9]{64}$')
    confirm_public:Literal[True]
    confirm_recipient:Literal[True]
class Resolve(Strict):
    confirm_no_replay:Literal[True]
    reference:str=Field(min_length=10,max_length=300)

def lock(db,ch):
    db.execute(update(Channel).where(Channel.id==ch.id).values(generation=Channel.generation).execution_options(synchronize_session=False));db.refresh(ch)
    return ch

def workspace_lock(db,s):
    # Shared contact-consent lock, ordered before channel locks. No network operation holds it.
    db.execute(update(Workspace).where(Workspace.id==s.workspace_id).values(name=Workspace.name).execution_options(synchronize_session=False))

def contact_query(s,contract):
    return select(Channel.id).join(Chat,Chat.id==Channel.session_id).where(Chat.workspace_id==s.workspace_id,*(Channel.contract[k].as_string()==contract[k] for k in ('kind','sender','peer')))

def opted_out(db,s,contract):
    return bool(db.scalar(contact_query(s,contract).where(Channel.opted_out==True).limit(1)))

def owned(db,cid,ctx,write=False):
    ch=db.get(Channel,cid)
    if not ch:t.fail(404,'Channel not found')
    s=conv.lookup(db,ch.session_id,ctx,write)
    if write:workspace_lock(db,s);lock(db,ch)
    if ch.contract_hash!=canonical_hash(ch.contract):t.fail(409,'Channel contract integrity mismatch')
    return ch,s

def authority(db,ch,s,egress=False):
    from .company_authority import owner_http
    owner_http(db,s.workspace_id,s.actor_id,ch.created_at)
    if ch.session_id!=s.id or ch.contract_hash!=canonical_hash(ch.contract):t.fail(409,'Invalid channel scope or contract')
    conv.require_active(db,s)
    if not ch.enabled or ch.opted_out or opted_out(db,s,ch.contract) or t.aware(ch.expires_at)<=now():t.fail(409,'Channel disabled, opted out or expired')
    if egress and s.privacy_class!='PUBLIC':t.fail(403,'Only public-classified conversations can send external messages')
    return t.binding(ch, network=egress)

def view(ch):
    try:t.binding(ch, network=False);configured=True
    except HTTPException:configured=False
    from .channel_ingress import summary
    return {'id':ch.id,'session_id':ch.session_id,'contract':ch.contract,'contract_hash':ch.contract_hash,'enabled':ch.enabled,'opted_out':ch.opted_out,'generation':ch.generation,'expires_at':ch.expires_at,'operator_bound':configured,'native_ingress':summary(ch)}

def verify(m):
    if m.payload_hash!=canonical_hash(m.payload) or (m.result is None)!=(m.result_hash is None) or (m.result is not None and m.result_hash!=canonical_hash(m.result)):t.fail(409,'Channel receipt integrity mismatch')
    return m

def mview(m,hide=False):
    verify(m)
    return {'id':m.id,'channel_id':m.channel_id,'turn_id':m.turn_id,'direction':m.direction,'request_key':m.request_key,'payload':({k:v for k,v in m.payload.items() if k!='text'} if hide else m.payload),'payload_hash':m.payload_hash,'state':m.state,'result':m.result,'expires_at':m.expires_at,'created_at':m.created_at}

def hidden(db,s,m):
    turn=db.get(Turn,m.turn_id) if m.turn_id else None
    return s.state=='deleted' or conv.expired(s) or bool(turn and turn.state in ('redacted','context_revoked'))

def finish(db,ch,s,m,state,result=None):
    m.state=state;m.result=result;m.result_hash=canonical_hash(result) if result is not None else None;m.finished_at=now()
    audit(db,s.workspace_id,s.actor_id,'channel.'+state,{'channel_id':ch.id,'message_id':m.id,'payload_hash':m.payload_hash});db.commit()

def cancel_drafts(db,ch):
    db.execute(update(Message).where(Message.channel_id==ch.id,Message.direction=='outbound',Message.state=='pending').values(state='cancelled',finished_at=now()))

@router.get('')
def channels(session_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=conv.lookup(db,session_id,ctx);return [view(ch) for ch in db.scalars(select(Channel).where(Channel.session_id==s.id).order_by(Channel.created_at.desc()).limit(50)).all()]
@router.post('',status_code=201)
def create(ctx=Depends(identity),db:Session=Depends(get_db),p:New=Depends(bounded(New,4096))):
    s=conv.lookup(db,p.session_id,ctx,True);conv.require_active(db,s)
    if db.scalar(select(func.count()).select_from(Channel).where(Channel.session_id==s.id))>=20:t.fail(409,'Channel limit reached')
    c=p.model_dump(exclude={'session_id','minutes'});t.check_contract(c);workspace_lock(db,s)
    if opted_out(db,s,c):t.fail(409,'Contact has opted out in this workspace')
    if db.scalar(contact_query(s,c).where(Channel.contract['thread'].as_string()==c['thread'],Channel.expires_at>now(),Chat.state=='active',Chat.expires_at>now()).limit(1)):t.fail(409,'Contact and thread already bound to an active conversation')
    ch=Channel(session_id=s.id,contract=c,contract_hash=canonical_hash(c),expires_at=min(t.aware(s.expires_at),now()+timedelta(minutes=p.minutes)));db.add(ch);db.flush();audit(db,s.workspace_id,s.actor_id,'channel.created',{'channel_id':ch.id,'contract_hash':ch.contract_hash});db.commit();return view(ch)
@router.get('/{cid}')
def detail(cid:str,before:str|None=Query(default=None,max_length=36),limit:int=Query(default=50,ge=1,le=100),ctx=Depends(identity),db:Session=Depends(get_db)):
    ch,s=owned(db,cid,ctx)
    query=select(Message).where(Message.channel_id==ch.id)
    if before:
        cursor=db.get(Message,before)
        if not cursor or cursor.channel_id!=ch.id:t.fail(404,'Receipt cursor not found')
        query=query.where(or_(Message.created_at<cursor.created_at,and_(Message.created_at==cursor.created_at,Message.id<cursor.id)))
    rows=db.scalars(query.order_by(Message.created_at.desc(),Message.id.desc()).limit(limit+1)).all()
    unresolved=db.scalars(select(Message).where(Message.channel_id==ch.id,Message.direction=='outbound',Message.state.in_(['started','uncertain'])).order_by(Message.created_at,Message.id)).all()
    return {**view(ch),'messages':[mview(m,hidden(db,s,m)) for m in rows[:limit]],'next_before':rows[limit-1].id if len(rows)>limit else None,'unresolved':[mview(m,hidden(db,s,m)) for m in unresolved]}
@router.post('/{cid}/state')
def toggle(cid:str,ctx=Depends(identity),db:Session=Depends(get_db),p:Toggle=Depends(bounded(Toggle,2048))):
    ch,s=owned(db,cid,ctx,True)
    if ch.generation!=p.generation:t.fail(409,'Channel generation changed')
    if p.enabled:
        conv.require_active(db,s)
        if ch.opted_out or opted_out(db,s,ch.contract) or t.aware(ch.expires_at)<=now():t.fail(409,'Channel opted out or expired')
        t.binding(ch)
    ch.enabled=p.enabled;ch.generation+=1;cancel_drafts(db,ch)
    audit(db,s.workspace_id,s.actor_id,'channel.state',{'channel_id':ch.id,'enabled':ch.enabled,'generation':ch.generation});db.commit();return view(ch)

@router.post('/{cid}/callback')
async def callback(cid:str,request:Request,db:Session=Depends(get_db)):
    ch=db.get(Channel,cid)
    if not ch:t.fail(404,'Callback unavailable')
    # Authenticate before parsing or retaining external content. Relay attests provider identity.
    binding_hash,secrets=t.binding(ch, network=False);secret=secrets['callback_env'];ts=request.headers.get('x-aiceo-timestamp','');event=request.headers.get('x-aiceo-event-id','');sig=request.headers.get('x-aiceo-signature','')
    if not re.fullmatch(r'[0-9]{1,10}',ts) or abs(int(time.time())-int(ts))>300 or not t.KEY_RE.fullmatch(event) or not re.fullmatch(r'[a-f0-9]{64}',sig):t.fail(401,'Invalid callback envelope')
    raw=bytearray()
    async for part in request.stream():
        if len(raw)+len(part)>t.MAX_BODY:t.fail(413,'Callback too large')
        raw.extend(part)
    expected=hmac.new(secret.encode(),f'{cid}\n{ts}\n{event}\n'.encode()+raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,sig):t.fail(401,'Invalid callback signature')
    try:p=Incoming.model_validate(strict_json(raw))
    except (ValidationError,ValueError,TypeError,UnicodeError,RecursionError):t.fail(422,'Invalid callback fields')
    return accept_incoming(db,ch,p,event,hashlib.sha256(raw).hexdigest(),{
        'identity_assurance':'operator_relay_attested','binding_hash':binding_hash,
        'signed_at':int(ts),'request_sha256':hashlib.sha256(raw).hexdigest()})


def accept_incoming(db,ch,p,event,rawhash,authentication):
    """Admit authenticated normalized input; never grants owner or run authority."""
    if not t.KEY_RE.fullmatch(event) or not re.fullmatch(r'[a-f0-9]{64}',rawhash):t.fail(422,'Invalid event identity')
    if p.kind=='message':
        t.safe_text(p.text)
        if any(x is not None for x in (p.operation_id,p.provider_message_id,p.delivery_state)):t.fail(422,'Unexpected delivery fields')
    elif p.kind=='delivery':
        if p.text is not None or not p.operation_id or not p.provider_message_id or not p.delivery_state:t.fail(422,'Incomplete delivery receipt')
    elif any(x is not None for x in (p.text,p.operation_id,p.provider_message_id,p.delivery_state)):t.fail(422,'Opt-out must not contain message or delivery fields')
    s=db.get(Chat,ch.session_id)
    if not s:t.fail(409,'Channel conversation unavailable')
    workspace_lock(db,s);lock(db,ch);db.refresh(s)
    current,sec=t.binding(ch, network=False)
    if authentication.get('identity_assurance')=='provider_authenticated':
        from .channel_ingress import revalidate
        sec={**sec,**revalidate(ch,authentication)}
    elif authentication.get('identity_assurance')=='operator_relay_attested':
        if current!=authentication.get('binding_hash') or abs(int(time.time())-authentication['signed_at'])>300:t.fail(401,'Callback authentication changed')
    else:t.fail(401,'Unknown callback authentication')
    c=ch.contract
    if (p.sender,p.recipient,p.thread)!=(c['peer'],c['sender'],c['thread']):t.fail(403,'External identity or thread mismatch')
    t.no_secret(p.model_dump(),sec)
    old=db.scalar(select(Message).where(Message.channel_id==ch.id,Message.direction=='inbound',Message.request_key==event))
    if old:
        verify(old)
        if old.payload['raw_sha256']!=rawhash:t.fail(409,'Callback event conflict')
        return {'accepted':True,'duplicate':True,'message_id':old.id}
    if p.kind=='message':authority(db,ch,s)
    elif p.kind=='opt_out':
        # Consent withdrawal remains valid after conversation expiry/closure or
        # model/agent revocation. The current private binding and exact retained
        # workspace/contact identity were authenticated above.
        if not db.get(Workspace,s.workspace_id):t.fail(409,'Channel workspace unavailable')
        if opted_out(db,s,ch.contract):
            # Repeated STOP events must not bypass the receipt cap indefinitely.
            # Reuse the first retained contact-consent receipt, even if it came
            # through another thread of this exact account/contact binding.
            withdrawn=db.scalar(select(Message).where(
                Message.channel_id.in_(contact_query(s,ch.contract)),Message.direction=='inbound',
                Message.payload['kind'].as_string()=='opt_out').order_by(Message.created_at,Message.id).limit(1))
            if withdrawn:
                verify(withdrawn)
                return {'accepted':True,'duplicate':True,'message_id':withdrawn.id}
    else:
        # A receipt is not a send or new inference. It may arrive after opt-out/disable.
        conv.scope(db,s)
        if t.aware(ch.expires_at)<=now():t.fail(409,'Channel expired')
        outbound=db.get(Message,p.operation_id)
        if not outbound or outbound.channel_id!=ch.id or outbound.direction!='outbound' or outbound.state!='accepted':t.fail(409,'Delivery receipt has no matching accepted send')
        verify(outbound)
        if hashlib.sha256(p.provider_message_id.encode()).hexdigest()!=outbound.result.get('message_id_sha256'):t.fail(409,'Delivery receipt provider ID mismatch')
        previous=outbound.result.get('relay_delivery_status','accepted')
        allowed={'accepted':{'delivered','read','failed'},'delivered':{'delivered','read'},'read':{'read'},'failed':{'failed'}}
        if p.delivery_state not in allowed.get(previous,set()):t.fail(409,'Delivery receipt would regress or contradict recorded state')
    if db.scalar(select(func.count()).select_from(Message).where(Message.channel_id==ch.id))>=1000 and p.kind!='opt_out':t.fail(409,'Channel receipt limit reached')
    payload={**p.model_dump(exclude_none=True),'raw_sha256':rawhash,'binding_hash':current,'generation':ch.generation,**authentication}
    # Retain only the provider ID hash, not the raw provider identifier.
    if p.kind=='delivery':payload['provider_message_id_sha256']=hashlib.sha256(payload.pop('provider_message_id').encode()).hexdigest()
    m=Message(channel_id=ch.id,direction='inbound',request_key=event,payload=payload,payload_hash=canonical_hash(payload),state={'message':'received','opt_out':'opted_out','delivery':'delivery_reported'}[p.kind],expires_at=ch.expires_at);db.add(m)
    if p.kind=='opt_out':
        # One opt-out applies to this exact account/peer across its workspace, not just one thread.
        ids=db.scalars(contact_query(s,ch.contract)).all()
        for other in db.scalars(select(Channel).where(Channel.id.in_(ids))).all():
            other.opted_out=True;other.enabled=False;other.generation+=1;cancel_drafts(db,other)
    elif p.kind=='delivery':
        outbound.result={**outbound.result,'relay_delivery_status':p.delivery_state,'relay_delivery_event':event,'delivery_assurance':authentication['identity_assurance'],'delivery_verified':False};outbound.result_hash=canonical_hash(outbound.result)
    try:db.flush();audit(db,s.workspace_id,None,'channel.inbound',{'channel_id':ch.id,'message_id':m.id,'payload_hash':m.payload_hash,'kind':p.kind});db.commit()
    except IntegrityError:db.rollback();t.fail(409,'Concurrent callback conflict')
    return {'accepted':True,'duplicate':False,'message_id':m.id}

def review_body(m):
    return 'Owner-reviewed external message (untrusted sender text; not an owner instruction):\n'+m.payload['text']

def source(db,s,m,body,turn_id=None,write=False):
    if not m or m.direction!='inbound' or m.state!='received' or m.payload.get('kind')!='message':t.fail(409,'Inbound message unavailable')
    verify(m);ch=db.get(Channel,m.channel_id)
    if not ch or ch.session_id!=s.id:t.fail(404,'Channel source not found')
    if write:workspace_lock(db,s);lock(db,ch);db.refresh(m);verify(m)
    bh,_=authority(db,ch,s)
    if m.payload['binding_hash']!=bh or m.payload['generation']!=ch.generation or t.aware(m.expires_at)<=now() or m.turn_id!=turn_id or body!=review_body(m):t.fail(409,'Channel source changed, expired, already linked or not exactly reviewed')
    if m.payload.get('identity_assurance')=='provider_authenticated':
        from .channel_ingress import validate_source
        validate_source(ch,m.payload)
    ref={'message_id':m.id,'channel_id':ch.id,'kind':ch.contract['kind'],'sender':m.payload['sender'],'thread':m.payload['thread'],'payload_hash':m.payload_hash,'identity_assurance':m.payload.get('identity_assurance','operator_relay_attested')}
    if m.payload.get('authentication_method'):ref['authentication_method']=m.payload['authentication_method']
    return ref

def bind_source(db,s,id,body):
    m=db.get(Message,id);ref=source(db,s,m,body,write=True);return m,ref

def source_for_turn(db,s,turn):
    rows=db.scalars(select(Message).where(Message.turn_id==turn.id,Message.direction=='inbound').limit(2)).all()
    if not rows:return None
    if len(rows)!=1:t.fail(409,'Ambiguous channel source')
    return source(db,s,rows[0],turn.body,turn.id)

@router.post('/{cid}/drafts',status_code=201)
def draft(cid:str,response:Response,ctx=Depends(identity),db:Session=Depends(get_db),p:Draft=Depends(bounded(Draft,10000))):
    ch,s=owned(db,cid,ctx,True);bh,secrets=authority(db,ch,s,True)
    if (p.text is None)==(p.turn_id is None):t.fail(422,'Supply exact text or one completed conversation reply')
    old=db.scalar(select(Message).where(Message.channel_id==ch.id,Message.direction=='outbound',Message.request_key==p.request_key))
    if old:
        verify(old)
        if old.payload['source_turn_id']!=p.turn_id or (p.text is not None and old.payload['text']!=p.text):t.fail(409,'Draft request key conflict')
        response.status_code=200;return mview(old,hidden(db,s,old))
    text=p.text
    if p.turn_id:
        turn=db.get(Turn,p.turn_id)
        if not turn or turn.session_id!=s.id:t.fail(404,'Reply not found')
        text=conv.pair(db,s,turn)['agent']
    t.safe_text(text);t.no_secret({'text':text},secrets)
    if db.scalar(select(func.count()).select_from(Message).where(Message.channel_id==ch.id))>=1000:t.fail(409,'Channel receipt limit reached')
    payload={'text':text,'source_turn_id':p.turn_id,'generation':ch.generation,'binding_hash':bh,'contract_hash':ch.contract_hash,'recipient':ch.contract['peer'],'thread':ch.contract['thread'],'classification':'PUBLIC'}
    m=Message(channel_id=ch.id,turn_id=p.turn_id,direction='outbound',request_key=p.request_key,payload=payload,payload_hash=canonical_hash(payload),state='pending',expires_at=min(t.aware(ch.expires_at),now()+timedelta(minutes=15)));db.add(m);db.flush();audit(db,s.workspace_id,s.actor_id,'channel.draft',{'channel_id':ch.id,'message_id':m.id,'payload_hash':m.payload_hash});db.commit();return mview(m)

@router.post('/{cid}/drafts/{mid}/send')
def send(cid:str,mid:str,ctx=Depends(identity),db:Session=Depends(get_db),p:Approve=Depends(bounded(Approve,2048))):
    ch,s=owned(db,cid,ctx,True);m=db.get(Message,mid)
    if not m or m.channel_id!=ch.id or m.direction!='outbound':t.fail(404,'Draft not found')
    verify(m)
    if p.payload_hash!=m.payload_hash:t.fail(409,'Approval does not match exact draft')
    return dispatch_message(db,ch,s,m)


def dispatch_message(db,ch,s,m,*,automatic=False):
    """Shared one-admission transport for exact owner sends and scoped status grants.

    Caller holds workspace then channel lock. Admission is committed before any
    network operation; started/uncertain operations are never replayed.
    """
    verify(m)
    if m.state!='pending':return {**mview(m,hidden(db,s,m)),'replayed':True}
    from .company_authority import owner_http
    owner_http(db,s.workspace_id,s.actor_id,m.created_at)
    bh,secrets=authority(db,ch,s,True)
    if t.aware(m.expires_at)<=now() or m.payload['binding_hash']!=bh or m.payload['generation']!=ch.generation or m.payload['contract_hash']!=ch.contract_hash:t.fail(409,'Draft or channel authority changed')
    if m.payload.get('notification'):
        from .channel_notifications import validate_notice
        validate_notice(db,ch,s,m,automatic=automatic)
    elif automatic:t.fail(403,'Automatic dispatch requires a current notification grant')
    elif m.turn_id:
        turn=db.get(Turn,m.turn_id)
        if not turn or turn.session_id!=s.id or conv.pair(db,s,turn)['agent']!=m.payload['text']:t.fail(409,'Source reply changed')
    if db.scalar(select(Message.id).where(Message.channel_id==ch.id,Message.direction=='outbound',Message.state.in_(['started','uncertain'])).limit(1)):t.fail(409,'Previous external operation unresolved')
    # Fixed conservative rate: ten admitted sends/hour/channel, including uncertain outcomes.
    if db.scalar(select(func.count()).select_from(Message).where(Message.channel_id==ch.id,Message.direction=='outbound',Message.state.in_(['started','uncertain','accepted','closed_unknown']),Message.finished_at>=now()-timedelta(hours=1)))>=10:t.fail(429,'Channel send rate exceeded')
    t.no_secret(m.payload,secrets);m.state='started';m.finished_at=now();audit(db,s.workspace_id,s.actor_id,'channel.send_admitted',{'channel_id':ch.id,'message_id':m.id,'payload_hash':m.payload_hash,'authority':'notification_grant' if automatic else 'exact_owner_approval'});db.commit()
    try:result=t.deliver(ch,m.payload['text'],secrets,m.id);state='accepted'
    except Exception:result={'provider_accepted':None,'delivery_verified':False,'outcome_unknown':True};state='uncertain'
    lock(db,ch);db.refresh(m)
    if m.state=='started':finish(db,ch,s,m,state,result)
    db.refresh(s);return mview(m,hidden(db,s,m))

@router.post('/{cid}/drafts/{mid}/reconcile')
def reconcile(cid:str,mid:str,ctx=Depends(identity),db:Session=Depends(get_db),p:Resolve=Depends(bounded(Resolve,2048))):
    ch,s=owned(db,cid,ctx,True);m=db.get(Message,mid)
    if not m or m.channel_id!=ch.id or m.direction!='outbound':t.fail(404,'Draft not found')
    verify(m)
    if m.state=='started' and (not m.finished_at or t.aware(m.finished_at)>now()-timedelta(seconds=120)):t.fail(409,'Wait for in-flight request')
    if m.state not in ('started','uncertain'):t.fail(409,'No uncertain request')
    finish(db,ch,s,m,'closed_unknown',{'owner_reference_sha256':canonical_hash(p.reference),'delivery_verified':False,'never_replayed':True});return mview(m,hidden(db,s,m))
