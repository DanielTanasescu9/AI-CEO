"""Milestone 45 owner-scoped HTTP boundary; no financial movement endpoints."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy.exc import IntegrityError,OperationalError,DataError
from .security import authenticated,company_context,get_db,_scope_headers
from .company_api import bounded
from . import financial_intelligence as fi

router=APIRouter(prefix='/api/companies/{workspace_id}/financial-intelligence',tags=['financial intelligence'])


def canonical_uuid(x):
    if x is not None:
        try:
            if str(UUID(x))!=x:raise ValueError
        except (ValueError,TypeError,AttributeError):raise ValueError('Canonical UUID required') from None
    return x


def path_uuid(x):
    try:canonical_uuid(x)
    except ValueError:raise HTTPException(404,'Financial intelligence record not found') from None
    return x


class Strict(BaseModel):model_config=ConfigDict(extra='forbid',strict=True)


class Analysis(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    title:str=Field(min_length=4,max_length=150)
    currency:str=Field(pattern=r'^[A-Z]{3}$')
    start_period:str=Field(pattern=r'^\d{4}-\d{2}$')
    end_period:str=Field(pattern=r'^\d{4}-\d{2}$')


class ReviewAnalysis(Strict):
    revision:int=Field(ge=0,le=1_000_000)
    snapshot_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    decision:Literal['approve','reject']


class Scenario(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    analysis_revision:int=Field(ge=0,le=1_000_000)
    basis_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    horizon_months:int=Field(ge=1,le=6)
    additional_revenue_minor:int=Field(ge=0,le=1_000_000_000_000)
    additional_expense_minor:int=Field(ge=0,le=1_000_000_000_000)


class ReviewScenario(Strict):
    revision:int=Field(ge=0,le=1_000_000)
    forecast_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    selected_option:Literal['unchanged_baseline','owner_assumptions']|None=None
    decision:Literal['approve','reject']


class Proposal(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    scenario_revision:int=Field(ge=0,le=1_000_000)
    budget_id:str
    budget_revision:int=Field(ge=0,le=1_000_000)
    proposed_minor:int=Field(gt=0,le=1_000_000_000_000)
    reason:str=Field(min_length=12,max_length=700)
    _id=field_validator('budget_id')(canonical_uuid)


class ReviewProposal(Strict):
    revision:int=Field(ge=0,le=1_000_000)
    proposal_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    decision:Literal['approve','reject']


def scope(workspace_id,request,db,ctx):
    try:canonical_uuid(workspace_id)
    except ValueError:raise HTTPException(404,'Selected company not found') from None
    if ctx['session'].selected_workspace_id!=workspace_id:
        raise HTTPException(409,'Company selection changed; refresh current company')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,workspace_id,require_owner=True)


def run(db,action):
    try:
        out=action();db.commit();return out
    except HTTPException:
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Financial intelligence database conflict; refresh and review again') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return fi.dashboard(db,workspace_id,ctx['user'].id)


@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return fi.history(db,workspace_id,ctx['user'].id)


@router.get('/analyses/{analysis_id}')
def detail(workspace_id:str,analysis_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(analysis_id)
    return fi.detail(db,workspace_id,ctx['user'].id,analysis_id,request.app.state.artifact_store)


@router.post('/analyses',status_code=201)
def create_analysis(workspace_id:str,request:Request,p:Analysis=Depends(bounded(Analysis)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:fi.create_analysis(db,workspace_id,ctx['user'].id,p.model_dump(),request.app.state.artifact_store))


@router.post('/analyses/{analysis_id}/review')
def review_analysis(workspace_id:str,analysis_id:str,request:Request,p:ReviewAnalysis=Depends(bounded(ReviewAnalysis)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(analysis_id)
    return run(db,lambda:fi.review_analysis(db,workspace_id,ctx['user'].id,analysis_id,p.model_dump(),request.app.state.artifact_store))


@router.post('/analyses/{analysis_id}/scenarios',status_code=201)
def create_scenario(workspace_id:str,analysis_id:str,request:Request,p:Scenario=Depends(bounded(Scenario)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(analysis_id)
    return run(db,lambda:fi.create_scenario(db,workspace_id,ctx['user'].id,analysis_id,p.model_dump(),request.app.state.artifact_store))


@router.post('/scenarios/{scenario_id}/review')
def review_scenario(workspace_id:str,scenario_id:str,request:Request,p:ReviewScenario=Depends(bounded(ReviewScenario)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(scenario_id)
    return run(db,lambda:fi.review_scenario(db,workspace_id,ctx['user'].id,scenario_id,p.model_dump(),request.app.state.artifact_store))


@router.post('/scenarios/{scenario_id}/proposals',status_code=201)
def create_proposal(workspace_id:str,scenario_id:str,request:Request,p:Proposal=Depends(bounded(Proposal)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(scenario_id)
    return run(db,lambda:fi.create_proposal(db,workspace_id,ctx['user'].id,scenario_id,p.model_dump(),request.app.state.artifact_store))


@router.post('/proposals/{proposal_id}/review')
def review_proposal(workspace_id:str,proposal_id:str,request:Request,p:ReviewProposal=Depends(bounded(ReviewProposal)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(proposal_id)
    return run(db,lambda:fi.review_proposal(db,workspace_id,ctx['user'].id,proposal_id,p.model_dump(),request.app.state.artifact_store))
