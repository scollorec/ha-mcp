"""Configure Home Assistant Core's Supervisor bridge for unit tests.

Core 2026.12 replaced the legacy ``hass.data`` Supervisor client with a
connection resolved from ``SUPERVISOR`` and ``SUPERVISOR_TOKEN``. Keep both
Core APIs supported here. The test process hosts the embedded HA-MCP server
alongside Core, so set ``HA_MCP_EMBEDDED``: Core itself has a Supervisor token,
but it must not be mistaken for an add-on container by HA-MCP's runtime checks.
"""

from __future__ import annotations

import importlib
import inspect
from typing import Any, cast

import pytest
from homeassistant.components.hassio import const as hassio_const
from homeassistant.components.hassio import websocket_api as hassio_websocket_api
from homeassistant.components.hassio.handler import HassIO
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
from yarl import URL

# The Supervisor's address, as Core's hassio tests give it.
SUPERVISOR = "127.0.0.1"


def create_supervisor_connection(hass: HomeAssistant, host: str) -> Any:
    """Build Core 2026.12's shared Supervisor transport."""
    handler = cast(
        Any, importlib.import_module("homeassistant.components.hassio.handler")
    )
    connection_type = handler.SupervisorConnection
    return connection_type(
        session=async_get_clientsession(hass),
        base_url=URL(f"http://{host}"),
    )


def create_hassio(hass: HomeAssistant, host: str) -> HassIO:
    """Build Core's HassIO client on both the old and connection-based APIs."""
    session = async_get_clientsession(hass)
    if "connection" in inspect.signature(HassIO).parameters:
        return cast(Any, HassIO)(create_supervisor_connection(hass, host))
    return HassIO(hass.loop, session, host)


def create_hassio_view(hass: HomeAssistant, host: str) -> Any:
    """Build Core's Supervisor proxy view on both supported constructor APIs."""
    http_module = cast(
        Any, importlib.import_module("homeassistant.components.hassio.http")
    )
    hassio_view = http_module.HassIOView
    if "connection" in inspect.signature(hassio_view).parameters:
        return hassio_view(create_supervisor_connection(hass, host))
    return hassio_view(host, async_get_clientsession(hass))


def configure_supervisor(
    hass: HomeAssistant, host: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Configure Core's Supervisor transport across the 2026.12 API change."""
    monkeypatch.setenv("HA_MCP_EMBEDDED", "1")
    monkeypatch.setenv("SUPERVISOR_TOKEN", "abcdefgh")
    monkeypatch.setenv("SUPERVISOR", host)
    if hasattr(hassio_const, "DATA_COMPONENT"):
        hass.data[hassio_const.DATA_COMPONENT] = create_hassio(hass, host)
        hass.data[hassio_const.DATA_HASSIO_HOST] = host


def load_supervisor_api(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    monkeypatch: pytest.MonkeyPatch,
    answers: dict[tuple[str, str], Any],
) -> None:
    """Register Core's ``supervisor/api``; the Supervisor answers each
    ``(method, path)`` in ``answers`` with ``{"result": "ok", "data": ...}``."""
    configure_supervisor(hass, SUPERVISOR, monkeypatch)
    hassio_websocket_api.async_load_websocket_api(hass)
    for (method, path), data in answers.items():
        aioclient_mock.request(
            method, f"http://{SUPERVISOR}{path}", json={"result": "ok", "data": data}
        )


def supervisor_requests(aioclient_mock: AiohttpClientMocker) -> list[tuple[str, str]]:
    """``(method, path)`` of every request that reached the Supervisor."""
    prefix = f"http://{SUPERVISOR}"
    return [
        (method.lower(), str(url).removeprefix(prefix))
        for method, url, *_ in aioclient_mock.mock_calls
    ]
