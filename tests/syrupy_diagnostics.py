"""Diagnostics for Syrupy/pytest-xdist collection mismatches."""

from __future__ import annotations

from typing import Any


def record_syrupy_collection(session: Any) -> None:
    """Capture each worker's collection state and active hook implementations."""
    config = session.config
    syrupy = config._syrupy
    collected_ids = set(syrupy._collected_items)
    selected_ids = set(syrupy._selected_items)
    missing = sorted(selected_ids - collected_ids)
    hook_implementations = [
        {
            "plugin": implementation.plugin_name,
            "module": implementation.function.__module__,
            "function": implementation.function.__name__,
        }
        for implementation in config.pluginmanager.hook.pytest_collection_modifyitems.get_hookimpls()
    ]
    diagnostic = {
        "worker": __import__("os").environ.get("PYTEST_XDIST_WORKER", "controller"),
        "session_items": len(session.items),
        "syrupy_collected": len(collected_ids),
        "syrupy_selected": len(selected_ids),
        "missing": len(missing),
        "missing_examples": missing[:5],
        "collection_hooks": hook_implementations,
    }
    workeroutput = getattr(config, "workeroutput", None)
    if isinstance(workeroutput, dict):
        workeroutput["ha_mcp_syrupy_collection"] = diagnostic
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(f"HA-MCP-SYRUPY-COLLECTION {diagnostic!r}")


def pytest_testnodedown(node: Any, error: object) -> None:
    """Print worker collection diagnostics on the xdist controller."""
    diagnostic = getattr(node, "workeroutput", {}).get("ha_mcp_syrupy_collection")
    if diagnostic is not None:
        reporter = node.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line(f"HA-MCP-SYRUPY-WORKER {diagnostic!r}")
