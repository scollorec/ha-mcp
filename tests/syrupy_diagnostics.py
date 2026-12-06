"""Compatibility guard for Syrupy collection under Home Assistant's pytest stack."""

from __future__ import annotations

from typing import Any

import pytest


def _syrupy_collection_state(session: pytest.Session) -> dict[str, Any]:
    """Return a compact view of the worker's Syrupy collection state."""
    config = session.config
    syrupy = getattr(config, "_syrupy", None)
    if syrupy is None:
        return {"worker": _worker_id(config), "available": False}

    collected = len(syrupy._collected_items)
    selected = len(syrupy._selected_items)
    missing = sorted(set(syrupy._selected_items) - set(syrupy._collected_items))
    return {
        "worker": _worker_id(config),
        "available": True,
        "session_items": len(session.items),
        "syrupy_collected": collected,
        "syrupy_selected": selected,
        "missing": len(missing),
        "missing_examples": missing[:5],
    }


def _worker_id(config: Any) -> str:
    """Return the xdist worker ID, or controller for a non-worker session."""
    import os

    return os.environ.get("PYTEST_XDIST_WORKER", "controller")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_finish(session: pytest.Session) -> None:
    """Repair missing collection bookkeeping before Syrupy selects snapshot tests.

    Syrupy 7's collection-modification hook is not consistently dispatched in
    the beta Home Assistant Core test environment. The final pytest session
    items are still available here. Replaying Syrupy's own collection operation
    only when its collection is empty preserves snapshot usage/unused detection;
    it does not disable or downgrade that validation.
    """
    config = session.config
    syrupy = getattr(config, "_syrupy", None)
    if syrupy is None or syrupy._collected_items or not session.items:
        return

    for item in session.items:
        if "snapshot" in getattr(item, "fixturenames", ()):
            item.add_marker("syrupy_snapshot")
    syrupy.collect_items(session.items)

    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(
            "HA-MCP-SYRUPY-COMPAT "
            f"worker={_worker_id(config)} "
            f"collected={len(syrupy._collected_items)} "
            f"selected={len(syrupy._selected_items)}"
        )


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    """Expose a final integrity check for the worker/controller session."""
    config = session.config
    diagnostic = _syrupy_collection_state(session)
    workeroutput = getattr(config, "workeroutput", None)
    if isinstance(workeroutput, dict):
        workeroutput["ha_mcp_syrupy_collection"] = diagnostic
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(f"HA-MCP-SYRUPY-COMPLETE {diagnostic!r}")


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object) -> None:
    """Print worker snapshot collection state on the xdist controller."""
    diagnostic = getattr(node, "workeroutput", {}).get("ha_mcp_syrupy_collection")
    if diagnostic is not None:
        reporter = node.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line(f"HA-MCP-SYRUPY-WORKER {diagnostic!r}")
