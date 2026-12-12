"""Owner text conversations. No action authorization is inferred from dialogue."""
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from .security import identity,get_db
from .models import ConversationSession as Chat,ConversationTurn as Turn,Run,Project,Agent,Provider,Reservation,now
from .services import within,create_run,audit
from .gateway import PreflightError
from .workflows import canonical_hash
from . import conversation as c

router=APIRouter(prefix='/api/conversations')
class NewChat(BaseModel):
    model_config=ConfigDict(extra='forbid')
    project_id:str;agent_id:str;provider_id:str
    title:str=Field(min_length=1,max_length=120)
    privacy_class:Literal['LOCAL_ONLY','PUBLIC','CONFIDENTIAL']='LOCAL_ONLY'
    context_bytes:int=Field(default=8000,ge=512,le=16000)
    retention_days:int=Field(default=30,ge=1,le=365)
class NewTurn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    request_key:str=Field(min_length=8,max_length=100,pattern=r'^[A-Za-z0-9._:-]+$')
    body:str=Field(min_length=1,max_length=4000)
    reply_to_id:str|None=Field(default=None,max_length=36)
    linked_run_id:str|None=Field(default=None,max_length=36)
    mailbox_message_id:str|None=Field(default=None,max_length=36)
    max_output_tokens:int=Field(default=512,ge=128,le=2048)
    max_cost_micro:int=Field(default=100000,ge=0,le=100000000)
    max_total_tokens:int=Field(default=25000,ge=512,le=100000)
    confirm_external:bool=False
    use_project_memory:bool=False
    voice_source_id:str|None=Field(default=None,max_length=36)
    channel_source_id:str|None=Field(default=None,max_length=36)

@router.get('')
def sessions(offset:int=Query(0,ge=0),limit:int=Query(30,ge=1,le=100),ctx=Depends(identity),db:Session=Depends(get_db)):
    rows=db.scalars(select(Chat).where(Chat.workspace_id==ctx['workspace_id'],Chat.actor_id==ctx['user'].id).order_by(Chat.created_at.desc(),Chat.id).offset(offset).limit(limit+1)).all()
    return {'sessions':[c.session_view(s) for s in rows[:limit]],'next_offset':offset+limit if len(rows)>limit else None}

@router.post('',status_code=201)
def create(p:NewChat,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=ctx['workspace_id'];actor=ctx['user'].id
    for cls,id in [(Project,p.project_id),(Agent,p.agent_id),(Provider,p.provider_id)]:within(db,cls,id,w)
    s=Chat(workspace_id=w,actor_id=actor,**p.model_dump(exclude={'retention_days'}),expires_at=now()+timedelta(days=p.retention_days))
    c.scope(db,s);db.add(s);db.flush();audit(db,w,actor,'conversation.created',{'session_id':s.id});db.commit();return c.session_view(s)

@router.get('/{id}')
def detail(id:str,after:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),ctx=Depends(identity),db:Session=Depends(get_db)):
    s=c.lookup(db,id,ctx);rows=db.scalars(select(Turn).where(Turn.session_id==id,Turn.sequence>after).order_by(Turn.sequence).limit(limit+1)).all()
    return {**c.session_view(s),'turns':[c.view(db,s,t) for t in rows[:limit]],'next_after':rows[limit-1].sequence if len(rows)>limit else None}

