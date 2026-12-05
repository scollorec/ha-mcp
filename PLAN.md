# Plan: Complete and verify the HA-MCP multi-provider gateway with Google Stitch

## Context
- `AGENTS.md` is the repository-wide authority. It requires focused tests, applicable E2E coverage, live testing before merge, and an explicit choice of local versus GitHub-runner execution for live/E2E work.
- The target architecture is documented in `docs/PERSONAL_MULTI_MCP_GATEWAY.md` on the feature branch: ChatGPT connects once to HA-MCP; HA-MCP exposes native Home Assistant tools and independently configured remote MCP providers, initially Google Stitch and later Fedora.
- Draft PR #7: https://github.com/scollorec/ha-mcp/pull/7
- Feature branch: `feat/multi-mcp-provider-registry-clean`
- Latest observed PR head: `6840369d91d7f81369c79f0f062009c5d4b05733` (`style: format Supervisor test helper`). PR #7 remains open and draft; it is not merged.
- The implementation provides a provider registry, no-auth/Bearer/generic API-key/Google Stitch API-key auth, secret separation into config-entry data, host restriction for `X-Goog-Api-Key`, legacy single-provider compatibility, and independent provider registration.
- The previous PR validation run 47554116358 failed. Fast Checks, site checks, Docker/app validation and the E2E lanes passed. The remaining failures were test compatibility defects: stable unit shard 2/2 had one YAML-dashboard count assertion failure; both beta Core shards used the removed `hassio.const.DATA_COMPONENT` setup path, and entity-restore fixture labels were not registered.
- Commit `278383e` addressed the original Core API, entity-label and dashboard-key failures but did not fully fix the test runtime model.
- Deep-dive root cause: Core's process has `SUPERVISOR_TOKEN`, but HA-MCP treats that as add-on mode unless `HA_MCP_EMBEDDED` is set. The shared fixture incorrectly removed/omitted the embedded flag, so Core-mode tests bypassed the Core websocket/ingress mock and attempted DNS access to `http://supervisor`. A second stale `HassIO(hass.loop, ...)` construction remained in `_haos_build_core.py`, incompatible with Core 2026.12.
- Commit `bb853d7` fixes the shared environment fixture: sets `HA_MCP_EMBEDDED=1`, `SUPERVISOR_TOKEN` and `SUPERVISOR`; retains version-aware Core API setup; removes the erroneous embedded-flag deletion from the Core route fixture; and routes HAOS image-builder setup through the same helper. True add-on-mode tests still clear the embedded flag.
- Commit `6840369` applies the Ruff formatting correction. No production code or live HA configuration was changed.
- Validation on the exact current head is running: PR Validation 47561499702, HAOS E2E 47561499694 and CodeQL 47561499799. At the last check, Fast Checks, Docker/add-on validation, Site, Component Version Gate, change detection and update-path E2E had passed; the four stable/beta unit shards and four other PR E2E lanes were still running. Renovate validation 47561499708 passed.
- No local pytest suite was run; current evidence is from CI on the exact head. No live Home Assistant configuration was changed, no credential was entered and no Home Assistant restart was issued.

## Approach
Preserve the provider-registry architecture and its security properties. Fix compatibility and test-fixture defects rather than skipping, weakening or deleting tests. Do not mark the PR ready or deploy until the exact latest head passes CI and the live Stitch test is completed.

## Steps
1. [x] Implement the durable cross-version Supervisor test-environment fix.
   - Original compatibility fixes: `278383e485ac974fcda7709d7d0f1627f7e1dc21` (old/new Core API, entity-restore labels and dashboard default representation).
   - Root-cause correction: `bb853d7af90ff17321685fc4b317719891bf90e8` (model Core embedded mode explicitly and centralize Supervisor setup for HAOS fixtures).
   - Formatting-only follow-up: `6840369d91d7f81369c79f0f062009c5d4b05733`.
   - Files for the root-cause fix: `tests/src/unit/_supervisor_core.py`, `tests/src/unit/_tools_addons_core.py` and `tests/src/unit/_haos_build_core.py`.
   - Acceptance remains subject to all fresh CI on the latest PR head.
2. [ ] Verify PR Validation, HAOS E2E and CodeQL on exact latest head `6840369`.
   - Acceptance: stable and beta unit shards, Fast Checks (HACS, Hassfest, Ruff, formatting, mypy and ratchets), Docker/app validation, all E2E lanes, HAOS E2E and CodeQL pass; no skipped or weakened regression tests.
3. [ ] Inspect all new automated and human review feedback after the push.
   - Acceptance: read full CodeRabbit reviews and every inline thread; fix verified findings in this PR or reply with evidence and resolve accepted threads. No new review feedback was present at the first post-push check; recheck after CI/review completes.
4. [ ] Verify HA-MCP against a live development Home Assistant instance and Google Stitch.
   - Acceptance: install the tested revision in the selected development environment; configure the registry and enter the Stitch key directly through the write-only Home Assistant credential field; reload HA-MCP; discover Stitch tools and successfully invoke at least one; confirm native HA tools remain available and a disabled/failing provider does not block other providers; confirm no secret is exposed in options, logs, Git or chat.
   - Blocked until the user chooses the local development HA environment or a GitHub runner, and enters the key directly in Home Assistant.
5. [ ] Verify ChatGPT connector discovery and close out the handover.
   - Acceptance: refresh the ChatGPT MCP connector catalogue and verify native HA and Stitch tools are both visible and callable; record the tested revision, CI links and live-test results.
6. [ ] Add Fedora as a separate provider only after Stitch is proven end-to-end.

## Verification
- Previous PR validation: https://github.com/scollorec/ha-mcp/actions/runs/47554116358 — failed on stable/beta unit tests; Fast Checks and E2E lanes passed.
- Previous HAOS E2E: https://github.com/scollorec/ha-mcp/actions/runs/47554116364 — passed.
- Previous CodeQL: https://github.com/scollorec/ha-mcp/actions/runs/47554116382 — passed.
- Current PR validation on `6840369`: https://github.com/scollorec/ha-mcp/actions/runs/47561499702 — in progress; Fast Checks, Docker/add-on validation, Site, Component Version Gate, change detection and update-path E2E passed; four stable/beta unit shards and four other E2E lanes still running at last check.
- Current HAOS E2E on `6840369`: https://github.com/scollorec/ha-mcp/actions/runs/47561499694 — in progress.
- Current CodeQL on `6840369`: https://github.com/scollorec/ha-mcp/actions/runs/47561499799 — in progress.
- Current Renovate validation on `6840369`: https://github.com/scollorec/ha-mcp/actions/runs/47561499708 — passed.
- Local focused/full pytest, Ruff and mypy commands were not run in this check; rely on fresh PR CI rather than claiming local success.
- Live HA + Stitch discovery/invocation — not run.
- ChatGPT connector discovery and invocation — not run.

## Risks and safeguards
- Core's Supervisor client setup changed in 2026.12; the test fixture now selects the API from the installed Core rather than assuming one version.
- Core can represent its YAML default dashboard under different keys; the regression test checks both instead of altering production behavior.
- The API key must remain in Home Assistant's write-only credential field and config-entry data. Never paste it into Git, PR text, logs or ChatGPT.
- Keep PR #7 as draft until all automated checks, reviews and live verification pass.
- Do not change the live HA configuration or restart Home Assistant without explicit authorization.

## Open questions
- Live-test execution: local development Home Assistant or GitHub runner on the fork branch. Do not start live testing until the choice is made.
- Stitch credential: the user must enter it directly into the write-only Home Assistant credential field. Do not request the key in chat.
