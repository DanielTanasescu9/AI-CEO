# AI-CEO Private SearXNG search infrastructure


## What is actually implemented

- `compose.yaml` adds an internal SearXNG metasearch process and a Valkey limiter cache. Neither publishes a port. A dedicated internal Docker network connects **only** the API and SearXNG, with static service/API IPs. Valkey resides on a different internal network; only SearXNG joins a separate outbound network to query public search engines. The worker, init and PostgreSQL are not members of the search-client network. The search service's external egress remains subject to **host firewall / egress policy verification**, not provided as an unqualified Docker security guarantee.
- `searxng/settings.yml` explicitly enables `search.formats: [html,json]`, safe-search 2, the Valkey limiter and a non-public instance, and disables image proxy/debug. `searxng/limiter.toml` permits **only** the fixed AI-CEO API bridge IP (`172.30.68.11/32`) around SearXNG's default low API-bot threshold. AI-CEO itself applies strict per-company sliding limits; a different API bridge IP requires matching edits and a fresh audit. Direct access by arbitrary agents/containers is prohibited by network topology.
- `aiceo/searxng_private.py` accepts exactly `http://searxng:8080/search`, validates a bounded RFC1918 Docker subnet and expected static service IP, verifies that *all* DNS answers equal that IP, pins the actual HTTP connect to that IP, sends a fixed Host header, has no proxy/credential/cookie forwarding, never follows redirects and only permits GET `/search` with a 2..240-character `q` and `format=json` or GET `/healthz`. It rejects extra methods, paths, query parameters, DNS pivots, compressed responses and unexpected status codes; hard limits are 256,000 bytes and 2..12 seconds (default 5 seconds). The existing the public research SSRF restrictions remain unchanged.
- The existing `research.search` tool retains its owner confirmation, company/project/agent/grant checks, expiring sessions, request deduplication, canonical ToolInvocation/ResearchRequest receipts, revocation rechecks and existing audit trail. Search-only sessions may now supply `hosts: []` **only** in configured private SearXNG mode with an explicit `research.search` grant. Public fetch/render still require separate operator public-host policy and explicit grants; search-result links never trigger automatic navigation.
- Query budgets default to **30 requests per company per rolling hour and 200 per company per rolling day**, bounded by operator safety ceilings and configurable via the generated private environment (`0` denies new queries). **Every durable search admission counts, including errors**, while same-key idempotent retries do not. Existing authenticated POST company lock serializes per-company admissions across sessions on PostgreSQL; real multi-host PostgreSQL concurrency is still an independent gate. A GET `/api/research/search/status` returns owner-only service liveness and admitted usage counters. `/healthz` is **liveness, not proof of working search engines**. JSON results report `upstream_degraded` when unresponsive engines are disclosed; snippets remain untrusted data and are not reviewed citations.
- The first-install Docker configurator now generates a distinct cryptographically random `SEARXNG_SECRET` and validates matching bridge/subnet IPs, bot limiter allowlist, finite query budgets and timeout. No credentials, fake users or runtime database are included in ZIPs. The service's default image tag is floating: **production must pin/verify digests, scan dependencies and verify image provenance**.

## Local verification performed

- **31/31** the tests passed (mocked network transport, TestClient, and static Compose contract).
- **89/89** selected inherited , 60, 65, 66, 67 tests passed. The focused the plus the packaging run passed **49/49**.
- Canonical **203-table** SQL/ORM parity, Python compilation, and configuration-file YAML parsing passed. The existing strict source-signature scan reported **zero** findings in 401 scanned files; advisory and supply-chain scans remain NOT RUN.
- Docker installer created a disposable random-secret configuration with mode `0600` and its static doctor passed; the tools-required live doctor, Docker Compose CLI validation, Valkey startup, real SearXNG container and public search engines were **NOT RUN** because this host lacks Docker/Podman and PostgreSQL server tools.

## Installing on an operator-controlled Docker host

From the extracted `AI_CEO/` directory, with Docker/Compose V2 and enough RAM/network access:

```sh
python -m aiceo.installer setup --mode docker --env .env
python -m aiceo.installer doctor --mode docker --env .env --require-tools
docker compose --env-file .env config --quiet
docker compose --env-file .env up --build -d
docker compose --env-file .env ps
```

The setup command refuses to overwrite an existing `.env`. If reusing an existing the host-only `.env`, add a fresh random `SEARXNG_SECRET` (at least 32 URL-safe characters) and the bridge/search limit values from `.env.example`; re-run `doctor`. For a fully private first-run Compose configuration, never expose development API beyond loopback and terminate TLS at an operator-owned reverse proxy before any external use.

Operator-only checks (nothing is mapped to a public SearXNG port):

```sh
docker compose --env-file .env exec -T api python -c 'from aiceo.searxng_private import health; print(health())'
docker compose --env-file .env exec -T api python -c 'from aiceo import research; print(research.search("AI CEO research", [])["results"][:2])'
docker compose --env-file .env exec -T searxng-valkey valkey-cli ping
docker compose --env-file .env ps
```

A successful health report only proves that `/healthz` was reachable from the API container. The second test exercises actual external search engines and may return no results or fail because public providers throttle or block requests; assess and report that outcome, never silently change engines or bypass access policies. Use temporary owner accounts/project grants and call `/api/research/search/status` for an application-level test. Run `python -m pytest -q tests/test_milestone68_searxng.py tests/test_milestone24.py` for local tests.

## Operational considerations

- No general private URL or IP allowlist was added for MCP, A2A, website capture, tools or browser. The SearXNG Docker network is *not* equivalent to a formally verified egress firewall. Administrators must isolate containers, block public/metadata/LAN egress except necessary public search engines, verify bridge isolation under adverse network/DNS conditions and inspect firewall rules on the target host.
- Docker Compose/Valkey live startup and restart was not possible in the author's execution environment. CI contains a target Docker job that must pass on a suitable runner; a configured job is not the same as a completed run. The SearXNG limiter/Valkey dependencies, image digest pinning, actual search-provider behavior, timeout/recovery, multi-host PostgreSQL race testing, observability and resource consumption remain real-target acceptance gates.
- `/healthz` cannot verify search engines, their legal terms, completeness, date accuracy or uptime. Query text is sent to SearXNG and onward to selected search providers. Avoid sending confidential tenant data in searches. AI-CEO does not automatically transmit knowledge documents or private credentials to SearXNG; owner-initiated query text still leaves the system via search engines.
- SearXNG provides search, not browser execution. Browser capture and agent analysis have separate authorization and security boundaries.

## Primary technical references checked on 2026-11-29

- Official SearXNG container guide: https://docs.searxng.org/admin/installation-docker.html
- Official SearXNG settings and JSON formats: https://docs.searxng.org/admin/installation-searxng
- Official limiter/Valkey configuration: https://docs.searxng.org/admin/searx.limiter.html
- Official SearXNG `/healthz` implementation: https://github.com/searxng/searxng/blob/master/searx/webapp.py
- Official `limiter.toml` bot IP passlist format: https://github.com/searxng/searxng/blob/master/searx/limiter.toml
