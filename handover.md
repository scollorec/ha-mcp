# HA-MCP handover

Updated: 2026-12-05

## Objective
Make the HA-MCP integration in Home Assistant the single MCP gateway used by ChatGPT. It exposes native Home Assistant tools and independently configured remote MCP providers, initially Google Stitch and the Fedora workstation MCP. GitHub Copilot is not part of the target architecture; any old Copilot endpoint is legacy configuration only.

## Architecture and implementation
- ChatGPT connects once to the HA-MCP endpoint.
- HA-MCP aggregates native HA tools plus remote MCP providers.
- Fedora remains a separately hosted workstation MCP service at the configured endpoint; HA-MCP proxies it and does not own its lifecycle.
- The Home Assistant Core MCP bridge remains a separate option from direct remote providers.
- PR #7 implements a multi-provider registry with unique IDs/namespaces, enabled state, and auth modes: none, Bearer, generic API-key header, and Google Stitch API key.
- Provider metadata is stored in config-entry options. Secrets are stored separately in config-entry data, are write-only in the options form, and support clearing.
- Stitch sends the key as `X-Goog-Api-Key` only to HTTPS `stitch.googleapis.com`. Incoming HA-MCP client authorization is not forwarded upstream.
- Existing single-provider config remains supported until the registry is explicitly submitted. Disabled or failing providers must not block native HA tools or other providers.

## Repository and PR state
- Repository: `scollorec/ha-mcp`.
- Draft PR: https://github.com/scollorec/ha-mcp/pull/7
- Branch: `feat/multi-mcp-provider-registry-clean`
- Current observed PR head: `563e07715394cf61019ccdff74d5488d39cf3de3`.
- PR targets `master`; it is open, draft, and not merged.
- The branch's `docs/PERSONAL_MULTI_MCP_GATEWAY.md` is the detailed architecture and configuration reference.
- Do not rely on the older CI revision `580e48d` recorded in that document as current head evidence.

## Latest observed CI (2026-12-05)
- PR validation run: https://github.com/scollorec/ha-mcp/actions/runs/47517383634 — failed.
- CodeQL run 47517383733 — passed.
- HAOS E2E run: https://github.com/scollorec/ha-mcp/actions/runs/47517383672 — embedded and external lanes passed; in-addon lane was still running when inspected.
- Stable E2E lanes and Docker/app validation passed in PR validation.
- Stable unit shard 2/2: 6,243 passed, 79 skipped, 3 failed:
  1. `test_form_prefills_every_field_from_saved_options`: undefined selector default is called as a function.
  2. `test_repository_matches_the_baseline`: `config_flow.py` is 1,014 lines, above the 1,000-line limit.
  3. `test_provider_registry_rejects_invalid_configuration`: uppercase provider ID `Stitch` is accepted.
- Ruff formatting check failed; inspect the current diff rather than assuming the older line reference remains exact.
- Both beta Core shards failed at Syrupy session finish because selected tests were missing from collected items (419 reported in one shard; inspect the other shard's log too).
- Stable-component update-path E2E failed: `automation_config.py` imports `homeassistant.helpers.validation_errors.validation_errors_as_dicts`, which is absent in HA Core 2026.11.2.
- No fresh live HA + Stitch verification has been performed.

## Live Home Assistant state
The detailed project document records the last live inspection as 2026-12-02: HA-MCP Server loaded at integration revision `c9dd027`, no Stitch provider configured, and a legacy remote endpoint still referenced a GitHub Copilot URL. This state has not been independently rechecked on 2026-12-05. No live configuration change, credential entry, or restart was issued during the PR work.

## In progress
1. Fix the three stable unit failures and Ruff formatting.
2. Resolve the stable-component update-path import failure without skipping or weakening the test.
3. Diagnose the beta Core Syrupy collection mismatch.
4. Rerun all applicable CI on the exact latest PR head; inspect and address all review feedback.
5. In a development HA instance, configure Stitch through the write-only credential field, verify tool discovery and a real invocation, and confirm provider failure isolation.
6. Refresh ChatGPT's connector catalogue and verify both native HA and Stitch tools are visible and callable.
7. Add Fedora as a separate provider only after Stitch is proven.

## Decisions and reasons
- Keep HA-MCP as the single ChatGPT connection; provider registry enables additional MCP servers without replacing existing ones.
- Keep Fedora separately hosted; it is a proxied upstream, not an HA-installed service.
- Keep credentials out of public options and Git; Stitch key uses the Google-specific header and exact HTTPS host restriction.
- Preserve legacy single-upstream entries during migration.
- Keep PR #7 as draft until all CI and live checks pass.
- Use the GitHub plugin for GitHub operations; do not use TinyFish for repository work.

## Known issues and safety
- PR #7 is not ready to merge or deploy.
- Live HA state above is historical and must be rechecked before any deployment.
- Never put the Stitch API key in Git, normal options, logs, PR text, or chat.
- Do not change live HA configuration or restart HA without explicit authorization.
- No push, PR creation, merge, close, or issue action without explicit authorization for that exact action.

## Next step
Fix the three stable unit failures first, including extracting config-flow responsibilities to restore the module-size limit; then address update-path compatibility and beta test collection. Follow the approved steps in `PLAN.md`.
