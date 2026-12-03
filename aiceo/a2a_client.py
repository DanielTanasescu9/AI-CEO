"""Explicitly limited A2A 0.3.0 JSON-RPC text-only client. No remote task automation."""
import hashlib,json,os,re
from urllib.parse import urlsplit,urlunsplit
from .external_transport import exchange,strict_json,ExternalDenied
from .tool_registry import A2A_SCHEMA

VERSION='0.3.0'

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

class A2AClient:
    def __init__(self,hosts,allow_private=False,transport=None):self.hosts=hosts;self.allow_private=allow_private;self.transport=transport
    def _json(self,url,method='GET',payload=None,token_env=None):
        headers={'Accept':'application/json'}
        if token_env:
            if not re.fullmatch(r'AI_CEO_A2A_TOKEN_[A-Z0-9_]{1,90}',token_env) or not os.getenv(token_env):raise ExternalDenied('A2A credential unavailable')
            headers['Authorization']='Bearer '+os.environ[token_env]
        if payload is not None:headers['Content-Type']='application/json'
        raw,h=exchange(url,self.hosts,allow_private=self.allow_private,transport=self.transport,method=method,headers=headers,payload=payload,max_bytes=64000)
        if 'application/json' not in h.get('content-type','').lower():raise ExternalDenied('Expected JSON response')
        try:data=strict_json(raw)
        except (ValueError,RecursionError,UnicodeError) as exc:raise ExternalDenied('Invalid A2A JSON') from exc
        if not isinstance(data,dict):raise ExternalDenied('Invalid A2A object')
        return data
    def discover(self,connection):
        p=urlsplit(connection.endpoint);url=urlunsplit((p.scheme,p.netloc,'/.well-known/agent-card.json','',''))
        card=self._json(url)
        if (not isinstance(card.get('defaultInputModes'),list) or not isinstance(card.get('defaultOutputModes'),list) or card.get('protocolVersion')!=VERSION or card.get('url')!=connection.endpoint or
            card.get('preferredTransport','JSONRPC')!='JSONRPC' or not isinstance(card.get('name'),str) or
            not isinstance(card.get('skills'),list) or not isinstance(card.get('capabilities'),dict) or
            'text/plain' not in (card.get('defaultInputModes') or []) or 'text/plain' not in (card.get('defaultOutputModes') or [])):
            raise ExternalDenied('Unsupported A2A card or endpoint mismatch')
        if card.get('capabilities',{}).get('extensions'):raise ExternalDenied('A2A extensions not supported')
        security=card.get('security') or []
        if security:
            schemes=card.get('securitySchemes') or {}
            if not isinstance(schemes,dict) or not isinstance(security,list) or not any(isinstance(option,dict) and len(option)==1 and isinstance(schemes.get(next(iter(option))),dict) and schemes[next(iter(option))].get('type')=='http' and str(schemes[next(iter(option))].get('scheme','')).lower()=='bearer' for option in security) or not connection.token_env:
                raise ExternalDenied('Unsupported A2A authentication')
        return [{'name':'send','inputSchema':A2A_SCHEMA,'read_only_hint':False,'description':'Public text only; owner-authorized remote message'}],digest(card)
    def send(self,connection,args,request_id):
        request={'jsonrpc':'2.0','id':request_id,'method':'message/send','params':{'message':{'kind':'message','role':'user','messageId':request_id,'parts':[{'kind':'text','text':args['text']}]},'configuration':{'acceptedOutputModes':['text/plain'],'blocking':True}}}
        data=self._json(connection.endpoint,'POST',request,connection.token_env)
        if data.get('jsonrpc')!='2.0' or data.get('id')!=request_id or 'error' in data:raise ExternalDenied('A2A response mismatch or remote error')
        result=data.get('result')
        if not isinstance(result,dict) or result.get('kind')!='message' or result.get('role')!='agent' or not isinstance(result.get('messageId'),str):raise ExternalDenied('Only direct agent messages supported; inspect remote task manually')
        parts=result.get('parts')
        if not isinstance(parts,list) or not 1<=len(parts)<=16 or any(not isinstance(p,dict) or p.get('kind')!='text' or not isinstance(p.get('text'),str) for p in parts):raise ExternalDenied('Unsupported A2A message parts')
        text='\n'.join(p['text'] for p in parts); raw=text.encode()
        return {'content':raw[:8000].decode('utf-8','ignore'),'truncated':len(raw)>8000,'untrusted':True,'source':'a2a_external','remote_message_id':result['messageId'][:128]}
