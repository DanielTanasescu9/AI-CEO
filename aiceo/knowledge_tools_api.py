"""Milestone 5 project-scoped knowledge and explicit owner-controlled tools.

Models cannot grant themselves permissions or directly call MCP/sandbox hosts.
All external calls here are owner-initiated and recorded; automatic tool loops
belong to a later milestone after full policy and isolation verification.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, update
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from jsonschema import Draft202012Validator, ValidationError
from .security import identity, get_db
from .models import (KnowledgeChunk, KnowledgeDocument, StoredArtifact, ToolGrant, MCPConnection, ToolInvocation,
                     Project, Agent, AuditEvent, Run, now, ToolConnectorProfile, ToolRequestReceipt, Membership)
from .services import audit, within
from .knowledge import create_document, search, view, remove_document, active, chunk_text, sha, citation
from . import knowledge_ingest as ki
from .sandbox import DockerSandbox, SandboxUnavailable
from .execution_protocol import configured as runner_configured, ExecutionDenied, validate_spec
from .execution_api import new_receipt as new_environment_receipt, dispatch as dispatch_environment, mark_unknown as mark_environment_unknown, sync_origin as sync_environment_origin
from .models import EnvironmentExecution
from .read_tools import READ_TOOLS, read_tool
from .communication import TOOL_META, TOOLS as MAILBOX_TOOLS
from .team_tools import TOOL_META as TEAM_META, TOOLS as TEAM_TOOLS
from .memory import TOOL_META as MEMORY_META, TOOLS as MEMORY_TOOLS
from .skills import TOOL_META as SKILL_META, TOOLS as SKILL_TOOLS
from .mcp_client import MCPClient, MCPDenied, check_url, checked_schema
from .a2a_client import A2AClient
from .external_transport import ExternalDenied
from .workflows import canonical_hash
from .gateway import PreflightError

router=APIRouter(prefix='/api')

from .tool_registry import BUILTIN, describe, validate_input, validate_output, external_meta, A2A_SCHEMA

class NewKnowledge(BaseModel):
    project_id: str
    title: str=Field(min_length=2,max_length=180)
    body: str=Field(min_length=1,max_length=60000)
    source_type: str=Field(default='manual',pattern=r'^(manual|document|artifact|web|code)$')
    source_ref: str=Field(default='owner-provided',min_length=1,max_length=600)
    classification: str=Field(default='CONFIDENTIAL',pattern=r'^(PUBLIC|CONFIDENTIAL|LOCAL_ONLY)$')
    expires_at: datetime | None=None

class ImportArtifact(BaseModel):
    project_id: str
    artifact_id: str
    classification: str=Field(default='CONFIDENTIAL',pattern=r'^(PUBLIC|CONFIDENTIAL|LOCAL_ONLY)$')

class KnowledgeReview(BaseModel):
    source_sha256: str=Field(min_length=64,max_length=64)

class ToolPermission(BaseModel):
    project_id: str
    agent_id: str
    tool_id: str=Field(min_length=2,max_length=240)
    enabled: bool=True

class ToolExecute(BaseModel):
    project_id: str
    agent_id: str
    tool_id: str=Field(min_length=2,max_length=240)
    arguments: dict=Field(default_factory=dict)
    idempotency_key: str | None=Field(default=None,min_length=8,max_length=128,pattern=r"^[A-Za-z0-9._:-]+$")
    privacy_class: str=Field(default="LOCAL_ONLY",pattern=r"^(PUBLIC|CONFIDENTIAL|LOCAL_ONLY)$")
    confirm_external: bool=False

class NewMCP(BaseModel):
    name: str=Field(min_length=2,max_length=100)
    endpoint: str=Field(min_length=10,max_length=600)
    token_env: str | None=Field(default=None,max_length=120)
    protocol: str=Field(default="mcp",pattern=r"^(mcp|a2a)$")


def _mcp_client(request:Request):
    cfg=request.app.state.settings
    hosts=frozenset(h.strip().lower() for h in os.getenv('AI_CEO_MCP_ALLOWED_HOSTS','').split(',') if h.strip())
    return MCPClient(hosts,allow_private=os.getenv('AI_CEO_MCP_ALLOW_PRIVATE','0')=='1',
                     transport=getattr(request.app.state,'mcp_test_transport',None))


def _protocol(db,connection_id):
    p=db.get(ToolConnectorProfile,connection_id)
    return p.protocol if p else 'mcp'


def _a2a_client(request):
    hosts=frozenset(h.strip().lower() for h in os.getenv('AI_CEO_A2A_ALLOWED_HOSTS','').split(',') if h.strip())
    return A2AClient(hosts,allow_private=os.getenv('AI_CEO_A2A_ALLOW_PRIVATE','0')=='1',transport=getattr(request.app.state,'a2a_test_transport',None))


def _fresh(connection):
    return connection.checked_at is not None and (connection.checked_at.replace(tzinfo=timezone.utc) if connection.checked_at.tzinfo is None else connection.checked_at) > now()-timedelta(hours=24)

def _tool_meta(db,workspace_id,tool_id):
    if tool_id in BUILTIN:return describe(tool_id)
    if tool_id.startswith('app:'):
        from .application_integrations import authority,meta
        from .models import ApplicationConnector
        parts=tool_id.split(':')
        c=db.get(ApplicationConnector,parts[1]) if len(parts)==3 and parts[2]=='invoke' else None
        if not c or c.workspace_id!=workspace_id:raise HTTPException(404,'Connector unavailable')
        authority(db,c,False);return meta(c)
    parts=tool_id.split(':',2)
    if len(parts)!=3 or parts[0] not in ('mcp','a2a'):raise HTTPException(404,'Tool is not registered')
    connection=db.get(MCPConnection,parts[1])
    if not connection or connection.workspace_id!=workspace_id or not connection.enabled or _protocol(db,connection.id)!=parts[0]:raise HTTPException(404,'Connector unavailable')
    if not _fresh(connection):raise HTTPException(409,'Connector discovery expired; refresh before granting or invoking')
    tool=next((x for x in connection.discovered_tools or [] if x['name']==parts[2]),None)
    if tool is None:raise HTTPException(404,'External tool not discovered')
    if parts[0]=='mcp':
        if not tool.get('read_only_hint'):raise HTTPException(403,'Writable MCP tools are disabled')
        try:checked_schema(tool['inputSchema'])
        except MCPDenied as exc:raise HTTPException(409,'Remote schema no longer supported') from exc
    meta=external_meta(connection,tool,parts[0])
    profile=db.get(ToolConnectorProfile,connection.id)
    meta["definition_sha256"]=canonical_hash({"endpoint":connection.endpoint,"token_env":connection.token_env,"tool":tool,"card":profile.card_digest if profile else None})
    meta["discovery_generation"]=connection.checked_at.isoformat() if connection.checked_at else None
    return meta


def _capability_hash(details):
    return canonical_hash({k:v for k,v in details.items() if k not in ('checked_at','health')})


def _revoke_connector_grants(db,c):
    grants=db.scalars(select(ToolGrant).where(ToolGrant.workspace_id==c.workspace_id,ToolGrant.tool_id.like(_protocol(db,c.id)+':'+c.id+':%'))).all()
    count=sum(1 for g in grants if g.enabled)
    for g in grants:g.enabled=False
    return count


def _check_agent_project(db,workspace,project_id,agent_id):
    project=within(db,Project,project_id,workspace)
    agent=within(db,Agent,agent_id,workspace)
    if not agent.enabled:
        raise HTTPException(409,'Agent disabled')
    return project,agent


def _invocation_view(call):
    return {'id':call.id,'project_id':call.project_id,'agent_id':call.agent_id,
            'tool_id':call.tool_id,'args_sha256':call.args_hash,'state':call.state,
            'result':call.result,'error':call.error,'created_at':call.created_at,
            'finished_at':call.finished_at}

@router.get('/knowledge')
def documents(project_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,project_id,ctx['workspace_id'])
    records=db.scalars(select(KnowledgeDocument).where(
        KnowledgeDocument.workspace_id==ctx['workspace_id'],
        KnowledgeDocument.project_id==project_id).order_by(KnowledgeDocument.created_at.desc()).limit(250)).all()
    return [view(d) for d in records]

@router.post('/knowledge',status_code=201)
def create_knowledge(payload:NewKnowledge,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,payload.project_id,ctx['workspace_id'])
    if payload.expires_at:
        expiry = payload.expires_at
        if expiry.tzinfo is None:
            raise HTTPException(422,'Expiry must specify a timezone')
        if expiry <= datetime.now(timezone.utc):
            raise HTTPException(422,'Expiry must be in the future')
    doc=create_document(db,workspace_id=ctx['workspace_id'],project_id=payload.project_id,
        title=payload.title,body=payload.body,source_type=payload.source_type,
        source_ref=payload.source_ref,classification=payload.classification,
        expires_at=payload.expires_at)
    audit(db,ctx['workspace_id'],ctx['user'].id,'knowledge.ingested',
          {'document_id':doc.id,'sha256':doc.source_sha256,'quarantined':doc.injection_flag})
    db.commit()
    return view(doc)

@router.post('/knowledge/from-artifact',status_code=201)
def knowledge_from_artifact(payload:ImportArtifact,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,payload.project_id,ctx['workspace_id'])
    artifact=within(db,StoredArtifact,payload.artifact_id,ctx['workspace_id'])
    if artifact.project_id!=payload.project_id:
        raise HTTPException(403,'Artifact belongs to a different project')
    if not (artifact.content_type.startswith('text/') or artifact.content_type in
            {'application/json','application/xml','application/x-yaml'}):
        raise HTTPException(415,'Only plain-text, JSON and XML artifacts may be indexed')
    if artifact.byte_size>60000:
        raise HTTPException(413,'Artifact text exceeds 60 KB source limit')
    try:
        content=request.app.state.artifact_store.read(artifact.sha256)
        text=content.decode('utf-8','strict')
    except (ValueError,UnicodeError,FileNotFoundError):
        raise HTTPException(422,'Artifact checksum or UTF-8 verification failed')
    if not text or len(text)>60000 or any(ord(c)==0 for c in text):
        raise HTTPException(422,'Artifact is empty, binary, or too large')
    doc=create_document(db,workspace_id=ctx['workspace_id'],project_id=payload.project_id,
        title=artifact.filename,body=text,source_type='artifact',
        source_ref='artifact:'+artifact.id,classification=payload.classification)
    audit(db,ctx['workspace_id'],ctx['user'].id,'knowledge.imported_artifact',
          {'document_id':doc.id,'artifact_id':artifact.id,'quarantined':doc.injection_flag})
    db.commit();return view(doc)

@router.get('/knowledge/search')
def find_knowledge(project_id:str,q:str,reviewed_only:bool=False,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,project_id,ctx['workspace_id'])
    if not 2 <= len(q) <= 240:raise HTTPException(422,'Query must be 2–240 characters')
    return {'results':search(db,workspace_id=ctx['workspace_id'],project_id=project_id,
                             query=q,reviewed_only=reviewed_only)}

@router.post('/knowledge/ingest',status_code=201)
def ingest_file(response:Response,ctx=Depends(identity),db:Session=Depends(get_db),payload:ki.Ingest=Depends(ki.parse_ingest_request)):
    doc,created=ki.ingest(db,ctx['workspace_id'],payload)
    if created:audit(db,ctx['workspace_id'],ctx['user'].id,'knowledge.file_ingested',{'document_id':doc.id,'sha256':doc.source_sha256})
    result={**view(doc),'version_metadata':ki.metadata_view(db,doc)};db.commit()
    if not created:response.status_code=200
    return result

@router.get('/knowledge/relationships')
def relationships(project_id:str,q:str='',ctx=Depends(identity),db:Session=Depends(get_db)):
    if len(q)>240:raise HTTPException(422,'Query too long')
    return ki.graph(db,ctx['workspace_id'],project_id,q)

@router.get('/knowledge/{document_id}/citations/{chunk_id}')
def inspect_citation(document_id:str,chunk_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    doc=within(db,KnowledgeDocument,document_id,ctx['workspace_id']);within(db,Project,doc.project_id,doc.workspace_id)
    chunk=db.get(KnowledgeChunk,chunk_id)
    if not chunk or chunk.document_id!=doc.id or not citation(doc,chunk) or sha(doc.body)!=doc.source_sha256 or not ki.valid_metadata(db,doc) or doc.trust_state not in ('reviewed','untrusted') or not active(doc):raise HTTPException(404,'Citation unavailable')
    return {**citation(doc,chunk),'excerpt':chunk.excerpt,'chunk_sha256':chunk.sha256,'source_sha256':doc.source_sha256,'document_id':doc.id,'trust_state':doc.trust_state}

@router.get('/knowledge/{document_id}')
def knowledge_detail(document_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    doc=within(db,KnowledgeDocument,document_id,ctx['workspace_id'])
    within(db,Project,doc.project_id,ctx['workspace_id'])
    return {**view(doc,include_body=True),'version_metadata':ki.metadata_view(db,doc)}

@router.post('/knowledge/{document_id}/review')
def review_knowledge(document_id:str,payload:KnowledgeReview,ctx=Depends(identity),db:Session=Depends(get_db)):
    doc=within(db,KnowledgeDocument,document_id,ctx['workspace_id'])
    within(db,Project,doc.project_id,ctx['workspace_id'])
    if doc.injection_flag or doc.trust_state=='quarantined':
        raise HTTPException(409,'Quarantined source cannot enter model retrieval; remove or replace it')
    if doc.source_sha256!=payload.source_sha256 or hashlib.sha256(doc.body.encode()).hexdigest()!=doc.source_sha256:
        raise HTTPException(409,'Document content changed since ingestion')
    ki.review_version(db,doc)
    doc.trust_state='reviewed';doc.reviewed_at=now()
    audit(db,ctx['workspace_id'],ctx['user'].id,'knowledge.reviewed',
          {'document_id':doc.id,'sha256':doc.source_sha256})
    db.commit();return view(doc)

@router.post('/knowledge/{document_id}/revoke')
def revoke_knowledge(document_id:str,payload:KnowledgeReview,ctx=Depends(identity),db:Session=Depends(get_db)):
    doc=within(db,KnowledgeDocument,document_id,ctx['workspace_id'])
    ki.lock_project(db,doc.workspace_id,doc.project_id);db.refresh(doc)
    if doc.source_sha256!=payload.source_sha256:raise HTTPException(409,'Source hash changed')
    doc.trust_state='revoked';audit(db,doc.workspace_id,ctx['user'].id,'knowledge.revoked',{'document_id':doc.id});db.commit();return view(doc)

@router.post('/knowledge/{document_id}/reindex')
def reindex_knowledge(document_id:str,payload:KnowledgeReview,ctx=Depends(identity),db:Session=Depends(get_db)):
    doc=within(db,KnowledgeDocument,document_id,ctx['workspace_id'])
    ki.lock_project(db,doc.workspace_id,doc.project_id);db.refresh(doc)
    if doc.source_sha256!=payload.source_sha256 or sha(doc.body)!=doc.source_sha256 or not ki.valid_metadata(db,doc) or doc.trust_state not in ('reviewed','untrusted') or not active(doc):raise HTTPException(409,'Source cannot be reindexed')
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id==doc.id))
    for i,excerpt in enumerate(chunk_text(doc.body)):db.add(KnowledgeChunk(document_id=doc.id,ordinal=i,excerpt=excerpt,sha256=sha(excerpt)))
    audit(db,doc.workspace_id,ctx['user'].id,'knowledge.reindexed',{'document_id':doc.id});db.commit();return {'indexed':True,'previous_citations_invalidated':True}

@router.delete('/knowledge/{document_id}')
def delete_knowledge(document_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    doc=within(db,KnowledgeDocument,document_id,ctx['workspace_id'])
    within(db,Project,doc.project_id,ctx['workspace_id'])
    ki.lock_project(db,doc.workspace_id,doc.project_id);db.refresh(doc)
    reference={'document_id':doc.id,'source_sha256':doc.source_sha256}
    remove_document(db,doc)
    audit(db,ctx['workspace_id'],ctx['user'].id,'knowledge.deleted',reference)
    db.commit()
    return {'deleted':True,'cache_invalidated':True,'backup_purge_not_guaranteed':True}

@router.get('/tools/catalog')
def tool_catalog(project_id:str|None=None,agent_id:str|None=None,ctx=Depends(identity),db:Session=Depends(get_db)):
    from .application_integrations import catalogue
    entries=[describe(k) for k in BUILTIN]+catalogue(db,ctx['workspace_id'])
    for connection in db.scalars(select(MCPConnection).where(MCPConnection.workspace_id==ctx['workspace_id'],MCPConnection.enabled==True)).all():
        for item in connection.discovered_tools or []:
            meta=external_meta(connection,item,_protocol(db,connection.id),available=_fresh(connection))
            if not _fresh(connection):meta['health']='discovery_expired'
            entries.append(meta)
    if bool(project_id)!=bool(agent_id):raise HTTPException(422,"Provide both project and agent for scoped discovery")
    if project_id and agent_id:
        _check_agent_project(db,ctx["workspace_id"],project_id,agent_id)
        granted=set(db.scalars(select(ToolGrant.tool_id).where(ToolGrant.workspace_id==ctx["workspace_id"],ToolGrant.project_id==project_id,ToolGrant.agent_id==agent_id,ToolGrant.enabled==True)).all())
        return [dict(t,granted=True) for t in entries if t["available"] and t["id"] in granted]
    return entries

@router.get('/tools/grants')
def grants(project_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,project_id,ctx['workspace_id'])
    return [{'id':g.id,'project_id':g.project_id,'agent_id':g.agent_id,
             'tool_id':g.tool_id,'enabled':g.enabled}
            for g in db.scalars(select(ToolGrant).where(
                ToolGrant.workspace_id==ctx['workspace_id'],ToolGrant.project_id==project_id)).all()]

@router.post('/tools/grants')
def update_grant(payload:ToolPermission,ctx=Depends(identity),db:Session=Depends(get_db)):
    _check_agent_project(db,ctx['workspace_id'],payload.project_id,payload.agent_id)
    if payload.enabled:
        details=_tool_meta(db,ctx['workspace_id'],payload.tool_id)
        if payload.tool_id.startswith("app:") and (details["project_id"]!=payload.project_id or details["agent_id"]!=payload.agent_id):raise HTTPException(403,"Connector grant outside configured scope")
    grant=db.scalar(select(ToolGrant).where(ToolGrant.project_id==payload.project_id,
        ToolGrant.agent_id==payload.agent_id,ToolGrant.tool_id==payload.tool_id))
    if not grant:
        if not payload.enabled:raise HTTPException(404,'No grant to revoke')
        grant=ToolGrant(workspace_id=ctx['workspace_id'],project_id=payload.project_id,
                        agent_id=payload.agent_id,tool_id=payload.tool_id,enabled=True)
        db.add(grant)
    else:grant.enabled=payload.enabled
    audit(db,ctx['workspace_id'],ctx['user'].id,'tool.grant_changed',
          {'project_id':payload.project_id,'agent_id':payload.agent_id,
           'tool_id':payload.tool_id,'enabled':payload.enabled})
    db.commit()
    return {'grant_id':grant.id,'enabled':grant.enabled}

@router.post('/tools/execute')
def tool_execute(payload:ToolExecute,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    from .company_authority import owner_http, secret_reference
    owner_http(db,ctx['workspace_id'],ctx['user'].id)
    if payload.tool_id.startswith('app:'):raise HTTPException(403,'Use dedicated application operation approval API')
    if payload.tool_id.startswith(('research.','desktop.')):raise HTTPException(403,'Use dedicated owner research session API')
    if payload.tool_id.startswith('repo.') or payload.tool_id in MAILBOX_TOOLS+TEAM_TOOLS+MEMORY_TOOLS+SKILL_TOOLS:raise HTTPException(403,'Internal agent tools require an authenticated autonomous execution; use the dedicated owner APIs')
    project,agent=_check_agent_project(db,ctx['workspace_id'],payload.project_id,payload.agent_id)
    workspace=ctx['workspace_id'];actor=ctx['user'].id
    external=payload.tool_id.startswith(('mcp:','a2a:')) or payload.tool_id=='sandbox.python'
    try:
        serialized=json.dumps(payload.arguments,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
        if len(serialized)>20000:raise HTTPException(413,'Tool arguments exceed 20KB')
    except (ValueError,TypeError,RecursionError,UnicodeError):raise HTTPException(422,'Invalid tool arguments') from None
    request_hash=canonical_hash({'project':project.id,'agent':agent.id,'tool':payload.tool_id,'arguments':payload.arguments,'privacy':payload.privacy_class,'confirm_external':payload.confirm_external})
    def existing():
        if not payload.idempotency_key:return None
        return db.scalar(select(ToolRequestReceipt).where(ToolRequestReceipt.workspace_id==workspace,ToolRequestReceipt.request_key==payload.idempotency_key))
    def replay(receipt):
        if receipt.actor_id!=actor or receipt.request_hash!=request_hash:raise HTTPException(409,'Idempotency key conflict')
        prior=db.get(ToolInvocation,receipt.invocation_id)
        if prior is None:raise HTTPException(409,'Invocation receipt unavailable')
        env=db.scalar(select(EnvironmentExecution).where(EnvironmentExecution.tool_invocation_id==prior.id))
        return {'id':prior.id,'state':prior.state,'result':prior.result,'replayed':True,'requires_inspection':prior.state in ('started','outcome_unknown'),**({'environment_execution_id':env.id} if env else {})}
    old=existing()
    if old:return replay(old)
    details=_tool_meta(db,workspace,payload.tool_id)
    def has_grant():
        return db.scalar(select(ToolGrant.id).where(ToolGrant.workspace_id==workspace,ToolGrant.project_id==project.id,ToolGrant.agent_id==agent.id,ToolGrant.tool_id==payload.tool_id,ToolGrant.enabled==True)) is not None
    if not has_grant():
        audit(db,workspace,actor,'tool.permission_denied',{'project_id':project.id,'tool_id':payload.tool_id});db.commit()
        raise HTTPException(403,'Tool is not granted to this agent/project')
    validate_input(details,payload.arguments)
    if payload.tool_id.startswith(('mcp:','a2a:')) and (payload.privacy_class!='PUBLIC' or not payload.idempotency_key or not payload.confirm_external):raise HTTPException(422,'External connectors require public classification, explicit confirmation and a request key')
    if payload.tool_id=='sandbox.python' and not payload.arguments.get('confirm_experimental_execution'):raise HTTPException(403,'Explicit experiment confirmation required')
    use_runner=payload.tool_id=='sandbox.python' and os.getenv('AI_CEO_SANDBOX_EXPERIMENTAL')=='1' and runner_configured()
    environment_id=None;environment_dispatched=False;spec=None
    if use_runner:
        if payload.privacy_class!='LOCAL_ONLY' or not payload.idempotency_key:raise HTTPException(422,'Sandbox requires local-only classification and a request key')
        spec={'operation':'python','code':payload.arguments['code']}
        try:validate_spec(spec)
        except (ExecutionDenied,ValueError,TypeError):raise HTTPException(422,'Invalid execution payload') from None
    cap_hash=_capability_hash(details)
    call=ToolInvocation(workspace_id=workspace,project_id=project.id,agent_id=agent.id,tool_id=payload.tool_id,args_hash=hashlib.sha256(serialized).hexdigest(),state='started')
    try:
        db.add(call);db.flush()
        if payload.idempotency_key:db.add(ToolRequestReceipt(workspace_id=workspace,actor_id=actor,invocation_id=call.id,request_key=payload.idempotency_key,request_hash=request_hash,capability_hash=cap_hash))
        if use_runner:environment_id=new_environment_receipt(db,workspace,project.id,actor,'tool:'+call.id,spec,tool=call.id).id
        audit(db,workspace,actor,'tool.started',{'invocation_id':call.id,'tool_id':call.tool_id,'project_id':project.id,'capability_hash':cap_hash,'privacy':payload.privacy_class});db.commit()
    except IntegrityError:
        db.rollback();old=existing()
        if old:return replay(old)
        raise HTTPException(409,'Tool admission conflict') from None
    try:
        db.expire_all();_check_agent_project(db,workspace,payload.project_id,payload.agent_id)
        owner_http(db,workspace,actor,call.created_at)
        if not db.scalar(select(Membership.id).where(Membership.workspace_id==workspace,Membership.user_id==actor,Membership.role=='owner')):raise HTTPException(403,'Owner authority revoked')
        current=_tool_meta(db,workspace,payload.tool_id)
        if not has_grant() or _capability_hash(current)!=cap_hash:raise HTTPException(409,'Tool authority changed before dispatch')
        if payload.tool_id in READ_TOOLS:result,_=read_tool(db,workspace,project.id,payload.tool_id,payload.arguments)
        elif payload.tool_id=='sandbox.python':
            if not use_runner:raise SandboxUnavailable('Separate execution service disabled or unavailable')
            environment_dispatched=True;environment=dispatch_environment(db,environment_id,spec)
            if environment.state!='finished' or not environment.receipt or environment.receipt['result']['status'] not in ('PASS','FAIL'):
                raise SandboxUnavailable('Execution did not complete normally; inspect environment receipt')
            result=environment.receipt['result']
        elif payload.tool_id.startswith(('mcp:','a2a:')):
            from types import SimpleNamespace
            protocol,cid,name=payload.tool_id.split(':',2);connection=db.get(MCPConnection,cid)
            try:secret_reference(db,workspace,connection.token_env)
            except PreflightError as exc:raise HTTPException(403,str(exc)) from None
            target=SimpleNamespace(endpoint=connection.endpoint,token_env=connection.token_env)
            remote=next(t for t in connection.discovered_tools if t['name']==name);call_id=call.id
            db.rollback()  # admission is committed; no database read transaction during HTTP.
            if protocol=='mcp':result=_mcp_client(request).call_tool(target,remote,payload.arguments)
            else:result=_a2a_client(request).send(target,payload.arguments,call_id)
        else:raise HTTPException(404,'Tool implementation unavailable')
        raw=validate_output(details,result,bounded=payload.tool_id.startswith(("mcp:","a2a:")));text=raw.decode('utf-8')
        stored=({'sha256':hashlib.sha256(raw).hexdigest(),'not_retained':'external_result','capability_hash':cap_hash} if external else {'output':text[:12000],'truncated':len(text)>12000,'capability_hash':cap_hash})
        call.state='completed';call.result=stored;call.finished_at=now()
        audit(db,workspace,actor,'tool.completed',{'invocation_id':call.id,'tool_id':call.tool_id});db.commit()
        return {'id':call.id,'result':result,'state':call.state,'replayed':False,**({'environment_execution_id':environment_id} if environment_id else {})}
    except (HTTPException,MCPDenied,ExternalDenied,SandboxUnavailable,ExecutionDenied,ValueError,TypeError,RecursionError) as exc:
        if environment_id:
            if not environment_dispatched:
                env=db.get(EnvironmentExecution,environment_id);env.state='not_dispatched';env.updated_at=now()
            else:
                env=db.get(EnvironmentExecution,environment_id)
                if env and env.state=='finished':
                    sync_environment_origin(db,env)
                    if isinstance(exc,HTTPException):raise
                    raise HTTPException(503,'Runner operation did not complete normally; inspect environment receipt') from None
        call.state='outcome_unknown' if external else 'denied'
        call.error='External outcome uncertain; manual inspection required' if external else 'Access denied or invalid source'
        call.finished_at=now();audit(db,workspace,actor,'tool.'+call.state,{'invocation_id':call.id,'tool_id':call.tool_id});db.commit()
        if isinstance(exc,HTTPException):raise
        raise HTTPException(503 if external else 403,'External request failed or was denied' if external else 'Tool failed') from None

@router.get('/tools/invocations')
def invocations(project_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    within(db,Project,project_id,ctx['workspace_id'])
    return [_invocation_view(c) for c in db.scalars(select(ToolInvocation).where(
        ToolInvocation.workspace_id==ctx['workspace_id'],
        ToolInvocation.project_id==project_id).order_by(ToolInvocation.created_at.desc()).limit(100)).all()]

@router.get('/tools/invocations/{invocation_id}')
def invocation_detail(invocation_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    call=within(db,ToolInvocation,invocation_id,ctx['workspace_id'])
    receipt=db.scalar(select(ToolRequestReceipt).where(ToolRequestReceipt.workspace_id==ctx['workspace_id'],ToolRequestReceipt.invocation_id==call.id))
    env=db.scalar(select(EnvironmentExecution).where(EnvironmentExecution.tool_invocation_id==call.id))
    return {**_invocation_view(call),'environment_execution_id':env.id if env else None,'request_receipt':{'request_key':receipt.request_key,'request_hash':receipt.request_hash,'capability_hash':receipt.capability_hash,'actor_id':receipt.actor_id} if receipt else None,'replay_policy':'never_repeat_same_request_key','requires_inspection':call.state in ('started','outcome_unknown')}

@router.get('/sandbox/doctor')
def sandbox_doctor(ctx=Depends(identity)):
    return DockerSandbox(enabled=os.getenv('AI_CEO_SANDBOX_EXPERIMENTAL')=='1',
                         image=os.getenv('AI_CEO_SANDBOX_IMAGE','')).doctor()

@router.get('/mcp/connections')
def connections(ctx=Depends(identity),db:Session=Depends(get_db)):
    return [{'id':c.id,'name':c.name,'endpoint':c.endpoint,'token_env':c.token_env,
             'enabled':c.enabled,'tools':c.discovered_tools,'checked_at':c.checked_at,'protocol':_protocol(db,c.id)}
            for c in db.scalars(select(MCPConnection).where(MCPConnection.workspace_id==ctx['workspace_id'])).all()]

@router.post('/mcp/connections',status_code=201)
def new_connection(payload:NewMCP,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    from .company_authority import owner_http, secret_reference
    owner_http(db,ctx['workspace_id'],ctx['user'].id)
    try:secret_reference(db,ctx['workspace_id'],payload.token_env)
    except PreflightError as exc:raise HTTPException(403,str(exc)) from None
    client=_mcp_client(request) if payload.protocol=='mcp' else _a2a_client(request)
    hosts=client.allowed_hosts if payload.protocol=='mcp' else client.hosts
    try:check_url(payload.endpoint,hosts,allow_private=client.allow_private)
    except MCPDenied as exc:raise HTTPException(422,str(exc)) from exc
    prefix='MCP' if payload.protocol=='mcp' else 'A2A'
    if payload.token_env and not re.fullmatch(r'AI_CEO_'+prefix+r'_TOKEN_[A-Z0-9_]{1,90}',payload.token_env):raise HTTPException(422,'Only environment-backed connector token references are accepted')
    c=MCPConnection(workspace_id=ctx['workspace_id'],name=payload.name,endpoint=payload.endpoint,token_env=payload.token_env,enabled=False)
    db.add(c);db.flush();db.add(ToolConnectorProfile(connection_id=c.id,protocol=payload.protocol))
    audit(db,ctx['workspace_id'],ctx['user'].id,'mcp.registered',{'connection_id':c.id,'name':c.name})
    db.commit()
    return {'id':c.id,'enabled':False}

@router.post('/mcp/connections/{connection_id}/connect')
def connect_mcp(connection_id:str,request:Request,ctx=Depends(identity),db:Session=Depends(get_db)):
    c=within(db,MCPConnection,connection_id,ctx['workspace_id'])
    from .company_authority import owner_http, secret_reference
    owner_http(db,c.workspace_id,ctx['user'].id)
    try:secret_reference(db,c.workspace_id,c.token_env)
    except PreflightError as exc:raise HTTPException(403,str(exc)) from None
    from types import SimpleNamespace
    protocol=_protocol(db,c.id);profile=db.get(ToolConnectorProfile,c.id)
    workspace=c.workspace_id;actor=ctx['user'].id;old_checked=c.checked_at;old_enabled=c.enabled
    old_tools=c.discovered_tools;old_card=profile.card_digest if profile else None
    target=SimpleNamespace(endpoint=c.endpoint,token_env=c.token_env)
    db.rollback()  # No DB transaction spans discovery network requests.
    failure=False
    try:
        if protocol=='mcp':discovered=_mcp_client(request).list_tools(target);card_hash=None
        elif protocol=='a2a':discovered,card_hash=_a2a_client(request).discover(target)
        else:raise ExternalDenied('Unsupported connector protocol')
    except (MCPDenied,ExternalDenied,ValidationError,ValueError,TypeError,RecursionError):
        failure=True;discovered=[];card_hash=None
    # An owner disconnect or competing discovery invalidates the stale request.
    changed=db.execute(update(MCPConnection).where(MCPConnection.id==connection_id,MCPConnection.workspace_id==workspace,
        MCPConnection.checked_at==old_checked,MCPConnection.enabled==old_enabled).values(enabled=not failure,discovered_tools=discovered,checked_at=now()).execution_options(synchronize_session=False))
    if changed.rowcount!=1:
        db.rollback();raise HTTPException(409,'Connector changed during discovery; refresh')
    db.expire_all();c=within(db,MCPConnection,connection_id,workspace)
    if failure or old_tools!=discovered or old_card!=card_hash:_revoke_connector_grants(db,c)
    profile=db.get(ToolConnectorProfile,c.id)
    if profile:profile.card_digest=card_hash
    audit(db,workspace,actor,'connector.discovery_failed' if failure else 'mcp.connected',{'connection_id':c.id,'tools':len(discovered)})
    db.commit()
    if failure:raise HTTPException(502,'Connector discovery failed or was denied')
    return {'id':c.id,'tools':discovered,'enabled':True}

@router.post('/mcp/connections/{connection_id}/disconnect')
def disconnect_mcp(connection_id:str,ctx=Depends(identity),db:Session=Depends(get_db)):
    c=within(db,MCPConnection,connection_id,ctx['workspace_id'])
    c.enabled=False;c.discovered_tools=[];c.checked_at=now()
    count=_revoke_connector_grants(db,c)
    audit(db,ctx['workspace_id'],ctx['user'].id,'mcp.disconnected',
          {'connection_id':c.id,'revoked_grants':count})
    db.commit()
    return {'disabled':True,'revoked_grants':count}
