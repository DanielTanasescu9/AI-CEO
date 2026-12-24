"""Milestone 56 owner-only governance API with strict bounded JSON transports."""
from datetime import datetime
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError, OperationalError, DataError
from .security import authenticated, company_context, get_db, _scope_headers
from .company_api import bounded
from . import governance as gov

router = APIRouter(prefix='/api/companies/{workspace_id}/governance',tags=['advanced-governance'])

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)

class Policy(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    action:Literal['run.admit','finance.approve','finance.post','company.member.change']
    resource_id:str=Field(min_length=1,max_length=36)
    reviewer_chain:list[str]=Field(min_length=1,max_length=3)
    separate_initiator:bool=True
    request_ttl_seconds:int=Field(default=1800,ge=60,le=86400)
    expires_at:datetime

    @field_validator('expires_at',mode='before')
    @classmethod
    def parse_expiry(cls,v):
        if not isinstance(v,str) or len(v)>40:
            raise ValueError('UTC offset expiry required')
        d=datetime.fromisoformat(v)
        if d.tzinfo is None or d.utcoffset() is None:
            raise ValueError('UTC offset expiry required')
        return d

    @field_validator('resource_id')
    @classmethod
    def exact_scope(cls,v):
        if v!='*':gov.uuid(v)
        return v

    @field_validator('reviewer_chain')
    @classmethod
    def exact_reviewers(cls,ids):
        for uid in ids:gov.uuid(uid)
        if len(set(ids))!=len(ids):raise ValueError('Reviewers must be distinct')
        return ids

class NewRequest(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    action:Literal['run.admit','finance.approve','finance.post','company.member.change','policy.revoke']
    resource_id:str
    effect_digest:str=Field(pattern=r'^[a-f0-9]{64}$')

class EffectPreview(Strict):
    action:Literal['run.admit','finance.approve','finance.post','company.member.change']
    resource_id:str
    effect_payload:dict=Field(max_length=16)

class Decision(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)
    decision:Literal['approve','reject']

class Revoke(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)

class RevokePolicy(Strict):
    governance_request_id:str


def canonical(id):
    try:
        if str(UUID(id))!=id:raise ValueError()
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(404,'Canonical identifier required') from None


def scope(wid,request,db,ctx):
    canonical(wid)
    if ctx['session'].selected_workspace_id!=wid:
        raise HTTPException(409,'Selected company changed')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,wid,require_owner=True)


def committed(db,fn):
    try:
        result=fn();db.commit();return result
    except HTTPException:
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Concurrent governance change; refresh') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return gov.view(db,workspace_id,ctx['user'].id)


@router.get('/audit/export')
def export(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return gov.export(db,workspace_id,ctx['user'].id)


@router.post('/effects/preview')
def preview(workspace_id:str,request:Request,p:EffectPreview=Depends(bounded(EffectPreview)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(p.resource_id)
    from .governance import effect_payload
    return {'action':p.action,'resource_id':p.resource_id,'effect_digest':effect_payload(p.action,p.resource_id,p.effect_payload)}


@router.post('/policies',status_code=201)
def create_policy(workspace_id:str,request:Request,p:Policy=Depends(bounded(Policy)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return committed(db,lambda:gov.create_policy(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/policies/{policy_id}/revoke')
def revoke_policy(workspace_id:str,policy_id:str,request:Request,p:RevokePolicy=Depends(bounded(RevokePolicy)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(policy_id);canonical(p.governance_request_id)
    return committed(db,lambda:gov.revoke_policy(db,workspace_id,ctx['user'].id,policy_id,p.governance_request_id))


@router.post('/requests',status_code=201)
def create_request(workspace_id:str,request:Request,p:NewRequest=Depends(bounded(NewRequest)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(p.resource_id)
    return committed(db,lambda:gov.create_request(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/requests/{request_id}/decision')
def decision(workspace_id:str,request_id:str,request:Request,p:Decision=Depends(bounded(Decision)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(request_id)
    return committed(db,lambda:gov.decide(db,workspace_id,ctx['user'].id,request_id,p.revision,p.decision))


@router.post('/requests/{request_id}/revoke')
def revoke_request(workspace_id:str,request_id:str,request:Request,p:Revoke=Depends(bounded(Revoke)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(request_id)
    return committed(db,lambda:gov.revoke_request(db,workspace_id,ctx['user'].id,request_id,p.revision))
