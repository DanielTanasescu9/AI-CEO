"""Bounded, authenticated v1 control channel for an operator-owned local runner.
No shell commands, host paths, images, environment variables or network settings
are supplied by an application request. Socket transport is local only.
"""
from __future__ import annotations
import hashlib, hmac, json, os, re, socket, time, uuid
from pathlib import PurePosixPath

VERSION='aiceo-execution-v1'
MAX_FRAME=8_500_000
MAX_RESPONSE=80_000
MAX_SOURCE=4_000_000
CHECKS={
    'backend_compile':('python','-I','-B','-m','compileall','-q','backend'),
    'backend_tests':('python','-m','pytest','-q'),
    'frontend_typecheck':('./node_modules/.bin/tsc','--noEmit'),
    'frontend_build':('./node_modules/.bin/vite','build'),
}
CHECKS.update({'locked_'+name:cmd for name,cmd in list(CHECKS.items())})
DENIED={'.git','.gitmodules','.gitattributes','.npmrc','.pypirc','.env','.venv','node_modules','__pycache__','.ssh','.aws','id_rsa','id_ed25519','credentials.json'}

class ExecutionDenied(Exception): pass
class ExecutionUnavailable(ExecutionDenied): pass

def canonical(value):
    return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')

def digest(value): return hashlib.sha256(canonical(value)).hexdigest()

def valid_id(value):
    try: return isinstance(value,str) and str(uuid.UUID(value))==value
    except (ValueError,TypeError,AttributeError): return False

def safe_source_path(name):
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_.\-/]{1,160}',name) or name.startswith('/') or name.endswith('/') or '//' in name:
        raise ExecutionDenied('Invalid source path')
    parts=name.split('/')
    if len(parts)>10 or any(p in ('.','..') or p.lower() in DENIED or p.lower().startswith('.env') for p in parts):
        raise ExecutionDenied('Forbidden source path')
    return PurePosixPath(*parts)

