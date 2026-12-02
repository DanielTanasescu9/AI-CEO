# Target Production Infrastructure, TLS and Encrypted Recovery

This is a new, greenfield installation. It is not a migration or upgrade of an installed customer instance. The one canonical fresh-install database file remains `database/AI_CEO_MASTER_DATABASE.sql` with 203 tables.

## Architecture and trust boundaries

The new **standalone** `compose.production.yaml` does not combine with `compose.yaml`. Only a Caddy TLS gateway publishes `80/tcp` and `443/tcp`. Caddy connects to the API over a Docker `ingress_private` network only; it is **not** attached to the database, search, browser or browser-egress networks. PostgreSQL, API, worker, SearXNG, Valkey and browser services have no published ports. The API has production-mode trusted-host validation and secure cookies. Application containers use non-root users as supplied by the existing Dockerfiles, read-only filesystems, temporary scratch space, capability removal, no-new-privileges, PID and memory bounds. Caddy keeps certificates and configuration in dedicated persistent volumes and log rotation is configured.

Important limits: Docker network segregation does not replace host firewall / hypervisor controls; browser egress proxy or image runtimes are not a penetration-tested sandbox; container security options must pass live image startup tests. The /69 services and real SearXNG search engines remain unqualified until those checks run on an isolated host. A trusted private model endpoint must be explicitly configured and independently audited before processing confidential captures.

## Operator prerequisites

1. A newly provisioned, controlled Linux deployment host with verified Docker Engine + modern Compose v2 plugin; current security updates; dedicated administrator; working DNS for the chosen domain; inbound HTTP 80 and HTTPS 443 to Caddy only; approved outbound egress and monitoring. Qualify supported operating systems separately. This project has not performed that validation for the owner.
2. A validated source ZIP, Docker build provenance, image/SBOM/license/advisory assessment and **verified `@sha256` digest pins** for PostgreSQL 16, Caddy, SearXNG, Valkey, and the minimal tar helper. the refuses floating tags or missing pins; `@sha256` syntax alone is not proof of authenticity. Built images (API/browser/proxy) also require source-to-image digest provenance and independent vulnerability review.
3. A private `.env` created exclusively via `python -m aiceo.installer setup --mode docker --env .env` (0600), then edited to set `AI_CEO_DEPLOYMENT_MODE=production`, `AI_CEO_COOKIE_SECURE=1`, `AI_CEO_TRUSTED_HOSTS=<exact hostname>`, `AI_CEO_PUBLIC_DOMAIN=<exact hostname>`, `AI_CEO_ACME_EMAIL=<contact>`, `AI_CEO_ALLOW_SIGNUP=0`, and each `AI_CEO_*_IMAGE` pin documented in the production manifest. Never check this file into git, paste it into messages, or ship it in the source ZIP. Never reuse developer credentials or browser signing keys.
4. A separate private passphrase file (`chmod 600`, at least 32 random bytes), stored in a secure external key manager and independently recoverable. The backup destination must be access-controlled, encrypted, durable, and preferably off-host/off-site, with documented retention and replication.
5. **Bootstrap boundary (the correction):** Keep `AI_CEO_ALLOW_SIGNUP=0` throughout production setup. Before starting Caddy or public traffic, initialize the empty PostgreSQL schema and use the private interactive `python -m aiceo.first_owner` command inside the API image. It serializes first-owner creation and issues no HTTP session. The exact target procedure below supersedes the older temporary-signup staging proposal.

The `AI_CEO_POSTGRES_IMAGE`, `AI_CEO_SEARXNG_IMAGE`, `AI_CEO_VALKEY_IMAGE`, `AI_CEO_CADDY_IMAGE`, and `AI_CEO_BACKUP_IMAGE` values must be `registry/repository@sha256:<64 lowercase hex>` and independently verified on the target. No default digest is invented. This means the production stack intentionally **cannot be launched unconfigured**.

