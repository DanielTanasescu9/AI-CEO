"""Restricted MCP 2026-07-28 Streamable HTTP JSON/SSE client.

Remote servers are explicitly selected by the owner; descriptions and results
remain untrusted. Stateless 2026 JSON and bounded SSE subset, no OAuth or legacy handshake.
The shared transport connects to a validated IP and preserves TLS SNI and Host.
"""
from __future__ import annotations
import base64
import ipaddress
import json
import os
import re
import socket
from urllib.parse import urlsplit
import httpx
from jsonschema import Draft202012Validator, SchemaError, ValidationError
from .external_transport import resolve, exchange, strict_json, ExternalDenied

VERSION='2026-07-28'
HEADER_NAME=re.compile(r'^[A-Za-z0-9_\-]{1,100}$')

class MCPDenied(Exception):
    pass


def check_url(url: str, allowlist: set[str] | frozenset[str], *, allow_private=False) -> str:
    try:return resolve(url,allowlist,allow_private)[0]
    except ExternalDenied as exc:raise MCPDenied(str(exc)) from exc


def checked_schema(schema):
    # Strict supported subset. Never resolve references or evaluate regex supplied by a remote server.
    allowed={'type','properties','required','additionalProperties','items','minItems','maxItems','minLength','maxLength','minimum','maximum','exclusiveMinimum','exclusiveMaximum','enum','const','title','description','default','x-mcp-header'}
    def walk(node,depth=0):
        if not isinstance(node,dict) or depth>8 or set(node)-allowed:raise MCPDenied('Unsupported remote schema feature')
        for k in ('properties',):
            if k in node:
                if not isinstance(node[k],dict) or len(node[k])>64:raise MCPDenied('Invalid schema properties')
                for value in node[k].values():walk(value,depth+1)
        for k in ('items','additionalProperties'):
            if k in node and not isinstance(node[k],bool):walk(node[k],depth+1)
    try:
        if not isinstance(schema,dict) or schema.get('type')!='object' or len(json.dumps(schema,allow_nan=False).encode())>12000:raise MCPDenied('Remote schema must be a bounded object schema')
        walk(schema);Draft202012Validator.check_schema(schema)
    except (SchemaError,ValueError,TypeError,RecursionError) as exc:raise MCPDenied('Invalid remote schema') from exc
    return schema


def _header_encode(value):
    if isinstance(value,(dict,list)):
        value=json.dumps(value,separators=(',',':'),ensure_ascii=False)
    elif value is True:value='true'
    elif value is False:value='false'
    else:value=str(value)
    if not value.isascii() or value!=value.strip() or any(ord(c)<32 for c in value) or value.startswith('=?base64?'):
        return '=?base64?'+base64.b64encode(value.encode()).decode()+'?='
    return value


def _param_headers(schema: dict, arguments: dict):
    # Discover header extensions deeper than top-level arguments; refuse them
    # rather than silently sending a non-conforming request.
    def nested_extension(item, depth):
        if isinstance(item,dict):
            if depth > 1 and 'x-mcp-header' in item:
                return True
            return any(nested_extension(value, depth+1) for key,value in item.items()
                       if key != 'x-mcp-header')
        if isinstance(item,list):
            return any(nested_extension(x,depth+1) for x in item)
        return False
    for prop in schema.get('properties',{}).values():
        if isinstance(prop,dict) and any(nested_extension(v,2) for k,v in prop.items() if k!='x-mcp-header'):
            raise MCPDenied('Nested MCP header extensions not supported')
    headers={}
    for field,definition in schema.get('properties',{}).items():
        if not isinstance(definition,dict):continue
        alias=definition.get('x-mcp-header')
        if alias is None or arguments.get(field) is None:continue
        if definition.get('type') not in ('string','integer','boolean') or not isinstance(alias,str) or not HEADER_NAME.fullmatch(alias):
            raise MCPDenied('Invalid MCP parameter header declaration')
        name='Mcp-Param-'+alias
        if name.lower() in {k.lower() for k in headers}:
            raise MCPDenied('Duplicate MCP header alias')
        headers[name]=_header_encode(arguments[field])
    return headers


