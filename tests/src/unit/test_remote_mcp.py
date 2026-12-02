"""Unit tests for the embedded server's generic remote MCP provider."""

from __future__ import annotations

from unittest.mock import Mock, patch

import pytest

from custom_components.ha_mcp_tools.const import (
    DATA_REMOTE_MCP_PROVIDER_SECRETS,
    DATA_REMOTE_MCP_STITCH_API_KEY,
    OPT_CORE_MCP_ENTRY_ID,
    OPT_CORE_MCP_NAMESPACE,
    OPT_REMOTE_MCP_PROVIDERS,
    OPT_REMOTE_MCP_STITCH_API_KEY,
)
from custom_components.ha_mcp_tools.remote_mcp import (
    parse_remote_mcp_provider_secrets,
    parse_remote_mcp_providers,
    provider_registry_form_errors,
    register_remote_mcp_if_configured,
    register_remote_mcp_upstream,
    remote_mcp_config_error,
    remote_mcp_config_snapshot,
    remote_mcp_form_errors,
)
from ha_mcp._vendor.fastmcp.server.providers.proxy import ProxyProvider
from ha_mcp.providers.home_assistant_core import HomeAssistantCoreMCPProvider

ENDPOINT = "http://192.168.1.55:8765/mcp"


@pytest.mark.parametrize("namespace", ["fedora", "remote", "dev_tools", "a1"])
def test_valid_remote_mcp_namespace(namespace: str) -> None:
    assert remote_mcp_config_error(namespace, ENDPOINT) is None


@pytest.mark.parametrize("namespace", ["", "Fedora", "bad name", "1remote", "x" * 33])
def test_invalid_remote_mcp_namespace(namespace: str) -> None:
    assert remote_mcp_config_error(namespace, ENDPOINT) == (
        "invalid_remote_mcp_namespace"
    )


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/mcp",
        "http:///mcp",
        "http://user:password@example.com/mcp",
        "http://example.com/mcp#fragment",
        "http://example.com:bad-port/mcp",
    ],
)
def test_invalid_remote_mcp_endpoint(url: str) -> None:
    assert remote_mcp_config_error("remote", url) == "invalid_remote_mcp_url"


def test_blank_endpoint_disables_upstream() -> None:
    assert remote_mcp_config_error("not a namespace", "") is None


@pytest.mark.parametrize(
    "api_key",
    [
        "stitch-secret\rrotated",
        "stitch-secret\nrotated",
        "stitch-secret\r",
        "stitch-secret\n",
        "stitch-secret\r\nrotated",
    ],
)
def test_stitch_api_key_rejects_line_breaks(api_key: str) -> None:
    assert remote_mcp_form_errors({OPT_REMOTE_MCP_STITCH_API_KEY: api_key}) == {
        OPT_REMOTE_MCP_STITCH_API_KEY: "invalid_remote_mcp_api_key"
    }


def test_provider_is_registered_under_namespace_and_uses_explicit_auth_only() -> None:
    mcp = Mock()

    with patch(
        "ha_mcp._vendor.fastmcp.server.providers.proxy.ProxyClient"
    ) as proxy_client:
        register_remote_mcp_upstream(
            mcp,
            namespace="fedora",
            url=ENDPOINT,
            bearer_token="upstream-secret",
        )

        mcp.add_provider.assert_called_once()
        provider = mcp.add_provider.call_args.args[0]
        assert isinstance(provider, ProxyProvider)
        assert mcp.add_provider.call_args.kwargs == {"namespace": "fedora"}

        # Building the upstream client is local-only; it makes no HTTP request.
        provider.client_factory()
        transport = proxy_client.call_args.args[0]
        assert transport.url == ENDPOINT
        assert transport.headers == {"Authorization": "Bearer upstream-secret"}
        assert proxy_client.call_args.kwargs == {"forward_incoming_headers": False}


