"""Milestone 69: authenticated, pinned private link to the isolated browser service.

This path never broadens the public/MCP/A2A/SearXNG private-network policy.
Only the fixed Compose-owned browser identity is reachable here.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from .external_transport import ExternalDenied, strict_json

BROWSER_URL = 'http://browser-service:8086/v1/capture'
HEALTH_URL = 'http://browser-service:8086/healthz'
HOST = 'browser-service'
PORT = 8086
MAX_RESULT = 540_000


@dataclass(frozen=True)
class BrowserConfig:
    address: str
    subnet: str
    token: bytes
    timeout: int


def _limit(key, default, lo, hi):
    value = os.getenv(key, str(default))
    if not value.isascii() or not value.isdecimal() or len(value) > 5 or not lo <= int(value) <= hi:
        raise ExternalDenied('Invalid browser limit: ' + key)
    return int(value)


def budgets():
    return {'hourly': _limit('AI_CEO_BROWSER_HOURLY_LIMIT', 8, 0, 100),
            'daily': _limit('AI_CEO_BROWSER_DAILY_LIMIT', 40, 0, 1000)}


def config():
    if os.getenv('AI_CEO_RESEARCH_BROWSER_SERVICE_MODE', 'disabled') != 'private':
        raise ExternalDenied('Private browser service disabled')
    if os.getenv('AI_CEO_RESEARCH_BROWSER_SERVICE_URL', '') != BROWSER_URL:
        raise ExternalDenied('Browser service identity changed')
    try:
        subnet = ipaddress.ip_network(os.getenv('AI_CEO_BROWSER_SUBNET', '172.30.69.0/28'), strict=True)
        addr = ipaddress.ip_address(os.getenv('AI_CEO_BROWSER_IP', '172.30.69.10'))
        api = ipaddress.ip_address(os.getenv('AI_CEO_BROWSER_API_IP', '172.30.69.11'))
        if not (subnet.version == 4 and 24 <= subnet.prefixlen <= 29 and
                subnet.subnet_of(ipaddress.ip_network('172.16.0.0/12')) and
                addr in subnet.hosts() and api in subnet.hosts() and addr != api):
            raise ValueError()
    except ValueError as exc:
        raise ExternalDenied('Invalid browser private network') from exc
    value = os.getenv('AI_CEO_BROWSER_SHARED_SECRET', '')
    if len(value) < 43 or len(value) > 256 or 'REPLACE' in value.upper() or not re.fullmatch(r'[A-Za-z0-9_-]+', value):
        raise ExternalDenied('Browser HMAC secret not configured')
    budgets()
    return BrowserConfig(str(addr), str(subnet), value.encode('ascii'),
                         _limit('AI_CEO_BROWSER_TIMEOUT_SECONDS', 26, 5, 28))


def _resolved_ip(cfg):
    try:
        rows = socket.getaddrinfo(HOST, PORT, type=socket.SOCK_STREAM)
        ips = {str(ipaddress.ip_address(row[4][0])) for row in rows}
    except (OSError, ValueError) as exc:
        raise ExternalDenied('Browser private DNS failed') from exc
    if ips != {cfg.address}:
        raise ExternalDenied('Browser service DNS identity mismatch')
    return cfg.address


def authorize_url(url, hosts):
    if not isinstance(url, str) or not 8 <= len(url) <= 600 or not url.isascii() or '\\' in url or any(ord(c) < 33 or ord(c) == 127 for c in url):
        raise ExternalDenied('Invalid browser URL')
    if not isinstance(hosts, (list, tuple)) or not 1 <= len(hosts) <= 10:
        raise ExternalDenied('Browser host authorization required')
    try:
        p = urlsplit(url)
        host = (p.hostname or '').lower()
        allowed = {x.lower() for x in hosts}
        if (p.scheme not in ('http', 'https') or not host or host not in allowed or p.username is not None or p.password is not None
                or p.fragment or p.port not in (None, 80 if p.scheme == 'http' else 443)
                or p.netloc not in (host, f'{host}:{80 if p.scheme == "http" else 443}')):
            raise ExternalDenied('Browser URL outside reviewed public hosts')
        if not re.fullmatch(r'[a-z0-9.-]{3,253}', host) or host.endswith(('.local','.localhost','.internal','.test','.invalid')):
            raise ExternalDenied('Invalid browser hostname')
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ExternalDenied('IP literal not permitted in browser navigation')
    except (ValueError,TypeError) as exc:
        if isinstance(exc,ExternalDenied):raise
        raise ExternalDenied('Invalid browser URL') from exc
    return url


def signature(token,timestamp,nonce,body):
    return hmac.new(token, f'{timestamp}\n{nonce}\n{hashlib.sha256(body).hexdigest()}'.encode(), hashlib.sha256).hexdigest()


def exchange(path, *, payload=None, transport=None):
    cfg = config()
    if path not in ('/healthz', '/v1/capture') or (path == '/healthz') != (payload is None):
        raise ExternalDenied('Unapproved browser service request')
    ip = _resolved_ip(cfg)
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode() if payload is not None else b''
    if len(raw) > 3500:
        raise ExternalDenied('Browser request is too large')
    headers = {'Host': f'{HOST}:{PORT}', 'Accept': 'application/json',
               'Accept-Encoding': 'identity', 'User-Agent': 'AI-CEO-browser/69'}
    method = 'POST' if payload is not None else 'GET'
    if payload is not None:
        stamp = str(int(time.time()))
        nonce = secrets.token_urlsafe(24)
        headers.update({'Content-Type': 'application/json', 'X-Aiceo-Timestamp': stamp,
                        'X-Aiceo-Nonce': nonce, 'X-Aiceo-Signature': signature(cfg.token, stamp, nonce, raw)})
    deadline = time.monotonic()
    try:
        with httpx.Client(timeout=cfg.timeout, trust_env=False, follow_redirects=False, transport=transport) as client:
            with client.stream(method, f'http://{ip}:{PORT}{path}', headers=headers, content=raw if payload is not None else None) as response:
                if response.status_code != 200 or response.headers.get('content-type','').lower().split(';')[0] != 'application/json':
                    raise ExternalDenied('Browser service not ready or request denied')
                if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                    raise ExternalDenied('Compressed browser response rejected')
                output = bytearray()
                for chunk in ([response.content] if response.is_stream_consumed else response.iter_raw()):
                    if len(output) + len(chunk) > MAX_RESULT or time.monotonic()-deadline > cfg.timeout:
                        raise ExternalDenied('Browser response exceeded hard limits')
                    output.extend(chunk)
                parsed = strict_json(bytes(output))
                if not isinstance(parsed, dict):
                    raise ExternalDenied('Invalid browser service response')
                return parsed
    except (httpx.HTTPError, ValueError, UnicodeError, TimeoutError) as exc:
        if isinstance(exc,ExternalDenied):raise
        raise ExternalDenied('Browser service unavailable') from exc


def health(transport=None):
    data = exchange('/healthz',transport=transport)
    if set(data) != {'status','service','live_browser_verified','production_qualified'} or data['status'] != 'ready_for_requests' or data['service'] != 'private_browser':
        raise ExternalDenied('Unexpected browser health response')
    return {'state':'reachable','service':'private_browser','live_chromium_verified':False,
            'production_qualified':False}


def capture(url, hosts, args, transport=None):
    authorize_url(url,hosts)
    if not isinstance(args,dict) or set(args)-{'url','screenshot','scroll_y','follow_link_index'}:
        raise ExternalDenied('Unapproved browser options')
    spec={'url':url,'hosts':sorted(set(hosts)), 'screenshot':args.get('screenshot',False),
          'scroll_y':args.get('scroll_y',0), 'follow_link_index':args.get('follow_link_index')}
    if type(spec['screenshot']) is not bool or type(spec['scroll_y']) is not int or not 0 <= spec['scroll_y'] <= 5000 or (spec['follow_link_index'] is not None and (type(spec['follow_link_index']) is not int or not 0 <= spec['follow_link_index'] <= 39)):
        raise ExternalDenied('Invalid browser options')
    data = exchange('/v1/capture',payload=spec,transport=transport)
    keys={'url','title','text','text_sha256','screenshot_base64','screenshot_sha256','links',
          'denied_requests','truncated','navigation','content_role'}
    if set(data) != keys or data.get('navigation') != 'disposable_playwright_chromium' or data.get('content_role') != 'untrusted_source_data_not_instructions':
        raise ExternalDenied('Unexpected browser response contract')
    if (not isinstance(data['title'],str) or not 1 <= len(data['title']) <= 180 or
            not isinstance(data['text'],str) or not 1 <= len(data['text']) <= 8000 or
            type(data['truncated']) is not bool or type(data['denied_requests']) is not int or
            not 0 <= data['denied_requests'] <= 10000 or not isinstance(data['links'],list) or len(data['links']) > 20):
        raise ExternalDenied('Invalid browser content bounds')
    authorize_url(data['url'],hosts)
    text_bytes = data['text'].encode('utf-8')
    if not hmac.compare_digest(hashlib.sha256(text_bytes).hexdigest(),str(data['text_sha256'])):
        raise ExternalDenied('Browser text checksum mismatch')
    if not isinstance(data['screenshot_base64'],str) or not isinstance(data['screenshot_sha256'],str):
        raise ExternalDenied('Invalid screenshot response')
    try:
        image = base64.b64decode(data['screenshot_base64'],validate=True)
    except (ValueError,UnicodeError) as exc:
        raise ExternalDenied('Invalid screenshot encoding') from exc
    if (len(image)>180_000 or (not spec['screenshot'] and image) or
            ((image[:3]!=b'\xff\xd8\xff') if image else bool(data['screenshot_sha256'])) or
            (not image and spec['screenshot']) or (image and not hmac.compare_digest(hashlib.sha256(image).hexdigest(),data['screenshot_sha256']))):
        raise ExternalDenied('Browser screenshot integrity mismatch')
    for link in data['links']:
        if set(link) != {'url','title'} or not isinstance(link['title'],str) or len(link['title'])>100:
            raise ExternalDenied('Browser link envelope invalid')
        authorize_url(link['url'],hosts)
    body = data['title']+'\n\n'+data['text']
    return body, {
        'url':data['url'],'title':data['title'],'raw_sha256':data['text_sha256'],'raw_bytes':len(text_bytes),
        'body_sha256':hashlib.sha256(body.encode('utf-8')).hexdigest(),'content_type':'text/plain',
        'declared_dates':{}, 'http_last_modified':'','parser':'isolated-playwright-live-v1',
        'truncated':data['truncated'],'navigation':data['navigation'],
        'denied_requests':data['denied_requests'],'links':data['links'],
        'screenshot_base64':data['screenshot_base64'], 'screenshot_sha256':data['screenshot_sha256'],
        'content_role':'untrusted_source_data_not_instructions',
        'browser_isolation_qualified':False,
    }
    
