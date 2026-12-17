"""Durable graph control boundaries, evidence chain and safe retry scheduling.
All writes occur under the graph row's transactional revision lock. Checkpoint
IDs are single-use state preconditions, not authentication bearer credentials.
"""
from datetime import datetime, timedelta, timezone
from copy import deepcopy
from sqlalchemy import select
from fastapi import HTTPException
from .models import GraphCheckpoint, now
from .workflows import canonical_hash
from .gateway import PreflightError

LIVE=('active','pausing','paused','interrupted','stopping')


def utc(value):
    if isinstance(value,str):value=datetime.fromisoformat(value)
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def snapshot(g):
    return deepcopy({'state':g.state,'stop_reason':g.stop_reason,'plan_hash':g.plan_hash,
        'config_hash':canonical_hash(g.config),'scope': [g.workspace_id,g.actor_id,g.project_id,g.agent_id,g.provider_id,g.definition_id],
        'deadline':utc(g.deadline).isoformat(),'nodes':g.nodes,'events_count':len(g.events),'events_hash':canonical_hash(g.events)})


def rows(db,g):
    return db.scalars(select(GraphCheckpoint).where(GraphCheckpoint.graph_id==g.id).order_by(GraphCheckpoint.seq)).all()


def digest(row):
    return canonical_hash({'graph':row.graph_id,'seq':row.seq,'actor':row.actor_id,'kind':row.kind,'previous':row.previous_digest,'snapshot':row.snapshot})


def verify(db,g):
    if canonical_hash(g.plan)!=g.plan_hash or set(g.plan['nodes'])!=set(g.nodes):
        raise PreflightError('Graph plan integrity mismatch')
    records=rows(db,g);previous=None
    for seq,row in enumerate(records,1):
        if row.seq!=seq or row.previous_digest!=previous or digest(row)!=row.digest:
            raise PreflightError('Graph checkpoint chain integrity mismatch')
        previous=row.digest
    if records and records[-1].snapshot!=snapshot(g):
        raise PreflightError('Graph checkpoint state integrity mismatch')
    # Old Milestone 9 graphs have no checkpoint chain. Their first control/advance
    # establishes a baseline, but their existing journal must still replay.
    states={k:'pending' for k in g.plan['nodes']}
    for i,event in enumerate(g.events,1):
        k=event.get('node')
        if event.get('seq')!=i or k not in states or states[k]!=event.get('from'):
            raise PreflightError('Graph transition replay mismatch')
        states[k]=event['to']
        if 'output_hash' in event and canonical_hash(g.nodes[k].get('output'))!=event['output_hash']:
            raise PreflightError('Graph output integrity mismatch')
    if states!={k:v['state'] for k,v in g.nodes.items()}:
        raise PreflightError('Graph transition state mismatch')
    return records[-1] if records else None


def checkpoint(db,g,kind,actor=None,force=False):
    # Caller has validated the previous state and holds the graph write lock.
    last=db.scalar(select(GraphCheckpoint).where(GraphCheckpoint.graph_id==g.id).order_by(GraphCheckpoint.seq.desc()).limit(1))
    current=snapshot(g)
    if last and last.snapshot==current and not force:return last
    row=GraphCheckpoint(graph_id=g.id,seq=last.seq+1 if last else 1,actor_id=actor,kind=kind,
        snapshot=current,previous_digest=last.digest if last else None,digest='')
    row.digest=digest(row);db.add(row);db.flush();return row


def expect(db,g,token):
    try:last=verify(db,g)
    except PreflightError as exc:raise HTTPException(409,str(exc)) from None
    if not last or last.id!=token:raise HTTPException(409,'Checkpoint is stale; refresh execution')
    return last


def retry_due(n):return utc(n['retry_at'])<=now()


def retry_data(g,n):
    attempt=n.get('retries',0)+1
    delay=min(60,g.config.get('retry_backoff_seconds',2)*2**(attempt-1))
    at=now()+timedelta(seconds=delay)
    if attempt>g.config.get('max_retries',0) or at>=utc(g.deadline):return None
    return {'retries':attempt,'retry_at':at.isoformat(),'reason':'Pre-admission quota unavailable; no model dispatch'}
