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
    "auth_type": "none",
    "enabled": true
  }
]
~~~

Credential update example (submit the actual key only in the password field, never in Git):

~~~json
{"stitch": "PASTE_GOOGLE_STITCH_API_KEY"}
~~~

For Stitch, the integration sends the key as `X-Goog-Api-Key` and only to the exact HTTPS host `stitch.googleapis.com`. A retained Bearer credential is not sent alongside Stitch authentication. Generic API-key providers may set an explicit `auth_header`; Bearer providers use the Authorization header. Incoming HA-MCP client authorization is never forwarded upstream. Authenticated upstream providers must use HTTPS; the Fedora example uses unauthenticated HTTP on a trusted private network only. If Fedora requires upstream authentication, expose it over HTTPS and configure the matching authentication mode.

## Current implementation and pull request #7

The multi-provider implementation is being developed in draft [PR #7](https://github.com/scollorec/ha-mcp/pull/7), targeting `master`.

| Item | Current value |
|---|---|
| Branch | `feat/multi-mcp-provider-registry-clean` |
| Implementation revision tested by the last full PR validation | `580e48da45212bb0b18d6f6a446115987bbfa05b` |
| Implementation commit | `fix(ha-mcp): satisfy Hassfest and mypy checks` |
| Last full PR validation for that code revision | [47514045017](https://github.com/scollorec/ha-mcp/actions/runs/47514045017) |
| Separate HAOS E2E run | [47514044167](https://github.com/scollorec/ha-mcp/actions/runs/47514044167) |
| CodeQL run | [47514044193](https://github.com/scollorec/ha-mcp/actions/runs/47514044193) |

The feature branch includes the multi-provider registry and Stitch authentication, plus fixes for provider registry comparison, legacy Stitch credential selection, translation wording, Hassfest validation and mypy return types. The latest CI run confirms Hassfest, Ruff lint and mypy now pass; Ruff formatting still has one outstanding diff.

The detailed CI results below apply to implementation revision `580e48d`. The handover was subsequently updated in a documentation-only commit; no runtime source changed after the code revision covered by that full PR run.

The runtime design is:

- Multiple independent providers, each with a stable ID, unique namespace, endpoint, authentication type and enabled state.
- Authentication modes: `none`, `bearer`, generic `api_key` and `stitch_api_key`.
- Provider secrets live in config-entry `data`, not public `options`; secret input is write-only and supports explicit clearing.
- Stitch credentials are sent as `X-Goog-Api-Key` only to `https://stitch.googleapis.com`.
- Incoming HA-MCP client authorization is not forwarded to upstreams.
- Disabled or failing providers do not block native Home Assistant tools or other providers.
- Existing single-upstream entries remain supported until a provider registry is explicitly submitted. An omitted optional registry field is preserved; an explicit empty list clears the registry.
- The Home Assistant Core MCP bridge remains independent of direct remote providers.

The registry is still edited through JSON fields in the HA-MCP Server options form. This is the intended initial implementation; the runtime registry shape can support a dedicated provider editor later.

## Live Home Assistant state at last inspection

The last recorded live inspection was **2 December 2026**; the state has not been independently rechecked since then:

- HA-MCP Server config entry loaded.
- Installed custom integration revision: `c9dd027`.
- No Stitch provider configured.
- A legacy remote endpoint option still referenced a GitHub Copilot endpoint; that value is legacy configuration and is not part of the target topology.

No live Home Assistant configuration, credential or restart operation has been made as part of the PR work through **5 December 2026**. Do not treat the live installation as Stitch-connected until the tested integration is installed, the registry and API key are configured, and both tool discovery and a real Stitch tool invocation succeed.

## Validation status — 5 December 2026

The latest PR Validation Pipeline is **failing** at PR head `580e48d`. See [run 47514045017](https://github.com/scollorec/ha-mcp/actions/runs/47514045017).

| Validation | Result | Evidence |
|---|---|---|
| HACS validation | Pass | All 8 HACS checks passed |
| Hassfest | Pass | Latest run |
| Ruff lint | Pass | Latest run |
| Ruff format | **Fail** | One remaining formatting diff in `custom_components/ha_mcp_tools/remote_mcp.py:413` |
| mypy | Pass | Latest run |
| Ratchet checks | Pass | Latest run |
| Stable unit shard 1/2 | Pass | Latest run |
| Stable unit shard 2/2 | **Fail** | 5,964 passed, 67 skipped, 3 failed |
| Beta Core unit shards 1/2 and 2/2 | **Fail** | Both terminate in the Syrupy session-finish warning: 834 selected tests missing from collected items, against beta Core 2026.12.0 |
| Site checks | Pass | Astro and accessibility checks |
| Component Version Gate | Pass | Latest run |
| Docker & app validation | Pass | Latest run |
| Stable E2E — x64, embedded x64, ARM64, embedded ARM64 | Pass | All four lanes |
| Update-path E2E | **Fail** | Stable-component lane; see blocker below |
| HAOS E2E | Pass | In-addon, embedded and external lanes; [run 47514044167](https://github.com/scollorec/ha-mcp/actions/runs/47514044167) |
| CodeQL | Pass | [run 47514044193](https://github.com/scollorec/ha-mcp/actions/runs/47514044193) |

### Outstanding blockers

1. **Stable unit shard 2/2 has three failures.**
   - `test_form_prefills_every_field_from_saved_options`: `TypeError: 'Undefined' object is not callable` at `tests/src/unit/test_config_flow.py:363`, where the test calls `marker.default()`.
   - `test_repository_matches_the_baseline`: `custom_components/ha_mcp_tools/config_flow.py` is 1,014 lines, above the repository's 1,000-line module limit. Split the flow responsibilities into a focused module rather than changing the limit.
   - `test_provider_registry_rejects_invalid_configuration`: an uppercase provider ID such as `Stitch` is accepted because parsing lowercases it before applying the ID validation. The documented registry contract requires lowercase IDs; reject non-canonical IDs or adjust the contract and test deliberately.

2. **Ruff format has one remaining change.** At `remote_mcp.py:413`, Ruff wants the `OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON` dictionary key and value on one line.

3. **The beta Core test jobs fail at pytest session finish.** Both shards report Syrupy's warning that 834 selected tests are missing from collected items. The beta job installs Core and `pytest-homeassistant` 2026.12.0 successfully, then fails while finalizing the test session. Determine whether this is a shard/collection interaction or a beta-only test-runner incompatibility; do not mark beta validation as passed.

4. **The stable-component update-path E2E fails.** In `test_component_updates_server_to_local_wheel[component@stable]`, the integration cannot import because `automation_config.py` imports `homeassistant.helpers.validation_errors.validation_errors_as_dicts`, but that module is absent in the test's Home Assistant Core 2026.11.2 image. The in-process server never reports a usable version and the test times out. The `component@working-tree` case passes. Trace the stable component package/source and restore compatibility with the supported Core API; do not weaken or skip the update-path test.

### Next actions

1. Fix the three stable unit failures and the remaining Ruff formatting diff.
2. Resolve the stable-component update-path import failure.
3. Diagnose the beta Core Syrupy collection/session-finish failure and rerun both beta shards.
4. Push the fixes, inspect all new review feedback and rerun the full applicable PR checks against the new head.
5. Complete live testing in a development Home Assistant instance: install the tested branch, configure Stitch credentials only in the write-only HA field, discover Stitch tools, invoke at least one real Stitch tool, and confirm a disabled/failing provider does not affect native HA tools or other providers.
6. Refresh ChatGPT's MCP connector catalogue and verify native Home Assistant and Stitch tools are both visible and callable. Add Fedora as a separate provider only after the Stitch path is proven.

The PR is **not ready to merge or deploy**. Passing CI alone does not replace the required live Home Assistant and Stitch verification.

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
