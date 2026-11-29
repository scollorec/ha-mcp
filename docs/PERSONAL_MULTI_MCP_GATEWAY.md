# Personal multi-MCP gateway: scope and operating notes

## Purpose

This document describes the personal gateway work in this repository, not the full upstream HA-MCP product. The goal is to make the HA-MCP server running in Home Assistant (the `ha-mcp-sco` instance/integration) the single MCP endpoint for ChatGPT and have it expose tools from multiple downstream MCP servers.

The first downstreams in scope are:
- **Fedora workstation MCP** — a separate workstation bridge, not part of Home Assistant.
- **Google Stitch MCP** — a remote MCP service to add next.

## Intended topology

```text
ChatGPT
  | one MCP connection
  v
HA-MCP in Home Assistant (ha-mcp-sco)
  |-- native Home Assistant tools
  |-- Fedora workstation MCP (separate downstream)
  `-- Google Stitch MCP (remote downstream)
```

HA-MCP is the gateway/aggregation point. Fedora MCP remains independently hosted and must not be described as running inside Home Assistant. ChatGPT should connect to HA-MCP for the aggregated tools; Fedora may remain a separate connector during development or recovery, but that is not the target topology.

## What the repository currently establishes

- The repository is `scollorec/ha-mcp`, a broad HA-MCP codebase with the Home Assistant server integration.
- The custom component has a generic remote-MCP proxy module, `custom_components/ha_mcp_tools/remote_mcp.py`.
- That module registers a remote MCP upstream through FastMCP proxy/provider machinery and namespaces the proxied tools.
- The current configuration surface is a single remote upstream (namespace and URL, with optional bearer-token handling). This is not yet a complete multi-upstream registry.
- The existing remote authentication model supports bearer-token credentials. It does not yet document or implement arbitrary per-upstream HTTP headers such as Stitch's `X-Goog-Api-Key`.
- The bridge to an existing Home Assistant Core MCP connection is a separate capability and should not be conflated with arbitrary remote upstreams.

These are code-level observations, not claims that every upstream is configured or currently connected in the deployed Home Assistant instance.

## Current versus target state

| Capability | Current state | Target |
|---|---|---|
| Native HA-MCP tools | Provided by the HA-MCP server | Keep available |
| Remote MCP proxy | Generic proxy exists | Retain and generalize |
| Number of remote upstreams | One configured remote upstream | Multiple independently configured upstreams |
| Upstream identity | Namespace + URL | Stable per-upstream ID, namespace, URL |
| Authentication | Optional bearer token | Per-upstream auth strategy, including custom API-key header |
| Secrets | Bearer token kept in config-entry data, not public options | Keep secret values out of options/UI readbacks, logs, chat, and Git |
| Fedora MCP | Separate workstation MCP endpoint | Aggregate through HA-MCP; keep Fedora service independently hosted |
| Stitch | Not supported by existing bearer-only auth surface | Connect using its required API-key header |
| ChatGPT | Can connect to HA-MCP endpoint | One connector exposing HA and all configured upstreams |

## Configuration and security principles

1. Configure each downstream explicitly; do not infer or silently discover arbitrary network services.
2. Store credentials as Home Assistant config-entry data, not ordinary options exposed for display.
3. Never commit credentials, include them in tool output, or log their values.
4. Validate header names and values before sending them; reject CR/LF and prevent overriding transport-controlled or authentication headers.
5. Use a distinct namespace for each upstream to avoid tool-name collisions. Namespace changes can change exposed tool names and require the ChatGPT tool list to be refreshed.
6. A downstream's tools inherit that downstream's permissions. The gateway does not make a read-only upstream writable or vice versa.
7. Treat connection failures, authentication failures, and tool-list refreshes as separate concerns; report them distinctly.

## Stitch integration notes

The planned Stitch upstream is `https://stitch.googleapis.com/mcp`. Stitch authentication uses the `X-Goog-Api-Key` request header, rather than the generic bearer-token convention currently represented by the remote-MCP configuration.

Therefore Stitch requires an explicit configurable-header capability (or a dedicated secure API-key field mapped to that header), plus tests for header delivery and secret redaction. Do not place the API key in a URL, a ChatGPT message, source code, or a committed configuration file.

## Fedora integration notes

Fedora MCP is a separate workstation service. Its host, lifecycle, and access controls remain independent of Home Assistant. The gateway should store its endpoint/configuration as one upstream entry and proxy its MCP tools; it should not execute Fedora commands itself or merge Fedora's runtime into HA.

## Implementation sequence

1. Document and verify the current proxy and configuration behavior.
2. Generalize the single-upstream settings into a multi-upstream configuration while preserving existing configuration compatibility.
3. Add secure custom-header/API-key authentication for Stitch.
4. Add focused tests for multiple namespaces, credential storage/redaction, request headers, and failures.
5. Configure Fedora and Stitch as separate upstreams in HA-MCP.
6. Refresh the ChatGPT connector's tool catalog and verify tools from HA, Fedora, and Stitch are visible and callable.

## Verification checklist

- [ ] Confirm the deployed HA-MCP version and whether its code includes the current remote proxy.
- [ ] Confirm the Fedora MCP endpoint is reachable from the HA host and its auth/transport requirements.
- [ ] Confirm Stitch's current endpoint and API-key requirements against its official documentation.
- [ ] Verify two or more upstreams can be registered simultaneously without namespace collisions.
- [ ] Verify secrets are absent from logs, options readbacks, errors, and Git history.
- [ ] Verify ChatGPT sees tools from each upstream after a connector refresh.

## Scope boundary

This guide is for the personal gateway configuration and planned extension only. It is not a description of all HA-MCP features, nor proof that the target multi-upstream architecture is already implemented or deployed.
