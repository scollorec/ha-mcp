"""Normalization for the embedded server options form."""

from __future__ import annotations

from typing import Any

from . import server_credentials
from .const import (
    DEFAULT_LOOPBACK_URL,
    DEFAULT_PIP_SPEC,
    OPT_ADMIN_TOKEN_REPLACEMENT,
    OPT_EXTERNAL_URL,
    OPT_OAUTH_CLIENT_ID,
    OPT_OAUTH_CLIENT_SECRET,
    OPT_PIP_SPEC,
    OPT_SECRET_PATH_OVERRIDE,
    OPT_SERVER_URL,
    OPT_WEBHOOK_ID_OVERRIDE,
)
from .core_mcp_options import normalize_core_mcp_options
from .remote_mcp import normalize_remote_mcp_options


def normalize_server_options(user_input: dict[str, Any]) -> dict[str, Any]:
    """Normalize submitted server options before persisting them."""
    cleaned = dict(user_input)
    if cleaned.get(OPT_PIP_SPEC, "").strip() in ("", DEFAULT_PIP_SPEC):
        cleaned[OPT_PIP_SPEC] = ""
    for key in (
        OPT_EXTERNAL_URL,
        OPT_WEBHOOK_ID_OVERRIDE,
        OPT_SECRET_PATH_OVERRIDE,
        OPT_OAUTH_CLIENT_ID,
        OPT_OAUTH_CLIENT_SECRET,
    ):
        cleaned[key] = str(cleaned.get(key, "") or "").strip()
    # The token and login never reach options; see the token-adoption path.
    for key in (
        OPT_ADMIN_TOKEN_REPLACEMENT,
        server_credentials.ADMIN_USERNAME,
        server_credentials.ADMIN_PASSWORD,
    ):
        cleaned.pop(key, None)
    cleaned[OPT_EXTERNAL_URL] = cleaned[OPT_EXTERNAL_URL].rstrip("/")
    # An empty or derived loopback URL must not become a persistent override.
    server_url = str(cleaned.get(OPT_SERVER_URL, "") or "").strip().rstrip("/")
    if server_url and server_url != DEFAULT_LOOPBACK_URL:
        cleaned[OPT_SERVER_URL] = server_url
    else:
        cleaned.pop(OPT_SERVER_URL, None)
    cleaned = normalize_remote_mcp_options(cleaned)
    return normalize_core_mcp_options(cleaned)
