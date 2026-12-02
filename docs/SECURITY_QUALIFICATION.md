# Security Qualification

Built cumulatively on . No new database entities: the single canonical **198-table fresh-install PostgreSQL SQL** remains the source of truth; no migration chains.

## Threat model and trust boundaries

The owner-only Security Qualification view enumerates ten risk classes with their **partial / unverified** status, actual local evidence and remaining work. The modeled surfaces are (T01) company/tenant authorization, (T02) sessions, CSRF, trusted hosts and browsers, (T03) agent prompt injection/tool outputs, (T04) SSRF/metadata egress, (T05) experimental runner/container escape, (T06) secrets and third-party dependency compromise, (T07) internal audit tampering, (T08) personal data and retention, (T09) concurrency/replay across database workers, and (T10) browser content/XSS. These are an inventory of risks, not independent closure of the risks. The signed-looking SHA-256 evidence is *not* signed with a trusted external key and cannot defeat a fully privileged repository/database administrator.

## Implemented code and control points

- `aiceo/security_qualification.py` performs deterministic read-only **offline** source scanning with explicitly fixed source roots and a bounded full-distributable readable-text mode. Symlinks, oversized sources and nontext/unsafe source paths fail closed; source entries receive content SHA-256 digests. The supported patterns are examples of AWS, GitHub, Stripe, OpenAI and Google API key formats, private-key PEM markers, and credential-bearing HTTP(S) URLs. No match value is output; reports include only rule, severity, relative path, line and a one-way fingerprint. A **clean supported-signature result does not mean no secrets exist**. The report inventories source file hashes and exact declared Python direct dependencies, using a minimal CycloneDX 1.5-shaped record. The inventory is **not a complete CycloneDX software-bill-of-materials**, does not resolve transitive dependencies, and has advisory status `NOT_RUN`; a real lockfile/vulnerability scanner is still required.
- The full-package scan includes historical evidence and documentation as well as shipped source. One explicitly recognized literal the historical `user:password` example URL in an **archived synthetic the negative test snapshot** is retained and reported as `informational`, not hidden or counted as a live credential. Its exact old fixture is retained for historical payload integrity. An equivalent current live test fixture was rewritten to avoid literal credential-like strings without changing its negative-test behavior. Other supported credential patterns remain blocking. Media and binaries are outside text-pattern scanning.
- Production opt-in `AI_CEO_DEPLOYMENT_MODE=production` must pass `Settings.validate_deployment()` at app creation: `AI_CEO_COOKIE_SECURE=1`, an explicit strictly enumerated `AI_CEO_TRUSTED_HOSTS` (no wildcard/port), and a 32+ character bootstrap token **when first-owner signup is enabled**. Unknown mode is rejected. Production enables trusted-host middleware and HSTS response headers. Operators must configure a verified HTTPS ingress; neither the local tests nor HSTS independently provide HTTPS. Default development mode is **not appropriate for publicly exposed services**.
- `GET /api/companies/{workspace_id}/security-qualification` is a fixed read-only report accessible to authenticated current company owners, subject to selected-company and workspace-revision headers. No caller path argument, remote scanner execution, arbitrary repository upload, posting, release attestation or external network access is exposed. Errors in scanning fail as service unavailable rather than a clean finding.
- The company interface adds a Security Qualification page with read-only findings, hashes, direct dependencies, threats, and outstanding blockers. It has safe escaping, clears company-specific state on selection changes, and exports explicitly **unqualified** local evidence. It does not expose secrets.
- A CI job and `run_tests.sh` perform a blocking first-party signature scan and the tests. `compare_reports` supports **signature-only** before/after retest counts. It cannot itself establish that an exploitable vulnerability is remediated.

## Reproduction

Run in the application root with the documented test dependencies installed:

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone58_security_qualification.py
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone33_isolation.py
node tests/milestone58_ui_checks.mjs
python -m aiceo.security_qualification --strict-secrets
python -m aiceo.security_qualification --full-package --strict-secrets --output evidence/milestone58/security_report.json
python -m aiceo.master_sql
node --check static/app.js
bash -n run_tests.sh
```

The full-package scanner has no source code execution, no credential exfiltration, no remote fetch, no advisory lookups, and does not issue arbitrary operations. Its reports include `production_qualified: false`. The master SQL is freshly generated from current models, never a migration.

## Actual validation scope

See `evidence/milestone58_verification.json`, `evidence/milestone58/backend_*.log`, `evidence/milestone58/milestone*_ui_checks.log` and `evidence/milestone58/security_report.json`. Local authenticated negative tests include owner-vs-viewer and cross-company access, CSRF/selection enforcement, route mutation denial, production startup rejection, trusted hosts/HSTS, scanner redaction, symlink/oversize controls, sandbox path/spec rejection, invalid report detection, and actual local the company-isolation regressions. Current inherited 57 backend and 58 simulated interface suites are tested individually; this is **not all Milestones 0-47 backend coverage**. Simulated UI assertions are not real browser security testing.

**No live target penetration test, authorized hostile runner escape attempt, production PostgreSQL concurrency isolation exercise, live multi-vendor API security exercise, authenticated browser testing, TLS ingress review or complete dependency advisory assessment has been performed.** Existing source-dependent security controls may have vulnerabilities outside the tested paths. There are no claims that all release-critical vulnerabilities have been located or closed.

## Security testing procedures

1. Perform independently reviewed authenticated target-environment API/authorization tests for multiple companies, active policy revocation and concurrent transitions against actual PostgreSQL workers and multiple hosts.
2. Test the experimental rootless Docker runner with malicious code, filesystem/network/cgroup attempts, cancellation and recovery on disposable isolated infrastructure; do not activate for untrusted real work before this passes.
3. Generate an independently validated complete resolved dependency lock/SBOM and scan for current CVEs, licenses, and supply-chain integrity using an up-to-date advisory feed.
4. Exercise live reverse proxy/TLS, host-header and request-smuggling protections, secret rotation, egress and DNS-rebinding/SSRF controls under controlled conditions.
5. Validate authentication, CSP, previews, headers, accessibility and stored/reflected injection in real Chrome, Safari and Firefox.
6. Review all personal data, automated decisions, retention, privacy, backups, audit/host compromise and erasure in a production-representative environment.
7. Complete the full historical backend regression, inspect and remediate any findings, and capture independent fix/retest evidence for all release-critical issues before claiming security qualification.


