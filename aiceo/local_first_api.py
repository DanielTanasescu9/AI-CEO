"""Milestone 61 owner-only API: local execution policies and resource disclosures."""
from __future__ import annotations

from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Literal
from sqlalchemy import select
from sqlalchemy.orm import Session

from .security import identity, get_db
from .services import audit
from .models import Provider, LocalExecutionPolicy, LocalModelResourceProfile, now
from .local_first import policy, summary, profile_view, host_resources, check

router=APIRouter(prefix='/api/local-first',tags=['local-first'])


class PolicyRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    revision: int = Field(ge=0)
    mode: Literal['standard','prefer_local','offline_only']
    allow_remote_fallback: bool = False
    memory_reserve_mb: int = Field(default=512,ge=128,le=65536)
    max_parallel_local: int = Field(default=1,ge=1,le=16)

    @model_validator(mode='after')
    def no_offline_fallback(self):
        if self.mode == 'offline_only' and self.allow_remote_fallback:
            raise ValueError('Offline-only mode cannot permit remote fallback')
        return self


class ProfileRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    revision: int = Field(ge=0)
    device: Literal['cpu','cuda','metal'] = 'cpu'
    ram_required_mb: int = Field(ge=128,le=262144)
    vram_required_mb: int = Field(default=0,ge=0,le=262144)
    minimum_logical_cores: int = Field(default=1,ge=1,le=256)
    max_parallel: int = Field(default=1,ge=1,le=16)
    operator_confirmed: bool = False

    @model_validator(mode='after')
    def device_requirements(self):
        if self.device == 'cuda' and self.vram_required_mb < 128:
            raise ValueError('CUDA mode requires at least 128 MiB declared VRAM')
        if self.device == 'cpu' and self.vram_required_mb:
            raise ValueError('CPU mode cannot reserve GPU VRAM')
        return self


@router.get('')
def dashboard(ctx=Depends(identity),db:Session=Depends(get_db)):
    wid=ctx['workspace_id']
    current=policy(db,wid)
    profiles=db.scalars(select(LocalModelResourceProfile).where(
        LocalModelResourceProfile.workspace_id==wid).order_by(LocalModelResourceProfile.provider_id)).all()
    providers=db.scalars(select(Provider).where(Provider.workspace_id==wid).order_by(Provider.id)).all()
    rows=[]
    observed=host_resources()
    for p in providers:
        if p.category!='local':continue
        resource=next((x for x in profiles if x.provider_id==p.id),None)
        allowed,reason,_=check(db,p,automatic=False,resources=observed)
        rows.append({'id':p.id,'name':p.name,'model':p.model,'enabled':p.enabled,
                     'resource_profile':profile_view(resource) if resource else None,
                     'eligible_for_local_resource_admission':allowed,
                     'eligibility_reason':reason})
    return {'company_id':wid,'policy':summary(current),'local_providers':rows,
            'observed_host':observed,
            'scope':'native_model_inference_only',
            'notes':['No external model route is automatically used in offline_only mode.',
                     'prefer_local remote fallback requires deliberate owner opt-in; explicitly chosen remote models are intentional.',
                     'Device declarations are operator assertions; server observes only currently measurable resources.',
                     'Actual model loading and capability require a separately verified model endpoint.',
                     'Network isolation for connectors, research, plugins, and arbitrary code is NOT provided by this policy.',
                     'Per-company/model concurrency caps are serialized by the company lock; not a host-global quota.']}


@router.put('/policy')
def save_policy(payload:PolicyRequest,ctx=Depends(identity),db:Session=Depends(get_db)):
    wid=ctx['workspace_id']
    row=policy(db,wid)
    current_revision=row.revision if row else 0
    if payload.revision!=current_revision:
        raise HTTPException(409,'Local execution policy revision changed; refresh')
    if row is None:
        row=LocalExecutionPolicy(workspace_id=wid)
        db.add(row)
    row.mode=payload.mode
    row.allow_remote_fallback=payload.allow_remote_fallback
    row.memory_reserve_mb=payload.memory_reserve_mb
    row.max_parallel_local=payload.max_parallel_local
    row.revision=current_revision+1
    row.updated_at=now()
    audit(db,wid,ctx['user'].id,'local_first.policy_saved',{
        'mode':row.mode,'allow_remote_fallback':row.allow_remote_fallback,
        'revision':row.revision,'max_parallel_local':row.max_parallel_local})
    db.commit()
    return summary(row)


@router.put('/providers/{provider_id}')
def save_profile(provider_id:str,payload:ProfileRequest,
                 ctx=Depends(identity),db:Session=Depends(get_db)):
    wid=ctx['workspace_id']
    provider=db.scalar(select(Provider).where(Provider.id==provider_id,Provider.workspace_id==wid))
    if not provider:
        raise HTTPException(404,'Provider not found in current company')
    if provider.category!='local':
        raise HTTPException(409,'Only local model providers can have local hardware profiles')
    row=db.get(LocalModelResourceProfile,provider_id)
    current_revision=row.revision if row else 0
    if row and row.workspace_id!=wid:
        raise HTTPException(409,'Local profile company mismatch')
    if current_revision!=payload.revision:
        raise HTTPException(409,'Local hardware profile revision changed; refresh')
    if row is None:
        row=LocalModelResourceProfile(provider_id=provider_id,workspace_id=wid)
        db.add(row)
    for field in ('device','ram_required_mb','vram_required_mb','minimum_logical_cores','max_parallel','operator_confirmed'):
        setattr(row,field,getattr(payload,field))
    row.revision=current_revision+1
    row.updated_at=now()
    audit(db,wid,ctx['user'].id,'local_first.hardware_profile_saved',{
        'provider_id':provider_id,'revision':row.revision,'device':row.device,
        'operator_confirmed':row.operator_confirmed})
    db.commit()
    return profile_view(row)
