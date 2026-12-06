"""Unit tests for the embedded server's generic remote MCP provider."""

from __future__ import annotations

import json
from unittest.mock import Mock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ha_mcp_tools.const import (
    DOMAIN,
    DATA_REMOTE_MCP_BEARER_TOKEN,
    DATA_REMOTE_MCP_PROVIDER_CREDENTIALS,
    DATA_REMOTE_MCP_STITCH_API_KEY,
    OPT_CORE_MCP_ENTRY_ID,
    OPT_CORE_MCP_NAMESPACE,
    OPT_REMOTE_MCP_BEARER_TOKEN,
    OPT_REMOTE_MCP_NAMESPACE,
    OPT_REMOTE_MCP_PROVIDERS_JSON,
    OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON,
    OPT_REMOTE_MCP_STITCH_API_KEY,
    OPT_REMOTE_MCP_URL,
)
from custom_components.ha_mcp_tools.remote_mcp import (
    adopt_remote_mcp_token,
    normalize_remote_mcp_options,
    parse_remote_mcp_providers,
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


def test_legacy_bearer_credentials_require_https() -> None:
    assert remote_mcp_form_errors(
        {OPT_REMOTE_MCP_URL: ENDPOINT, OPT_REMOTE_MCP_BEARER_TOKEN: "secret"}
    ) == {OPT_REMOTE_MCP_URL: "invalid_remote_mcp_url"}


@pytest.mark.parametrize("auth_type", ["bearer", "api_key"])
def test_registry_rejects_authenticated_http_providers(auth_type: str) -> None:
    registry = json.dumps(
        [
            {
                "id": "fedora",
                "name": "Fedora",
                "url": ENDPOINT,
                "namespace": "fedora",
                "auth_type": auth_type,
            }
        ]
    )
    with pytest.raises(ValueError, match="invalid_remote_mcp_providers"):
        parse_remote_mcp_providers(registry)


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
            url="https://fedora.example/mcp",
            bearer_token="upstream-secret",
        )

        mcp.add_provider.assert_called_once()
        provider = mcp.add_provider.call_args.args[0]
        assert isinstance(provider, ProxyProvider)
        assert mcp.add_provider.call_args.kwargs == {"namespace": "fedora"}

        # Building the upstream client is local-only; it makes no HTTP request.
        provider.client_factory()
        transport = proxy_client.call_args.args[0]
        assert transport.url == "https://fedora.example/mcp"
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
        "https://stitch.googleapis.com:8443/mcp",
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
        [],
        {},
        "fedora-entry",
        "fedora_workstation",
    )


def test_explicit_empty_registry_does_not_fall_back_to_legacy_upstream() -> None:
    config = remote_mcp_config_snapshot(
        {
            OPT_REMOTE_MCP_PROVIDERS_JSON: "[]",
            OPT_REMOTE_MCP_URL: "https://stitch.googleapis.com/mcp",
            OPT_REMOTE_MCP_NAMESPACE: "stitch",
        },
        {
            DATA_REMOTE_MCP_STITCH_API_KEY: "legacy-stitch-key",
            DATA_REMOTE_MCP_PROVIDER_CREDENTIALS: {},
        },
    )

    assert config[0] == []
    assert config[1] == {}


def test_selected_core_mcp_entry_is_registered_without_a_second_url() -> None:
    """The worker setup attaches the provider using only the existing entry ID."""
    mcp = Mock()

    register_remote_mcp_if_configured(
        mcp,
        ([], {}, "fedora-entry", "fedora_workstation"),
    )

    mcp.add_provider.assert_called_once()
    provider = mcp.add_provider.call_args.args[0]
    assert isinstance(provider, HomeAssistantCoreMCPProvider)
    assert mcp.add_provider.call_args.kwargs == {"namespace": "fedora_workstation"}


