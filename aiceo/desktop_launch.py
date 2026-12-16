"""One-click private AI-CEO launcher. No production authorization or public ingress.

The host entrypoint uses only the standard library until the isolated runtime
is installed. Docker and native SQLite installations are deliberately distinct.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
PORT = 8000
HEALTHY = {'db', 'api', 'searxng', 'searxng-valkey', 'browser-service'}
RUNNING = {'worker', 'browser-egress'}


class LaunchError(RuntimeError):
    pass


def clean_env():
    """Use explicit private config, not ambient provider keys/Compose overrides."""
    blocked = {'POSTGRES_PASSWORD', 'SEARXNG_SECRET', 'OPENAI_API_KEY',
               'GROQ_API_KEY', 'OPENROUTER_API_KEY', 'ANTHROPIC_API_KEY',
               'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'XAI_API_KEY', 'PYTHONPATH', 'PYTHONHOME'}
    return {k: v for k, v in os.environ.items()
            if k.upper() not in blocked and not k.upper().startswith(('AI_CEO_', 'COMPOSE_'))}


def command(args, root, *, capture=False, timeout=60, env=None, check=True):
    try:
        result = subprocess.run([str(x) for x in args], cwd=root,
                                env=clean_env() if env is None else env,
                                text=True, capture_output=capture, timeout=timeout,
                                check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LaunchError(f'Command could not complete: {Path(str(args[0])).name}') from exc
    if check and result.returncode:
        raise LaunchError(f'Command failed (exit {result.returncode}): {Path(str(args[0])).name}')
    return result


@contextmanager
def launch_lock(root):
    directory = root / 'data'
    if directory.is_symlink():
        raise LaunchError('Refusing a symlinked data directory')
    directory.mkdir(exist_ok=True)
    path = directory / '.launcher.lock'
    if path.is_symlink():
        raise LaunchError('Refusing a symlinked launcher lock')
    with path.open('a+b') as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b'0'); handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise LaunchError('Another AI-CEO launcher is active for this folder') from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def runtime_python(root):
    path = root / '.venv'
    if path.is_symlink():
        raise LaunchError('Refusing a symlinked virtual environment')
    executable = path / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not executable.is_file():
        print('Preparing isolated Python environment (first launch)...', flush=True)
        venv.EnvBuilder(with_pip=True).create(path)
    marker = path / '.aiceo-requirements.sha256'
    expected = hashlib.sha256((root / 'requirements.txt').read_bytes()).hexdigest()
    if not marker.is_file() or marker.read_text().strip() != expected:
        print('Installing application dependencies into .venv (internet access required)...', flush=True)
        command([executable, '-m', 'pip', 'install', '--disable-pip-version-check',
                 '-r', root / 'requirements.txt'], root, timeout=1200)
        marker.write_text(expected + '\n', encoding='ascii')
    return executable


def read_private_config(path):
    """Only used to choose/refuse launch mode. Installer performs full validation."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise LaunchError('Invalid private .env file')
    values = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        key, sep, value = line.partition('=')
        key = key.strip()
        if not sep or not key or key in values:
            raise LaunchError('Invalid or duplicate .env key; inspect configuration privately')
        values[key] = value.strip()
    return values


def validate_mode(root, mode):
    values = read_private_config(root / '.env')
    if values.get('AI_CEO_DEPLOYMENT_MODE', 'development') != 'development':
        raise LaunchError('The desktop launcher is localhost development only; use the production operations guide')
    if values.get('AI_CEO_COOKIE_SECURE', '0') != '0':
        raise LaunchError('Local HTTP requires the existing development cookie configuration; not changing it')
    url = values.get('AI_CEO_DATABASE_URL', '')
    if (mode == 'docker' and url) or (mode == 'local' and not url.startswith('sqlite:///')):
        raise LaunchError('Existing .env belongs to another installation mode; no automatic conversion or reset')
    return values


def install_config(root, python, mode):
    path = root / '.env'
    if path.is_symlink():
        raise LaunchError('Refusing a symlinked .env')
    if not path.exists():
        command([python, '-m', 'aiceo.installer', 'configure', '--mode', mode, '--env', path],
                root, timeout=90)
    values = validate_mode(root, mode)
    command([python, '-m', 'aiceo.installer', 'doctor', '--mode', mode, '--env', path],
            root, timeout=90)
    return values


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_api(port, route):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(f'http://127.0.0.1:{port}{route}', timeout=2) as response:
        if response.status != 200:
            raise LaunchError('Unexpected health response')
        raw = response.read(65537)
        if len(raw) > 65536:
            raise LaunchError('Unexpected health response size')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise LaunchError('Unexpected health response type')
        return result