def validate_spec(spec):
    if not isinstance(spec,dict): raise ExecutionDenied('Invalid operation')
    if spec.get('operation')=='python':
        if set(spec)!= {'operation','code'} or not isinstance(spec['code'],str) or not 1<=len(spec['code'].encode('utf-8'))<=12000 or '\0' in spec['code']:
            raise ExecutionDenied('Invalid Python payload')
    elif spec.get('operation')=='desktop_batch':
        from .desktop import validate_desktop_spec
        validate_desktop_spec(spec)
    elif spec.get('operation')=='browser_snapshot':
        if set(spec)!= {'operation','html','html_sha256','expected_image'} or not isinstance(spec['html'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9./:_-]{0,239}@sha256:[0-9a-f]{64}',str(spec['expected_image'])):
            raise ExecutionDenied('Invalid browser snapshot operation')
        try: raw=spec['html'].encode('utf-8')
        except UnicodeError:raise ExecutionDenied('Invalid browser snapshot UTF-8') from None
        if not 1<=len(raw)<=256000 or '\0' in spec['html'] or hashlib.sha256(raw).hexdigest()!=spec['html_sha256']:
            raise ExecutionDenied('Browser snapshot integrity or size mismatch')
    elif spec.get('operation')=='studio':
        locked=isinstance(spec.get('check'),str) and spec['check'].startswith('locked_')
        fields={'operation','check','files','tree_sha256'} | ({'expected_image','profile'} if locked else set())
        if set(spec)!=fields or spec['check'] not in CHECKS or not isinstance(spec['files'],dict) or not 1<=len(spec['files'])<=150:
            raise ExecutionDenied('Invalid Studio operation')
        rows=[];total=0;names=set(spec['files'])
        for name,body in spec['files'].items():
            path=safe_source_path(name)
            if any(str(parent) in names for parent in path.parents): raise ExecutionDenied('Conflicting paths')
            if not isinstance(body,str) or '\0' in body: raise ExecutionDenied('Invalid source content')
            raw=body.encode('utf-8');total+=len(raw)
            if len(raw)>150000 or total>MAX_SOURCE:raise ExecutionDenied('Source size limit exceeded')
            rows.append({'path':name,'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
        # Match the existing Studio revision hash (UTF-8, not the ASCII wire encoding).
        tree=hashlib.sha256(json.dumps(sorted(rows,key=lambda x:x['path']),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()
        if spec['tree_sha256']!=tree:raise ExecutionDenied('Source revision mismatch')
        if locked:
            from .studio_release import contract
            from fastapi import HTTPException
            try:
                c=contract(spec['files'],spec['profile'],spec['expected_image'])
                if spec['check'] not in c['checks']:raise ExecutionDenied('Check not part of locked profile')
            except (HTTPException,TypeError,ValueError,RecursionError):raise ExecutionDenied('Invalid locked build contract') from None
    else: raise ExecutionDenied('Unsupported operation')
    return spec

def signed(body,token):
    return {'body':body,'mac':hmac.new(token.encode('utf-8'),canonical(body),hashlib.sha256).hexdigest()}

def verified(envelope,token):
    if not isinstance(envelope,dict) or set(envelope)!= {'body','mac'} or not isinstance(envelope['mac'],str) or not isinstance(envelope['body'],dict):raise ExecutionDenied('Invalid envelope')
    if not hmac.compare_digest(signed(envelope['body'],token)['mac'],envelope['mac']):raise ExecutionDenied('Authentication failed')
    return envelope['body']

def read_frame(stream,limit):
    data=stream.readline(limit+1)
    if not data or len(data)>limit or not data.endswith(b'\n'):raise ExecutionDenied('Invalid frame size')
    def pairs(items):
        result={}
        for key,value in items:
            if key in result: raise ValueError('Duplicate JSON key')
            result[key]=value
        return result
    try: return json.loads(data,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Invalid number')))
    except (ValueError,UnicodeError,RecursionError):raise ExecutionDenied('Invalid JSON frame') from None

def configured():
    return bool(os.getenv('AI_CEO_EXECUTION_SOCKET') and len(os.getenv('AI_CEO_EXECUTION_TOKEN',''))>=32)

class RunnerClient:
    def __init__(self,path=None,token=None):
        self.path=path or os.getenv('AI_CEO_EXECUTION_SOCKET','')
        self.token=token or os.getenv('AI_CEO_EXECUTION_TOKEN','')
    def call(self,op,**args):
        if not self.path or len(self.token)<32:raise ExecutionUnavailable('Execution service not configured')
        body={'version':VERSION,'op':op,'issued_at':int(time.time()),'nonce':str(uuid.uuid4()),**args}
        try:
            raw=canonical(signed(body,self.token))+b'\n'
            if len(raw)>MAX_FRAME:raise ExecutionDenied('Request too large')
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
                conn.settimeout(110 if op=='run' else 25);conn.connect(self.path);conn.sendall(raw)
                with conn.makefile('rb') as stream:response=verified(read_frame(stream,MAX_RESPONSE),self.token)
            if response.get('version')!=VERSION or response.get('nonce')!=body['nonce'] or response.get('request_sha256')!=digest(body):raise ExecutionDenied('Response binding mismatch')
            if not response.get('ok'):raise ExecutionDenied(str(response.get('error','Runner rejected request'))[:200])
            if not isinstance(response.get('result'),dict):raise ExecutionDenied('Invalid result')
            return response['result']
        except (OSError,ValueError,TypeError,RecursionError) as exc:raise ExecutionUnavailable('Execution service unavailable or outcome unknown') from exc
    def doctor(self,operation):
        try: return self.call('doctor',operation=operation)
        except ExecutionDenied as exc: return {'ready':False,'reason':str(exc),'verified_host_isolation':False}
    def run(self,run_id,spec):
        if not valid_id(run_id):raise ExecutionDenied('Invalid execution id')
        validate_spec(spec)
        result=self.call('run',run_id=run_id,spec=spec)
        if result.get('run_id')!=run_id or result.get('spec_sha256')!=digest(spec):raise ExecutionDenied('Execution receipt mismatch')
        return result
