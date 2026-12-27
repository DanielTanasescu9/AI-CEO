"""Owner controls for corporate memory; all mutations are workspace-scoped."""
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Response, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field
from .security import identity,get_db
from .models import CorporateMemory as Memory, Project, now
from .services import within,audit
from . import memory as mem

router=APIRouter(prefix='/api/memory')

class Review(BaseModel):
    model_config=ConfigDict(extra='forbid')
    digest:str=Field(pattern=r'^[a-f0-9]{64}$')

class Retention(Review):
    retention_days:int=Field(ge=1,le=3650)

@router.get('')
def list_entries(project_id:str,offset:int=Query(0,ge=0,le=100000),limit:int=Query(40,ge=1,le=100),ctx=Depends(identity),db:Session=Depends(get_db)):
    w=ctx['workspace_id'];within(db,Project,project_id,w)
    rows=db.scalars(select(Memory).where(Memory.workspace_id==w,Memory.project_id==project_id).order_by(Memory.created_at.desc(),Memory.id).offset(offset).limit(limit+1)).all()
    return {'entries':[mem.view(m) for m in rows[:limit]],'next_offset':offset+limit if len(rows)>limit else None}

@router.post('',status_code=201)
def create_entry(payload:mem.Entry,response:Response,ctx=Depends(identity),db:Session=Depends(get_db)):
    m,created=mem.owner_create(db,ctx['workspace_id'],ctx['user'].id,payload);db.commit()
    if not created:response.status_code=200
    return mem.view(m)

@router.get('/{id}')
def detail(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    return mem.view(within(db,Memory,id,ctx['workspace_id']))

def lock(db,ctx,id,digest):
    m=within(db,Memory,id,ctx['workspace_id']);mem.serialize_project(db,m.workspace_id,m.project_id);db.refresh(m)
    if m.digest!=digest:mem.deny('Memory digest mismatch')
    return m

@router.post('/{id}/review')
def review(id:str,payload:Review,ctx=Depends(identity),db:Session=Depends(get_db)):
    m=lock(db,ctx,id,payload.digest)
    if m.state not in ('pending','reviewed'):mem.deny('Only eligible proposals may be reviewed')
    mem.live(db,m,proposal=True)
    if m.state=='pending':
        m.state='reviewed';m.reviewed_by=ctx['user'].id;m.reviewed_at=now()
        audit(db,m.workspace_id,ctx['user'].id,'memory.reviewed',{'id':m.id,'digest':m.digest})
    db.commit();return mem.view(m)

@router.post('/{id}/retention')
def retention(id:str,payload:Retention,ctx=Depends(identity),db:Session=Depends(get_db)):
    m=lock(db,ctx,id,payload.digest)
    if m.state not in ('pending','reviewed','quarantined') or mem.utc(m.expires_at)<=now():mem.deny('Inactive memory cannot be revived')
    if payload.retention_days>mem.MAX_DAYS[m.kind]:mem.deny('Retention exceeds memory kind limit',422)
    expiry=mem.utc(m.created_at)+timedelta(days=payload.retention_days)
    # Never extend a frozen grant; a replacement must be explicitly reviewed.
    if expiry>mem.utc(m.expires_at):mem.deny('Retention can only be shortened; create a reviewed replacement to extend')
    m.expires_at=expiry;audit(db,m.workspace_id,ctx['user'].id,'memory.retention',{'id':m.id,'expires_at':expiry.isoformat()});db.commit();return mem.view(m)

@router.post('/{id}/revoke')
def revoke(id:str,payload:Review,ctx=Depends(identity),db:Session=Depends(get_db)):
    m=lock(db,ctx,id,payload.digest)
    if m.state not in ('pending','reviewed','quarantined','revoked'):mem.deny('Memory already inactive')
    m.state='revoked';audit(db,m.workspace_id,ctx['user'].id,'memory.revoked',{'id':m.id});db.commit();return mem.view(m)

@router.delete('/{id}')
def remove(id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    m=within(db,Memory,id,ctx['workspace_id']);m=lock(db,ctx,id,m.digest)
    if m.state!='deleted':
        m.body='';m.topic='[deleted]';m.state='deleted'
        audit(db,m.workspace_id,ctx['user'].id,'memory.deleted',{'id':m.id,'digest':m.digest})
    db.commit();return {'id':m.id,'state':'deleted','historical_copies_possible':True}
