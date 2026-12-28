"""Milestone 2 admission, capability/privacy decisions and durable cost/quota ledgers.

All reservations operate inside the caller's single DB transaction. Remote calls
never occur inside that transaction. A dispatch-uncertain request retains holds.
"""
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from .models import (ModelCard, ModelQuotaBucket, ModelQuotaReservation, SpendPolicy,
                     SpendBucket, SpendAllocation, RunModelPolicy, ModelUsage, Provider, now)
from .gateway import key_available, reserve_bound
from .model_routes import route_allowed, route_dict

DEFAULT_LIMITS = {'requests_per_minute':2, 'requests_per_day':20,
                  'tokens_per_minute':12000, 'tokens_per_day':100000}
CAPABILITIES = {'chat','structured_json','tools','streaming','embeddings','code'}
PRIVACY_CLASSES = {'PUBLIC','CONFIDENTIAL','LOCAL_ONLY'}


def _upsert_empty(db: Session, cls, values: dict, unique: list[str]):
    dialect = db.bind.dialect.name
    if dialect not in {'sqlite', 'postgresql'}:
        raise RuntimeError('Milestone 2 atomic quota ledger supports SQLite and PostgreSQL only')
    statement = (sqlite_insert if dialect == 'sqlite' else pg_insert)(cls).values(**values)
    db.execute(statement.on_conflict_do_nothing(index_elements=unique))


def ensure_card(db: Session, p: Provider):
    card = db.get(ModelCard, p.id)
    if card is None:
        _upsert_empty(db, ModelCard, {'provider_id':p.id,'workspace_id':p.workspace_id}, ['provider_id'])
        db.flush()
        card = db.get(ModelCard,p.id)
    return card


def ensure_policy(db: Session, workspace_id: str):
    p=db.get(SpendPolicy,workspace_id)
    if p is None:
        _upsert_empty(db,SpendPolicy,{'workspace_id':workspace_id},['workspace_id'])
        db.flush();p=db.get(SpendPolicy,workspace_id)
    return p


def eligible(p: Provider, card: ModelCard, privacy: str, required: list[str], max_output_tokens: int):
    if not p.enabled or not p.pricing_confirmed or not key_available(p):
        return False, 'Provider disabled, unpriced or missing credentials'
    if privacy not in PRIVACY_CLASSES or any(c not in CAPABILITIES for c in required):
        return False, 'Unknown privacy or capability requirement'
    if any(c not in {'chat','structured_json'} for c in required):
        return False, 'Capability is registry metadata; no qualified execution adapter for this operation'
    if privacy == 'LOCAL_ONLY' and p.category != 'local':
        return False, 'LOCAL_ONLY tasks cannot use remote providers'
    if privacy == 'CONFIDENTIAL' and p.category != 'local' and not card.privacy_verified:
        return False, 'Sensitive data policy is not verified for this provider'
    if not set(required).issubset({k for k,v in (card.capabilities or {}).items() if v}):
        return False, 'Provider lacks an explicitly registered capability'
    if max_output_tokens > card.max_output_tokens:
        return False, 'Output exceeds configured model maximum'
    if p.category != 'local' and not (p.input_micro_per_million or p.output_micro_per_million):
        if not (card.free_offer and card.free_verified_at):
            return False, 'Zero-priced remote provider requires verified free-offer policy'
        # Even verified free offers may expire. Do not let a stale offer authorize unbounded use.
        verified=card.free_verified_at
        if verified.tzinfo is None:verified=verified.replace(tzinfo=timezone.utc)
        if (now()-verified).days >= 30:
            return False, 'Free-tier verification is stale'
    return True, 'eligible'


def effective_limits(card:ModelCard):
    """Never interpret an unverified or stale quota as unlimited capacity."""
    stamp=card.quota_verified_at
    verified=False
    if stamp is not None:
        stamp=stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
        verified=timedelta(days=30) > (now()-stamp) >= timedelta(0)
    values={name:int(getattr(card,name)) for name in DEFAULT_LIMITS}
    if verified:return values
    return {name:min(values[name],maximum) for name,maximum in DEFAULT_LIMITS.items()}


def quota_has_room(db:Session,p:Provider,card:ModelCard,token_bound:int):
    minute,day,_=period_keys()
    lim=effective_limits(card)
    for period,key,req_limit,tok_limit in (
        ('minute',minute,lim['requests_per_minute'],lim['tokens_per_minute']),
        ('day',day,lim['requests_per_day'],lim['tokens_per_day'])):
        b=db.scalar(select(ModelQuotaBucket).where(ModelQuotaBucket.provider_id==p.id,
                    ModelQuotaBucket.period==period,ModelQuotaBucket.window_key==key))
        if b and (b.requests+1>req_limit or b.held_tokens+b.used_tokens+token_bound>tok_limit):
            return False
        if not b and (req_limit<1 or tok_limit<token_bound):return False
    return True


