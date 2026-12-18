"""Initiating-owner-scoped event automation authoring, review and safe replay."""
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import event_engine as engine
from . import event_rules as rules
from .external_transport import strict_json
from .gateway import PreflightError
from .models import EventDelivery, EventRecord, EventRule
from .security import get_db, identity
from .services import within


router = APIRouter(prefix='/api/automation')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class New(Strict):
    name: str = Field(min_length=1, max_length=100)
    version: int = Field(default=1, ge=1, le=1000000, strict=True)
    idempotency_key: str = Field(min_length=8, max_length=128, pattern=r'^[A-Za-z0-9._:-]+$')
    source_kind: Literal['application', 'channel', 'schedule', 'automation']
    source_id: str = Field(min_length=36, max_length=36)
    condition: dict
    target_kind: Literal['agent', 'workflow']
    template: dict
    store_payload: bool = Field(default=False, strict=True)
    enabled: bool = Field(default=False, strict=True)
    ordering: Literal['arrival', 'reject_older'] = 'arrival'
    event_ttl_seconds: int = Field(default=3600, ge=60, le=86400, strict=True)
    max_events: int = Field(default=1000, ge=1, le=10000, strict=True)
    max_deliveries: int = Field(default=100, ge=1, le=1000, strict=True)
    max_concurrency: int = Field(default=1, ge=1, le=4, strict=True)
    max_lifetime_cost_micro: int = Field(ge=0, le=1000000000, strict=True)
    max_attempts: int = Field(default=3, ge=1, le=3, strict=True)
    retry_backoff_seconds: int = Field(default=5, ge=1, le=300, strict=True)
    max_cascade_depth: int = Field(default=2, ge=0, le=4, strict=True)
    expires_at: AwareDatetime | None = None

    @field_validator('name')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('Rule name must contain text')
        return value


class Preview(Strict):
    condition: dict
    envelope: dict


class Control(Strict):
    revision: int = Field(ge=0, le=9223372036854775807, strict=True)


class Replay(Control):
    event_hash: str = Field(pattern=r'^[a-f0-9]{64}$')
    rule_hash: str = Field(pattern=r'^[a-f0-9]{64}$')
    confirm_same_event: bool = Field(strict=True)

    @field_validator('confirm_same_event')
    @classmethod
    def exact_review(cls, value):
        if value is not True:
            raise ValueError('Review and confirm the same event before replay')
        return value


def bounded(model, limit):
    """Bound streaming bodies and reject duplicate keys/nonfinite JSON first."""
    async def parse(request: Request):
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > limit:
                raise HTTPException(413, 'Event automation request exceeds body limit')
            raw.extend(part)
        try:
            data = strict_json(raw)
            json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
            return model.model_validate(data)
        except (ValidationError, ValueError, TypeError, UnicodeError, RecursionError):
            raise HTTPException(422, 'Invalid event automation request fields') from None
    return parse


def own(db, model, id, ctx):
    """Event bodies and pinned source snapshots belong to their initiating owner."""
    row = within(db, model, id, ctx['workspace_id'])
    if row.actor_id != ctx['user'].id:
        raise HTTPException(403, 'Event automation record belongs to another owner')
    return row


def mutate(db, operation, view):
    try:
        row = operation()
        db.commit()
        return view(db, row, detail=True)
    except HTTPException:
        db.rollback()
        raise
    except PreflightError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from None
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Event automation changed concurrently; refresh and retry the same request key') from None


@router.get('/sources')
def sources(ctx=Depends(identity), db=Depends(get_db)):
    return engine.list_sources(db, ctx['workspace_id'], ctx['user'].id)


@router.get('/status')
def status(ctx=Depends(identity), db=Depends(get_db)):
    return engine.status(db, ctx['workspace_id'], actor_id=ctx['user'].id)


@router.get('/rules')
def list_rules(ctx=Depends(identity), db=Depends(get_db)):
    rows = db.scalars(select(EventRule).where(
        EventRule.workspace_id == ctx['workspace_id'], EventRule.actor_id == ctx['user'].id
    ).order_by(EventRule.created_at.desc(), EventRule.id).limit(500)).all()
    return [engine.rule_view(db, row) for row in rows]


@router.post('/rules', status_code=201)
def create(ctx=Depends(identity), db=Depends(get_db), payload: New = Depends(bounded(New, 65536))):
    if payload.store_payload and payload.source_kind != 'application':
        raise HTTPException(422, 'Payload storage is supported only for application callback conditions')
    return mutate(db, lambda: engine.create_rule(
        db, ctx['workspace_id'], ctx['user'].id, payload.model_dump(mode='json')
    ), engine.rule_view)


@router.post('/preview')
def preview(ctx=Depends(identity), payload: Preview = Depends(bounded(Preview, 32768))):
    """Pure rule evaluation: no ingested event, delivery or native admission."""
    try:
        condition = rules.normalize(payload.condition)
        envelope = rules.validate_envelope(payload.envelope)
        return {'condition': condition, **rules.evaluate(condition, envelope)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get('/rules/{id}')
def rule_detail(id: str, ctx=Depends(identity), db=Depends(get_db)):
    return engine.rule_view(db, own(db, EventRule, id, ctx), detail=True)


@router.post('/rules/{id}/{action}')
def control(id: str, action: Literal['enable', 'pause', 'resume', 'cancel'],
            ctx=Depends(identity), db=Depends(get_db), payload: Control = Depends(bounded(Control, 2048))):
    own(db, EventRule, id, ctx)
    return mutate(db, lambda: engine.control_rule(
        db, ctx['workspace_id'], ctx['user'].id, id, action, payload.revision
    ), engine.rule_view)


@router.get('/events')
def list_events(before: int | None = Query(default=None, ge=1, le=9223372036854775807),
                limit: int = Query(default=50, ge=1, le=100),
                ctx=Depends(identity), db=Depends(get_db)):
    return engine.list_events(db, ctx['workspace_id'], before=before, limit=limit,
                              actor_id=ctx['user'].id)


@router.get('/events/{id}')
def event_detail(id: str, ctx=Depends(identity), db=Depends(get_db)):
    return engine.event_view(db, own(db, EventRecord, id, ctx))


@router.get('/deliveries')
def list_deliveries(rule_id: UUID | None = None,
                    state: str | None = Query(default=None, max_length=32),
                    before: UUID | None = None,
                    limit: int = Query(default=50, ge=1, le=100),
                    ctx=Depends(identity), db=Depends(get_db)):
    if rule_id is not None:
        own(db, EventRule, str(rule_id), ctx)
    try:
        return engine.list_deliveries(
            db, ctx['workspace_id'], rule_id=str(rule_id) if rule_id else None,
            state=state, before=str(before) if before else None, limit=limit,
            actor_id=ctx['user'].id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get('/deliveries/{id}')
def delivery_detail(id: str, ctx=Depends(identity), db=Depends(get_db)):
    return engine.delivery_view(db, own(db, EventDelivery, id, ctx), detail=True)


@router.post('/deliveries/{id}/replay')
def replay(id: str, ctx=Depends(identity), db=Depends(get_db),
           payload: Replay = Depends(bounded(Replay, 2048))):
    own(db, EventDelivery, id, ctx)
    return mutate(db, lambda: engine.replay_delivery(
        db, ctx['workspace_id'], ctx['user'].id, id, payload.model_dump(mode='json')
    ), engine.delivery_view)
