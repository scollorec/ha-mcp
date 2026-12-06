"""Remote MCP provider registry and registration for HA-MCP.

The options form stores provider metadata; credentials live only in config-entry
data. FastMCP imports are delayed until registration inside the embedded worker.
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
    DATA_REMOTE_MCP_PROVIDER_CREDENTIALS,
    DATA_REMOTE_MCP_STITCH_API_KEY,
    OPT_CORE_MCP_ENTRY_ID,
    OPT_CORE_MCP_NAMESPACE,
    OPT_REMOTE_MCP_BEARER_TOKEN,
    OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN,
    OPT_REMOTE_MCP_CLEAR_PROVIDER_CREDENTIALS,
    OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY,
    OPT_REMOTE_MCP_NAMESPACE,
    OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON,
    OPT_REMOTE_MCP_PROVIDERS_JSON,
    OPT_REMOTE_MCP_STITCH_API_KEY,
    OPT_REMOTE_MCP_URL,
)

_LOGGER = logging.getLogger(__name__)
_NAMESPACE_RE = re.compile(r"[a-z][a-z0-9_]{0,31}")
_PROVIDER_ID_RE = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_HEADER_RE = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")

AUTH_NONE = "none"
AUTH_BEARER = "bearer"
AUTH_API_KEY = "api_key"
AUTH_STITCH_API_KEY = "stitch_api_key"
_AUTH_TYPES = {AUTH_NONE, AUTH_BEARER, AUTH_API_KEY, AUTH_STITCH_API_KEY}
_MAX_PROVIDERS = 20


def _valid_remote_url(url: str) -> bool:
    """Return whether a provider URL is a valid HTTP(S) MCP endpoint."""
    try:
        parsed = urlsplit(url)
        _ = parsed.port
    except ValueError:
        return False
    return bool(
        parsed.scheme in ("http", "https")
        and parsed.hostname
        and parsed.username is None
        and parsed.password is None
        and not parsed.fragment
    )


def _parse_remote_mcp_provider(
    item: Any, seen_ids: set[str], seen_namespaces: set[str]
) -> dict[str, Any]:
    """Validate and normalize one provider entry."""
    if not isinstance(item, dict):
        raise ValueError("invalid_remote_mcp_providers")
    provider_id = str(item.get("id", "")).strip()
    name = str(item.get("name", "")).strip()
    url = str(item.get("url", "")).strip()
    namespace = str(item.get("namespace", "")).strip().lower()
    auth_type = str(item.get("auth_type", AUTH_NONE)).strip().lower()
    enabled = item.get("enabled", True)
    auth_header = str(item.get("auth_header", "X-API-Key")).strip()

    if (
        not _PROVIDER_ID_RE.fullmatch(provider_id)
        or not name
        or len(name) > 80
        or not _NAMESPACE_RE.fullmatch(namespace)
        or not _valid_remote_url(url)
        or auth_type not in _AUTH_TYPES
        or not isinstance(enabled, bool)
        or provider_id in seen_ids
        or namespace in seen_namespaces
    ):
        raise ValueError("invalid_remote_mcp_providers")

    parsed_url = urlsplit(url)
    if auth_type != AUTH_NONE and parsed_url.scheme != "https":
        raise ValueError("invalid_remote_mcp_providers")
    if auth_type == AUTH_STITCH_API_KEY and not (
        parsed_url.scheme == "https"
        and parsed_url.hostname == "stitch.googleapis.com"
        and parsed_url.port in (None, 443)
    ):
        raise ValueError("invalid_remote_mcp_providers")
    if auth_type == AUTH_API_KEY:
        forbidden_headers = {
            "authorization",
            "proxy-authorization",
            "host",
            "cookie",
            "set-cookie",
            "content-length",
            "connection",
            "transfer-encoding",
        }
        if (
            not _HEADER_RE.fullmatch(auth_header)
            or auth_header.lower() in forbidden_headers
        ):
            raise ValueError("invalid_remote_mcp_providers")
    else:
        auth_header = ""

    provider = {
        "id": provider_id,
        "name": name,
        "url": url,
        "namespace": namespace,
        "auth_type": auth_type,
        "enabled": enabled,
    }
    if auth_header:
        provider["auth_header"] = auth_header
    seen_ids.add(provider_id)
    seen_namespaces.add(namespace)
    return provider


def parse_remote_mcp_providers(raw: Any) -> list[dict[str, Any]]:
    """Parse and validate the JSON provider registry.

    Expected shape:
    [{"id":"stitch","name":"Google Stitch","url":"https://stitch.googleapis.com/mcp",
      "namespace":"stitch","auth_type":"stitch_api_key","enabled":true}]
    Secrets are deliberately excluded from this structure.
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw or "[]")
        except json.JSONDecodeError as err:
            raise ValueError("invalid_remote_mcp_providers") from err
    else:
        parsed = raw
    if not isinstance(parsed, list) or len(parsed) > _MAX_PROVIDERS:
        raise ValueError("invalid_remote_mcp_providers")

    seen_ids: set[str] = set()
    seen_namespaces: set[str] = set()
    return [
        _parse_remote_mcp_provider(item, seen_ids, seen_namespaces) for item in parsed
    ]


