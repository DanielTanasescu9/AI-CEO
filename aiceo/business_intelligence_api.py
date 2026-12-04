"""Milestone 46 restricted Business Intelligence HTTP API; no arbitrary SQL or code."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy.exc import IntegrityError,OperationalError,DataError
from .security import authenticated,company_context,get_db,_scope_headers
from .company_api import bounded
from . import business_intelligence as bi

router=APIRouter(prefix='/api/companies/{workspace_id}/business-intelligence',tags=['business intelligence'])


def canonical(x):
    if x is None:return x
    try:
        if str(UUID(x))!=x:raise ValueError
    except (ValueError,TypeError,AttributeError):raise ValueError('Canonical UUID required') from None
    return x


class Strict(BaseModel):model_config=ConfigDict(extra='forbid',strict=True)


class Dataset(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    title:str=Field(min_length=3,max_length=150)
    source:Literal['finance_monthly','market_monthly','model_cost_monthly']
    currency:str|None=None
    monitor_id:str|None=None
    _monitor=field_validator('monitor_id')(canonical)


class KPI(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    dataset_id:str
    name:str=Field(min_length=3,max_length=150)
    field:str=Field(min_length=3,max_length=40)
    aggregation:Literal['sum','last']
    description:str=Field(default='',max_length=800)
    _dataset=field_validator('dataset_id')(canonical)


class Pipeline(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    title:str=Field(min_length=3,max_length=150)
    start_period:str=Field(pattern=r'^\d{4}-\d{2}$')
    end_period:str=Field(pattern=r'^\d{4}-\d{2}$')
    kpi_ids:list[str]=Field(min_length=1,max_length=8)
    _kpis=field_validator('kpi_ids')(lambda x:[canonical(v) for v in x])


class Review(Strict):
    revision:int=Field(ge=0,le=1_000_000)
    result_digest:str=Field(pattern=r'^[a-f0-9]{64}$')
    decision:Literal['approve','reject']
    acknowledge_unknowns:bool=False


class Recheck(Strict):
    revision:int=Field(ge=0,le=1_000_000)
    result_digest:str=Field(pattern=r'^[a-f0-9]{64}$')


def scope(workspace_id,request,db,ctx):
    try:canonical(workspace_id)
    except ValueError:raise HTTPException(404,'Selected company not found') from None
    if ctx['session'].selected_workspace_id!=workspace_id:
        raise HTTPException(409,'Company selection changed; refresh current company')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,workspace_id,require_owner=True)


def ident(x):
    try:canonical(x)
    except ValueError:raise HTTPException(404,'BI record not found') from None


def run(db,action):
    try:
        result=action();db.commit();return result
    except HTTPException:
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'BI database conflict; refresh and review again') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return bi.dashboard(db,workspace_id,ctx['user'].id)


@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return bi.history(db,workspace_id,ctx['user'].id)


@router.get('/pipelines/{pipeline_id}')
def detail(workspace_id:str,pipeline_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);ident(pipeline_id)
    return bi.read_pipeline(db,workspace_id,ctx['user'].id,pipeline_id,request.app.state.artifact_store)


@router.post('/datasets',status_code=201)
def dataset(workspace_id:str,request:Request,p:Dataset=Depends(bounded(Dataset)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:bi.register_dataset(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/kpis',status_code=201)
def kpi(workspace_id:str,request:Request,p:KPI=Depends(bounded(KPI)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:bi.register_kpi(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/pipelines',status_code=201)
def pipeline(workspace_id:str,request:Request,p:Pipeline=Depends(bounded(Pipeline)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return run(db,lambda:bi.create_pipeline(db,workspace_id,ctx['user'].id,p.model_dump(),request.app.state.artifact_store))


@router.post('/pipelines/{pipeline_id}/review')
def review(workspace_id:str,pipeline_id:str,request:Request,p:Review=Depends(bounded(Review)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);ident(pipeline_id)
    return run(db,lambda:bi.review_pipeline(db,workspace_id,ctx['user'].id,pipeline_id,p.model_dump(),request.app.state.artifact_store))


@router.post('/pipelines/{pipeline_id}/recheck')
def recheck(workspace_id:str,pipeline_id:str,request:Request,p:Recheck=Depends(bounded(Recheck)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);ident(pipeline_id)
    return run(db,lambda:bi.recheck_pipeline(db,workspace_id,ctx['user'].id,pipeline_id,p.model_dump(),request.app.state.artifact_store))

