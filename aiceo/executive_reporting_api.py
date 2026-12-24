"""Owner-only Milestone 54 executive reporting APIs; no external dispatch."""
import base64
from threading import BoundedSemaphore
from uuid import UUID
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy.exc import IntegrityError,OperationalError,DataError
from starlette.concurrency import run_in_threadpool
from .security import authenticated,company_context,get_db,_scope_headers
from .company_api import bounded
from . import executive_reporting as svc
from . import voice

router=APIRouter(prefix='/api/companies/{workspace_id}/executive-reports',tags=['executive-reporting'])
SPEECH_SLOTS=BoundedSemaphore(2)

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)

class Manual(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    title:str=Field(min_length=8,max_length=140)

class NewPolicy(Strict):
    request_key:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    name:str=Field(min_length=8,max_length=140)
    frequency:Literal['daily','weekly']
    hour_utc:int=Field(ge=0,le=23)
    minute_utc:int=Field(ge=0,le=59)
    weekday_utc:int|None=Field(default=None,ge=0,le=6)

class PolicyReview(Strict):
    revision:int=Field(ge=0,le=1000000)
    spec_digest:str=Field(pattern=r'^[a-f0-9]{64}$')
    decision:Literal['approve','reject']
    confirm_internal_inbox_only:bool=False

class PolicyControl(Strict):
    revision:int=Field(ge=0,le=1000000)
    action:Literal['pause','resume']

class BriefReview(Strict):
    revision:int=Field(ge=0,le=1000000)
    snapshot_digest:str=Field(pattern=r'^[a-f0-9]{64}$')
    decision:Literal['approve','reject']
    acknowledge_unknowns:bool=False

class Speak(Strict):
    confirm_optional_local_speech:bool=False


def canonical(rid):
    try:
        if str(UUID(rid))!=rid:raise ValueError
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(404,'Canonical executive reporting identifier required') from None
    return rid


def scope(wid,request,db,ctx):
    canonical(wid)
    if ctx['session'].selected_workspace_id!=wid:
        raise HTTPException(409,'Selected company changed')
    _scope_headers(request,ctx['session'],required=True)
    company_context(request,db,ctx,wid,require_owner=True)


def commit(db,fn):
    try:
        result=fn();db.commit();return result
    except HTTPException:
        db.rollback();raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback();raise HTTPException(409,'Executive report concurrent change; refresh') from None


@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return svc.dashboard(db,workspace_id,ctx['user'].id)


@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return svc.history(db,workspace_id,ctx['user'].id)


@router.get('/briefings/{report_id}')
def detail(workspace_id:str,report_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(report_id)
    return svc.read_briefing(db,workspace_id,ctx['user'].id,report_id,request.app.state.artifact_store)


@router.post('/briefings',status_code=201)
def manual(workspace_id:str,request:Request,p:Manual=Depends(bounded(Manual)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return commit(db,lambda:svc.create_briefing(db,workspace_id,ctx['user'].id,
       p.title,p.request_key,request.app.state.artifact_store))


@router.post('/briefings/{report_id}/review')
def review(workspace_id:str,report_id:str,request:Request,p:BriefReview=Depends(bounded(BriefReview)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(report_id)
    return commit(db,lambda:svc.review_briefing(db,workspace_id,ctx['user'].id,report_id,
       p.model_dump(),request.app.state.artifact_store))


@router.post('/policies',status_code=201)
def new_policy(workspace_id:str,request:Request,p:NewPolicy=Depends(bounded(NewPolicy)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return commit(db,lambda:svc.policy_create(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/policies/{policy_id}/review')
def review_policy(workspace_id:str,policy_id:str,request:Request,p:PolicyReview=Depends(bounded(PolicyReview)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(policy_id)
    return commit(db,lambda:svc.policy_review(db,workspace_id,ctx['user'].id,policy_id,p.model_dump()))


@router.post('/policies/{policy_id}/control')
def control_policy(workspace_id:str,policy_id:str,request:Request,p:PolicyControl=Depends(bounded(PolicyControl)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(policy_id)
    return commit(db,lambda:svc.policy_control(db,workspace_id,ctx['user'].id,policy_id,p.model_dump()))


@router.post('/briefings/{report_id}/voice')
async def speak(workspace_id:str,report_id:str,request:Request,p:Speak=Depends(bounded(Speak)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);canonical(report_id)
    if not p.confirm_optional_local_speech or request.headers.get('X-Report-Voice-Consent')!='local-processing':
        raise HTTPException(403,'Explicit local-only voice request required')
    if not voice.tts_config():raise HTTPException(503,'Local voice synthesis is not configured; use text')
    if not SPEECH_SLOTS.acquire(False):raise HTTPException(429,'Local speech worker busy; use text')
    try:
        report=svc.read_briefing(db,workspace_id,ctx['user'].id,report_id,request.app.state.artifact_store)
        if report['state']!='approved':raise HTTPException(409,'Owner-reviewed executive briefing required for voice')
        try:raw=await run_in_threadpool(voice.synthesize,report['snapshot']['briefing_text'])
        except voice.VoiceError:raise HTTPException(503,'Local speech synthesis failed; use text') from None
        # A concurrent owner session may revoke membership while synthesis runs.
        db.expire_all();scope(workspace_id,request,db,ctx)
        latest=svc.read_briefing(db,workspace_id,ctx['user'].id,report_id,request.app.state.artifact_store)
        if latest['state']!='approved' or latest['snapshot_digest']!=report['snapshot_digest']:
            raise HTTPException(409,'Executive report changed during speech synthesis')
        return {'audio_wav_b64':base64.b64encode(raw).decode('ascii'),
                'local_only':True,'raw_audio_saved':False,
                'source_freshness':latest['source_freshness']}
    finally:SPEECH_SLOTS.release()
