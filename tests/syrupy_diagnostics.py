"""Diagnostics for Syrupy/pytest-xdist collection mismatches."""

from __future__ import annotations

from collections.abc import Generator
import os
from typing import Any

import pytest

_COLLECTION_CALLS: list[dict[str, Any]] = []
_FILTER_CALLS: list[dict[str, Any]] = []


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_sessionstart(session: pytest.Session) -> Generator[None, Any, None]:
    """Instrument Syrupy after its session object has been initialized."""
    result = yield
    syrupy = session.config._syrupy
    _COLLECTION_CALLS.clear()
    _FILTER_CALLS.clear()

    original_collect_items = syrupy.collect_items
    original_filter_valid_items = syrupy.filter_valid_items

    def collect_items(items: list[pytest.Item]) -> None:
        _COLLECTION_CALLS.append(
            {
                "input_count": len(items),
                "input_examples": [item.nodeid for item in items[:3]],
            }
        )
        original_collect_items(items)
        _COLLECTION_CALLS[-1]["collected_after"] = len(syrupy._collected_items)

    def filter_valid_items(items: list[pytest.Item]) -> list[pytest.Item]:
        valid_items = list(original_filter_valid_items(items))
        _FILTER_CALLS.append(
            {
                "input_count": len(items),
                "valid_count": len(valid_items),
                "input_examples": [item.nodeid for item in items[:3]],
                "valid_examples": [item.nodeid for item in valid_items[:3]],
            }
        )
        return valid_items

    syrupy.collect_items = collect_items
    syrupy.filter_valid_items = filter_valid_items
    return result


def record_syrupy_collection(session: pytest.Session) -> None:
    """Capture Syrupy collection counters and hook registration on this worker."""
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
            "filename": implementation.function.__code__.co_filename,
            "line": implementation.function.__code__.co_firstlineno,
            "tryfirst": implementation.tryfirst,
            "trylast": implementation.trylast,
            "wrapper": implementation.wrapper,
            "hookwrapper": implementation.hookwrapper,
        }
        for implementation in config.pluginmanager.hook.pytest_collection_modifyitems.get_hookimpls()
    ]
    diagnostic = {
        "worker": os.environ.get("PYTEST_XDIST_WORKER", "controller"),
        "session_items": len(session.items),
        "syrupy_collected": len(collected_ids),
        "syrupy_selected": len(selected_ids),
        "missing": len(missing),
        "missing_examples": missing[:5],
        "collect_items_calls": _COLLECTION_CALLS,
        "filter_valid_items_calls": _FILTER_CALLS,
        "collection_hooks": hook_implementations,
    }
    workeroutput = getattr(config, "workeroutput", None)
    if isinstance(workeroutput, dict):
        workeroutput["ha_mcp_syrupy_collection"] = diagnostic
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(f"HA-MCP-SYRUPY-COLLECTION {diagnostic!r}")


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object) -> None:
    """Print worker collection diagnostics on the xdist controller."""
    diagnostic = getattr(node, "workeroutput", {}).get("ha_mcp_syrupy_collection")
    if diagnostic is not None:
        reporter = node.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line(f"HA-MCP-SYRUPY-WORKER {diagnostic!r}")