def test_stitch_api_key_is_sent_as_google_api_key_header() -> None:
    mcp = Mock()

    with patch(
        "ha_mcp._vendor.fastmcp.server.providers.proxy.ProxyClient"
    ) as proxy_client:
        register_remote_mcp_upstream(
            mcp,
            namespace="stitch",
            url="https://stitch.googleapis.com/mcp",
            bearer_token="retained-bearer-secret",
            stitch_api_key="stitch-secret",
        )
        provider = mcp.add_provider.call_args.args[0]
        provider.client_factory()
        transport = proxy_client.call_args.args[0]
        # Stitch uses its API-key auth mode; a retained generic Bearer token
        # must not be sent to Google alongside it.
        assert transport.headers == {"X-Goog-Api-Key": "stitch-secret"}
        assert proxy_client.call_args.kwargs == {"forward_incoming_headers": False}


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/mcp",
        "https://stitch.googleapis.com.evil.example/mcp",
        "http://stitch.googleapis.com/mcp",
    ],
)
def test_stitch_api_key_is_not_sent_to_another_endpoint(url: str) -> None:
    mcp = Mock()

    with patch(
        "ha_mcp._vendor.fastmcp.server.providers.proxy.ProxyClient"
    ) as proxy_client:
        register_remote_mcp_upstream(
            mcp,
            namespace="remote",
            url=url,
            bearer_token="existing-bearer",
            stitch_api_key="stitch-secret",
        )
        provider = mcp.add_provider.call_args.args[0]
        provider.client_factory()
        transport = proxy_client.call_args.args[0]
        assert transport.headers == {"Authorization": "Bearer existing-bearer"}
        assert "X-Goog-Api-Key" not in transport.headers


def test_core_mcp_selection_is_included_in_worker_snapshot() -> None:
    """Pass the Core config-entry identity to the embedded worker, not its URL."""
    config = remote_mcp_config_snapshot(
        {
            OPT_CORE_MCP_ENTRY_ID: "fedora-entry",
            OPT_CORE_MCP_NAMESPACE: "Fedora_Workstation",
        },
        {DATA_REMOTE_MCP_STITCH_API_KEY: "stitch-secret"},
    )

    assert config == (
        "remote",
        "",
        "",
        "stitch-secret",
        "fedora-entry",
        "fedora_workstation",
        [],
        False,
        {},
    )


def test_selected_core_mcp_entry_is_registered_without_a_second_url() -> None:
    """The worker setup attaches the provider using only the existing entry ID."""
    mcp = Mock()

    register_remote_mcp_if_configured(
        mcp,
        ("remote", "", "", "", "fedora-entry", "fedora_workstation", [], False, {}),
    )

    mcp.add_provider.assert_called_once()
    provider = mcp.add_provider.call_args.args[0]
    assert isinstance(provider, HomeAssistantCoreMCPProvider)
    assert mcp.add_provider.call_args.kwargs == {"namespace": "fedora_workstation"}


def test_remote_mcp_snapshot_includes_registry_and_provider_secrets() -> None:
    provider = {
        "id": "stitch",
        "name": "Google Stitch",
        "url": "https://stitch.googleapis.com/mcp",
        "namespace": "stitch",
        "auth": "google_api_key",
        "enabled": True,
    }

    config = remote_mcp_config_snapshot(
        {OPT_REMOTE_MCP_PROVIDERS: '[{"id":"stitch","name":"Google Stitch",'
         '"url":"https://stitch.googleapis.com/mcp","namespace":"stitch",'
         '"auth":"google_api_key","enabled":true}]'},
        {DATA_REMOTE_MCP_PROVIDER_SECRETS: {"stitch": "private-stitch-key"}},
    )

    assert config[6] == [provider]
    assert config[7] is True
    assert config[8] == {"stitch": "private-stitch-key"}


def test_provider_registry_parses_multiple_providers() -> None:
    providers = parse_remote_mcp_providers(
        '[{"id":"stitch","name":"Google Stitch","url":"https://stitch.googleapis.com/mcp",'
        '"namespace":"stitch","auth":"google_api_key","enabled":true},'
        '{"id":"fedora","name":"Fedora workstation","url":"http://192.168.1.55:8765/mcp",'
        '"namespace":"fedora","auth":"none","enabled":true}]'
    )

    assert [provider["id"] for provider in providers] == ["stitch", "fedora"]
    assert [provider["namespace"] for provider in providers] == ["stitch", "fedora"]


@pytest.mark.parametrize(
    "payload",
    [
        "not-json",
        "{}",
        '[{"id":"stitch","name":"Stitch","url":"https://stitch.googleapis.com/mcp",'
        '"namespace":"same","auth":"google_api_key"},'
        '{"id":"fedora","name":"Fedora","url":"http://localhost:8765/mcp",'
        '"namespace":"same","auth":"none"}]',
        '[{"id":"stitch","name":"Stitch","url":"https://stitch.googleapis.com.evil.test/mcp",'
        '"namespace":"stitch","auth":"google_api_key"}]',
        '[{"id":"stitch","name":"Stitch","url":"https://stitch.googleapis.com/mcp",'
        '"namespace":"stitch","auth":"google_api_key","api_key":"must-not-be-here"}]',
    ],
)
def test_provider_registry_rejects_invalid_config(payload: str) -> None:
    with pytest.raises(ValueError):
        parse_remote_mcp_providers(payload)


