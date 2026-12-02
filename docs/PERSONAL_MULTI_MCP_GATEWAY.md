# Personal Multi-MCP Gateway

## Objective

Use the HA-MCP server running inside Home Assistant as the single MCP endpoint connected to ChatGPT. HA-MCP is the gateway; ChatGPT remains the AI client.

The gateway should expose native Home Assistant tools and independently configured downstream MCP providers. The first external providers are Google Stitch and the Fedora workstation MCP service.

## Intended topology

~~~text
ChatGPT
  |
  | one MCP connection
  v
HA-MCP Server in Home Assistant
  |-- native Home Assistant tools
  |-- Google Stitch MCP (remote provider)
  |-- Fedora workstation MCP (remote provider)
  '-- optional existing Home Assistant Core MCP connection
~~~

Fedora remains an independently hosted workstation service. Stitch remains Google's hosted design service. HA-MCP proxies the configured providers; it does not run their services or combine their lifecycles.

## Provider registry implementation

The feat/mcp-provider-registry branch adds a provider registry to the HA-MCP Server options form. The registry supports up to 10 independent direct remote MCP providers.

Each provider definition has these fields:

| Field | Meaning |
|---|---|
| id | Stable unique identifier used to associate the provider's secret |
| name | Human-readable provider name |
| url | Streamable HTTP MCP endpoint |
| namespace | Unique prefix for the provider's exposed tools |
| auth | none, bearer, or google_api_key |
| enabled | Whether HA-MCP registers this provider |

Provider definitions are entered as a JSON array in **Remote MCP providers (JSON)**. Example for Stitch:

~~~json
[
  {
    "id": "stitch",
    "name": "Google Stitch",
    "url": "https://stitch.googleapis.com/mcp",
    "namespace": "stitch",
    "auth": "google_api_key",
    "enabled": true
  }
]
~~~

Credentials are entered separately in the password field **Remote MCP provider credentials (JSON, password)**, keyed by provider ID:

~~~json
{"stitch": "PASTE_STITCH_API_KEY"}
~~~

Credentials are stored in the Home Assistant config entry's data, never in the readable options mapping. The field is not pre-filled. Leaving it blank preserves stored credentials; use null for a provider ID to clear that one credential. CR/LF characters are rejected.

Supported authentication modes:

- none: no upstream authentication header.
- bearer: sends that provider's credential as an Authorization Bearer header.
- google_api_key: sends X-Goog-Api-Key, and is accepted only for HTTPS requests to the exact stitch.googleapis.com hostname.

Incoming HA-MCP client authorization headers are never forwarded to downstream providers. Provider registration errors are caught independently so one invalid or unavailable provider does not prevent the others from registering. Upstream network/tool-call failures remain scoped to the provider being invoked.

Provider IDs and namespaces must be unique. Namespaces must also differ from the selected Home Assistant Core MCP provider's namespace.

## Backward compatibility and migration

The older single remote-upstream fields remain available for backwards compatibility. They are used only until the provider registry field has been saved.

Once the registry is saved, it is authoritative. This includes an explicit empty array ([]), which disables the legacy single upstream rather than unexpectedly reactivating an old endpoint. The separately selected Home Assistant Core MCP connection remains independent and can coexist with all registry providers.

The existing legacy endpoint currently saved in the live HA instance is a GitHub Copilot MCP URL. That value is not part of the target architecture. Configuring a registry makes the registry authoritative without requiring the legacy value to be deleted first.

## Google Stitch

- Endpoint: https://stitch.googleapis.com/mcp
- Authentication: Google Stitch API key in X-Goog-Api-Key
- Registry ID: stitch
- Suggested namespace: stitch
- Required verification: discover Stitch tools through HA-MCP, invoke at least one real Stitch tool, and confirm the tools are visible to ChatGPT after refreshing its MCP connector.

The earlier feat/stitch-mcp-upstream implementation added Stitch authentication to the one-direct-upstream design. The new registry branch carries that authentication into the multi-provider design so Stitch no longer occupies or replaces a single shared upstream slot.

## Fedora workstation MCP

Fedora remains a separate workstation MCP service. Configure it as another registry entry after confirming its endpoint is reachable from the Home Assistant host and its authentication requirements are known. Example shape (use the real endpoint and auth mode verified on the HA host):

~~~json
{
  "id": "fedora",
  "name": "Fedora workstation",
  "url": "http://<fedora-host>:8765/mcp",
  "namespace": "fedora",
  "auth": "none",
  "enabled": true
}
~~~

Do not assume that the separately selected Home Assistant Core MCP connection is Fedora. Do not describe Fedora as connected through HA-MCP until the direct provider has been verified.

## Implementation status

| Work item | Status |
|---|---|
| Stitch API-key header forwarding and host restriction | Implemented |
| Multiple remote provider definitions and namespaces | Implemented on branch |
| Per-provider credentials stored outside options | Implemented on branch |
| Provider enable/disable | Implemented on branch |
| Independent provider registration failure handling | Implemented on branch |
| Legacy configuration fallback and explicit registry migration | Implemented on branch |
| Unit tests for validation, credential storage and failure isolation | Added; execution outstanding |
| Ruff, formatting and mypy | Outstanding |
| GitHub Actions validation | Outstanding |
| Live HA test and Stitch invocation | Outstanding |
| ChatGPT discovery test | Outstanding |
| Fedora endpoint connectivity/auth verification | Outstanding |

The live Home Assistant instance was inspected on 2 December 2026. Its HA-MCP Server integration is loaded, but it is still running the previously installed component version and the registry fields are not yet available there. No Stitch provider is configured in the live instance. Do not claim Stitch is connected until it has passed live discovery and invocation tests.

## Verification and deployment checklist

1. Run the focused remote MCP and config-flow tests, then the full unit suite.
2. Run Ruff lint/format checks and mypy.
3. Open a pull request targeting master so the repository's PR validation workflow runs.
4. Fix any failed CI lanes and review the final diff.
5. Install the validated build in a development Home Assistant instance, configure Stitch's endpoint and API key, and test tool discovery plus a real invocation.
6. Deploy the validated release to the live Home Assistant integration.
7. Refresh the ChatGPT MCP connector's tool catalog and verify Stitch tools are discoverable and callable through HA-MCP.
8. Configure Fedora as a second provider after verifying reachability and its authentication mode from the HA host.
9. Verify that provider secrets never appear in logs, options readbacks, errors, or Git history.

## Scope

This repository changes only HA-MCP and its Home Assistant custom component. It does not change Home Assistant Core, Fedora MCP, HA Sentinel, Android-nav, or ChatGPT itself.