def find_provider(db:Session, workspace_id:str, chosen_id: str | None, privacy:str,
                  required:list[str], max_output_tokens:int, messages:list[dict] | None = None,
                  *, max_cost_micro=None, max_total_tokens=None, decision=None):
    """Select only before admission. Explicit routes never fall back. No HTTP here."""
    candidates=[]
    resource_snapshot=None
    def inspect(p,card,automatic):
        nonlocal resource_snapshot
        ok,reason=eligible(p,card,privacy,required,max_output_tokens)
        if ok:ok,reason=route_allowed(db,p,automatic)
        if ok:
            from .local_first import check as local_first_check, host_resources
            from .models import LocalModelResourceProfile
            if p.category=='local' and db.get(LocalModelResourceProfile,p.id) is not None:
                if resource_snapshot is None:resource_snapshot=host_resources()
            ok,reason,resource_code=local_first_check(db,p,automatic=automatic,resources=resource_snapshot)
        else:
            resource_code=409
        inp,cost=reserve_bound(messages or [],max_output_tokens,p.input_micro_per_million,p.output_micro_per_million)
        code=resource_code
        if ok and (inp>100000 or inp+max_output_tokens>card.context_window):
            ok,reason,code=False,'Prompt exceeds configured model capacity',413
        if ok and max_cost_micro is not None and cost>max_cost_micro:
            ok,reason=False,'Execution cost cap cannot cover next model step'
        if ok and max_total_tokens is not None and inp+max_output_tokens>max_total_tokens:
            ok,reason=False,'Execution token cap cannot cover next model step'
        if ok and not quota_has_room(db,p,card,inp+max_output_tokens):
            ok,reason,code=False,'Model quota exhausted',429
        route=route_dict(db,p)
        candidates.append({'provider_id':p.id,'category':p.category,'eligible':ok,'reason':reason,
                           'priority':route['priority'],'estimated_cost_micro':cost,'estimated_total_tokens':inp+max_output_tokens})
        return ok,reason,code,cost,route['priority']
    if chosen_id:
        p=db.scalar(select(Provider).where(Provider.id==chosen_id,Provider.workspace_id==workspace_id))
        if p is None:raise HTTPException(404,'Resource not found')
        card=ensure_card(db,p)
        ok,reason,code,_,_=inspect(p,card,False)
        if not ok:raise HTTPException(400 if not p.pricing_confirmed else code,reason)
        if decision is not None:decision.update(mode='explicit',reason='explicit_v17',candidates=candidates)
        return p,card,'explicit_v17'
    from .local_first import policy as local_policy
    preference=local_policy(db,workspace_id)
    prefer_local=bool(preference and preference.mode in ('prefer_local','offline_only'))
    options=[];blocked=set()
    for p in db.scalars(select(Provider).where(Provider.workspace_id==workspace_id).order_by(Provider.id)).all():
        card=ensure_card(db,p)
        ok,reason,code,cost,priority=inspect(p,card,True)
        if ok:options.append((0 if (prefer_local and p.category=='local') else (1 if prefer_local else 0),priority,cost,0 if p.category=='local' else 1,p.id,p,card))
        else:blocked.add(code)
    if not options:
        raise HTTPException(429 if 429 in blocked else 409,'No eligible authorized model route: inspect health, privacy, capabilities, capacity, pricing and quotas')
    *_,p,card=min(options,key=lambda x:x[:5])
    reason=('local_resource_preferred' if prefer_local and p.category=='local' else
            'owner_authorized_remote_fallback' if prefer_local and p.category!='local' else
            'priority_then_configured_cost')
    if decision is not None:decision.update(mode='automatic',reason=reason,candidates=candidates)
    return p,card,reason


def period_keys(at=None):
    t=at or now()
    return t.strftime('%Y-%m-%dT%H:%MZ'),t.strftime('%Y-%m-%d'),t.strftime('%Y-%m')


