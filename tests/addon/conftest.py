"""App (add-on) tests run under Core's test plugin, like the unit tree.

The webhook-proxy component imports Home Assistant at module load; Core is a
dev dependency, so the real modules serve it. See ``tests/src/unit/conftest.py``
for why the plugin is loaded here rather than from its entry point.
"""

import pytest
from typing import Any

pytest_plugins = ["pytest_homeassistant.plugins", "tests.core_stand_in_guard"]


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Core writes into its config directory; a shared one holds other tests' files."""
    return hass_tmp_config_dir

@pytest.hookimpl(trylast=True)
def pytest_collection_finish(session: pytest.Session) -> None:
    """Capture Syrupy's per-worker item sets before xdist merges reports."""
    config = session.config
    syrupy = getattr(config, "_syrupy", None)
    if syrupy is None:
        return
    collected_ids = set(getattr(syrupy, "_collected_items", {}))
    selected_ids = set(getattr(syrupy, "_selected_items", {}))
    missing = sorted(selected_ids - collected_ids)
    diagnostic = {
        "worker": __import__("os").environ.get("PYTEST_XDIST_WORKER", "controller"),
        "session_items": len(session.items),
        "syrupy_collected": len(collected_ids),
        "syrupy_selected": len(selected_ids),
        "missing": len(missing),
        "collected_examples": sorted(collected_ids)[:3],
        "selected_examples": sorted(selected_ids)[:3],
        "missing_examples": missing[:5],
    }
    workeroutput = getattr(config, "workeroutput", None)
    if isinstance(workeroutput, dict):
        workeroutput["ha_mcp_syrupy_collection"] = diagnostic
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(f"HA-MCP-SYRUPY-COLLECTION {diagnostic!r}")


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: Any) -> None:
    """Print worker-level collection diagnostics on the xdist controller."""
    diagnostic = getattr(node, "workeroutput", {}).get("ha_mcp_syrupy_collection")
    if diagnostic is not None:
        reporter = node.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line(f"HA-MCP-SYRUPY-WORKER {diagnostic!r}")