def _parse_provider_credentials(raw: Any) -> dict[str, str]:
    """Parse one-time credential updates; never persist this form value."""
    if raw in (None, ""):
        return {}
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as err:
        raise ValueError("invalid_remote_mcp_credentials") from err
    if not isinstance(parsed, dict):
        raise ValueError("invalid_remote_mcp_credentials")
    credentials: dict[str, str] = {}
    for provider_id, secret in parsed.items():
        key = str(provider_id).strip().lower()
        if (
            not _PROVIDER_ID_RE.fullmatch(key)
            or not isinstance(secret, str)
            or not secret.strip()
            or "\r" in secret
            or "\n" in secret
        ):
            raise ValueError("invalid_remote_mcp_credentials")
        credentials[key] = secret.strip()
    return credentials


def remote_mcp_option_fields(
    suggested_values: Mapping[str, Any], form_values: Mapping[str, Any]
) -> dict[Any, Any]:
    """Build the provider-registry and legacy-compatibility options fields."""
    return {
        vol.Optional(
            OPT_REMOTE_MCP_PROVIDERS_JSON,
            description={
                "suggested_value": suggested_values.get(
                    OPT_REMOTE_MCP_PROVIDERS_JSON, ""
                )
            },
        ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT, multiline=True)),
        # Secret updates are never pre-filled and are removed before options save.
        vol.Optional(
            OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON, default=""
        ): TextSelector(
            TextSelectorConfig(
                type=TextSelectorType.PASSWORD,
                autocomplete="off",
            )
        ),
        vol.Optional(OPT_REMOTE_MCP_CLEAR_PROVIDER_CREDENTIALS, default=""): str,
        # Retain the legacy fields during migration. Once a registry is submitted,
        # its presence takes precedence and these old settings are removed.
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
            description={
                "suggested_value": suggested_values.get(OPT_REMOTE_MCP_URL, "")
            },
        ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
        vol.Optional(OPT_REMOTE_MCP_BEARER_TOKEN, default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
        ),
        vol.Optional(OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN, default=False): bool,
        vol.Optional(OPT_REMOTE_MCP_STITCH_API_KEY, default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
        ),
        vol.Optional(OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY, default=False): bool,
    }


def normalize_remote_mcp_options(cleaned: dict[str, Any]) -> dict[str, Any]:
    """Normalize registry metadata and strip every credential input from options."""
    registry_value = str(cleaned.get(OPT_REMOTE_MCP_PROVIDERS_JSON, "") or "").strip()
    if registry_value:
        providers = parse_remote_mcp_providers(registry_value)
        cleaned[OPT_REMOTE_MCP_PROVIDERS_JSON] = json.dumps(
            providers, separators=(",", ":"), sort_keys=True
        )
        # The new registry replaces the legacy single-remote slot.
        for key in (OPT_REMOTE_MCP_NAMESPACE, OPT_REMOTE_MCP_URL):
            cleaned.pop(key, None)
    else:
        cleaned.pop(OPT_REMOTE_MCP_PROVIDERS_JSON, None)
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

    for key in (
        OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON,
        OPT_REMOTE_MCP_CLEAR_PROVIDER_CREDENTIALS,
        OPT_REMOTE_MCP_BEARER_TOKEN,
        OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN,
        OPT_REMOTE_MCP_STITCH_API_KEY,
        OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY,
    ):
        cleaned.pop(key, None)
    return cleaned


