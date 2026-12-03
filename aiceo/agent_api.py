"""Owner API for the native autonomous engine, with idempotent admission."""
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .security import identity,get_db
from .models import AgentExecution, Project, Agent, Provider, now
from .services import within,audit
from .agent_engine import admit,job_view,lock,cancel
from .gateway import PreflightError
from .workflows import canonical_hash
from . import research_agent_tools

router=APIRouter(prefix='/api/agent-executions')

class StartExecution(BaseModel):
    model_config=ConfigDict(extra='forbid')
    idempotency_key:str=Field(min_length=8,max_length=128,pattern=r'^[A-Za-z0-9._:-]+$')
    project_id:str
    agent_id:str
    provider_id:str
    objective:str=Field(min_length=5,max_length=6000)
    privacy_class:Literal['PUBLIC','CONFIDENTIAL','LOCAL_ONLY']='LOCAL_ONLY'
    tools:list[Literal['project.status','knowledge.search','knowledge.read','mailbox.send','mailbox.read','mailbox.ack','mailbox.peers','memory.search','memory.propose','skill.search','skill.apply','skill.propose','skill.history','repo.list','repo.inspect','repo.read','repo.search','research.results','research.evidence']]=Field(default_factory=list,max_length=19)
    skill_trial_id:str|None=Field(default=None,min_length=1,max_length=36)
    require_evidence:bool=True
    # Milestone 70: exact owner-pinned receipts, not an unrestricted agent web tool.
    research_source_ids:list[str]=Field(default_factory=list,max_length=5)
    research_search_ids:list[str]=Field(default_factory=list,max_length=5)
    require_research_citations:bool=False
    max_steps:int=Field(default=4,ge=1,le=12)
    max_seconds:int=Field(default=300,ge=10,le=1800)
    max_output_tokens:int=Field(default=512,ge=128,le=2048)
    max_total_tokens:int=Field(default=30000,ge=512,le=200000)
    max_cost_micro:int=Field(default=100000,ge=0,le=100000000)

@router.get('')
def list_jobs(ctx=Depends(identity),db:Session=Depends(get_db)):
    rows=db.scalars(select(AgentExecution).where(AgentExecution.workspace_id==ctx['workspace_id']).order_by(AgentExecution.created_at.desc()).limit(100)).all()
    return [job_view(db,j) for j in rows]

@router.get('/{job_id}')
def detail(job_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    return job_view(db,within(db,AgentExecution,job_id,ctx['workspace_id']),True)

@router.post('',status_code=201)
def start(payload:StartExecution,response:Response,ctx=Depends(identity),db:Session=Depends(get_db)):
    workspace=ctx['workspace_id'];actor=ctx['user'].id
    if payload.idempotency_key.startswith(('team:','schedule:','event:','executive:')):raise HTTPException(422,'Reserved internal request key namespace')
    config=payload.model_dump(mode='json',exclude={'idempotency_key','project_id','agent_id','provider_id','objective'})
    config['tools']=sorted(set(config['tools']))
    if config.get('skill_trial_id') is None:config.pop('skill_trial_id',None)
    source_ids=config.pop('research_source_ids',[])
    search_ids=config.pop('research_search_ids',[])
    cited=config.get('require_research_citations',False)
    if len(set(source_ids))!=len(source_ids) or len(set(search_ids))!=len(search_ids):
        raise HTTPException(422,'Duplicate research source/receipt identifiers')
    if any(t in config['tools'] for t in research_agent_tools.TOOLS) or source_ids or search_ids or cited:
        if payload.privacy_class!='LOCAL_ONLY':
            raise HTTPException(422,'External research captures require LOCAL_ONLY agent context')
        if not source_ids and not search_ids:
            raise HTTPException(422,'Pin reviewed captures or completed search receipts before using agent research tools')
        if source_ids and 'research.evidence' not in config['tools'] or search_ids and 'research.results' not in config['tools']:
            raise HTTPException(422,'Research receipt must have its matching read-only tool')
        if cited and (not source_ids or not payload.require_evidence or 'research.evidence' not in config['tools']):
            raise HTTPException(422,'Cited research requires a reviewed capture, research.evidence and required evidence')
        provider=within(db,Provider,payload.provider_id,workspace)
        if provider.category!='local':
            raise HTTPException(403,'Private LOCAL_ONLY web captures require a local model endpoint')
        from .company_authority import owner_http
        owner_http(db,workspace,actor)
        if source_ids:
            config['research_sources']=[research_agent_tools.source_catalog(db,workspace,payload.project_id,payload.agent_id,actor,doc_id)
                for doc_id in source_ids]
        if search_ids:
            config['research_searches']=[research_agent_tools.search_catalog(db,workspace,payload.project_id,payload.agent_id,actor,rid)
                for rid in search_ids]
        for tool in research_agent_tools.TOOLS:
            if tool in config['tools'] and not research_agent_tools.granted(db,workspace,payload.project_id,payload.agent_id,tool):
                raise HTTPException(403,'Required research read-tool grant missing')
    else:
        config.pop('require_research_citations',None)
    if any(t.startswith('skill.') for t in config['tools']):
        if config['privacy_class']!='LOCAL_ONLY' or any(t.startswith(('mailbox.','memory.','team.')) for t in config['tools']):raise HTTPException(422,'Skills currently require standalone local-only execution without mailbox, team or memory tools')
    fingerprint=canonical_hash({'project':payload.project_id,'agent':payload.agent_id,'provider':payload.provider_id,'objective':payload.objective,'config':config})
    def existing():return db.scalar(select(AgentExecution).where(AgentExecution.workspace_id==workspace,AgentExecution.request_key==payload.idempotency_key))
    def replay(j):
        if j.request_hash!=fingerprint:raise HTTPException(409,'Idempotency key already used with a different execution')
        response.status_code=200;return job_view(db,j,True)
    old=existing()
    if old:return replay(old)
    try:
        for cls,id in [(Project,payload.project_id),(Agent,payload.agent_id),(Provider,payload.provider_id)]:within(db,cls,id,workspace)
        job=AgentExecution(workspace_id=workspace,actor_id=actor,project_id=payload.project_id,agent_id=payload.agent_id,
            provider_id=payload.provider_id,request_key=payload.idempotency_key,request_hash=fingerprint,objective=payload.objective,
            config=config,deadline=now()+timedelta(seconds=payload.max_seconds))
        db.add(job);db.flush();admit(db,job,[])
        audit(db,workspace,actor,'agent.execution_admitted',{'execution_id':job.id,'request_hash':fingerprint},job.active_run_id)
        db.commit();return job_view(db,job,True)
    except (IntegrityError,HTTPException,PreflightError) as exc:
        db.rollback();old=existing()
        if old:return replay(old)
        if isinstance(exc,PreflightError):raise HTTPException(409,str(exc)) from exc
        if isinstance(exc,IntegrityError):raise HTTPException(409,'Execution admission conflict') from exc
        raise

@router.post('/{job_id}/cancel')
def stop(job_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,AgentExecution,job_id,ctx['workspace_id'])
    job=lock(db,job_id,ctx['workspace_id'])
    if job is None:raise HTTPException(409,'Execution is already terminal')
    cancel(db,job);db.commit();return job_view(db,job,True)
