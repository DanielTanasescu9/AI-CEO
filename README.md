<div align="center">

# AI-CEO

### The operating system for AI-powered organizations.

**Build your AI workforce. Delegate objectives. Orchestrate execution. Stay in control.**

*Created by Daniel Tanasescu*

[![Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-D97706?style=for-the-badge&logo=apache&logoColor=white)](LICENSE)
![Self-hosted](https://img.shields.io/badge/Deployment-Self--Hosted-0D9488?style=for-the-badge)
![Model agnostic](https://img.shields.io/badge/AI-Model_Agnostic-7C3AED?style=for-the-badge)
![Multi-agent](https://img.shields.io/badge/Architecture-Multi--Agent-4338CA?style=for-the-badge)

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=for-the-badge&logo=css&logoColor=white)

[![Schema](https://img.shields.io/badge/Database-203_tables-475569?style=flat-square)](database/AI_CEO_MASTER_DATABASE.sql)
[![Contributions](https://img.shields.io/badge/Contributions-Welcome-15803D?style=flat-square)](CONTRIBUTING.md)
[![Governance](https://img.shields.io/badge/Community-Governed-0D9488?style=flat-square)](GOVERNANCE.md)

[Overview](#overview) · [Capabilities](#capabilities) · [How it works](#how-it-works) · [Architecture diagram](#architecture-diagram) · [Screenshots](#interface-gallery) · [Installation](#getting-started)

[Security](#security-and-governance) · [Documentation](#documentation) · [Contributing](CONTRIBUTING.md) · [License](#license)

</div>

---

> **Disclaimer:** AI-CEO is provided "AS IS", without warranties of any kind. Use is at your own risk; liability is limited under the [Apache License 2.0](LICENSE).

## Overview

AI-CEO is a self-hostable, model-agnostic operating platform designed to bring AI agents, human teams, executive planning, software engineering, research and business operations into one governed system.

Unlike a single chatbot or isolated agent script, AI-CEO is designed around persistent company objectives, delegated responsibilities, bounded execution, shared knowledge, financial controls and reviewable outcomes. Its native orchestration engine coordinates work while the human owner retains authority over permissions, budgets and consequential decisions.

The project aims to make advanced AI orchestration accessible without mandatory paid software tiers, mandatory cloud accounts or a single required AI vendor. Model inference, hosting and optional external services may still incur costs.

<div align="center">
<img src="screenshots/01_dashboard.png" alt="AI-CEO Mission Control dashboard" width="100%" />
<sub>Mission Control — captured from the application interface.</sub>
</div>

## Platform at a glance

<table>
<tr>
<td width="50%" valign="top"><h3>01 · Executive intelligence</h3>Translate company objectives into evidence-linked plans, priorities, assignments and reviewable decisions.</td>
<td width="50%" valign="top"><h3>02 · Agent orchestration</h3>Coordinate specialized agents through a shared bounded runtime, workflow state, tools and model selection.</td>
</tr>
<tr>
<td valign="top"><h3>03 · Research & engineering</h3>Collect reviewed sources, draft evidence-backed findings, propose code changes and manage Git-based artifacts.</td>
<td valign="top"><h3>04 · Business operations</h3>Connect objectives, workforce, finance, product, sales, marketing, customer operations and executive reporting.</td>
</tr>
<tr>
<td valign="top"><h3>05 · Model freedom</h3>Choose among four configurable inference routes, with explicit budget and privacy rules.</td>
<td valign="top"><h3>06 · Human governance</h3>Keep ownership, approvals, security boundaries, spending limits and final decisions with people.</td>
</tr>
</table>

## Why AI-CEO?

| Principle | Design approach |
|---|---|
| Human authority | The owner defines goals, grants permissions and reviews consequential actions. |
| Native orchestration | One shared runtime for agents, workflows, execution receipts and approvals. |
| Model freedom | Four configurable inference routes, with explicit routing and cost controls. |
| Persistent operations | Company context, projects, decisions, artifacts and work history survive individual sessions. |
| Local-first | Run privately with local infrastructure and optionally configured local inference. |
| Accountability | Track source evidence, decisions, budget consumption and reviewed outcomes. |
| Open distribution | Self-hostable software with an Apache 2.0 source license; external compute and services may incur costs. |

## Capabilities

The following describes the application’s functional modules. Optional integrations require configuration.

| Domain | Functions |
|---|---|
| **Mission Control** | Company dashboards, project portfolio, milestones, objectives, key results and workforce planning. |
| **Executive intelligence** | Evidence-linked decisions, strategy alternatives, opportunity evaluation, delegation, bounded execution, executive briefings and reviewed optimization proposals. |
| **AI workforce** | Agent profiles, AI employee lifecycle, assignments, skills, capacity, departments, teams and role hierarchy. |
| **Agent runtime** | Typed multi-step decisions, scoped tool calls, observations, execution limits, persisted state, cancellation and recovery. |
| **Workflow engine** | Dependency graphs, branches, joins, bounded loops, parallel admission, checkpoints, approval gates and replay controls. |
| **Automation** | One-time and recurring schedules, reviewed event subscriptions, monitoring, incidents and escalation. |
| **Model Hub** | Provider configurations, model routing, usage accounting, quotas, budget settlement and local-first admission policies. |
| **Research** | Owner-approved SearXNG queries, private read-only Chromium captures, reviewed source ingestion and cited agent drafts. |
| **Knowledge** | Company-scoped records, reviewed source material, retrieval and provenance-linked evidence. |
| **Engineering Studio** | Reviewed code changes, Git branches and commits, safe ZIP handling, build plans, static previews and optional scoped GitHub integration. |
| **Communication** | Persistent text conversations, optional local turn-based speech and configurable messaging/SMTP connectors. |
| **Finance** | Internal cost centers, budgets, expense/revenue records, review gates, reconciliation and financial intelligence. |
| **Business intelligence** | Typed datasets, KPIs, source-linked reports, trends, risk registers and early warnings. |
| **Product and innovation** | Initiatives, requirements, prioritization, roadmaps, experiments and internal release reviews. |
| **Sales** | CRM, leads, account plans, pipeline, proposals and individually approved optional SMTP dispatch. |
| **Marketing** | Campaign planning, reviewed content and SEO drafts, manual observations and funnel reporting. |
| **Customer operations** | Support ticket intake, triage, SLA monitoring, escalations and reviewed knowledge-linked replies. |
| **Human resources** | Human employee lifecycle, job drafts, structured candidate intake, interview scheduling and human-led evidence review. |
| **Governance** | Scoped authority, approval chains for supported actions, revocation, audit receipts and independent-owner run verification. |
| **Operations** | Health diagnostics, release preflight, encrypted backup tooling, recovery procedures and qualification evidence. |

Recruitment and interviews are human-reviewed; AI-CEO does not make autonomous consequential hiring decisions. Marketing does not automatically publish campaigns, and internal finance records are not a bank or payment service.

## How it works

```mermaid
flowchart TD
    A[Human owner sets an objective] --> B[Executive intelligence]
    B --> C[Evidence and proposed plan]
    C --> D{Policy, scope and approval}
    D -->|Rejected or expired| E[Stop or revise]
    D -->|Authorized| F[Native workflow engine]
    F --> G[Assigned AI agents and human tasks]
    G --> H[Model gateway and scoped tools]
    H --> I[Persisted observations and artifacts]
    I --> J[Review and verification]
    J -->|Rework required| C
    J -->|Accepted| K[Outcome and executive reporting]
    classDef owner fill:#312e81,color:#fff,stroke:#818cf8
    classDef engine fill:#155e75,color:#fff,stroke:#22d3ee
    classDef gate fill:#92400e,color:#fff,stroke:#f59e0b
    classDef result fill:#14532d,color:#fff,stroke:#4ade80
    class A,B owner
    class F,G,H engine
    class D,J,E gate
    class I,K result
```

For example, an owner could define a market research objective, approve a bounded research plan, select an AI model and authorize a set of sources. The system can retain the observations, produce a cited draft, record the execution costs and present the outcome for review. New external search or browsing requests require explicit authorization; source citations do not guarantee factual correctness.

### A practical workflow: from objective to reviewed result

1. **Establish authority.** Create the owner account, select the company, configure an eligible model and establish a project budget and permitted tools.
2. **Define the objective.** Record measurable success criteria, the desired deliverable and restrictions. For the Executive Decision Engine, associate an active corporate objective with two to six eligible research projects and feasible agent allocations.
3. **Review and delegate.** The owner reviews the proposed assignments, evidence, limits and exposure. An admitted native run uses the selected provider and canonical execution controls rather than granting the agent unrestricted authority.
4. **Execute and record.** The runtime persists steps, tool invocations, observations, artifacts, costs and failures. Rejected, expired or unauthorized operations must stop or be revised.
5. **Verify the result.** Review the original run against defined acceptance criteria. The separate verification module can open cases for eligible completed native runs; machine checks and an independent owner review are distinct from task completion.
6. **Decide.** The human owner accepts or requests rework. Review AI-generated work for accuracy and suitability before acting on it.

### Example: private research without unrestricted browsing

The research pipeline separates **discovery**, **capture**, **review** and **agent reasoning**. An owner creates a company-scoped research session, explicitly grants and approves the query or browser action, and reviews any captured documents. SearXNG results are unverified discovery entries. Only approved, non-quarantined local evidence with pinned document IDs and hashes is admitted to the research agent's local-only execution. Its read-only `research.results` and `research.evidence` tools cannot initiate new network requests. The output is a draft with traceable excerpts, not a certified statement of truth.

```mermaid
flowchart LR
    A[Owner authorization] --> B[SearXNG discovery]
    B --> C[Owner-approved read-only capture]
    C --> D{Source reviewed?}
    D -->|No| E[Exclude or quarantine]
    D -->|Yes| F[Pinned local evidence]
    F --> G[Bounded local agent]
    G --> H[Cited draft for human review]
    classDef control fill:#312e81,color:#fff,stroke:#818cf8
    classDef research fill:#155e75,color:#fff,stroke:#22d3ee
    classDef gate fill:#92400e,color:#fff,stroke:#f59e0b
    classDef evidence fill:#14532d,color:#fff,stroke:#4ade80
    class A,G control
    class B,C research
    class D,E gate
    class F,H evidence
```

See the [Executive Decision Engine](docs/EXECUTIVE_DECISIONS.md), [independent run verification](docs/INDEPENDENT_VERIFICATION.md) and [agent research documentation](docs/AGENT_RESEARCH.md) for exact workflow requirements.

## Architecture diagram

The diagram below shows the high-level structure of AI-CEO and how the browser interface, control plane, runtime, governance layer, model gateway, tools and storage interact. GitHub renders this Mermaid block directly inside the README.

```mermaid
flowchart TB
    UI[Browser interface - HTML CSS JavaScript] --> API[FastAPI control plane]
    API --> AUTH[Identity and company authority]
    API --> EXEC[Executive and business modules]
    AUTH --> RUN[Native agent and workflow runtime]
    EXEC --> RUN
    RUN --> GOV[Permissions, approvals and budget controls]
    GOV --> HUB[Unified model gateway]
    GOV --> TOOLS[Scoped tools and reviewed integrations]
    HUB --> M1[Managed API]
    HUB --> M2[Hosted open model]
    HUB --> M3[Local inference endpoint]
    HUB --> M4[Dedicated GPU endpoint]
    TOOLS --> SEARCH[Private SearXNG]
    TOOLS --> BROWSER[Private Chromium service]
    TOOLS --> STUDIO[Engineering and Git]
    API --> DB[(PostgreSQL or local SQLite)]
    RUN --> DB
    RUN --> ART[Artifacts and audit evidence]
    classDef control fill:#312e81,color:#fff,stroke:#818cf8
    classDef runtime fill:#155e75,color:#fff,stroke:#22d3ee
    classDef security fill:#92400e,color:#fff,stroke:#f59e0b
    classDef storage fill:#14532d,color:#fff,stroke:#4ade80
    class UI,API,EXEC control
    class RUN,HUB,TOOLS runtime
    class AUTH,GOV security
    class DB,ART storage
```

### Technology stack

<div align="center">

**Data & infrastructure**

![SQL](https://img.shields.io/badge/SQL-Relational_Data-334155?style=for-the-badge)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Compose](https://img.shields.io/badge/Docker_Compose-2563EB?style=for-the-badge)
![Caddy](https://img.shields.io/badge/Caddy-1F88C0?style=for-the-badge&logo=caddy&logoColor=white)

**Research, automation & engineering**

![SearXNG](https://img.shields.io/badge/SearXNG-3050FF?style=for-the-badge)
![Valkey](https://img.shields.io/badge/Valkey-DC382D?style=for-the-badge)
![Playwright](https://img.shields.io/badge/Playwright-2EAD33?style=for-the-badge)
![Chromium](https://img.shields.io/badge/Chromium-4285F4?style=for-the-badge&logo=googlechrome&logoColor=white)
![Git](https://img.shields.io/badge/Git-F05032?style=for-the-badge&logo=git&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)

</div>

| Layer | Technologies and role |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn — HTTP API and control plane |
| Frontend | Native JavaScript, HTML5, CSS3 — browser-based workspace and interview portal |
| Persistence | SQLAlchemy, PostgreSQL 16 in Compose, SQLite for lightweight local mode, psycopg |
| HTTP and contracts | HTTPX, JSON Schema, PyYAML — transport, validation and configuration |
| Authentication and encryption | Argon2, cryptography — credential and encrypted archive mechanisms |
| Deployment | Docker, Compose, Caddy production configuration, optional private integrations |
| Research | SearXNG, Valkey, Playwright, Chromium — search and scoped page capture services |
| Testing | pytest, JavaScript checks, HTTP fixtures, browser tests |

See [runtime requirements](requirements.txt) and [Compose topology](compose.yaml). These badges identify technologies present in the candidate; they do not imply endorsement or independently verified deployment.

### Four model routes

| Route | Purpose |
|---|---|
| Managed API | Use configured external model-provider APIs. |
| Hosted open model | Connect to an externally hosted compatible inference service. |
| Local inference | Use a trusted local model endpoint under local routing rules. |
| Dedicated GPU | Connect to a configured dedicated inference endpoint. |

No model weights or provider credentials are bundled by the launcher. Local-only policies are designed to reject unauthorized cloud fallback.

### Choosing a model and privacy policy

| Policy | Intended inference behavior |
|---|---|
| `standard` | Use an eligible configured route subject to existing permissions, budgets and selection rules. |
| `prefer_local` | Prefer eligible local inference; automatic remote fallback requires explicit owner opt-in. |
| `offline_only` | Reject nonlocal inference and silent cloud fallback for the native model routes. |

Model profiles can record CPU, RAM and GPU requirements, and admission checks can consider observed host resources and concurrency limits. A local endpoint is not necessarily a guarantee of network isolation: these policies are not an application-wide firewall, and no model weights are distributed. See [Local-first Optimization](docs/LOCAL_FIRST_OPTIMIZATION.md).

## Interface gallery

<table>
<tr><td width="50%"><img src="screenshots/02_projects.png" alt="Projects"/><br/><b>Project portfolio</b></td><td width="50%"><img src="screenshots/03_agents.png" alt="Agents"/><br/><b>AI workforce</b></td></tr>
<tr><td><img src="screenshots/04_web_research.png" alt="Web Research"/><br/><b>Research workspace</b></td><td><img src="screenshots/05_model_hub.png" alt="Model Hub"/><br/><b>Model Hub</b></td></tr>
</table>

<details>
<summary><b>Mobile navigation</b></summary>
<br/>
<img src="screenshots/06_mobile_model_hub_navigation.png" width="320" alt="Mobile navigation with Model Hub selected"/>
</details>

These are authentic Chromium captures with synthetic data and a Python-mediated local HTTP bridge, not generated mockups or direct production browser validation. See [screenshot evidence](screenshots/README.md).

## Getting started

Download the complete source archive. Extract it to a permanent folder before starting. Keep the server on localhost.

### Windows 10/11 — full private stack

1. Install Python 3.11+ (3.13 recommended) and Docker Desktop with Linux containers and Compose v2.
2. Complete Docker Desktop's first-run setup, then double-click `START_AI_CEO.bat`.
3. The launcher prepares a private configuration and environment, starts the Compose stack, checks readiness and opens the browser at **http://127.0.0.1:8000/**.
4. Open the generated `.env` privately and use its `AI_CEO_BOOTSTRAP_TOKEN` in the first-owner registration form. Create your own account and workspace.
5. Set `AI_CEO_ALLOW_SIGNUP=0` after registration, stop and restart the stack, then configure an authorized model provider in Model Hub.

| Launcher | Action |
|---|---|
| `START_AI_CEO.bat` | Start the full private Docker stack. |
| `STOP_AI_CEO.bat` | Stop the stack without deleting persistent volumes. |
| `START_AI_CEO_LOCAL.bat` | Start a separate lightweight Python/SQLite installation. |

Create a desktop shortcut to `START_AI_CEO.bat` for convenient startup. This is a browser-based application with a launcher, not a native packaged `.exe`.

### Linux / macOS

With Python 3.11+ and appropriate Docker prerequisites, run from the extracted application root:

```bash
python3 -m aiceo.desktop_launch start --mode docker
```

To stop:

```bash
python3 -m aiceo.desktop_launch stop --mode docker
```

For a separate lightweight installation without Docker:

```bash
python3 -m aiceo.desktop_launch start --mode local
```

The lightweight mode uses SQLite and does not provide the private Docker search, Valkey or browser services. Stop it with Ctrl+C. Do not run both profiles together or reuse incompatible database configurations. First setup requires network access to install dependencies. 

Read [START_HERE.md](START_HERE.md) for troubleshooting, first-owner setup and safe shutdown. Never share `.env`, delete volumes to switch profiles or expose the development port publicly.

## Security and governance

AI-CEO is designed to enforce company-scoped authority rather than give agents unrestricted access to the host or external systems.

- Company identity, membership and scoped resource authorization.
- Explicit tool grants, bounded steps, runtime limits and budget controls.
- Review and expiry for supported consequential actions.
- Durable receipts, execution history, source hashes and conservative uncertain-state reconciliation.
- Owner-reviewed browser/search operations with host restrictions and read-only capture.
- Private configuration, authentication and encrypted whole-installation backup tooling.
- Human decision authority over sensitive employment and business outcomes.

For safe operation and responsible vulnerability reporting, see [SECURITY.md](SECURITY.md) and [production operations](docs/PRODUCTION_OPERATIONS.md).

## Repository structure

```text
AI_CEO/
├── aiceo/                         # API, runtime and business modules
├── static/                        # Browser interface and interview portal
├── database/
│   └── AI_CEO_MASTER_DATABASE.sql  # Canonical fresh-install PostgreSQL schema
├── browser_service/               # Private browser service
├── searxng/                       # Search service configuration
├── ops/                           # Operational tooling
├── tests/                         # Functional and regression tests
├── evidence/                      # Recorded test evidence
├── screenshots/                   # Actual application captures
├── benchmarks/                    # Benchmark tooling and evidence
├── docs/                          # Technical and operating documentation
├── .github/workflows/             # CI definitions
├── compose.yaml                   # Local container stack
├── compose.production.yaml        # Target deployment configuration
├── START_AI_CEO.bat               # Windows launcher
├── START_AI_CEO_LOCAL.bat         # Lightweight launcher
├── STOP_AI_CEO.bat                # Safe stack stop
├── START_HERE.md                  # Installation instructions
├── RELEASE_STATUS.json            # Machine-readable validation policy
├── LICENSE                        # Apache 2.0 license text
└── README.md
```

The greenfield PostgreSQL schema contains 203 tables in one canonical fresh-install SQL file. No historical migration chain is required for a fresh installation.


## Documentation

| Guide | Purpose |
|---|---|
| [Start here](START_HERE.md) | Installation, local configuration and shutdown |
| [Architecture](docs/ARCHITECTURE.md) | Components, execution and database contracts |
| [Testing](docs/TESTING.md) | Reproducible tests and package integrity |
| [Feature documentation](docs/INDEX.md) | Detailed operator and developer guides |
| [Contributing](CONTRIBUTING.md) | Contribution workflow and engineering standards |
| [Governance](GOVERNANCE.md) | Maintainer responsibilities and restricted automation |
| [Security](SECURITY.md) | Responsible disclosure and safe configuration |
| [Third-party notices](THIRD_PARTY_NOTICES.md) | Dependency attribution |

## Project vision

AI-CEO brings together executive intelligence, a native agent runtime, engineering workflows and business operations under one human-governed control plane. It is an independent project inspired by the capabilities of LangGraph, CrewAI, OpenHands, Hermes Agent, OpenClaw, Paperclip and JamJet, not a bundle of those applications or a claim of benchmark superiority.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and [GOVERNANCE.md](GOVERNANCE.md) before submitting a pull request. The project uses automated checks and a restricted automatic merge lane for small community notes; executable and security-sensitive changes require maintainer review.

## License

See the [Apache License 2.0](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md). Third-party components retain their applicable licenses.

**Copyright © 2026 Daniel Tanasescu**

---

<div align="center">

### AI-CEO

**One platform. Many agents. Human authority.**

</div>