def _update_registry_credentials(
    data: dict[str, Any],
    entry: Any,
    user_input: Mapping[str, Any],
    registry_value: str,
) -> bool | None:
    """Update registry-owned credentials; return None for legacy settings."""
    if not registry_value:
        if (
            OPT_REMOTE_MCP_PROVIDERS_JSON in user_input
            and OPT_REMOTE_MCP_PROVIDERS_JSON in entry.options
        ):
            data.pop(DATA_REMOTE_MCP_PROVIDER_CREDENTIALS, None)
            data.pop(DATA_REMOTE_MCP_BEARER_TOKEN, None)
            data.pop(DATA_REMOTE_MCP_STITCH_API_KEY, None)
            return bool(data != entry.data)
        return None

    providers = parse_remote_mcp_providers(registry_value)
    providers_by_id = {provider["id"]: provider for provider in providers}
    current = data.get(DATA_REMOTE_MCP_PROVIDER_CREDENTIALS, {})
    credentials = dict(current) if isinstance(current, dict) else {}

    # A secret is bound to the provider's exact destination and auth semantics.
    # Reusing a Stitch key after changing the provider to another URL or auth
    # mode could disclose that key to a different upstream.
    previous_registry = entry.options.get(OPT_REMOTE_MCP_PROVIDERS_JSON)
    try:
        previous_providers = {
            provider["id"]: provider
            for provider in parse_remote_mcp_providers(previous_registry)
        }
    except ValueError:
        # An invalid or missing prior registry provides no trustworthy binding.
        previous_providers = {}

    valid_auth_ids = {
        provider["id"] for provider in providers if provider["auth_type"] != AUTH_NONE
    }
    for provider_id in list(credentials):
        previous = previous_providers.get(provider_id)
        updated = providers_by_id.get(provider_id)
        if (
            provider_id not in valid_auth_ids
            or previous is None
            or updated is None
            or any(
                previous.get(field, "") != updated.get(field, "")
                for field in ("url", "auth_type", "auth_header")
            )
        ):
            credentials.pop(provider_id, None)
    clear_ids = user_input.get(OPT_REMOTE_MCP_CLEAR_PROVIDER_CREDENTIALS, "") or ""
    for raw_provider_id in str(clear_ids).split(","):
        provider_id = raw_provider_id.strip().lower()
        if provider_id:
            credentials.pop(provider_id, None)

    updates = _parse_provider_credentials(
        user_input.get(OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON)
    )
    if not set(updates).issubset(valid_auth_ids):
        raise ValueError("invalid_remote_mcp_credentials")
    credentials.update(updates)
    if credentials:
        data[DATA_REMOTE_MCP_PROVIDER_CREDENTIALS] = credentials
    else:
        data.pop(DATA_REMOTE_MCP_PROVIDER_CREDENTIALS, None)

    # The provider registry owns credentials from this point forward.
    data.pop(DATA_REMOTE_MCP_BEARER_TOKEN, None)
    data.pop(DATA_REMOTE_MCP_STITCH_API_KEY, None)
    return bool(data != entry.data)


