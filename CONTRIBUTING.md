<div align="center">

# Contributing to AI-CEO

**Build better AI organizations — with evidence, security and accountability.**

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)
![Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-D97706?style=for-the-badge)

*Project creator: Daniel Tanasescu*

[Overview](README.md) · [Architecture](docs/ARCHITECTURE.md) · [Governance](GOVERNANCE.md) · [Security](SECURITY.md)

</div>

## Ways to contribute

| Area | Examples |
|---|---|
| Application | API, runtime, engineering tools and business modules |
| Interface | Responsive design, accessibility and navigation |
| Reliability | Regression coverage, isolation, recovery and performance |
| Integrations | Model providers and scoped tools |
| Documentation | Operator guides, tutorials and small community notes |
| Security | Responsible disclosure and reviewed fixes |

## Workflow

1. Check existing Issues and Discussions; describe the problem or proposed change.
2. Fork the repository, create a focused branch and work on a disposable installation.
3. Follow the [architecture](docs/ARCHITECTURE.md) and [testing guide](docs/TESTING.md).
4. Include tests and accurate results. Refresh the source manifest and dependency metadata when applicable.
5. Open a pull request using the supplied template. Explain scope, compatibility, security impact and actual test results.

```mermaid
flowchart LR
  A[Fork] --> B[Focused change]
  B --> C[Tests and evidence]
  C --> D[Pull request]
  D --> E[Automated checks]
  E --> F{Contribution policy}
  F -->|Small eligible community note| G[Restricted auto-merge]
  F -->|Other change| H[Maintainer review]
  H --> I[Merge after approval]
```

## Engineering standards

- Keep permissions, budgets, approval boundaries, company isolation and canonical workflow state intact.
- Never introduce arbitrary host execution, unreviewed consequential actions or embedded secrets.
- Use the single fresh-install database schema; preserve API and UI consistency.
- Keep changes focused, test failure paths, and document new configuration and dependencies.
- Never misrepresent simulated results as live validation. Do not modify historical evidence to report a pass.
- Use professional, respectful communication. Report sensitive vulnerabilities privately through [SECURITY.md](SECURITY.md).

## Automated contributions

The [governance policy](GOVERNANCE.md) defines a restricted opt-in merge lane for small non-authoritative notes under `docs/community/`. Changes to code, tests, dependencies, official documentation, security policy and workflows require maintainer review. No personal API keys or paid AI services are required by the contribution automation itself.

## License

By submitting a contribution, confirm that you have the right to submit it under the repository's [Apache 2.0 license](LICENSE). Preserve relevant copyright and third-party notices.

**Copyright © 2026 Daniel Tanasescu**
