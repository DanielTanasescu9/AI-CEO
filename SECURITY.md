<div align="center">

# AI-CEO Security

![Disclosure](https://img.shields.io/badge/Security-Responsible_Disclosure-1D4ED8?style=for-the-badge)
![Governance](https://img.shields.io/badge/Governance-Reviewed_Changes-4338CA?style=for-the-badge)

**Daniel Tanasescu · Project creator**

</div>

## Report vulnerabilities privately

Use GitHub's **Security → Advisories → Report a vulnerability** option when private vulnerability reporting is enabled. Otherwise contact the repository owner privately to arrange a reporting channel. Include the affected revision, impact, safe reproduction steps and sanitized evidence. Do not post exploit details, credentials or private data in public Issues. Test only systems you own or are authorized to assess. No bounty or guaranteed response time is offered.

## Safe operation

- Keep local installations on loopback. Use private configuration and unique credentials; never commit `.env`, keys, backups or local databases.
- Review company permissions, budgets, model endpoints, tool grants and consequential actions. Keep security features and isolation controls enabled.
- Treat imported documents, web content, code, model responses and agent outputs as untrusted. Do not run untrusted code on a sensitive host; use appropriately isolated, reviewed environments.
- Restrict external connectors and browser/search operations. Never grant broad host or network access merely to make a task succeed.
- Use reviewed dependencies, limited automation permissions and synthetic test accounts. Keep backups private and test restore procedures.
- Use GitHub security scanning and branch protection. Application changes require appropriate maintainer review; restricted auto-merge is limited to small community notes.

See the [architecture guide](docs/ARCHITECTURE.md), [feature documentation](docs/INDEX.md), [deployment guide](docs/PRODUCTION_OPERATIONS.md), [local-first guide](docs/LOCAL_FIRST_OPTIMIZATION.md) and [contribution governance](GOVERNANCE.md) for technical boundaries.
