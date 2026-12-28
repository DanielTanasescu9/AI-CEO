"""Milestone 37 corporate objectives HTTP API: strict CSRF, company selection and revisions."""
from datetime import datetime
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from . import objectives_engine as eng
from .company_api import bounded
from .security import authenticated, company_context, get_db, _scope_headers
from . import models as m

router=APIRouter(prefix='/api/companies/{workspace_id}/objectives',tags=['corporate objectives'])


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


def uuid_or_none(value):
    if value is not None and (not isinstance(value,str) or str(UUID(value))!=value):
        raise ValueError('Canonical UUID required')
    return value


def path_uuid(value):
    """Reject malformed path/query UUIDs without turning them into server errors."""
    try:return uuid_or_none(value)
    except (ValueError,TypeError):raise HTTPException(422,'Canonical UUID required') from None


class Objective(Strict):
    title:str=Field(min_length=2,max_length=160)
    description:str=Field(default='',max_length=2000)
    parent_id:str|None=None
    scope:Literal['company','department','project']
    department_id:str|None=None
    project_id:str|None=None
    owner_member_id:str|None=None
    owner_agent_id:str|None=None
    start_date:str=Field(min_length=10,max_length=10)
    end_date:str=Field(min_length=10,max_length=10)
    _uuid=field_validator('parent_id','department_id','project_id','owner_member_id','owner_agent_id')(uuid_or_none)


class ObjectiveEdit(Objective):
    revision:int=Field(ge=0,le=2_000_000_000)


class Revision(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)


class KeyResult(Strict):
    objective_revision:int=Field(ge=0,le=2_000_000_000)
    name:str=Field(min_length=2,max_length=160)
    source:Literal['manual','completed_runs','completed_human_tasks']
    filter_project_id:str|None=None
    unit:str=Field(min_length=1,max_length=32)
    baseline:str=Field(min_length=1,max_length=32)
    target:str=Field(min_length=1,max_length=32)
    weight:int=Field(default=1,ge=1,le=100)
    freshness_days:int=Field(default=30,ge=1,le=365)
    _project=field_validator('filter_project_id')(uuid_or_none)


class KeyResultEdit(Strict):
    revision:int=Field(ge=0,le=2_000_000_000)
    name:str=Field(min_length=2,max_length=160)
    baseline:str=Field(min_length=1,max_length=32)
    target:str=Field(min_length=1,max_length=32)
    weight:int=Field(default=1,ge=1,le=100)
    freshness_days:int=Field(default=30,ge=1,le=365)


class Observation(Revision):
    value:str=Field(min_length=1,max_length=32)
    source_kind:Literal['owner_attestation','run','human_task','artifact']
    source_id:str|None=None
    note:str=Field(min_length=10,max_length=600)
    observed_at:str=Field(min_length=20,max_length=35)
    _ref=field_validator('source_id')(uuid_or_none)


class Milestone(Strict):
    objective_revision:int=Field(ge=0,le=2_000_000_000)
    title:str=Field(min_length=2,max_length=160)
    due_date:str=Field(min_length=10,max_length=10)


class MilestoneState(Revision):
    state:Literal['planned','blocked','achieved']
    evidence_kind:Literal['owner_attestation','run','human_task','artifact']|None=None
    evidence_id:str|None=None
    evidence_note:str|None=Field(default=None,max_length=600)
    _ref=field_validator('evidence_id')(uuid_or_none)


class Filters(Strict):
    pass


def scope(wid, request,db,ctx):
    try:uuid_or_none(wid)
    except (ValueError,TypeError):raise HTTPException(404,'Company not found') from None
    # The caller's selected company, even with multiple current memberships,
    # must match the path; an older tab must not silently mutate another company.
    if ctx['session'].selected_workspace_id!=wid:
        raise HTTPException(409,'Company selection changed; refresh the current company')
    _scope_headers(request,ctx['session'],required=True)
    return company_context(request,db,ctx,wid,require_owner=True)


def commit(db, func):
    try:
        result=func();db.commit();return result
    except HTTPException:
        db.rollback();raise
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Corporate objectives changed concurrently; refresh') from None


