"""Reviewed, bounded metadata exports; never a database dump or backup.

Columns are positively allowlisted. Private execution summaries belong to the
requesting owner. Secrets, environment names and authored bodies have no export
path. Inconsistent provenance and exceeded bounds reject the whole snapshot.
"""
import json

from sqlalchemy import select

from . import company_engine as companies
from . import models as m
from .workflows import canonical_hash


LIMITS = {'max_rows_per_section': 1000, 'max_total_rows': 5000, 'max_bytes': 2_000_000}
EXCLUSIONS = [
    'Passwords, sessions, invitation tokens and token hashes',
    'Secret values, environment variable names, credentials and external bindings',
    'Provider endpoint URLs, prompts, instructions, model outputs and error bodies',
    'Conversation messages, channel payloads and other private authored bodies',
    'Source trees, file bytes, artifact contents and knowledge document text',
    'Private records initiated by other owners and runs with ambiguous legacy ownership',
    'Unlisted tables and raw audit or receipt payloads',
]


def _rows(db, query, label, counts):
    rows = db.scalars(query.limit(LIMITS['max_rows_per_section'] + 1)).all()
    if len(rows) > LIMITS['max_rows_per_section']:
        companies.fail(413, 'Export row bound exceeded for ' + label)
    counts[label] = len(rows)
    if sum(counts.values()) > LIMITS['max_total_rows']:
        companies.fail(413, 'Export total row bound exceeded')
    return rows


def _fields(row, names):
    out = {}
    for name in names:
        if hasattr(row, name):
            value = getattr(row, name)
            out[name] = companies.iso(value) if name.endswith('_at') or name in ('deadline', 'expires_at') else value
    return out


def _provenance(db, w, row, actor_id=None, seen=None):
    """Follow declared resource FKs; a matching outer workspace is insufficient."""
    seen = set() if seen is None else seen
    mapper = row.__mapper__
    identity = (mapper.local_table.name, tuple(getattr(row, c.key) for c in mapper.primary_key))
    if identity in seen:
        return
    if len(seen) >= 64:
        companies.fail(413, 'Export provenance depth exceeded')
    seen.add(identity)
    if hasattr(row, 'workspace_id') and row.workspace_id != w.id:
        companies.fail(409, 'Export resource provenance requires inspection')
    if actor_id and hasattr(row, 'actor_id') and row.actor_id is not None and row.actor_id != actor_id:
        companies.fail(409, 'Export private owner provenance requires inspection')
    mapped = {item.local_table.name: item.class_ for item in m.Base.registry.mappers}
    for column in mapper.columns:
        reference = getattr(row, column.key)
        if reference is None:
            continue
        for key in column.foreign_keys:
            cls = mapped.get(key.column.table.name)
            # Users are shared identities, and Workspace is the validated root.
            if cls in (None, m.User, m.Workspace):
                continue
            parent = db.get(cls, reference)
            if parent is None:
                companies.fail(409, 'Export resource provenance requires inspection')
            _provenance(db, w, parent, actor_id, seen)


