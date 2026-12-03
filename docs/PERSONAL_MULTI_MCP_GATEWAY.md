# Personal multi-provider MCP gateway

## Objective

Home Assistant runs the **HA-MCP server** and acts as one MCP gateway for ChatGPT. ChatGPT connects to this single HA-MCP endpoint; HA-MCP exposes its native Home Assistant tools and independently configured remote MCP providers.

GitHub Copilot is not part of the intended topology. Any GitHub Copilot endpoint left in an older `remote_mcp_url` option is legacy configuration only; it is not a dependency or a required provider.

## Target topology

~~~text
ChatGPT
   |
   | one MCP connection
   v
HA-MCP Server inside Home Assistant
   |-- native Home Assistant tools
   |-- Google Stitch MCP (design tools)
   |-- Fedora workstation MCP (workstation tools)
   `-- additional remote MCP providers, added by configuration
~~~

Fedora remains a separately hosted workstation service. It is not installed inside Home Assistant. HA-MCP proxies an explicitly configured MCP connection; it does not take over the remote service's lifecycle.

The Home Assistant Core MCP bridge is an additional, separate option for reusing an MCP connection already configured in Home Assistant Core. It is not the same as a direct remote provider.

## Provider registry

The provider registry is stored in the HA-MCP Server config entry's options as JSON metadata. Each provider has:

| Field | Meaning |
|---|---|
| `id` | Stable provider identifier, lowercase and unique |
| `name` | Display name |
| `url` | Streamable HTTP MCP endpoint |
| `namespace` | Unique prefix for proxied tools/prompts |
| `auth_type` | `none`, `bearer`, `api_key`, or `stitch_api_key` |
| `auth_header` | Header name for `api_key` providers |
| `enabled` | Whether the provider is registered |

Secrets are **not** part of the JSON metadata. One-time credential updates are entered as a JSON map of provider IDs to secret strings. HA-MCP stores that map in config-entry `data`, not public `options`; it is not pre-filled on subsequent form loads. Credentials can be removed using the comma-separated clear field. Credentials are not copied to logs.

Example provider registry for Stitch and Fedora:

~~~json
[
  {
    "id": "stitch",
    "name": "Google Stitch",
    "url": "https://stitch.googleapis.com/mcp",
    "namespace": "stitch",
    "auth_type": "stitch_api_key",
    "enabled": true
  },
  {
    "id": "fedora",
    "name": "Fedora workstation",
    "url": "http://192.168.1.55:8765/mcp",
    "namespace": "fedora",
    "auth_type": "bearer",
    "enabled": true
  }
]
~~~

Credential update example (submit the actual key only in the password field, never in Git):

~~~json
{"stitch": "PASTE_GOOGLE_STITCH_API_KEY"}
~~~

For Stitch, the integration sends the key as `X-Goog-Api-Key` and only to the exact HTTPS host `stitch.googleapis.com`. A retained Bearer credential is not sent alongside Stitch authentication. Generic API-key providers may set an explicit `auth_header`; Bearer providers use the Authorization header. Incoming HA-MCP client authorization is never forwarded upstream.

## Current implementation

The feature branch `feat/multi-mcp-provider-registry` builds on the Stitch API-key implementation from the earlier PR #4:

- Multiple provider definitions can coexist.
- Each provider gets an independent namespace and authentication configuration.
- Provider IDs and namespaces are validated for uniqueness; endpoint URLs and authentication modes are validated before saving.
- Provider credentials are isolated from ordinary options and keyed by provider ID in config-entry data.
- Disabled providers are not registered.
- Registration failures for one provider are logged without stopping registration of the others or native Home Assistant tools.
- The old single-remote-upstream configuration remains readable for backward compatibility. Once a provider registry is submitted, it takes precedence and the legacy remote-upstream metadata/credentials are removed from active use.
- The selected Home Assistant Core MCP bridge remains independently configurable.

The registry currently uses JSON fields in the HA-MCP Server options form. This is intentionally a low-risk first implementation to enable Stitch quickly while keeping the provider model extensible; a dedicated provider editor can be added later without changing the runtime registry shape.

Leave the registry field untouched when editing unrelated settings; HA-MCP preserves the stored value if Home Assistant omits that optional field from the form submission. Use an explicit `[]` to disable all remote providers. Credentials for removed providers (or providers switched to `auth_type: "none"`) are deleted from config-entry data.

## Latest handover — 3 December 2026

### Repository and branch state

- Repository: `scollorec/ha-mcp`.
- Pull request: [#5 — Add multi-provider MCP gateway with Google Stitch support](https://github.com/scollorec/ha-mcp/pull/5).
- PR state: **Open, draft**, targeting `master`.
- Working branch: `feat/multi-mcp-provider-registry`.
- Latest inspected branch head: `d167dd2584fb213727073d1b456a10a2b26c0330`.
- The repository README points to this file as the canonical architecture and implementation-status document. There is no separate root-level `handover.md` in this branch.

Recent commits on the PR:

| Commit | Purpose |
|---|---|
| `2d15fa5` | First remediation: provider validation, config-flow refactor, translation descriptions and CI failures. |
| [`9cf0e09`](https://github.com/scollorec/ha-mcp/commit/9cf0e090884686024870f1b156122439b713fab6) | Fix registry comparison to compare JSON meaning, correct import/lint issues, and change the beta unit lane to run without the custom shard filter. |
| [`d167dd2`](https://github.com/scollorec/ha-mcp/commit/d167dd2584fb213727073d1b456a10a2b26c0330) | Update the unit-sharding workflow contract tests to reflect the unsharded beta run. |

### Latest CI results

The latest completed validation is for branch head `d167dd2` (2 December 2026, GitHub Actions run timestamps in UTC). It is **not green**.

| Check | Result | Detail |
|---|---|---|
| CodeQL Code Quality | **Passed** | [Run 46979635323](https://github.com/scollorec/ha-mcp/actions/runs/46979635323). |
| Site checks | **Passed** | Astro check, accessibility lint and site checks completed successfully. |
| Component Version Gate | **Passed** | Component version and server pin match. |
| Docker & Add-on Validation | **Passed** | Packaging/add-on validation completed successfully. |
| Standard E2E matrix | **Passed** | x64, ARM64, embedded, update-path variants all passed; the E2E Validation Gate passed. |
| Unit Tests (1/2) | **Passed** | Stable unit shard 1 passed. |
| Unit Tests (2/2) | **Failed** | 8,524 passed and 80 skipped; one workflow-shape assertion failed because it still expects the previous beta app-test condition. |
| Unit Tests (beta Core) | **Failed** | Syrupy reports selected tests absent from collected items: 834 during the unit suite and 419 during the add-on suite. |
| Fast Checks | **Failed** | Ruff lint progressed past its check; the changed-file `ruff format --check` rejected four files (listed below). |
| HAOS E2E (in-addon) | **Passed** | The in-addon lane completed successfully. |
| HAOS E2E (external and embedded) | **Failed** | Both image-build paths received Supervisor HTTP 500 from `supervisor/api post /core/update`. |

Relevant workflow links:

- [PR Validation Pipeline — failed](https://github.com/scollorec/ha-mcp/actions/runs/46979635492)
- [CodeQL Code Quality — passed](https://github.com/scollorec/ha-mcp/actions/runs/46979635323)
- [HAOS E2E Tests — failed](https://github.com/scollorec/ha-mcp/actions/runs/46979635643)

### Remaining CI work

1. **Ruff formatting:** run the repository-pinned formatter and recheck these changed files:
   - `custom_components/ha_mcp_tools/remote_mcp.py`
   - `tests/src/unit/test_config_flow_server_options.py`
   - `tests/src/unit/test_remote_mcp.py`
   - `tests/src/unit/test_unit_test_shards.py`

2. **Stable unit workflow contract:** update `tests/src/unit/test_haos_image_workflow_shape.py::test_pr_unit_beta_lane_runs_the_suites_on_the_beta_core`. It currently accepts only the old beta app-test condition containing `matrix.shard == '1/2'`; the new unsharded beta job correctly uses the successful-install condition without a matrix reference. Preserve the guard that app tests run only once and only after beta dependencies install.

3. **Beta-Core Syrupy warning:** the beta unit invocation reports 834 selected tests missing from collected items; the separate add-on invocation reports 419. Removing `UNIT_TEST_SHARD` from the beta unit invocation did not resolve this. Investigate the selected/collected set across pytest invocations, xdist workers and the Syrupy session finalizer. Do not silence the warning or disable unused-snapshot detection as a workaround.

4. **HAOS image preparation:** both failing lanes boot Home Assistant Core 2026.12.0 and request an update/downgrade to 2026.11.2. Supervisor returns `500 Internal Server Error — Server got itself in trouble` on `/core/update`. The in-addon lane passed, and the standard container/embedded E2E matrix passed. Keep this failure separate from the provider-registry logic; inspect the HAOS diagnostics/serial log artifacts and retry the image-build path after the cause is understood.

5. Re-run the full PR Validation Pipeline and HAOS E2E workflow after fixes. Keep PR #5 in draft until required checks are green and the implementation has been reviewed.

### Implementation status

The feature branch contains the multi-provider registry and security controls described above. The provider registry and credentials are exercised by unit tests, but real upstream interoperability has **not** yet been verified in a disposable Home Assistant environment:

- No Google Stitch API key has been entered into the integration.
- No Stitch tool discovery or real Stitch tool invocation has been confirmed.
- No Fedora workstation provider connection has been tested through this branch.
- Passing standard E2E verifies the existing HA-MCP E2E topologies; it does not demonstrate connectivity to the user's Stitch or Fedora servers.

The beta workflow change deliberately retains Syrupy snapshot checks and xdist parallel execution. The stable unit suite remains split across two shards; only the beta suite runs unsharded to avoid the custom post-collection shard filter.

### Development-environment procedure

Use [`.github/workflows/dev-ha-env.yml`](../.github/workflows/dev-ha-env.yml) and [the dev environment guide](dev-ha-env.md) once CI is ready. The recommended first validation is:

- Run from the user's fork, not the upstream `homeassistant-ai/ha-mcp` repository.
- Select `track_ref=feat/multi-mcp-provider-registry`, `platform=docker`, `server=embedded`, `no_component=false`, and strict best-practices mode.
- Use a throwaway 4096-bit RSA key pair. The workflow publishes its temporary HA/MCP tunnel URLs encrypted in the `dev-ha-env-urls` artifact.
- Configure Stitch and Fedora only inside that disposable HA instance. Do not commit credentials or paste them into GitHub source, ordinary options or chat.
- Validate tool discovery and invoke at least one tool from each upstream, then check that a disabled or failing provider does not take down the other providers or native HA tools.
- Cancel the workflow run and remove the temporary test environment when validation is complete.

The workflow can be dispatched only when it exists on the fork's default branch; keep the fork's `master` synced with upstream before dispatching and pass the feature branch through `track_ref`.

## Live Home Assistant state at last inspection

On 2 December 2026, the connected Home Assistant instance reported:

- HA-MCP Server config entry loaded.
- Installed custom integration revision: `c9dd027`.
- No Stitch provider configured.
- Existing legacy remote endpoint option still set to a GitHub Copilot endpoint.
- The installed integration does not yet include this provider-registry feature.

No live configuration, credential or restart operation has been made as part of this development work. The live installation must not be considered Stitch-connected until the new integration is installed, the provider registry and API key are configured, and tool discovery plus a real tool invocation both succeed.

## Validation and release checklist

- [x] Provider registry and independent authentication modes implemented.
- [x] Provider credentials remain in config-entry data, not options or logs.
- [x] Legacy single-provider configuration remains supported.
- [x] Provider-specific authentication and endpoint validation tests added.
- [x] Initial CI failures triaged and remediation commits pushed to PR #5.
- [x] CodeQL Code Quality passed on `d167dd2`.
- [x] Standard PR E2E matrix and E2E Validation Gate passed on `d167dd2`.
- [x] Site checks, Component Version Gate and Docker & Add-on Validation passed.
- [x] Stable unit shard 1 passed.
- [ ] Format the four files identified by Ruff's changed-file format check.
- [ ] Update the beta workflow-shape test to assert the unsharded app-test condition.
- [ ] Resolve Syrupy selected/collected mismatch in both beta unit and add-on test invocations without disabling snapshot safety.
- [ ] Investigate and resolve the HAOS Supervisor `/core/update` HTTP 500 in the external and embedded image-build lanes.
- [ ] Pass both stable unit shards and the beta-Core suite.
- [ ] Pass Fast Checks and the full required PR validation.
- [ ] Run the disposable Home Assistant environment against this branch.
- [ ] Configure Stitch and verify discovery plus a real tool invocation.
- [ ] Configure Fedora as an independent upstream and verify discovery plus a real tool invocation.
- [ ] Verify one disabled or failing provider does not block native HA tools or other providers.
- [ ] Complete review and merge the validated PR.
- [ ] Only after validation and release, update the live Home Assistant integration, configure the Stitch API key and refresh the ChatGPT MCP tool catalog.

Do not merge or install this feature branch into the live Home Assistant instance while the checks above remain unresolved.

## Immediate Stitch configuration

In the HA-MCP Server options form, set the provider registry to the one-element list below:

~~~json
[
  {
    "id": "stitch",
    "name": "Google Stitch",
    "url": "https://stitch.googleapis.com/mcp",
    "namespace": "stitch",
    "auth_type": "stitch_api_key",
    "enabled": true
  }
]
~~~

In **Provider credentials (JSON, write-only)**, enter:

~~~json
{"stitch": "YOUR_GOOGLE_STITCH_API_KEY"}
~~~

Save the options, wait for the HA-MCP server reload to complete, then refresh ChatGPT's MCP connector tool list. Verify at least one Stitch tool by invoking it. Do not paste the API key into GitHub, ordinary options, logs or chat messages.