def test_provider_secret_parser_rejects_newline_injection() -> None:
    with pytest.raises(ValueError):
        parse_remote_mcp_provider_secrets('{"stitch":"line1\\nline2"}')


def test_provider_registry_form_errors_rejects_unknown_secret_ids() -> None:
    errors = provider_registry_form_errors(
        {
            OPT_REMOTE_MCP_PROVIDERS: (
                '[{"id":"stitch","name":"Google Stitch",'
                '"url":"https://stitch.googleapis.com/mcp",'
                '"namespace":"stitch","auth":"google_api_key"}]'
            ),
            "remote_mcp_provider_secrets": '{"unknown":"secret"}',
        }
    )

    assert errors == {"remote_mcp_provider_secrets": "invalid_remote_mcp_provider_secrets"}


def test_provider_registry_uses_stitch_api_key_header() -> None:
    mcp = Mock()
    providers = [
        {
            "id": "stitch",
            "name": "Google Stitch",
            "url": "https://stitch.googleapis.com/mcp",
            "namespace": "stitch",
            "auth": "google_api_key",
            "enabled": True,
        }
    ]

    with patch(
        "ha_mcp._vendor.fastmcp.server.providers.proxy.ProxyClient"
    ) as proxy_client:
        register_remote_mcp_if_configured(
            mcp,
            ("legacy", ENDPOINT, "", "", "", "remote", providers, True, {"stitch": "stitch-key"}),
        )
        provider = mcp.add_provider.call_args.args[0]
        provider.client_factory()
        transport = proxy_client.call_args.args[0]

    assert transport.headers == {"X-Goog-Api-Key": "stitch-key"}
    assert proxy_client.call_args.kwargs == {"forward_incoming_headers": False}


def test_provider_registry_registers_providers_independently() -> None:
    mcp = Mock()
    providers = [
        {
            "id": "stitch",
            "name": "Google Stitch",
            "url": "https://stitch.googleapis.com/mcp",
            "namespace": "stitch",
            "auth": "google_api_key",
            "enabled": True,
        },
        {
            "id": "fedora",
            "name": "Fedora workstation",
            "url": ENDPOINT,
            "namespace": "fedora",
            "auth": "none",
            "enabled": True,
        },
        {
            "id": "disabled",
            "name": "Disabled provider",
            "url": ENDPOINT,
            "namespace": "disabled",
            "auth": "none",
            "enabled": False,
        },
    ]

    register_remote_mcp_if_configured(
        mcp,
        ("legacy", ENDPOINT, "", "", "", "remote", providers, True, {"stitch": "key"}),
    )

    assert [item.kwargs["namespace"] for item in mcp.add_provider.call_args_list] == [
        "stitch",
        "fedora",
    ]


def test_provider_registry_failure_does_not_block_other_providers() -> None:
    providers = [
        {
            "id": "broken",
            "name": "Broken provider",
            "url": ENDPOINT,
            "namespace": "broken",
            "auth": "none",
            "enabled": True,
        },
        {
            "id": "working",
            "name": "Working provider",
            "url": ENDPOINT,
            "namespace": "working",
            "auth": "none",
            "enabled": True,
        },
    ]

    with patch(
        "custom_components.ha_mcp_tools.remote_mcp.register_remote_mcp_upstream",
        side_effect=[RuntimeError("upstream down"), None],
    ) as register:
        register_remote_mcp_if_configured(
            Mock(),
            ("legacy", ENDPOINT, "", "", "", "remote", providers, True, {}),
        )

    assert register.call_count == 2
    assert [item.kwargs["namespace"] for item in register.call_args_list] == [
        "broken",
        "working",
    ]


def test_empty_but_configured_registry_does_not_reactivate_legacy_upstream() -> None:
    mcp = Mock()

    register_remote_mcp_if_configured(
        mcp,
        ("legacy", ENDPOINT, "", "", "", "remote", [], True, {}),
    )

    mcp.add_provider.assert_not_called()


def test_provider_registry_rejects_collision_with_core_namespace() -> None:
    errors = provider_registry_form_errors(
        {
            OPT_REMOTE_MCP_PROVIDERS: (
                '[{"id":"stitch","name":"Google Stitch",'
                '"url":"https://stitch.googleapis.com/mcp",'
                '"namespace":"remote","auth":"google_api_key"}]'
            ),
            OPT_CORE_MCP_ENTRY_ID: "existing-core-entry",
            OPT_CORE_MCP_NAMESPACE: "remote",
        }
    )

    assert errors == {OPT_REMOTE_MCP_PROVIDERS: "remote_mcp_namespace_conflict"}