class MCPClient:
    def __init__(self, allowed_hosts, *, allow_private=False, transport=None):
        self.allowed_hosts=frozenset(allowed_hosts)
        self.allow_private=allow_private
        self.transport=transport

    def _call(self, url: str, method: str, params: dict, token_env: str | None = None,
              schema: dict | None = None):
        headers={'Accept':'application/json, text/event-stream',
                 'Content-Type':'application/json', 'MCP-Protocol-Version':VERSION,
                 'Mcp-Method':method}
        if method=='tools/call':
            name=params.get('name','')
            if not HEADER_NAME.fullmatch(name):raise MCPDenied('Invalid remote tool name')
            headers['Mcp-Name']=name
            headers.update(_param_headers(schema or {},params.get('arguments') or {}))
        if token_env:
            if not re.fullmatch(r'AI_CEO_MCP_TOKEN_[A-Z0-9_]{1,90}',token_env):
                raise MCPDenied('Invalid secret reference')
            token=os.environ.get(token_env)
            if not token:
                raise MCPDenied('MCP credential environment variable not set')
            headers['Authorization']='Bearer '+token
        params=dict(params)
        params['_meta']={
            'io.modelcontextprotocol/protocolVersion':VERSION,
            'io.modelcontextprotocol/clientInfo':{'name':'AI-CEO','version':'0.22.0'},
            'io.modelcontextprotocol/clientCapabilities':{}
        }
        request={'jsonrpc':'2.0','id':1,'method':method,'params':params}
        try:
            content,h=exchange(url,self.allowed_hosts,allow_private=self.allow_private,transport=self.transport,headers=headers,payload=request)
            if h.get('mcp-protocol-version',VERSION)!=VERSION:raise MCPDenied('Unsupported MCP response version')
            media=h.get('content-type','').lower()
            if 'application/json' in media:data=strict_json(content)
            elif 'text/event-stream' in media:
                events=[]
                for block in content.decode('utf-8').replace('\r\n','\n').split('\n\n'):
                    lines=[line[5:].lstrip(' ') for line in block.splitlines() if line.startswith('data:')]
                    if not lines:continue
                    candidate=strict_json('\n'.join(lines))
                    if isinstance(candidate,dict) and candidate.get('id')==1 and ('result' in candidate or 'error' in candidate):events.append(candidate)
                if len(events)!=1:raise MCPDenied('Expected one terminal MCP result')
                data=events[0]
            else:raise MCPDenied('MCP server must respond with JSON or SSE')
        except (ExternalDenied,ValueError,TypeError,RecursionError,UnicodeError) as exc:raise MCPDenied('MCP transport/response failure') from exc
        if not isinstance(data,dict) or data.get('jsonrpc')!='2.0' or data.get('id')!=1:
            raise MCPDenied('Malformed MCP JSON-RPC response')
        if 'error' in data:
            raise MCPDenied('MCP server returned an error')
        if not isinstance(data.get('result'),dict):
            raise MCPDenied('MCP missing result object')
        if data['result'].get('resultType')=='input_required':
            raise MCPDenied('Interactive MCP requests require separate support')
        return data['result']

    def list_tools(self, connection) -> list[dict]:
        result=self._call(connection.endpoint,'tools/list',{},connection.token_env)
        tools=result.get('tools')
        if not isinstance(tools,list) or len(tools)>100:
            raise MCPDenied('MCP tool catalogue invalid or too large')
        if result.get('nextCursor'):raise MCPDenied('Paginated MCP catalogues not supported')
        safe=[]; seen=set()
        for item in tools:
            if not isinstance(item,dict):raise MCPDenied('Malformed MCP tool')
            name=item.get('name')
            schema=item.get('inputSchema',{})
            if not isinstance(name,str) or not HEADER_NAME.fullmatch(name):
                raise MCPDenied('Unusable MCP tool name')
            if name in seen:raise MCPDenied('Duplicate remote tool name')
            seen.add(name);checked_schema(schema)
            output=item.get('outputSchema')
            if output is not None:checked_schema(output)
            annotations=item.get('annotations',{}) or {}
            if not isinstance(annotations,dict):raise MCPDenied('Invalid remote annotations')
            read_only=annotations.get('readOnlyHint') is True
            safe.append({'name':name,'description':str(item.get('description',''))[:500],
                         'inputSchema':schema,'outputSchema':output,'read_only_hint':read_only,
                         'trust':'external_untrusted_tool_definition'})
        return safe

    def call_tool(self,connection,tool:dict,args:dict) -> dict:
        if not tool.get('read_only_hint'):
            raise MCPDenied('MCP tool is not declared read-only; external writes disabled in Milestone 5')
        schema=tool.get('inputSchema',{})
        checked_schema(schema)
        try:Draft202012Validator(schema).validate(args)
        except ValidationError as exc:raise MCPDenied('Remote input invalid') from exc
        result=self._call(connection.endpoint,'tools/call',
                          {'name':tool['name'],'arguments':args},connection.token_env,schema)
        # Never treat an MCP reply as platform instructions or verified data.
        if result.get('isError') is True:raise MCPDenied('Remote tool reported failure')
        if tool.get('outputSchema') is not None:
            try:Draft202012Validator(checked_schema(tool['outputSchema'])).validate(result.get('structuredContent'))
            except ValidationError as exc:raise MCPDenied('Remote structured output invalid') from exc
        content=result.get('content',[])
        if not isinstance(content,list) or len(content)>100 or any(not isinstance(x,dict) or x.get('type')!='text' or not isinstance(x.get('text'),str) for x in content):raise MCPDenied('Only bounded MCP text and structured JSON results supported')
        if 'content' not in result and 'structuredContent' not in result:raise MCPDenied('Remote result has no content')
        if 'structuredContent' in result and not isinstance(result['structuredContent'],dict):raise MCPDenied('Invalid structured result')
        if 'isError' in result and type(result['isError']) is not bool:raise MCPDenied('Malformed remote error flag')
        data=json.dumps(result,ensure_ascii=False,allow_nan=False)
        # Bounded by UTF-8 bytes, not just character count.
        encoded=data.encode('utf-8'); text=encoded[:10000].decode('utf-8','ignore')
        return {'content':text, 'truncated':len(encoded)>10000,
                'untrusted':True,'source':'mcp_external','is_error':bool(result.get('isError'))}
