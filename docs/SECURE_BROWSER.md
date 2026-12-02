# AI-CEO Isolated, reviewed Playwright browser execution


## Purpose and authorization

the adds a private, read-only browser capture service for pages that require JavaScript. **SearXNG from the is a separate metasearch engine, not a browser.** An operator must first provide an exact, public-host allowlist and enable the privately networked service. An authenticated current **company owner** must create an expiring reviewed research session with `research.browse` ToolGrant, exact allowed hosts and sufficient request allowance. The browser does not log in to websites, forward AI-CEO credentials or cookies, run arbitrary browser scripts provided by users, click arbitrary DOM elements, submit forms, download files, upload documents, or perform consequential transactions. Controlled link navigation uses a resolved link URL via GET, never an on-click handler; follow-link index accepts only 0..39.

The existing the ResearchSession/ResearchRequest/ToolInvocation and owner authorization/revocation/idempotency/review/scope controls remain authoritative. `aiceo/research_api.py` adds the gated `research.browse` path with per-company rolling-hour (8 by default) and rolling-day (40) admission quotas counted in the current request receipts, including failed attempts. A complete capture is saved as a quarantined `LOCAL_ONLY` company-scoped KnowledgeDocument/SourceVersion with the source URL, hash, response metadata, link list, optional bounded JPEG screenshot and a durable receipt. **Captured web text is untrusted third-party data, not verified evidence or an instruction to an agent.** No autonomous agent tool-selection/orchestration is added in ; that is .

## Service, network and execution architecture

- `browser_service/server.py` offers only internal `GET /healthz` and `POST /v1/capture` with **no host port mapping**. POST bodies are bounded, use strictly typed JSON and require an operator-generated 43+ character URL-safe HMAC key, timestamp window and single-use nonce, enforced by the single-process worker. This is a private machine identity, not an end-user bypass for review. `/healthz` confirms that the process is configured; it does not start Chromium or qualify browsing.
- `aiceo/browser_private.py` accepts exactly `http://browser-service:8086/v1/capture` on the configured fixed Docker-private subnet. DNS answers must all equal the configured service IP, and the HTTP client connects to that IP with redirects, environment proxies, compressed output and credentials disallowed. The service response must match a strict typed and bounded contract; text and screenshot SHA-256 are checked against returned bytes. The browser HMAC key is generated locally by `python -m aiceo.installer setup --mode docker --env .env`, not included in the repository or release ZIP.
- `browser_service/runner.py` opens a **disposable credential-free Chromium instance/context per capture** with an explicitly required OS Chromium sandbox; sandbox failure fails closed. Service workers, permissions, downloads, popups, non-GET navigation and script-driven off-policy requests are blocked by Playwright routing. Only reviewed exact public domains, HTTP(S) standard ports and allowed methods are permitted. JS may render pages, but there is no user-provided executable JavaScript hook. Browser text is capped at 8,000 characters, links at 20, and optional viewport JPEG at 180 KB; no screenshots or cookies persist on disk after execution.
- `browser_service/egress_proxy.py` runs on a separate non-root container. The browser container joins only `browser_control` (API service identity) and `browser_proxy` internal Docker networks, **not** the outward internet bridge. The proxy alone joins `browser_external`; it restricts to CONNECT for approved public HTTPS hosts/443 and read-only HTTP GET/HEAD to approved public hosts/80, resolves DNS then connects to a public IP with a pinned address, rejects internal/metadata/reserved destinations, request bodies and forwarded proxy credentials, and limits concurrency, bytes and time. Chromium is configured to proxy outbound browsing through this service. The browser runtime does **not** receive AI keys, Postgres credentials, a Docker socket, host volumes, or a full AI-CEO API token. Never publish port 8086 or 3128.
- The Docker service builds use a version-matched Playwright/Chromium image and separate Python egress proxy; both run as non-root, with read-only filesystems, ephemeral tmpfs, no-new-privileges, dropped Linux capabilities and bounded resources. **These controls are defense in depth, not a verified hostile-website sandbox.** A browser compromised at the native process level might try nonproxy paths on the internal network; the target host MUST be separately firewall-qualified. Do not silently run Chromium with `--no-sandbox` as a workaround for host kernel/user-namespace restrictions.

