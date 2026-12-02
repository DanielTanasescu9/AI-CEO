# AI-CEO — Opportunity Discovery

Implemented development capability; target-environment and independent market validation remain open. **Release:** v0.43.0. **Fresh schema:** `0043` (139 SQLAlchemy-mapped tables). **Foundation:** cumulative Milestones 0–42, especially the Research, the Objective/KR, the Portfolio, the canonical cost separation and the Corporate Strategy.

## What the module actually does

Opportunity Discovery provides an **owner-controlled, company-scoped, evidence-labelled opportunity register**. An opportunity contains a falsifiable owner hypothesis about a customer segment, competitive positioning, technical feasibility and risk; references a real, *existing* active company Objective/KR and one research-type project with a canonical Portfolio plan and assigned resource; and stores 1–16 categorized source signals (demand, competition or technical). Evidence can be:

- `owner_attestation`: an explicitly labelled owner claim, never independent truth.
- `unknown`: an unresolved question, not a positive observation.
- `public_capture`: an actual locally executed  `research.fetch` request and verified original KnowledgeDocument/SourceVersion receipt. Stored document hashes and local capture linkage are verified and the source's trust/quarantine state is surfaced. **This is integrity evidence, not proof the article is true or that actual customers have demand.**
- `source_artifact`: a real stored artifact linked to the research project with content-addressed SHA-256 and length checked against current bytes. This does **not** independently verify its author, interview respondents or claims.

Every observation snapshots actual existing Objective/KR quality, the Portfolio plan, its accountable owner, project allocations, dependencies, risks, model budget/spend/holds and relevant optional approved Corporate Strategy. The program checks canonical full Objective and Portfolio receipt chains before creating or reviewing a snapshot. Contradictions, expired critical claims, unavailable sources, critical unresolved risk, missing resource allocations, stale/unknown objective measurements, obstructed dependencies, unsettled model holds, and model cap overruns **block the affected review**. Unverified demand remains marked unknown and must never be sold as a proved fact.

## Alternatives, approvals, and executable boundaries

Each case offers **two deterministic experiment proposals**: `desk` source inventory (zero conditional external/model cap) and `field` owner-managed manual survey/interviews/prototype study, using the explicitly entered maximum model exposure and maximum owner-reported external cost. Each alternative shows its assumptions, evidence quality, risk/scoring basis, target positive-signal rate, minimum sample, study window and blocking constraints. The scores are heuristic comparisons, **not demand estimates, revenue forecasts, statistical significance or independent customer verification**.

The owner must explicitly approve the *exact current* source SHA-256, hypothesis revision and selected option digest. This creates a frozen, versioned experiment authorization record and company audit receipt. It **does not** reserve the amount from the canonical AI model budget; authorize model jobs, tools or provider requests; spend or approve a company Finance expense; communicate with customers; buy advertising; publish a page; alter other systems; or make a real-world commercial claim. If actual research/model work is required, the owner must use the existing independent authorization and settlement paths. The proposal's cost ceiling is **conditional on the owner's separate authorization**, not a technical spending stop for external actions outside AI-CEO.

Only one active, reviewed experiment per case/wave is allowed. The owner may report bounded positive counts and sample size with original research/artifact IDs or an explicit owner attestation, event date, note and owner-asserted external spend. Reporting revalidates the frozen experiment, current underlying sources and Portfolio structure, cap and timing, compares the **actual current canonical company Objective/KR progress** with the stored baseline, and displays the **project-wide** canonical model-spend change as un-attributed. Public research captures and stored artifacts submitted as *new* outcome evidence must postdate the experiment approval; an artifact metadata record with identical bytes to a preapproval artifact is also rejected as a new result. Preapproval material remains permissible as initial hypothesis input, and even a genuinely new local artifact is not independent proof of a study. It will never claim the experiment caused an improvement or that respondent independence is verified. Reporting closes that wave; identical or changed replay is rejected. An owner may instead withdraw an unreported experiment; that does not cancel separately running native jobs or reverse any payment. Replanning creates a new wave, retains previous experiments and results unchanged, and forces fresh source review.

## API routes

