"""Milestone 41 selected-company owner API, revision/hash/CSRF gated."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError, OperationalError, DataError
from .security import authenticated, company_context, get_db, _scope_headers
from .company_api import bounded
from . import executive_engine as eng

router=APIRouter(prefix='/api/companies/{workspace_id}/executive',tags=['executive decision engine'])


def canonical_uuid(x):
    try:
        if str(UUID(x))!=x:raise ValueError
    except (ValueError,TypeError,AttributeError):raise ValueError('Canonical UUID required') from None
    return x


def path_uuid(v):
    try:return canonical_uuid(v)
    except ValueError:raise HTTPException(404,'Executive record not found') from None


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


class Assignment(Strict):
    project_id:str
    agent_id:str
    provider_id:str
    deliverable:str=Field(min_length=12,max_length=500)
    privacy_class:Literal['PUBLIC','CONFIDENTIAL','LOCAL_ONLY']='LOCAL_ONLY'
    max_steps:int=Field(default=2,ge=1,le=5)
    max_output_tokens:int=Field(default=512,ge=128,le=2048)
    max_total_tokens:int=Field(default=30000,ge=512,le=200000)
    max_cost_micro:int=Field(default=100000,ge=1,le=100000000)
    _ids=field_validator('project_id','agent_id','provider_id')(canonical_uuid)


class NewCycle(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    objective_id:str
    assignments:list[Assignment]=Field(min_length=2,max_length=6)
    restrictions:str=Field(min_length=12,max_length=1000)
    finance_budget_ids:list[str]=Field(default_factory=list,max_length=8)
    _objective=field_validator('objective_id')(canonical_uuid)
    @field_validator('finance_budget_ids')
    @classmethod
    def budget_identifiers(cls,value):
        for v in value:canonical_uuid(v)
        return value


class Revision(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)


class Review(Revision):
    source_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    decision:Literal['approve','reject']
    option_id:Literal['sequential','parallel']|None=None
    option_digest:str|None=Field(default=None,pattern=r'^[0-9a-f]{64}$')


class Delegate(Revision):
    project_id:str
    source_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    _project=field_validator('project_id')(canonical_uuid)


class OutputReview(Revision):
    decision:Literal['accept_draft','reject_draft']
    result_digest:str=Field(pattern=r'^[0-9a-f]{64}$')


def scope(workspace_id,request,db,ctx):
    try:canonical_uuid(workspace_id)
    except ValueError:raise HTTPException(404,'Company not found') from None
    if ctx['session'].selected_workspace_id!=workspace_id:
        raise HTTPException(409,'Company selection changed; refresh current company')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,workspace_id,require_owner=True)


def tx(db,fn):
    try:
        out=fn();db.commit();return out
    except (HTTPException,ValueError):
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Executive transaction conflicted or database busy') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return eng.list_cycles(db,workspace_id,ctx['user'].id)


@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return eng.history(db,workspace_id,ctx['user'].id)


@router.post('/cycles',status_code=201)
def create(workspace_id:str,request:Request,p:NewCycle=Depends(bounded(NewCycle)),
           ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return tx(db,lambda:eng.create(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.get('/cycles/{cycle_id}')
def detail(workspace_id:str,cycle_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id)
    return eng.detail(db,workspace_id,ctx['user'].id,cycle_id)


@router.post('/cycles/{cycle_id}/observe')
def observe(workspace_id:str,cycle_id:str,request:Request,p:Revision=Depends(bounded(Revision)),
            ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id)
    return tx(db,lambda:eng.observe(db,workspace_id,ctx['user'].id,cycle_id,p.revision))


@router.post('/cycles/{cycle_id}/review')
def review(workspace_id:str,cycle_id:str,request:Request,p:Review=Depends(bounded(Review)),
           ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id)
    return tx(db,lambda:eng.review(db,workspace_id,ctx['user'].id,cycle_id,p.model_dump()))


@router.post('/cycles/{cycle_id}/delegate',status_code=201)
def delegate(workspace_id:str,cycle_id:str,request:Request,p:Delegate=Depends(bounded(Delegate)),
             ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id)
    return tx(db,lambda:eng.delegate(db,workspace_id,ctx['user'].id,cycle_id,p.model_dump()))


@router.post('/cycles/{cycle_id}/delegations/{delegation_id}/verify')
def verify(workspace_id:str,cycle_id:str,delegation_id:str,request:Request,
           p:Revision=Depends(bounded(Revision)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id);path_uuid(delegation_id)
    return tx(db,lambda:eng.verify(db,workspace_id,ctx['user'].id,cycle_id,delegation_id,p.model_dump()))


@router.post('/cycles/{cycle_id}/delegations/{delegation_id}/review')
def review_output(workspace_id:str,cycle_id:str,delegation_id:str,request:Request,
           p:OutputReview=Depends(bounded(OutputReview)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id);path_uuid(delegation_id)
    return tx(db,lambda:eng.review_output(db,workspace_id,ctx['user'].id,cycle_id,delegation_id,p.model_dump()))


@router.post('/cycles/{cycle_id}/cancel')
def cancel(workspace_id:str,cycle_id:str,request:Request,p:Revision=Depends(bounded(Revision)),
           ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id)
    return tx(db,lambda:eng.cancel(db,workspace_id,ctx['user'].id,cycle_id,p.model_dump()))


@router.post('/cycles/{cycle_id}/replan')
def replan(workspace_id:str,cycle_id:str,request:Request,p:Revision=Depends(bounded(Revision)),
           ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(cycle_id)
    return tx(db,lambda:eng.replan(db,workspace_id,ctx['user'].id,cycle_id,p.model_dump()))
