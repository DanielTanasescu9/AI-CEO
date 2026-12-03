"""Optional owner-reviewed JSON HTTP operations. No arbitrary URLs, model secrets or replay."""
import os,re,json,hmac,hashlib
from datetime import datetime,timezone
from urllib.parse import urlsplit
from fastapi import HTTPException
from sqlalchemy import select
from .models import ApplicationConnector,ToolGrant,Agent,Project,Membership,now
from .workflows import canonical_hash
from .external_transport import resolve,ExternalDenied,strict_json,exchange
from .mcp_client import checked_schema,MCPDenied
from .tool_registry import validate_input,validate_output

MAX_BODY=12000
KEY_RE=re.compile(r'^[A-Za-z0-9._:-]{8,100}$')
ENV_RE=re.compile(r'^AI_CEO_APP_SECRET_[A-Z0-9_]{1,80}$')
def aware(t):return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
def fail(code,message):raise HTTPException(code,message)
def hosts():return frozenset(x.strip().lower() for x in os.getenv('AI_CEO_APP_ALLOWED_HOSTS','').split(',') if x.strip())
def local():return os.getenv('AI_CEO_APP_ALLOW_LOOPBACK')=='1'
def tool_id(c):return 'app:'+c.id+':invoke'
def endpoint_check(endpoint):
    try:resolve(endpoint,hosts(),local())
    except ExternalDenied:fail(422,'Application endpoint denied by network policy')
def schema_check(schema):
    try:
        checked_schema(schema)
        if 'x-mcp-header' in json.dumps(schema):raise ValueError()
    except (MCPDenied,ValueError,TypeError):fail(422,'Unsupported bounded JSON schema')
def contract_valid(c):return c.contract_hash==canonical_hash(c.contract)
def operator_binding(c):
    # Bind secrets to exact generated connector ID, endpoint and contract hash. Only operator can supply this mapping.
    try:
        bindings=strict_json(os.getenv('AI_CEO_APP_BINDINGS','{}'));b=bindings[c.id]
        if set(b)-{'endpoint','contract_hash','version','token_env','webhook_env','credential_expires_at'} or b['endpoint']!=c.contract['endpoint'] or b['contract_hash']!=c.contract_hash or not isinstance(b['version'],str) or not KEY_RE.fullmatch(b['version']):raise ValueError()
        expiry=b.get("credential_expires_at")
        if expiry is not None:
            dt=datetime.fromisoformat(expiry)
            if dt.tzinfo is None or dt<=now():raise ValueError()
        secrets={}
        for k in ('token_env','webhook_env'):
            name=b.get(k)
            if name is None:continue
            if not isinstance(name,str) or not ENV_RE.fullmatch(name) or name.startswith('AI_CEO_APP_SECRET_CHANNEL_'):raise ValueError()
            value=os.getenv(name,'')
            if not 16<=len(value)<=2048 or not value.isascii() or any(ord(x)<33 or ord(x)>126 for x in value):raise ValueError()
            secrets[k]=value
        if c.contract['auth']=='bearer' and 'token_env' not in secrets:raise ValueError()
        if c.contract['auth']=='none' and 'token_env' in secrets:raise ValueError()
        if bool(c.contract['webhook_schema'])!=('webhook_env' in secrets):raise ValueError()
        if 'token_env' in secrets and secrets.get('webhook_env')==secrets['token_env']:raise ValueError()
        binding_hash=canonical_hash(b)
        # Bind the prepared approval to actual credential rotation as well as operator version; no raw credential is persisted.
        proofs={k:hmac.new(v.encode(),("AI-CEO application approval "+c.id+" "+binding_hash+" "+k).encode(),hashlib.sha256).hexdigest() for k,v in secrets.items()}
        return canonical_hash({"binding":binding_hash,"proofs":proofs}),secrets
    except (KeyError,ValueError,TypeError,AttributeError,RecursionError):fail(409,'Operator connector binding or credential unavailable')
def authority(db,c,require_grant=True):
    from .company_authority import owner_http
    owner_http(db,c.workspace_id,c.actor_id,c.created_at)
    if not contract_valid(c):fail(409,'Connector contract integrity mismatch')
    if not c.enabled or aware(c.expires_at)<=now():fail(409,'Connector disabled or expired')
    a=db.get(Agent,c.agent_id);p=db.get(Project,c.project_id)
    if not p or p.workspace_id!=c.workspace_id or not a or a.workspace_id!=c.workspace_id or not a.enabled or not db.scalar(select(Membership.id).where(Membership.workspace_id==c.workspace_id,Membership.user_id==c.actor_id,Membership.role=='owner')):fail(403,'Connector authority revoked')
    if require_grant and not db.scalar(select(ToolGrant.id).where(ToolGrant.workspace_id==c.workspace_id,ToolGrant.project_id==c.project_id,ToolGrant.agent_id==c.agent_id,ToolGrant.tool_id==tool_id(c),ToolGrant.enabled==True)):fail(403,'Scoped connector tool grant required')
    endpoint_check(c.contract['endpoint']);return operator_binding(c)
def meta(c,available=True):
    return {'id':tool_id(c),'version':'1.0.0','risk':'external_read' if c.contract['method']=='GET' else 'external_write','description':c.contract['name']+' — owner-reviewed JSON operation','schema':c.contract['input_schema'],'output_schema':c.contract['output_schema'],'available':available,'health':'available' if available else 'blocked','contract_version':'1.0','execution_mode':'owner','required_grant':True,'scope':'workspace/project/agent','owner_confirmation':True,'input_max_bytes':MAX_BODY,'observation_max_bytes':MAX_BODY,'provenance':'external_untrusted','connector_id':c.id,'protocol':'application_http','definition_sha256':c.contract_hash,'project_id':c.project_id,'agent_id':c.agent_id}
def catalogue(db,w):
    result=[]
    for c in db.scalars(select(ApplicationConnector).where(ApplicationConnector.workspace_id==w)).all():
        if not contract_valid(c):continue
        try:authority(db,c,False);ok=True
        except HTTPException:ok=False
        result.append(meta(c,ok))
    return result

def validate_args(c,args):
    validate_input(meta(c),args)
    if c.contract['method']=='GET' and any(type(v) not in (str,int,float,bool) for v in args.values()):fail(422,'GET arguments must be scalar query values')
def check_secrets(args,secrets):
    text=json.dumps(args,ensure_ascii=False,allow_nan=False)
    if any(secret in text for secret in secrets.values()):fail(422,'Credentials must not be included in operation arguments')

def call(c,args,secrets,operation_id,transport=None):
    headers={'Accept':'application/json','Idempotency-Key':operation_id}
    if c.contract['auth']=='bearer':headers['Authorization']='Bearer '+secrets['token_env']
    method=c.contract['method']
    raw,h=exchange(c.contract['endpoint'],hosts(),allow_private=local(),transport=transport,method=method,headers=headers,payload=args if method!='GET' else None,params=args if method=='GET' else None,max_bytes=MAX_BODY,timeout=8)
    if h.get('content-type','').split(';')[0].strip().lower()!='application/json':raise ExternalDenied('Expected JSON response')
    response=strict_json(raw)
    validate_output(meta(c),response)
    # Never retain credentials or reflected remote content. Return only hash and size as durable evidence.
    if any(secret.encode() in raw or secret in json.dumps(response,ensure_ascii=False) for secret in secrets.values()):raise ExternalDenied('Credential reflection denied')
    return {'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'untrusted':True,'schema_valid':True,'content_retained':False},response
