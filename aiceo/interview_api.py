"""Milestone 53: owner-scoped interview management plus separate token-only guest portal.

Guest request secrets are only ever sent in a custom header, never URL, cookies,
responses, app logs, email or the stored data model. No external speech provider.
"""
import base64
from typing import Annotated, Literal
from uuid import UUID
from datetime import datetime
from threading import BoundedSemaphore
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError, DataError, OperationalError
from starlette.concurrency import run_in_threadpool
from .security import authenticated, company_context, get_db, _scope_headers
from .company_api import bounded
from . import interview_engine as svc
from . import voice

owner_router = APIRouter(prefix='/api/companies/{workspace_id}/interviews', tags=['interview-owner'])
guest_router = APIRouter(prefix='/api/interviews/guest', tags=['interview-candidate'])
SPEECH_SLOTS = BoundedSemaphore(2)


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Question(Strict):
    criterion_index: int = Field(ge=0, le=7)
    prompt: str = Field(min_length=30, max_length=950)


class Schedule(Strict):
    scheduled_at: str = Field(min_length=20, max_length=40)
    timezone: str = Field(min_length=3, max_length=80)
    local_time_confirmation: str = Field(pattern=r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$')
    duration_minutes: int = Field(ge=10, le=90)
    privacy_notice_url: str = Field(min_length=12, max_length=600)
    questions: list[Question] = Field(min_length=1, max_length=8)
    confirm_owner_job_related_questions_and_notice_review: bool = False


class NewInterview(Schedule):
    request_key: str = Field(min_length=8, max_length=120, pattern=r'^[A-Za-z0-9._:-]+$')
    job_id: str
    application_id: str


class Reschedule(Schedule):
    revision: int = Field(ge=0, le=1_000_000)


class Rev(Strict):
    revision: int = Field(ge=0, le=1_000_000)


class Invite(Rev):
    confirm_manual_delivery_only: bool = False


class Note(Rev):
    reason: str = Field(min_length=15, max_length=700)


class Consent(Rev):
    accepted: bool = False
    exact_privacy_notice_ref: str = Field(min_length=8, max_length=500)
    acknowledge_machine_facilitated_interview: bool = False
    acknowledge_written_transcript_human_review: bool = False
    acknowledge_accessible_text_and_human_alternative: bool = False


class Answer(Rev):
    criterion_index: int = Field(ge=0, le=7)
    text: str = Field(min_length=2, max_length=2500)
    request_key: str = Field(min_length=8, max_length=120, pattern=r'^[A-Za-z0-9._:-]+$')
    origin: Literal['text', 'local_asr_edited'] = 'text'


class Edit(Rev):
    criterion_index: int = Field(ge=0, le=7)
    text: str = Field(min_length=2, max_length=2500)


class HumanReview(Rev):
    criterion_index: int = Field(ge=0, le=7)
    answer_digest: str = Field(pattern=r'^[a-f0-9]{64}$')
    finding: Literal['candidate_statement', 'not_documented', 'follow_up']
    evidence_quote: str = Field(default='', max_length=500)
    rationale: str = Field(min_length=25, max_length=900)
    confirm_human_fairness_and_job_evidence_review: bool = False


class CompleteReview(Rev):
    note: str = Field(min_length=20, max_length=1200)
    confirm_human_review_only_no_automated_hiring: bool = False


class Speak(Strict):
    criterion_index: int = Field(ge=0, le=7)
    confirm_optional_local_speech: bool = False


def canonical(value):
    try:
        if str(UUID(value)) != value:
            raise ValueError()
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(404, 'Canonical interview identifier required') from None
    return value


def scope(wid, request, db, ctx):
    canonical(wid)
    if ctx['session'].selected_workspace_id != wid:
        raise HTTPException(409, 'Selected company changed')
    _scope_headers(request, ctx['session'], required=True)
    company_context(request, db, ctx, wid, require_owner=True)


def commit(db, op):
    try:
        result = op()
        db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except (IntegrityError, OperationalError, DataError):
        db.rollback()
        raise HTTPException(409, 'Interview concurrency conflict; refresh and retry') from None


def guest_token(request):
    raw = request.headers.get('X-Interview-Token', '')
    if not svc.TOKEN.fullmatch(raw):
        raise HTTPException(401, 'Invalid or expired interview access')
    return raw


@owner_router.get('')
def dashboard(workspace_id: str, request: Request, ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    return svc.owner_dashboard(db, workspace_id, ctx['user'].id)


@owner_router.get('/history')
def history(workspace_id: str, request: Request, ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    return svc.history(db, workspace_id, ctx['user'].id)


@owner_router.post('', status_code=201)
def create(workspace_id: str, request: Request, body: NewInterview=Depends(bounded(NewInterview)),
           ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx)
    canonical(body.job_id); canonical(body.application_id)
    info = body.model_dump()
    key, job_id, app_id = (info.pop(k) for k in ('request_key', 'job_id', 'application_id'))
    return commit(db, lambda: svc.create(db, workspace_id, ctx['user'].id, key, job_id, app_id, info))


@owner_router.get('/{interview_id}')
def detail(workspace_id: str, interview_id: str, request: Request,
           ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx); canonical(interview_id)
    return svc.owner_detail(db, workspace_id, ctx['user'].id, interview_id)


@owner_router.post('/{interview_id}/invite')
def invite(workspace_id: str, interview_id: str, request: Request,
           body: Invite=Depends(bounded(Invite)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx); canonical(interview_id)
    return commit(db, lambda: svc.invite(db, workspace_id, ctx['user'].id,
                  interview_id, body.revision, body.confirm_manual_delivery_only))


@owner_router.post('/{interview_id}/revoke')
def revoke(workspace_id: str, interview_id: str, request: Request,
           body: Note=Depends(bounded(Note)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx); canonical(interview_id)
    return commit(db, lambda: svc.revoke(db, workspace_id, ctx['user'].id,
                  interview_id, body.revision, body.reason))


@owner_router.post('/{interview_id}/reschedule')
def reschedule(workspace_id: str, interview_id: str, request: Request,
           body: Reschedule=Depends(bounded(Reschedule)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx); canonical(interview_id)
    info = body.model_dump(); revision = info.pop('revision')
    return commit(db, lambda: svc.reschedule(db, workspace_id, ctx['user'].id, interview_id, revision, info))


@owner_router.post('/{interview_id}/cancel')
def cancel(workspace_id: str, interview_id: str, request: Request,
           body: Note=Depends(bounded(Note)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx); canonical(interview_id)
    return commit(db, lambda: svc.cancel(db, workspace_id, ctx['user'].id,
                  interview_id, body.revision, body.reason))


@owner_router.post('/{interview_id}/review')
def review(workspace_id: str, interview_id: str, request: Request,
           body: HumanReview=Depends(bounded(HumanReview)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx); canonical(interview_id)
    return commit(db, lambda: svc.review(db, workspace_id, ctx['user'].id, interview_id,
                  body.revision, body.criterion_index, body.answer_digest, body.finding,
                  body.evidence_quote, body.rationale, body.confirm_human_fairness_and_job_evidence_review))


@owner_router.post('/{interview_id}/complete-review')
def complete_review(workspace_id: str, interview_id: str, request: Request,
           body: CompleteReview=Depends(bounded(CompleteReview)), ctx=Depends(authenticated), db=Depends(get_db)):
    scope(workspace_id, request, db, ctx); canonical(interview_id)
    return commit(db, lambda: svc.close_review(db, workspace_id, ctx['user'].id,
                  interview_id, body.revision, body.note, body.confirm_human_review_only_no_automated_hiring))


@guest_router.get('')
def guest_preview(request: Request, db=Depends(get_db)):
    return svc.guest_view(svc.guest(db, guest_token(request)))


@guest_router.get('/capabilities')
def guest_capabilities(request: Request, db=Depends(get_db)):
    svc.guest(db, guest_token(request))
    return voice.capabilities()


@guest_router.post('/consent')
def consent(request: Request, body: Consent=Depends(bounded(Consent)), db=Depends(get_db)):
    token = guest_token(request)
    return commit(db, lambda: svc.start(db, token, body.revision, body.accepted,
                  body.exact_privacy_notice_ref, body.acknowledge_machine_facilitated_interview,
                  body.acknowledge_written_transcript_human_review,
                  body.acknowledge_accessible_text_and_human_alternative))


@guest_router.post('/answers')
def answer(request: Request, body: Answer=Depends(bounded(Answer)), db=Depends(get_db)):
    token = guest_token(request)
    return commit(db, lambda: svc.answer(db, token, body.revision, body.criterion_index,
                  body.text, body.request_key, body.origin))


@guest_router.post('/edit')
def edit(request: Request, body: Edit=Depends(bounded(Edit)), db=Depends(get_db)):
    token = guest_token(request)
    return commit(db, lambda: svc.edit(db, token, body.revision, body.criterion_index, body.text))


@guest_router.post('/submit')
def submit(request: Request, body: Rev=Depends(bounded(Rev)), db=Depends(get_db)):
    token = guest_token(request)
    return commit(db, lambda: svc.submit(db, token, body.revision))


@guest_router.post('/withdraw')
def withdraw(request: Request, body: Rev=Depends(bounded(Rev)), db=Depends(get_db)):
    token = guest_token(request)
    return commit(db, lambda: svc.guest_exit(db, token, body.revision, 'withdraw'))


@guest_router.post('/request-human')
def human(request: Request, body: Rev=Depends(bounded(Rev)), db=Depends(get_db)):
    token = guest_token(request)
    return commit(db, lambda: svc.guest_exit(db, token, body.revision, 'human_requested'))


@guest_router.post('/speak')
async def speak(request: Request, body: Speak=Depends(bounded(Speak)), db=Depends(get_db)):
    token = guest_token(request)
    if not body.confirm_optional_local_speech or request.headers.get('X-Interview-Voice-Consent') != 'local-processing':
        raise HTTPException(403, 'Explicit optional local speech consent required')
    if not voice.tts_config():
        raise HTTPException(503, 'Local speech synthesis is not configured; use text')
    if not SPEECH_SLOTS.acquire(False):
        raise HTTPException(429, 'Local speech resources busy; use text')
    try:
        # Reject invalid indices BEFORE committing a metered local speech attempt.
        current_session = svc.guest(db, token)
        if (current_session.status != 'in_progress' or
                body.criterion_index >= len(current_session.spec['questions'])):
            raise HTTPException(409, 'Only approved active interview questions can be spoken')
        session = commit(db, lambda: svc.mark_voice(db, token))
        question = session.spec['questions'][body.criterion_index]['prompt']
        try:
            wav = await run_in_threadpool(voice.synthesize, question)
        except voice.VoiceError:
            raise HTTPException(503, 'Local speech synthesis failed; use text') from None
        db.expire_all()
        svc.guest(db, token)  # discard audio if candidate token revoked meanwhile
        return {'audio_wav_b64': base64.b64encode(wav).decode('ascii'), 'raw_audio_saved': False}
    finally:
        SPEECH_SLOTS.release()


@guest_router.post('/transcribe')
async def transcribe(request: Request, db=Depends(get_db)):
    token = guest_token(request)
    if request.headers.get('X-Interview-Voice-Consent') != 'local-processing':
        raise HTTPException(403, 'Explicit optional local speech consent required')
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'audio/wav':
        raise HTTPException(415, 'Only canonical PCM16 mono WAV is supported')
    config = voice.stt_config()
    if not config:
        raise HTTPException(503, 'Local speech recognition is not configured; use text')
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > voice.MAX_AUDIO:
            raise HTTPException(413, 'Local audio input exceeds limit')
        raw.extend(chunk)
    try:
        voice.validate_wav(bytes(raw))
    except voice.VoiceError:
        raise HTTPException(422, 'Invalid bounded PCM16 audio; use text') from None
    if not SPEECH_SLOTS.acquire(False):
        raise HTTPException(429, 'Local speech resources busy; use text')
    try:
        commit(db, lambda: svc.mark_voice(db, token))
        try:
            recognized = await run_in_threadpool(voice.transcribe, bytes(raw), config)
        except voice.VoiceError:
            raise HTTPException(503, 'Local speech recognition failed; use text') from None
        db.expire_all()
        svc.guest(db, token)
        # Draft transcript is NOT automatically stored. Candidate must review and submit.
        return {'draft_text': recognized, 'requires_candidate_edit_and_submit': True,
                'raw_audio_saved': False, 'external_speech_service': False}
    finally:
        SPEECH_SLOTS.release()
