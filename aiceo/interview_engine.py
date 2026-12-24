"""Milestone 53: bounded, disclosed, company-isolated structured interview service.

This is a deterministic human-approved question flow, not an AI candidate-ranking or
hiring model. Guest bearer tokens are generated once, stored hashed and revocable.
Consent is separate from optional local-only speech processing. Audio is never stored.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import urlsplit
from fastapi import HTTPException
from sqlalchemy import select
from . import models as m
from . import recruitment as rec
from .workflows import canonical_hash
from .corporate_finance import authority

MAX_SESSIONS, MAX_RECEIPTS, MAX_VOICE = 350, 19000, 32
FINAL = {'submitted', 'reviewed', 'cancelled', 'withdrawn', 'human_requested', 'erased', 'superseded', 'restricted'}
BLOCKED = {'cancelled', 'withdrawn', 'human_requested', 'erased', 'superseded', 'restricted'}
TOKEN = re.compile(r'[A-Za-z0-9_-]{40,140}\Z')


def fail(code, message):
    raise HTTPException(code, message)


def utc(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def iso(value):
    return utc(value).isoformat() if isinstance(value, datetime) else value


def fields(obj):
    return {col.name: iso(v) if isinstance((v := getattr(obj, col.name)), datetime) else v
            for col in obj.__table__.columns}


def sessions(db, wid):
    rows = db.scalars(select(m.InterviewSession).where(m.InterviewSession.workspace_id == wid)
                      .limit(MAX_SESSIONS + 1)).all()
    if len(rows) > MAX_SESSIONS:
        fail(409, 'Interview capacity reached; review privacy retention and cleanup')
    return rows


def item(db, wid, iid):
    row = db.get(m.InterviewSession, iid, populate_existing=True)
    if row is None or row.workspace_id != wid:
        fail(404, 'Interview not found in selected company')
    return row


def integrity(db, wid, owner, *, lock=False):
    authority(db, wid, owner, lock=lock)
    receipts = db.scalars(select(m.InterviewReceipt).where(m.InterviewReceipt.workspace_id == wid)
                          .limit(MAX_RECEIPTS + 1)).all()
    if len(receipts) > MAX_RECEIPTS:
        fail(409, 'Interview audit capacity reached')
    previous, seen = None, {}
    for ordinal, r in enumerate(sorted(receipts, key=lambda x: x.seq), 1):
        envelope = {'workspace_id': wid, 'actor_id': r.actor_id, 'actor_kind': r.actor_kind,
                    'seq': r.seq, 'event': r.event, 'payload': r.payload,
                    'previous_digest': r.previous_digest, 'at': iso(r.created_at)}
        if r.seq != ordinal or r.previous_digest != previous or r.digest != canonical_hash(envelope):
            fail(409, 'Interview audit chain integrity mismatch')
        if r.actor_kind not in ('owner', 'candidate_token', 'privacy_sync'):
            fail(409, 'Interview audit actor invalid')
        p = r.payload
        if set(p) != {'id', 'hash'} or not isinstance(p['id'], str) or not re.fullmatch('[a-f0-9]{64}', str(p['hash'])):
            fail(409, 'Interview audit receipt payload invalid')
        seen[p['id']] = p['hash']
        previous = r.digest
    for s in sessions(db, wid):
        if seen.get(s.id) != canonical_hash(fields(s)):
            fail(409, 'Interview data differs from audited snapshot')
    return len(receipts), previous


def append(db, wid, actor, count, previous, event, session, kind='owner'):
    if count >= MAX_RECEIPTS:
        fail(409, 'Interview audit register full')
    db.flush()
    at = m.now()
    payload = {'id': session.id, 'hash': canonical_hash(fields(session))}
    envelope = {'workspace_id': wid, 'actor_id': actor, 'actor_kind': kind,
                'seq': count + 1, 'event': event, 'payload': payload,
                'previous_digest': previous, 'at': iso(at)}
    db.add(m.InterviewReceipt(workspace_id=wid, actor_id=actor, actor_kind=kind,
                              seq=count + 1, event=event, payload=payload,
                              previous_digest=previous, digest=canonical_hash(envelope), created_at=at))


def revise(s):
    s.revision += 1
    s.updated_at = m.now()


def current(s, revision):
    if s.revision != revision:
        fail(409, 'Interview revision changed; refresh the current evidence and retry')


def eligible(db, s, *, candidate=False):
    a = rec.item(db, m.RecruitmentApplication, s.workspace_id, s.application_id)
    j = rec.item(db, m.RecruitmentJob, s.workspace_id, s.job_id)
    if a.job_id != j.id or a.erased_at or a.processing_restricted or m.now() >= utc(a.retention_until):
        fail(409, 'Candidate is erased, restricted or past retention; interview processing unavailable')
    if a.status in rec.FINAL or j.status != 'approved':
        fail(409, 'Hiring application or approved vacancy no longer permits interviews')
    if canonical_hash(j.spec) != j.content_digest or s.spec['job_digest'] != j.content_digest:
        fail(409, 'Approved job criteria changed; session requires new review')
    # The recruitment register is authoritative for application status and rights.
    return a, j


def spec_check(data, job):
    if not job or job.status != 'approved':
        fail(409, 'Only approved active vacancies are eligible')
    try:
        scheduled = datetime.fromisoformat(data['scheduled_at'].replace('Z', '+00:00'))
    except (ValueError, TypeError):
        fail(422, 'Schedule must be ISO 8601 with a timezone offset')
    if scheduled.tzinfo is None or scheduled.utcoffset() is None:
        fail(422, 'Schedule requires an explicit timezone offset')
    scheduled = utc(scheduled)
    if not m.now() + timedelta(minutes=5) <= scheduled <= m.now() + timedelta(days=60):
        fail(422, 'Schedule must be between five minutes and 60 days in the future')
    try:
        zone = ZoneInfo(data['timezone'])
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        fail(422, 'Valid IANA scheduling timezone required')
    local = scheduled.astimezone(zone)
    if data['local_time_confirmation'] != local.strftime('%Y-%m-%d %H:%M'):
        fail(422, 'Confirmed wall-clock time does not match timezone and ISO instant')
    try:
        notice = urlsplit(data['privacy_notice_url'])
        if (notice.scheme != 'https' or not notice.hostname or notice.username or notice.password or
                notice.fragment or any(ord(x) < 33 for x in data['privacy_notice_url'])):
            raise ValueError()
    except ValueError:
        fail(422, 'Owner-reviewed public HTTPS privacy notice URL required')
    questions = data['questions']
    if len(questions) != len(job.spec['criteria']):
        fail(422, 'Every reviewed job criterion must have exactly one question')
    indexes = [q['criterion_index'] for q in questions]
    if sorted(indexes) != list(range(len(questions))) or len(set(indexes)) != len(questions):
        fail(422, 'Questions must have one unique index per reviewed criterion')
    for q in questions:
        if rec.SENSITIVE_CRITERIA.search(q['prompt']):
            fail(422, 'Question mentions a protected characteristic')
    if not data['confirm_owner_job_related_questions_and_notice_review']:
        fail(409, 'Owner must review exact job-related questions, privacy notice and accessibility')
    return {'scheduled_at': iso(scheduled), 'timezone': data['timezone'],
            'local_time': data['local_time_confirmation'], 'duration_minutes': data['duration_minutes'],
            'questions': sorted(questions, key=lambda q: q['criterion_index']),
            'job_digest': job.content_digest, 'privacy_notice_ref': job.spec['privacy_notice_ref'],
            'privacy_notice_url': data['privacy_notice_url'],
            'mode': 'disclosed_scripted_interview_text_with_optional_local_speech',
            'automated_decisions': False, 'audio_recording': False}


def summary(s):
    return {'id': s.id, 'application_id': s.application_id, 'job_id': s.job_id,
            'status': s.status, 'revision': s.revision, 'spec': s.spec,
            'spec_digest': s.spec_digest, 'consent_accepted': bool(s.consent.get('accepted')),
            'answer_count': len(s.answers), 'review_count': len(s.reviews),
            'reviewed_at': iso(s.reviewed_at), 'access_expires_at': iso(s.access_expires_at),
            'has_active_access': bool(s.access_token_hash and s.access_expires_at and utc(s.access_expires_at) > m.now()),
            'created_at': iso(s.created_at), 'updated_at': iso(s.updated_at),
            'external_invitation_delivered': False, 'verified_candidate_identity': False,
            'automated_hiring': False, 'automated_ranking': False}


def private(s):
    return {**summary(s), 'consent': s.consent, 'answers': s.answers, 'reviews': s.reviews,
            'voice_requests': s.voice_requests, 'closed_at': iso(s.closed_at),
            'no_audio_stored': True, 'review_not_a_hiring_decision': True}


def create(db, wid, actor, key, job_id, app_id, data):
    rec.integrity(db, wid, actor)
    count, prev = integrity(db, wid, actor, lock=True)
    job = rec.item(db, m.RecruitmentJob, wid, job_id)
    a = rec.item(db, m.RecruitmentApplication, wid, app_id)
    if a.job_id != job_id:
        fail(409, 'Applicant must belong to selected job')
    rec.active(a)
    if a.status in rec.FINAL:
        fail(409, 'Only active applicants may be scheduled')
    spec = spec_check(data, job)
    if utc(a.retention_until) <= datetime.fromisoformat(spec['scheduled_at']) + timedelta(hours=2):
        fail(409, 'Applicant retention expires before the planned interview')
    rows = sessions(db, wid)
    previous = next((r for r in rows if r.request_key == key), None)
    if previous:
        if previous.application_id != app_id or previous.job_id != job_id or previous.spec != spec:
            fail(409, 'Interview request key already used with different content')
        return summary(previous)
    if len(rows) >= MAX_SESSIONS or sum(s.application_id == app_id and s.status not in BLOCKED for s in rows) >= 3:
        fail(409, 'Interview session capacity reached for this applicant')
    s = m.InterviewSession(workspace_id=wid, job_id=job_id, application_id=app_id,
                           owner_id=actor, request_key=key, spec=spec,
                           spec_digest=canonical_hash(spec), status='scheduled',
                           consent={'accepted': False, 'accepted_at': None,
                                    'recording': False, 'transcript_use': 'human review only'},
                           answers=[], reviews=[], voice_requests=0)
    db.add(s)
    append(db, wid, actor, count, prev, 'interview.owner_scheduled', s)
    return summary(s)


def invite(db, wid, actor, iid, revision, confirmed):
    count, prev = integrity(db, wid, actor, lock=True)
    s = item(db, wid, iid)
    current(s, revision)
    eligible(db, s)
    if s.status != 'scheduled' or s.consent.get('accepted'):
        fail(409, 'Only unstarted scheduled interviews can issue or rotate access')
    if not confirmed:
        fail(409, 'Owner must personally transmit access; no delivery occurs in AI-CEO')
    token = secrets.token_urlsafe(36)
    expires = min(m.now() + timedelta(days=7),
                  datetime.fromisoformat(s.spec['scheduled_at']) + timedelta(hours=48),
                  utc(rec.item(db, m.RecruitmentApplication, wid, s.application_id).retention_until))
    if expires < m.now() + timedelta(minutes=5):
        fail(409, 'Interview cannot issue an expired guest invitation')
    s.access_token_hash = hashlib.sha256(token.encode()).hexdigest()
    s.access_expires_at = expires
    revise(s)
    append(db, wid, actor, count, prev, 'interview.owner_rotated_access', s)
    return {**summary(s), 'one_time_access_token': token, 'token_returned_once': True,
            'manual_delivery_required': True, 'must_use_fragment_not_query': True}


def revoke(db, wid, actor, iid, revision, reason):
    count, prev = integrity(db, wid, actor, lock=True)
    s = item(db, wid, iid)
    current(s, revision)
    if not s.access_token_hash:
        fail(409, 'Access already revoked')
    if not reason.strip():
        fail(422, 'Owner revocation reason required')
    s.access_token_hash = None
    s.access_expires_at = None
    revise(s)
    append(db, wid, actor, count, prev, 'interview.owner_revoked_access', s)
    return summary(s)


def cancel(db, wid, actor, iid, revision, reason):
    count, prev = integrity(db, wid, actor, lock=True)
    s = item(db, wid, iid)
    current(s, revision)
    if s.status not in ('scheduled', 'in_progress', 'submitted'):
        fail(409, 'Interview cannot be cancelled from its current stage')
    if not reason.strip():
        fail(422, 'Owner cancellation reason required')
    s.status, s.access_token_hash, s.access_expires_at = 'cancelled', None, None
    s.closed_at = m.now()
    revise(s)
    append(db, wid, actor, count, prev, 'interview.owner_cancelled', s)
    return summary(s)


def guest(db, token, *, lock=False):
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        fail(401, 'Invalid or expired interview access')
    digest = hashlib.sha256(token.encode()).hexdigest()
    s = db.scalar(select(m.InterviewSession).where(m.InterviewSession.access_token_hash == digest)
                  .execution_options(populate_existing=True))
    if not s or not s.access_token_hash or not hmac.compare_digest(s.access_token_hash, digest):
        fail(401, 'Invalid or expired interview access')
    if not s.access_expires_at or utc(s.access_expires_at) <= m.now():
        fail(401, 'Invalid or expired interview access')
    if s.status in BLOCKED:
        fail(410, 'Interview session is unavailable')
    # Owner membership and company active state are rechecked every time, including guests.
    integrity(db, s.workspace_id, s.owner_id, lock=lock)
    eligible(db, s, candidate=True)
    return s


def guest_view(s):
    # Never disclose CV, candidate identity, contact, assessment, other applicants,
    # owner identity, application UUID, internal notes or token to guest portal.
    result = {'status': s.status, 'revision': s.revision, 'scheduled_at': s.spec['scheduled_at'],
              'timezone': s.spec['timezone'], 'local_time': s.spec['local_time'],
              'duration_minutes': s.spec['duration_minutes'], 'questions': s.spec['questions'],
              'privacy_notice_ref': s.spec['privacy_notice_ref'],
              'privacy_notice_url': s.spec['privacy_notice_url'],
              'disclosure': 'AI-CEO facilitates a scripted, automated question flow. Human reviewers see written answers; no automated candidate scoring, ranking, hiring or emotion analysis. Optional local speech processing needs separate permission, and audio is not saved. You may instead request a human-led interview. Withdrawal clears the active interview transcript, but recruitment intake and backups require separate privacy procedures.',
              'consent_accepted': bool(s.consent.get('accepted')), 'transcript': s.answers if s.consent.get('accepted') else [],
              'audio_not_stored': True, 'voice_optional_local_only': True,
              'audio_processing_disclosure': 'Optional explicit local speech conversion, no raw-audio retention',
              'candidate_can_request_human': True, 'not_a_hiring_decision': True,
              'automated_ranking': False, 'automated_scoring': False,
              'external_calendar_or_email': False}
    return result


def start(db, token, revision, accepted, notice, ai_disclosed, transcription, alternative):
    s = guest(db, token, lock=True)
    current(s, revision)
    if s.status != 'scheduled':
        fail(409, 'Consent cannot be changed after starting the interview')
    scheduled = datetime.fromisoformat(s.spec['scheduled_at'])
    if not scheduled - timedelta(minutes=15) <= m.now() <= scheduled + timedelta(hours=48):
        fail(409, 'Interview is not within its scheduled access window')
    if not all((accepted, ai_disclosed, transcription, alternative)) or notice != s.spec['privacy_notice_ref']:
        fail(403, 'Informed voluntary consent and the approved exact notice are required')
    count, prev = integrity(db, s.workspace_id, s.owner_id)
    s.consent = {'accepted': True, 'accepted_at': iso(m.now()),
                 'privacy_notice_ref': notice, 'machine_facilitated_disclosed': True,
                 'transcript_for_human_review': True, 'text_alternative_disclosed': True,
                 'recording': False, 'audio_retained': False, 'external_provider': False}
    s.status = 'in_progress'
    revise(s)
    append(db, s.workspace_id, None, count, prev, 'interview.candidate_consented', s, 'candidate_token')
    return guest_view(s)


def answer(db, token, revision, question_index, response, request_key, origin='text'):
    s = guest(db, token, lock=True)
    if not s.consent.get('accepted') or s.status != 'in_progress':
        fail(409, 'Explicit consent and an active interview are required')
    # Exact replay is idempotent even if the request revision is stale; changes cannot replay.
    same = next((x for x in s.answers if x['request_key'] == request_key), None)
    if same:
        if same['criterion_index'] == question_index and same['text'] == response and same['origin'] == origin:
            return guest_view(s)
        fail(409, 'Question request key reused for different content')
    current(s, revision)
    if question_index != len(s.answers):
        fail(409, 'Questions must be answered in approved order once')
    if len(response.strip()) < 2 or len(response) > 2500:
        fail(422, 'Answer must contain 2–2500 characters')
    count, prev = integrity(db, s.workspace_id, s.owner_id)
    s.answers = [*s.answers, {'criterion_index': question_index, 'text': response.strip(),
                                'digest': canonical_hash({'text': response.strip()}), 'origin': origin,
                                'request_key': request_key, 'submitted_at': iso(m.now())}]
    revise(s)
    append(db, s.workspace_id, None, count, prev, 'interview.candidate_answered', s, 'candidate_token')
    return guest_view(s)


def edit(db, token, revision, question_index, response):
    s = guest(db, token, lock=True)
    current(s, revision)
    if s.status != 'in_progress' or not s.consent.get('accepted'):
        fail(409, 'Only in-progress consenting candidates can edit answers')
    if question_index >= len(s.answers) or len(response.strip()) < 2 or len(response) > 2500:
        fail(422, 'A prior answer and bounded corrected text are required')
    count, prev = integrity(db, s.workspace_id, s.owner_id)
    amended = [dict(x) for x in s.answers]
    amended[question_index] = {**amended[question_index], 'text': response.strip(),
                               'digest': canonical_hash({'text': response.strip()}), 'origin': 'candidate_edited',
                               'submitted_at': iso(m.now())}
    s.answers = amended
    s.reviews = []
    revise(s)
    append(db, s.workspace_id, None, count, prev, 'interview.candidate_corrected_answer', s, 'candidate_token')
    return guest_view(s)


def submit(db, token, revision):
    s = guest(db, token, lock=True)
    current(s, revision)
    if s.status != 'in_progress' or len(s.answers) != len(s.spec['questions']):
        fail(409, 'All reviewed questions must be answered before submission')
    count, prev = integrity(db, s.workspace_id, s.owner_id)
    s.status, s.closed_at = 'submitted', m.now()
    s.access_token_hash, s.access_expires_at = None, None
    revise(s)
    append(db, s.workspace_id, None, count, prev, 'interview.candidate_submitted', s, 'candidate_token')
    return {'submitted': True, 'transcript_saved_for_human_review': True, 'no_automatic_decision': True}


def guest_exit(db, token, revision, kind):
    s = guest(db, token, lock=True)
    current(s, revision)
    if s.status not in ('scheduled', 'in_progress'):
        fail(409, 'Only an unfinished interview can be withdrawn or changed to human-led')
    count, prev = integrity(db, s.workspace_id, s.owner_id)
    if kind == 'withdraw':
        s.status, s.answers, s.reviews = 'withdrawn', [], []
        s.consent = {'accepted': False, 'withdrawn_at': iso(m.now())}
    else:
        s.status, s.answers, s.reviews = 'human_requested', [], []
        s.consent = {'accepted': False, 'human_alternative_requested_at': iso(m.now())}
    s.closed_at = m.now()
    s.access_token_hash, s.access_expires_at = None, None
    revise(s)
    append(db, s.workspace_id, None, count, prev, 'interview.candidate_' + kind, s, 'candidate_token')
    return {'status': s.status, 'access_revoked': True, 'no_automatic_employment_decision': True}


def review(db, wid, actor, iid, revision, index, digest, finding, quote, rationale, confirm):
    count, prev = integrity(db, wid, actor, lock=True)
    s = item(db, wid, iid)
    current(s, revision)
    eligible(db, s)
    if s.status != 'submitted' or index not in range(len(s.answers)):
        fail(409, 'A completed consenting candidate transcript is required')
    if not confirm:
        fail(409, 'Explicit individual human evidence and fairness review is required')
    ans = s.answers[index]
    if digest != ans['digest']:
        fail(409, 'Candidate transcript changed since review')
    if finding == 'candidate_statement' and (not quote or quote.casefold() not in ans['text'].casefold()):
        fail(422, 'Evidence must be an exact candidate-authored answer substring')
    if finding != 'candidate_statement' and quote:
        fail(422, 'Unverified or follow-up finding cannot include an asserted evidence quote')
    older = [x for x in s.reviews if x['criterion_index'] != index]
    s.reviews = sorted([*older, {'criterion_index': index, 'answer_digest': digest,
                                 'finding': finding, 'evidence_quote': quote, 'rationale': rationale,
                                 'reviewed_by': actor, 'reviewed_at': iso(m.now()),
                                 'candidate_statement_not_independent_proof': True}], key=lambda x: x['criterion_index'])
    revise(s)
    append(db, wid, actor, count, prev, 'interview.owner_reviewed_answer', s)
    return private(s)


def close_review(db, wid, actor, iid, revision, note, confirm):
    count, prev = integrity(db, wid, actor, lock=True)
    s = item(db, wid, iid)
    current(s, revision)
    eligible(db, s)
    if s.status != 'submitted' or {r['criterion_index'] for r in s.reviews} != set(range(len(s.answers))):
        fail(409, 'Each job-related answer needs current individual human review')
    if any(s.answers[r['criterion_index']]['digest'] != r['answer_digest'] for r in s.reviews):
        fail(409, 'Transcript evidence changed after review')
    if not confirm or len(note.strip()) < 20:
        fail(409, 'Explicit human fair-evidence review and a substantive note are required')
    s.status, s.reviewed_at = 'reviewed', m.now()
    revise(s)
    append(db, wid, actor, count, prev, 'interview.owner_completed_human_evidence_review', s)
    return private(s)


def mark_voice(db, token):
    s = guest(db, token, lock=True)
    if s.status != 'in_progress' or not s.consent.get('accepted'):
        fail(403, 'Interview consent required before optional voice processing')
    if s.voice_requests >= MAX_VOICE:
        fail(429, 'Optional local speech operation limit reached; text remains available')
    count, prev = integrity(db, s.workspace_id, s.owner_id)
    s.voice_requests += 1
    revise(s)
    append(db, s.workspace_id, None, count, prev, 'interview.candidate_requested_local_speech', s, 'candidate_token')
    return s


def redact(s, status):
    # Only active app-specific interview data is erased; backups and external copies
    # remain separately actionable. Audit payloads contain hashes, never PII text.
    s.answers = []
    s.reviews = []
    s.consent = {'accepted': False, 'active_interview_data_erased': True}
    s.access_token_hash = None
    s.access_expires_at = None
    s.status = status
    s.voice_requests = 0
    s.closed_at = m.now()
    s.reviewed_at = None
    revise(s)


def privacy_sync(db, wid, actor, app_id, reason):
    """Called in same transaction as recruitment rights changes; never separately commits."""
    count, previous = integrity(db, wid, actor, lock=True)
    rows = [s for s in sessions(db, wid) if s.application_id == app_id and
            (s.status not in ('erased', 'superseded', 'restricted') or
             (reason == 'erase' and s.status != 'erased'))]
    for s in rows:
        redact(s, {'erase': 'erased', 'rectify': 'superseded', 'restrict': 'restricted'}[reason])
        append(db, wid, actor, count, previous, 'interview.privacy_' + reason, s, 'privacy_sync')
        count += 1
        # Updates chained within same transaction; append inserts but previous must
        # reflect the receipt just appended (avoid reading uncommitted order ambiguity).
        receipt = db.scalar(select(m.InterviewReceipt).where(m.InterviewReceipt.workspace_id == wid,
                             m.InterviewReceipt.seq == count))
        previous = receipt.digest
    return len(rows)


def owner_dashboard(db, wid, actor):
    count, head = integrity(db, wid, actor)
    rows = sorted(sessions(db, wid), key=lambda x: utc(x.created_at), reverse=True)
    return {'company_id': wid, 'interviews': [summary(r) for r in rows],
            'reports': {'total': len(rows), 'scheduled': sum(x.status == 'scheduled' for x in rows),
                        'submitted': sum(x.status == 'submitted' for x in rows),
                        'human_reviewed': sum(x.status == 'reviewed' for x in rows),
                        'human_alternative_requested': sum(x.status == 'human_requested' for x in rows),
                        'withdrawn_or_erased': sum(x.status in ('withdrawn', 'erased') for x in rows),
                        'audio_recordings': 0, 'auto_hiring': False},
            'audit': {'count': count, 'head': head}}


def owner_detail(db, wid, actor, iid):
    integrity(db, wid, actor)
    return private(item(db, wid, iid))


def history(db, wid, actor):
    count, head = integrity(db, wid, actor)
    rows = db.scalars(select(m.InterviewReceipt).where(m.InterviewReceipt.workspace_id == wid)
                      .order_by(m.InterviewReceipt.seq).limit(MAX_RECEIPTS)).all()
    return {'count': count, 'head': head, 'receipts': [fields(x) for x in rows],
            'candidate_text_in_receipts': False, 'external_notarization': False}


def reschedule(db, wid, actor, iid, revision, data):
    count, prev = integrity(db, wid, actor, lock=True)
    s = item(db, wid, iid)
    current(s, revision)
    eligible(db, s)
    if s.status != 'scheduled' or s.consent.get('accepted'):
        fail(409, 'Only unstarted interviews may be rescheduled')
    job = rec.item(db, m.RecruitmentJob, wid, s.job_id)
    updated = spec_check(data, job)
    a = rec.item(db, m.RecruitmentApplication, wid, s.application_id)
    if utc(a.retention_until) <= datetime.fromisoformat(updated['scheduled_at']) + timedelta(hours=2):
        fail(409, 'Applicant retention expires before the planned interview')
    if updated == s.spec:
        fail(409, 'New interview schedule must differ from the current plan')
    s.spec, s.spec_digest = updated, canonical_hash(updated)
    s.access_token_hash, s.access_expires_at = None, None
    revise(s)
    append(db, wid, actor, count, prev, 'interview.owner_rescheduled_revoked_access', s)
    return summary(s)


def subject_export(db, wid, actor, app_id):
    integrity(db, wid, actor)
    return [private(s) for s in sessions(db, wid) if s.application_id == app_id]
