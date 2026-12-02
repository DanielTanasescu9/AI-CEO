# Installation and Configuration

This is a fresh-install workflow for a new, never-deployed AI-CEO. No migrations, customer data transfer, destructive reset or upgrade path is provided. One canonical complete `database/AI_CEO_MASTER_DATABASE.sql` represents the 198 SQLAlchemy tables for a **new empty PostgreSQL database**. Disposable local SQLite uses the equivalent ORM metadata. No paid AI API, cloud login, local LLM, Docker daemon or GPU is needed to run the synthetic first-task check.

## Supported installation routes and qualification matrix

| Route | Implementation | Actual qualification in this module |
|---|---|---|
| Linux, Python 3.11+ / local SQLite | Portable installer; runtime dependency install, generated private config, fresh schema, 127.0.0.1 API and worker, isolated HTTP fixture smoke | **PASS** in Linux build container for CLI, fresh DB and fixture task; environment details and commands in `evidence/milestone60_verification.json` |
| Windows 10/11, Python 3.11+ / local SQLite | Same cross-platform `python -m aiceo.installer` CLI; `os.O_EXCL` file creation; `python -m pip` commands | **NOT TESTED** on actual Windows / PowerShell; installation path supported in source but unqualified |
| macOS 13+, Python 3.11+ / local SQLite | Same cross-platform CLI; POSIX private config mode and loopback service | **NOT TESTED** on actual macOS; actual Apple Silicon/Intel and service manager unqualified |
| Docker Engine + Compose v2, PostgreSQL 16 | Separate `db`, `init`, `api`, `worker` services; health probes; private volume persistence; loopback-only host API port; fresh SQL verified before init | **NOT EXECUTED** against a live Docker daemon in this build environment; Compose configuration is reviewed but not operationally qualified |
| Public HTTPS / multi-host / large tenancy | Production-mode cookie/host/bootstrap validation from ; operator-managed HTTPS ingress required | **NOT QUALIFIED**; do not make a publicly exposed production deployment on the basis of this module |

## Python local setup (Windows, Linux, macOS)

Open a terminal/PowerShell in the extracted `AI_CEO/` folder. Use a fresh project directory, not a previously initialized database. Use Python **3.11+**; Python 3.13 was used for this module's measured Linux run. The same commands are valid in PowerShell, CMD, Bash and zsh when `python` resolves to the intended interpreter; on Windows, `py -3.11 -m ...` is an alternative.

```console
python -m venv .venv
```

Activate the virtual environment appropriate to the shell: `source .venv/bin/activate` (Linux/macOS) or `.venv\Scripts\Activate.ps1` (PowerShell; governed by your local execution policy) or `.venv\Scripts\activate.bat` (Windows CMD).

```console
python -m pip install -r requirements.txt
python -m aiceo.installer setup --mode local --env .env
python -m aiceo.installer doctor --mode local --env .env --check-db
python -m aiceo.installer serve --env .env
```

In **another terminal** with the same environment activated and in `AI_CEO/`:

```console
python -m aiceo.installer worker --env .env
```

Open **http://127.0.0.1:8000/**. Create the first owner with an original email and password; copy the **private** `AI_CEO_BOOTSTRAP_TOKEN` from your local `.env` into the registration form. Do not copy tokens into support messages, GitHub or screenshots. After owner creation, change `AI_CEO_ALLOW_SIGNUP=0` and restart the API/worker; no extra owner can self-register through the one-time bootstrap even before this change. An operator configuring a real provider or a trusted local OpenAI-compatible model can then submit a real task; the synthetic setup check does **not** configure a permanent fake model in their real database.

The `setup` command has three effects: (1) create an exclusive, private, randomly credentialed `.env`, (2) initialize or verify the exact current master schema **without modifying an existing database**, and (3) run an isolated local task test using temporary SQLite, a disposable bootstrap user, and an ephemeral HTTP model fixture. The test validates actual API/worker admission and settlement; it **does not** validate a real LLM, provider credentials, inference quality or host isolation. It returns JSON without secrets or test output. The disposable fixture database is deleted at completion. Run `python -m aiceo.installer smoke` to repeat only that independent test; it does not read `.env` or touch the installed database.

**Important:** `setup` never overwrites `.env`; a repeated `setup` fails safe. To validate an existing installation, use `doctor --check-db`. To verify the exact schema without resetting data, use `init-db --mode local` (it refuses mismatched schemas). Do not remove `data/` or the database files as a troubleshooting shortcut if they contain user data.

## Docker + Compose (optional)

Docker Engine and the **Compose v2 plugin** are required on the machine. Docker is optional; the local Python route does not use it.