@router.post('/{id}/turns',status_code=201)
def append(id:str,p:NewTurn,response:Response,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=c.lookup(db,id,ctx,True);_,_,provider=c.require_active(db,s)
    fingerprint=canonical_hash(p.model_dump(mode='json',exclude={key for key in ('voice_source_id','channel_source_id') if getattr(p,key) is None}))
    old=db.scalar(select(Turn).where(Turn.session_id==s.id,Turn.request_key==p.request_key))
    if old:
        if old.request_hash!=fingerprint:c.fail('Request key already used with different content')
        response.status_code=200;return c.view(db,s,old)
    if provider.category!='local' and not p.confirm_external:c.fail('Confirm external transfer of selected conversation and project context',403)
    try:body_bytes=len(p.body.encode('utf-8'))
    except UnicodeError:c.fail('Invalid message encoding',422)
    if not p.body.strip() or body_bytes>8000:c.fail('Message empty or exceeds byte limit',422)
    if s.sequence>=200:c.fail('Conversation turn limit reached; create a new session')
    last=db.scalar(select(Turn).where(Turn.session_id==s.id).order_by(Turn.sequence.desc()).limit(1))
    if last:
        previous=c.linked(db,s,last)
        reservation=db.scalar(select(Reservation).where(Reservation.run_id==previous.id))
        if previous.status in ('queued','running') or (previous.status=='uncertain' and (not reservation or reservation.status=='uncertain')):c.fail('Prior turn is active or uncertain; inspect it before continuing')
    if p.linked_run_id:
        link=within(db,Run,p.linked_run_id,s.workspace_id)
        if (link.project_id,link.agent_id)!=(s.project_id,s.agent_id):c.fail('Linked task must match conversation project and agent',403)
    from .voice_api import bind_transcript,seal
    voice_receipt=bind_transcript(db,s,p.voice_source_id,p.body) if p.voice_source_id else None
    if p.voice_source_id and p.channel_source_id:c.fail('Choose one reviewed input source',422)
    from .channel_api import bind_source
    channel_message,channel_ref=bind_source(db,s,p.channel_source_id,p.body) if p.channel_source_id else (None,None)
    refs=c.choose_context(db,s,p.reply_to_id);sequence=s.sequence+1
    mailbox_ref=c.select_mailbox(db,s,p.mailbox_message_id)
    messages=c.messages(db,s,p.body,refs,sequence,p.reply_to_id,mailbox_ref,channel_ref)
    try:
        r=create_run(db,s.workspace_id,s.actor_id,s.project_id,s.agent_id,s.provider_id,'Conversation turn '+str(sequence),'research',p.max_output_tokens,s.privacy_class,['chat'],p.use_project_memory,execution_messages=messages.copy(),max_cost_micro=p.max_cost_micro,max_total_tokens=p.max_total_tokens,memory_query=p.body)
        t=Turn(session_id=s.id,run_id=r.id,linked_run_id=p.linked_run_id,reply_to_id=p.reply_to_id,sequence=sequence,request_key=p.request_key,request_hash=fingerprint,body=p.body,body_hash=c.body_digest(p.body),context_refs=refs,mailbox_ref=mailbox_ref,prompt_hash=canonical_hash(messages));db.add(t);s.sequence=sequence;db.flush()
        if channel_message:channel_message.turn_id=t.id
        if voice_receipt:
            voice_receipt.turn_id=t.id;seal(voice_receipt)
        audit(db,s.workspace_id,s.actor_id,'conversation.turn_admitted',{'session_id':s.id,'turn_id':t.id,'sequence':sequence},r.id);db.commit();return c.view(db,s,t)
    except PreflightError as exc:db.rollback();raise HTTPException(409,str(exc)) from exc

def get_turn(db,s,id):
    t=db.get(Turn,id)
    if not t or t.session_id!=s.id:c.fail('Conversation turn not found',404)
    return t
@router.post('/{id}/turns/{turn_id}/stop')
def stop(id:str,turn_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=c.lookup(db,id,ctx,True);t=get_turn(db,s,turn_id);c.stop(db,s,t);audit(db,s.workspace_id,s.actor_id,'conversation.turn_stopped',{'turn_id':t.id},t.run_id);db.commit();return c.view(db,s,t)
@router.post('/{id}/turns/{turn_id}/redact')
def redact(id:str,turn_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=c.lookup(db,id,ctx,True);t=get_turn(db,s,turn_id);c.stop(db,s,t,True)
    # Exclude all known context descendants, including completed replies, from future context.
    revoked={t.id}
    for child in db.scalars(select(Turn).where(Turn.session_id==s.id,Turn.sequence>t.sequence).order_by(Turn.sequence)).all():
        if any(ref['id'] in revoked for ref in child.context_refs):
            revoked.add(child.id)
            if child.state=='active':
                c.stop(db,s,child);child.state='context_revoked'
    audit(db,s.workspace_id,s.actor_id,'conversation.turn_redacted',{'turn_id':t.id},t.run_id);db.commit();return c.view(db,s,t)
@router.post('/{id}/close')
def close(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=c.lookup(db,id,ctx,True)
    if s.state!='deleted':
        for t in db.scalars(select(Turn).where(Turn.session_id==s.id,Turn.state=='active')).all():
            if c.linked(db,s,t).status in ('queued','running'):c.stop(db,s,t)
        s.state='closed'
    audit(db,s.workspace_id,s.actor_id,'conversation.closed',{'session_id':s.id});db.commit();return c.session_view(s)
@router.delete('/{id}')
def remove(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    s=c.lookup(db,id,ctx,True)
    for t in db.scalars(select(Turn).where(Turn.session_id==s.id)).all():c.stop(db,s,t,True)
    s.title='[deleted]';s.state='deleted';audit(db,s.workspace_id,s.actor_id,'conversation.deleted',{'session_id':s.id});db.commit();return c.session_view(s)
