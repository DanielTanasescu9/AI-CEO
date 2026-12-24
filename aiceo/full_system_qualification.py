"""Milestone 64 fixed, fail-closed local release-qualification runner.

This is an operator-side executable, NOT an external penetration test or a
production release certificate. All commands are first-party fixed checks.
No external evidence payload or command supplied by an operator can set the
release state to approved. External release gates require a separate process.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'milestone64-qualification-v1'
MAX_REPORT_BYTES = 8_000_000


@dataclass(frozen=True)
class Check:
    id: str
    purpose: str
    command: tuple[str, ...]
    timeout_s: int
    level: str = 'local_focused'
    requires: tuple[str, ...] = ()


def _python(*args: str) -> tuple[str, ...]:
    return (sys.executable, *args)


# Commands have no user-supplied code, paths, shell expansion or vendor calls.
CORE: tuple[Check, ...] = (
    Check('schema-source-parity', 'Canonical fresh-install SQL matches ORM metadata',
          _python('-c', 'from aiceo.master_sql import ensure_matching; ensure_matching(); print("schema parity PASS")'), 60),
    Check('source-secret-signatures', 'Offline first-party source signature scan (not a CVE audit)',
          _python('-m', 'aiceo.security_qualification', '--strict-secrets'), 75),
    Check('python-parse', 'Compile active Python modules',
          _python('-m', 'compileall', '-q', 'aiceo'), 60),
    Check('js-syntax', 'Parse command-center JavaScript', ('node', '--check', 'static/app.js'), 40,
          requires=('node',)),
    Check('company-isolation', 'Two-company owner/object/worker/finance boundaries (SQLite)',
          _python('-m', 'pytest', '-q', 'tests/test_milestone33_isolation.py'), 140),
    Check('governance', 'One-use exact-effect approvals and membership/finance gates (SQLite)',
          _python('-m', 'pytest', '-q', 'tests/test_milestone56_governance.py'), 150),
    Check('independent-verification', 'Run evidence/criteria/reviewer separation (SQLite)',
          _python('-m', 'pytest', '-q', 'tests/test_milestone57_independent_verification.py'), 140),
    Check('security-negative', 'Production startup, tenant, CSRF and negative security tests',
          _python('-m', 'pytest', '-q', 'tests/test_milestone58_security_qualification.py'), 140),
    Check('qualification-self-tests', 'The release gate itself rejects misleading/tampered evidence',
          _python('-m', 'pytest', '-q', 'tests/test_milestone64_qualification.py'), 80),
)

SYSTEM: tuple[Check, ...] = (
    Check('installer-worker-http', 'Real independent API+worker processes and synthetic model response',
          _python('tests/milestone60_http_smoke.py'), 130, 'localhost_synthetic'),
    Check('local-first-http', 'Offline-routing policy with local HTTP model fixture and real worker',
          _python('tests/milestone61_http_smoke.py'), 120, 'localhost_synthetic'),
    Check('recovery-http', 'Encrypted backup/recovery with different API processes and SQLite',
          _python('tests/milestone62_http_recovery_smoke.py'), 140, 'localhost_synthetic'),
    Check('recovery-integrity-a', 'Recovery encryption, corruption, and restore contract tests',
          _python('-m', 'pytest', '-q', 'tests/test_milestone62_disaster_recovery.py',
                  '-k', 'not retention and not postgres_cli and not pg_restore and not symlink_folders'), 140),
    Check('recovery-integrity-b', 'Recovery retention, symlink, and PostgreSQL boundary contracts',
          _python('-m', 'pytest', '-q', 'tests/test_milestone62_disaster_recovery.py',
                  '-k', 'retention or postgres_cli or pg_restore or symlink_folders'), 140),
    Check('postgres-recovery-contract', 'Mocked PostgreSQL command boundary, not a live PostgreSQL test',
          _python('-m', 'pytest', '-q', 'tests/test_milestone62_pg_contract.py'), 70),
    Check('benchmark-integrity', 'Frozen benchmark spec and recorded-evidence integrity',
          _python('-m', 'pytest', '-q', 'tests/test_milestone63_benchmarking.py'), 140),
    Check('benchmark-http', 'Real localhost HTTP benchmark fixture and no competitor framework',
          _python('tests/milestone63_local_http_smoke.py'), 100, 'localhost_synthetic'),
    Check('two-company-api-worker', 'Real separate API and worker with two-company cross-scope denial',
          _python('tests/milestone64_http_multi_company.py'), 130, 'localhost_synthetic'),
    Check('browser-dom', 'Real Chromium DOM and escaping against offline synthetic state',
          _python('tests/milestone64_browser_offline.py'), 80, 'browser_offline_synthetic',
          requires=('chromium', 'playwright')),
    Check('frontend-simulations', 'Fixed JS-scoped behavior of newer company modules',
          ('node', 'tests/milestone63_ui_checks.mjs'), 70,
          requires=('node',)),
)

# A successful localhost smoke/test fixture is NOT evidence for any of these.
RELEASE_GATES: tuple[tuple[str, str, str], ...] = (
    ('postgres-multi-host', 'Live PostgreSQL and multi-worker atomicity, tenant and isolation tests', 'deployment'),
    ('four-route-model-gateway', 'Managed API, hosted open model, true local model and dedicated GPU: real credentials or loaded-model execution and budget settlement', 'external_execution'),
    ('actual-autonomous-ceo', 'Representative owner-authorized multi-step objectives, source-backed outcomes and independent assessment', 'real_workload'),
    ('browser-end-to-end', 'Authenticated real-browser UI/API on a permitted target, including mobile, accessibility and stored-injection tests', 'browser_target'),
    ('hostile-sandbox', 'Rootless container sandbox escape/network/resource testing against isolated disposable host', 'container_target'),
    ('recovery-postgresql', 'Actual encrypted PostgreSQL+artifact restore, consistency and independently measured RPO/RTO', 'deployment'),
    ('external-integrations', 'Sandboxed real providers and consent/permission/uncertain-state reconciliation for enabled external effects', 'external_execution'),
    ('security-independent', 'Independent penetration/privacy/authorization review with all release-critical defects retested', 'independent_review'),
    ('dependency-advisory', 'Resolved lock/SBOM, fresh CVE advisories, licenses, and supply-chain integrity', 'independent_review'),
    ('platform-install', 'Actual supported Windows/macOS/Linux and Compose startup, TLS and credential lifecycle', 'target_platforms'),
    ('real-competitor-comparison', 'Independent matched real agent frameworks, representative workloads and reproducible cost/quality measurements', 'external_execution'),
    ('legal-privacy-license', 'Publisher-owned rights, privacy retention/hiring constraints, notices and third-party license clearance', 'independent_review'),
)


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def stable_hash(value: object) -> str:
    return sha_bytes(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                ensure_ascii=True, allow_nan=False).encode('ascii'))


def source_fingerprint(root: Path = ROOT) -> str:
    """SHA commitment to current first-party code; not an external attestation."""
    from aiceo.security_qualification import source_paths
    entries = []
    for path in source_paths(root):
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unsafe source path for qualification evidence')
        entries.append([path.relative_to(root).as_posix(), sha_bytes(path.read_bytes())])
    return stable_hash(entries)


def availability() -> dict[str, bool]:
    return {
        'node': shutil.which('node') is not None,
        'chromium': bool(shutil.which('chromium') or shutil.which('chromium-browser')),
        'playwright': importlib.util.find_spec('playwright') is not None,
        'docker': shutil.which('docker') is not None,
        'postgres_cli': bool(shutil.which('pg_dump') and shutil.which('pg_restore')),
        'postgres_driver': importlib.util.find_spec('psycopg') is not None,
    }


def isolated_env() -> dict[str, str]:
    """Never accidentally target a real installation or inherit vendor secrets."""
    blocked = ('DATABASE_URL', 'PGHOST', 'PGPORT', 'PGPASSWORD', 'PGUSER',
               'OPENAI_API_KEY', 'GROQ_API_KEY', 'OPENROUTER_API_KEY',
               'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'XAI_API_KEY',
               'STRIPE_SECRET_KEY', 'RESEND_API_KEY')
    env = {k: v for k, v in os.environ.items()
           if not k.startswith('AI_CEO_') and k not in blocked}
    env['AI_CEO_DEPLOYMENT_MODE'] = 'development'
    env['PYTHONPATH'] = os.pathsep.join((str(ROOT), str(ROOT / 'tests'),
                                         str(ROOT / 'foundation_contracts')))
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    return env


def execute(check: Check, capabilities: dict[str, bool], root: Path = ROOT) -> dict:
    if not (1 <= check.timeout_s <= 300):
        raise ValueError('Check has an invalid bounded timeout')
    if not check.command or any(not isinstance(item, str) or not item for item in check.command):
        raise ValueError('Invalid fixed command contract')
    if any(not capabilities.get(key, False) for key in check.requires):
        return {'id': check.id, 'purpose': check.purpose, 'level': check.level,
                'status': 'BLOCKED', 'reason': 'Missing local runtime: '+', '.join(
                    name for name in check.requires if not capabilities.get(name, False)),
                'exit_code': None, 'duration_ms': 0, 'output_sha256': None}
    start = time.monotonic()
    try:
        finished = subprocess.run(check.command, cwd=root, env=isolated_env(),
                                  capture_output=True, timeout=check.timeout_s,
                                  shell=False, check=False)
        status = 'PASS' if finished.returncode == 0 else 'FAIL'
        output = finished.stdout + b'\n' + finished.stderr
        return {'id': check.id, 'purpose': check.purpose, 'level': check.level,
                'status': status, 'reason': None if status == 'PASS' else 'Nonzero subprocess exit',
                'exit_code': finished.returncode,
                'duration_ms': round((time.monotonic()-start)*1000),
                'output_sha256': sha_bytes(output),
                'output_bytes': len(output)}
    except subprocess.TimeoutExpired as e:
        output = (e.stdout or b'') + b'\n' + (e.stderr or b'')
        return {'id': check.id, 'purpose': check.purpose, 'level': check.level,
                'status': 'TIMED_OUT', 'reason': 'Subprocess did not finish in time',
                'exit_code': None, 'duration_ms': round((time.monotonic()-start)*1000),
                'output_sha256': sha_bytes(output), 'output_bytes': len(output)}
    except OSError as e:
        return {'id': check.id, 'purpose': check.purpose, 'level': check.level,
                'status': 'BLOCKED', 'reason': 'Local command unavailable: '+type(e).__name__,
                'exit_code': None, 'duration_ms': round((time.monotonic()-start)*1000),
                'output_sha256': None}


def historical_checks(root: Path = ROOT) -> tuple[Check, ...]:
    paths = sorted((root / 'tests').glob('test*.py'))
    result = []
    for path in paths:
        if path.is_symlink() or not path.is_file() or path.parent != root / 'tests':
            raise ValueError('Unsafe historical suite path')
        # Every historical suite runs in a separate process, preventing a
        # combined pytest collection/teardown hang from hiding other results.
        result.append(Check('historical/'+path.stem, 'Historical Python module regression',
                            _python('-m', 'pytest', '-q', 'tests/' + path.name), 180,
                            'historical_local'))
    return tuple(result)


def assemble(checks: Sequence[dict], profile: str, caps: dict[str, bool]) -> dict:
    seen: set[str] = set()
    for check in checks:
        if check['id'] in seen:
            raise ValueError('Duplicate gate id')
        seen.add(check['id'])
    required = [{'id': key, 'purpose': purpose, 'scope': scope, 'status': 'NOT_VERIFIED',
                 'reason': 'A local fixture or self-reported pass cannot substitute for independent target evidence'}
                for key, purpose, scope in RELEASE_GATES]
    failed = [item['id'] for item in checks if item['status'] != 'PASS']
    report = {
        'schema': VERSION,
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'profile': profile,
        'environment': {'os_family': platform.system(), 'capabilities': caps},
        'scope': 'local checks only; synthetic inputs and SQLite unless explicitly labelled otherwise',
        'source_code_sha256': source_fingerprint(),
        'local_checks': list(checks),
        'local_counts': {status: sum(x['status'] == status for x in checks)
                         for status in ('PASS', 'FAIL', 'TIMED_OUT', 'BLOCKED')},
        'local_qualification': 'PASS' if not failed and checks else 'INCOMPLETE',
        'local_failed_or_blocked': failed,
        'release_gates': required,
        'feature_holds': {
            'untrusted_sandbox': 'HOLD until real hostile-host qualification',
            'unsupervised_external_effects': 'HOLD; only individually authorized routes, no broad autonomous permission',
            'automatic_consequential_hiring': 'PROHIBITED by existing design',
            'public_stable_v1': 'HOLD until all release gates are independently verified',
        },
        'release_decision': 'BLOCKED',
        'production_qualified': False,
        'publish_authorized': False,
        'independent_attestation': False,
        'integrity_notice': 'SHA-256 detects accidental/local modification, not a trusted external signature',
    }
    return sign_report(report)


def sign_report(report: dict) -> dict:
    payload = {key: value for key, value in report.items() if key != 'report_sha256'}
    return {**payload, 'report_sha256': stable_hash(payload)}


def verify_report(report: dict) -> bool:
    if not isinstance(report, dict) or report.get('schema') != VERSION:
        return False
    digest = report.get('report_sha256')
    if not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest):
        return False
    if stable_hash({k: v for k, v in report.items() if k != 'report_sha256'}) != digest:
        return False
    if not re.fullmatch('[a-f0-9]{64}', str(report.get('source_code_sha256', ''))):
        return False
    checks = report.get('local_checks')
    if not isinstance(checks, list) or not all(isinstance(item, dict) and
        isinstance(item.get('id'), str) and item.get('status') in
        ('PASS', 'FAIL', 'TIMED_OUT', 'BLOCKED') for item in checks):
        return False
    if len({item['id'] for item in checks}) != len(checks):
        return False
    if report.get('local_counts') != {status: sum(x['status'] == status for x in checks)
                                       for status in ('PASS', 'FAIL', 'TIMED_OUT', 'BLOCKED')}:
        return False
    if report.get('local_qualification') != ('PASS' if checks and
                                            all(x['status'] == 'PASS' for x in checks) else 'INCOMPLETE'):
        return False
    if report.get('local_failed_or_blocked') != [x['id'] for x in checks if x['status'] != 'PASS']:
        return False
    if report.get('release_decision') != 'BLOCKED' or report.get('production_qualified') is not False:
        return False
    if report.get('publish_authorized') is not False or report.get('independent_attestation') is not False:
        return False
    gates = report.get('release_gates')
    if not isinstance(gates, list) or [g.get('id') for g in gates] != [g[0] for g in RELEASE_GATES]:
        return False
    if any(g.get('status') != 'NOT_VERIFIED' for g in gates):
        return False
    return True


def write_report(report: dict, path: Path) -> None:
    if not verify_report(report):
        raise ValueError('Refusing to save invalid or release-authorizing evidence')
    if path.is_symlink():
        raise ValueError('Refuse to replace a symlink report path')
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('utf-8')
    if len(payload) > MAX_REPORT_BYTES:
        raise ValueError('Report too large')
    temp = path.with_suffix(path.suffix + '.tmp')
    if temp.exists() or temp.is_symlink():
        raise ValueError('Temporary evidence output already exists')
    with temp.open('xb') as fd:
        fd.write(payload)
    os.replace(temp, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Milestone 64 fixed local qualification matrix (never production authorization)')
    parser.add_argument('--profile', choices=('core', 'system', 'historical'), default='core')
    parser.add_argument('--output', type=Path, help='Machine-readable evidence output JSON')
    parser.add_argument('--verify-report', type=Path, help='Verify stored SHA-256 integrity and release hold')
    parser.add_argument('--strict-local', action='store_true', help='Return failure for any local gate without a PASS')
    parser.add_argument('--require-release', action='store_true', help='Always fail until independent target release qualification')
    parser.add_argument('--check-current-source', action='store_true', help='When verifying evidence, reject a different source tree')
    args = parser.parse_args(argv)
    if args.check_current_source and not args.verify_report:
        parser.error('--check-current-source requires --verify-report')
    if args.verify_report:
        path = args.verify_report
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_REPORT_BYTES:
            print('Invalid report path', file=sys.stderr)
            return 2
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
            valid = verify_report(record)
            if valid and args.check_current_source:
                valid = record['source_code_sha256'] == source_fingerprint()
        except (ValueError, OSError, UnicodeError, TypeError):
            valid = False
        print('Local evidence digest verified; release remains BLOCKED' if valid else 'Report invalid', flush=True)
        # A verified *local* hash cannot satisfy a --require-release check.
        return 2 if args.require_release or not valid else 0
    checks = CORE if args.profile == 'core' else CORE + SYSTEM if args.profile == 'system' else historical_checks()
    caps = availability()
    results = []
    for i, check in enumerate(checks, 1):
        print(f'[{i}/{len(checks)}] {check.id} ...', flush=True)
        result = execute(check, caps)
        results.append(result)
        print(f"  {result['status']} ({result['duration_ms']} ms)", flush=True)
    report = assemble(results, args.profile, caps)
    if args.output:
        write_report(report, args.output)
    print(json.dumps({'profile': args.profile, 'local_counts': report['local_counts'],
                      'local_qualification': report['local_qualification'],
                      'release_decision': report['release_decision'],
                      'unverified_release_gates': len(report['release_gates']),
                      'evidence_digest': report['report_sha256']}, sort_keys=True), flush=True)
    if args.require_release:
        return 2
    if args.strict_local and report['local_qualification'] != 'PASS':
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
