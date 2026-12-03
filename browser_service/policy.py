"""Shared, fail-closed public HTTP policy for the browser and its egress proxy.

This policy is defense in depth, NOT a substitute for a host firewall or
independent hostile-container testing. No arbitrary private-network exemptions.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlsplit


class BrowserDenied(ValueError):
    pass


HOST_RE = re.compile(r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z")


def clean_hosts(hosts):
    if not isinstance(hosts, (list, tuple)) or not 1 <= len(hosts) <= 10:
        raise BrowserDenied('A bounded public-host allowlist is required')
    result = []
    for value in hosts:
        if not isinstance(value, str) or not value.isascii() or not value or value != value.strip():
            raise BrowserDenied('Invalid allowed host')
        host = value.lower().rstrip('.')
        if host != value.lower() or not HOST_RE.fullmatch(host) or host.endswith(('.local', '.internal', '.localhost', '.test', '.invalid')):
            raise BrowserDenied('Invalid public-host identity')
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise BrowserDenied('IP literals not allowed in the browser host allowlist')
        if host not in result:
            result.append(host)
    return sorted(result)


def checked_url(url, hosts):
    if not isinstance(url, str) or not 8 <= len(url) <= 600 or not url.isascii() or '\\' in url or any(ord(c) < 33 or ord(c) == 127 for c in url):
        raise BrowserDenied('Invalid browser URL')
    try:
        p = urlsplit(url)
        if (p.scheme not in ('http', 'https') or not p.hostname or p.username is not None or p.password is not None
                or p.fragment or p.hostname != p.hostname.lower() and not p.hostname.isascii()):
            raise BrowserDenied('Unsupported browser URL')
        host = p.hostname.lower()
        allowed = clean_hosts(hosts)
        if host not in allowed or p.hostname.endswith('.'):
            raise BrowserDenied('Browser host not authorized')
        port = p.port or (443 if p.scheme == 'https' else 80)
        if port != (443 if p.scheme == 'https' else 80):
            raise BrowserDenied('Browser destination port denied')
        if p.netloc != host and p.netloc != f'{host}:{port}':
            raise BrowserDenied('Noncanonical browser authority')
        return host, port
    except (ValueError, TypeError) as exc:
        if isinstance(exc, BrowserDenied):
            raise
        raise BrowserDenied('Invalid browser URL') from exc


def public_addresses(host, port, resolver=None):
    """Resolve once and refuse mixed DNS results; caller connects to the selected IP."""
    clean_hosts([host])
    resolver = resolver or socket.getaddrinfo
    try:
        rows = resolver(host, port, type=socket.SOCK_STREAM)
        ips = {ipaddress.ip_address(row[4][0]) for row in rows}
    except (OSError, ValueError, IndexError, TypeError) as exc:
        raise BrowserDenied('Public DNS resolution failed') from exc
    if not ips or len(ips) > 8 or any(not ip.is_global for ip in ips):
        raise BrowserDenied('Private, reserved, or ambiguous DNS result denied')
    # Never re-resolve via the browser after the proxy validated the destination.
    return sorted((str(ip) for ip in ips), key=lambda x: (':' in x, x))[0]


def proxy_allowed(authority, method, hosts):
    """HTTP proxy permits public-domain GET/HEAD :80 or CONNECT :443 only."""
    if method == 'CONNECT':
        if not authority or authority.count(':') != 1:
            raise BrowserDenied('Invalid CONNECT authority')
        host, port = authority.rsplit(':', 1)
        if port != '443':
            raise BrowserDenied('CONNECT permits HTTPS port 443 only')
        checked_url(f'https://{host}/', hosts)
        return host, 443, None
    if method not in ('GET', 'HEAD'):
        raise BrowserDenied('Plain HTTP mutation denied')
    checked_url(authority, hosts)
    p = urlsplit(authority)
    if p.scheme != 'http':
        raise BrowserDenied('Plain proxy only supports http:// absolute URLs')
    return p.hostname.lower(), 80, p.path or '/'
