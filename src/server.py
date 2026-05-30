#!/usr/bin/env python3
"""
DaVinci Resolve MCP Server (v2 — in-place rewrite)

Slim entry point. All tool logic lives in `src/tools/*.py` modules. See the
project's root CLAUDE.md and plans/ directory for scope notes. Rollback:
restore `src/server.v1.py.bak` over this file.

Usage:
    python src/server.py              # Start the MCP server
    python src/server.py --full       # Fall back to legacy 342-tool granular server
"""
from __future__ import annotations

VERSION = "2.0.0-in-place"

import logging
import os
import platform
import subprocess
import sys
import time

# ─── Path setup ─────────────────────────────────────────────────────────────

current_dir = os.path.dirname(os.path.abspath(__file__))
project_dir = os.path.dirname(current_dir)

for p in [current_dir, project_dir]:
    if p not in sys.path:
        sys.path.insert(0, p)

from src.utils.platform import get_resolve_paths  # noqa: E402

paths = get_resolve_paths()
RESOLVE_API_PATH = paths["api_path"]
RESOLVE_LIB_PATH = paths["lib_path"]
RESOLVE_MODULES_PATH = paths["modules_path"]

os.environ["RESOLVE_SCRIPT_API"] = RESOLVE_API_PATH
os.environ["RESOLVE_SCRIPT_LIB"] = RESOLVE_LIB_PATH

if RESOLVE_MODULES_PATH not in sys.path:
    sys.path.append(RESOLVE_MODULES_PATH)

# ─── Logging ─────────────────────────────────────────────────────────────────

log_dir = os.path.join(project_dir, "logs")
os.makedirs(log_dir, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler(os.path.join(log_dir, "server.log"))],
)
logger = logging.getLogger("resolve-mcp")

# ─── MCP server instance ────────────────────────────────────────────────────

from mcp.server.fastmcp import FastMCP  # noqa: E402

mcp = FastMCP(
    "DaVinciResolveMCP",
    instructions=(
        "DaVinci Resolve MCP Server (v2). Controls Resolve Studio 18/19/20 via its Scripting API.\n"
        "Tools automatically launch Resolve if it is not running (may take up to 60s on first call).\n"
        "If a tool returns a connection error, Resolve Studio may not be installed or external scripting is disabled.\n"
        "\n"
        "NOT SCRIPTABLE via BMD's public API (do not attempt via `timeline_item` or other tools):\n"
        "  - Edit-page keyframes (AddKeyframe / ModifyKeyframe) — use `fusion_animator` instead.\n"
        "  - Per-clip retime curves — only static speed is exposed.\n"
        "  - Audio fade handles — not exposed.\n"
        "  - Clip transitions — no `AddTransition` exists; use `timeline_transitions` "
        "    (which round-trips via FCPXML) in v2.\n"
        "  - Styled subtitles (.ass V4+ formatting) — native subtitle importer flattens styling; "
        "    use `subtitles_styled` (Text+ macro translator).\n"
        "\n"
        "Destructive actions require `\"confirm\": true` in the params dict."
    ),
)

# ─── Python version check ───────────────────────────────────────────────────

_py_ver = sys.version_info[:2]
if _py_ver >= (3, 13):
    logger.info(
        f"Python {_py_ver[0]}.{_py_ver[1]} detected. "
        "Resolve 20.3.2.9 is verified working on Python 3.14 despite BMD's 3.12 cap."
    )

# ─── Resolve connection (lazy, shared by all tools via helpers.bind_get_resolve) ─

sys.path.insert(0, RESOLVE_MODULES_PATH)
_resolve_cache = None
_dvr_script = None

try:
    import DaVinciResolveScript as _dvr_script  # type: ignore
    logger.info("DaVinciResolveScript module loaded")
except ImportError as e:
    logger.error(f"Cannot import DaVinciResolveScript: {e}")


def _try_connect():
    global _resolve_cache
    if _dvr_script is None:
        return None
    try:
        _resolve_cache = _dvr_script.scriptapp("Resolve")
        if _resolve_cache:
            logger.info(f"Connected: {_resolve_cache.GetProductName()} {_resolve_cache.GetVersionString()}")
        return _resolve_cache
    except Exception as e:
        logger.error(f"Connection error: {e}")
        _resolve_cache = None
        return None


def _launch_resolve():
    sys_name = platform.system().lower()
    app_path = None
    if sys_name == "darwin":
        app_path = "/Applications/DaVinci Resolve/DaVinci Resolve.app"
        launcher = ["open", app_path]
    elif sys_name == "windows":
        app_path = r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe"
        launcher = [app_path]
    elif sys_name == "linux":
        app_path = "/opt/resolve/bin/resolve"
        launcher = [app_path]
    else:
        return False
    if not os.path.exists(app_path):
        logger.error(f"DaVinci Resolve not found at {app_path}")
        return False
    subprocess.Popen(launcher)
    logger.info("Launched DaVinci Resolve, waiting for it to respond...")
    for i in range(30):
        time.sleep(2)
        if _try_connect():
            logger.info(f"Resolve responded after {(i+1)*2}s")
            return True
    logger.warning("Resolve did not respond within 60s after launch")
    return False


def get_resolve():
    """Lazy connect with auto-launch. Injected into tools via `helpers.bind_get_resolve`.

    If a cached handle exists but the underlying Resolve process has been
    killed/restarted, calls through that handle raise "'NoneType' object is
    not callable" (the C extension returns a null where a callable is
    expected). Validate liveness via GetProductName() on each entry and
    invalidate the cache on failure so downstream tools see a fresh
    connection instead of silently hitting a dead handle.
    """
    global _resolve_cache
    if _resolve_cache is not None:
        try:
            if _resolve_cache.GetProductName() is not None:
                return _resolve_cache
            _resolve_cache = None
        except Exception as exc:  # noqa: BLE001
            logger.info(f"Cached Resolve handle is stale ({exc!r}); reconnecting")
            _resolve_cache = None
    if _try_connect():
        return _resolve_cache
    logger.info("Resolve not running, attempting to launch automatically...")
    _launch_resolve()
    return _resolve_cache


# ─── Wire helpers and register tools ────────────────────────────────────────

from src.tools._helpers import bind_get_resolve  # noqa: E402
from src.tools import register_all  # noqa: E402

bind_get_resolve(get_resolve)
register_all(mcp)

# ─── Server startup ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    if "--full" in sys.argv:
        logger.info("Starting full 342-tool server (legacy)...")
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "resolve_mcp_server",
            os.path.join(current_dir, "resolve_mcp_server.py"),
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.exit(0)

    logger.info(f"Starting DaVinci Resolve MCP Server v{VERSION} (27 ported + new Phase 3-5 tools)")
    mcp.run()
