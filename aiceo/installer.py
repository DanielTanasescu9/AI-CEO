"""Milestone 60: portable, non-destructive first-install tools.

All setup commands run locally. Config is parsed as literal key=value lines; this
module never evaluates shell expressions, downloads dependencies or contacts paid
AI providers. Synthetic task smoke is isolated from the installed database.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
from typing import Iterator

from .config import Settings
from .master_sql import ensure_matching

KEY = re.compile(r"^[A-Z][A-Z0-9_]*$")
PLACEHOLDERS = ('replace', 'changeme', 'example', 'your-secret', 'password-here', 'test-secret')
DEFAULT_ENV = Path('.env')


class SetupError(ValueError):
    """Actionable, non-secret setup error."""


def parse_env(path: Path) -> dict[str, str]:
    """Read a simple portable dotenv subset without shell expansion or execution."""
    try:
        raw = path.read_text(encoding='utf-8-sig')
    except FileNotFoundError as e:
        raise SetupError('Configuration file does not exist; run setup or configure first') from e
    if len(raw) > 65536:
        raise SetupError('Configuration file exceeds the 64 KiB limit')
    result: dict[str, str] = {}
    for number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if '=' not in line:
            raise SetupError(f'Invalid config syntax at line {number}: expected KEY=value')
        key, value = line.split('=', 1)
        key = key.strip()
        if not KEY.fullmatch(key) or key in result:
            raise SetupError(f'Duplicate or invalid config key at line {number}')
        if '\x00' in value or '\r' in value or '\n' in value:
            raise SetupError(f'Control character in config line {number}')
        # Do not silently reinterpret shell quoting/substitutions, which causes
        # cross-platform differences and can hide unsafe interpolated credentials.
        value = value.strip()
        if value.startswith(('"', "'")) or '$(' in value or '`' in value:
            raise SetupError(f'Unsupported quoting or shell expression at line {number}')
        result[key] = value
    return result


def _generated_config(mode: str) -> str:
    if mode not in ('local', 'docker'):
        raise SetupError('Mode must be local or docker')
    token = secrets.token_urlsafe(48)
    password = secrets.token_urlsafe(40)
    values = {
        'AI_CEO_DEPLOYMENT_MODE': 'development',
        'AI_CEO_ALLOW_SIGNUP': '1',
        'AI_CEO_BOOTSTRAP_TOKEN': token,
        'AI_CEO_COOKIE_SECURE': '0',
        'AI_CEO_TRUSTED_HOSTS': '',
        'AI_CEO_DATABASE_URL': 'sqlite:///./data/ai_ceo.db' if mode == 'local' else '',
        'AI_CEO_ARTIFACT_ROOT': './data/artifacts',
        'AI_CEO_SECURITY_SCAN_MAX_INFLIGHT': '2',
        'AI_CEO_ALLOWED_PROVIDER_HOSTS': 'api.openai.com,api.groq.com,openrouter.ai',
        'AI_CEO_LOCAL_MODEL_BASE_URL': 'http://127.0.0.1:8080/v1' if mode == 'local' else 'http://host.docker.internal:8080/v1',
        'AI_CEO_TRUSTED_LOCAL_MODEL_HOSTS': '' if mode == 'local' else 'host.docker.internal',
        'AI_CEO_MCP_ALLOWED_HOSTS': '',
        'AI_CEO_RESEARCH_ALLOWED_HOSTS': '',
        'AI_CEO_SANDBOX_EXPERIMENTAL': '0',
        'AI_CEO_STUDIO_EXPERIMENTAL': '0',
        'AI_CEO_RESEARCH_BROWSER_EXPERIMENTAL': '0',
        'AI_CEO_DESKTOP_EXPERIMENTAL': '0',
        'POSTGRES_PASSWORD': password,
    }
    if mode == 'docker':
        # Generate the SearXNG cryptographic secret alongside first-owner and DB
        # secrets. Local installations do not expose a private Docker service.
        values.update({
            'SEARXNG_SECRET': secrets.token_urlsafe(48),
            'AI_CEO_BROWSER_SHARED_SECRET': secrets.token_urlsafe(48),
            'AI_CEO_BROWSER_SUBNET': '172.30.69.0/28',
            'AI_CEO_BROWSER_IP': '172.30.69.10',
            'AI_CEO_BROWSER_API_IP': '172.30.69.11',
            'AI_CEO_BROWSER_HOURLY_LIMIT': '8',
            'AI_CEO_BROWSER_DAILY_LIMIT': '40',
            'AI_CEO_BROWSER_TIMEOUT_SECONDS': '26',
            'AI_CEO_SEARXNG_SUBNET': '172.30.68.0/27',
            'AI_CEO_SEARXNG_IP': '172.30.68.10',
            'AI_CEO_SEARXNG_API_IP': '172.30.68.11',
            'AI_CEO_SEARXNG_HOURLY_LIMIT': '30',
            'AI_CEO_SEARXNG_DAILY_LIMIT': '200',
            'AI_CEO_SEARXNG_TIMEOUT_SECONDS': '5',
        })
    return '# AI-CEO private, generated first-install configuration. Never commit or share.\n' + '\n'.join(
        f'{key}={value}' for key, value in values.items()) + '\n'


def create_config(path: Path, mode: str) -> None:
    """Exclusively create private configuration; never overwrite existing secrets."""
    path = path.expanduser().absolute()
    if path.is_symlink():
        raise SetupError('Refusing to write configuration through a symlink')
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, 'O_NOFOLLOW'):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError as e:
        raise SetupError('Configuration already exists; refusing to overwrite credentials') from e
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            stream.write(_generated_config(mode))
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == 'posix':
            os.chmod(path, 0o600)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    return any(s in normalized for s in PLACEHOLDERS)


def _file_mode_safe(path: Path) -> bool:
    return os.name != 'posix' or (stat.S_IMODE(path.stat().st_mode) & 0o077) == 0


@contextmanager
def config_environment(values: dict[str, str]) -> Iterator[None]:
    """Apply literal config to this process without persisting or printing values."""
    old = {key: os.environ.get(key) for key in values}
    try:
        os.environ.update(values)
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def diagnostics(path: Path, mode: str, *, check_db: bool = False, require_tools: bool = False) -> dict:
    """Perform fail-closed, secret-redacted environment and fresh-schema checks."""
    if mode not in ('local', 'docker'):
        raise SetupError('Mode must be local or docker')
    values = parse_env(path)
    errors: list[str] = []
    warnings: list[str] = []
    if sys.version_info < (3, 11):
        errors.append('Python 3.11 or newer is required')
    if not _file_mode_safe(path):
        errors.append('Private configuration permissions are too broad (use chmod 600)')
    token = values.get('AI_CEO_BOOTSTRAP_TOKEN', '')
    if len(token) < 32 or _placeholder(token):
        errors.append('Set a random 32+ character AI_CEO_BOOTSTRAP_TOKEN')
    if values.get('AI_CEO_ALLOW_SIGNUP') not in ('0', '1'):
        errors.append('AI_CEO_ALLOW_SIGNUP must be 0 or 1')
    if values.get('AI_CEO_COOKIE_SECURE', '0') not in ('0', '1'):
        errors.append('AI_CEO_COOKIE_SECURE must be 0 or 1')
    if values.get('AI_CEO_DEPLOYMENT_MODE', 'development') not in ('development', 'production'):
        errors.append('AI_CEO_DEPLOYMENT_MODE must be development or production')
    scan = values.get('AI_CEO_SECURITY_SCAN_MAX_INFLIGHT', '2')
    try:
        if not 1 <= int(scan) <= 8:
            raise ValueError()
    except ValueError:
        errors.append('AI_CEO_SECURITY_SCAN_MAX_INFLIGHT must be 1..8')
    try:
        with config_environment(values):
            Settings.from_env().validate_deployment()
    except (ValueError, TypeError) as e:
        # Validation errors contain only config key names; no values.
        errors.append('Runtime configuration: ' + str(e))
    try:
        ensure_matching()
    except RuntimeError:
        errors.append('Canonical fresh-install SQL differs from the application models')
    url = values.get('AI_CEO_DATABASE_URL', '')
    db_status = 'not_checked'
    if mode == 'local':
        if not url.startswith('sqlite:///') or url == 'sqlite:///:memory:':
            errors.append('Local setup requires a persistent sqlite:/// database URL')
        elif check_db and not errors:
            from sqlalchemy import create_engine, inspect
            from .db import verify_schema
            # A missing SQLite file is expected before first setup; do not create it.
            filename = url.removeprefix('sqlite:///')
            db_file = Path(filename)
            if not db_file.is_absolute():
                db_file = Path.cwd() / db_file
            if not db_file.exists():
                db_status = 'empty_not_initialized'
            else:
                try:
                    engine = create_engine(url)
                    try:
                        if not inspect(engine).get_table_names():
                            db_status = 'empty_not_initialized'
                        else:
                            verify_schema(engine)
                            db_status = 'fresh_schema_matches'
                    finally:
                        engine.dispose()
                except Exception:
                    errors.append('Local database cannot be read or does not match the canonical schema')
                    db_status = 'invalid'
        if values.get('AI_CEO_DEPLOYMENT_MODE', 'development') == 'production':
            warnings.append('Local SQLite installation is not production-qualified')
    else:
        if len(values.get('POSTGRES_PASSWORD', '')) < 32 or _placeholder(values.get('POSTGRES_PASSWORD', '')):
            errors.append('Set a random 32+ character POSTGRES_PASSWORD')
        if url:
            errors.append('Compose owns AI_CEO_DATABASE_URL; leave it empty in the generated host .env')
        # Milestone 68: SearXNG secrets and two static bridge identities must match
        # the private Compose specification, not be inferred from DNS at setup.
        secret = values.get('SEARXNG_SECRET', '')
        if (len(secret) < 32 or _placeholder(secret) or
                not re.fullmatch(r'[A-Za-z0-9_-]+', secret)):
            errors.append('Set a generated 32+ character URL-safe SEARXNG_SECRET')
        # Milestone 69 browser HMAC identity and fixed Compose control subnet.
        bsecret = values.get('AI_CEO_BROWSER_SHARED_SECRET', '')
        if len(bsecret) < 43 or _placeholder(bsecret) or not re.fullmatch(r'[A-Za-z0-9_-]+', bsecret):
            errors.append('Set a generated 43+ character browser shared secret')
        try:
            import ipaddress
            net = ipaddress.ip_network(values.get('AI_CEO_BROWSER_SUBNET', '172.30.69.0/28'), strict=True)
            b = ipaddress.ip_address(values.get('AI_CEO_BROWSER_IP', '172.30.69.10'))
            a = ipaddress.ip_address(values.get('AI_CEO_BROWSER_API_IP', '172.30.69.11'))
            if not (net.version == 4 and 24 <= net.prefixlen <= 29 and
                    net.subnet_of(ipaddress.ip_network('172.16.0.0/12')) and
                    b in net.hosts() and a in net.hosts() and a != b):
                raise ValueError()
            from .browser_private import budgets as browser_budgets
            with config_environment(values):
                browser_budgets()
        except (ValueError,TypeError) as exc:
            errors.append('Invalid Milestone 69 browser network or limits')
        try:
            import ipaddress
            from .searxng_private import RFC1918
            subnet = ipaddress.ip_network(values.get('AI_CEO_SEARXNG_SUBNET', '172.30.68.0/27'), strict=True)
            search_ip = ipaddress.ip_address(values.get('AI_CEO_SEARXNG_IP', '172.30.68.10'))
            api_ip = ipaddress.ip_address(values.get('AI_CEO_SEARXNG_API_IP', '172.30.68.11'))
            if not (subnet.version == 4 and 24 <= subnet.prefixlen <= 29 and
                    any(subnet.subnet_of(block) for block in RFC1918) and
                    search_ip in subnet.hosts() and api_ip in subnet.hosts() and
                    search_ip != api_ip):
                raise ValueError()
            # The SearXNG bot-limiter allowlist accepts ONLY this exact API IP.
            if f'"{api_ip}/32"' not in (Path(__file__).resolve().parents[1] / 'searxng' / 'limiter.toml').read_text():
                raise ValueError()
        except (ValueError, OSError):
            errors.append('SearXNG Compose subnet, addresses and limiter allowlist do not match')
        from .external_transport import ExternalDenied
        try:
            from .searxng_private import budgets, _limit
            with config_environment(values):
                budgets()
                t = _limit('AI_CEO_SEARXNG_TIMEOUT_SECONDS', 5, 12)
                if t < 2:raise ValueError()
        except (ValueError, ExternalDenied):
            errors.append('SearXNG rate limits or timeout are invalid')
        if check_db:
            db_status = 'requires_running_compose_stack'
        if require_tools:
            executable = shutil.which('docker')
            if not executable:
                errors.append('Docker CLI is not installed')
            else:
                try:
                    result = subprocess.run([executable, 'compose', 'version'], capture_output=True, timeout=12, check=False)
                    if result.returncode:
                        errors.append('Docker Compose v2 plugin is unavailable')
                    else:
                        configuration = subprocess.run([executable,'compose','--env-file',str(path),
                            'config','--quiet'],cwd=Path(__file__).resolve().parents[1],
                            capture_output=True,timeout=18,check=False)
                        if configuration.returncode:
                            errors.append('Docker Compose configuration validation failed')
                except (OSError, subprocess.TimeoutExpired):
                    errors.append('Could not verify Docker Compose v2')
    if values.get('AI_CEO_ALLOW_SIGNUP') == '0':
        warnings.append('First-owner creation is disabled; only use after initial registration')
    if values.get('AI_CEO_DEPLOYMENT_MODE', 'development') == 'development':
        warnings.append('Development mode is restricted to localhost; do not publicly expose it')
    return {'ok': not errors, 'mode': mode, 'platform': platform.system(),
            'python': '.'.join(map(str, sys.version_info[:3])), 'schema_tables': _model_table_count(),
            'database_check': db_status, 'errors': errors, 'warnings': warnings,
            'secrets_reported': False}


def _model_table_count() -> int:
    from .models import Base
    return len(Base.metadata.tables)


def initialize_local(path: Path, mode: str) -> dict:
    if mode != 'local':
        raise SetupError('For Docker initialization use docker compose up --build -d; the init service applies the master SQL')
    report = diagnostics(path, mode)
    if not report['ok']:
        raise SetupError('Configuration failed diagnostics: ' + '; '.join(report['errors']))
    values = parse_env(path)
    from .initdb import initialize
    with config_environment(values):
        return initialize(values['AI_CEO_DATABASE_URL'])


def run_first_task_smoke() -> dict:
    """Exercise real API + run admission + worker + local HTTP fixture using only disposable data.

    This is NOT a live model or paid-provider validation and never touches a
    user's configured database or sends real business content to any provider.
    """
    import json as _json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from fastapi.testclient import TestClient
    # Import the application only after binding disposable defaults: the API
    # module constructs a global ASGI instance on import. Without this guard,
    # merely importing it would create the installer's normal database.

    class Fixture(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = self.rfile.read(int(self.headers.get('Content-Length', 0)))
            try:
                parsed = _json.loads(payload)
                valid = parsed.get('model') == 'offline-install-fixture' and bool(parsed.get('messages'))
            except (TypeError, ValueError):
                valid = False
            self.server.calls += 1
            if not valid:
                self.send_response(400)
                self.end_headers()
                return
            response = _json.dumps({'choices':[{'message':{'content':'Local installation task completed by offline test fixture'}}],
                                    'usage':{'prompt_tokens':12,'completion_tokens':14}}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *args):
            return

    with tempfile.TemporaryDirectory(prefix='aiceo-install-smoke-') as tmp:
        host = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        host.calls = 0
        thread = Thread(target=host.serve_forever, daemon=True)
        thread.start()
        try:
            settings = Settings(database_url=f'sqlite:///{tmp}/smoke.db', allow_signup=True,
                                cookie_secure=False, allowed_provider_hosts=frozenset(),
                                local_model_base_url=f'http://127.0.0.1:{host.server_port}/v1',
                                poll_seconds=.01, bootstrap_token='fixture-only-install-test-not-a-secret',
                                artifact_root=str(Path(tmp)/'artifacts'))
            import_values = {
                'AI_CEO_DATABASE_URL':settings.database_url,
                'AI_CEO_ARTIFACT_ROOT':settings.artifact_root,
                'AI_CEO_ALLOW_SIGNUP':'1',
                'AI_CEO_BOOTSTRAP_TOKEN':settings.bootstrap_token,
                'AI_CEO_DEPLOYMENT_MODE':'development',
                'AI_CEO_COOKIE_SECURE':'0',
                'AI_CEO_TRUSTED_HOSTS':'',
            }
            module_fresh = 'aiceo.api' not in sys.modules
            with config_environment(import_values):
                from .api import create_app
                from .worker import process_one
                app = create_app(settings)
            if module_fresh:
                # The API module constructs a global default app at import.
                # Close its SQLite pool before deleting temporary files on Windows.
                sys.modules['aiceo.api'].app.state.engine.dispose()
            try:
                with TestClient(app) as client:
                    reg = client.post('/api/auth/register', json={
                        'email':'smoke@example.com', 'password':'temporary synthetic owner password',
                        'workspace_name':'Isolated install smoke', 'bootstrap_token':settings.bootstrap_token})
                    _require(reg, 201, 'disposable owner bootstrap')
                    def request(method, path, body=None):
                        return client.request(method, path, json=body, headers={
                            'X-CSRF-Token':client.cookies['aiceo_csrf']})
                    _require(request('GET','/api/health'), 200, 'health')
                    project = request('POST', '/api/projects', {
                        'name':'Offline smoke project', 'description':'Synthetic installation task; no external data',
                        'kind':'research', 'budget_usd':1})
                    _require(project, 201, 'project creation')
                    provider = request('POST', '/api/providers', {
                        'name':'Offline local fixture', 'category':'local',
                        'base_url':settings.local_model_base_url, 'model':'offline-install-fixture',
                        'api_key_env':None, 'input_micro_per_million':0,
                        'output_micro_per_million':0, 'pricing_confirmed':True})
                    _require(provider, 201, 'local provider configuration')
                    agent = request('GET','/api/agents')
                    _require(agent, 200, 'agent enumeration')
                    agents = agent.json()
                    if not agents:
                        raise SetupError('First-task smoke failed: no default agent')
                    created = request('POST','/api/runs', {
                        'project_id':project.json()['id'], 'agent_id':agents[0]['id'],
                        'provider_id':provider.json()['id'], 'kind':'research',
                        'objective':'Produce one synthetic onboarding task response',
                        'max_output_tokens':256})
                    _require(created, 201, 'run admission')
                    if process_one(app.state.session_factory, settings) is not True:
                        raise SetupError('First-task smoke failed: worker did not claim a run')
                    saved = request('GET','/api/runs/'+created.json()['id'])
                    _require(saved, 200, 'run persistence')
                    if (saved.json().get('status')!='completed' or
                            'Local installation task completed' not in (saved.json().get('output') or '') or
                            host.calls != 1):
                        raise SetupError('First-task smoke failed: worker settlement or fixture transport')
                    return {'ok':True, 'kind':'disposable_local_http_fixture', 'owner_bootstrap':True,
                            'project_created':True, 'native_task_completed':True,
                            'provider_http_requests':host.calls, 'paid_provider_used':False,
                            'installed_database_touched':False}
            finally:
                app.state.engine.dispose()
        finally:
            host.shutdown()
            host.server_close()
            thread.join(timeout=3)


def _require(response, status: int, step: str) -> None:
    if response.status_code != status:
        # Do not print server responses: they can contain sensitive content.
        raise SetupError(f'First-task smoke failed at {step}: HTTP {response.status_code}, expected {status}')


def serve_local(path: Path, *, worker: bool = False, port: int = 8000) -> None:
    report = diagnostics(path, 'local', check_db=True)
    if not report['ok'] or report['database_check'] != 'fresh_schema_matches':
        raise SetupError('Local configuration or schema is not ready; run setup, then doctor --check-db')
    values = parse_env(path)
    with config_environment(values):
        if worker:
            from .worker import main
            main()
        else:
            if not 1024 <= port <= 65535:
                raise SetupError('Local API port must be 1024..65535')
            import uvicorn
            uvicorn.run('aiceo.api:app', host='127.0.0.1', port=port, reload=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='python -m aiceo.installer',
        description='AI-CEO greenfield setup; does not migrate or overwrite existing data')
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('setup', 'configure', 'doctor', 'init-db', 'smoke', 'serve', 'worker'):
        item = sub.add_parser(command)
        if command in ('setup', 'configure', 'doctor', 'init-db'):
            item.add_argument('--mode', choices=('local','docker'), default='local')
        item.add_argument('--env', type=Path, default=DEFAULT_ENV)
        if command == 'serve':
            item.add_argument('--port', type=int, default=8000)
        if command == 'doctor':
            item.add_argument('--check-db', action='store_true')
            item.add_argument('--require-tools', action='store_true')
    args = parser.parse_args(argv)
    try:
        path = args.env.expanduser().absolute()
        mode = getattr(args, 'mode', 'local')
        if args.command in ('setup', 'configure'):
            create_config(path, mode)
            print('Private configuration created; credentials are not displayed')
        if args.command in ('setup', 'configure', 'doctor'):
            report = diagnostics(path, mode, check_db=args.command == 'setup' or getattr(args,'check_db',False),
                                 require_tools=getattr(args,'require_tools',False))
            print(json.dumps(report, sort_keys=True))
            if not report['ok']:
                return 2
        if args.command in ('setup', 'init-db'):
            if mode == 'docker':
                if args.command == 'init-db':
                    raise SetupError('Docker database initialization is performed by the Compose init service; use docker compose up --build -d')
                print('Docker configuration ready, not started. Run docker compose up --build -d, then docker compose ps')
            else:
                info = initialize_local(path, mode)
                print(json.dumps({'database_initialization':info}, sort_keys=True))
                if args.command == 'setup':
                    print(json.dumps({'first_task_smoke':run_first_task_smoke()}, sort_keys=True))
                    print('Next: python -m aiceo.installer serve --env .env')
                    print('In a second terminal: python -m aiceo.installer worker --env .env')
        elif args.command == 'smoke':
            print(json.dumps(run_first_task_smoke(), sort_keys=True))
        elif args.command in ('serve','worker'):
            serve_local(path, worker=args.command=='worker', port=getattr(args,'port',8000))
        return 0
    except (SetupError, ValueError, OSError, RuntimeError) as e:
        # Avoid echoing raw exception details from database drivers or credentials.
        if isinstance(e, SetupError):
            print('AI-CEO setup error: ' + str(e), file=sys.stderr)
        else:
            print('AI-CEO setup error: check configuration, database availability and permissions', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
