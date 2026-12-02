# AI-CEO Authenticated E2E and Cross-Browser Qualification


## Why test layers are separate

- **Actual local HTTP layer (`tests/milestone71_http_matrix.py`) — PASSED locally:** Runs Uvicorn, independent worker and synthetic local model via HTTP, all with a disposable SQLite database and artifact directory. Six distinct test accounts across two companies: Alpha founder/owner, Alpha co-owner, Alpha viewer, Beta owner, Beta viewer, Alpha revoked member. Checks bootstrap one-shot, wrong password, missing CSRF, viewer denials, company header forgery, stale scope, cross-company data isolation, read-only research/service gates, model run completion, worker persistence, frontend static resources and a safe static-GET census. It does *not* exercise every dynamic API operation, real PostgreSQL or real external services. First execution: **103/103 assertions PASS**, 595 registered API operations inventoried, 68 static GET routes probed without 5xx.
- **Real Chromium rendering + mediated actual HTTP (`tests/milestone71_browser_bridge.py`) — PASSED locally:** The browser renders the genuine Neural Forge frontend and sends API requests through a narrowly scoped Python-to-Uvicorn HTTP bridge because host policy forbids direct browser navigation. Login, CSRF, project create+readback, malicious project title rendering, viewer-only navigation, and three viewport widths were checked. First execution: **29/29 PASS** and 132 mediated HTTP requests. It is **not** direct browser-network authenticated HTTP. Browser cookies are held by the Python test client; only its CSRF cookie is exposed to the simulated DOM to test frontend form behavior. It never uses real accounts or publicly reachable data.
- **Actual direct browser-to-HTTP (`tests/milestone71_live_browser.py`) — BLOCKED on this host:** Strict runner starts a fresh browser session with real browser-managed cookies/CSRF and opens the actual Uvicorn server over the local loopback network. When supported, it tests login, CRUD, reload, viewer permissions, missing-CSRF denial, JS exceptions, responsive widths and screenshot evidence on Chromium, Firefox and WebKit. Here Chromium navigation failed with `ERR_BLOCKED_BY_ADMINISTRATOR`; Firefox and WebKit executables were absent. All three are explicitly `BLOCKED`, not marked as passing. Browser-runner output is `evidence/milestone71/live_browser_matrix.json` and the command exits nonzero with `--strict`. **WebKit is not a substitute for native Safari**.
- **Inherited regression:** the audits (six-account, 57-view, existing Node/Chromium/HTTP exercises), the SearXNG, the browser security and the citation/authorization tests remain in the cumulative source. A previous the suite timed out and is *not* retroactively green. Rerun results for this module are recorded in the verification report; source presence alone is not test evidence.

## Run the gates

From the extracted `AI_CEO/` directory, with `python -m pip install -r requirements-test.txt` (Python 3.11+):

```sh
PYTHONPATH=.:tests python tests/milestone71_http_matrix.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone71_quality.py
python -m aiceo.master_sql
node --check static/app.js
python -m aiceo.release_candidate preflight
```

To test the browser UI with the **explicit mediated** transport when direct loopback navigation is blocked, install `playwright==1.57.0` and a compatible Chromium, then run:

```sh
PYTHONPATH=.:tests python tests/milestone71_browser_bridge.py
```

On an isolated and **permitted** test host, install the Playwright engines and run the actual strict cross-browser test; it creates and deletes only a temporary SQLite install and local model fixture:

```sh
python -m pip install playwright==1.57.0
python -m playwright install --with-deps chromium firefox webkit
PYTHONPATH=.:tests python tests/milestone71_live_browser.py --strict --engines chromium,firefox,webkit --out evidence/milestone71/target_browser.json
```

The `--out` flag is the only mode that writes evidence. Do not write to a sealed source-release copy and expect its checksum manifest to remain valid. Run target acceptance in a working checkout and attach actual fresh artifacts as an independent qualification record. `.github/workflows/tests.yml` includes a **strict** Playwright test job and uploads its report. **The existence of a CI job is not evidence that the remote runner completed it.** If the host policy blocks browser navigation, or an engine is unavailable, the strict job must fail and the source release remains blocked.

The inherited Node frontend simulation matrix is also run read-only by `tests/milestone71_frontend_inherited.py` and reports **32/32 passing modules / 555 individual PASS lines**; it does not demonstrate authenticated browser HTTP.

## Positive/negative matrix and limits

| Area | Tested local positive | Tested local negative | Still required for real release |
|---|---|---|---|
| Login/session | Uvicorn HTTP owner and role sessions; Chromium mediated login | Bad password, anonymous requests, one-shot bootstrap | Direct Chromium/Firefox/WebKit browsers, native macOS Safari |
| Companies/permissions | Two independent tenants, 6 synthetic accounts | Viewer writes, cross-company reads, revoked member, scope forgery, stale selection | Target PostgreSQL isolation/concurrency, multihost real sessions |
| UI/CRUD | Real DOM at 1440/390/320 px, form submission and backend readback | Stored malicious HTML name stays inert; viewer-only navigation | Direct browser HTTP and real assistive technology/keyboard/touch UX validation |
| API/worker | Real localhost API/worker and synthetic inference completion | CSRF/research-disabled checks, static GET response health | Real provider models, sustained load, performance budgets, recovery and failures |
| Search/browser agents | Previous 70 local contract/fixture suites | Permission/budget/SSRF/nonce/injection fixture tests | Deployed SearXNG, Valkey, Docker Chromium egress, live public hosts, red-team |
| Release | Manifest, source scan, source tests, release hold | Explicit gate denial for unauthorized public release | Independent 12-gate signoff, transitive advisories, user/privacy/legal acceptance |

**Priority coverage rule:** A status census of all registered operations is NOT exhaustive feature correctness. the inventories 595 operations, directly probes 68 safe static GET endpoints, and drives specific high-risk authenticated workflows. Dynamic mutation APIs and all UI branches are not all exercised under live HTTP; those gaps remain in the release defect/coverage ledger. Browser page rendering alone is not accessibility or security certification.

## Safety and verification conventions

- No production credentials, model keys or personal accounts are used. Synthetic invitation tokens and session cookies exist only in the temporary SQLite fixture. Test evidence contains **roles and statuses only**, never tokens, passwords or cookies.
- The synthetic local model is a deterministic provider fixture; its output does not establish real model quality. No automatic external searches, forms, payments, hiring, data transfers or self-modification are introduced by this module.
- Backend research remains owner approved with tool grants, company limits, SSRF policy, source provenance and prompt-injection quarantine. No private-network exemption is added for ordinary tool calls.
- The real Chromium service and SearXNG/Valkey Compose topology cannot be live-qualified without a Docker host and external controls. the target deployments must explicitly run PostgreSQL, network egress and recovery tests. the independently qualifies security/privacy, actual services and explicit owner publisher authorization.

## Evidence index

`evidence/milestone71/http_matrix.json`, `evidence/milestone71/browser_bridge.json`, `evidence/milestone71/live_browser_matrix.json`, `evidence/milestone71/frontend_inherited.json` (32/32 Node modules, 555 reported PASS checks), desktop/mobile Chromium screenshots, and `evidence/milestone71_verification.json`. All previous milestone evidence remains in the same cumulative ZIP. **Next milestone:** the deployment infrastructure and production hardening, followed by the independent qualification and release decision.
