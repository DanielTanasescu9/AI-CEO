"""Milestone 57: explicit company owner/CSRF-scoped verification endpoints."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.exc import IntegrityError, OperationalError, DataError
from .security import authenticated, company_context, get_db, _scope_headers
from .company_api import bounded
from . import independent_verification as svc

router=APIRouter(prefix='/api/companies/{workspace_id}/verification', tags=['independent-verification'])

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)

class Criterion(Strict):
    kind:Literal['run_completed','output_min_chars','output_contains','output_sha256','no_error']
    expected:bool|int|str

    @model_validator(mode='after')
    def valid(self):
        # Single-item validation is enforced by full-list validation below.
        if self.kind in ('run_completed','no_error') and self.expected is not True:
            raise ValueError('Lifecycle expectation must be true')
        if self.kind=='output_min_chars' and (type(self.expected) is not int or not 1<=self.expected<=100000):
            raise ValueError('Required minimum output length must be 1..100000')
        if self.kind=='output_contains' and (type(self.expected) is not str or not 3<=len(self.expected)<=160 or self.expected.strip()!=self.expected):
            raise ValueError('Required literal output must be 3..160 characters')
        if self.kind=='output_sha256' and (type(self.expected) is not str or len(self.expected)!=64 or any(c not in '0123456789abcdef' for c in self.expected)):
            raise ValueError('Expected SHA-256 must be lowercase hex')
        return self

class NewCase(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    source_id:str
    criteria:list[Criterion]=Field(min_length=2,max_length=8)
    @model_validator(mode='after')
    def valid(self):
        svc.validate_criteria([x.model_dump() for x in self.criteria]);return self

class Check(Strict):
    revision:int=Field(ge=0,le=1_000_000)

class Review(Strict):
    revision:int=Field(ge=1,le=1_000_000)
    decision:Literal['approve','reject']
    reason:str=Field(min_length=15,max_length=1200)

class Rework(Strict):
    revision:int=Field(ge=1,le=1_000_000)
    reason:str=Field(min_length=15,max_length=1200)


def canonical(rid):
    try:
        if str(UUID(rid))!=rid:raise ValueError()
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(404,'Canonical identifier required') from None


def scope(wid,request,db,ctx):
    canonical(wid)
    if ctx['session'].selected_workspace_id != wid:
        raise HTTPException(409,'Selected company changed')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,wid,require_owner=True)


def commit(db,fun):
    try:
        result=fun();db.commit();return result
    except HTTPException:
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Concurrent verification operation; refresh') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return svc.dashboard(db,workspace_id,ctx['user'].id)


@router.get('/audit/export')
def audit_history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return svc.history(db,workspace_id,ctx['user'].id)


@router.post('/cases',status_code=201)
def create(workspace_id:str,request:Request,p:NewCase=Depends(bounded(NewCase)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(p.source_id)
    return commit(db,lambda:svc.new_case(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.get('/cases/{case_id}')
def detail(workspace_id:str,case_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(case_id)
    return svc.detail(db,workspace_id,ctx['user'].id,case_id)


@router.post('/cases/{case_id}/checks')
def checks(workspace_id:str,case_id:str,request:Request,p:Check=Depends(bounded(Check)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(case_id)
    return commit(db,lambda:svc.execute_checks(db,workspace_id,ctx['user'].id,case_id,p.revision))


@router.post('/cases/{case_id}/decision')
def decision(workspace_id:str,case_id:str,request:Request,p:Review=Depends(bounded(Review)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(case_id)
    return commit(db,lambda:svc.review(db,workspace_id,ctx['user'].id,case_id,p.revision,p.decision,p.reason))


@router.post('/cases/{case_id}/rework')
def rework(workspace_id:str,case_id:str,request:Request,p:Rework=Depends(bounded(Rework)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(case_id)
    return commit(db,lambda:svc.rework(db,workspace_id,ctx['user'].id,case_id,p.revision,p.reason))


@router.get('/runs/{run_id}/gate')
def gate(workspace_id:str,run_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(run_id)
    return svc.gate(db,workspace_id,ctx['user'].id,run_id)
