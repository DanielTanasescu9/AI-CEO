<div align="center">

# AI-CEO | Contribution Governance

### Community development. Verified changes. Accountable ownership.

![Governance](https://img.shields.io/badge/Governance-Risk_Based-4338CA?style=for-the-badge)
![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)
![Security](https://img.shields.io/badge/Security-Fail_Closed-B45309?style=for-the-badge)
![Auto merge](https://img.shields.io/badge/Auto--merge-Restricted_Opt--in-0D9488?style=for-the-badge)
![License](https://img.shields.io/badge/License-Apache_2.0-D97706?style=for-the-badge)

**Project founder and owner: Daniel Tanasescu (`@DanielTanasescu9`)**

[Project overview](README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Testing](docs/TESTING.md)

</div>

---

## Purpose and authority

AI-CEO welcomes community expertise without requiring its founder to handle every routine contribution. Automation may evaluate and merge a very limited class of low-risk changes. Trusted human maintainers review everything else. Neither successful CI nor a merged pull request authorizes an official release, deployment, expenditure, external integration or a change to the application's internal authority model.

This policy governs community development and contributions to the official repository.

## Roles and responsibilities

| Role | Authority |
|---|---|
| Founder / repository owner | Owns the official repository, selects maintainers, controls permissions, policies, emergency stops and release authorization. |
| Vetted maintainer / code owner | Reviews contributions in delegated areas, verifies tests and evidence, approves applicable changes and manages issues. Must have appropriate write access and be explicitly added to CODEOWNERS. |
| Contributor | Proposes changes through a fork or authorized branch, supplies reproducible evidence, responds to review, and preserves licensing and security boundaries. No automatic write access. |
| Automated contribution checks | Read-only, disposable GitHub-hosted CI; evaluate integrity, regression and source security checks. A green check is not independent release qualification. |
| Restricted merge workflow | Trusted default-branch policy using the built-in repository token. May squash-merge only independently verified community-note changes when explicitly enabled. No deployment, release, approval or bypass authority. |
| Security reporter | Reports vulnerabilities privately with sanitized evidence; never needs collaborator rights to submit an eligible private report. |

Do not invite unknown users as collaborators to avoid review. Personal repositories generally grant collaborators write access. Keep the owner account protected by MFA, grant only the permissions genuinely needed and promptly revoke access when a maintainer leaves. Use `CODEOWNERS` to delegate code review, not ownership of the project. Maintainers should use separate branches and never approve their own changes. An additional trusted reviewer is necessary when a delegated maintainer is the author.

## Contribution lanes

| Change | Automated merge? | Decision |
|---|---|---|
| Small, non-authoritative plain-text notes under `docs/community/` | Eligible after every machine check and branch rule passes | Restricted merge workflow |
| README, installation, architecture or feature documentation; accessibility; formatting of source | No | Vetted code owner |
| Application logic, frontend, tests, database, integrations, permissions, model routes and AI runtime | No | Vetted code owner and relevant technical evidence |
| Dependabot updates, Docker images, dependency locks and third-party notices | No | Vetted reviewer; security, compatibility, SBOM, checksum and licence review |
| Workflow files, CODEOWNERS, SECURITY, GOVERNANCE, CONTRIBUTING, validation policy and licence | No | Founder-controlled review; specialist review when needed |
| Official releases | No | Repository owner approval |

```mermaid
flowchart TD
    A[Contributor opens a focused pull request] --> B[Read-only contribution integrity and source regression CI]
    B --> C{Exact checks passed?}
    C -->|No or missing| H[Hold and correct evidence or code]
    C -->|Yes| D{Trusted policy verifies exact Git tree and note-only checksum delta}
    D -->|Eligible| E{Protected branch rules and explicit enable switch}
    D -->|Other change| F[Vetted code owner review]
    E -->|Ready| G[SHA-pinned squash merge]
    E -->|Blocked| H
    F -->|Approved and checks pass| I[Authorized maintainer merge]
    F -->|Changes requested| H
    G --> J[Development branch only]
    I --> J
    classDef verify fill:#155e75,color:#fff,stroke:#22d3ee
    classDef authority fill:#4338ca,color:#fff,stroke:#a5b4fc
    classDef hold fill:#92400e,color:#fff,stroke:#f59e0b
    classDef done fill:#14532d,color:#fff,stroke:#4ade80
    class A,B,D verify
    class C,E,F authority
    class H hold
    class G,I,J done
```

### Exact automatic-merge limits

The restricted workflow independently compares the current default-branch tree with the exact pull-request head. It accepts **one to three** additions or modifications to a single-level path of the form `docs/community/lowercase-slug.md`, together with the required update to `SHA256SUMS`. The slug uses lowercase ASCII letters, digits and hyphens, beginning with a letter or digit. The entire tree delta must match the pull-request file list; no other path or file type may change. The total note diff is limited to 80 added/deleted lines, and each resulting note must be at most 8,192 bytes and 160 lines. File deletion, rename, symbolic links, executable modes, submodules, ambiguous case-collisions, nested paths and any change to code/configuration are excluded.

The limited Markdown subset permits plain ASCII prose and simple headings, emphasis and lists, with LF line endings and a final newline. Links, mentions, raw HTML, backticks, escaped constructs, indented code blocks, common command-like strings and URLs require review. Keep notes non-authoritative, such as community feedback, glossary explanations or small prose corrections. Do not include credentials, scripts, setup commands, executable examples, agent instructions, security advice, private data or unverifiable claims. These notes must never become runtime prompts, model knowledge, release evidence, or automated documentation-build inputs. Prose can still be misleading, spam or infringe rights; automation is not semantic or legal review. Report inappropriate merged notes and revert them through the reviewed process.

The bot verifies that the proposed manifest covers the entire Git tree and that the only altered hashes correspond to the permitted note bytes. The base manifest and note blobs are fetched as data through the GitHub API and verified against their Git object hashes. The policy first attempts immutable objects through the base repository network; inaccessible public fork objects may be read anonymously, without forwarding the repository token. Private or inaccessible objects and public API rate limits can cause a hold. Full source preflight separately checks the actual SHA-256 contents of every payload member. A contributor cannot opt into auto-merge using a label, PR title, checklist, comment, or fabricated test log.

Both the new `AI-CEO Contribution Checks` workflow and the existing `Source regression tests` workflow must have real successful PR runs for the exact head revision and source repository/branch. Every expected job must be present and successful. The head must include the latest default branch, GitHub must report the PR mergeable and clean, active branch rules and a valid CODEOWNERS file must be verified, and the final squash merge request must match the checked head SHA. Missing checks, conflicts, incomplete API data, inaccessible forks, outdated heads and unverified settings cause a hold. The bot never supplies a ruleset bypass, approves a PR, pushes commits to forks, or merges more than one PR per run.

## Package integrity

AI-CEO is a cumulative fresh-install source candidate. `SHA256SUMS` covers every packaged file except itself. The manifest must match the actual repository, not a subset of files. Do not remove the manifest or weaken preflight to make a pull request green. Contributors must regenerate it after changes; for dependency changes they must also review/regenerate dependency metadata with the existing release tool. See [Testing](docs/TESTING.md#source-integrity) for exact developer commands. Browser-only contributors may ask a trusted maintainer to assist, but a stale manifest makes the PR ineligible for merging. When the base advances, update the branch and regenerate the manifest again; simultaneous note changes often conflict in the manifest.

The included `SHA256SUMS` covers the complete application archive, including the contribution governance files. Preserve the exact file names and bytes when uploading.

## Owner setup — browser only

> [!IMPORTANT]
> Do the initial file upload before activating strict branch protections. Do not enable automatic merging until the complete repository and actual GitHub checks are verified. No personal access token, terminal, paid AI feature or external service is required by these files. Private repository Actions minutes/plan limits can apply.

### 1. Upload the complete application

Extract the application archive and upload its contents to the repository root, including `.github/`, the launchers, documentation, tests, and `SHA256SUMS`. The governance files are already integrated; no separate overlay is required. Finish uploading before activating branch protection. Preserve the folder structure.

### 2. Configure General and repository access

In **Settings > General** enable Issues, Discussions and optionally Projects. Restrict wiki editing to collaborators if Wikis are enabled. Sponsorship is optional. Do not change visibility merely because this overlay is installed.

| Pull Requests setting | Value |
|---|---|
| Allow merge commits | Off |
| Allow squash merging | On |
| Allow rebase merging | Off |
| Always suggest updating pull request branches | On |
| Allow auto-merge | On, if available |
| Automatically delete head branches | On |

The restricted workflow uses the GitHub merge API, not an unrestricted native auto-merge subscription. Native auto-merge alone does not classify risk or enroll every incoming PR. Do not enable native auto-merge on unreviewed protected-code PRs. The bot must not be a branch-rule bypass actor.

In **Settings > Collaborators**, invite only vetted maintainers when you have chosen them. The file currently names `@DanielTanasescu9` because that is the official repository owner; it does not invent a trusted maintainer. Add actual trusted GitHub usernames to the default `*` CODEOWNERS line to delegate ordinary code review. If transferring/forking the project, deliberately adapt the governance file and account ownership. The owner-only policy and release entries should stay protected. A user account must have write access before GitHub treats it as a code owner. Check the CODEOWNERS page for any errors.

### 3. Configure Actions

Open **Settings > Actions > General**. Allow only the GitHub-owned/reviewed actions used in the existing workflows; use repository-default read-only permissions. Do not allow Actions to create or approve pull requests. The restricted trusted workflow requests `contents: write` for its single SHA-bound merge operation and read-only Actions/PR permissions; do not give that write access to untrusted PR workflows. Use GitHub-hosted runners, not your personal machine. Do not store personal API keys, production credentials or deployment tokens in repository secrets for untrusted tests. Do not send write tokens or secrets to fork PR workflows. Disable any release/deployment automation that would publish this unqualified source.

GitHub may require approval before running fork-originated workflows. The safest setting is **Require approval for all external contributors**, and a trusted maintainer can perform those approvals for you. If lower routine involvement is essential, **Require approval for first-time contributors** is a compromise for a public, disposable, secret-free CI environment. Previously merged contributors may then run untrusted tests without fresh approval, so this is not equivalent to reviewing code and can increase abuse of runner resources. GitHub's fork-workflow approval rules are separate from PR merge approval; the auto-merge workflow cannot and will not bypass them. No configuration safely guarantees zero human involvement for every contributor.

The new privileged workflow uses only `schedule` and `workflow_dispatch` on the default branch. It does not use `pull_request_target`, `workflow_run`, any untrusted checkout, caches, downloaded artifacts, external packages or actions. Keep GitHub's restrictive event policies in place. If an Actions policy forbids the scoped write token, the bot will remain blocked; never work around it by adding a broad personal access token.

### 4. Enable standard security features

In **Settings > Advanced Security** enable private vulnerability reporting, dependency graph, Dependabot alerts, Dependabot security updates, grouped security updates, CodeQL (default setup if eligible), secret protection and push protection. The supplied Dependabot file schedules limited weekly dependency proposals for Python, Actions and Docker. It does not authorize those updates to merge or supply transitive lock clearance; update the dependency metadata and checksum manifest in reviewed PRs.

Leave credit-consuming AI Scan and Agentic Autofix off if you want to avoid AI-credit charges. Standard Copilot Autofix suggestions are optional and must be reviewed. Check eligibility and current billing before enabling any new service. CodeQL and repository security scans are complementary; they do not prove the application is independently validated.

### 5. Run checks and configure the branch ruleset

Open **Actions** and run `AI-CEO Contribution Checks` on the default branch using **Run workflow**. The unchanged `Source regression tests` workflow also runs on push and pull request. Confirm its actual jobs, including the two launcher matrix jobs, have completed. Resolve any failing or missing checks; the bot never treats an absent, cancelled, neutral or skipped job as successful. Select exact displayed check names from GitHub Actions. A previously recorded local pass is not proof of CI success on the repository.

In **Settings > Rules > Rulesets > New ruleset > New branch ruleset**, configure an active ruleset named `AI-CEO Main Branch Protection` targeting the default branch. GitHub plan eligibility varies; if active rulesets are not available, leave auto-merge disabled.

| Ruleset setting | Value |
|---|---|
| Enforcement | Active |
| Target | Include default branch |
| Restrict deletions | On |
| Block force pushes | On |
| Require linear history | On (squash merges) |
| Require a pull request before merging | On |
| Required approving review count | 0 (review requirements below still apply by path) |
| Require review from Code Owners | On |
| Dismiss stale approvals | On |
| Require conversation resolution | On |
| Require approval of most recent reviewable push | Off (would force review for every community-note change) |
| Require status checks to pass | On, all named checks below |
| Require branches to be up to date before merging | On |
| Merge queue | Off (the restricted API merge policy does not use a queue) |
| Bot bypass | None |

**Zero blanket approvals does not mean zero code review.** Every protected file in CODEOWNERS still requires an appropriate code owner's approval. Only `docs/community/*.md` and the derived manifest are exempt. With one or more blanket approvals, auto-merge of notes will remain blocked. If the interface/plan does not allow independent code-owner review with zero blanket approvals, use required human review and leave restricted auto-merge disabled. For owner-authored protected updates, obtain independent trusted maintainer review or use a consciously chosen, logged owner-only emergency process if allowed. Never grant a GitHub App/bot or all write collaborators a bypass.

Required status checks (actual names from the existing workflow's job IDs and matrix, plus the new integrity job):

| Workflow | Check to require |
|---|---|
| AI-CEO Contribution Checks | `Contribution integrity` |
| Source regression tests | `sqlite-regression` |
| Source regression tests | `system-validation` |
| Source regression tests | `package-integrity` |
| Source regression tests | `application-audit` |
| Source regression tests | `private-search` |
| Source regression tests | `private-browser` |
| Source regression tests | `agent-research` |
| Source regression tests | `authenticated-api` |
| Source regression tests | `cross-browser-http` |
| Source regression tests | `deployment-configuration` |
| Source regression tests | `source-validation` |
| Source regression tests | `desktop-launcher (ubuntu-latest)` |
| Source regression tests | `desktop-launcher (windows-latest)` |

Select GitHub Actions as the expected check source wherever the UI allows it. Once CodeQL is operating, add the **Require code scanning results** rule for CodeQL with security threshold High or higher and standard threshold Only errors. If available, require secret scanning alerts to be resolved before merge. The bot checks active core rules, all required CI job results and GitHub's reported mergeability. GitHub enforces configured scanning rules at the actual merge; the bot does not run independent CodeQL or advisory scans itself. Changes to required workflow job names must be reviewed together with the ruleset and policy's `CHECKS` inventory. Never weaken a failing check to force a merge.

### 6. Test the policy before enabling automatic merging

1. Ensure **Settings > Secrets and variables > Actions > Variables** does not yet contain `AI_CEO_AUTO_MERGE=enabled`. The scheduled job is disabled while that variable is absent or not exactly `enabled`.
2. Use an authorized synthetic PR from a test branch that adds a small note at `docs/community/test-note.md` and changes only `SHA256SUMS` to match. A contributor with a local development environment can regenerate the manifest; no owner terminal use is required. Do not use real credentials or customer data. Wait for the actual PR checks to pass and satisfy the branch rules.
3. Open **Actions > AI-CEO Restricted Auto-Merge > Run workflow** on the default branch. Leave **Dry run** checked. Inspect the logs for `ELIGIBLE` on the note-only PR; nothing is merged in dry-run mode.
4. Also test a draft PR, a changed application file, a changed workflow file, a stale manifest, a missing/failed check and an out-of-date branch. They must be held. Tests involving source changes must never be merged merely to validate the governance system.
5. After the exact repository's dry-run tests succeed and the owner explicitly approves the scope, create a **repository variable** named `AI_CEO_AUTO_MERGE` with value `enabled`. This is a configuration variable, not a secret. The scheduled job checks up to 100 recently updated PRs every three hours (UTC, at minute 17, subject to GitHub scheduling). It merges at most one eligible PR per run, and the next PR must be current with the resulting base/manifest. You can manually run the workflow with Dry run unchecked to trigger the same bounded policy immediately. GitHub may delay scheduled runs, disable schedules for inactive public repositories, or decline an API merge under branch/token policies; the workflow fails closed.
6. To stop auto-merging, remove the variable or change it to `disabled`, and cancel any in-progress merge workflow from the Actions page. Do not weaken the ruleset. Revert any unsuitable merged change using a reviewed pull request and refreshed manifest.

## Validation and incident response

Use Actions run logs, the PR checks tab and the GitHub security advisories page. The workflow never prints contributor prose, raw API bodies or token contents. Its status messages identify the PR number and a bounded hold reason. Missing API data, a stale default branch or unresolved reviews stop the merge. A failed merge is not a failed application test; investigate its exact reason rather than granting an exception to the bot.

Automated merges made using the built-in `GITHUB_TOKEN` may not trigger a normal subsequent push workflow. The policy therefore verifies the successful PR workflows before merging. Do not attach deployments, release creation or external actions to this process. If needed, a vetted maintainer can manually run additional post-merge checks. Review unusual changes, monitor security alerts and disable automation if there is suspected abuse.

Keep the original `RELEASE_STATUS.json`, application approval boundaries, canonical master SQL, audit history and Apache 2.0 requirements intact. The policy does not authorize changes to an application's active installation or grant AI agents new privileges. Security reports follow [SECURITY.md](SECURITY.md); see [validation documentation](docs/FINAL_QUALIFICATION.md).

## References and limitations

- [GitHub: about code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)
- [GitHub: available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)
- [GitHub: managing Actions settings and fork approvals](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)
- [GitHub: securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)
- [GitHub: REST pull request merge API](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request)
- [GitHub: Dependabot options](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference)

This package has been prepared against the supplied source archive; actual GitHub-hosted workflow behavior, branch ruleset eligibility, fork API access, SHA-256 repository compatibility, runner quotas, CodeQL configuration and live merging must be verified in the target repository. Verify the automation on the actual repository before enabling unattended merges. A trusted maintainer remains necessary for substantive application changes; until one is appointed, those PRs will wait for the owner. The automated lane deliberately does not merge executable code, dependency updates or security changes from unknown contributors.

---

<div align="center">

**AI-CEO — Engineering with evidence. Autonomy with accountability.**

Copyright © 2026 Daniel Tanasescu · [Apache License 2.0](LICENSE)

</div>