def _update_legacy_credentials(
    data: dict[str, Any], user_input: Mapping[str, Any]
) -> None:
    """Update credentials belonging to the legacy single-provider config."""
    token = str(user_input.get(OPT_REMOTE_MCP_BEARER_TOKEN, "") or "").strip()
    clear = bool(user_input.get(OPT_REMOTE_MCP_CLEAR_BEARER_TOKEN, False))
    stitch_key = str(user_input.get(OPT_REMOTE_MCP_STITCH_API_KEY, "") or "").strip()
    clear_stitch = bool(user_input.get(OPT_REMOTE_MCP_CLEAR_STITCH_API_KEY, False))
    if token:
        data[DATA_REMOTE_MCP_BEARER_TOKEN] = token
    elif clear:
        data.pop(DATA_REMOTE_MCP_BEARER_TOKEN, None)
    if stitch_key:
        data[DATA_REMOTE_MCP_STITCH_API_KEY] = stitch_key
    elif clear_stitch:
        data.pop(DATA_REMOTE_MCP_STITCH_API_KEY, None)


def adopt_remote_mcp_token(
    hass: Any,
    entry: Any,
    user_input: Mapping[str, Any],
    options: Mapping[str, Any],
    *,
    schedule_reload: bool,
) -> None:
    """Store provider secrets in entry.data, never in options or form readbacks."""
    data = dict(entry.data)
    registry_value = str(
        user_input.get(OPT_REMOTE_MCP_PROVIDERS_JSON, "") or ""
    ).strip()
    changed = _update_registry_credentials(data, entry, user_input, registry_value)
    if changed is None:
        _update_legacy_credentials(data, user_input)
        changed = data != entry.data

    if not changed:
        return
    hass.config_entries.async_update_entry(entry, data=data)
    from .embedded_entry import _reload_relevant

    if schedule_reload and _reload_relevant(options) == _reload_relevant(entry.options):
        hass.config_entries.async_schedule_reload(entry.entry_id)


def remote_mcp_config_error(namespace: str, url: str) -> str | None:
    """Return a field error for an invalid optional remote MCP upstream."""
    if not url:
        return None
    if not _NAMESPACE_RE.fullmatch(namespace):
        return "invalid_remote_mcp_namespace"
    return None if _valid_remote_url(url) else "invalid_remote_mcp_url"


def remote_mcp_form_errors(user_input: Mapping[str, Any]) -> dict[str, str]:
    """Return field errors for invalid registry, credentials or legacy settings."""
    registry_value = str(
        user_input.get(OPT_REMOTE_MCP_PROVIDERS_JSON, "") or ""
    ).strip()
    if registry_value:
        try:
            providers = parse_remote_mcp_providers(registry_value)
            credentials = _parse_provider_credentials(
                user_input.get(OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON)
            )
        except ValueError as err:
            field = (
                OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON
                if str(err) == "invalid_remote_mcp_credentials"
                else OPT_REMOTE_MCP_PROVIDERS_JSON
            )
            return {field: str(err)}

        provider_ids = {provider["id"] for provider in providers}
        if not set(credentials).issubset(provider_ids):
            return {
                OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON: "invalid_remote_mcp_credentials"
            }
        no_auth_ids = {
            provider["id"]
            for provider in providers
            if provider["auth_type"] == AUTH_NONE
        }
        if set(credentials).intersection(no_auth_ids):
            return {
                OPT_REMOTE_MCP_PROVIDER_CREDENTIALS_JSON: "invalid_remote_mcp_credentials"
            }
        clear_ids = {
            item.strip().lower()
            for item in str(
                user_input.get(OPT_REMOTE_MCP_CLEAR_PROVIDER_CREDENTIALS, "") or ""
            ).split(",")
            if item.strip()
        }
        if not clear_ids.issubset(provider_ids):
            return {
                OPT_REMOTE_MCP_CLEAR_PROVIDER_CREDENTIALS: "invalid_remote_mcp_credentials"
            }
        core_entry = str(user_input.get(OPT_CORE_MCP_ENTRY_ID, "") or "")
        core_namespace = (
            str(user_input.get(OPT_CORE_MCP_NAMESPACE, "remote") or "remote")
            .strip()
            .lower()
        )
        if core_entry and any(
            provider["namespace"] == core_namespace for provider in providers
        ):
            return {OPT_REMOTE_MCP_PROVIDERS_JSON: "duplicate_remote_mcp_namespace"}
        return {}

    namespace = (
        str(user_input.get(OPT_REMOTE_MCP_NAMESPACE, "remote") or "remote")
        .strip()
        .lower()
        or "remote"
    )
    url = str(user_input.get(OPT_REMOTE_MCP_URL, "") or "").strip()
    error = remote_mcp_config_error(namespace, url)
    if error:
        field = (
            OPT_REMOTE_MCP_NAMESPACE
            if error == "invalid_remote_mcp_namespace"
            else OPT_REMOTE_MCP_URL
        )
        return {field: error}
    bearer_token = str(user_input.get(OPT_REMOTE_MCP_BEARER_TOKEN, "") or "").strip()
    if bearer_token and url and urlsplit(url).scheme != "https":
        return {OPT_REMOTE_MCP_URL: "invalid_remote_mcp_url"}
    key = str(user_input.get(OPT_REMOTE_MCP_STITCH_API_KEY, "") or "")
    if "\r" in key or "\n" in key:
        return {OPT_REMOTE_MCP_STITCH_API_KEY: "invalid_remote_mcp_api_key"}
    return {}


