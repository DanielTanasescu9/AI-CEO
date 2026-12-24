"""Milestone 36 human workforce API: CSRF, selected-company fence, owner review, bounded JSON."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, func
from . import models as m
from . import human_workforce as human
from . import security
from .company_api import bounded
from .gateway import PreflightError

router = APIRouter(prefix='/api/companies/{workspace_id}/human-workforce', tags=['human workforce'])


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


def canonical(value):
    if value is not None and (not isinstance(value, str) or str(UUID(value)) != value):
        raise ValueError('Canonical UUID required')
    return value


class Enroll(Strict):
    full_name: str = Field(min_length=2, max_length=160)
    member_id: str | None = None
    _member = field_validator('member_id')(canonical)


class Rev(Strict):
    revision: int = Field(ge=0, le=2_000_000_000)


class Link(Rev):
    member_id: str
    _member = field_validator('member_id')(canonical)


class Rename(Rev):
    full_name: str = Field(min_length=2, max_length=160)
    reason: str = Field(min_length=8, max_length=240)


class Reason(Rev):
    reason: str = Field(min_length=8, max_length=240)


class NewTask(Strict):
    employee_id: str
    project_id: str | None = None
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default='', max_length=1600)
    _id = field_validator('employee_id','project_id')(canonical)


class TaskState(Rev):
    state: str = Field(pattern=r'^(assigned|in_progress|submitted|completed|blocked|cancelled)$')


class Redact(Reason):
    confirm_employee_id: str
    confirm_employee_number: int = Field(ge=1, le=2_000_000_000)
    _id = field_validator('confirm_employee_id')(canonical)


class Export(Strict):
    revision: int = Field(ge=0, le=2_000_000_000)
    confirm_company_id: str
    _id = field_validator('confirm_company_id')(canonical)


def scope(workspace_id, request, db, ctx):
    try:
        canonical(workspace_id)
    except (ValueError, AttributeError):
        raise HTTPException(404, 'Company not found') from None
    # A company URL must not silently target another company from the user's
    # current selection, even if the same account belongs to both companies.
    if ctx['session'].selected_workspace_id != workspace_id:
        raise HTTPException(409, 'Company selection changed; refresh the current company')
    choices = db.scalar(select(func.count()).select_from(m.Membership).where(
        m.Membership.user_id == ctx['user'].id,
        m.Membership.role.in_(('owner','viewer')))) or 0
    security._scope_headers(request, ctx['session'], required=choices != 1)
    return security.company_context(request, db, ctx, workspace_id, require_owner=False)


def execute(db, operation):
    try:
        result = operation(); db.commit(); return result
    except (HTTPException, PreflightError) as err:
        db.rollback()
        if isinstance(err, PreflightError): raise HTTPException(409, str(err)) from None
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Human workforce record changed concurrently; refresh it') from None


@router.get('')
def listing(workspace_id: str, request: Request,
            ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    data = human.inventory(db, workspace_id, ctx['user'].id)
    company = db.get(m.Workspace, workspace_id)
    data['revision'] = company.human_revision
    data['founder_number_reserved'] = 1
    return data


@router.get('/employees/{employee_id}')
def detail(workspace_id: str, employee_id: str, request: Request,
           ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return human.detail(db, workspace_id, ctx['user'].id, employee_id)


@router.post('/employees', status_code=201)
def create(workspace_id: str, request: Request, p: Enroll=Depends(bounded(Enroll)),
           ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.create(db, workspace_id, ctx['user'].id, p.model_dump()))


@router.post('/employees/{employee_id}/link')
def link(workspace_id: str, employee_id: str, request: Request,
         p: Link=Depends(bounded(Link)), ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.link(db, workspace_id, ctx['user'].id, employee_id, p.model_dump()))


@router.post('/employees/{employee_id}/rename')
def rename(workspace_id: str, employee_id: str, request: Request,
           p: Rename=Depends(bounded(Rename)), ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.rename(db, workspace_id, ctx['user'].id, employee_id, p.model_dump()))


@router.post('/employees/{employee_id}/activate')
def activate(workspace_id: str, employee_id: str, request: Request,
             p: Reason=Depends(bounded(Reason)), ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.transition(db, workspace_id, ctx['user'].id, employee_id, p.model_dump(), 'activate'))


@router.post('/employees/{employee_id}/suspend')
def suspend(workspace_id: str, employee_id: str, request: Request,
            p: Reason=Depends(bounded(Reason)), ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.transition(db, workspace_id, ctx['user'].id, employee_id, p.model_dump(), 'suspend'))


@router.post('/employees/{employee_id}/offboard')
def offboard(workspace_id: str, employee_id: str, request: Request,
             p: Reason=Depends(bounded(Reason)), ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.transition(db, workspace_id, ctx['user'].id, employee_id, p.model_dump(), 'offboard'))


@router.post('/employees/{employee_id}/redact')
def redact(workspace_id: str, employee_id: str, request: Request,
           p: Redact=Depends(bounded(Redact)), ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.redact(db, workspace_id, ctx['user'].id, employee_id, p.model_dump()))


@router.post('/tasks', status_code=201)
def new_task(workspace_id: str, request: Request, p: NewTask=Depends(bounded(NewTask)),
             ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.new_task(db, workspace_id, ctx['user'].id, p.model_dump()))


@router.post('/tasks/{task_id}/state')
def task_state(workspace_id: str, task_id: str, request: Request,
               p: TaskState=Depends(bounded(TaskState)),
               ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.modify_task(db, workspace_id, ctx['user'].id, task_id, p.model_dump()))


@router.post('/export')
def export(workspace_id: str, request: Request, p: Export=Depends(bounded(Export)),
           ctx=Depends(security.authenticated), db=Depends(security.get_db)):
    scope(workspace_id, request, db, ctx)
    return execute(db, lambda: human.metadata_export(db, workspace_id, ctx['user'].id,
        p.revision, p.confirm_company_id))
