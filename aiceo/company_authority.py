"""Company authority at native admission and actual effect boundaries.

Company controls fence new work. They never decide financial settlement and do
not revive capabilities issued before an owner or company revocation.
"""
from datetime import datetime, timezone
import json
import os
import re
from uuid import UUID

from sqlalchemy import select, update, func

from .gateway import PreflightError
from .models import (Workspace, Membership, Project, Agent, Provider, Run,
                     AuditEvent, company_config_defaults)


def utc(value):
    if not isinstance(value, datetime):
        raise PreflightError('Company authorization timestamp is unavailable')
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def lock(db, workspace_id):
    # Same ordering as scheduling, events, operations and company controls.
    if db.execute(update(Workspace).where(Workspace.id == workspace_id)
                  .values(name=Workspace.name).execution_options(synchronize_session=False)).rowcount != 1:
        raise PreflightError('Company is unavailable')


def active(db, workspace_id):
    row = db.get(Workspace, workspace_id, populate_existing=True)
    if row is None or row.state != 'active':
        raise PreflightError('Company is not active')
    return row


def owner(db, workspace_id, actor_id, authorized_at=None):
    workspace = active(db, workspace_id)
    membership = db.scalar(select(Membership).where(
        Membership.workspace_id == workspace_id, Membership.user_id == actor_id)
        .execution_options(populate_existing=True)) if actor_id else None
    if membership is None or membership.role != 'owner':
        raise PreflightError('Initiating company owner authority revoked')
    if authorized_at is not None:
        stamp = utc(authorized_at)
        if any(cutoff is not None and stamp <= utc(cutoff)
               for cutoff in (workspace.authority_cutoff, membership.authority_cutoff)):
            raise PreflightError('Company authorization predates revocation; fresh authorization required')
    return workspace


def owner_http(db, workspace_id, actor_id, authorized_at=None):
    from fastapi import HTTPException
    try:
        return owner(db, workspace_id, actor_id, authorized_at)
    except PreflightError as exc:
        raise HTTPException(403, str(exc)) from None


def review_authority_http(db, workspace_id, event_type, reference_key, reference_id, authorized_at):
    """Pin older review schemas to their unique original owner audit receipt."""
    from fastapi import HTTPException
    rows = db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == workspace_id,
        AuditEvent.event_type == event_type,
        AuditEvent.payload[reference_key].as_string() == reference_id).limit(2)).all()
    if len(rows) != 1 or not rows[0].actor_id:
        raise HTTPException(409, 'Original review owner receipt is unavailable or ambiguous')
    owner_http(db, workspace_id, rows[0].actor_id, authorized_at)
    return rows[0].actor_id


def configuration(db, workspace_id):
    workspace = active(db, workspace_id)
    config = company_config_defaults()
    if not isinstance(workspace.configuration, dict):
        raise PreflightError('Company configuration is invalid')
    config.update(workspace.configuration)
    if config.get('model_privacy') not in {'ANY', 'LOCAL_ONLY'}:
        raise PreflightError('Company model privacy policy is invalid')
    # Controls normalize stricter product limits; native boundaries independently
    # reject malformed values rather than treating them as unlimited.
    ceilings = {'max_projects': 1000, 'max_agents': 1000, 'max_providers': 200,
                'max_queued_runs': 1000, 'max_running_runs': 64}
    for key, ceiling in ceilings.items():
        value = config.get(key)
        if type(value) is not int or not 1 <= value <= ceiling:
            raise PreflightError('Company capacity configuration is invalid')
    return config


def effective_privacy(db, workspace_id, privacy):
    return 'LOCAL_ONLY' if configuration(db, workspace_id)['model_privacy'] == 'LOCAL_ONLY' else privacy


