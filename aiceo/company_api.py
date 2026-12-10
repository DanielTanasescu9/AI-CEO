"""Authenticated company governance and proof-bound, one-use invitations."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import company_engine as engine
from .company_export import reviewed_export
from .external_transport import strict_json
from .gateway import PreflightError
from .models import User, company_config_defaults
from .security import authenticated, company_context, get_db, new_session, ph

router = APIRouter(prefix='/api')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


def uuid_string(value):
    try:
        if not isinstance(value, str) or str(UUID(value)) != value:
            raise ValueError()
    except (ValueError, AttributeError):
        raise ValueError('Identifier must use canonical UUID notation') from None
    return value


class Configuration(Strict):
    description: str = Field(default='', max_length=1000, strict=True)
    locale: str = Field(default='en', min_length=2, max_length=35, strict=True)
    timezone: str = Field(default='UTC', min_length=1, max_length=64, strict=True)
    model_privacy: Literal['ANY', 'LOCAL_ONLY'] = 'ANY'
    max_projects: int = Field(default=1000, ge=1, le=1000, strict=True)
    max_agents: int = Field(default=1000, ge=2, le=1000, strict=True)
    max_providers: int = Field(default=200, ge=1, le=200, strict=True)
    max_queued_runs: int = Field(default=1000, ge=1, le=1000, strict=True)
    max_running_runs: int = Field(default=64, ge=1, le=64, strict=True)


class New(Strict):
    name: str = Field(min_length=1, max_length=120, strict=True)
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r'^[A-Za-z0-9._:-]+$', strict=True)
    configuration: Configuration = Field(default_factory=Configuration)


class Control(Strict):
    revision: int = Field(ge=0, le=2_000_000_000, strict=True)


class Rename(Control):
    name: str = Field(min_length=1, max_length=120, strict=True)


class Configure(Control):
    configuration: Configuration


class Review(Control):
    confirm_company_id: str = Field(min_length=36, max_length=36, strict=True)
    confirm_name: str = Field(min_length=1, max_length=120, strict=True)
    _identifier = field_validator('confirm_company_id')(uuid_string)


class Member(Control):
    member_revision: int = Field(ge=0, le=2_000_000_000, strict=True)
    role: Literal['owner', 'viewer', 'revoked']
    governance_request_id: str | None = None


class Transfer(Control):
    member_id: str = Field(min_length=36, max_length=36, strict=True)
    member_revision: int = Field(ge=0, le=2_000_000_000, strict=True)
    retain_owner: bool = Field(default=False, strict=True)
    governance_request_id: str | None = None
    _identifier = field_validator('member_id')(uuid_string)


class Invitation(Control):
    email: str = Field(min_length=3, max_length=254, strict=True)
    role: Literal['owner', 'viewer']
    expires_seconds: int = Field(default=3600, ge=60, le=604800, strict=True)
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r'^[A-Za-z0-9._:-]+$', strict=True)


class Accept(Strict):
    token: str = Field(min_length=32, max_length=128, pattern=r'^[A-Za-z0-9_-]+$', strict=True)
    email: str = Field(min_length=3, max_length=254, strict=True)


class Register(Accept):
    password: str = Field(min_length=12, max_length=200, strict=True)


def bounded(model, limit=16384):
    async def body(request: Request):
        # Invitation registration is public token proof, so its JSON transport
        # must also reject browser-simple forms that could replace login cookies.
        # A charset parameter is allowed; a text/plain JSON body is not.
        media_type = request.headers.get('content-type', '').split(';', 1)[0].strip().lower()
        if media_type != 'application/json':
            raise HTTPException(415, 'Company request body must use application/json')
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > limit:
                raise HTTPException(413, 'Company request body is too large')
            raw.extend(chunk)
        try:
            return model.model_validate(strict_json(bytes(raw)))
        except (ValueError, TypeError, RecursionError, ValidationError):
            # Do not reflect passwords, tokens or any raw request values.
            raise HTTPException(422, 'Invalid company request; use the exact typed fields and finite bounds') from None
    return body


def scope(request, db, ctx, workspace_id, *, owner=True, inactive=False):
    try:
        uuid_string(workspace_id)
    except ValueError:
        raise HTTPException(404, 'Company not found') from None
    return company_context(request, db, ctx, workspace_id, require_owner=owner, allow_inactive=inactive)


def commit(db, operation):
    try:
        result = operation()
        db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except PreflightError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Company control changed concurrently; refresh the review') from None


def changed(db, ctx, operation):
    def run():
        w = operation()
        return engine.company_view(db, w, ctx['user'].id, detail=True)
    return commit(db, run)


@router.get('/companies')
def listing(ctx=Depends(authenticated), db=Depends(get_db)):
    return {'companies': engine.list_companies(db, ctx['user'].id), 'policy': dict(engine.POLICY),
            'selected_workspace_id': ctx['session'].selected_workspace_id,
            'scope_revision': ctx['session'].scope_revision, 'configuration_defaults': company_config_defaults()}


@router.post('/companies', status_code=201)
def create(p: New = Depends(bounded(New)), ctx=Depends(authenticated), db=Depends(get_db)):
    def operation():
        w, duplicate = engine.create_company(db, ctx['user'], p.model_dump())
        return {**engine.company_view(db, w, ctx['user'].id, detail=True), 'duplicate': duplicate}
    return commit(db, operation)


@router.get('/companies/{workspace_id}')
def detail(workspace_id: str, request: Request, ctx=Depends(authenticated), db=Depends(get_db)):
    scoped = scope(request, db, ctx, workspace_id, owner=False, inactive=True)
    return engine.company_view(db, scoped['workspace'], ctx['user'].id, detail=True)


@router.post('/companies/{workspace_id}/rename')
def rename(workspace_id: str, request: Request, p: Rename = Depends(bounded(Rename)),
           ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id)
    return changed(db, ctx, lambda: engine.rename(db, workspace_id, ctx['user'].id, p.model_dump()))


@router.post('/companies/{workspace_id}/configure')
def configure(workspace_id: str, request: Request, p: Configure = Depends(bounded(Configure)),
              ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id)
    return changed(db, ctx, lambda: engine.configure(db, workspace_id, ctx['user'].id, p.model_dump()))


def _lifecycle(workspace_id, request, p, ctx, db, action):
    scope(request, db, ctx, workspace_id, inactive=True)
    return changed(db, ctx, lambda: engine.lifecycle(db, workspace_id, ctx['user'].id, action, p.model_dump()))


@router.post('/companies/{workspace_id}/archive')
def archive(workspace_id: str, request: Request, p: Review = Depends(bounded(Review)),
            ctx=Depends(authenticated), db=Depends(get_db)):
    return _lifecycle(workspace_id, request, p, ctx, db, 'archive')


@router.post('/companies/{workspace_id}/restore')
def restore(workspace_id: str, request: Request, p: Review = Depends(bounded(Review)),
            ctx=Depends(authenticated), db=Depends(get_db)):
    return _lifecycle(workspace_id, request, p, ctx, db, 'restore')


@router.post('/companies/{workspace_id}/delete')
def delete(workspace_id: str, request: Request, p: Review = Depends(bounded(Review)),
           ctx=Depends(authenticated), db=Depends(get_db)):
    return _lifecycle(workspace_id, request, p, ctx, db, 'delete')


@router.get('/companies/{workspace_id}/members')
def members(workspace_id: str, request: Request, ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id, inactive=True)
    return {'members': engine.members(db, workspace_id)}


@router.post('/companies/{workspace_id}/members/{member_id}')
def update_member(workspace_id: str, member_id: str, request: Request, p: Member = Depends(bounded(Member)),
                  ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id, inactive=True)
    def operation():
        w = engine.change_member(db, workspace_id, ctx['user'].id, member_id, p.model_dump())
        # Self-revocation is valid with another owner. It must commit even though
        # the caller is no longer entitled to inspect the company afterwards.
        own = engine.member(db, w.id, ctx['user'].id)
        return engine.company_view(db, w, ctx['user'].id, detail=True) if own.role != 'revoked' else {
            'id': w.id, 'revision': w.revision, 'role': 'revoked', 'access_revoked': True}
    return commit(db, operation)


@router.post('/companies/{workspace_id}/transfer')
def transfer(workspace_id: str, request: Request, p: Transfer = Depends(bounded(Transfer)),
             ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id)
    return changed(db, ctx, lambda: engine.transfer(db, workspace_id, ctx['user'].id, p.model_dump()))


@router.get('/companies/{workspace_id}/invitations')
def invitations(workspace_id: str, request: Request, ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id, inactive=True)
    return {'invitations': engine.invitations(db, workspace_id)}


@router.post('/companies/{workspace_id}/invitations', status_code=201)
def invite(workspace_id: str, request: Request, p: Invitation = Depends(bounded(Invitation)),
           ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id)
    def operation():
        w, invitation, token, duplicate = engine.invite(db, workspace_id, ctx['user'].id, p.model_dump())
        return {'invitation': engine.invitation_view(invitation), 'token': token, 'duplicate': duplicate,
                'company': engine.company_view(db, w, ctx['user'].id, detail=True)}
    return commit(db, operation)


@router.post('/companies/{workspace_id}/invitations/{invitation_id}/revoke')
def revoke(workspace_id: str, invitation_id: str, request: Request, p: Control = Depends(bounded(Control)),
           ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id, inactive=True)
    return changed(db, ctx, lambda: engine.revoke_invitation(db, workspace_id, ctx['user'].id,
                                                           invitation_id, p.model_dump()))


@router.post('/company-invitations/accept')
def accept(p: Accept = Depends(bounded(Accept)), ctx=Depends(authenticated), db=Depends(get_db)):
    def operation():
        w, membership = engine.accept_invitation(db, ctx['user'], p.model_dump())
        return {'accepted': True, 'company': engine.company_view(db, w, ctx['user'].id, detail=True),
                'membership': engine.member_view(membership, ctx['user'])}
    return commit(db, operation)


@router.post('/company-invitations/register', status_code=201)
def register(request: Request, response: Response, p: Register = Depends(bounded(Register, 4096)), db=Depends(get_db)):
    def operation():
        if len(p.password.encode('utf-8')) > 512 or '\x00' in p.password:
            raise HTTPException(422, 'Password is outside the supported bounds')
        _, invitation = engine.invitation_for_acceptance(db, p.token, p.email)
        if db.scalar(select(User.id).where(User.email == invitation.email)):
            raise HTTPException(409, 'Invitation registration is unavailable; existing accounts must sign in and accept')
        user = User(email=invitation.email, password_hash=ph.hash(p.password))
        db.add(user)
        db.flush()
        w, membership = engine.accept_invitation(db, user, p.model_dump(exclude={'password'}))
        login = new_session(db, user, response, request.app.state.settings.cookie_secure)
        login.selected_workspace_id = None
        return {'accepted': True, 'company': engine.company_view(db, w, user.id, detail=True),
                'membership': engine.member_view(membership, user), 'user': {'id': user.id, 'email': user.email},
                'selected_workspace_id': None, 'scope_revision': login.scope_revision}
    return commit(db, operation)


@router.post('/companies/{workspace_id}/export')
def export(workspace_id: str, request: Request, p: Review = Depends(bounded(Review)),
           ctx=Depends(authenticated), db=Depends(get_db)):
    scope(request, db, ctx, workspace_id, inactive=True)
    return commit(db, lambda: reviewed_export(db, workspace_id, ctx['user'].id, p.model_dump()))