def reserve_quota(db:Session, run_id:str, p:Provider,card:ModelCard,token_bound:int):
    minute,day,_=period_keys()
    lim=effective_limits(card)
    for period,key,req_limit,tok_limit in (
        ('minute',minute,lim['requests_per_minute'],lim['tokens_per_minute']),
        ('day',day,lim['requests_per_day'],lim['tokens_per_day'])):
        _upsert_empty(db,ModelQuotaBucket,
                      {'provider_id':p.id,'period':period,'window_key':key},
                      ['provider_id','period','window_key'])
        affected=db.execute(update(ModelQuotaBucket).where(
            ModelQuotaBucket.provider_id==p.id,ModelQuotaBucket.period==period,
            ModelQuotaBucket.window_key==key,
            ModelQuotaBucket.requests + 1 <= req_limit,
            ModelQuotaBucket.held_tokens + ModelQuotaBucket.used_tokens + token_bound <= tok_limit
        ).values(requests=ModelQuotaBucket.requests+1,held_tokens=ModelQuotaBucket.held_tokens+token_bound))
        if affected.rowcount!=1:raise HTTPException(429,f'Model {period} request/token quota would be exceeded')
    db.add(ModelQuotaReservation(run_id=run_id,provider_id=p.id,minute_key=minute,
                                 day_key=day,held_tokens=token_bound,status='held'))


def reserve_spend(db:Session,run_id:str,workspace_id:str,agent_id:str,max_micro:int):
    policy=ensure_policy(db,workspace_id)
    _,day,month=period_keys()
    limits=(('workspace',workspace_id,'day',day,policy.workspace_daily_micro),
            ('workspace',workspace_id,'month',month,policy.workspace_monthly_micro),
            ('agent',agent_id,'day',day,policy.agent_daily_micro),
            ('agent',agent_id,'month',month,policy.agent_monthly_micro))
    for scope,scope_id,period,key,cap in limits:
        _upsert_empty(db,SpendBucket,{'scope':scope,'scope_id':scope_id,'period':period,'window_key':key},
                      ['scope','scope_id','period','window_key'])
        changed=db.execute(update(SpendBucket).where(SpendBucket.scope==scope,
            SpendBucket.scope_id==scope_id,SpendBucket.period==period,
            SpendBucket.window_key==key,
            SpendBucket.held_micro+SpendBucket.spent_micro+max_micro<=cap
        ).values(held_micro=SpendBucket.held_micro+max_micro))
        if changed.rowcount!=1:raise HTTPException(409,f'{scope} {period} hard spend cap reached')
        bucket=db.scalar(select(SpendBucket).where(SpendBucket.scope==scope,
                              SpendBucket.scope_id==scope_id,SpendBucket.period==period,
                              SpendBucket.window_key==key))
        db.add(SpendAllocation(run_id=run_id,bucket_id=bucket.id,maximum_micro=max_micro))


def _settle_quota(db:Session,run_id:str,status:str,actual_tokens:int|None):
    q=db.get(ModelQuotaReservation,run_id)
    if q is None or q.status!='held':return
    if status=='uncertain':q.status='uncertain';return
    for period,key in [('minute',q.minute_key),('day',q.day_key)]:
        vals={'held_tokens':ModelQuotaBucket.held_tokens-q.held_tokens}
        if status=='failed':vals['requests']=ModelQuotaBucket.requests-1
        else:vals['used_tokens']=ModelQuotaBucket.used_tokens+actual_tokens
        updated=db.execute(update(ModelQuotaBucket).where(
            ModelQuotaBucket.provider_id==q.provider_id,ModelQuotaBucket.period==period,
            ModelQuotaBucket.window_key==key,ModelQuotaBucket.held_tokens>=q.held_tokens
        ).values(**vals))
        if updated.rowcount!=1:raise RuntimeError('Quota reconciliation integrity failure')
    q.actual_tokens=actual_tokens
    q.status='released' if status=='failed' else 'settled'


def settle_ledgers(db:Session,run_id:str,status:str,actual_micro:int|None=None,actual_tokens:int|None=None):
    """Same DB transaction as Project/Reservation and run status."""
    from .financial_scope import scope, require_run
    from .models import Run
    # Uncertainty may be recorded for a corrupted Run, but only on proven
    # original allocations, and never by moving any financial balance.
    if status=='uncertain':scope(db,run_id)
    else:require_run(db,db.get(Run,run_id))
    _settle_quota(db,run_id,status,actual_tokens)
    for alloc in db.scalars(select(SpendAllocation).where(SpendAllocation.run_id==run_id)).all():
        if alloc.status!='held':continue
        if status=='uncertain':alloc.status='uncertain';continue
        val={'held_micro':SpendBucket.held_micro-alloc.maximum_micro}
        if status=='completed':val['spent_micro']=SpendBucket.spent_micro+actual_micro
        updated=db.execute(update(SpendBucket).where(
            SpendBucket.id==alloc.bucket_id,SpendBucket.held_micro>=alloc.maximum_micro
        ).values(**val))
        if updated.rowcount!=1:raise RuntimeError('Spend reconciliation integrity failure')
        alloc.status='settled' if status=='completed' else 'released'


