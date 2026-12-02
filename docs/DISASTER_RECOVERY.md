# AI-CEO — Disaster Recovery


the adds an executable, offline **operator-only whole-installation** backup,
integrity-verification and disaster-recovery workflow. It is not a tenant data
export or a customer self-service download. The existing SQL database contains
records for **all companies**, including staff, candidate and customer data; a
company owner must not be handed a raw full-database backup. A complete,
company-scoped, restorable export across the 200-table schema is **not
implemented or claimed**, and remains a the acceptance gap.

## Recovery trust boundary

- New backups use the `aiceo-recovery-v2` format, always **AES-256-GCM encrypted**.
  The randomly generated 32-byte key is **never embedded** in an archive and
  must be stored separately with offline redundancy and tested recovery access.
  A 0600 key file is required on POSIX. The encryption key is not a password:
  the file holds 32 raw random bytes.
- Each stored payload is independently authenticated with an AEAD nonce and
  entry-specific associated data; the pathname, plaintext SHA-256, byte count,
  schema fingerprint and original engine are in a separately authenticated,
  encrypted manifest. Archive entry names do not reveal emails, filenames or
  content hashes. `verify` decrypts and authenticates **every** payload. An
  external archive SHA-256 is returned for off-site inventory; it is **not**
  an independent audit signature or protection from a privileged key holder.
- The full DB and content-addressed artifact store are backed up together.
  SQLite uses its online native snapshot API, not a copy of an open WAL file.
  PostgreSQL uses `pg_dump --format=custom` and validates its dump structure
  with `pg_restore --list`. Snapshots are taken in an **operator-attested
  maintenance window**: all API/worker/desktop/research, background/other
  database writers AND artifact writers must actually be stopped. This tool
  cannot detect every remote writer or atomically snapshot the separate SQL
  database and blob filesystem without that quiescence. It refuses to start
  without `--writers-stopped`.
- Backup creation verifies canonical 200-table SQL parity and SQLite
  `PRAGMA integrity_check`/`foreign_key_check`. It validates on-disk artifact
  SHA-256 against its content-addressed path and cross-checks `stored_artifacts`
  SQL references and sizes. The PostgreSQL source-reference check uses `psql`.
- Restore rejects wrong keys, changed or unauthenticated objects, duplicate
  members, entries not in the signed manifest, unsafe paths, mismatched model
  schema fingerprints and attempts to overwrite any existing target.
  SQLite restoration is staged privately, checked against the canonical
  application schema and atomically moved to a **new directory**.
- PostgreSQL restore requires an operator-provided, already-created **EMPTY**
  database, verifies emptiness with `psql`, then runs `pg_restore` with
  `--single-transaction --exit-on-error --no-owner --no-acl` and verifies the
  restored schema. It refuses to drop or clean an existing database. Artifact
  restoration is staged and verified before the DB restore, under maintenance.
  If verification fails after the database commits, the partly restored target
  must be inspected and replaced by an operator; no automatic destructive
  rollback or retry is attempted.
- Neither key nor backup nor restore commands are exposed via HTTP/tenant
  routes. Do **not** run these procedures on a multi-tenant database at the
  request of a single tenant owner.

### Supported commands (Python 3.11+)

Install the normal application dependencies first: `pip install -r requirements.txt`.
Use private, non-world-writable directories for keys, archives and restoration.
**Never store the key in the artifact store or next to archived backups.**

