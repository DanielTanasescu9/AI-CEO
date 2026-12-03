"""Private HMAC-authenticated Playwright capture service (no public control API)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
import time

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .policy import BrowserDenied, checked_url, clean_hosts
from .runner import capture

app = FastAPI(title='AI-CEO Private Browser', docs_url=None, redoc_url=None, openapi_url=None)
NONCES = {}
SEM = asyncio.Semaphore(2)
MAX_BODY = 3500


class Capture(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    url: str = Field(min_length=8, max_length=600)
    hosts: list[str] = Field(min_length=1, max_length=10)
    screenshot: bool = False
    scroll_y: int = Field(default=0, ge=0, le=5000)
    follow_link_index: int | None = Field(default=None, ge=0, le=39)


def secret():
    value = os.getenv('AI_CEO_BROWSER_SHARED_SECRET', '')
    if len(value) < 43 or len(value) > 256 or 'REPLACE' in value.upper() or not re.fullmatch(r'[A-Za-z0-9_-]+', value):
        raise BrowserDenied('Browser service secret is not configured')
    return value.encode('ascii')


def signature(token: bytes, timestamp: str, nonce: str, body: bytes):
    digest = hashlib.sha256(body).hexdigest()
    return hmac.new(token, f'{timestamp}\n{nonce}\n{digest}'.encode(), hashlib.sha256).hexdigest()


def verify(headers, body: bytes, *, at=None):
    at = int(time.time()) if at is None else at
    timestamp = headers.get('x-aiceo-timestamp', '')
    nonce = headers.get('x-aiceo-nonce', '')
    supplied = headers.get('x-aiceo-signature', '')
    if (not re.fullmatch(r'[0-9]{10}', timestamp) or
            not re.fullmatch(r'[A-Za-z0-9_-]{20,72}', nonce) or
            not re.fullmatch(r'[0-9a-f]{64}', supplied)):
        raise BrowserDenied('Invalid browser authentication headers')
    if abs(int(timestamp)-at) > 30:
        raise BrowserDenied('Browser request expired')
    if not hmac.compare_digest(signature(secret(), timestamp, nonce, body), supplied):
        raise BrowserDenied('Browser authentication failed')
    # One Uvicorn worker process; nonces are replay-protected in memory.
    for key, expiry in list(NONCES.items()):
        if expiry < at:
            NONCES.pop(key, None)
    if nonce in NONCES:
        raise BrowserDenied('Browser request already used')
    if len(NONCES) >= 500:
        raise BrowserDenied('Browser replay window overloaded')
    NONCES[nonce] = at + 35


@app.get('/healthz')
def health():
    try:
        secret()
    except BrowserDenied:
        raise HTTPException(503, 'Browser service not configured') from None
    return {'status': 'ready_for_requests', 'service': 'private_browser',
            'live_browser_verified': False, 'production_qualified': False}


@app.post('/v1/capture')
async def browse(request: Request):
    content_length = request.headers.get('content-length', '')
    if (request.headers.get('content-type', '').split(';')[0] != 'application/json' or
            (content_length and (not content_length.isascii() or not content_length.isdecimal() or
                                 int(content_length) > MAX_BODY))):
        raise HTTPException(413, 'Invalid browser request')
    body = await request.body()
    if not 2 <= len(body) <= MAX_BODY:
        raise HTTPException(413, 'Invalid browser request size')
    try:
        verify(request.headers, body)
        spec = Capture.model_validate_json(body)
        operator_hosts = clean_hosts([s.strip() for s in os.getenv('AI_CEO_BROWSER_ALLOWED_HOSTS','').split(',') if s.strip()])
        hosts = clean_hosts(spec.hosts)
        if not set(hosts) <= set(operator_hosts):
            raise BrowserDenied('Browser host not operator approved')
        checked_url(spec.url, hosts)
    except (BrowserDenied, ValueError, UnicodeError) as exc:
        raise HTTPException(403, 'Browser request denied') from exc
    try:
        await asyncio.wait_for(SEM.acquire(), timeout=0.15)
    except asyncio.TimeoutError:
        raise HTTPException(429, 'Browser concurrency limit') from None
    try:
        return await asyncio.wait_for(capture(spec.model_dump()), timeout=23)
    except (BrowserDenied, asyncio.TimeoutError):
        raise HTTPException(422, 'Browser navigation denied or timed out') from None
    except Exception:
        # Never leak Chromium output, paths, cookies or untrusted page text in errors.
        raise HTTPException(502, 'Isolated browser execution failed') from None
    finally:
        SEM.release()