def usage_dict(u:ModelUsage):
    return {'run_id':u.run_id,'project_id':u.project_id,'provider_id':u.provider_id,
            'status':u.status,'privacy_class':u.privacy_class,'input_tokens':u.input_tokens,
            'output_tokens':u.output_tokens,'reserved_micro':u.reserved_micro,
            'settled_micro':u.settled_micro,'price_source':u.price_source,
            'latency_ms':u.latency_ms,'error_code':u.error_code,'created_at':u.created_at}


def card_dict(card:ModelCard):
    return {'provider_id':card.provider_id,'revision':card.revision,'region':card.region,
            'context_window':card.context_window,'max_output_tokens':card.max_output_tokens,
            'capabilities':card.capabilities,'privacy_verified':card.privacy_verified,
            'data_policy_note':card.data_policy_note,'terms_verified_at':card.terms_verified_at,
            'free_offer':card.free_offer,'free_verified_at':card.free_verified_at,
            'quota_verified_at':card.quota_verified_at,'requests_per_minute':card.requests_per_minute,
            'requests_per_day':card.requests_per_day,'tokens_per_minute':card.tokens_per_minute,
            'tokens_per_day':card.tokens_per_day,'effective_limits':effective_limits(card)}


def roll_quota_to_dispatch_window(db:Session,run_id:str,card:ModelCard):
    """Move queued reservations to the actual minute/day before HTTP dispatch.

    Without this, a backlog admitted during a previous minute could burst the
    provider later without consuming that later minute's token allowance.
    """
    q=db.get(ModelQuotaReservation,run_id)
    if q is None or q.status!='held':
        raise HTTPException(409,'No active quota reservation for dispatch')
    minute,day,_=period_keys()
    lim=effective_limits(card)
    for period,old_key,new_key,req_limit,tok_limit in (
        ('minute',q.minute_key,minute,lim['requests_per_minute'],lim['tokens_per_minute']),
        ('day',q.day_key,day,lim['requests_per_day'],lim['tokens_per_day'])):
        if old_key==new_key:continue
        updated=db.execute(update(ModelQuotaBucket).where(
            ModelQuotaBucket.provider_id==q.provider_id,ModelQuotaBucket.period==period,
            ModelQuotaBucket.window_key==old_key,ModelQuotaBucket.requests>=1,
            ModelQuotaBucket.held_tokens>=q.held_tokens
        ).values(requests=ModelQuotaBucket.requests-1,
                 held_tokens=ModelQuotaBucket.held_tokens-q.held_tokens))
        if updated.rowcount!=1:
            raise RuntimeError('Old quota bucket cannot be reconciled')
        _upsert_empty(db,ModelQuotaBucket,{'provider_id':q.provider_id,
                'period':period,'window_key':new_key},['provider_id','period','window_key'])
        updated=db.execute(update(ModelQuotaBucket).where(
            ModelQuotaBucket.provider_id==q.provider_id,ModelQuotaBucket.period==period,
            ModelQuotaBucket.window_key==new_key,
            ModelQuotaBucket.requests+1<=req_limit,
            ModelQuotaBucket.held_tokens+ModelQuotaBucket.used_tokens+q.held_tokens<=tok_limit
        ).values(requests=ModelQuotaBucket.requests+1,
                 held_tokens=ModelQuotaBucket.held_tokens+q.held_tokens))
        if updated.rowcount!=1:raise HTTPException(429,'Model dispatch quota exhausted')
        if period=='minute':q.minute_key=new_key
        else:q.day_key=new_key


def spend_available(db,workspace_id,agent_id):
    """Advisory selection bound; reserve_spend remains the atomic authority."""
    policy=ensure_policy(db,workspace_id)
    _,day,month=period_keys()
    caps=(('workspace',workspace_id,'day',day,policy.workspace_daily_micro),
          ('workspace',workspace_id,'month',month,policy.workspace_monthly_micro),
          ('agent',agent_id,'day',day,policy.agent_daily_micro),
          ('agent',agent_id,'month',month,policy.agent_monthly_micro))
    available=[]
    for scope,scope_id,period,key,cap in caps:
        bucket=db.scalar(select(SpendBucket).where(SpendBucket.scope==scope,SpendBucket.scope_id==scope_id,
            SpendBucket.period==period,SpendBucket.window_key==key))
        available.append(cap-(bucket.held_micro+bucket.spent_micro if bucket else 0))
    return min(available)
