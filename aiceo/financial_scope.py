"""Validate original ledger provenance independently of mutable run parents.

This is an integrity check, not a grant of current execution authority. A valid
in-flight outcome must settle even after its company or owner is revoked.
Inconsistent provenance never selects a replacement balance or releases holds.
"""
from sqlalchemy import select

from .gateway import PreflightError
from .models import (Run, Reservation, Project, Provider, Agent, Workflow,
                     OutboxMessage, ModelQuotaReservation, SpendAllocation,
                     SpendBucket, ModelUsage)


class FinancialScopeError(PreflightError):
    pass


def scope(db, run_id):
    reservation=db.scalar(select(Reservation).where(Reservation.run_id==run_id).execution_options(populate_existing=True))
    workflow=db.scalar(select(Workflow).where(Workflow.run_id==run_id).execution_options(populate_existing=True))
    message=db.scalar(select(OutboxMessage).where(OutboxMessage.run_id==run_id).execution_options(populate_existing=True))
    quota=db.get(ModelQuotaReservation,run_id,populate_existing=True)
    project=db.get(Project,reservation.project_id,populate_existing=True) if reservation else None
    provider=db.get(Provider,quota.provider_id,populate_existing=True) if quota else None
    if (not all((reservation,workflow,message,quota,project,provider)) or
            workflow.project_id!=project.id or workflow.workspace_id!=project.workspace_id or
            message.workflow_id!=workflow.id or message.workspace_id!=workflow.workspace_id or
            provider.workspace_id!=workflow.workspace_id):
        raise FinancialScopeError('Canonical financial provenance is inconsistent; holds require inspection')
    allocations=db.scalars(select(SpendAllocation).where(SpendAllocation.run_id==run_id).execution_options(populate_existing=True)).all()
    expected={('workspace','day'),('workspace','month'),('agent','day'),('agent','month')}
    seen=set();agents=set()
    if len(allocations)!=4:
        raise FinancialScopeError('Canonical spend allocations are incomplete; holds require inspection')
    for allocation in allocations:
        bucket=db.get(SpendBucket,allocation.bucket_id,populate_existing=True)
        key=(bucket.scope,bucket.period) if bucket else None
        if (key not in expected or key in seen or
                allocation.maximum_micro!=reservation.maximum_micro_usd):
            raise FinancialScopeError('Canonical spend allocation provenance changed; holds require inspection')
        seen.add(key)
        if bucket.scope=='workspace':
            if bucket.scope_id!=workflow.workspace_id:
                raise FinancialScopeError('Canonical spend allocation company changed; holds require inspection')
        else:
            agent=db.get(Agent,bucket.scope_id,populate_existing=True)
            if agent is None or agent.workspace_id!=workflow.workspace_id:
                raise FinancialScopeError('Canonical agent allocation company changed; holds require inspection')
            agents.add(agent.id)
    if seen!=expected or len(agents)!=1:
        raise FinancialScopeError('Canonical spend allocation identities disagree; holds require inspection')
    usage=db.scalar(select(ModelUsage).where(ModelUsage.run_id==run_id).execution_options(populate_existing=True))
    if usage is not None and (usage.workspace_id,usage.project_id,usage.provider_id)!=(workflow.workspace_id,project.id,provider.id):
        raise FinancialScopeError('Canonical usage company provenance changed; holds require inspection')
    return {'workspace_id':workflow.workspace_id,'project_id':project.id,'provider_id':provider.id,
            'agent_id':next(iter(agents)),'reservation':reservation,'project':project,
            'quota':quota,'allocations':allocations,'workflow':workflow,'message':message}


def matches(canonical, run):
    return all(getattr(run,key)==canonical[key] for key in ('workspace_id','project_id','provider_id','agent_id'))


def require_run(db, run):
    canonical=scope(db,run.id)
    if not matches(canonical,run):
        raise FinancialScopeError('Run identity differs from canonical financial provenance; holds require inspection')
    return canonical