## Operator setup (private isolated environment)

1. Install Docker Compose V2 on an isolated host, allow outbound public HTTPS only through an enforced egress policy, and set a separate, minimal host firewall. Use an ephemeral/snapshotted VM for hostile-site qualification. Do not put Docker daemon or infrastructure secrets into the browser container.
2. From the extracted root, run `python -m aiceo.installer setup --mode docker --env .env`, then edit the **private** `.env` to set `AI_CEO_RESEARCH_ALLOWED_HOSTS=example.org` (replace with actual operator-approved public domains; comma separated, max 10). Set explicit company browser admission limits or `0` to block. Without a nonempty allowlist, the proxy refuses startup (fail-closed).
3. Run `python -m aiceo.installer doctor --mode docker --env .env --require-tools`, `docker compose --env-file .env config --quiet`, and `docker compose --env-file .env up --build -d`. Inspect `docker compose --env-file .env ps` and container logs for both browser services; verify network bridges, aliases, capabilities, PID/memory ceilings, and **real Chromium sandbox startup** by exercising a real owner-approved browse request.
4. Create only disposable test owner/viewer accounts and companies; use an owner-approved research session and exact `research.browse` ToolGrant, then inspect `/api/research/browser/status` for quotas and service liveness. A health status alone is not a successful navigation. Try a public JavaScript page with an approved hostname and a bounded screenshot, then inspect the persisted request receipt and `LOCAL_ONLY` source. Revoke the grant and repeat: denial must occur without a new browser request.
5. Red-team the deployed target: DNS rebinding and multiple-A records; redirects, 3xx, subresources; 127.0.0.1, RFC1918, link-local, IPv6/metadata IPs; arbitrary ports; WebSockets/event streams; file/data/chrome URLs; downloads/forms/uploads; prompt injection in page text; nested iframes; HEAD/POST method abuse; arbitrary hosts; unexpected screenshots/cookies; concurrent requests; OOM and SIGKILL/restart; DNS/reverse-proxy bypass; compromised-browser direct access to control API and other internal interfaces; Linux namespace and container escape. **Any fail must block promotion.** Perform authenticated browser-to-real-HTTP and PostgreSQL on target hardware under /72.

## Verification procedures

Local tests (may use mocked transports, fake DNS and synthetic authenticated SQLite):

```sh
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone69_browser.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone68_searxng.py
node --check static/app.js
python -m aiceo.master_sql
python -m aiceo.release_candidate preflight
```

Actual outcomes and any test-run timeouts are preserved in `evidence/milestone69_verification.json`. the regression timed out on this host and is **NOT** counted as passed. The previously documented the six-actor regression is not equivalent to a deployed browser-server end-to-end. Docker/Podman and PostgreSQL server tools were unavailable on the execution host, so compose-configuration parsing, real Chromium in container, signed HTTP to deployed server, real public pages, host egress and sandbox isolation were **not run**. Image digest pinning, Playwright upstream advisories, a **container-inclusive** SBOM/license inventory (the current root SBOM covers direct Python requirements only), OS user namespace, actual CPU/RAM footprint and traffic legality remain for host/security qualification. Current `RELEASE_STATUS.json` has 12 independently required gates NOT VERIFIED and explicitly blocks stable release.

## Technical references

- Playwright official Docker guide and warning on untrusted pages: https://playwright.dev/python/docs/docker
- Playwright routing, service-worker blocking and browser context: https://playwright.dev/python/docs/network
- Playwright browser contexts and permissions: https://playwright.dev/python/docs/browser-contexts
- Docker network isolation and container security must be verified on the target host; internal Compose networks alone do not prove protection against a compromised browser process.

**Next ** reviewed agent-level SearXNG/browser orchestration, evidence provenance and prompt-injection safeguards; later Milestones 71–73 govern cross-browser E2E, production infrastructure and independent authorization. No automatic release is authorized by the ZIP.
