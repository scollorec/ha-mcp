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

## Live Home Assistant state at last inspection

On 2 December 2026, the connected Home Assistant instance reported:

- HA-MCP Server config entry loaded.
- Installed custom integration revision: `c9dd027`.
- No Stitch provider configured.
- Existing legacy remote endpoint option still set to a GitHub Copilot endpoint.
- The installed integration does not yet include this provider-registry feature.

No live configuration, credential or restart operation has been made as part of this development work. The live installation must not be considered Stitch-connected until the new integration is installed, the provider registry and API key are configured, and tool discovery plus a real tool invocation both succeed.

## Validation and release checklist

- [ ] Run focused tests for the registry, credential storage, provider authentication and Core bridge compatibility.
- [ ] Run the full unit suite.
- [ ] Run Ruff lint and format checks.
- [ ] Run mypy checks.
- [ ] Pass GitHub Actions on a PR targeting `master`.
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