```sh
# 1. ONE-TIME, from the extracted AI_CEO/ root. Keep an offline duplicate of this key.
python -m aiceo.recovery keygen --key-file /private/keys/aiceo-recovery.key

# 2. Stop all application writers; confirm no other writer is connected.
# For a LOCAL SQLITE installation, while the database file exists:
python -m aiceo.recovery create \
  --database-url sqlite:///./data/ai_ceo.db \
  --artifact-root ./data/artifacts \
  --key-file /private/keys/aiceo-recovery.key \
  --archive /private/backups/2026-11-28.aiceobak \
  --writers-stopped

# 3. Verify every encrypted payload independently of restore:
python -m aiceo.recovery verify \
  --key-file /private/keys/aiceo-recovery.key \
  --archive /private/backups/2026-11-28.aiceobak

# 4. Run a disposable full SQLite recovery rehearsal, including schema and row counts:
python -m aiceo.recovery rehearse \
  --key-file /private/keys/aiceo-recovery.key \
  --archive /private/backups/2026-11-28.aiceobak

# 5. Restore only into a NEW, absent directory; never into active application data:
python -m aiceo.recovery restore \
  --key-file /private/keys/aiceo-recovery.key \
  --archive /private/backups/2026-11-28.aiceobak \
  --into /private/recovery-test-2026-11-28
```

The recovery report contains the restored `database_url` and `artifact_root`.
Set these explicitly in a **new, isolated application configuration** before
restarting services. Inspect ownership and private permissions, login/session
state, audit and financial reconciliation before exposing any network ingress.
The recovery helper does not restore `.env`, external integration accounts,
secret-manager keys, sandbox execution journals, mounted external data, cloud
model outputs, source repository mirrors or any original runtime container.
Back those up through separately secured, reviewed procedures where needed.

### Docker Compose / PostgreSQL procedure (requires live-target qualification)

the adds `postgresql-client` (`pg_dump`, `pg_restore`, `psql`) to the
application image. The Compose artifact volume mounts at `/app/data/artifacts`,
while the application writes blobs inside `/app/data/artifacts/objects` so a
**fresh** volume offers a new, non-existing restore directory. This is a
**greenfield configuration correction**; no installed user volume is migrated.

For *backup*: create an operator-controlled directory writable by the container
UID 10001 and a **read-only** mounted key file readable by that UID. Stop the
application (API, worker and any external writer), **leave DB running**, and
make a one-off backup command using the normal `api` service environment:

```sh
docker compose --env-file .env stop api worker
# An operator must also stop every external writer to database + artifacts.
docker compose --env-file .env run --rm --no-deps \
  -v "$PWD/private-backups:/secure-backups" \
  -v "$PWD/private-keys:/secure-keys:ro" \
  --entrypoint python api -m aiceo.recovery create \
  --artifact-root /app/data/artifacts/objects \
  --key-file /secure-keys/aiceo-recovery.key \
  --archive /secure-backups/backup.aiceobak --writers-stopped
```

`AI_CEO_DATABASE_URL` is sourced from the service environment; **never paste
password-bearing database URLs into command-line arguments or logs**. Transfer
and test the archive and key separately, then store them in separate encrypted
and access-controlled/off-site locations.

For *restore rehearsal*: use a **separate fresh Compose project / volume set**
with the **exact same source release and canonical SQL**. Create a fresh private
`.env`, then start **only** the empty PostgreSQL database:

```sh
# In a fresh, isolated deployment directory with new named Docker volumes:
docker compose --env-file .env up -d db
# Do NOT run init, api or worker yet; init would create a nonempty schema.
docker compose --env-file .env run --rm --no-deps \
  -v "$PWD/private-backups:/secure-backups:ro" \
  -v "$PWD/private-keys:/secure-keys:ro" \
  --entrypoint python api -m aiceo.recovery restore \
  --archive /secure-backups/backup.aiceobak \
  --key-file /secure-keys/aiceo-recovery.key \
  --artifact-into /app/data/artifacts/objects \
  --use-configured-empty-db --writers-stopped
```

**Do not run this against the source installation or an existing volume.** The
restore refuses any existing user relations in the target database. After
successful verification, start the normal services with automatic first-owner
signup **disabled**; validate the recovered owner accounts, selected-company
isolation, project and artifact access, outstanding workflow states, billing
holds and original audit receipts. Do not replay uncertain model/tool/external
side effects as if the backup proved they never ran. Verify remote system state
first. The `rehearse` shortcut currently exercises SQLite only; the PostgreSQL
rehearsal is the explicit separate-target restore procedure above and has **not
been executed in the current build environment**.

