"""Private egress chokepoint: browser network has no public Docker bridge.

The proxy connects to a validated, *pinned* public IP and never uses an
operator-configured upstream proxy. HTTPS traffic is end-to-end TLS (opaque
CONNECT), so TLS method restrictions also depend on Playwright interception.
"""
from __future__ import annotations

import asyncio
import os
from urllib.parse import urlsplit

from .policy import BrowserDenied, clean_hosts, proxy_allowed, public_addresses

HEADER_LIMIT = 8192
BYTE_LIMIT = 12 * 1024 * 1024
LIFETIME = 35
INFLIGHT = asyncio.Semaphore(12)


def config_hosts():
    raw = os.getenv('AI_CEO_BROWSER_ALLOWED_HOSTS', '')
    entries = [s.strip() for s in raw.split(',') if s.strip()]
    return clean_hosts(entries) if entries else []


async def stream_limited(source, destination):
    moved = 0
    try:
        while True:
            chunk = await asyncio.wait_for(source.read(32768), timeout=12)
            if not chunk:
                break
            moved += len(chunk)
            if moved > BYTE_LIMIT:
                break
            destination.write(chunk)
            await asyncio.wait_for(destination.drain(), timeout=12)
    except (asyncio.TimeoutError, ConnectionError, OSError):
        pass
    finally:
        try:
            destination.write_eof()
        except (OSError, RuntimeError, AttributeError):
            pass


async def handle(reader, writer):
    remote = None
    try:
        async with INFLIGHT:
            await asyncio.wait_for(_handle(reader, writer), timeout=LIFETIME)
    except (BrowserDenied, UnicodeError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, OSError):
        try:
            writer.write(b'HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            await writer.drain()
        except (ConnectionError, OSError):
            pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except (ConnectionError, OSError):
            pass


async def _handle(reader, writer):
    data = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), timeout=5)
    if len(data) > HEADER_LIMIT:
        raise BrowserDenied('Proxy headers exceed limit')
    lines = data.decode('ascii').split('\r\n')
    first = lines[0].split(' ')
    if len(first) != 3 or first[2] != 'HTTP/1.1':
        raise BrowserDenied('Invalid HTTP proxy request')
    method, target, _ = first
    headers = {}
    for line in lines[1:]:
        if not line:
            continue
        if ':' not in line:
            raise BrowserDenied('Malformed proxy header')
        name, value = line.split(':', 1)
        name = name.lower().strip()
        if name in headers or not name or not name.isascii():
            raise BrowserDenied('Repeated or invalid proxy header')
        headers[name] = value.strip()
    if method != 'CONNECT' and (headers.get('transfer-encoding') or headers.get('content-length')):
        raise BrowserDenied('Browser HTTP request bodies denied')
    if headers.get('proxy-authorization'):
        raise BrowserDenied('Credentials must not be sent to egress proxy')
    hosts = config_hosts()
    host, port, path = proxy_allowed(target, method, hosts)
    if method == 'CONNECT' and headers.get('host') not in (None, target):
        raise BrowserDenied('CONNECT Host mismatch')
    if method != 'CONNECT' and headers.get('host', '').lower() not in (host, f'{host}:80'):
        raise BrowserDenied('Absolute URL and Host mismatch')
    ip = public_addresses(host, port)
    remote, upstream = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=5)
    try:
        if method == 'CONNECT':
            writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            await writer.drain()
        else:
            p = urlsplit(target)
            rel = (p.path or '/') + (('?' + p.query) if p.query else '')
            # Filter hop-by-hop credentials and smuggled proxy headers.
            outgoing = {'host': host, 'connection': 'close', 'accept': headers.get('accept', '*/*')[:250],
                        'user-agent': 'AI-CEO-browser/69', 'accept-encoding': 'identity'}
            wire = f'{method} {rel} HTTP/1.1\r\n' + ''.join(f'{k}: {v}\r\n' for k,v in outgoing.items()) + '\r\n'
            upstream.write(wire.encode('ascii'))
            await upstream.drain()
        await asyncio.gather(stream_limited(reader, upstream), stream_limited(remote, writer))
    finally:
        upstream.close()
        try:
            await upstream.wait_closed()
        except (ConnectionError, OSError):
            pass


async def main():
    config_hosts()  # empty/malformed allowlist stops startup
    server = await asyncio.start_server(handle, host='0.0.0.0', port=3128, limit=HEADER_LIMIT)
    async with server:
        await server.serve_forever()


if __name__ == '__main__':
    asyncio.run(main())