```console
python -m aiceo.installer configure --mode docker --env .env
python -m aiceo.installer doctor --mode docker --env .env --require-tools
docker compose --env-file .env config --quiet
docker compose --env-file .env up --build -d
docker compose --env-file .env ps
```

The configuration generator creates a 32+-character random bootstrap token and URL-safe PostgreSQL password; neither is printed. The Compose stack sets the database URL internally (the host `.env` intentionally has an empty `AI_CEO_DATABASE_URL`). PostgreSQL's data volume is persistent. The one-time `init` service applies/verifies the canonical fresh schema after PostgreSQL reports healthy, and `api`/`worker` depend on successful initialization. The API publishes to **127.0.0.1:8000** on the host. An API healthcheck probes its actual local `/api/health` route. Confirm the health status and open the loopback URL to register the first owner using the local bootstrap token. Once registered, disable signup in `.env` and recreate `api` and `worker` as appropriate.

On supported Linux/macOS Docker hosts, `host.docker.internal` is mapped to the host gateway by Compose. This is a **trusted operator-owned local-model endpoint option only**; no local model is installed automatically. Windows Docker Desktop networking, native engine compatibility and exact Compose behavior **must be verified locally**. Never configure a third-party endpoint as trusted solely to bypass SSRF checks. No external API keys are required for initial install.

**Do not use** `docker compose down -v` on an installation containing data; that destroys named volumes. Do not `docker compose up` on an already populated, incompatible database expecting migration: the `init` service will fail on schema mismatch. Keep `.env`, persistent PostgreSQL data and artifacts protected. Real PostgreSQL init, restore and live task execution still require a target-host test before production release.

## Configuration diagnostics

- `configure`: writes new `0600` POSIX config (Windows uses native filesystem controls) with `O_EXCL` and rejects symlinks/existing files. No forced overwrite or test credentials are shipped.
- `doctor`: checks private config permissions where supported; redacts secrets; rejects placeholders, weak bootstrap secret, missing Docker DB secret, disallowed shell-substitutions, duplicate keys and runtime production misconfiguration. Can optionally inspect the local SQLite schema **read-only** or demand that Docker Compose v2 is installed. It does not expose a credential value, dump `.env`, or contact an AI provider.
- `init-db`: local fresh SQLite only; no migration. Docker's `init` service uses the verified, complete canonical PostgreSQL SQL on empty databases and checks existing schemas. Never use an existing production DB as a target for test setup.
- `smoke`: runs against **temporary data** and an ephemeral loopback HTTP model simulator; asserts one native task is actually completed and its result is persisted and settled. Test code is isolated from owner data.
- `serve` and `worker`: local mode requires valid, existing canonical SQLite schema. The API binds **127.0.0.1** and never becomes a public production server through this installer. Real provider endpoints and credentials are configured separately by the owner.

## Typical troubleshooting

| Symptom | Cause / action |
|---|---|
| `.env` already exists | Intentional safe refusal; run `doctor`, never overwrite active credentials. |
| Missing or incompatible database | Fresh install into an empty path/database; if an older schema exists, back it up and stop. There is deliberately **no** database migration path. |
| `sqlite3.OperationalError: unable to open database file` | Verify write access to the project `data/` directory; `init-db` creates the directory for a fresh local path. |
| `doctor` rejects .env mode | On Linux/macOS use `chmod 600 .env`. Do not share the secrets file. |
| Bootstrap rejected | Confirm owner creation is enabled, token matches the private .env and no owner has been registered. Owner registration is intentionally one-time. |
| Local browser cannot connect | Start `serve` and check `http://127.0.0.1:8000/api/health`; keep the service terminal open. |
| Tasks remain queued | Run the separate `worker` process, configure a valid provider and inspect budget/permission/model policy. Synthetic smoke passing does not prove a real model works. |
| Docker Compose version unavailable | Install a supported Engine and Compose v2 plugin, or use Python local mode. |
| Docker init exits with schema mismatch | Existing database is not identical to the expected master; this tool does not upgrade existing data. Stop and inspect before any destructive action. |
| SSL/Host validation fails in production mode | HTTPS must terminate at an owned trusted proxy, cookies must be secure and hosts explicitly allowlisted; localhost development is not externally deployable. |

## Milestone acceptance / open gates

Executed: disposable local fresh database init, non-overwriting config, exact-schema repeat, invalid/mismatched database and security negative tests, local authenticated API/worker/HTTP fixture first-task result and separately run backend regressions as recorded. Remaining: real Windows and macOS clean-install trials, real Docker/Compose build with PostgreSQL initialization, real separately configured local/hosted model task, production reverse-proxy/TLS qualification, multi-host concurrency, dependency/installer reproducibility on frozen offline packages, and independent browser, accessibility, security, disaster-recovery and release review.

**Next: Local-first Optimization**.
