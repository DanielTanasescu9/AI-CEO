"""Milestone 51: authenticated owner-only customer tickets and reviewed internal replies."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError, OperationalError, DataError
from .security import authenticated, company_context, get_db, _scope_headers
from .company_api import bounded
from . import customer_operations as svc

router = APIRouter(prefix='/api/companies/{workspace_id}/customer-support', tags=['customer operations'])


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Key(Strict):
    request_key: str = Field(min_length=8, max_length=120, pattern=r'^[A-Za-z0-9._:-]+$')


class Ticket(Key):
    requester_reference: str = Field(min_length=4, max_length=160)
    subject: str = Field(min_length=6, max_length=200)
    description: str = Field(min_length=20, max_length=4000)
    channel: Literal['manual', 'phone', 'email_received', 'web_received', 'chat_received', 'other']
    intake_reference: str = Field(min_length=12, max_length=500)


class Triage(Strict):
    revision: int = Field(ge=0, le=1_000_000)
    category: Literal['account', 'billing', 'technical', 'service', 'privacy', 'feedback', 'other']
    priority: Literal['p1', 'p2', 'p3', 'p4']
    note: str = Field(min_length=16, max_length=700)


class Escalate(Strict):
    revision: int = Field(ge=0, le=1_000_000)
    reason: str = Field(min_length=20, max_length=700)


class Source(Strict):
    document_id: str
    chunk_id: str
    source_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    chunk_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')


class Response(Key):
    kind: Literal['grounded', 'acknowledgement']
    body: str = Field(min_length=30, max_length=5000)
    references: list[Source] = Field(default_factory=list, max_length=3)


class Review(Strict):
    revision: int = Field(ge=0, le=1_000_000)
    digest: str = Field(pattern=r'^[a-f0-9]{64}$')
    decision: Literal['approve', 'reject']
    reason: str = Field(min_length=20, max_length=700)
    confirm_human_review: bool = False


class DeliveryReport(Strict):
    revision: int = Field(ge=0, le=1_000_000)
    channel: Literal['manual', 'phone', 'email', 'ticketing_system', 'chat', 'other']
    reference: str = Field(min_length=12, max_length=500)
    confirm_externally_sent_by_human: bool = False


class Resolve(Strict):
    revision: int = Field(ge=0, le=1_000_000)
    note: str = Field(min_length=25, max_length=1000)
    reference: str = Field(min_length=12, max_length=500)
    confirm_manual_resolution: bool = False


class Reopen(Strict):
    revision: int = Field(ge=0, le=1_000_000)
    reason: str = Field(min_length=20, max_length=700)


def canonical(value):
    try:
        if not isinstance(value, str) or str(UUID(value)) != value:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(404, 'Canonical support identifier required') from None
    return value


def scope(wid, req, db, ctx):
    canonical(wid)
    if ctx['session'].selected_workspace_id != wid:
        raise HTTPException(409, 'Selected company changed; refresh the current company')
    _scope_headers(req, ctx['session'], required=True)
    company_context(req, db, ctx, wid, require_owner=True)


def transact(db, operation):
    try:
        result = operation()
        db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except (IntegrityError, OperationalError, DataError):
        db.rollback()
        raise HTTPException(409, 'Customer support write conflict; refresh and retry with a new request key') from None


@router.get('')
def dashboard(workspace_id: str, request: Request, ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    return svc.dashboard(db, workspace_id, ctx['user'].id)


@router.get('/history')
def history(workspace_id: str, request: Request, ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    return svc.history(db, workspace_id, ctx['user'].id)


@router.post('/tickets', status_code=201)
def intake(workspace_id: str, request: Request, body: Ticket=Depends(bounded(Ticket)),
           ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    spec = body.model_dump()
    key = spec.pop('request_key')
    return transact(db, lambda: svc.create_ticket(db, workspace_id, ctx['user'].id, key, spec))


@router.post('/tickets/{ticket_id}/triage')
def triage(workspace_id: str, ticket_id: str, request: Request,
           body: Triage=Depends(bounded(Triage)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(ticket_id)
    return transact(db, lambda: svc.triage(db, workspace_id, ctx['user'].id, ticket_id,
        body.revision, body.category, body.priority, body.note))


@router.post('/tickets/{ticket_id}/escalate')
def escalate(workspace_id: str, ticket_id: str, request: Request,
             body: Escalate=Depends(bounded(Escalate)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(ticket_id)
    return transact(db, lambda: svc.escalate(db, workspace_id, ctx['user'].id, ticket_id,
        body.revision, body.reason))


@router.post('/tickets/{ticket_id}/resolve')
def resolve(workspace_id: str, ticket_id: str, request: Request,
            body: Resolve=Depends(bounded(Resolve)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(ticket_id)
    return transact(db, lambda: svc.resolve(db, workspace_id, ctx['user'].id, ticket_id,
        body.revision, body.note, body.reference, body.confirm_manual_resolution))


@router.post('/tickets/{ticket_id}/reopen')
def reopen(workspace_id: str, ticket_id: str, request: Request,
           body: Reopen=Depends(bounded(Reopen)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(ticket_id)
    return transact(db, lambda: svc.reopen(db, workspace_id, ctx['user'].id, ticket_id,
        body.revision, body.reason))


@router.get('/tickets/{ticket_id}/sources')
def sources(workspace_id: str, ticket_id: str, request: Request,
            project_id: str = Query(min_length=36, max_length=36),
            q: str = Query(min_length=3, max_length=200),
            ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(ticket_id)
    canonical(project_id)
    return svc.search_sources(db, workspace_id, ctx['user'].id, ticket_id, project_id, q)


@router.post('/tickets/{ticket_id}/responses', status_code=201)
def draft(workspace_id: str, ticket_id: str, request: Request,
          body: Response=Depends(bounded(Response)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(ticket_id)
    refs = [row.model_dump() for row in body.references]
    for r in refs:
        canonical(r['document_id'])
        canonical(r['chunk_id'])
    return transact(db, lambda: svc.draft_response(db, workspace_id, ctx['user'].id, ticket_id,
        body.request_key, body.kind, body.body, refs))


@router.post('/responses/{response_id}/review')
def review(workspace_id: str, response_id: str, request: Request,
           body: Review=Depends(bounded(Review)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(response_id)
    return transact(db, lambda: svc.review_response(db, workspace_id, ctx['user'].id, response_id,
        body.revision, body.digest, body.decision, body.reason, body.confirm_human_review))


@router.post('/responses/{response_id}/report-delivery')
def report(workspace_id: str, response_id: str, request: Request,
           body: DeliveryReport=Depends(bounded(DeliveryReport)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(response_id)
    return transact(db, lambda: svc.report_response(db, workspace_id, ctx['user'].id, response_id,
        body.revision, body.channel, body.reference, body.confirm_externally_sent_by_human))
