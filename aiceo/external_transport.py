"""Bounded HTTP transport shared by MCP and A2A. No proxy/redirect or DNS re-resolution."""
import ipaddress,json,socket,time
from urllib.parse import urlsplit
import httpx

class ExternalDenied(Exception):pass

def resolve(url,allowlist,allow_private=False):
    try:
        if any(ord(c)<33 for c in url) or '\\' in url:raise ExternalDenied('Unsafe endpoint URL')
        parsed=urlsplit(url); host=(parsed.hostname or '').lower().rstrip('.'); port=parsed.port
        if not host or not host.isascii() or '%' in host or host not in allowlist or parsed.username or parsed.password or parsed.fragment or parsed.query:
            raise ExternalDenied('Endpoint must be explicitly allowlisted without credentials, query or fragment')
        if parsed.scheme not in ('https','http'):raise ExternalDenied('Unsupported endpoint scheme')
        addresses=socket.getaddrinfo(host,port or (443 if parsed.scheme=='https' else 80),type=socket.SOCK_STREAM)
        ips=sorted({str(ipaddress.ip_address(a[4][0])) for a in addresses})
        if not ips:raise ExternalDenied('DNS returned no address')
        # Private override is deliberately literal loopback only, not LAN or metadata networks.
        local=allow_private and host in ('127.0.0.1','::1','localhost') and all(ipaddress.ip_address(x).is_loopback for x in ips)
        if any((not ipaddress.ip_address(x).is_global or ipaddress.ip_address(x).is_multicast or ipaddress.ip_address(x).is_reserved or ipaddress.ip_address(x).is_unspecified) for x in ips) and not local:raise ExternalDenied('Private, reserved or loopback address denied')
        if not local and (parsed.scheme!='https' or port not in (None,443)):raise ExternalDenied('Public endpoints require standard HTTPS')
        return host,ips[0]
    except (ValueError,OSError) as exc:raise ExternalDenied('Invalid endpoint or DNS failure') from exc

def strict_json(raw):
    def pairs(xs):
        out={}
        for k,v in xs:
            if k in out:raise ValueError('duplicate key')
            out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))

def exchange(url,hosts,*,allow_private=False,transport=None,method='POST',headers=None,payload=None,max_bytes=512000,timeout=8,params=None):
    start=time.monotonic(); host,ip=resolve(url,hosts,allow_private)
    original=httpx.URL(url)
    if original.host.lower().rstrip('.')!=host:raise ExternalDenied('Endpoint URL parser mismatch')
    target=original.copy_with(host=ip)
    if params is not None:target=target.copy_merge_params(params)
    h=dict(headers or {});h['Host']=original.netloc.decode('ascii');h['Accept-Encoding']='identity'
    try:
        with httpx.Client(timeout=timeout,trust_env=False,follow_redirects=False,transport=transport) as client:
            kwargs={'headers':h,'extensions':{'sni_hostname':host}}
            if payload is not None:kwargs['json']=payload
            with client.stream(method,target,**kwargs) as resp:
                if resp.status_code<200 or resp.status_code>=300:raise ExternalDenied('External HTTP request rejected')
                if resp.headers.get('content-encoding','identity').lower()!='identity':raise ExternalDenied('Compressed external responses disabled')
                data=bytearray()
                for chunk in ([resp.content] if resp.is_stream_consumed else resp.iter_raw()):
                    if time.monotonic()-start>timeout or len(data)+len(chunk)>max_bytes:raise ExternalDenied('External response limit exceeded')
                    data.extend(chunk)
                if time.monotonic()-start>timeout:raise ExternalDenied('External deadline exceeded')
                return bytes(data),dict(resp.headers)
    except (httpx.HTTPError,ValueError,TimeoutError,RecursionError) as exc:raise ExternalDenied('External transport failed') from exc