def remote_mcp_config_snapshot(
    options: Mapping[str, Any], data: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, str], str, str]:
    """Copy provider metadata and secrets before the embedded worker starts."""
    core_entry_id = str(options.get(OPT_CORE_MCP_ENTRY_ID, "") or "").strip()
    core_namespace = (
        str(options.get(OPT_CORE_MCP_NAMESPACE, "remote") or "remote").strip().lower()
    )
    if OPT_REMOTE_MCP_PROVIDERS_JSON in options:
        providers = parse_remote_mcp_providers(options[OPT_REMOTE_MCP_PROVIDERS_JSON])
        raw_credentials = data.get(DATA_REMOTE_MCP_PROVIDER_CREDENTIALS, {})
        credentials = (
            {str(key): str(value) for key, value in raw_credentials.items()}
            if isinstance(raw_credentials, Mapping)
            else {}
        )
        return providers, credentials, core_entry_id, core_namespace

    # Backward compatibility for entries created before the provider registry.
    url = str(options.get(OPT_REMOTE_MCP_URL, "") or "").strip()
    namespace = (
        str(options.get(OPT_REMOTE_MCP_NAMESPACE, "remote") or "remote").strip().lower()
    )
    bearer = str(data.get(DATA_REMOTE_MCP_BEARER_TOKEN, "") or "")
    stitch_key = str(data.get(DATA_REMOTE_MCP_STITCH_API_KEY, "") or "")
    legacy_providers: list[dict[str, Any]] = []
    legacy_credentials: dict[str, str] = {}
    if url:
        parsed = urlsplit(url)
        provider_id = re.sub(r"[^a-z0-9_-]", "-", namespace)[:48] or "legacy"
        auth_type = AUTH_BEARER if bearer else AUTH_NONE
        if (
            stitch_key
            and parsed.scheme == "https"
            and parsed.hostname == "stitch.googleapis.com"
        ):
            auth_type = AUTH_STITCH_API_KEY
            legacy_credentials[provider_id] = stitch_key
        elif bearer:
            legacy_credentials[provider_id] = bearer
        legacy_providers.append(
            {
                "id": provider_id,
                "name": namespace.replace("_", " ").title(),
                "url": url,
                "namespace": namespace,
                "auth_type": auth_type,
                "enabled": True,
            }
        )
    return legacy_providers, legacy_credentials, core_entry_id, core_namespace


def _legacy_provider_auth(
    url: str, bearer_token: str, stitch_api_key: str
) -> tuple[str, str]:
    """Choose legacy credentials without sending a Stitch key to another host."""
    parsed = urlsplit(url)
    if (
        stitch_api_key
        and parsed.scheme == "https"
        and parsed.hostname == "stitch.googleapis.com"
        and parsed.port in (None, 443)
    ):
        return AUTH_STITCH_API_KEY, stitch_api_key.strip()
    if bearer_token:
        return AUTH_BEARER, bearer_token.strip()
    return AUTH_NONE, ""


