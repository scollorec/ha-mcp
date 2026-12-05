# Plan: Complete and verify the HA-MCP multi-provider gateway with Google Stitch

## Context
- `AGENTS.md` is the repository-wide authority. It requires focused tests, applicable E2E coverage, live testing before merge, and an explicit choice of local versus GitHub-runner execution for live/E2E work.
- The target architecture is documented in `docs/PERSONAL_MULTI_MCP_GATEWAY.md` on the feature branch: ChatGPT connects once to HA-MCP; HA-MCP exposes native Home Assistant tools and independently configured remote MCP providers, initially Google Stitch and later Fedora.
- Draft PR #7: https://github.com/scollorec/ha-mcp/pull/7
- Feature branch: `feat/multi-mcp-provider-registry-clean`
- Latest observed PR head: `278383e485ac974fcda7709d7d0f1627f7e1dc21` (`test: support current and stable Home Assistant APIs`). PR #7 remains open and draft; it is not merged.
- The implementation provides a provider registry, no-auth/Bearer/generic API-key/Google Stitch API-key auth, secret separation into config-entry data, host restriction for `X-Goog-Api-Key`, legacy single-provider compatibility, and independent provider registration.
- The previous PR validation run 47554116358 failed. Fast Checks, site checks, Docker/app validation and the E2E lanes passed. The remaining failures were test compatibility defects: stable unit shard 2/2 had one YAML-dashboard count assertion failure; both beta Core shards used the removed `hassio.const.DATA_COMPONENT` setup path, and entity-restore fixture labels were not registered.
- Commit `278383e` addresses those failures: the Supervisor fixture now supports both the pre-2026.12 and 2026.12+ APIs; entity-restore tests create the labels they use; dashboard default detection covers Core's `None` and legacy `lovelace` keys.
- Fresh validation is running on that exact head: PR Validation 47558846973, HAOS E2E 47558846982, and CodeQL 47558846985. At the time of this update, those runs have not completed. Renovate configuration run 47558846976 has passed.
- No local test suite was run during this check. No live Home Assistant configuration was changed, no credential was entered, and no Home Assistant restart was issued.

## Approach
Preserve the provider-registry architecture and its security properties. Fix compatibility and test-fixture defects rather than skipping, weakening or deleting tests. Do not mark the PR ready or deploy until the exact latest head passes CI and the live Stitch test is completed.

## Steps
1. [x] Implement fixes for the failures identified in PR validation run 47554116358.
   - Files: `tests/src/unit/_supervisor_core.py`, `tests/src/unit/_tools_addons_core.py`, `tests/src/unit/test_component_entity_restore.py`, and `tests/src/unit/test_component_dashboards_ws.py`.
   - Changes: support old/new Core Supervisor transport setup; seed the labels used by restore tests; detect the YAML default dashboard under either supported map key.
   - Implementation commit: `278383e485ac974fcda7709d7d0f1627f7e1dc21`.
   - Acceptance remains subject to fresh CI on this exact commit.
2. [ ] Verify the new PR validation and HAOS E2E runs on the exact latest head.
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
- Current PR validation: https://github.com/scollorec/ha-mcp/actions/runs/47558846973 — running at the time of this update.
- Current HAOS E2E: https://github.com/scollorec/ha-mcp/actions/runs/47558846982 — running at the time of this update.
- Current CodeQL: https://github.com/scollorec/ha-mcp/actions/runs/47558846985 — running at the time of this update.
- Current Renovate validation: https://github.com/scollorec/ha-mcp/actions/runs/47558846976 — passed.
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
