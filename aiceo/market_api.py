"""Milestone 44 HTTP API. Every route requires current selected-company owner authority."""
from datetime import date
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator
from sqlalchemy.exc import IntegrityError,OperationalError,DataError
from .security import authenticated,company_context,get_db,_scope_headers
from .company_api import bounded
from . import market_engine as engine
from . import objectives_engine as objectives
from . import research

router=APIRouter(prefix='/api/companies/{workspace_id}/market',tags=['market intelligence'])


def canonical_uuid(x):
    try:
        if str(UUID(x))!=x:raise ValueError
    except (ValueError,TypeError,AttributeError):raise ValueError('Canonical UUID required') from None
    return x


def path_uuid(v):
    try:return canonical_uuid(v)
    except ValueError:raise HTTPException(404,'Market record not found') from None


def published_date(value):
    if value is None:return value
    try:d=date.fromisoformat(value)
    except (ValueError,TypeError):raise ValueError('Canonical YYYY-MM-DD required') from None
    if d.isoformat()!=value or d.year<2000 or d.year>2200:raise ValueError('Invalid canonical date')
    return value


class Strict(BaseModel):model_config=ConfigDict(extra='forbid',strict=True)


class NewSubject(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    kind:Literal['competitor','market','customer_segment']
    name:str=Field(min_length=3,max_length=160)
    market:str=Field(min_length=3,max_length=200)
    geography:str=Field(min_length=2,max_length=100)
    description:str=Field(min_length=12,max_length=1200)


class NewMonitor(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    name:str=Field(min_length=5,max_length=160)
    subject_id:str
    project_id:str
    fact_key:str=Field(min_length=3,max_length=64,pattern=r'^[a-z0-9][a-z0-9_:-]+$')
    unit:str=Field(min_length=1,max_length=60)
    source_url:str=Field(min_length=10,max_length=600)
    period_kind:Literal['day','month']='month'
    freshness_days:int=Field(ge=1,le=365)
    min_available_model_micro:int=Field(ge=0,le=1000000000)
    monitor_mode:Literal['manual','scheduled_assist']='manual'
    schedule_id:str|None=None
    strategy_cycle_id:str|None=None
    opportunity_case_id:str|None=None
    @field_validator('subject_id','project_id','schedule_id','strategy_cycle_id','opportunity_case_id')
    @classmethod
    def ids(cls,value):
        if value is not None:canonical_uuid(value)
        return value
    @field_validator('source_url')
    @classmethod
    def source(cls,value):
        # Validates shape, not egress entitlement. Captures must still be made
        # through separately authorized and allowlisted Milestone 24 Research.
        try:research.origin(value)
        except Exception:raise ValueError('Use a canonical HTTP(S) source URL') from None
        if '#' in value or '@' in value or '\\' in value:
            raise ValueError('Source URL must not include fragments, credentials or backslashes')
        return value
    @model_validator(mode='after')
    def monitor(self):
        if (self.monitor_mode=='scheduled_assist') != bool(self.schedule_id):
            raise ValueError('Scheduled assist requires a linked authorized schedule; manual must not include one')
        return self


class Revision(Strict):revision:int=Field(ge=0,le=2000000000)


class MonitorReview(Revision):
    spec_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    decision:Literal['approve','reject']


class Observation(Revision):
    research_request_id:str
    period:str=Field(min_length=7,max_length=10)
    metric:str=Field(min_length=1,max_length=32)
    sample_size:int|None=Field(default=None,ge=1,le=10000000)
    quote:str=Field(min_length=1,max_length=600)
    published_on:str|None=None
    published_basis:Literal['source_declared','owner_entered','unknown']='unknown'
    @field_validator('research_request_id')
    @classmethod
    def capture_id(cls,value):return canonical_uuid(value)
    _published=field_validator('published_on')(published_date)
    @model_validator(mode='after')
    def basis(self):
        if self.published_basis=='unknown' and self.published_on is not None:
            raise ValueError('Unknown publication basis requires null publication date')
        if self.published_basis!='unknown' and self.published_on is None:
            raise ValueError('Dated publication basis requires actual date')
        return self


class PeriodSelection(Revision):
    period:str=Field(min_length=7,max_length=10)
    observation_id:str
    candidates_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    reason:str=Field(min_length=15,max_length=1200)
    @field_validator('observation_id')
    @classmethod
    def obs_id(cls,value):return canonical_uuid(value)


class ReportRequest(Revision):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    start_period:str=Field(min_length=7,max_length=10)
    end_period:str=Field(min_length=7,max_length=10)


def scope(workspace_id,request,db,ctx):
    try:canonical_uuid(workspace_id)
    except ValueError:raise HTTPException(404,'Company not found') from None
    if ctx['session'].selected_workspace_id!=workspace_id:
        raise HTTPException(409,'Company selection changed; refresh current company')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,workspace_id,require_owner=True)


def transaction(db,fn):
    try:result=fn();db.commit();return result
    except HTTPException:db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Market transaction conflicted or database busy') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return engine.list_all(db,workspace_id,ctx['user'].id)


@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return engine.history(db,workspace_id,ctx['user'].id)


@router.get('/search')
def search(workspace_id:str,request:Request,subject_id:str|None=None,
    fact_key:str|None=Query(default=None,max_length=64),
    term:str|None=Query(default=None,max_length=100),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    data=engine.list_all(db,workspace_id,ctx['user'].id)
    if subject_id:path_uuid(subject_id)
    subjects={s['id'] for s in data['subjects'] if
        (not subject_id or s['id']==subject_id) and (not term or term.casefold() in (s['name']+' '+s['market']).casefold())}
    monitors=[x for x in data['monitors'] if x['subject_id'] in subjects and
        (not fact_key or x['fact_key']==fact_key)]
    return {'company_id':workspace_id,'query':{'subject_id':subject_id,'fact_key':fact_key,'term':term},
        'monitors':monitors,'count':len(monitors),'scope':'company-owned current registry only; no public web search'}


@router.post('/subjects',status_code=201)
def create_subject(workspace_id:str,request:Request,p:NewSubject=Depends(bounded(NewSubject)),
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return transaction(db,lambda:engine.new_subject(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/monitors',status_code=201)
def create_monitor(workspace_id:str,request:Request,p:NewMonitor=Depends(bounded(NewMonitor)),
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return transaction(db,lambda:engine.new_monitor(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.get('/monitors/{monitor_id}')
def detail(workspace_id:str,monitor_id:str,request:Request,
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id)
    w,_=engine.authority(db,workspace_id,ctx['user'].id);engine.head(db,w)
    return engine.monitor_view(db,engine.monitor(db,workspace_id,monitor_id),True)


@router.get('/monitors/{monitor_id}/candidates')
def candidates(workspace_id:str,monitor_id:str,request:Request,
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id)
    return engine.available(db,workspace_id,ctx['user'].id,monitor_id)


@router.post('/monitors/{monitor_id}/review')
def review(workspace_id:str,monitor_id:str,request:Request,p:MonitorReview=Depends(bounded(MonitorReview)),
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id)
    return transaction(db,lambda:engine.review_monitor(db,workspace_id,ctx['user'].id,
        monitor_id,p.revision,p.spec_digest,p.decision))


@router.post('/monitors/{monitor_id}/observations',status_code=201)
def observe(workspace_id:str,monitor_id:str,request:Request,p:Observation=Depends(bounded(Observation)),
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id)
    values=p.model_dump();values['metric_milli']=objectives.value_milli(values.pop('metric'))
    return transaction(db,lambda:engine.add_observation(db,workspace_id,ctx['user'].id,monitor_id,values))


@router.post('/monitors/{monitor_id}/selections',status_code=201)
def select_period(workspace_id:str,monitor_id:str,request:Request,p:PeriodSelection=Depends(bounded(PeriodSelection)),
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id)
    return transaction(db,lambda:engine.select_period(db,workspace_id,ctx['user'].id,monitor_id,p.model_dump()))


@router.post('/monitors/{monitor_id}/reports',status_code=201)
def report(workspace_id:str,monitor_id:str,request:Request,p:ReportRequest=Depends(bounded(ReportRequest)),
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id)
    return transaction(db,lambda:engine.create_report(db,workspace_id,ctx['user'].id,monitor_id,p.model_dump()))


@router.get('/monitors/{monitor_id}/reports/{report_id}')
def report_detail(workspace_id:str,monitor_id:str,report_id:str,request:Request,
        ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id);path_uuid(report_id)
    return engine.report_detail(db,workspace_id,ctx['user'].id,monitor_id,report_id)


@router.post('/monitors/{monitor_id}/{action}')
def control(workspace_id:str,monitor_id:str,action:Literal['pause','resume'],request:Request,
        p:Revision=Depends(bounded(Revision)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(monitor_id)
    return transaction(db,lambda:engine.control_monitor(db,workspace_id,ctx['user'].id,
        monitor_id,p.revision,action))