def api_ready(port):
    try:
        health = read_api(port, '/api/health')
        return health.get('status') == 'ok' and health.get('database') == 'connected' and health.get('milestone') == '63'
    except (OSError, ValueError, LaunchError):
        return False


def free_port(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if os.name == 'nt' and hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        elif os.name != 'nt':
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(('127.0.0.1', port))
        except OSError:
            return False
        return True


def wait_for(check, *, timeout, interval=1.0, fail=None):
    deadline = time.monotonic() + timeout
    while True:
        if fail:
            fail()
        if check():
            return
        if time.monotonic() >= deadline:
            raise LaunchError('Startup readiness timed out; inspect service logs')
        time.sleep(interval)


def announce(port, open_browser):
    url = f'http://127.0.0.1:{port}/'
    bootstrap = read_api(port, '/api/bootstrap')
    print(f'AI-CEO local application ready: {url}', flush=True)
    if bootstrap.get('registration_available') is True:
        print('First launch: create your owner account in the browser. '
              'Copy AI_CEO_BOOTSTRAP_TOKEN privately from the generated .env. '
              'Never share or commit that file.', flush=True)
    elif bootstrap.get('configured') is not True:
        print('Owner setup is disabled or not configured. Review your private .env.', flush=True)
    if open_browser:
        try:
            if not webbrowser.open(url):
                print(f'Open {url} manually in your browser.', flush=True)
        except Exception:
            print(f'Open {url} manually in your browser.', flush=True)


def stop_child(child):
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=12)
    except subprocess.TimeoutExpired:
        child.kill(); child.wait(timeout=5)


@contextmanager
def local_services(root, python, *, port=PORT):
    if not free_port(port):
        raise LaunchError(f'Port {port} is already occupied; no existing process was stopped')
    install_config(root, python, 'local')
    command([python, '-m', 'aiceo.installer', 'init-db', '--mode', 'local', '--env', root / '.env'],
            root, timeout=120)
    command([python, '-m', 'aiceo.installer', 'doctor', '--mode', 'local', '--env', root / '.env', '--check-db'],
            root, timeout=90)
    children = []
    try:
        for name, extra in [('serve', ['--port', str(port)]), ('worker', [])]:
            args = [str(python), '-m', 'aiceo.installer', name, '--env', str(root / '.env'), *extra]
            children.append(subprocess.Popen(args, cwd=root, env=clean_env()))
        def running():
            if any(child.poll() is not None for child in children):
                raise LaunchError('A local service exited unexpectedly; inspect this console')
        wait_for(lambda: api_ready(port), timeout=90, fail=running)
        time.sleep(0.5); running()
        yield children
    finally:
        # Stop ingress first, then worker; no process unrelated to this launch is touched.
        for child in children:
            stop_child(child)


def start_local(root, python, *, port=PORT, open_browser=True):
    with local_services(root, python, port=port) as children:
        announce(port, open_browser)
        print('Keep this window open. Press Ctrl+C to stop the local API and worker.', flush=True)
        try:
            while all(child.poll() is None for child in children):
                time.sleep(1)
            raise LaunchError('A local service exited unexpectedly')
        except KeyboardInterrupt:
            print('\nStopping local services (data is retained)...', flush=True)


def local_docker_host(endpoint):
    if not isinstance(endpoint, str):
        return False
    return endpoint.startswith('unix:///') or endpoint.lower().startswith('npipe:////./pipe/')


def docker_cli(root, *, start_desktop):
    executable = shutil.which('docker')
    if not executable:
        raise LaunchError('Docker CLI not found. Install Docker Desktop, or choose START_AI_CEO_LOCAL.bat')
    env = clean_env()
    if env.get('DOCKER_HOST'):
        raise LaunchError('Refusing DOCKER_HOST override; select a local Docker Desktop context')
    result = command([executable, 'context', 'show'], root, capture=True, timeout=12, env=env)
    context = result.stdout.strip()
    if not context:
        raise LaunchError('No active Docker context')
    result = command([executable, 'context', 'inspect', context, '--format', '{{json .Endpoints.docker.Host}}'],
                     root, capture=True, timeout=12, env=env)
    try:
        endpoint = json.loads(result.stdout)
    except ValueError as exc:
        raise LaunchError('Could not inspect local Docker context') from exc
    if not local_docker_host(endpoint):
        raise LaunchError('Remote Docker contexts are not supported by this local launcher')
    cli = [executable, '--context', context]
    def engine():
        try:
            return command([*cli, 'info', '--format', '{{.OSType}}'], root, capture=True,
                           timeout=12, env=env, check=False)
        except LaunchError:
            return None
    result = engine()
    if result is None or result.returncode:
        if start_desktop and os.name == 'nt':
            desktop = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Docker' / 'Docker' / 'Docker Desktop.exe'
            if desktop.is_file():
                print('Starting Docker Desktop; waiting for its local engine...', flush=True)
                subprocess.Popen([str(desktop)], cwd=root, env=env)
                wait_for(lambda: (r := engine()) is not None and r.returncode == 0,
                         timeout=150, interval=3)
                result = engine()
        if result is None or result.returncode:
            raise LaunchError('Docker Engine is not running. Start Docker Desktop and retry')
    if result.stdout.strip() != 'linux':
        raise LaunchError('Switch Docker Desktop to Linux containers before starting AI-CEO')
    command([*cli, 'compose', 'version'], root, capture=True, timeout=12, env=env)
    return cli