### Source preflight (no network access)

```console
python -m aiceo.production_ops preflight --env .env
```

This checks private config permissions, exact DNS host, secure-cookie mode, signup disabled, generated internal credentials, image pin syntax, canonical SQL/ORM parity and **only-Caddy-public** Compose topology. It does **not** inspect the actual Docker daemon, DNS records, real image content, TLS certificates, uptime or live data.

### Target preflight and candidate start (target host only)

```console
python -m aiceo.production_ops preflight --env .env --live
docker compose --env-file .env -f compose.production.yaml config --quiet
# First installation only; no public ingress yet. Use a clean operator shell.
docker compose --env-file .env -f compose.production.yaml build api
docker compose --env-file .env -f compose.production.yaml up -d --wait db
docker compose --env-file .env -f compose.production.yaml run --rm --no-deps init
docker compose --env-file .env -f compose.production.yaml run --rm --no-deps api python -m aiceo.first_owner
# After the private first-owner command and operator inspection:
docker compose --env-file .env -f compose.production.yaml up --build -d
python -m aiceo.production_ops target-smoke --env .env
```

For manual Compose commands use a clean shell without inherited interpolation values (including `COMPOSE_*`, `AI_CEO_*`, `POSTGRES_PASSWORD`, provider keys and SearXNG secret); `production_ops` now scrubs these overrides for its own subprocesses, not for separately typed commands. Confirm the Docker context and unique project name. Do not copy real values into logs.

`target-smoke` checks Compose's target status, real `pg_isready` / PostgreSQL SQL connectivity and **system CA verified** HTTPS `/api/health` with HSTS. Verify service health, startup logs, authenticated browser flows, user/role isolation, owner token lifecycle and worker admissions manually or with the live runner. Run independent hostile-network and real third-party provider tests before authorizing any release. **Do not** run `docker compose down -v`: that would erase database, artifact, cache and TLS volumes. Backups and recovery are required before routine updates. Never run this production Compose simultaneously with another Compose spec under the same project/volume names.

## Cold encrypted backup — PostgreSQL + immutable artifacts

the implements a **quiesced cold backup** (not a no-downtime hot backup). Stop the application and all writers and validate no in-flight jobs need operator reconciliation. Keep `db` running. The CLI fails if any of `api`, `worker` or `init` is running, and never stops these services on the operator's behalf:

```console
docker compose --env-file .env -f compose.production.yaml stop api worker
python -m aiceo.production_ops backup --env .env --passphrase-file /private/backup.passphrase --archive /secure/ai-ceo-2026-11-29.aiceobak
python -m aiceo.production_ops verify-backup --passphrase-file /private/backup.passphrase --archive /secure/ai-ceo-2026-11-29.aiceobak
```

`backup` uses `pg_dump --format=custom` and exports the `objects/` content-addressed artifact tree via a network-isolated, read-only helper container. It streams both into a ZIP and encrypts the **entire ZIP** on-the-fly with AES-256-GCM and a fresh random salt/nonce, deriving the key with scrypt (`N=32768,r=8,p=1`). No plaintext backup copy is staged during creation; the output is created exclusively with 0600 permissions. Manifest SHA-256 digests validate database and archive bytes. `verify-backup` decrypts into temporary private local storage, authenticates the AES-GCM tag, validates member names and hashes and independently checks every artifact object name against its SHA-256 bytes. Do not ship passphrase files alongside encrypted archives. Large verified backups may temporarily occupy disk on the restoring/verifying host: protect that filesystem with full-disk encryption.

The application stores blobs immutably, but a quiesced backup still cannot prove external providers completed or rejected in-flight actions. It must be accompanied by independently verified provider reconciliation where needed. Schedule regular backups and off-host replication with an operator-owned scheduler; no scheduler is silently enabled, and there is no evidence of achieved RPO/RTO from this source-only run.

## Restore to a new EMPTY target (NEVER overwrite)