def snapshot(db, w, actor_id):
    counts = {}
    receipts = companies.verify_receipts(db, w)
    if len(receipts) > LIMITS['max_rows_per_section']:
        companies.fail(413, 'Export row bound exceeded for company_receipts')
    counts['company_receipts'] = len(receipts)
    member_rows = companies.members(db, w.id)
    counts['members'] = len(member_rows)
    sections = {}
    public = (
        ('projects', m.Project, ('id', 'name', 'kind', 'budget_micro_usd', 'held_micro_usd', 'spent_micro_usd', 'created_at')),
        ('agents', m.Agent, ('id', 'name', 'enabled', 'created_at')),
        ('providers', m.Provider, ('id', 'name', 'category', 'model', 'input_micro_per_million',
                                 'output_micro_per_million', 'pricing_confirmed', 'enabled', 'created_at')),
    )
    for label, cls, fields in public:
        rows = _rows(db, select(cls).where(cls.workspace_id == w.id).order_by(cls.id), label, counts)
        sections[label] = [_fields(row, fields) for row in rows]
    cards = _rows(db, select(m.ModelCard).where(m.ModelCard.workspace_id == w.id)
        .order_by(m.ModelCard.provider_id), 'model_cards', counts)
    for card in cards:
        _provenance(db, w, card)
    sections['model_cards'] = [_fields(card, ('provider_id', 'revision', 'region', 'context_window',
        'max_output_tokens', 'privacy_verified', 'terms_verified_at', 'free_offer', 'free_verified_at',
        'quota_verified_at', 'requests_per_minute', 'requests_per_day', 'tokens_per_minute',
        'tokens_per_day', 'created_at')) for card in cards]
    run_rows = _rows(db, select(m.Run).where(m.Run.workspace_id == w.id, m.Run.actor_id == actor_id)
        .order_by(m.Run.id), 'runs', counts)
    for row in run_rows:
        _provenance(db, w, row, actor_id)
    sections['runs'] = [_fields(row, ('id', 'project_id', 'agent_id', 'provider_id', 'kind', 'status',
        'created_at', 'started_at', 'finished_at')) for row in run_rows]
    runs = {row.id: row for row in run_rows}
    reservations = _rows(db, select(m.Reservation).where(m.Reservation.run_id.in_(runs)).order_by(m.Reservation.id),
                         'reservations', counts)
    usages = _rows(db, select(m.ModelUsage).where(m.ModelUsage.run_id.in_(runs)).order_by(m.ModelUsage.id),
                  'model_usage', counts)
    for row in [*reservations, *usages]:
        run = runs[row.run_id]
        if row.project_id != run.project_id or (hasattr(row, 'workspace_id') and row.workspace_id != w.id):
            companies.fail(409, 'Export financial provenance requires inspection')
        if hasattr(row, 'provider_id') and row.provider_id != run.provider_id:
            companies.fail(409, 'Export financial provider provenance requires inspection')
        _provenance(db, w, row, actor_id)
    sections['reservations'] = [_fields(row, ('id', 'run_id', 'project_id', 'status', 'maximum_micro_usd',
        'actual_micro_usd', 'created_at')) for row in reservations]
    sections['model_usage'] = [_fields(row, ('id', 'run_id', 'project_id', 'provider_id', 'status',
        'privacy_class', 'input_tokens', 'output_tokens', 'reserved_micro', 'settled_micro', 'created_at')) for row in usages]
    native = (
        ('agent_executions', m.AgentExecution), ('graph_executions', m.GraphExecution),
        ('schedules', m.Schedule), ('event_rules', m.EventRule), ('event_records', m.EventRecord),
        ('event_deliveries', m.EventDelivery), ('operations_monitors', m.OperationsMonitor),
        ('operations_observations', m.OperationsObservation), ('operations_incidents', m.OperationsIncident),
        ('operations_responses', m.OperationsResponse), ('environment_executions', m.EnvironmentExecution),
        ('application_operations', m.ApplicationOperation), ('research_sessions', m.ResearchSession),
        ('computer_sessions', m.ComputerSession), ('conversation_sessions', m.ConversationSession),
        ('engineering_issues', m.EngineeringIssue), ('diagnostic_reports', m.DiagnosticReport),
    )
    native_fields = ('id', 'project_id', 'agent_id', 'provider_id', 'state', 'revision', 'generation',
                     'created_at', 'finished_at', 'expires_at')
    for label, cls in native:
        rows = _rows(db, select(cls).where(cls.workspace_id == w.id, cls.actor_id == actor_id)
            .order_by(cls.id), label, counts)
        for row in rows:
            _provenance(db, w, row, actor_id)
        sections[label] = [_fields(row, native_fields) for row in rows]
    policy = db.get(m.SpendPolicy, w.id)
    export = {'format': 'ai-ceo-company-metadata-v1', 'generated_at': companies.iso(m.now()),
        'requested_by': actor_id,
        'company': {'id': w.id, 'name': w.name, 'state': w.state, 'revision': w.revision,
                    'configuration': dict(w.configuration), 'created_at': companies.iso(w.created_at),
                    'authority_cutoff': companies.iso(w.authority_cutoff),
                    'receipt_sequence': w.receipt_sequence, 'receipt_hash': w.receipt_hash},
        'members': member_rows,
        'spend_policy': _fields(policy, ('workspace_daily_micro', 'workspace_monthly_micro',
                'agent_daily_micro', 'agent_monthly_micro')) if policy else None,
        'records': sections,
        'company_receipts': [_fields(row, ('id', 'actor_id', 'seq', 'kind', 'digest', 'previous_digest', 'created_at'))
                             for row in receipts],
        'counts': counts, 'limits': dict(LIMITS), 'exclusions': list(EXCLUSIONS),
        'retention': {'deletion': 'logical tombstone', 'physical_purge': False,
                      'secret_erasure': False, 'restorable_database_backup': False}}
    raw = json.dumps(export, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(raw) > LIMITS['max_bytes']:
        companies.fail(413, 'Export byte bound exceeded')
    return export, canonical_hash(export)


def reviewed_export(db, workspace_id, actor_id, payload):
    w, _ = companies.locked(db, workspace_id, actor_id, allow_inactive=True)
    companies.review(w, payload)
    export, digest = snapshot(db, w, actor_id)
    # This receipt identifies exactly the already reviewed snapshot. Its own
    # hash is intentionally outside that snapshot, avoiding a circular digest.
    companies.receipt(db, w, actor_id, 'company.exported', {'revision': w.revision,
        'snapshot_sha256': digest, 'total_rows': sum(export['counts'].values())})
    return {'export': export, 'sha256': digest, 'exclusions': list(EXCLUSIONS),
            'company': companies.company_view(db, w, actor_id, detail=True)}