All paths start at `/api/companies/{workspace_id}/opportunities` and require authenticated **current selected-company owner**, exact `X-Workspace-ID`, current `X-Workspace-Revision` and `X-CSRF-Token` for writes. Paths with `{case_id}`/`{experiment_id}` accept canonical UUIDs only. Request bodies are strictly typed and disallow unknown keys.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Company-scoped bounded opportunity register |
| `GET` | `/history` | Verify and inspect owner-scoped receipt chain |
| `POST` | `/cases` | Idempotent new hypothesis plus current evidence snapshot |
| `GET` | `/cases/{case_id}` | Verified case, alternatives, experiments and outcomes |
| `POST` | `/cases/{case_id}/observe` | Revision-bound refresh of an unreviewed case's sources |
| `POST` | `/cases/{case_id}/review` | Reject or owner-authorize an exact experiment choice |
| `POST` | `/cases/{case_id}/experiments/{experiment_id}/report` | Actual owner-labelled study counts and KPI comparison |
| `POST` | `/cases/{case_id}/experiments/{experiment_id}/withdraw` | Close an unreported reviewed experiment |
| `POST` | `/cases/{case_id}/replan` | New observation wave without replaying old records |

Create body: `request_key`, `title`, `segment`, `problem`, `hypothesis`, `value_proposition`, `competitive_landscape`, `technical_feasibility`, `risk_level`, `objective_id`, `project_id`, optional `strategy_cycle_id`, `signals[]` and `validation`. A signal has `signal_key`, `fact_key`, `category`, `statement`, `assertion`, `source_kind`, `critical`, `observed_on` (date), `freshness_days` and original source UUIDs when required. `validation` contains `method` (`owner_managed_interviews`, `owner_managed_prototype` or `owner_managed_survey`), detailed `protocol`, `metric`, `target_rate_bps`, `min_sample`, `duration_days`, conditional `max_model_exposure_micro`, `max_external_expense_minor` and `external_currency`.

Review body: `revision`, `source_digest`, `decision` (`approve` or `reject`), `option_id` and `option_digest` for approvals. Report body: `revision`, `plan_digest`, `sample_size`, `positive_signals`, `observed_on`, `source_kind`, original research/artifact UUID when relevant, `external_expense_minor` and a descriptive `note`. Changes are optimistic-versioned; source changes require re-observation and a new owner review.

## Quick-start and validation

Create a fresh AI-CEO instance or run the canonical Alembic upgrade normally; fresh SQLite schema reaches revision `0043` without importing any external business data. Sign in as a company owner; activate a measurable company Objective/KR, create a research project with canonical budget, and give it an actionable Portfolio plan and an assigned active owner allocation. Navigate to **Opportunity Discovery**. Create and inspect an opportunity, including explicit unknowns and sources; compare desk/field plans; approve an exact option; separately conduct any allowed research; enter observed study counts and review KPI deltas; withdraw or replan as appropriate. All original 42 services and historical data persist in the cumulative application.

Local validation commands:

```bash
python -m pytest -q tests/test_milestone43_opportunities.py
node --check static/app.js
node tests/milestone43_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone43_http_smoke.py
PYTHONPATH=.:tests python tests/milestone43_regression_runner.py
```

The full `./run_tests.sh` remains available, running each Python test module in a separate interpreter to avoid the inherited teardown hang. `evidence/milestone43_verification.json`, `evidence/milestone43/regression_summary.json`, per-module logs and the three-process `http_verification.json` hold actual completed results. The HTTP fixture uses a disposable, freshly installed SQLite database, real independent Uvicorn processes and synthetic owner-entered KPI data; the frontend checks use a simulated JavaScript DOM/HTTP harness, **not** a real browser.

## Scope and testing

Finite company quotas, source/receipt hashes and strict owner scoping protect local integrity; a privileged database administrator can still rewrite records and hash heads. Model cost attribution remains project-wide only. External spend is owner-asserted and separate from the canonical the internal Finance register. No real customer panel, demand study, independent participants, market source fact checker, real provider/model benchmark, paid advertising, sales campaign, real-browser accessibility, multi-host PostgreSQL concurrency, penetration/security/privacy audit, hardened isolation, scale/load test, or production backup/deployment acceptance has been performed by . The added decision records are not a system of record for regulated financial transactions or independent market research.  **Market Intelligence** is the next planned development milestone.
