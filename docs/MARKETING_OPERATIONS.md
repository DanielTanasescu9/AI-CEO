# Marketing Operations

## Working functionality

Owner-scoped marketing dashboard, campaign briefs and approved/rejected/withdrawn campaign states; immutable-in-place owner-created editorial drafts with headline, copy, SEO title/description, target keyword, original-rights and claim-source declaration; separate campaign and content review with SHA-256 digest and explicit truthful-content, rights and consent attestations; planned channel and date fields; owner-entered campaign budgets in exact currency minor units; source-labelled manual performance observations; idempotent request keys; workspace authority and session CSRF; revision checks; chained local audit receipts; company isolation. Fresh-install canonical PostgreSQL SQL is generated from 177 SQLAlchemy models, not a series of migrations.

## Deliberate safety/qualification boundaries

No marketing recipients are derived from CRM. There is NO campaign SMTP, no newsletter sender, no automatic social, blog or SEO publication, no live channel scheduler, no analytics pixel/tracker, no provider connectors, and no conversion tracking by external parties. Approved items authorize only internal planning. All dates remain plans. Impressions, clicks and conversions are manually entered, source-labelled, and explicitly unverified; raw observations must not be summed across potentially overlapping providers/time periods. No inference of verified marketing attribution, real revenue or ROI; budget plans do not reserve or spend funds. A user who publishes content on an external platform remains responsible for consent, disclosures, permission and legal review there. Owner attestation cannot certify real-world consent or copyright compliance. Withdrawing a record does not retract manually posted external content. this module implements bounded internal planning and measurement, NOT the originally envisioned live channel scheduling, attribution pipeline or automatic optimization.

## Developer checks

Run `PYTHONPATH=.:aiceo_p0 pytest -q tests/test_milestone50_marketing_operations.py` and `node --check static/app.js`. Build the complete greenfield SQL by `python -m aiceo.master_sql` before bundling, then `python -m aiceo.master_sql` and `ensure_matching()` for deterministic verification. the current-version assertions are updated to the 177-table the schema; history/evidence from the is retained. Never claim past standalone the schema counts are the schema.

## Operational considerations

Independent PostgreSQL multi-host concurrency, real-browser end-to-end/keyboard/accessibility validation, malicious administrator audit tampering, automatic measured external publication and withdrawal, channel/provider compliance, paid spend settlement, privacy/consent law, real attribution, event deduplication, load, backups/recovery and penetration tests require external qualification.
