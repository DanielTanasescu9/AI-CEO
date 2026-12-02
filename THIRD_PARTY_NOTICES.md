# Third-party software and references

AI-CEO's own source is distributed under the Apache License 2.0, subject to the repository publisher confirming the rights to release the existing source. Dependencies installed through `requirements.txt` and `requirements-test.txt` are separately licensed by their respective maintainers. The dependency list is not a completed license or security audit.

LangGraph, CrewAI, OpenHands, Hermes Agent, OpenClaw, Paperclip and JamJet are identified as architectural references and possible optional adapters. Their code, model weights, logos and services are not bundled or installed by the application. Their names are used for identification only, with no endorsement or affiliation implied. Before incorporating any third-party source or distributing a runtime/model, review the exact version's licenses, notices, redistribution rights, security and applicable terms. Model/provider/service pricing and terms are independent of this project's source license.

The optional operator desktop image/fixture requires Xvfb/XTEST, Tk, Pillow, python-xlib and a DejaVu font. These are not vendored or mandatory application dependencies. Before distributing an image, review the exact installed versions' licenses and notices, including transitive packages and base image. No image binary is distributed in this source ZIP.

The optional local speech adapters invoke operator-provisioned eSpeak/eSpeak NG, FFmpeg with PocketSphinx and system acoustic/language data, or a separately installed faster-whisper/CTranslate2-compatible model. These components and model weights are not bundled, not mandatory Python dependencies, and are not licensed by AI-CEO's license. Review licenses and notices of exact binaries, their build flags/transitive dependencies and model files before redistribution. See upstream documentation for [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [eSpeak NG](https://github.com/espeak-ng/espeak-ng), [FFmpeg](https://ffmpeg.org/) and [PocketSphinx](https://github.com/cmusphinx/pocketsphinx). The optional bridge uses the documented local-file and file-like input API; it has not been live-model-qualified.

The optional Discord ingress uses PyCA [cryptography](https://cryptography.io/) for Ed25519 verification. Encrypted backups also require the same package for encrypted backups; `requirements.txt` and `requirements-channels.txt` now agree on version **46.0.4**, correcting the previously incompatible 50.0.0 optional pin. It is included by the test requirements for provider verification and temporary TLS-certificate fixtures. No library binaries, signing keys, provider SDKs or provider source code are bundled. Review the exact distribution's license and transitive OpenSSL/Rust/dependency notices before binary redistribution. Protocol implementations reference the official Telegram, Slack, Meta/WhatsApp and Discord documentation linked in `docs/NATIVE_INGRESS.md`; reference is not provider endorsement or live-account qualification.

## Source distribution notice

`SBOM.cdx.json` is a deterministic **direct requirement** inventory only. It is not a complete resolved dependency tree or lockfile, a vulnerability scan, a legal clearance opinion or evidence that binary wheels/base images or optional installed tooling can be redistributed. `psycopg[binary]` has a version range rather than an exact lock, and transitive package artifacts/hashes remain unverified. Dependency licenses, including the actual transitive versions, must be checked before public release; no third-party packages, model weights, logos or vendor binaries are included in the source ZIP. Review distribution rights and applicable notices before redistribution. See `docs/RELEASE_CANDIDATE.md` and `RELEASE_STATUS.json`.

## Private Playwright browser image and proxy

The *source archive* contains Docker build instructions, not a Playwright/Chromium binary or redistributed container image. `browser_service/Dockerfile` currently references Microsoft's Playwright Python container `mcr.microsoft.com/playwright/python:v1.64.1-noble` and separately installs Playwright 1.64.1, FastAPI 0.128.2, Uvicorn 0.48.0 and Pydantic 2.12.5; `browser_service/Dockerfile.proxy` uses `python:3.13-slim`. These image tags are **not digest-pinned** and their complete dependency licenses, browser binary notices, advisories, base image provenance and container redistribution rights are **NOT independently verified**. Neither Docker image belongs to the Python direct-dependency `SBOM.cdx.json`; the direct-only CycloneDX file MUST NOT be portrayed as a full container SBOM. Operators must audit, scan and pin their exact images and runtime packages before real public deployment. Consult upstream [Playwright Docker and license documentation](https://playwright.dev/python/docs/docker) and [repository licensing](https://github.com/microsoft/playwright). The stock image alone is **not** a hostile-web containment guarantee.

## Optional cross-browser test engines

The cross-browser CI recipe installs `playwright==1.57.0` and its browser
test engines (Chromium, Firefox and WebKit) **only on the test runner**. These
engines and their OS dependencies, binaries and license texts are not bundled
in the cumulative source ZIP and are not represented by the root direct-only
Python SBOM. The source does not install Safari; macOS Safari is a separate
native compatibility and privacy/assistive-technology acceptance requirement.
Before distributing cached browsers or images, verify the upstream open-source
licenses, notices, transitive advisories and binary redistribution rights.