def test_provider_registry_parses_stitch_and_multiple_independent_providers() -> None:
    providers = parse_remote_mcp_providers(
        """[
          {"id":"stitch","name":"Google Stitch","url":"https://stitch.googleapis.com/mcp",
           "namespace":"stitch","auth_type":"stitch_api_key","enabled":true},
          {"id":"fedora","name":"Fedora workstation","url":"http://192.168.1.55:8765/mcp",
           "namespace":"fedora","auth_type":"none","enabled":true}
        ]"""
    )
    assert [provider["id"] for provider in providers] == ["stitch", "fedora"]


@pytest.mark.parametrize(
    "registry",
    [
        "not-json",
        "{}",
        '[{"id":"Stitch","name":"Stitch","url":"https://stitch.googleapis.com/mcp","namespace":"stitch"}]',
        '[{"id":"one","name":"One","url":"https://example.com/mcp","namespace":"same"},{"id":"two","name":"Two","url":"https://example.net/mcp","namespace":"same"}]',
        '[{"id":"stitch","name":"Stitch","url":"https://example.com/mcp","namespace":"stitch","auth_type":"stitch_api_key"}]',
        '[{"id":"one","name":"One","url":"https://example.com/mcp","namespace":"one","auth_type":"api_key","auth_header":"Bad Header"}]',
        '[{"id":"one","name":"One","url":"http://example.com/mcp","namespace":"one","auth_type":"bearer"}]',
        '[{"id":"stitch","name":"Stitch","url":"https://stitch.googleapis.com:8443/mcp","namespace":"stitch","auth_type":"stitch_api_key"}]',
    ],
)
def test_provider_registry_rejects_invalid_configuration(registry: str) -> None:
    with pytest.raises(ValueError, match="invalid_remote_mcp_providers"):
        parse_remote_mcp_providers(registry)


