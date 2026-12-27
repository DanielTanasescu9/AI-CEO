"""Milestone 50 owner-scoped marketing API; all network marketing actions disabled."""
from datetime import date
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy.exc import IntegrityError,OperationalError,DataError
from .security import authenticated,company_context,get_db,_scope_headers
from .company_api import bounded
from . import marketing_operations as marketing
from .workflows import canonical_hash

router=APIRouter(prefix='/api/companies/{workspace_id}/marketing',tags=['marketing operations'])

class Strict(BaseModel):model_config=ConfigDict(extra='forbid',strict=True)
class Key(Strict):request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
class Campaign(Key):
    name:str=Field(min_length=4,max_length=160)
    goal:str=Field(min_length=20,max_length=1200)
    audience_description:str=Field(min_length=20,max_length=900)
    channel:Literal['website','blog','search','social','newsletter_plan','event','other']
    starts_on:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    ends_on:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    budget_currency:Literal['USD','EUR','DKK','GBP','CHF','SEK','NOK','CAD','AUD','RON','JPY']
    budget_minor:int=Field(ge=0,le=1_000_000_000_000)
    success_metric:str=Field(min_length=10,max_length=500)
class Content(Key):
    campaign_id:str
    headline:str=Field(min_length=8,max_length=180)
    body:str=Field(min_length=30,max_length=10000)
    seo_title:str=Field(min_length=8,max_length=65)
    seo_description:str=Field(min_length=30,max_length=160)
    target_keyword:str=Field(min_length=2,max_length=100)
    channel:Literal['website','blog','search','social','newsletter_plan','event','other']
    scheduled_on:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    rights_source:str=Field(min_length=20,max_length=700)
    claim_sources:str=Field(min_length=20,max_length=1500)
class Observation(Key):
    content_id:str
    recorded_on:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    source:str=Field(min_length=15,max_length=500)
    source_reference:str=Field(min_length=12,max_length=1000)
    impressions:int=Field(ge=0,le=1_000_000_000)
    clicks:int=Field(ge=0,le=1_000_000_000)
    conversions:int=Field(ge=0,le=1_000_000_000)
    observed_cost_minor:int=Field(ge=0,le=1_000_000_000_000)
    note:str=Field(min_length=12,max_length=700)
    acknowledge_manual_unverified:bool
class Review(Strict):
    revision:int=Field(ge=0,le=100000)
    digest:str=Field(pattern=r'^[a-f0-9]{64}$')
    decision:Literal['approve','reject']
    note:str=Field(min_length=15,max_length=700)
    confirm_rights_truth_consent:bool=False
class Withdraw(Strict):
    revision:int=Field(ge=0,le=100000)
    note:str=Field(min_length=15,max_length=700)

def canonical(x):
    try:
        if str(UUID(x))!=x:raise ValueError
    except (ValueError,TypeError,AttributeError):raise HTTPException(404,'Canonical marketing identifier required') from None
    return x

def scope(wid,req,db,ctx):
    canonical(wid)
    if ctx['session'].selected_workspace_id!=wid:raise HTTPException(409,'Company selection changed; refresh current company')
    _scope_headers(req,ctx['session'],required=True)
    company_context(req,db,ctx,wid,require_owner=True)

def transact(db,operation):
    try:
        result=operation();db.commit();return result
    except HTTPException:
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Marketing concurrency conflict; refresh and retry with new key') from None

def valid_date(value):
    try:
        if date.fromisoformat(value).isoformat()!=value:raise ValueError
    except (ValueError,TypeError):raise HTTPException(422,'Actual ISO calendar date required') from None

@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);return marketing.dashboard(db,workspace_id,ctx['user'].id)

@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);return marketing.history(db,workspace_id,ctx['user'].id)

@router.post('/campaigns',status_code=201)
def campaign(workspace_id:str,request:Request,p:Campaign=Depends(bounded(Campaign)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);spec=p.model_dump();key=spec.pop('request_key')
    valid_date(spec['starts_on']);valid_date(spec['ends_on'])
    if spec['ends_on']<spec['starts_on']:raise HTTPException(422,'Campaign cannot end before start')
    return transact(db,lambda:marketing.create(db,workspace_id,ctx['user'].id,'campaign',key,spec))

@router.post('/content',status_code=201)
def content(workspace_id:str,request:Request,p:Content=Depends(bounded(Content)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);spec=p.model_dump();key=spec.pop('request_key');parent=canonical(spec.pop('campaign_id'))
    valid_date(spec['scheduled_on'])
    return transact(db,lambda:marketing.create(db,workspace_id,ctx['user'].id,'content',key,spec,parent))

@router.post('/observations',status_code=201)
def observation(workspace_id:str,request:Request,p:Observation=Depends(bounded(Observation)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);spec=p.model_dump();key=spec.pop('request_key');parent=canonical(spec.pop('content_id'))
    valid_date(spec['recorded_on'])
    if not spec.pop('acknowledge_manual_unverified'):raise HTTPException(409,'Manually sourced measurements must be labelled unverified')
    if spec['conversions']>spec['clicks'] or spec['clicks']>spec['impressions']:
        raise HTTPException(422,'Invalid funnel counts; conversions <= clicks <= impressions required')
    spec['verification']='manual_unverified'
    return transact(db,lambda:marketing.create(db,workspace_id,ctx['user'].id,'observation',key,spec,parent))

def review_handler(kind):
    def go(workspace_id:str,item_id:str,request:Request,p:Review=Depends(bounded(Review)),ctx=Depends(authenticated),db=Depends(get_db)):
        scope(workspace_id,request,db,ctx);canonical(item_id)
        return transact(db,lambda:marketing.decide(db,workspace_id,ctx['user'].id,kind,item_id,p.revision,p.digest,p.decision,p.note,p.confirm_rights_truth_consent))
    return go

def withdraw_handler(kind):
    def go(workspace_id:str,item_id:str,request:Request,p:Withdraw=Depends(bounded(Withdraw)),ctx=Depends(authenticated),db=Depends(get_db)):
        scope(workspace_id,request,db,ctx);canonical(item_id)
        return transact(db,lambda:marketing.withdraw(db,workspace_id,ctx['user'].id,kind,item_id,p.revision,p.note))
    return go
for kind,plural in [('campaign','campaigns'),('content','content')]:
    router.add_api_route('/'+plural+'/{item_id}/review',review_handler(kind),methods=['POST'])
    router.add_api_route('/'+plural+'/{item_id}/withdraw',withdraw_handler(kind),methods=['POST'])
