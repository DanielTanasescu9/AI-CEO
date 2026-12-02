# Start AI-CEO on your computer

**Start AI-CEO locally using the Windows launcher or the alternative setup below.**

## Windows 10/11: recommended full application

1. Extract the complete ZIP into a permanent local folder. Do not run files from inside the ZIP. Install Python 3.11+ (3.13 recommended, with Windows Python launcher or PATH) and Docker Desktop with Linux containers/Compose v2. Complete Docker Desktop's first-run setup, including any WSL prerequisites. Internet access is needed for the first dependency installation and container image builds.
2. Double-click **`START_AI_CEO.bat`** from the extracted `AI_CEO` folder. If Docker Desktop is installed in its standard location but not running, the launcher attempts to start it. The launcher creates an isolated `.venv` and an exclusive private `.env` on the first run, validates the configuration, builds/starts the existing Docker Compose stack, checks service readiness, and opens **http://127.0.0.1:8000/** in your default browser. Do not expose this port to the internet.
3. For the first account only, open the generated `.env` privately with a text editor. Copy the `AI_CEO_BOOTSTRAP_TOKEN` value into the first-owner registration form. Set your own workspace name, email and password. Never send anyone your `.env` or paste the token into chat. After registering, change `AI_CEO_ALLOW_SIGNUP=0` in `.env`, double-click `STOP_AI_CEO.bat`, then `START_AI_CEO.bat` to apply the setting. The existing account is retained.
4. Configure your own supported AI provider or trusted local model through Model Hub and the documented private environment settings. The launcher does not install model weights, issue API credentials, authorize paid inference or run external searches for you.
5. Double-click **`STOP_AI_CEO.bat`** to stop only this installation's containers. Data and named volumes remain. Do not use `docker compose down -v`. Stop only after active tasks finish where possible; an interrupted external effect may require manual reconciliation.

For a desktop icon, right-click `START_AI_CEO.bat`, choose **Show more options → Send to → Desktop (create shortcut)**, and optionally rename the shortcut AI-CEO. The browser remains the application interface; no Electron or second frontend is required.

## Lightweight alternative without Docker

For a separate fresh installation, double-click `START_AI_CEO_LOCAL.bat`. Python and internet access for the first dependency installation are required. The launcher prepares the local SQLite schema and runs the API and worker together; it opens the same localhost dashboard. Keep its console open; press **Ctrl+C** in that console to stop both local processes. Do not launch both profiles simultaneously. The same `.env` must not be used for incompatible database modes. This option does not run PostgreSQL, the private Docker SearXNG/Valkey stack or the isolated browser containers. Existing features that depend on those services will remain unavailable.

## Important data and security rules

- Use a permanent extracted folder. The Docker launcher computes a project name from its absolute path to isolate different copies' persistent volumes. Renaming or moving that folder creates a different project identity. This is a new installation route, not a migration from a manually named Compose project. Never delete existing volumes or `.env` to switch modes; consult the backup and production operations guide first.
- If port 8000 belongs to another application, the launcher refuses to start rather than killing that process. If startup fails, the window stays open with the error. A failed Docker startup may leave partial containers; `STOP_AI_CEO.bat` stops the selected project without deleting data.
- Changes to code or `.env` while a Docker stack is already healthy require STOP then START. An already-ready stack is reopened rather than rebuilt. First-time setup requires network access; no software prerequisites are installed globally or with elevation by the launcher.
- The launcher only runs the development/loopback configuration. Remote Docker contexts and production-mode `.env` are refused. For an actual HTTPS deployment, use [the separate production operations guide](docs/PRODUCTION_OPERATIONS.md).
- Provider credentials, optional connectors, model setup, permissions and external-service availability still require configuration. Health checks are not a guarantee of inference, search or browser security. This launcher is not a packaged native `.exe`.

## Linux or macOS

From the extracted folder with Python 3.11+ and appropriate prerequisites:

```sh
python3 -m aiceo.desktop_launch start --mode docker
python3 -m aiceo.desktop_launch stop --mode docker
# Separate lightweight installation:
python3 -m aiceo.desktop_launch start --mode local
```

## Test the launcher

With the runtime and test dependencies installed:

```sh
python -m pytest -q tests/desktop_launch_checks.py
```

Tests use disposable data. See [Testing](docs/TESTING.md).
