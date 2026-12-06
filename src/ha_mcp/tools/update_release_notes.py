"""Release-note retrieval and Core response compatibility helpers."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any

import httpx

_LOGGER = logging.getLogger(__name__)


def normalize_release_notes_payload(
    payload: Any,
) -> tuple[str | None, list[dict[str, Any]]]:
    """Normalize legacy string and Core 2026.12 structured responses."""
    if isinstance(payload, str):
        return (payload or None), []

    if not isinstance(payload, Mapping):
        return None, []

    notes = payload.get("release_notes")
    raw_messages = payload.get("messages", [])
    messages = (
        [dict(message) for message in raw_messages if isinstance(message, Mapping)]
        if isinstance(raw_messages, list)
        else []
    )
    return (notes if isinstance(notes, str) and notes else None), messages


async def _try_raw_cdn(
    http_client: httpx.AsyncClient, owner: str, repo: str, tag: str
) -> dict[str, str] | None:
    """Try conventional changelog paths on GitHub's raw content CDN."""
    raw_base = f"https://raw.githubusercontent.com/{owner}/{repo}/{tag}"
    changelog_paths = [
        "CHANGELOG.md",
        "RELEASES.md",
        "RELEASE_NOTES.md",
        f"docs/releases/{tag}.md",
        "docs/CHANGELOG.md",
    ]
    for path in changelog_paths:
        raw_url = f"{raw_base}/{path}"
        try:
            response = await http_client.get(
                raw_url,
                headers={"User-Agent": "HomeAssistant-MCP-Server"},
            )
            if response.status_code == 200:
                content = response.text
                if content and len(content) > 50:
                    _LOGGER.debug(
                        "Successfully fetched release notes from raw CDN: %s", raw_url
                    )
                    return {"notes": content, "source": "github_raw"}
        except httpx.RequestError as raw_error:
            _LOGGER.debug("Failed to fetch from %s: %s", raw_url, raw_error)
    return None


async def _fetch_github_release_notes(release_url: str) -> dict[str, str] | None:
    """Fetch a release body from GitHub API with raw-CDN fallback."""
    try:
        github_pattern = (
            r"https://github\.com/([^/]+)/([^/]+)/releases(?:/tag)?/([^/?#]+)"
        )
        match = re.match(github_pattern, release_url)
        if not match:
            _LOGGER.debug("Could not parse GitHub URL: %s", release_url)
            return None

        owner, repo, tag = match.groups()
        async with httpx.AsyncClient(timeout=15.0) as http_client:
            api_url = f"https://api.github.com/repos/{owner}/{repo}/releases/tags/{tag}"
            response = await http_client.get(
                api_url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "HomeAssistant-MCP-Server",
                },
            )

            if response.status_code == 200:
                release_data = response.json()
                body = release_data.get("body", "")
                if body:
                    return {"notes": str(body), "source": "github_api"}
            elif response.status_code == 403:
                remaining = response.headers.get("X-RateLimit-Remaining", "0")
                if remaining == "0":
                    _LOGGER.warning(
                        "GitHub API rate limit exceeded for %s; "
                        "trying raw CDN fallback",
                        api_url,
                    )
            else:
                _LOGGER.debug(
                    "GitHub API returned status %s for %s",
                    response.status_code,
                    api_url,
                )

            cdn_result = await _try_raw_cdn(http_client, owner, repo, tag)
            if cdn_result:
                return cdn_result

            _LOGGER.debug(
                "Could not fetch release notes from API or raw CDN for %s", release_url
            )
            return None
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Failed to fetch GitHub release notes: %s", err)
        return None


async def _fetch_core_release_notes(version: str) -> dict[str, str] | None:
    """Fetch Home Assistant Core release notes from its GitHub release tag."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as http_client:
            api_url = (
                "https://api.github.com/repos/home-assistant/core/releases/tags/"
                f"{version}"
            )
            response = await http_client.get(
                api_url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "HomeAssistant-MCP-Server",
                },
            )

            if response.status_code == 200:
                release_data = response.json()
                body = release_data.get("body", "")
                if body:
                    _LOGGER.debug(
                        "Successfully fetched Core release notes for version %s",
                        version,
                    )
                    return {"notes": str(body), "source": "github_api"}
            elif response.status_code == 403:
                remaining = response.headers.get("X-RateLimit-Remaining", "0")
                if remaining == "0":
                    _LOGGER.warning("GitHub API rate limit exceeded for %s", api_url)
            else:
                _LOGGER.debug(
                    "GitHub API returned status %s for Core release %s",
                    response.status_code,
                    version,
                )
            return None
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Failed to fetch Core release notes from GitHub: %s", err)
        return None


async def fetch_release_notes(
    client: Any,
    entity_id: str,
    attributes: Mapping[str, Any],
    latest_version: str,
) -> tuple[str | None, str | None, list[dict[str, Any]]]:
    """Fetch release notes from Core WebSocket, GitHub, or the Core releases API."""
    try:
        ws_result = await client.send_websocket_message(
            {"type": "update/release_notes", "entity_id": entity_id}
        )
        if ws_result.get("success") and ws_result.get("result"):
            notes, messages = normalize_release_notes_payload(ws_result["result"])
            if notes:
                return notes, "websocket", messages
    except Exception as ws_error:  # noqa: BLE001
        _LOGGER.debug(
            "WebSocket release_notes failed for %s: %s", entity_id, ws_error
        )

    release_url = attributes.get("release_url")
    if release_url:
        github_result = await _fetch_github_release_notes(str(release_url))
        if github_result:
            return github_result["notes"], github_result["source"], []

    if "core" in entity_id.lower():
        core_result = await _fetch_core_release_notes(latest_version)
        if core_result:
            return core_result["notes"], core_result["source"], []

    return None, None, []
