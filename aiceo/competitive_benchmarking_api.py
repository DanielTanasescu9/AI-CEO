"""Milestone 63: owner-only comparison contracts and operator-labelled evidence.

This API does not execute competing frameworks, contact outside systems, grant
permissions, certify source origin, or publish marketing comparisons.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.exc import IntegrityError, OperationalError, DataError

from .security import authenticated, company_context, get_db, _scope_headers
from .company_api import bounded
from . import competitive_benchmarking as svc

router = APIRouter(prefix='/api/companies/{workspace_id}/benchmarks',tags=['competitive-benchmarking'])

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)

class Check(Strict):
    kind: Literal['exact_text','contains_literal','json_valid','json_field_equals']
    expected: str | int | bool | None = Field(default=None)
    field: str | None = Field(default=None,max_length=64,pattern=r'^[A-Za-z_][A-Za-z0-9_]*$')

    @model_validator(mode='after')
    def rule(self):
        if self.kind in ('exact_text','contains_literal') and not isinstance(self.expected,str):
            raise ValueError('Literal text expected for text checks')
        if self.kind == 'contains_literal' and not self.expected:
            raise ValueError('Cannot match an empty substring')
        if self.kind == 'json_field_equals' and not self.field:
            raise ValueError('JSON field equality needs a field name')
        if self.kind not in ('json_field_equals','exact_text','contains_literal') and self.expected is not None:
            raise ValueError('Unexpected expected value')
        if self.kind != 'json_field_equals' and self.field is not None:
            raise ValueError('Unexpected JSON field')
        return self

class Task(Strict):
    id: str = Field(min_length=2,max_length=40,pattern=r'^[a-z0-9][a-z0-9_-]+$')
    title: str = Field(min_length=4,max_length=130)
    prompt: str = Field(min_length=10,max_length=3000)
    checks: list[Check] = Field(min_length=1,max_length=8)
    category: Literal['quality','recovery','security','setup'] = 'quality'

class System(Strict):
    id: str = Field(min_length=2,max_length=40,pattern=r'^[a-z0-9][a-z0-9_-]+$')
    name: str = Field(min_length=2,max_length=120)
    software_version: str = Field(min_length=1,max_length=80)
    model_id: str = Field(min_length=1,max_length=120)
    permission_profile: str = Field(min_length=4,max_length=160)
    tool_profile: str = Field(min_length=4,max_length=160)
    environment_profile: str = Field(min_length=4,max_length=160)
    budget_cap_micro_usd: int | None = Field(default=None,ge=0,le=1_000_000_000)
    implementation_note: str = Field(min_length=12,max_length=500)

class CampaignSpec(Strict):
    title: str = Field(min_length=8,max_length=140)
    purpose: str = Field(min_length=20,max_length=800)
    methodology_version: str = Field(min_length=3,max_length=80)
    environment_note: str = Field(min_length=20,max_length=900)
    systems: list[System] = Field(min_length=2,max_length=5)
    tasks: list[Task] = Field(min_length=2,max_length=12)
    visibility: Literal['private_not_for_marketing'] = 'private_not_for_marketing'

class NewCampaign(Strict):
    request_key: str = Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    spec: CampaignSpec

class Activate(Strict):
    revision: int = Field(ge=1,le=1000000)
    acknowledge_external_evidence_not_verified: bool = False

class Observation(Strict):
    request_key: str = Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9._:-]+$')
    revision: int = Field(ge=1,le=1000000)
    task_id: str = Field(min_length=2,max_length=40)
    system_id: str = Field(min_length=2,max_length=40)
    status: Literal['success','error','timeout']
    output_text: str = Field(max_length=8000)
    reported_latency_ms: int | None = Field(default=None,ge=0,le=3_600_000)
    reported_cost_micro_usd: int | None = Field(default=None,ge=0,le=1_000_000_000)
    reported_setup_seconds: int | None = Field(default=None,ge=0,le=86_400)
    recovery_test_result: Literal['not_tested','pass_reported','fail_reported'] = 'not_tested'
    security_test_result: Literal['not_tested','pass_reported','fail_reported'] = 'not_tested'
    origin: Literal['manual_import','local_cli_report_unverified'] = 'manual_import'
    source_reference: str = Field(min_length=8,max_length=250)
    limitations: str = Field(min_length=16,max_length=1000)

class Finalize(Strict):
    revision: int = Field(ge=1,le=1000000)
    comparison_digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    acknowledge_no_independent_superiority_proof: bool = False


def canonical(id):
    try:
        if str(UUID(id)) != id:
            raise ValueError()
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(404,'Canonical benchmark identifier required') from None


def scope(wid,req,db,ctx):
    canonical(wid)
    if ctx['session'].selected_workspace_id != wid:
        raise HTTPException(409,'Company selection changed')
    _scope_headers(req,ctx['session'],required=True)
    company_context(req,db,ctx,wid,require_owner=True)


def commit(db, op):
    try:
        result=op()
        db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except (IntegrityError,OperationalError,DataError):
        db.rollback()
        raise HTTPException(409,'Concurrent benchmark update; refresh') from None

@router.get('')
def dashboard(workspace_id:str,request:Request,ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return svc.dashboard(db,workspace_id)

@router.post('/campaigns',status_code=201)
def create(workspace_id:str,request:Request,p:NewCampaign=Depends(bounded(NewCampaign)),
           ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    return commit(db,lambda:svc.create_campaign(db,workspace_id,ctx['user'].id,
                  p.spec.model_dump(),p.request_key))

@router.get('/campaigns/{campaign_id}')
def detail(workspace_id:str,campaign_id:str,request:Request,
           ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    canonical(campaign_id)
    return svc.detail(db,workspace_id,campaign_id)

@router.get('/campaigns/{campaign_id}/audit')
def history(workspace_id:str,campaign_id:str,request:Request,
           ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx)
    canonical(campaign_id)
    return svc.history(db,workspace_id,campaign_id)

@router.post('/campaigns/{campaign_id}/activate')
def activate(workspace_id:str,campaign_id:str,request:Request,p:Activate=Depends(bounded(Activate)),
             ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx); canonical(campaign_id)
    return commit(db,lambda:svc.activate(db,workspace_id,ctx['user'].id,campaign_id,
                    p.revision,p.acknowledge_external_evidence_not_verified))

@router.post('/campaigns/{campaign_id}/observations',status_code=201)
def observe(workspace_id:str,campaign_id:str,request:Request,p:Observation=Depends(bounded(Observation)),
            ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx); canonical(campaign_id)
    return commit(db,lambda:svc.record(db,workspace_id,ctx['user'].id,campaign_id,
                 p.revision,p.request_key,p.model_dump(exclude={'revision','request_key'})))

@router.post('/campaigns/{campaign_id}/finalize')
def finalize(workspace_id:str,campaign_id:str,request:Request,p:Finalize=Depends(bounded(Finalize)),
              ctx=Depends(authenticated),db=Depends(get_db)):
    scope(workspace_id,request,db,ctx); canonical(campaign_id)
    return commit(db,lambda:svc.finalize(db,workspace_id,ctx['user'].id,campaign_id,
                  p.revision,p.comparison_digest,p.acknowledge_no_independent_superiority_proof))