def _provider_auth_headers(
    auth_type: str, url: str, secret: str, auth_header: str
) -> dict[str, str] | None:
    """Build the explicit upstream authentication headers."""
    if auth_type == AUTH_NONE:
        return None
    parsed_url = urlsplit(url)
    if parsed_url.scheme != "https":
        raise ValueError("remote_mcp_credentials_require_https")
    if not secret:
        raise ValueError("missing_remote_mcp_credential")
    if "\r" in secret or "\n" in secret:
        raise ValueError("invalid_remote_mcp_credential")
    if auth_type == AUTH_BEARER:
        return {"Authorization": f"Bearer {secret}"}
    if auth_type == AUTH_API_KEY:
        forbidden_headers = {
            "authorization",
            "proxy-authorization",
            "host",
            "cookie",
            "set-cookie",
            "content-length",
            "connection",
            "transfer-encoding",
        }
        if (
            not _HEADER_RE.fullmatch(auth_header)
            or auth_header.lower() in forbidden_headers
        ):
            raise ValueError("invalid_remote_mcp_api_header")
        return {auth_header: secret}
    if auth_type == AUTH_STITCH_API_KEY:
        if (
            parsed_url.scheme != "https"
            or parsed_url.hostname != "stitch.googleapis.com"
            or parsed_url.port not in (None, 443)
        ):
            raise ValueError("invalid_stitch_endpoint")
        return {"X-Goog-Api-Key": secret}
    raise ValueError("invalid_remote_mcp_auth_type")


def register_remote_mcp_upstream(
    mcp: Any,
    *,
    namespace: str,
    url: str,
    bearer_token: str = "",
    stitch_api_key: str = "",
    auth_type: str | None = None,
    credential: str = "",
    auth_header: str = "",
) -> None:
    """Attach one remote Streamable HTTP MCP server under a tool namespace.

    Registration is lazy: no network request is made during HA-MCP startup.
    Each upstream is registered independently so one unavailable provider
    cannot prevent the others or native Home Assistant tools from starting.
    """
    error = remote_mcp_config_error(namespace, url)
    if error:
        raise ValueError(error)

    from importlib import import_module

    transports = import_module("ha_mcp._vendor.fastmcp.client.transports")
    proxies = import_module("ha_mcp._vendor.fastmcp.server.providers.proxy")
    streamable_http_transport = transports.StreamableHttpTransport
    proxy_client = proxies.ProxyClient
    proxy_provider = proxies.ProxyProvider

    secret = credential.strip()
    if auth_type is None:
        auth_type, secret = _legacy_provider_auth(url, bearer_token, stitch_api_key)
    headers = _provider_auth_headers(auth_type, url, secret, auth_header)

    def client_factory() -> Any:
        transport = streamable_http_transport(url, headers=headers)
        return proxy_client(transport, forward_incoming_headers=False)

    provider = proxy_provider(client_factory, cache_ttl=30.0)
    mcp.add_provider(provider, namespace=namespace)


def register_remote_mcp_if_configured(
    mcp: Any, config: tuple[list[dict[str, Any]], dict[str, str], str, str]
) -> None:
    """Register configured external providers and the selected Core MCP bridge."""
    providers_config, credentials, core_entry_id, core_namespace = config
    for provider in providers_config:
        if not provider.get("enabled", True):
            continue
        provider_id = str(provider["id"])
        namespace = str(provider["namespace"])
        try:
            credential = credentials.get(provider_id, "")
            register_remote_mcp_upstream(
                mcp,
                namespace=namespace,
                url=str(provider["url"]),
                auth_type=str(provider.get("auth_type", AUTH_NONE)),
                credential=credential,
                auth_header=str(provider.get("auth_header", "")),
            )
        except Exception:
            _LOGGER.exception(
                "Could not register remote MCP provider %r; continuing with other providers",
                provider_id,
            )
        else:
            _LOGGER.info(
                "Registered remote MCP provider %r under namespace %r",
                provider_id,
                namespace,
            )

    if not core_entry_id:
        return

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
