"""Milestone 40 corporate finance HTTP boundary; current selected owner + CSRF."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError, OperationalError, DataError
from .security import authenticated, company_context, get_db, _scope_headers
from .company_api import bounded
from . import corporate_finance as fin

router=APIRouter(prefix='/api/companies/{workspace_id}/finance',tags=['corporate financial control'])


def canonical_uuid(x):
    if x is not None:
        try:
            if str(UUID(x))!=x:raise ValueError
        except (ValueError,TypeError,AttributeError):raise ValueError('Canonical UUID required') from None
    return x


def path_uuid(value):
    try:canonical_uuid(value)
    except ValueError:raise HTTPException(404,'Finance record not found') from None
    return value


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


class Center(Strict):
    code:str=Field(min_length=2,max_length=24,pattern=r'^[A-Z][A-Z0-9_-]+$')
    name:str=Field(min_length=2,max_length=120)
    currency:str=Field(min_length=3,max_length=3,pattern=r'^[A-Z]{3}$')
    owner_member_id:str
    _owner=field_validator('owner_member_id')(canonical_uuid)


class CenterEdit(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)
    name:str=Field(min_length=2,max_length=120)
    owner_member_id:str
    state:Literal['active','archived']
    _owner=field_validator('owner_member_id')(canonical_uuid)


class Category(Strict):
    code:str=Field(min_length=2,max_length=24,pattern=r'^[A-Z][A-Z0-9_-]+$')
    name:str=Field(min_length=2,max_length=120)
    kind:Literal['expense','revenue']


class CategoryEdit(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)
    name:str=Field(min_length=2,max_length=120)
    state:Literal['active','archived']


class Budget(Strict):
    cost_center_id:str
    period:str=Field(min_length=7,max_length=7)
    limit_minor:int=Field(ge=0,le=1_000_000_000_000)
    revision:int|None=Field(default=None,ge=0,le=2_000_000_000)
    _center=field_validator('cost_center_id')(canonical_uuid)


class Entry(Strict):
    cost_center_id:str
    category_id:str
    project_id:str|None=None
    kind:Literal['expense','revenue']
    amount_minor:int=Field(ge=1,le=1_000_000_000_000)
    incurred_on:str=Field(min_length=10,max_length=10)
    description:str=Field(min_length=2,max_length=500)
    source_artifact_id:str
    external_ref:str=Field(min_length=1,max_length=120)
    _identifiers=field_validator('cost_center_id','category_id','project_id','source_artifact_id')(canonical_uuid)


class Review(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)
    decision:Literal['approve','reject']
    governance_request_id:str|None=None


class Revision(Strict):revision:int=Field(ge=0,le=2_000_000_000)


class Post(Revision):
    source_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    governance_request_id:str|None=None


class Preview(Strict):
    source_artifact_id:str
    _identifier=field_validator('source_artifact_id')(canonical_uuid)


class Import(Preview):
    preview_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    batch_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')


def scope(workspace_id,request,db,ctx):
    try:canonical_uuid(workspace_id)
    except ValueError:raise HTTPException(404,'Selected company not found') from None
    if ctx['session'].selected_workspace_id!=workspace_id:
        raise HTTPException(409,'Company selection changed; refresh current company')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,workspace_id,require_owner=True)


def run(db,action):
    try:
        result=action();db.commit();return result
    except HTTPException:
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Finance transaction conflicted or was busy; refresh current company') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return fin.dashboard(db,workspace_id,ctx['user'].id)



@router.get('/entries')
def entries(workspace_id:str,request:Request,
            offset:int=Query(default=0,ge=0,le=5000),
            limit:int=Query(default=100,ge=1,le=250),
            ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return fin.paged_entries(db,workspace_id,ctx['user'].id,offset,limit)

@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return fin.history(db,workspace_id,ctx['user'].id)


@router.post('/centers',status_code=201)
def center(workspace_id:str,request:Request,p:Center=Depends(bounded(Center)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:fin.create_center(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/centers/{center_id}/review')
def center_edit(workspace_id:str,center_id:str,request:Request,p:CenterEdit=Depends(bounded(CenterEdit)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(center_id)
    return run(db,lambda:fin.edit_center(db,workspace_id,ctx['user'].id,center_id,p.model_dump()))


@router.post('/categories',status_code=201)
def category(workspace_id:str,request:Request,p:Category=Depends(bounded(Category)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:fin.create_category(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/categories/{category_id}/review')
def category_edit(workspace_id:str,category_id:str,request:Request,p:CategoryEdit=Depends(bounded(CategoryEdit)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(category_id)
    return run(db,lambda:fin.edit_category(db,workspace_id,ctx['user'].id,category_id,p.model_dump()))


@router.post('/budgets',status_code=201)
def budget(workspace_id:str,request:Request,p:Budget=Depends(bounded(Budget)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:fin.upsert_budget(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/entries',status_code=201)
def entry(workspace_id:str,request:Request,p:Entry=Depends(bounded(Entry)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:fin.create_entry(db,workspace_id,ctx['user'].id,p.model_dump(),request.app.state.artifact_store))


@router.post('/entries/{entry_id}/submit')
def submit(workspace_id:str,entry_id:str,request:Request,p:Revision=Depends(bounded(Revision)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(entry_id)
    return run(db,lambda:fin.transition(db,workspace_id,ctx['user'].id,entry_id,p.revision,'submit',request.app.state.artifact_store))


@router.post('/entries/{entry_id}/review')
def review(workspace_id:str,entry_id:str,request:Request,p:Review=Depends(bounded(Review)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(entry_id)
    return run(db,lambda:fin.transition(db,workspace_id,ctx['user'].id,entry_id,p.revision,p.decision,request.app.state.artifact_store,governance_request_id=p.governance_request_id))


@router.post('/entries/{entry_id}/post')
def post(workspace_id:str,entry_id:str,request:Request,p:Post=Depends(bounded(Post)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(entry_id)
    return run(db,lambda:fin.transition(db,workspace_id,ctx['user'].id,entry_id,p.revision,'post',request.app.state.artifact_store,p.source_sha256,governance_request_id=p.governance_request_id))


@router.post('/imports/preview')
def preview(workspace_id:str,request:Request,p:Preview=Depends(bounded(Preview)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return fin.preview_import(db,workspace_id,ctx['user'].id,p.source_artifact_id,request.app.state.artifact_store)


@router.post('/imports/commit',status_code=201)
def commit_import(workspace_id:str,request:Request,p:Import=Depends(bounded(Import)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:fin.commit_import(db,workspace_id,ctx['user'].id,p.model_dump(),request.app.state.artifact_store))
