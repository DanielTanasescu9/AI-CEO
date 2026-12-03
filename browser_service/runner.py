"""One disposable, credential-free Chromium context per reviewed browser capture."""
from __future__ import annotations

import asyncio
import base64
import hashlib

from .policy import BrowserDenied, checked_url, clean_hosts

MAX_TEXT = 8000
MAX_IMAGE = 180000


async def capture(spec: dict) -> dict:
    from playwright.async_api import async_playwright

    hosts = clean_hosts(spec['hosts'])
    checked_url(spec['url'], hosts)
    target = spec['url']
    denied_requests = 0
    async with async_playwright() as pw:
        # Fail CLOSED if Chromium's OS sandbox cannot start. Never turn off the Chromium sandbox.
        browser = await pw.chromium.launch(
            headless=True, chromium_sandbox=True,
            proxy={'server': 'http://browser-egress:3128', 'bypass': '<-loopback>'},
            args=['--disable-background-networking', '--disable-extensions', '--disable-sync',
                  '--disable-features=WebRtcHideLocalIpsWithMdns', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp'])
        try:
            context = await browser.new_context(
                java_script_enabled=True, service_workers='block', accept_downloads=False,
                permissions=[], bypass_csp=False, ignore_https_errors=False,
                viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
            try:
                async def guard(route):
                    nonlocal denied_requests
                    req = route.request
                    try:
                        checked_url(req.url, hosts)
                        if req.method not in ('GET', 'HEAD') or req.resource_type in ('websocket', 'eventsource'):
                            raise BrowserDenied('Non-read browser traffic denied')
                    except BrowserDenied:
                        denied_requests += 1
                        await route.abort()
                    else:
                        await route.continue_()

                await context.route('**/*', guard)
                page = await context.new_page()
                page.on('dialog', lambda d: asyncio.create_task(d.dismiss()))
                page.on('popup', lambda p: asyncio.create_task(p.close()))
                response = await page.goto(target, wait_until='domcontentloaded', timeout=14000)
                if response is None or response.status >= 400:
                    raise BrowserDenied('Browser target returned no readable page')
                # Link following navigates to href directly, never fires on-click handlers.
                anchor_index = spec.get('follow_link_index')
                if anchor_index is not None:
                    items = await page.locator('a[href]').evaluate_all(
                        '(nodes) => nodes.slice(0,40).map(n => n.href)')
                    if anchor_index >= len(items):
                        raise BrowserDenied('Link index is not present')
                    checked_url(items[anchor_index], hosts)
                    response = await page.goto(items[anchor_index], wait_until='domcontentloaded', timeout=9000)
                    if response is None or response.status >= 400:
                        raise BrowserDenied('Browser link navigation failed')
                if spec.get('scroll_y'):
                    await page.evaluate('(y) => window.scrollTo(0, y)', spec['scroll_y'])
                await page.wait_for_timeout(150)
                final_url = page.url
                checked_url(final_url, hosts)
                title = (await page.title()).strip()[:180]
                text = (await page.locator('body').inner_text(timeout=3000)).strip()[:MAX_TEXT]
                if not text:
                    raise BrowserDenied('Rendered page contains no readable text')
                links = await page.locator('a[href]').evaluate_all(
                    '(nodes) => nodes.slice(0,40).map(n => ({title:(n.innerText||"").trim().slice(0,100),url:n.href}))')
                valid_links = []
                for link in links:
                    try:
                        checked_url(link['url'], hosts)
                    except (BrowserDenied, KeyError, TypeError):
                        continue
                    valid_links.append({'title': link['title'], 'url': link['url']})
                    if len(valid_links) >= 20:
                        break
                screenshot = ''
                if spec.get('screenshot'):
                    payload = await page.screenshot(type='jpeg', quality=48, full_page=False, timeout=3000)
                    if len(payload) > MAX_IMAGE:
                        raise BrowserDenied('Screenshot size exceeds capture limit')
                    screenshot = base64.b64encode(payload).decode('ascii')
                return {'url': final_url, 'title': title or final_url[:180],
                        'text': text, 'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                        'screenshot_base64': screenshot, 'screenshot_sha256': hashlib.sha256(base64.b64decode(screenshot)).hexdigest() if screenshot else '',
                        'links': valid_links, 'denied_requests': denied_requests,
                        'truncated': len(text) >= MAX_TEXT, 'navigation': 'disposable_playwright_chromium',
                        'content_role': 'untrusted_source_data_not_instructions'}
            finally:
                await context.close()
        finally:
            await browser.close()