def _entry_with_provider_registry(
    hass: HomeAssistant,
    providers: list[dict[str, object]],
    credentials: dict[str, str],
) -> MockConfigEntry:
    """Create a real Core config entry for provider credential tests."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={DATA_REMOTE_MCP_PROVIDER_CREDENTIALS: credentials},
        options={OPT_REMOTE_MCP_PROVIDERS_JSON: json.dumps(providers)},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.mark.parametrize(
    ("previous_provider", "updated_provider"),
    [
        (
            {
                "id": "stitch",
                "name": "Google Stitch",
                "url": "https://stitch.googleapis.com/mcp",
                "namespace": "stitch",
                "auth_type": "stitch_api_key",
                "enabled": True,
            },
            {
                "id": "stitch",
                "name": "Other upstream",
                "url": "https://other.example/mcp",
                "namespace": "stitch",
                "auth_type": "bearer",
                "enabled": True,
            },
        ),
        (
            {
                "id": "workspace",
                "name": "Workspace",
                "url": "https://workspace.example/mcp",
                "namespace": "workspace",
                "auth_type": "api_key",
                "auth_header": "X-Workspace-Key",
                "enabled": True,
            },
            {
                "id": "workspace",
                "name": "Workspace",
                "url": "https://workspace.example/mcp",
                "namespace": "workspace",
                "auth_type": "api_key",
                "auth_header": "X-Other-Key",
                "enabled": True,
            },
        ),
        (
            {
                "id": "workspace",
                "name": "Workspace",
                "url": "https://workspace.example/mcp",
                "namespace": "workspace",
                "auth_type": "bearer",
                "enabled": True,
            },
            {
                "id": "workspace",
                "name": "Workspace",
                "url": "https://other.example/mcp",
                "namespace": "workspace",
                "auth_type": "bearer",
                "enabled": True,
            },
        ),
    ],
)
async def test_provider_security_context_change_clears_existing_credential(
    hass: HomeAssistant,
    previous_provider: dict[str, object],
    updated_provider: dict[str, object],
) -> None:
    provider_id = str(previous_provider["id"])
    entry = _entry_with_provider_registry(
        hass, [previous_provider], {provider_id: "old-secret"}
    )
    registry = json.dumps([updated_provider])
    user_input = {OPT_REMOTE_MCP_PROVIDERS_JSON: registry}

    adopt_remote_mcp_token(
        hass,
        entry,
        user_input,
        {OPT_REMOTE_MCP_PROVIDERS_JSON: registry},
        schedule_reload=False,
    )

    assert DATA_REMOTE_MCP_PROVIDER_CREDENTIALS not in entry.data


async def test_provider_security_context_change_accepts_fresh_credential(
    hass: HomeAssistant,
) -> None:
    previous_provider = {
        "id": "stitch",
        "name": "Google Stitch",
        "url": "https://stitch.googleapis.com/mcp",
        "namespace": "stitch",
        "auth_type": "stitch_api_key",
        "enabled": True,
    }
    updated_provider = {
        "id": "stitch",
        "name": "Other upstream",
        "url": "https://other.example/mcp",
        "namespace": "stitch",
        "auth_type": "bearer",
        "enabled": True,
    }
    entry = _entry_with_provider_registry(
        hass, [previous_provider], {"stitch": "old-secret"}
    )
    registry = json.dumps([updated_provider])
    user_input = {
        OPT_REMOTE_MCP_PROVIDERS_JSON: registry,
        OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON: json.dumps(
            {"stitch": "fresh-secret"}
        ),
    }

    adopt_remote_mcp_token(
        hass,
        entry,
        user_input,
        {OPT_REMOTE_MCP_PROVIDERS_JSON: registry},
        schedule_reload=False,
    )

    assert entry.data[DATA_REMOTE_MCP_PROVIDER_CREDENTIALS] == {
        "stitch": "fresh-secret"
    }


async def test_provider_metadata_only_changes_keep_credential(
    hass: HomeAssistant,
) -> None:
    previous_provider = {
        "id": "stitch",
        "name": "Google Stitch",
        "url": "https://stitch.googleapis.com/mcp",
        "namespace": "stitch",
        "auth_type": "stitch_api_key",
        "enabled": True,
    }
    updated_provider = {
        **previous_provider,
        "name": "Google Stitch Design",
        "namespace": "google_stitch",
    }
    entry = _entry_with_provider_registry(
        hass, [previous_provider], {"stitch": "stitch-secret"}
    )
    original_data = dict(entry.data)
    registry = json.dumps([updated_provider])

    adopt_remote_mcp_token(
        hass,
        entry,
        {OPT_REMOTE_MCP_PROVIDERS_JSON: registry},
        {OPT_REMOTE_MCP_PROVIDERS_JSON: registry},
        schedule_reload=False,
    )

    assert entry.data == original_data
    assert entry.data[DATA_REMOTE_MCP_PROVIDER_CREDENTIALS] == {
        "stitch": "stitch-secret"
    }


def test_provider_registry_snapshot_keeps_secrets_separate_from_metadata() -> None:
    registry = (
        '[{"id":"stitch","name":"Google Stitch",'
        '"url":"https://stitch.googleapis.com/mcp","namespace":"stitch",'
        '"auth_type":"stitch_api_key","enabled":true}]'
    )
    config = remote_mcp_config_snapshot(
        {OPT_REMOTE_MCP_PROVIDERS_JSON: registry},
        {DATA_REMOTE_MCP_PROVIDER_CREDENTIALS: {"stitch": "secret-value"}},
    )
    assert config[0][0]["id"] == "stitch"
    assert config[1] == {"stitch": "secret-value"}
    assert "secret-value" not in str(config[0])


def test_registry_provider_api_key_header_is_configurable() -> None:
    mcp = Mock()
    with patch(
        "ha_mcp._vendor.fastmcp.server.providers.proxy.ProxyClient"
    ) as proxy_client:
        register_remote_mcp_upstream(
            mcp,
            namespace="design",
            url="https://design.example/mcp",
            auth_type="api_key",
            credential="design-secret",
            auth_header="X-Workspace-Key",
        )
        provider = mcp.add_provider.call_args.args[0]
        provider.client_factory()
        transport = proxy_client.call_args.args[0]
        assert transport.headers == {"X-Workspace-Key": "design-secret"}


def test_registry_registration_skips_disabled_and_isolates_provider_failures() -> None:
    mcp = Mock()
    providers = [
        {
            "id": "broken",
            "name": "Broken provider",
            "url": "https://broken.example/mcp",
            "namespace": "broken",
            "auth_type": "invalid",
            "enabled": True,
        },
        {
            "id": "disabled",
            "name": "Disabled provider",
            "url": "https://disabled.example/mcp",
            "namespace": "disabled",
            "auth_type": "none",
            "enabled": False,
        },
        {
            "id": "stitch",
            "name": "Google Stitch",
            "url": "https://stitch.googleapis.com/mcp",
            "namespace": "stitch",
            "auth_type": "stitch_api_key",
            "enabled": True,
        },
    ]
    with patch("ha_mcp._vendor.fastmcp.server.providers.proxy.ProxyClient"):
        register_remote_mcp_if_configured(
            mcp, (providers, {"stitch": "stitch-secret"}, "", "remote")
        )
    mcp.add_provider.assert_called_once()
    assert mcp.add_provider.call_args.kwargs == {"namespace": "stitch"}


def test_blank_registry_preserves_legacy_single_provider_settings() -> None:
    options = normalize_remote_mcp_options(
        {
            OPT_REMOTE_MCP_PROVIDERS_JSON: "",
            OPT_REMOTE_MCP_NAMESPACE: "fedora",
            OPT_REMOTE_MCP_URL: ENDPOINT,
        }
    )

    assert OPT_REMOTE_MCP_PROVIDERS_JSON not in options
    assert options[OPT_REMOTE_MCP_NAMESPACE] == "fedora"
    assert options[OPT_REMOTE_MCP_URL] == ENDPOINT


def test_legacy_single_provider_snapshot_remains_compatible() -> None:
    providers, credentials, core_entry_id, core_namespace = remote_mcp_config_snapshot(
        {
            OPT_REMOTE_MCP_NAMESPACE: "fedora",
            OPT_REMOTE_MCP_URL: ENDPOINT,
        },
        {DATA_REMOTE_MCP_BEARER_TOKEN: "fedora-secret"},
    )

    assert providers[0]["id"] == "fedora"
    assert providers[0]["auth_type"] == "bearer"
    assert credentials == {"fedora": "fedora-secret"}
    assert core_entry_id == ""
    assert core_namespace == "remote"


def test_legacy_stitch_api_key_snapshot_remains_compatible() -> None:
    providers, credentials, _, _ = remote_mcp_config_snapshot(
        {
            OPT_REMOTE_MCP_NAMESPACE: "stitch",
            OPT_REMOTE_MCP_URL: "https://stitch.googleapis.com/mcp",
        },
        {DATA_REMOTE_MCP_STITCH_API_KEY: "stitch-secret"},
    )

    assert providers[0]["auth_type"] == "stitch_api_key"
    assert credentials == {"stitch": "stitch-secret"}


@pytest.mark.parametrize("auth_type", ["bearer", "api_key"])
def test_provider_runtime_rejects_credentials_over_http(auth_type: str) -> None:
    mcp = Mock()
    with pytest.raises(ValueError, match="remote_mcp_credentials_require_https"):
        register_remote_mcp_upstream(
            mcp,
            namespace="fedora",
            url=ENDPOINT,
            auth_type=auth_type,
            credential="secret",
            auth_header="X-API-Key",
        )
    mcp.add_provider.assert_not_called()


@pytest.mark.parametrize(
    ("url", "auth_type"),
    [
        ("https://fedora.example/mcp", "bearer"),
        ("https://stitch.googleapis.com/mcp", "stitch_api_key"),
    ],
)
def test_provider_runtime_rejects_newlines_in_credentials(
    url: str, auth_type: str
) -> None:
    mcp = Mock()
    with pytest.raises(ValueError, match="invalid_remote_mcp_credential"):
        register_remote_mcp_upstream(
            mcp,
            namespace="provider",
            url=url,
            auth_type=auth_type,
            credential="secret\nInjected: value",
        )
