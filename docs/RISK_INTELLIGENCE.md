# AI-CEO — Risk Intelligence

AI-CEO uses **one canonical complete fresh-install PostgreSQL SQL document** without a migration chain.

## Functional scope and boundaries

Risk Intelligence is a selected-company, **owner-reviewed risk register** with ordinal likelihood (1–5), ordinal impact (1–5), bounded synthetic stress cases, advisory mitigation proposals, manually evaluated early-warning signals and internally audited owner acknowledgement. Risks can be linked to four exact source types: an explicitly unverified owner assumption, a current canonical Portfolio risk, a the corporate Finance budget, or canonical Project AI-model budget counters. Portfolio and Finance source audit chains are inspected before using their current records. Portfolio severity and the latest lifecycle decision are also matched to their original creation/review receipts; descriptive owner-entered title/note fields are not independently published or notarized. Model budget counters use the existing reserved/settled spending authority; this module neither creates a cost reservation nor reconciles live external invoices.

The risk score is `likelihood × impact` (1–25). Labels: low 1–4, medium 5–9, high 10–16, critical 17–25. **These numbers are ordinal owner estimates**, not calibrated loss probabilities, actuarial loss severity, or an external risk-ranking standard. A synthetic scenario shifts likelihood/impact by at most ±2 each (clamped to 1–5) and applies an owner-assumed reduction of 0–8000 basis points to the stressed ordinal score. This is bounded illustrative arithmetic, **not an empirically validated simulation**. The baseline and stressed scores, explicit assumptions, source digest, and calculation result are stored with protected audit receipts.

Mitigation plans are **advisory only**: manual review, pause recommendation, budget check, security review, supplier backup, and enhanced monitoring. They require an active reviewed case and an approved current-source scenario, and are themselves separately reviewed. Their approval does **not** pause a worker, change a Finance/project budget, grant a capability, execute actions, contact customers, spend money, transfer funds, employ staff or override hard policy. Any effect must be performed separately via the existing responsible subsystem and its authorization.

## Early warning and owner acknowledgement

Owners deliberately select **Evaluate** on an active risk. There is **no automatic background monitoring, polling, alert delivery, PagerDuty/email/Slack/voice integration, or external escalation**. A current Finance/model budget reading at or below the owner's `warning_available_bps` threshold (default 2000, i.e. 20% of original authority) creates an internal warning. Zero available capacity, or available capacity at/below half the threshold, is classified critical. Canonical Portfolio risks are flagged if currently high/critical and open, or escalated. Unknown owner assumptions never generate fictitious measured signals. The UI displays current source status, changed source warnings, warning severity, and bounded review history.

Open internal escalations require an explicit owner acknowledgement, which is **not** remediation. Closing an active case is blocked while any alert is unacknowledged, **and** blocked if the current canonical source still triggers the alert. For an owner-assumption case, closure requires an explicit unknowns acknowledgement. HTTP idempotency keys prevent duplicate registration/reporting; an already-open duplicate observation is not multiplied. Every owner review is tied to exact source or assessment digests, record revisions, role, company selection and CSRF.

## Data, provenance, isolation, and integrity

Five new company-scoped SQLAlchemy tables are present: `risk_cases`, `risk_scenarios`, `risk_mitigations`, `risk_warnings`, and `risk_receipts`, plus risk receipt-head/revision fields on the original Workspace table. New company owners create a private register without importing old data. Requests require current owner authority, current selected-company scope and CSRF on mutation. IDs are canonical UUIDs, input length and record count are bounded, unexpected fields are rejected, and original source snapshots and owner decision receipts are SHA-256 anchored. A company audit chain is checked on every risk read/mutation. Corrupted case, scenario assumptions, mitigation plan, warning observation, lifecycle or audit head fails closed. Such an **internal hash chain is not independent notarization** and cannot protect against a malicious DBA rewriting the entire database and all receipts.

Fresh-install master SQL: `database/AI_CEO_MASTER_DATABASE.sql`, **158 total tables**, generated deterministically by `python -m aiceo.master_sql` from complete models. `python -m aiceo.initdb` initializes only an empty PostgreSQL database or a disposable SQLite development database; partially populated/incompatible databases are rejected without an upgrade. Historical Alembic notes in archived milestone records are superseded documentation. Run the current master SQL **only once on an empty database**, never over a running deployment.

## API summary

Authenticated owner endpoints under `/api/companies/{company_uuid}/risk-intelligence`:

| Method/path | Function |
|---|---|
| `GET /`, `GET /history`, `GET /cases/{id}` | Company-scoped register, original source freshness, full review state, bounded audit history |
| `POST /cases`, `POST /cases/{id}/review` | Register one source-bound hypothesis and approve/reject exact evidence |
| `POST /cases/{id}/scenarios`, `POST /scenarios/{id}/review` | Compute and freeze a deterministic ordinal scenario, then review exact assumptions and assessment |
| `POST /cases/{id}/mitigations`, `POST /mitigations/{id}/review` | Create/review advisory plans only |
| `POST /cases/{id}/evaluate` | Owner-triggered check of current canonical source, persist internal warning/observation |
| `POST /warnings/{id}/acknowledge`, `POST /cases/{id}/close` | Receipt-bound acknowledgement and safe case close with current recovery check |

## Local verification and actual limits

Execute the focused checks from the application root:

```bash
PYTHONPATH=.:tests python -m pytest -q tests/test_milestone47_risk_intelligence.py
node --check static/app.js
node tests/milestone47_ui_checks.mjs
PYTHONPATH=.:tests python tests/milestone47_http_smoke.py
python tests/milestone47_regression_runner.py
```

The final cumulative local runner passed **74 Python modules / 2,309 tests, including 20 new Risk Intelligence cases, with zero failures/errors/skips**, **19 mocked frontend checkers / 323 assertions**, JavaScript syntax and Python compilation. The three-process localhost HTTP test uses one disposable fresh SQLite database and synthetic actual the Finance record transitions; it never contacts a payment or model provider. It demonstrates persistence, idempotency, exact role/CSRF checks, manual alert acknowledgement, recovery evaluation and **unchanged canonical AI spending**. Evidence is stored in `evidence/milestone47/http_smoke_result.json`, `evidence/milestone47/module_logs`, `evidence/milestone47/regression_summary.json`, and `evidence/milestone47_verification.json`. UI tests use a mocked DOM; they are not real browser/accessibility audits. This is a risk **advisory** view, not an always-on global risk-control or compliance automation platform.

**Outstanding production gates:** fresh live PostgreSQL installation, multi-host concurrency, real interactive browser and accessibility, worker/load stress, external source authenticity, real-world mitigation and alert integrations, targeted pen testing, cryptographically independent audit notarization, data retention/privacy, backup/restore and disaster recovery, Docker/live model accounting and actual risk-outcome calibration. No proof of regulatory or financial compliance is claimed.

**Next: Product and Innovation.** Preserve all source authority, authentication, company isolation and spending controls, and the original 47 historical evidence.