Provision an **independent new deployment** with an empty PostgreSQL database and empty artifact volume and *do not run the app/init*. Start only the `db` container; the target's `.env` must have consistent new secrets and verified image pins. Build the API image and create (do not start) the API container with `docker compose --env-file .env -f compose.production.yaml create --no-deps api` so the fresh artifact volume receives the image ownership (UID/GID 10001). The helper must be able to write to the empty volume; never change ownership of an existing production store as part of this procedure. the tool verifies empty and writable before database mutation. This ownership behavior still requires a real Docker test. Quiesce any processes. Keep the unencrypted temporary filesystem under operator control.

```console
python -m aiceo.production_ops verify-backup --archive /secure/ai-ceo-2026-11-29.aiceobak --passphrase-file /private/backup.passphrase
python -m aiceo.production_ops restore-new --env .env --archive /secure/ai-ceo-2026-11-29.aiceobak --passphrase-file /private/backup.passphrase --acknowledge-new-empty-target
```

`restore-new` checks archive encryption/integrity **before any modification**, refuses if *either* PostgreSQL has public relations or the artifact volume contains content, performs `pg_restore --single-transaction --exit-on-error --no-owner --no-acl`, then restores the previously verified SHA-256 artifact tree via the network-isolated helper. A database restore that succeeds but an artifact restore that fails leaves the target **NOT SAFE TO START**: discard/re-provision that disposable target and retry, never treat partial restore as ready. The CLI additionally verifies the resulting 203-table canonical schema and rehashes every restored blob inside the target API image. Following a successful restore, independently verify authenticated owner presence, artifact reads, worker receipts, cross-company isolation, and externally measured RPO/RTO before declaring the recovery valid. Restoration uses a temporarily decrypted private file on the operator host; ensure its filesystem is encrypted and zero-access to other principals.

## Observability, response, and rollback

- Inspect `docker compose ... ps` container health, `logs --since ... --tail ...` for relevant service (redact tokens), ingress TLS certificate expiry, PostgreSQL resource/connection/capacity thresholds, API/worker queue age and failure rate, SearXNG/Valkey and browser proxy health, disk/certificate/volume utilization, backup freshness and integrity verification. Enable external alert delivery only with owner-approved secrets and recipients.
- API HTTP health and database connectivity do not prove that the private browser actually prevents exfiltration or that local/hosted models give correct outputs. Exercise negative cases, DNS rebinding, replay, resource exhaustion, and quarantine separately on an isolated target.
- Do not 'rollback' by running old schemas over existing data or applying migrations: this greenfield version has **one** canonical master schema, no migration chains. Failback to a separately verified **new, empty** restore target with a corresponding immutable full backup. Never run `down -v`, never overwrite a production DB, and never restore in-place.
- Security incidents: restrict ingress, stop writers, preserve sensitive logs/receipts under access control, revoke compromised provider tokens and browser keys, document model-side uncertain effects, and assess notification/legal obligations independently.
- Verify the target deployment using its service health checks, security configuration and recovery procedures.

## Source tests versus real-world acceptance

The offline tests under `tests/test_milestone72_production.py` validate source topology, secure config refusal, scrypt/AES-GCM tampering and wrong keys, malformed artifact tar members, exclusive creation, checksum validation, schema parity and destructive restore refusal. These are fixture contracts, **not** a live `pg_dump`, `pg_restore`, caddy ACME negotiation, runtime browser sandbox, real image provenance or full production recovery drill. All real-host gates must be executed independently against a supported deployment under the before public authorization.

References for operator review: PostgreSQL 16 `pg_dump` / `pg_restore` documentation at https://www.postgresql.org/docs/16/app-pgdump.html and https://www.postgresql.org/docs/16/app-pgrestore.html; Caddy automatic HTTPS at https://caddyserver.com/docs/automatic-https. Operators must check current vendor notices and compatible image versions for their target.
