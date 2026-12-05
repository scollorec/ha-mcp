# Plan: Complete and verify the HA-MCP multi-provider gateway with Google Stitch

## Context
- `AGENTS.md` is the repository-wide authority. It requires focused tests, applicable E2E coverage, live testing before merge, and explicit user choice of local versus GitHub-runner E2E execution.
- `docs/PERSONAL_MULTI_MCP_GATEWAY.md` on branch `feat/multi-mcp-provider-registry-clean` describes the target topology, provider registry, credential handling, migration behavior, and the previously recorded blockers. That document's CI revision (`580e48d`) is older than the current PR head and its validation details must not be treated as current.
- Draft PR #7 targets `master`; current observed head is `563e07715394cf61019ccdff74d5488d39cf3de3`. The PR implements the provider registry, Stitch `X-Goog-Api-Key` authentication, generic API-key/Bearer/none modes, credential separation, legacy compatibility, and provider isolation.
- Current PR validation run 47517383634 fails: stable unit shard 2/2 has three failures (config-flow default-value test, config-flow module-size ratchet at 1,014 lines, and acceptance of uppercase provider ID); beta Core shards fail in Syrupy session-finish collection checks; Ruff format fails; update-path E2E fails because `homeassistant.helpers.validation_errors` is unavailable in Core 2026.11.2. Stable E2E lanes and Docker/app validation pass. CodeQL passes.
- HAOS E2E run 47517383672 passed embedded and external lanes; the in-addon lane was still running when checked. No live HA configuration or Stitch invocation has been verified in this task.
- Read: `AGENTS.md` and branch file `docs/PERSONAL_MULTI_MCP_GATEWAY.md`. Not read: other scoped agent guides, source files, test files, workflow YAML, or live Home Assistant configuration; read applicable guidance before touching those areas.

## Approach
Fix the current PR head's concrete failures first, preserving the existing registry architecture and legacy behavior. Split the oversized config-flow module along responsibilities rather than weakening the ratchet, and correct provider-ID validation to enforce the documented canonical lowercase form. Diagnose the beta Syrupy collection mismatch and restore the stable update-path compatibility without skipping tests; then rerun all applicable checks and perform live Stitch verification. A rejected alternative is to suppress or skip failing tests, because that would conceal compatibility and correctness defects.

## Steps
1. [ ] Fix the three stable unit failures and Ruff formatting.
   - Files: `custom_components/ha_mcp_tools/config_flow.py`, `custom_components/ha_mcp_tools/remote_mcp.py`, related config-flow/remote-MCP tests, and any focused module split required by the 1,000-line ratchet.
   - Acceptance: `uv run pytest tests/src/unit/test_config_flow.py tests/src/unit/test_remote_mcp.py tests/src/unit/test_module_size_ratchet.py -q` passes; `uv run ruff check custom_components/ha_mcp_tools tests/src/unit` passes; `uv run ruff format --check custom_components/ha_mcp_tools tests/src/unit` passes; no changed Python module exceeds 1,000 lines.
   - Depends on: none
2. [ ] Restore stable-component update-path compatibility.
   - Files: `custom_components/ha_mcp_tools/automation_config.py`, relevant compatibility helpers and update-path tests.
   - Acceptance: `uv run pytest tests/src/e2e/test_component_update.py -q` (or the exact update-path test module identified by the workflow) passes against the stable Core image; no test is skipped or weakened; integration imports successfully on Core 2026.11.2.
   - Depends on: 1
3. [ ] Diagnose and resolve beta Core Syrupy collection/session-finish failures.
   - Files: relevant pytest configuration, test collection/sharding code, and focused tests only where evidence identifies the cause.
   - Acceptance: both beta Core unit shards complete with exit code 0; no selected-versus-collected Syrupy mismatch warning remains; stable unit suite remains passing.
   - Depends on: 1
4. [ ] Run the complete applicable CI and review the resulting feedback.
   - Files: no additional files unless checks reveal a concrete defect; then the owning source/tests/workflow files.
   - Acceptance: PR #7 checks are green on the exact latest head, including HACS, Hassfest, Ruff lint/format, mypy, ratchets, stable and beta unit tests, stable/update-path E2E, HAOS E2E and CodeQL; all new review feedback is read and addressed or explicitly discussed; no claim is made from stale runs.
   - Depends on: 1, 2, 3
5. [ ] Verify the gateway against a live development Home Assistant instance and Google Stitch.
   - Files: update `docs/PERSONAL_MULTI_MCP_GATEWAY.md` and this handover with verified outcomes; no secrets or credential values in Git.
   - Acceptance: tested integration revision is installed in a development HA instance; Stitch registry and API key are configured through the write-only HA options fields; HA-MCP reload completes; Stitch tools are discovered and at least one real Stitch tool invocation succeeds; native HA tools remain available; a disabled or failing provider does not break other providers; no secret appears in options, logs, Git or chat.
   - Depends on: 4
6. [ ] Verify ChatGPT connector discovery and close out the handover.
   - Files: `docs/PERSONAL_MULTI_MCP_GATEWAY.md`, `handover.md`.
   - Acceptance: refresh the ChatGPT MCP connector catalogue and verify native HA and Stitch tools are both visible and callable; record exact tested revision, CI run links, live-test results and remaining limitations; keep PR #7 draft until all required checks and live validation pass.
   - Depends on: 5

## Risks
- The config-flow extraction may introduce import or patch-target regressions; likelihood 35%; detected by focused config-flow tests, full unit tests and module-size ratchet.
- The missing validation-errors import may reflect a broader Core API compatibility issue; likelihood 45%; detected by update-path E2E on the supported stable Core image.
- The beta Syrupy mismatch may be a test-runner/sharding interaction rather than a product defect; likelihood 50%; detected by isolated beta shards and collection diagnostics.
- Live Stitch authentication or tool behavior may differ from mocked transport tests; likelihood 30%; detected only by a real HA-to-Stitch discovery and invocation.
- Credential mishandling could expose an API key; likelihood 10%; detected by inspecting config-entry options/data handling and logs, plus confirming the key is absent from Git and ordinary chat.

## Verification
- `uv run pytest tests/src/unit/test_config_flow.py tests/src/unit/test_remote_mcp.py tests/src/unit/test_module_size_ratchet.py -q` — not run in this plan.
- `uv run ruff check custom_components/ha_mcp_tools tests/src/unit` — not run in this plan.
- `uv run ruff format --check custom_components/ha_mcp_tools tests/src/unit` — not run in this plan.
- Stable update-path E2E command — not run; confirm the exact test module from workflow configuration before execution.
- Both beta Core unit shards — latest observed run failed at Syrupy session finish; rerun after diagnosis.
- Full PR checks — latest observed PR validation run 47517383634 failed; rerun on the final head.
- Live HA + Stitch discovery/invocation — not run; user must choose local execution or a GitHub runner for E2E/live validation as required by `AGENTS.md`.
- ChatGPT connector discovery and invocation — not run.

## Open questions
- E2E/live test execution environment: local development Home Assistant or GitHub runner on a fork branch. Default if unanswered: do not start E2E/live testing; leave this step blocked.
- Stitch API key: the user must enter it directly into the write-only Home Assistant credential field. Default if unanswered: do not configure or test Stitch live.
