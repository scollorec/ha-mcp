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

## Latest CI validation — 2 December 2026

PR [#5 — Add multi-provider MCP gateway with Google Stitch support](https://github.com/scollorec/ha-mcp/pull/5) is open as a **draft** against `master`. The current tested head at the time of this update is `0287e43d19b774666054de758cd85a6904b6aa3c`.

The first full Actions run was not green:

- [PR Validation Pipeline — failed](https://github.com/scollorec/ha-mcp/actions/runs/46967996588)
- [HAOS E2E Tests — failed](https://github.com/scollorec/ha-mcp/actions/runs/46967996551)
- [CodeQL Code Quality — passed](https://github.com/scollorec/ha-mcp/actions/runs/46967996553)

### Passing checks

- CodeQL Code Quality.
- Docker & Add-on Validation.
- Component Version Gate.
- Main E2E Validation matrix and its E2E Validation Gate.
- HACS validation.
- Mypy: no issues found across the source, proxy add-ons, and test targets (the workflow reported successful checks for 914, 12, 14 and 1,068 source files respectively).

### Failures requiring work

1. **Hassfest translations:** raw JSON examples in the English translation descriptions for `remote_mcp_provider_credentials_json` and `remote_mcp_providers_json` contain braces that HA's translation validator interprets as placeholders. Revise those descriptions to avoid invalid placeholder syntax; keep the full JSON examples in this document.
2. **Ruff lint:** eight findings, including import ordering, excessive complexity in `config_flow.py` and `remote_mcp.py`, and a reassigned `provider_id` loop variable.
3. **Formatting:** Ruff reports that three files need reformatting.
4. **Config-flow test:** `test_form_prefills_every_field_from_saved_options` fails with `TypeError: 'Undefined' object is not callable`. Fix the marker/default handling in the test or form contract, without weakening the test.
5. **Module-size ratchet:** `custom_components/ha_mcp_tools/config_flow.py` is 1,010 lines; the repository limit is 1,000. Split responsibilities into an appropriate helper module and keep imports/tests clean.
6. **Stitch negative-endpoint tests:** two cases in `test_stitch_api_key_is_not_sent_to_another_endpoint` fail because the runtime rejects the wrong host or HTTP scheme with `invalid_stitch_endpoint` before creating a proxy. This is the intended security boundary; adjust the tests to assert rejection rather than expecting a proxy transport.
7. **Beta Core test lanes:** both beta Core unit-test lanes fail during Syrupy snapshot finalization, reporting selected tests missing from collected items (834 in one lane and 419 in the other). Investigate the collection/snapshot configuration and rerun these lanes.
8. **HAOS E2E image build:** all three HAOS variants fail at the Core update stage when the test Supervisor returns HTTP 500 for `supervisor/api post /core/update`. This appears separate from the provider-registry code; retain the diagnostic artifact and retry after checking the image-build/Supervisor issue.

The main unit-test shard reported **5,685 passed, 4 failed and 67 skipped**. These results do not amount to a passing full test suite.

### Required remediation order

1. Correct the HA translation descriptions and resolve the Ruff lint/format findings.
2. Fix the config-flow form-prefill test and split `config_flow.py` below the repository's 1,000-line ceiling.
3. Correct the negative Stitch endpoint tests to reflect strict rejection of non-Stitch endpoints and HTTP.
4. Investigate the Syrupy beta Core collection mismatch.
5. Rerun focused HA-MCP config-flow and remote-provider tests, then the full PR Validation Pipeline.
6. Investigate/retry the HAOS E2E image build separately; do not classify the Supervisor HTTP 500 as a provider-registry pass.
7. Keep PR #5 in draft until the relevant checks are green and the implementation has been reviewed.

Do not install this branch in the live Home Assistant instance while the code checks remain failing.

## Live Home Assistant state at last inspection

On 2 December 2026, the connected Home Assistant instance reported:

- HA-MCP Server config entry loaded.
- Installed custom integration revision: `c9dd027`.
- No Stitch provider configured.
- Existing legacy remote endpoint option still set to a GitHub Copilot endpoint.
- The installed integration does not yet include this provider-registry feature.

No live configuration, credential or restart operation has been made as part of this development work. The live installation must not be considered Stitch-connected until the new integration is installed, the provider registry and API key are configured, and tool discovery plus a real tool invocation both succeed.

## Validation and release checklist

- [x] Initial feature code and focused tests added.
- [x] Initial GitHub Actions run completed and failures triaged.
- [ ] Fix Hassfest translation placeholder errors.
- [ ] Fix Ruff lint findings and reformat affected files.
- [ ] Fix config-flow prefill test and reduce `config_flow.py` below 1,000 lines.
- [ ] Correct the two negative Stitch endpoint tests to assert safe rejection.
- [ ] Resolve beta Core Syrupy snapshot/collection failures.
- [ ] Pass the full unit test suite.
- [ ] Pass mypy, Ruff and Hassfest.
- [ ] Pass GitHub Actions on the PR targeting `master`.
- [ ] Resolve or separately establish the cause of the HAOS E2E Supervisor 500.
- [ ] Install the tested branch in a development Home Assistant instance.
- [ ] Configure Stitch and verify tool discovery plus a real Stitch tool call.
- [ ] Verify one broken or disabled provider does not prevent the other providers from working.
- [ ] Merge and publish the validated integration update.
- [ ] Upgrade the live Home Assistant integration and configure the Stitch API key.
- [ ] Refresh ChatGPT's MCP tool catalog and verify native HA and Stitch tools are both visible and callable.
- [ ] Add Fedora as a separate provider and validate its authentication and reachability from the HA host.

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
