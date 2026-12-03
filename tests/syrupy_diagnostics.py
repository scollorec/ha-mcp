"""Diagnostics for Syrupy/pytest-xdist collection mismatches."""

from __future__ import annotations

import os
from typing import Any

import pytest

_COLLECTION_CALLS: list[dict[str, Any]] = []
_FILTER_CALLS: list[dict[str, Any]] = []
_SYRUPY_HOOK_CALLS: list[dict[str, Any]] = []
_DIAGNOSTIC_WRAPPER_CALLS: list[dict[str, Any]] = []


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_modifyitems(
    session: pytest.Session, config: Any, items: list[pytest.Item]
) -> Any:
    """Trace the actual Syrupy collection hook while it is dispatched."""
    syrupy = config._syrupy
    _COLLECTION_CALLS.clear()
    _FILTER_CALLS.clear()
    _SYRUPY_HOOK_CALLS.clear()
    _DIAGNOSTIC_WRAPPER_CALLS.append(
        {
            "input_count": len(items),
            "config_id": id(config),
            "syrupy_id": id(syrupy),
            "hook_firstresult": config.pluginmanager.hook.pytest_collection_modifyitems.spec.opts.get("firstresult", False),
        }
    )

    original_collect_items = syrupy.collect_items
    original_filter_valid_items = syrupy.filter_valid_items
    syrupy_hooks = [
        implementation
        for implementation in config.pluginmanager.hook.pytest_collection_modifyitems.get_hookimpls()
        if implementation.plugin_name == "syrupy"
    ]
    syrupy_hook = syrupy_hooks[0] if syrupy_hooks else None
    original_hook = syrupy_hook.function if syrupy_hook is not None else None

    def collect_items(collection_items: list[pytest.Item]) -> None:
        _COLLECTION_CALLS.append(
            {
                "input_count": len(collection_items),
                "input_examples": [item.nodeid for item in collection_items[:3]],
            }
        )
        original_collect_items(collection_items)
        _COLLECTION_CALLS[-1]["collected_after"] = len(syrupy._collected_items)

    def filter_valid_items(
        collection_items: list[pytest.Item],
    ) -> list[pytest.Item]:
        valid_items = list(original_filter_valid_items(collection_items))
        _FILTER_CALLS.append(
            {
                "input_count": len(collection_items),
                "valid_count": len(valid_items),
                "input_examples": [item.nodeid for item in collection_items[:3]],
                "valid_examples": [item.nodeid for item in valid_items[:3]],
            }
        )
        return valid_items

    def tracked_syrupy_hook(*args: Any, **kwargs: Any) -> Any:
        hook_config = args[1] if len(args) > 1 else kwargs.get("config", config)
        hook_items = args[2] if len(args) > 2 else kwargs.get("items", items)
        hook_syrupy = getattr(hook_config, "_syrupy", None)
        _SYRUPY_HOOK_CALLS.append(
            {
                "input_count": len(hook_items),
                "config_id": id(hook_config),
                "instrumented_config_id": id(config),
                "syrupy_id": id(hook_syrupy),
                "instrumented_syrupy_id": id(syrupy),
            }
        )
        assert original_hook is not None
        return original_hook(*args, **kwargs)

    syrupy.collect_items = collect_items
    syrupy.filter_valid_items = filter_valid_items
    if syrupy_hook is not None:
        syrupy_hook.function = tracked_syrupy_hook

    result = yield

    if syrupy_hook is not None and original_hook is not None:
        syrupy_hook.function = original_hook
    syrupy.collect_items = original_collect_items
    syrupy.filter_valid_items = original_filter_valid_items
    return result


def record_syrupy_collection(session: pytest.Session) -> None:
    """Capture Syrupy counters and hook execution on this worker."""
    config: Any = session.config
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
        "syrupy_hook_calls": _SYRUPY_HOOK_CALLS,
        "diagnostic_wrapper_calls": _DIAGNOSTIC_WRAPPER_CALLS,
        "collection_hooks": hook_implementations,
    }
    workeroutput = getattr(config, "workeroutput", None)
    if isinstance(workeroutput, dict):
        workeroutput["ha_mcp_syrupy_collection"] = diagnostic
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(f"HA-MCP-SYRUPY-COLLECTION {diagnostic!r}")


@pytest.hookimpl(trylast=True)
def pytest_collection_finish(session: pytest.Session) -> None:
    """Print Syrupy collection state after its selection pass."""
    record_syrupy_collection(session)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object) -> None:
    """Print worker collection diagnostics on the xdist controller."""
    diagnostic = getattr(node, "workeroutput", {}).get("ha_mcp_syrupy_collection")
    if diagnostic is not None:
        reporter = node.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line(f"HA-MCP-SYRUPY-WORKER {diagnostic!r}")
