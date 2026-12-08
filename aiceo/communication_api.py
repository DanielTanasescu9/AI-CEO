"""Owner controls. Inspection does not impersonate an agent or mark its inbox read."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response, Query
from sqlalchemy import select, update, or_
from sqlalchemy.orm import Session
from pydantic import Field
from .security import identity,get_db
from .models import AgentMessage,Project,Agent
from .services import within,audit
from .communication import Envelope,send,view,scoped,validate,receipt,acknowledge,artifact_refs,denied
from .workflows import canonical_hash
from .communication import content,verify_provenance

router=APIRouter(prefix='/api/mailbox')

class OwnerEnvelope(Envelope):
    project_id:str=Field(min_length=1,max_length=36)
    recipient_agent_id:str=Field(min_length=1,max_length=36)
    classification:Literal['PUBLIC','CONFIDENTIAL','LOCAL_ONLY']='LOCAL_ONLY'


def owner_key(ctx):return 'owner:'+ctx['user'].id


def inspect_message(db,m):
    if canonical_hash(content(m))!=m.content_hash:raise HTTPException(409,'Message envelope integrity mismatch')
    verify_provenance(db,m)
    result=view(m)
    try:
        result['artifacts_available']=artifact_refs(db,m.workspace_id,m.project_id,[a['id'] for a in m.artifacts],m.classification)==m.artifacts
    except HTTPException:result['artifacts_available']=False
    if not result['artifacts_available']:result['artifacts']=[]
    return result

@router.get('')
def list_messages(project_id:str,agent_id:str|None=None,thread_id:str|None=None,offset:int=Query(0,ge=0,le=100000),limit:int=Query(30,ge=1,le=50),ctx=Depends(identity),db:Session=Depends(get_db)):
    w=ctx['workspace_id'];within(db,Project,project_id,w)
    q=select(AgentMessage).where(AgentMessage.workspace_id==w,AgentMessage.project_id==project_id)
    if agent_id:
        within(db,Agent,agent_id,w);key='agent:'+agent_id
        q=q.where(or_(AgentMessage.sender_key==key,AgentMessage.recipient_key==key))
    if thread_id:q=q.where(AgentMessage.thread_id==thread_id)
    rows=db.scalars(q.order_by(AgentMessage.created_at.desc(),AgentMessage.id.desc()).offset(offset).limit(limit+1)).all()
    return {'messages':[inspect_message(db,m) for m in rows[:limit]],'next_offset':offset+limit if len(rows)>limit else None}

@router.post('',status_code=201)
def owner_send(payload:OwnerEnvelope,response:Response,ctx=Depends(identity),db:Session=Depends(get_db)):
    w=ctx['workspace_id'];p=payload.project_id;within(db,Project,p,w)
    # Ensure an outer write transaction before an insertion savepoint on SQLite.
    db.execute(update(Project).where(Project.id==p,Project.workspace_id==w).values(name=Project.name))
    m,created=send(db,w,p,owner_key(ctx),'agent:'+payload.recipient_agent_id,payload,payload.classification)
    db.commit()
    if not created:response.status_code=200
    return inspect_message(db,m)

@router.get('/{id}')
def detail(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    return inspect_message(db,within(db,AgentMessage,id,ctx['workspace_id']))

@router.post('/{id}/read')
def owner_read(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    m=within(db,AgentMessage,id,ctx['workspace_id'])
    if m.recipient_key!=owner_key(ctx):denied()
    validate(db,m,'LOCAL_ONLY')
    if receipt(db,m):audit(db,m.workspace_id,ctx['user'].id,'mailbox.read',{'id':m.id,'recipient':owner_key(ctx)})
    db.commit();return inspect_message(db,m)

@router.post('/{id}/ack')
def owner_ack(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    m=within(db,AgentMessage,id,ctx['workspace_id'])
    m=acknowledge(db,m.workspace_id,m.project_id,owner_key(ctx),'LOCAL_ONLY',id)
    db.commit();return inspect_message(db,m)
