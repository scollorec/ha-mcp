# HA-MCP handover

Updated: 2026-12-05

## Objective
Make the HA-MCP integration in Home Assistant the single MCP gateway used by ChatGPT. It exposes native Home Assistant tools and independently configured remote MCP providers, initially Google Stitch and later Fedora. GitHub Copilot is not part of the target architecture; an old Copilot endpoint is legacy configuration only.

## Architecture and implementation
- ChatGPT connects once to the HA-MCP endpoint.
- HA-MCP aggregates native HA tools plus remote MCP providers.
- Fedora remains a separately hosted workstation MCP service; HA-MCP proxies it and does not own its lifecycle.
- The Home Assistant Core MCP bridge remains separate from direct remote providers.
- PR #7 implements a provider registry with unique IDs/namespaces, enabled state, and auth modes: none, Bearer, generic API-key header, and Google Stitch API key.
- Provider metadata is stored in config-entry options. Secrets are stored separately in config-entry data, exposed as write-only in the options form, and can be cleared.
- Stitch sends the key as `X-Goog-Api-Key` only over HTTPS to the exact host `stitch.googleapis.com`. Incoming HA-MCP caller authorization is not forwarded upstream.
- Existing single-provider configuration remains supported until the new registry is explicitly submitted. Disabled or failing providers must not block native HA tools or other providers.

## Repository and PR state
- Repository: `scollorec/ha-mcp`.
- Draft PR: https://github.com/scollorec/ha-mcp/pull/7
- Branch: `feat/multi-mcp-provider-registry-clean`
- Latest observed PR head: `6840369d91d7f81369c79f0f062009c5d4b05733` (`style: format Supervisor test helper`).
- PR targets `master`; it is open, draft, and not merged.
- The detailed topology/configuration reference is `docs/PERSONAL_MULTI_MCP_GATEWAY.md` on the feature branch.

## Latest implementation
The fixes are test-infrastructure-only; no production code or live Home Assistant configuration was changed:
- `278383e`: cross-version Core Supervisor API setup, entity-restore label fixtures and dashboard default representation.
- Deep-dive root cause: Core has `SUPERVISOR_TOKEN`, but HA-MCP treats that as add-on mode unless `HA_MCP_EMBEDDED` is set. The shared fixture omitted/cleared the embedded flag, so Core-mode tests bypassed their local Core/ingress mock and tried to resolve `http://supervisor`. This common mode error explains the broad stable test failures.
- A second independent legacy fixture in `_haos_build_core.py` directly constructed `HassIO(hass.loop, ...)`, which Core 2026.12 no longer accepts.
- `bb853d7`: sets `HA_MCP_EMBEDDED=1` in the shared Core fixture, supplies Core's Supervisor environment, preserves version-aware API setup, removes the false flag deletion from the Core route fixture, and moves the HAOS builder fixture onto that shared helper. The real add-on-mode test fixture still clears embedded mode intentionally.
- `6840369`: Ruff formatting correction. The incremental diff for this last root-cause fix covers three test-fixture files only.

## CI status (2026-12-05)
The previous run exposed the remaining failures:
- PR Validation run 47554116358 failed on stable unit shard 2/2 (YAML-default dashboard count) and beta Core shards (removed Supervisor storage API and unregistered test labels).
- Fast Checks, Ruff lint/format, mypy, ratchets, Docker/app validation and the PR E2E lanes passed in that run.
- HAOS E2E run 47554116364 passed; CodeQL run 47554116382 passed.
- Current PR head: `6840369d91d7f81369c79f0f062009c5d4b05733`.
- Fresh validation on that exact SHA:
  - PR Validation: https://github.com/scollorec/ha-mcp/actions/runs/47561499702 — in progress. Fast Checks, Docker/app validation, Site, Component Version Gate, change detection and update-path E2E passed; four stable/beta unit shards and four remaining PR E2E lanes were running at last check.
  - HAOS E2E: https://github.com/scollorec/ha-mcp/actions/runs/47561499694 — in progress.
  - CodeQL: https://github.com/scollorec/ha-mcp/actions/runs/47561499799 — in progress.
  - Renovate configuration: https://github.com/scollorec/ha-mcp/actions/runs/47561499708 — passed.
- No PR review comments, review objects or inline threads were present at the latest inspection; check again after automated review completes.
- Do not treat this PR as validated until every required check concludes successfully on the exact latest head.
- No local pytest, Ruff or mypy run was performed during this check. Review feedback and inline threads were empty at the first post-push inspection; recheck after automated review completes.

## Live Home Assistant state
The detailed project document records the last live inspection as 2026-12-02: HA-MCP Server loaded at integration revision `c9dd027`, no Stitch provider configured, and a legacy remote endpoint still referenced a GitHub Copilot URL. This historical state has not been independently rechecked in this task. No live configuration change, credential entry or restart was issued.

## Remaining work
1. Confirm all fresh CI runs pass on `6840369` and inspect all new CodeRabbit/human review feedback. Fix any verified failures/findings before proceeding.
2. Perform live development HA + Stitch verification. The user must choose local development HA or a GitHub runner; enter the Stitch key directly into Home Assistant's write-only credential field.
3. Confirm Stitch tool discovery and a real invocation, native HA tool availability, and isolation of disabled/failing providers.
4. Refresh ChatGPT's connector catalogue and verify native HA and Stitch tools are both visible and callable.
5. Add Fedora as a separate provider only after Stitch has passed end-to-end verification.

## Decisions and reasons
- Keep HA-MCP as the single ChatGPT connection; the provider registry enables additional MCP servers without replacing existing ones.
- Keep Fedora separately hosted; it is a proxied upstream, not an HA-installed service.
- Keep credentials out of public options and Git; Stitch uses the Google-specific header and exact HTTPS host restriction.
- Preserve legacy single-upstream entries during migration.
- Keep PR #7 as draft until all CI, review and live checks pass.
- Use GitHub for repository work; do not use browser-automation services for source control.

## Safety
- PR #7 is not ready to merge or deploy.
- Live HA state above is historical and must be rechecked before deployment.
- Never put the Stitch API key in Git, normal options, logs, PR text or chat.
- Do not change live HA configuration or restart HA without explicit authorization.
