#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Run separately to avoid a known combined-process teardown stall.
export PYTHONPATH="$PWD:$PWD/tests${PYTHONPATH:+:$PYTHONPATH}"
for test_file in tests/test_app.py tests/test_milestone2.py tests/test_milestone3.py tests/test_milestone4.py tests/test_milestone5.py tests/test_milestone6.py tests/test_milestone7.py tests/test_milestone8.py tests/test_milestone9.py tests/test_milestone10.py tests/test_milestone11.py tests/test_milestone12.py tests/test_milestone13.py tests/test_milestone14.py tests/test_milestone15.py tests/test_milestone16.py tests/test_milestone17.py tests/test_milestone18.py tests/test_milestone19.py tests/test_milestone20.py tests/test_milestone21.py tests/test_milestone22.py tests/test_milestone23.py tests/test_milestone24.py tests/test_milestone25.py tests/test_milestone26.py tests/test_milestone27.py tests/test_milestone28.py tests/test_milestone29.py tests/test_milestone29_ingress.py tests/test_milestone29_notifications.py tests/test_milestone29_remediation.py tests/test_milestone30_time.py tests/test_milestone30_admission.py tests/test_milestone30_api.py tests/test_milestone30.py tests/test_milestone30_clock_integration.py tests/test_milestone31_rules.py tests/test_milestone31_sources.py tests/test_milestone31_origins.py tests/test_milestone31_api.py tests/test_milestone31.py tests/test_milestone31_lifecycle.py tests/test_milestone31_cascades.py tests/test_milestone32_sources.py tests/test_milestone32_playbooks.py tests/test_milestone32_origins.py tests/test_milestone32_api.py tests/test_milestone32_lifecycle.py tests/test_milestone32_audit.py tests/test_milestone33_auth.py tests/test_milestone33_isolation.py tests/test_milestone33_authority.py tests/test_milestone33_dispatch.py tests/test_milestone33_companies.py tests/test_milestone33_export.py tests/test_milestone33_ui_api.py tests/test_milestone34_organization.py tests/test_milestone35_workforce.py tests/test_milestone36_human_workforce.py tests/test_milestone37_objectives.py tests/test_milestone38_portfolio.py tests/test_milestone39_intelligence.py tests/test_milestone40_finance.py tests/test_milestone41_executive.py tests/test_milestone42_strategy.py tests/test_milestone43_opportunities.py tests/test_milestone44_market.py tests/test_milestone45_financial_intelligence.py tests/test_milestone46_business_intelligence.py tests/test_milestone46_market_reporting.py tests/test_milestone46_cross_company.py tests/test_milestone46_model_cost.py tests/test_milestone47_risk_intelligence.py tests/test_milestone48_product_innovation.py tests/test_milestone49_sales_operations.py tests/test_milestone50_marketing_operations.py tests/test_milestone51_customer_operations.py tests/test_milestone52_recruitment.py tests/test_milestone53_interview.py tests/test_milestone54_executive_reporting.py tests/test_milestone55_organizational_optimization.py tests/test_milestone56_governance.py tests/test_milestone57_independent_verification.py tests/test_milestone58_security_qualification.py tests/test_milestone59_performance.py tests/test_milestone60_installer.py tests/test_milestone61_local_first.py; do
  python -m pytest -q "$test_file"
done
PYTHONPATH="$PWD/foundation_contracts${PYTHONPATH:+:$PYTHONPATH}" python -m pytest -q foundation_contracts/tests
node --check static/app.js
node tests/milestone29_ui_checks.mjs
node tests/milestone30_ui_checks.mjs
node tests/milestone31_ui_checks.mjs
node tests/milestone32_ui_checks.mjs
node tests/milestone33_ui_checks.mjs
node tests/milestone34_ui_checks.mjs
node tests/milestone35_ui_checks.mjs
node tests/milestone36_ui_checks.mjs
node tests/milestone37_ui_checks.mjs
node tests/milestone38_ui_checks.mjs
node tests/milestone39_ui_checks.mjs
node tests/milestone40_ui_checks.mjs
node tests/milestone41_ui_checks.mjs
node tests/milestone42_ui_checks.mjs
node tests/milestone43_ui_checks.mjs
node tests/milestone44_ui_checks.mjs
node tests/milestone45_ui_checks.mjs
node tests/milestone46_ui_checks.mjs
node tests/milestone47_ui_checks.mjs
node tests/milestone48_ui_checks.mjs
node tests/milestone49_ui_checks.mjs
node tests/milestone51_ui_checks.mjs
node tests/milestone52_ui_checks.mjs
node tests/milestone53_ui_checks.mjs
node tests/milestone54_ui_checks.mjs
node tests/milestone55_ui_checks.mjs
node tests/milestone56_ui_checks.mjs
node tests/milestone57_ui_checks.mjs
node tests/milestone58_ui_checks.mjs
node tests/milestone59_ui_checks.mjs
node tests/milestone61_ui_checks.mjs
PYTHONPATH="$PWD:$PWD/tests" python tests/milestone60_http_smoke.py
python -m aiceo.security_qualification --strict-secrets
python -m compileall -q aiceo
python - <<'SQLCHECK'
from aiceo.master_sql import ensure_matching
ensure_matching()
print("Canonical fresh-install PostgreSQL schema matches source")
SQLCHECK