def project_name(root):
    # Distinct extracted folders must never share database/artifact volumes.
    normalized = os.path.normcase(str(root.resolve()))
    return 'aiceo-' + hashlib.sha256(normalized.encode('utf-8')).hexdigest()[:16]


def compose_command(root, cli):
    return [*cli, 'compose', '--project-directory', str(root), '--project-name', project_name(root),
            '--env-file', str(root / '.env'), '--file', str(root / 'compose.yaml')]


def compose_env(values):
    env = clean_env()
    # Compose gives ambient shell variables precedence over --env-file.
    keys = {k.upper() for k in values}
    return {k: v for k, v in env.items() if k.upper() not in keys}


def compose_status(raw):
    if not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
        rows = parsed if isinstance(parsed, list) else [parsed]
    except ValueError:
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('Service'), str) or row['Service'] in result:
            raise LaunchError('Unexpected Compose status format or duplicate service')
        result[row['Service']] = row
    return result


def stack_ready(services):
    return (all(services.get(n, {}).get('State') == 'running' and
                services.get(n, {}).get('Health') == 'healthy' for n in HEALTHY) and
            all(services.get(n, {}).get('State') == 'running' for n in RUNNING) and
            services.get('init', {}).get('State') == 'exited' and
            services.get('init', {}).get('ExitCode') in (0, '0'))


def start_docker(root, python, cli, *, open_browser=True):
    values = install_config(root, python, 'docker')
    base, env = compose_command(root, cli), compose_env(values)
    command([*base, 'config', '--quiet'], root, env=env, capture=True, timeout=45)
    def status():
        return compose_status(command([*base, 'ps', '--all', '--format', 'json'], root,
                                      capture=True, timeout=20, env=env).stdout)
    existing = status()
    own_api = existing.get('api', {}).get('State') == 'running'
    if not own_api and not free_port(PORT):
        raise LaunchError(f'Port {PORT} is occupied by another installation or service; stop it yourself first')
    if not (stack_ready(existing) and api_ready(PORT)):
        print('Starting the private Docker stack. First launch may need image downloads and builds.', flush=True)
        command([*base, 'up', '--detach', '--build'], root, timeout=1800, env=env)
        wait_for(lambda: stack_ready(status()) and api_ready(PORT), timeout=300, interval=3)
    announce(PORT, open_browser)
    print('Containers remain running after this window closes. Use STOP_AI_CEO.bat to stop them safely.', flush=True)
    print('Service readiness is not proof of live search, model inference, browser isolation or production qualification.', flush=True)


def stop_docker(root, cli):
    values = validate_mode(root, 'docker')
    command([*compose_command(root, cli), 'stop', '--timeout', '30'], root, timeout=180,
            env=compose_env(values))
    print('AI-CEO containers stopped. Database, artifacts, configuration and volumes retained.', flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Start private localhost AI-CEO; never publish a production release')
    parser.add_argument('action', choices=('start', 'stop'))
    parser.add_argument('--mode', choices=('docker', 'local'), default='docker')
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args(argv)
    try:
        if sys.version_info < (3, 11):
            raise LaunchError('Install Python 3.11 or newer (3.13 recommended)')
        if args.action == 'stop' and args.mode == 'local':
            raise LaunchError('Stop the local launcher with Ctrl+C in its own console')
        root = ROOT
        with launch_lock(root):
            if (root / '.env').exists() or (root / '.env').is_symlink():
                validate_mode(root, args.mode)
            if args.mode == 'docker':
                cli = docker_cli(root, start_desktop=args.action == 'start')
                if args.action == 'stop':
                    stop_docker(root, cli)
                else:
                    start_docker(root, runtime_python(root), cli, open_browser=not args.no_browser)
            else:
                start_local(root, runtime_python(root), open_browser=not args.no_browser)
        return 0
    except KeyboardInterrupt:
        print('\nStartup interrupted; any created Docker containers and persistent data are retained.', file=sys.stderr)
        return 130
    except (LaunchError, OSError, ValueError, RuntimeError) as exc:
        message = str(exc) if isinstance(exc, LaunchError) else 'Check local dependencies, file permissions and configuration.'
        print('AI-CEO launcher: ' + message, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