@router.get('')
def listing(workspace_id:str,request:Request,scope_type:Literal['company','department','project']|None=None,
    department_id:str|None=None,project_id:str|None=None,
    state:Literal['draft','active','completed','archived']|None=None,owner_id:str|None=None,
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    for id_ in (department_id,project_id,owner_id):
        if id_ is not None:
            path_uuid(id_)
    return eng.dashboard(db,workspace_id,ctx['user'].id,scope=scope_type,
        department_id=department_id,project_id=project_id,state=state,owner_id=owner_id)


@router.get('/history')
def history(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return eng.history(db,workspace_id,ctx['user'].id)


@router.get('/{objective_id}')
def detail(workspace_id:str,objective_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(objective_id)
    return eng.objective_dashboard(db,workspace_id,objective_id)


@router.post('',status_code=201)
def create(workspace_id:str,request:Request,p:Objective=Depends(bounded(Objective)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return commit(db,lambda:eng.create(db,workspace_id,ctx['user'].id,p.model_dump()))


@router.post('/{objective_id}/edit')
def edit(workspace_id:str,objective_id:str,request:Request,p:ObjectiveEdit=Depends(bounded(ObjectiveEdit)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(objective_id)
    return commit(db,lambda:eng.edit(db,workspace_id,ctx['user'].id,objective_id,p.model_dump()))


@router.post('/{objective_id}/key-results',status_code=201)
def add_kr(workspace_id:str,objective_id:str,request:Request,
    p:KeyResult=Depends(bounded(KeyResult)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(objective_id)
    return commit(db,lambda:eng.add_kr(db,workspace_id,ctx['user'].id,objective_id,p.model_dump()))


@router.post('/key-results/{kr_id}/edit')
def edit_kr(workspace_id:str,kr_id:str,request:Request,p:KeyResultEdit=Depends(bounded(KeyResultEdit)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(kr_id)
    return commit(db,lambda:eng.edit_kr(db,workspace_id,ctx['user'].id,kr_id,p.model_dump()))


@router.post('/key-results/{kr_id}/retire')
def retire_kr(workspace_id:str,kr_id:str,request:Request,p:Revision=Depends(bounded(Revision)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(kr_id)
    return commit(db,lambda:eng.revoke_kr(db,workspace_id,ctx['user'].id,kr_id,p.revision))


@router.post('/key-results/{kr_id}/observations',status_code=201)
def evidence(workspace_id:str,kr_id:str,request:Request,p:Observation=Depends(bounded(Observation)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(kr_id)
    return commit(db,lambda:eng.observe(db,workspace_id,ctx['user'].id,kr_id,p.model_dump()))


@router.post('/observations/{evidence_id}/retract')
def retract(workspace_id:str,evidence_id:str,request:Request,p:Revision=Depends(bounded(Revision)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(evidence_id)
    # Revision is checked under the same company lock as the correction.
    return commit(db,lambda:eng.retract(db,workspace_id,ctx['user'].id,evidence_id,p.revision))


@router.post('/key-results/{kr_id}/recompute')
def recompute(workspace_id:str,kr_id:str,request:Request,p:Revision=Depends(bounded(Revision)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(kr_id)
    return commit(db,lambda:eng.recompute(db,workspace_id,ctx['user'].id,kr_id,p.revision))


@router.post('/{objective_id}/milestones',status_code=201)
def milestone(workspace_id:str,objective_id:str,request:Request,p:Milestone=Depends(bounded(Milestone)),
    ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(objective_id)
    return commit(db,lambda:eng.new_milestone(db,workspace_id,ctx['user'].id,objective_id,p.model_dump()))


@router.post('/milestones/{milestone_id}/state')
def milestone_state(workspace_id:str,milestone_id:str,request:Request,
    p:MilestoneState=Depends(bounded(MilestoneState)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(milestone_id)
    return commit(db,lambda:eng.milestone_state(db,workspace_id,ctx['user'].id,milestone_id,p.model_dump()))


@router.post('/{objective_id}/{action}')
def transition(workspace_id:str,objective_id:str,action:Literal['activate','pause','complete','archive'],
    request:Request,p:Revision=Depends(bounded(Revision)),ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx);path_uuid(objective_id)
    return commit(db,lambda:eng.transition(db,workspace_id,ctx['user'].id,
       objective_id,p.revision,action))


