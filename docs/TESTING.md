# Testing AI-CEO

Run tests with disposable databases, synthetic accounts and no production credentials. Keep original test evidence separate from newly executed results. A successful source check is not independent validation of a deployed service.

## Local checks

```bash
python -m pip install -r requirements-test.txt
python -m aiceo.master_sql
node --check static/app.js
python -m pytest -q tests/desktop_launch_checks.py
python tests/test_contribution_governance_policy.py
bash run_tests.sh
```

Use the existing test suites and GitHub Actions for API, agent, security, database and browser checks. Real integrations require appropriately authorized test infrastructure and configured credentials; never use customer data. A skipped or unexecuted test is not a pass.

## Source integrity

After changing dependencies, regenerate direct dependency metadata. After all file changes are complete, regenerate the manifest and run preflight:

```bash
python -m aiceo.release_candidate metadata
python -m aiceo.release_candidate manifest
python -m aiceo.release_candidate preflight
```

The manifest is an integrity inventory, not a cryptographic signature or an authorization to deploy. Original evidence in `evidence/` and internal test identifiers retain their original names for reproducibility. Do not edit historical results to make them appear current.
