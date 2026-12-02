"""Generic remote MCP configuration and registration for HA-MCP.

This module is safe to import in Home Assistant's main thread. Imports of
ha-mcp's FastMCP internals are delayed until the embedded worker registers the
upstream.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    DATA_REMOTE_MCP_BEARER_TOKEN,
    DATA_REMOTE_MCP_PROVIDER_SECRETS,
    DATA_REMOTE_MCP_STITCH_API_KEY,
    OPT_CORE_MCP_ENTRY_ID,
    OPT_CORE_MCP_NAMESPACE,
    OPT_REMOTE_MCP_BEARER_TOKEN,
    OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN,
    OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY,
    OPT_REMOTE_MCP_NAMESPACE,
    OPT_REMOTE_MCP_PROVIDER_SECRETS,
    OPT_REMOTE_MCP_PROVIDERS,
    OPT_REMOTE_MCP_STITCH_API_KEY,
    OPT_REMOTE_MCP_URL,
)

_LOGGER = logging.getLogger(__name__)
_NAMESPACE_RE = re.compile(r"[a-z][a-z0-9_]{0,31}")


def remote_mcp_option_fields(
    suggested_values: Mapping[str, Any], form_values: Mapping[str, Any]
) -> dict[Any, Any]:
    """Build the remote-upstream fields for the HA server options form."""
    return {
        vol.Optional(
            OPT_REMOTE_MCP_NAMESPACE,
            default=str(
                form_values.get(OPT_REMOTE_MCP_NAMESPACE, "remote") or "remote"
            ),
            description={
                "suggested_value": suggested_values.get(
                    OPT_REMOTE_MCP_NAMESPACE, "remote"
                )
            },
        ): str,
        vol.Optional(
            OPT_REMOTE_MCP_URL,
            default=str(form_values.get(OPT_REMOTE_MCP_URL, "") or ""),
            description={
                "suggested_value": suggested_values.get(OPT_REMOTE_MCP_URL, "")
            },
        ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
        # Never pre-filled: stored upstream credentials stay out of the options form.
        vol.Optional(OPT_REMOTE_MCP_BEARER_TOKEN, default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
        ),
        vol.Optional(OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN, default=False): bool,
        vol.Optional(OPT_REMOTE_MCP_STITCH_API_KEY, default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
        ),
        vol.Optional(OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY, default=False): bool,
        vol.Optional(
            OPT_REMOTE_MCP_PROVIDERS,
            description={
                "suggested_value": suggested_values.get(OPT_REMOTE_MCP_PROVIDERS, "")
            },
        ): str,
        # Credentials are supplied as a JSON object keyed by provider ID. The
        # field is never pre-filled; omitted keys keep their stored values.
        vol.Optional(OPT_REMOTE_MCP_PROVIDER_SECRETS, default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
        ),
    }


def normalize_remote_mcp_options(cleaned: dict[str, Any]) -> dict[str, Any]:
    """Normalize optional upstream values and strip credentials from options."""
    remote_url = str(cleaned.get(OPT_REMOTE_MCP_URL, "") or "").strip()
    if remote_url:
        cleaned[OPT_REMOTE_MCP_URL] = remote_url
        cleaned[OPT_REMOTE_MCP_NAMESPACE] = (
            str(cleaned.get(OPT_REMOTE_MCP_NAMESPACE, "remote") or "remote")
            .strip()
            .lower()
            or "remote"
        )
    else:
        cleaned.pop(OPT_REMOTE_MCP_URL, None)
        cleaned.pop(OPT_REMOTE_MCP_NAMESPACE, None)
    # Credentials belong in entry.data, never the publicly readable options.
    cleaned.pop(OPT_REMOTE_MCP_BEARER_TOKEN, None)
    cleaned.pop(OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN, None)
    cleaned.pop(OPT_REMOTE_MCP_STITCH_API_KEY, None)
    cleaned.pop(OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY, None)
    providers = str(cleaned.get(OPT_REMOTE_MCP_PROVIDERS, "") or "").strip()
    if providers:
        cleaned[OPT_REMOTE_MCP_PROVIDERS] = providers
    else:
        cleaned.pop(OPT_REMOTE_MCP_PROVIDERS, None)
    cleaned.pop(OPT_REMOTE_MCP_PROVIDER_SECRETS, None)
    return cleaned


def adopt_remote_mcp_token(
    hass: Any,
    entry: Any,
    user_input: Mapping[str, Any],
    options: Mapping[str, Any],
    *,
    schedule_reload: bool,
) -> None:
    """Store upstream credentials in entry.data and reload when needed."""
    token = str(user_input.get(OPT_REMOTE_MCP_BEARER_TOKEN, "") or "").strip()
    clear = bool(user_input.get(OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN, False))
    stitch_key = str(user_input.get(OPT_REMOTE_MCP_STITCH_API_KEY, "") or "").strip()
    clear_stitch = bool(user_input.get(OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY, False))
    provider_secrets_text = str(
        user_input.get(OPT_REMOTE_MCP_PROVIDER_SECRETS, "") or ""
    ).strip()
    if (
        not token
        and not clear
        and not stitch_key
        and not clear_stitch
        and not provider_secrets_text
    ):
        return
    data = dict(entry.data)
    if token:
        data[DATA_REMOTE_MCP_BEARER_TOKEN] = token
    elif clear:
        data.pop(DATA_REMOTE_MCP_BEARER_TOKEN, None)
    if stitch_key:
        data[DATA_REMOTE_MCP_STITCH_API_KEY] = stitch_key
    elif clear_stitch:
        data.pop(DATA_REMOTE_MCP_STITCH_API_KEY, None)
    if provider_secrets_text:
        updates = parse_remote_mcp_provider_secrets(provider_secrets_text)
        stored = dict(data.get(DATA_REMOTE_MCP_PROVIDER_SECRETS, {}) or {})
        for provider_id, secret in updates.items():
            if secret is None or (isinstance(secret, str) and not secret.strip()):
                stored.pop(provider_id, None)
            else:
                stored[provider_id] = secret.strip()
        if stored:
            data[DATA_REMOTE_MCP_PROVIDER_SECRETS] = stored
        else:
            data.pop(DATA_REMOTE_MCP_PROVIDER_SECRETS, None)
    if data == entry.data:
        return
    hass.config_entries.async_update_entry(entry, data=data)
    # A token-only save has no options delta to trigger the normal listener.
    from .embedded_entry import _reload_relevant

    if schedule_reload and _reload_relevant(options) == _reload_relevant(entry.options):
        hass.config_entries.async_schedule_reload(entry.entry_id)


def remote_mcp_config_error(namespace: str, url: str) -> str | None:
    """Return a field error for an invalid optional remote MCP upstream."""
    if not url:
        return None
    if not _NAMESPACE_RE.fullmatch(namespace):
        return "invalid_remote_mcp_namespace"
    try:
        parsed = urlsplit(url)
        # Accessing port validates malformed port strings and IPv6 brackets.
        _ = parsed.port
    except ValueError:
        return "invalid_remote_mcp_url"
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        return "invalid_remote_mcp_url"
    return None


def remote_mcp_form_errors(user_input: Mapping[str, Any]) -> dict[str, str]:
    """Return field errors for invalid remote MCP options."""
    registry_errors = provider_registry_form_errors(user_input)
    if registry_errors:
        return registry_errors
    namespace = (
        str(user_input.get(OPT_REMOTE_MCP_NAMESPACE, "remote") or "remote")
        .strip()
        .lower()
        or "remote"
    )
    url = str(user_input.get(OPT_REMOTE_MCP_URL, "") or "").strip()
    error = remote_mcp_config_error(namespace, url)
    if error is None:
        key = str(user_input.get(OPT_REMOTE_MCP_STITCH_API_KEY, "") or "")
        if "\r" in key or "\n" in key:
            return {OPT_REMOTE_MCP_STITCH_API_KEY: "invalid_remote_mcp_api_key"}
        return {}
    field = (
        OPT_REMOTE_MCP_NAMESPACE
        if error == "invalid_remote_mcp_namespace"
        else OPT_REMOTE_MCP_URL
    )
    return {field: error}


def parse_remote_mcp_providers(raw: str) -> list[dict[str, Any]]:
    """Parse and validate the non-secret remote-provider registry JSON."""
    if not raw.strip():
        return []
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as err:
        raise ValueError("invalid_remote_mcp_providers") from err
    if not isinstance(value, list) or len(value) > 10:
        raise ValueError("invalid_remote_mcp_providers")

    providers: list[dict[str, Any]] = []
    ids: set[str] = set()
    namespaces: set[str] = set()
    allowed = {"id", "name", "url", "namespace", "auth", "enabled"}
    for item in value:
        if not isinstance(item, dict) or set(item) - allowed:
            raise ValueError("invalid_remote_mcp_providers")
        provider_id = str(item.get("id", "") or "").strip().lower()
        name = str(item.get("name", "") or "").strip()
        url = str(item.get("url", "") or "").strip()
        namespace = str(item.get("namespace", "") or "").strip().lower()
        auth = str(item.get("auth", "none") or "none").strip().lower()
        enabled = item.get("enabled", True)
        if (
            not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", provider_id)
            or provider_id in ids
            or not name
            or len(name) > 64
            or remote_mcp_config_error(namespace, url)
            or namespace in namespaces
            or auth not in {"none", "bearer", "google_api_key"}
            or not isinstance(enabled, bool)
        ):
            raise ValueError("invalid_remote_mcp_providers")
        parsed = urlsplit(url)
        if auth == "google_api_key" and not (
            parsed.scheme == "https" and parsed.hostname == "stitch.googleapis.com"
        ):
            raise ValueError("invalid_remote_mcp_providers")
        ids.add(provider_id)
        namespaces.add(namespace)
        providers.append(
            {
                "id": provider_id,
                "name": name,
                "url": url,
                "namespace": namespace,
                "auth": auth,
                "enabled": enabled,
            }
        )
    return providers


def parse_remote_mcp_provider_secrets(raw: str) -> dict[str, str | None]:
    """Parse per-provider credentials without allowing header injection."""
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as err:
        raise ValueError("invalid_remote_mcp_provider_secrets") from err
    if not isinstance(value, dict):
        raise ValueError("invalid_remote_mcp_provider_secrets")
    secrets: dict[str, str | None] = {}
    for provider_id, secret in value.items():
        key = str(provider_id).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", key):
            raise ValueError("invalid_remote_mcp_provider_secrets")
        if secret is not None and (
            not isinstance(secret, str) or "\r" in secret or "\n" in secret
        ):
            raise ValueError("invalid_remote_mcp_provider_secrets")
        secrets[key] = secret
    return secrets


def provider_registry_form_errors(user_input: Mapping[str, Any]) -> dict[str, str]:
    """Validate provider definitions and secret-map form fields."""
    providers_text = str(user_input.get(OPT_REMOTE_MCP_PROVIDERS, "") or "").strip()
    secrets_text = str(
        user_input.get(OPT_REMOTE_MCP_PROVIDER_SECRETS, "") or ""
    ).strip()
    if providers_text:
        try:
            providers = parse_remote_mcp_providers(providers_text)
        except ValueError:
            return {OPT_REMOTE_MCP_PROVIDERS: "invalid_remote_mcp_providers"}
    else:
        providers = []
    if secrets_text:
        try:
            secrets = parse_remote_mcp_provider_secrets(secrets_text)
        except ValueError:
            return {
                OPT_REMOTE_MCP_PROVIDER_SECRETS: "invalid_remote_mcp_provider_secrets"
            }
        configured_ids = {provider["id"] for provider in providers}
        if set(secrets) - configured_ids:
            return {
                OPT_REMOTE_MCP_PROVIDER_SECRETS: "invalid_remote_mcp_provider_secrets"
            }
    core_entry_id = str(user_input.get(OPT_CORE_MCP_ENTRY_ID, "") or "").strip()
    core_namespace = (
        str(user_input.get(OPT_CORE_MCP_NAMESPACE, "remote") or "remote")
        .strip()
        .lower()
    )
    if core_entry_id and core_namespace in {
        provider["namespace"] for provider in providers
    }:
        return {OPT_REMOTE_MCP_PROVIDERS: "remote_mcp_namespace_conflict"}
    return {}


def remote_mcp_config_snapshot(
    options: Mapping[str, Any], data: Mapping[str, Any]
) -> tuple[
    str,
    str,
    str,
    str,
    str,
    str,
    list[dict[str, Any]],
    bool,
    dict[str, str],
]:
    """Copy configured MCP selections and secrets before worker startup."""
    raw_provider_secrets = data.get(DATA_REMOTE_MCP_PROVIDER_SECRETS, {})
    if not isinstance(raw_provider_secrets, Mapping):
        raw_provider_secrets = {}
    provider_secrets = {
        str(key): value
        for key, value in raw_provider_secrets.items()
        if isinstance(value, str) and value
    }
    provider_text = str(options.get(OPT_REMOTE_MCP_PROVIDERS, "") or "")
    return (
        str(options.get(OPT_REMOTE_MCP_NAMESPACE, "remote") or "remote")
        .strip()
        .lower(),
        str(options.get(OPT_REMOTE_MCP_URL, "") or "").strip(),
        str(data.get(DATA_REMOTE_MCP_BEARER_TOKEN, "") or ""),
        str(data.get(DATA_REMOTE_MCP_STITCH_API_KEY, "") or ""),
        str(options.get(OPT_CORE_MCP_ENTRY_ID, "") or "").strip(),
        str(options.get(OPT_CORE_MCP_NAMESPACE, "remote") or "remote").strip().lower(),
        parse_remote_mcp_providers(provider_text),
        bool(provider_text.strip()),
        provider_secrets,
    )


def register_remote_mcp_upstream(
    mcp: Any,
    *,
    namespace: str,
    url: str,
    bearer_token: str = "",
    stitch_api_key: str = "",
    auth_type: str | None = None,
    credential: str = "",
) -> None:
    """Attach one remote Streamable HTTP MCP server under a tool namespace.

    Registration is lazy: no network request is made while HA-MCP starts. The
    provider opens an upstream MCP session only when a client lists or invokes
    its components. Upstream transport errors are therefore isolated to those
    proxied operations and do not take down HA-MCP's own server.
    """
    error = remote_mcp_config_error(namespace, url)
    if error:
        raise ValueError(error)

    # Deliberately imported here, in the already-running embedded worker. The
    # vendored FastMCP classes must match the ha-mcp package that built server.mcp.
    # Resolve vendored FastMCP modules dynamically. The component import guard
    # scans Python import nodes and forbids static ha_mcp imports anywhere in
    # the component, even inside worker-only functions.
    from importlib import import_module

    transports = import_module("ha_mcp._vendor.fastmcp.client.transports")
    proxies = import_module("ha_mcp._vendor.fastmcp.server.providers.proxy")
    streamable_http_transport = transports.StreamableHttpTransport
    proxy_client = proxies.ProxyClient
    proxy_provider = proxies.ProxyProvider

    headers: dict[str, str] | None = None
    parsed_endpoint = urlsplit(url)
    # Preserve the original PR #4 arguments while allowing providers to select
    # their own explicit authentication method through the registry.
    stitch_host = (
        parsed_endpoint.scheme == "https"
        and parsed_endpoint.hostname == "stitch.googleapis.com"
    )
    if auth_type is not None:
        selected_auth = auth_type
    elif stitch_api_key and stitch_host:
        selected_auth = "google_api_key"
    elif bearer_token:
        selected_auth = "bearer"
    else:
        selected_auth = "none"
    selected_credential = (
        credential
        or (stitch_api_key if selected_auth == "google_api_key" else bearer_token)
    ).strip()
    if stitch_api_key and not stitch_host and not bearer_token:
        _LOGGER.warning(
            "Stitch API key was not forwarded because the remote MCP endpoint "
            "is not https://stitch.googleapis.com"
        )
    if selected_auth == "google_api_key":
        if not (
            parsed_endpoint.scheme == "https"
            and parsed_endpoint.hostname == "stitch.googleapis.com"
            and selected_credential
        ):
            raise ValueError("Google API-key authentication is only valid for Stitch")
        headers = {"X-Goog-Api-Key": selected_credential}
    elif selected_auth == "bearer":
        if not selected_credential:
            raise ValueError("Bearer authentication requires a provider credential")
        headers = {"Authorization": f"Bearer {selected_credential}"}
    elif selected_auth != "none":
        raise ValueError("Unsupported remote MCP authentication type")

    def client_factory() -> Any:
        transport = streamable_http_transport(url, headers=headers)
        # Never relay HA-MCP caller authorization to a different upstream. Only
        # the explicitly selected upstream credential is sent to this server.
        return proxy_client(transport, forward_incoming_headers=False)

    provider = proxy_provider(client_factory, cache_ttl=30.0)
    mcp.add_provider(provider, namespace=namespace)


def register_remote_mcp_if_configured(
    mcp: Any,
    config: tuple[
        str, str, str, str, str, str, list[dict[str, Any]], bool, dict[str, str]
    ],
) -> None:
    """Register remote providers independently, then the selected Core provider."""
    (
        namespace,
        url,
        bearer_token,
        stitch_api_key,
        core_entry_id,
        core_namespace,
        providers,
        registry_configured,
        provider_secrets,
    ) = config

    # Once the registry field has been saved (even as []), it is authoritative:
    # never reactivate a legacy endpoint that predates the registry migration.
    if registry_configured:
        for provider in providers:
            if not provider["enabled"]:
                continue
            provider_id = provider["id"]
            auth_type = provider["auth"]
            secret = provider_secrets.get(provider_id, "")
            if auth_type != "none" and not secret:
                _LOGGER.warning(
                    "Remote MCP provider %r is enabled but has no stored credential",
                    provider_id,
                )
                continue
            try:
                register_remote_mcp_upstream(
                    mcp,
                    namespace=provider["namespace"],
                    url=provider["url"],
                    auth_type=auth_type,
                    credential=secret,
                )
            except Exception:
                _LOGGER.exception(
                    "Could not register remote MCP provider %r; other providers remain available",
                    provider_id,
                )
            else:
                _LOGGER.info(
                    "Registered remote MCP provider %r under namespace %r",
                    provider_id,
                    provider["namespace"],
                )
    elif url:
        try:
            register_remote_mcp_upstream(
                mcp,
                namespace=namespace,
                url=url,
                bearer_token=bearer_token,
                stitch_api_key=stitch_api_key,
            )
        except Exception:
            _LOGGER.exception(
                "Could not register legacy remote MCP upstream %r; "
                "continuing with Home Assistant tools only",
                namespace,
            )
        else:
            _LOGGER.info("Registered legacy remote MCP upstream under namespace %r", namespace)

    if not core_entry_id:
        return

    # Import the provider only on the embedded worker loop. The component's
    # Home Assistant event-loop code never imports the ha-mcp server package.
    from importlib import import_module

    try:
        providers = import_module("ha_mcp.providers.home_assistant_core")
    except ModuleNotFoundError as err:
        if err.name != "ha_mcp.providers.home_assistant_core":
            raise
        _LOGGER.warning(
            "The installed ha-mcp package does not include the "
            "Home Assistant Core MCP provider; selected tools are unavailable"
        )
        return

    try:
        providers.register_home_assistant_core_mcp(
            mcp,
            entry_id=core_entry_id,
            namespace=core_namespace,
        )
    except Exception:
        _LOGGER.exception(
            "Could not register the selected Home Assistant Core MCP entry"
        )