### Conservative retention

```sh
# Dry run by default; corrupt archives are held for manual investigation.
python -m aiceo.recovery prune --directory /private/backups \
  --key-file /private/keys/aiceo-recovery.key --keep 7 --min-age-days 30

# After independent review of the proposed filename list:
python -m aiceo.recovery prune --directory /private/backups \
  --key-file /private/keys/aiceo-recovery.key --keep 7 --min-age-days 30 --apply
```

The command fully verifies each eligible archive before making deletion
suggestions; it never deletes invalid/unreadable backups automatically and
never prunes below two verified archives. It uses filesystem modification
age, **not an anti-rollback secure time source**. This only handles a private
local directory; off-site retention and legal/privacy deletion requirements
must be set and tested separately. The implementation has a safety limit of
100,000 objects / 10 GiB plaintext per archive and 2,000 files per retention
run. Do not exceed limits without a reviewed source change and test.

## Recovery objectives — policy, not a performance guarantee

Set and record for each deployment: maximum tolerated data loss (RPO), target
restoration time (RTO), backup cadence, off-site storage location, named
operators, escalation contacts, key custody/rotation, retention, privacy
requirements, and who may authorize recovery. As a *sample policy only*, an
operator might target **RPO ≤24 h** with daily verified backups and
**RTO ≤4 h** by rehearsing an isolated restoration. **Neither objective has
been measured or achieved by this release.** Real values depend on database
size, network/bandwidth, key availability, provider side effects and staff.

### Mandatory rehearsal evidence

1. Record the last completed backup's archive SHA-256 and key custody receipt;
   verify against a copy on independent storage.
2. Restore to a new **isolated** host/project/database and artifact volume;
   time from approved recovery start to validated owner login (wall clock).
3. Confirm schema/table/index parity, reference objects, artifacts, owner and
   tenant isolation, sample private records, audit continuity and exact source
   release. Verify finance and agent authorizations do not silently repeat.
4. Confirm a deliberately corrupted archive and a wrong key fail **before**
   opening traffic; verify production backups do not reveal data to other
   company owners. Include storage-full, killed restore, old-key and replay
   probes on an expendable environment.
5. Record measured RPO/RTO, key recovery, retained external receipts and
   observed failures in operator-controlled evidence. Destroy rehearsal copies
   securely under an appropriate deletion and data-retention policy.

## What the actual local tests do and do not prove

- `tests/test_milestone62_disaster_recovery.py` exercises SQLite full-schema
  snapshots, encrypted object/manifest verification, data/artifact round trips,
  key permissions, integrity failure, tampered authenticated manifest paths,
  missing source artifact references, no-overwrite restore, and bounded
  retention. `tests/milestone62_cli_smoke.py` runs actual `keygen/create/verify/
  rehearse/restore` as independent Python subprocesses on a disposable DB.
  `tests/milestone62_http_recovery_smoke.py` also launches an actual local API before
  and after recovery, checks recovered owner login, project and artifact,
  and invokes no external provider.
- `tests/test_milestone62_pg_contract.py` tests PostgreSQL **argument structure
  with mocked tools only**. PostgreSQL client binaries, Docker Engine, a live
  PostgreSQL server and actual `pg_dump/pg_restore` rehearsal were not
  available in this test environment.
- Prior `aiceo.backup` unencrypted `aiceo-sqlite-backup-v1` remains in source
  strictly for historical the test/API compatibility; do **not** use it to
  hold real customer data. It is not accepted by the new encrypted recovery CLI.
- No complete RPO/RTO measurements, full production privacy/key management
  review, cross-region/off-site storage, external secret backup, multi-host
  database/cross-volume atomic snapshot, actual cloud storage credentials,
  enterprise retention compliance, tenant-scoped restorable exports or
  production incident exercise have been verified. This is **not a production
  release authorization**.

**Next ** Competitive Benchmarking. Preserve all earlier release
blockers and the greenfield, single canonical fresh-install database rule.