def provider_policy(db, provider, privacy=None):
    if not provider.enabled:
        raise PreflightError('Company model provider is disabled')
    config = configuration(db, provider.workspace_id)
    if (config['model_privacy'] == 'LOCAL_ONLY' or privacy == 'LOCAL_ONLY') and provider.category != 'local':
        raise PreflightError('Company requires local model inference')
    provider_secret(db, provider)


def capacity(db, workspace_id, kind):
    table = {'projects': Project, 'agents': Agent, 'providers': Provider, 'queued_runs': Run}.get(kind)
    if table is None:
        raise PreflightError('Unknown company capacity')
    lock(db, workspace_id)
    config = configuration(db, workspace_id)
    query = select(func.count()).select_from(table).where(table.workspace_id == workspace_id)
    if kind == 'queued_runs':
        query = query.where(Run.status == 'queued')
    if db.scalar(query) >= config['max_' + kind]:
        raise PreflightError('Company ' + kind.replace('_', ' ') + ' capacity exhausted')


def _bindings(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate binding')
            result[key] = value
        return result
    try:
        if len(raw) > 262144:
            raise ValueError('oversized bindings')
        data = json.loads(raw, object_pairs_hook=pairs,
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        if not isinstance(data, dict) or len(data) > 2000:
            raise ValueError('invalid binding map')
        for workspace_id, names in data.items():
            if str(UUID(workspace_id)) != workspace_id or not isinstance(names, list) or len(names) > 200:
                raise ValueError('invalid company binding')
            if any(not isinstance(name, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,127}', name) for name in names):
                raise ValueError('invalid environment binding')
            if len(set(names)) != len(names):
                raise ValueError('duplicate environment binding')
        return data
    except (ValueError, TypeError, RecursionError):
        raise PreflightError('Operator company secret bindings are invalid') from None


def provider_secret(db, provider):
    """Authorize an environment reference without reading or returning its value."""
    active(db, provider.workspace_id)
    if not provider.api_key_env:
        if provider.category != 'local':
            raise PreflightError('Remote model credential is not configured')
        return
    secret_reference(db, provider.workspace_id, provider.api_key_env)


def secret_reference(db, workspace_id, name):
    """The same operator isolation applies to legacy MCP/A2A token references."""
    active(db, workspace_id)
    if not name:
        return
    raw = os.environ.get('AI_CEO_COMPANY_SECRET_BINDINGS')
    if raw is not None:
        if name not in _bindings(raw).get(workspace_id, []):
            raise PreflightError('Operator credential is not bound to this company')
        return
    # Retain a single-company deployment's existing operator configuration.
    # Archived and deleted company identities still count: deleting a company
    # cannot reclaim or expose another company's old operator credential.
    if db.scalar(select(func.count()).select_from(Workspace)) != 1:
        raise PreflightError('Multiple companies require explicit company secret bindings')


def run_authority(db, run):
    """Use the exact initiating actor, including unambiguous legacy receipts."""
    from .financial_scope import scope, require_run
    canonical=scope(db,run.id)
    lock(db,canonical['workspace_id'])
    db.refresh(run)
    require_run(db,run)
    receipts = db.scalars(select(AuditEvent).where(
        AuditEvent.run_id == run.id, AuditEvent.event_type == 'run.queued').limit(2)).all()
    if len(receipts) != 1 or receipts[0].workspace_id != run.workspace_id or not receipts[0].actor_id:
        raise PreflightError('Canonical run initiating owner receipt is unavailable')
    actor = run.actor_id or receipts[0].actor_id
    if actor != receipts[0].actor_id:
        raise PreflightError('Canonical run initiating owner receipt changed')
    owner(db, run.workspace_id, actor, run.created_at)
    for model, identifier in ((Project, run.project_id), (Agent, run.agent_id), (Provider, run.provider_id)):
        resource = db.get(model, identifier, populate_existing=True)
        if resource is None or resource.workspace_id != run.workspace_id:
            raise PreflightError('Canonical run company scope changed')
    provider_policy(db, db.get(Provider, run.provider_id, populate_existing=True))
    return actor
