"""Route policy and immutable admission evidence. No second billing or dispatch path."""
from datetime import timedelta, timezone
from .models import ModelRouteProfile,ModelRouteReceipt,now
from .workflows import canonical_hash
from .gateway import PreflightError


def route_dict(db,p):
    row=db.get(ModelRouteProfile,p.id)
    # Preserve pre-17 auto selection of explicitly configured, eligible providers.
    if row is None:
        return {'automatic':True,'priority':100,'require_probe':False,'runtime_label':'OpenAI-compatible HTTP',
                'deployment_label':'Operator configured','probe':{},'probe_at':None,'probe_fresh':False}
    stamp=row.probe_at
    fresh=stamp is not None and timedelta(0)<=now()-(stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc))<timedelta(minutes=15)
    return {'automatic':row.automatic,'priority':row.priority,'require_probe':row.require_probe,
            'runtime_label':row.runtime_label,'deployment_label':row.deployment_label,
            'probe':row.probe,'probe_at':stamp,'probe_fresh':fresh}


def fingerprint(p):
    # No credential value or endpoint URL is exposed in the receipt.
    return canonical_hash({'provider_id':p.id,'category':p.category,'base_url':p.base_url,
                           'model':p.model,'api_key_env':p.api_key_env})


def route_allowed(db,p,automatic):
    from .company_authority import provider_policy
    try:provider_policy(db,p)
    except PreflightError as exc:return False,str(exc)
    policy=route_dict(db,p)
    if automatic and not policy['automatic']:
        return False,'Automatic selection not authorized for provider'
    probe=policy['probe'] or {}
    fresh=policy['probe_fresh'] and probe.get('fingerprint')==fingerprint(p)
    if policy['require_probe'] and (not fresh or probe.get('status')!='available'):
        return False,'Fresh positive model discovery required'
    if fresh and probe.get('status')!='available':
        return False,'Recent model discovery failed or model absent'
    return True,'eligible'


def save_decision(db,run,provider,card,decision,estimated_input,estimated_cost,required,privacy):
    from .models import LocalExecutionPolicy, LocalModelResourceProfile
    local_policy=db.get(LocalExecutionPolicy,run.workspace_id)
    local_profile=db.get(LocalModelResourceProfile,provider.id) if provider.category=='local' else None
    data={**decision,'local_policy_revision':local_policy.revision if local_policy else 0,
          'local_policy_mode':local_policy.mode if local_policy else 'standard',
          'local_profile_revision':local_profile.revision if local_profile else 0,
          'provider_id':provider.id,'category':provider.category,'requested_model':provider.model,
          'fingerprint':fingerprint(provider),'model_revision':card.revision,'privacy':privacy,
          'required_capabilities':required,'estimated_input_tokens':estimated_input,
          'maximum_output_tokens':run.max_output_tokens,'maximum_cost_micro':estimated_cost,
          'configured_input_price':provider.input_micro_per_million,'configured_output_price':provider.output_micro_per_million}
    db.add(ModelRouteReceipt(run_id=run.id,workspace_id=run.workspace_id,decision=data,digest=canonical_hash(data)))


def verify_decision(db,run,p,policy):
    receipt=db.get(ModelRouteReceipt,run.id)
    # Pre-17 queued jobs have no receipt. Existing admission policy still applies.
    if receipt is None:
        if policy.route_reason in ("explicit_v17","priority_then_configured_cost"):
            raise PreflightError("Milestone 17 route receipt missing")
        ok,why=route_allowed(db,p,policy.route_reason=="lowest_configured_token_price")
        if not ok:raise PreflightError(why)
        return
    data=receipt.decision
    if receipt.workspace_id!=run.workspace_id or data.get('provider_id')!=p.id or canonical_hash(data)!=receipt.digest or data.get('fingerprint')!=fingerprint(p) or data.get('privacy')!=policy.privacy_class or data.get('required_capabilities')!=policy.required_capabilities or data.get('reason')!=policy.route_reason or data.get('model_revision')!=policy.model_revision or data.get('configured_input_price')!=policy.input_price_micro or data.get('configured_output_price')!=policy.output_price_micro or data.get('maximum_output_tokens')!=run.max_output_tokens:
        raise PreflightError('Saved model route identity or receipt changed after admission')
    if 'local_policy_revision' in data:
        from .models import LocalExecutionPolicy, LocalModelResourceProfile
        current_local=db.get(LocalExecutionPolicy,run.workspace_id)
        current_profile=db.get(LocalModelResourceProfile,p.id) if p.category=='local' else None
        if (data.get('local_policy_revision')!=(current_local.revision if current_local else 0) or
            data.get('local_policy_mode')!=(current_local.mode if current_local else 'standard') or
            data.get('local_profile_revision')!=(current_profile.revision if current_profile else 0)):
            raise PreflightError('Local-first model profile/policy changed since task reservation; queue a new task')
    ok,why=route_allowed(db,p,data.get('mode')=='automatic')
    if not ok:raise PreflightError(why)


def receipt_dict(db,run):
    row=db.get(ModelRouteReceipt,run.id)
    if row is None:return None
    if row.workspace_id!=run.workspace_id or canonical_hash(row.decision)!=row.digest:
        return {'integrity':'invalid'}
    return {'decision':row.decision,'sha256':row.digest,'outcome':row.outcome,'canonical_run_status':run.status,'created_at':row.created_at}


def ensure_profile(db,p):
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    row=db.get(ModelRouteProfile,p.id)
    if row is None:
        insert=sqlite_insert if db.bind.dialect.name=='sqlite' else pg_insert
        db.execute(insert(ModelRouteProfile).values(provider_id=p.id).on_conflict_do_nothing(index_elements=['provider_id']))
        db.flush()
        row=db.get(ModelRouteProfile,p.id)
    return row