# Milestone 59: fixed synthetic local-only load smoke (not a production SLO).
python -m aiceo.performance_benchmark --concurrency 2 --requests-per-workload 10 > /dev/null

# Milestone 61: separate real localhost API + worker using a disposable synthetic local HTTP model.
PYTHONPATH="$PWD:$PWD/tests" python tests/milestone61_http_smoke.py

# Milestone 62: isolated executable recovery tests to avoid combined pytest teardown stalls.
python -m pytest -q tests/test_milestone62_disaster_recovery.py -k 'not retention and not postgres_cli and not pg_restore and not symlink_folders'
python -m pytest -q tests/test_milestone62_disaster_recovery.py -k 'retention or postgres_cli or pg_restore or symlink_folders'
python -m pytest -q tests/test_milestone62_pg_contract.py
python tests/milestone62_cli_smoke.py
python tests/milestone62_http_recovery_smoke.py
python tests/milestone62_ui_matrix.py

# Milestone 63-64: current benchmark and fail-closed system qualification tests.
PYTHONPATH="$PWD:$PWD/tests" python -m pytest -q tests/test_milestone63_benchmarking.py
PYTHONPATH="$PWD:$PWD/tests" python -m pytest -q tests/test_milestone64_qualification.py
PYTHONPATH="$PWD:$PWD/tests" python tests/milestone63_local_http_smoke.py
PYTHONPATH="$PWD:$PWD/tests" python tests/milestone64_http_multi_company.py
node tests/milestone63_ui_checks.mjs
# Browser rendering is a separate optional target prerequisite, never claimed
# to be full authenticated browser E2E or passed when Chromium is unavailable.
if command -v chromium >/dev/null 2>&1 || command -v chromium-browser >/dev/null 2>&1; then
  python tests/milestone64_browser_offline.py
else
  echo "Milestone 64 real Chromium offline DOM: BLOCKED, no browser binary" >&2
fi
python -m aiceo.full_system_qualification --profile core --strict-local

# Milestone 65: deterministic source-candidate, pinned dependency consistency and release hold.
PYTHONPATH="$PWD:$PWD/tests" python -m pytest -q tests/test_milestone65_release_candidate.py
python -m aiceo.release_candidate preflight
python - <<'PYRELEASE'
from aiceo.release_candidate import main
assert main(['require-release']) == 2, 'Public release gate did not fail closed'
PYRELEASE

# Milestone 66: local whole-system audit coverage. All fixtures are disposable.
PYTHONPATH="$PWD:$PWD/tests" python -m pytest -q tests/test_milestone66_audit.py
PYTHONPATH="$PWD:$PWD/tests" python tests/milestone66_route_inventory.py >/dev/null
PYTHONPATH="$PWD:$PWD/tests" python tests/milestone66_http_actors.py >/dev/null
PYTHONPATH="$PWD:$PWD/tests" python tests/milestone66_unauthenticated_census.py >/dev/null
python tests/milestone66_node_regression.py >/dev/null
python tests/milestone66_contrast_audit.py >/dev/null
# A Chromium offline DOM / FastAPI bridge test does NOT count as authenticated browser HTTP.
if (command -v chromium >/dev/null 2>&1 || command -v chromium-browser >/dev/null 2>&1) && python -c 'import playwright' >/dev/null 2>&1; then
  PYTHONPATH="$PWD:$PWD/tests" python tests/milestone66_browser_ui_matrix.py > /tmp/ai_ceo_milestone66_browser_offline.json
  PYTHONPATH="$PWD:$PWD/tests" python tests/milestone66_browser_api_bridge.py > /tmp/ai_ceo_milestone66_browser_bridge.json
else
  echo "Milestone 66 Chromium offline/bridge: BLOCKED — Chromium or Playwright missing; not a PASS" >&2
fi

# Milestone 67: Neural Forge; browser evidence is synthetic DOM, NOT authenticated network E2E.
python -m pytest -q tests/test_milestone67_design_contract.py
node --check static/app.js
python tests/milestone67_node_regression.py > /tmp/ai_ceo_milestone67_node_regression.json
if (command -v chromium >/dev/null 2>&1 || command -v chromium-browser >/dev/null 2>&1) && python -c 'import playwright' >/dev/null 2>&1; then
  python tests/milestone67_navigation_ui.py > /tmp/ai_ceo_milestone67_navigation.json
else
  echo "Milestone 67 Chromium navigation: BLOCKED — Chromium or Playwright missing; not a PASS" >&2
fi

# Post-Milestone-73 one-click launcher: separate supplemental test inventory.
python -m pytest -q tests/desktop_launch_checks.py
