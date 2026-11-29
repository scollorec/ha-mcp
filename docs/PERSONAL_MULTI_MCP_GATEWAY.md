# Personal multi-MCP gateway: scope and operating notes

## Purpose

This document describes the personal gateway work in this repository, not the full upstream HA-MCP product. The goal is to make the HA-MCP server running in Home Assistant (the ha-mcp-sco instance/integration) the single MCP endpoint for ChatGPT and have it expose tools from multiple downstream MCP servers.

The first downstreams in scope are:
- **Fedora workstation MCP** — a separate workstation bridge, not part of Home Assistant.
- **Google Stitch MCP** — Google's hosted design MCP endpoint.

## Intended topology

```text
ChatGPT
  | one MCP connection
  v
HA-MCP in Home Assistant (ha-mcp-sco)
  |-- native Home Assistant tools
  |-- selected Home Assistant Core MCP connection (if separately configured)
  `-- one direct remote MCP upstream (Stitch in this feature branch)
```

HA-MCP is the intended gateway/aggregation point. Fedora MCP remains independently hosted and must not be described as running inside Home Assistant. The current code can reuse a separately selected Home Assistant Core MCP connection and can proxy one directly configured remote MCP endpoint. It is not yet a general registry that can hold any number of independently configured remote MCP servers.

ChatGPT should ultimately connect to HA-MCP for the aggregated tools. Fedora may remain a separate connector during development or recovery, but that is not the target topology.

## What the repository currently establishes

- The repository is scollorec/ha-mcp, a broad HA-MCP codebase with the Home Assistant server integration.
- The custom component has a generic remote-MCP proxy module, custom_components/ha_mcp_tools/remote_mcp.py.
- That module registers a remote MCP upstream through FastMCP proxy/provider machinery and namespaces the proxied tools.
- The current configuration surface is **one direct remote upstream** (namespace and URL). It supports an optional Bearer credential and a dedicated Google Stitch API-key credential.
- Remote credentials are stored in Home Assistant config-entry data, not ordinary options. They are not pre-filled into the options form.
- The Stitch API key is sent as X-Goog-Api-Key only when the configured endpoint uses HTTPS and the exact host stitch.googleapis.com. A saved Stitch key is not forwarded to another host. When the Stitch API key is used, a separately retained generic Bearer token is not sent to Stitch.
- The bridge to an existing Home Assistant Core MCP connection is a separate capability. It must not be conflated with the one direct remote upstream slot.
- The feature branch adds source code and unit tests for Stitch. That does **not** prove the feature has passed CI or live Home Assistant testing, nor that it has been configured in the deployed instance.

These are code-level observations, not claims that every upstream is configured or currently connected in the deployed Home Assistant instance.

## Current versus target state

| Capability | Current state in the Stitch feature branch | Target |
|---|---|---|
| Native HA-MCP tools | Provided by the HA-MCP server | Keep available |
| Remote MCP proxy | Generic proxy exists | Retain and generalize |
| Number of direct remote upstreams | One configured direct remote upstream | Multiple independently configured upstreams |
| Upstream identity | Namespace + URL | Stable per-upstream ID, namespace, URL |
| Authentication | Optional Bearer token plus dedicated Stitch API-key support | Per-upstream auth strategy |
| Secrets | Bearer token and Stitch key kept in config-entry data, not public options | Keep secrets out of options/UI readbacks, logs, chat, and Git |
| Fedora MCP | Separate workstation service; not automatically registered by this Stitch feature | Expose through an explicitly configured and verified gateway path while keeping Fedora independently hosted |
| Stitch | Code supports https://stitch.googleapis.com/mcp and X-Goog-Api-Key; not yet live-verified or configured | Connect and verify tool discovery and calls |
| ChatGPT | Can connect to HA-MCP endpoint | One connector exposing tools from HA, Fedora and Stitch |

## Configuration and security principles

1. Configure each downstream explicitly; do not infer or silently discover arbitrary network services.
2. Store credentials as Home Assistant config-entry data, not ordinary options exposed for display.
3. Never commit credentials, include them in tool output, or log their values.
4. Validate header values before sending them; reject CR/LF and bind provider-specific secrets to their intended HTTPS host.
5. Use a distinct namespace for each upstream to avoid tool-name collisions. Namespace changes can change exposed tool names and require the ChatGPT tool list to be refreshed.
6. A downstream's tools inherit that downstream's permissions. The gateway does not make a read-only upstream writable or vice versa.
7. Treat connection failures, authentication failures, and tool-list refreshes as separate concerns; report them distinctly.
8. Do not assume that a successful MCP handshake proves a downstream's protected tools can be called. Test at least one real tool operation.

## Stitch integration

The Stitch remote MCP endpoint is https://stitch.googleapis.com/mcp. Its API-key authentication uses the X-Goog-Api-Key request header.

The feature branch implements this as a dedicated password field in the HA-MCP Server options form:
- The key is kept in config-entry data, not options, and is never pre-filled on subsequent form loads.
- The key is passed only to HTTPS requests whose hostname is exactly stitch.googleapis.com.
- When the Stitch API key is selected for that endpoint, a retained generic Bearer token is not sent alongside it.
- CR and LF characters are rejected before the value is saved.
- The existing direct remote-upstream slot is reused; this does not add a multi-upstream registry.

The implementation is committed on feat/stitch-mcp-upstream and proposed in PR #4. Unit tests have been added for header selection, credential isolation, persistence, clearing, line-break rejection and the embedded-worker configuration snapshot. At the time of this document update, pytest, Ruff, mypy and live Home Assistant testing have **not yet been run**, and no Stitch key has been configured in the deployed HA instance. Do not treat the branch as ready to configure or deploy until those checks pass.

## Fedora integration

Fedora MCP is a separate workstation service. Its host, lifecycle and access controls remain independent of Home Assistant. The Home Assistant Core MCP connection selector reuses an MCP connection already configured in Home Assistant; it is a separate feature from the direct remote-upstream slot. Do not assume the selected Core connection is Fedora, and do not describe Fedora as registered through HA-MCP until its actual connection path has been confirmed.

PR #4 adds Stitch to the direct remote-upstream slot. It does not add Fedora-specific configuration or automatically discover a Fedora MCP endpoint. The gateway should not execute Fedora commands itself or merge Fedora's runtime into HA. It should proxy an explicitly configured MCP connection and preserve that service's independent lifecycle.

## Implementation sequence

| Step | Status |
|---|---|
| Document and verify the existing proxy and configuration behavior | Documented in this file; code paths reviewed |
| Add secure API-key authentication for Stitch | Implemented on feat/stitch-mcp-upstream |
| Add focused tests for credentials, headers, failures and embedded configuration | Added; execution still outstanding |
| Run unit, lint, format and type checks | Outstanding |
| Live-test Stitch through a real Home Assistant instance and LLM agent | Outstanding |
| Configure Fedora and Stitch as separate sources in HA-MCP | Outstanding; confirm the Fedora connection path first |
| Refresh the ChatGPT connector's tool catalog and verify tools from HA, Fedora and Stitch are visible and callable | Outstanding |

## Verification checklist

- [ ] Confirm the deployed HA-MCP version and whether its code includes the Stitch feature.
- [ ] Run the focused remote-MCP and config-flow unit tests, then the full unit suite.
- [ ] Run Ruff checks/formatting and mypy as required by the repository guidance.
- [ ] Live-test the branch in the selected Home Assistant dev environment with an LLM agent.
- [ ] Confirm the Fedora MCP endpoint is reachable from the HA host and verify its authentication/transport requirements.
- [ ] Configure Stitch using a key created in Stitch settings; verify both tool discovery and a real tool call.
- [ ] Verify secrets are absent from logs, options readbacks, errors and Git history.
- [ ] Verify ChatGPT sees tools from each intended source after a connector refresh.
- [ ] Confirm that two or more arbitrary direct remote MCP upstreams can be registered simultaneously before claiming general multi-upstream support.

## Scope boundary

This guide is for the personal gateway configuration and planned extension only. It is not a description of all HA-MCP features, nor proof that the target multi-upstream architecture is already implemented or deployed.
