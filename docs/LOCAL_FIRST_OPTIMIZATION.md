# AI-CEO — Local-first Optimization

This is an additive change to the full application. It introduces company-owner-controlled inference routing and resource admission. The application remains a free, configurable, self-hosted project with **one canonical, fresh-install 200-table PostgreSQL schema**. No historical database migration chain, embedded model, private API key, downloaded weights, or proprietary inference service is bundled.

## What the controls do

The existing model gateway continues to support an OpenAI-compatible *local* provider endpoint. Company owners can open **Local-first Optimization** in the company navigation or use `GET /api/local-first` to inspect server-observed resource headroom. The endpoint and its policy/configuration mutations are company-scoped, session-authenticated, owner-only, and subject to existing CSRF checks. Audits capture safe policy/profile metadata, never credentials, host URLs or raw prompts.

1. `standard` leaves the pre-Milestone-61 provider selection behavior intact. Existing local providers without a confirmed hardware profile can still be selected under the legacy policy; that must not be interpreted as a tested local resource profile.
2. `prefer_local` searches eligible local providers first, regardless of competing remote provider priorities. It requires the owner to confirm each local model's declared hardware profile. If no local model is admissible, **automatic remote fallback is forbidden by default**. An owner may explicitly opt into automatic remote fallback; an explicitly selected remote model remains an intentional user action.
3. `offline_only` rejects all **native remote model inference routes**, including explicit remote selections, and requires reviewed local hardware profiles. This is a **model-routing policy**, not a whole-application offline mode or operating-system network firewall. Research, plugins, installers, third-party tools and network integrations retain their existing separate permissions.

On an eligible local candidate, admission checks current available RAM against the operator-asserted model RAM requirement **plus a safety reserve** (default 512 MiB), available CPU core count, and when configured NVIDIA free VRAM via `nvidia-smi`. The profile must declare the device (`cpu`, `cuda`, `metal`), minimum RAM, VRAM and cores, maximum parallel model runs, and explicit operator confirmation. Local model concurrency is also limited by a company-scoped maximum. On missing measurements or insufficient headroom, local-first admission fails closed. Apple Metal resource admission is intentionally blocked until reliable free unified-memory observation can be implemented and verified.

A native worker revalidates the currently configured policy, resource availability and exact policy/profile revisions stored in each queued task's routing receipt. Changing a policy or local hardware profile after admission prevents stale queued tasks from silently dispatching with new assumptions. A worker checks model/company local execution capacity when claiming queued runs; a capacity-exhausted task remains queued. These checks are serialized by the existing **company-level database lock**; they are not a host-global GPU/memory quota, a multi-host lease, a model-process memory guarantee, or a mechanism to interrupt an already running call.

## Operator setup

1. Install and start AI-CEO with the installer (`docs/INSTALLATION_CONFIGURATION.md`). Keep the API and worker on a machine that can reach the chosen local model server. Docker users must independently configure the server-to-model network route; `localhost` from a container means the container itself.
2. Install and start a locally managed **OpenAI-compatible inference server** and load model weights yourself. AI-CEO does not download weights or choose an appropriate model by itself. Verify a real prompt and the endpoint's response format before entrusting sensitive data to it.
3. In Model Hub, register the actual private/local provider with category `local`, the reachable server base URL, and the correct model ID. Confirm which machine will execute the worker; **the resource snapshot observes the API/worker host**, not necessarily a remote model-serving host.
4. Open **Local-first Optimization**, inspect available RAM/CPU/VRAM, save a reviewed hardware profile (model requirements must come from real local measurements/vendor documentation), then choose `prefer_local` or `offline_only` and review the remote-fallback setting.
5. Create a small task with a local model. Inspect its chosen route, latency and budget settlement. Test constrained-memory, two-task contention, model-server outage and policy/profile changes before operational use.

Example API review commands are intentionally omitted because authenticated browser sessions and CSRF tokens are required for changes. The owner-facing dashboard implements these requests.

## Security and operational boundaries

- **No silent remote model fallback** occurs in `offline_only`. `prefer_local` only allows automatic remote selection after explicit owner opt-in; explicitly choosing a remote provider in `prefer_local` is a deliberate action, not an automatic fallback.
- Existing provider API keys, model routing authority, funding/budget limits, governance approvals and tenant isolation remain enforced. The new policy never authorizes tools, web browsing, external spend or staffing decisions.
- The hardware profile is an **operator declaration**, not a verification that model weights are installed or that the GPU actually runs the request. CPU, GPU and cgroup measurements are best-effort, point-in-time observations with race conditions; deployment must enforce actual container/process resource limits independently.
- A single multi-GPU maximum free-memory observation does **not** prove which GPU the local model will use. Cross-company, cross-process, and cross-host shared-resource reservations are not implemented. CUDA detection depends on `nvidia-smi`; Apple Metal free memory cannot be safely observed. Windows/macOS target-platform behavior is not acceptance-tested.
- Offline-only **native inference** does not prevent non-model HTTP traffic, dependencies/installer downloads, research connectors or independently configured external integrations. An actual physically disconnected test and network-egress enforcement require an operator-owned host/network security policy.
- No automatic model loading, selection by answer quality, quantization optimization, speculative decoding or GPU memory scheduling is claimed.
- No schema migration: install the single canonical SQL into a **fresh** PostgreSQL database. The bundled smoke test uses a disposable SQLite database and synthetic local model fixture only.

## Reproduction

Run from the extracted application root with all dependencies installed:

```sh
python -m aiceo.master_sql
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone61_local_first.py
PYTHONPATH=.:tests python tests/milestone61_http_smoke.py
node --check static/app.js
node tests/milestone61_ui_checks.mjs
```

The local HTTP test starts independent API and worker processes and a **synthetic OpenAI-compatible HTTP model fixture**, not a genuine loaded LLM. Tests cover owner authentication, company isolation, CSRF, policy revision/validation, no automatic remote inference when disallowed, NVIDIA/RAM/CPU observations, queued concurrency, stale authorization and worker rechecks. Historical module and frontend regressions remain separately reported in `evidence/milestone61_verification.json`.

## Outstanding release-critical evidence

A real loaded local model end-to-end task; measured RAM/VRAM/CPU behavior under actual host pressure; network-disconnected supported workflow and non-model egress inventory; real Docker/PostgreSQL multi-worker/multi-company resource contention; Windows/macOS/Apple Silicon qualification; real browser/accessibility; exhaustive historical backend regression; and independent security/privacy review. **None are certified by a passing synthetic localhost smoke test.**

**Next ** Disaster Recovery — reproducible scoped backup, verified restore, corruption detection and recovery rehearsal for supported persistence/storage targets.
