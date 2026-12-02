# AI-CEO architecture

AI-CEO uses one FastAPI control plane, one company-scoped authority model, a durable agent/workflow runtime and a shared model gateway. The browser frontend is native HTML, CSS and JavaScript. Python services coordinate durable work, tool grants, approvals, budgets, cancellation, recovery and reviewed results.

```mermaid
flowchart TB
  UI[Browser interface] --> API[FastAPI]
  API --> AUTH[Company identity and permissions]
  API --> EXEC[Executive and business modules]
  AUTH --> RUN[Agent and workflow runtime]
  EXEC --> RUN
  RUN --> GOV[Governance and budget controls]
  GOV --> HUB[Model gateway]
  GOV --> TOOL[Scoped tools and integrations]
  HUB --> M1[Managed API]
  HUB --> M2[Hosted open model]
  HUB --> M3[Local inference]
  HUB --> M4[Dedicated GPU]
  TOOL --> RESEARCH[Private search and browser]
  TOOL --> STUDIO[Engineering and Git]
  API --> DB[(PostgreSQL / SQLite)]
  RUN --> DB
  RUN --> ART[Artifacts and audit records]
```

## Source contracts

- `aiceo/api.py` mounts the HTTP API and browser interface; API modules delegate to the native runtime and scoped services.
- `aiceo/agent_engine.py`, `graph_engine.py`, `runtime.py`, `worker.py` and `workflows.py` coordinate bounded tasks and persistent execution state.
- `aiceo/modelhub.py`, `gateway.py`, `model_routes.py` and `local_first.py` centralize model selection, credentials and usage policy.
- `aiceo/company_authority.py`, `security.py`, `governance.py` and `financial_scope.py` define and enforce permissions and review boundaries.
- `database/AI_CEO_MASTER_DATABASE.sql` is the canonical fresh-install database schema. Keep ORM definitions and this SQL consistent; do not introduce a parallel schema authority.
- `static/` provides the main workspace and isolated interview portal. The Neural Forge theme is responsive and uses accessible contrast, permission-filtered navigation and explicit company context.
- The full stack includes private SearXNG, isolated browser execution, model-provider integrations, backups and scoped engineering tools. Local SQLite mode is a separate lightweight profile.

## Key technical guides

- [UI design](NEURAL_FORGE.md)
- [Private search](PRIVATE_SEARXNG.md)
- [Secure browser](SECURE_BROWSER.md)
- [Agent research](AGENT_RESEARCH.md)
- [Authenticated browser and API testing](AUTHENTICATED_E2E.md)
- [Deployment infrastructure](PRODUCTION_OPERATIONS.md)
- [Package validation](FINAL_QUALIFICATION.md)

See the [feature index](INDEX.md), [testing guide](TESTING.md) and [security policy](../SECURITY.md). Maintain approval and tenant boundaries for all changes. See [deployment infrastructure](PRODUCTION_OPERATIONS.md) for deployment configuration.
