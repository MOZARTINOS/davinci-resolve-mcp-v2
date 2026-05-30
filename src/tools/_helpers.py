"""Shared helpers for v2 compound tools.

These mirror the helpers defined inline in `src/server.v1.py.bak` (lines ~155-270).
They're centralised here so tool modules in `src/tools/*.py` can import them
without each module re-implementing result shapes, connection plumbing, or
navigation utilities.

`get_resolve` is patched in at runtime by `server.py` during startup (late-bind
pattern) so we don't trigger a circular import at module load time.
"""

from __future__ import annotations

import os
import platform
import tempfile
from typing import Any, Callable, Dict, Optional


# ──────────────────────────────────────────────────────────────────────────────
# Late-bind: server.py assigns `_get_resolve_fn` during startup.
# Tools should call `get_resolve()` below, never `_get_resolve_fn` directly.
# ──────────────────────────────────────────────────────────────────────────────

_get_resolve_fn: Optional[Callable[[], Any]] = None


def bind_get_resolve(fn: Callable[[], Any]) -> None:
    """Called once by server.py to wire the lazy-connect function."""
    global _get_resolve_fn
    _get_resolve_fn = fn


def get_resolve() -> Any:
    if _get_resolve_fn is None:
        raise RuntimeError("get_resolve accessor not bound — server.py must call bind_get_resolve() at startup")
    return _get_resolve_fn()


# ──────────────────────────────────────────────────────────────────────────────
# Result shapes
# ──────────────────────────────────────────────────────────────────────────────


def _err(msg: str) -> Dict[str, Any]:
    return {"error": msg}


def _ok(**kw: Any) -> Dict[str, Any]:
    return {"success": True, **kw}


def _unknown(action: str, valid: list[str]) -> Dict[str, Any]:
    return _err(f"Unknown action '{action}'. Valid actions: {', '.join(valid)}")


# ──────────────────────────────────────────────────────────────────────────────
# Connection guards — return a tuple ending in an error dict if anything failed.
# Tool code checks `err` and returns early.
# ──────────────────────────────────────────────────────────────────────────────


def _check():
    """Returns (project_manager, project, err)."""
    r = get_resolve()
    if r is None:
        return None, None, _err("Not connected to DaVinci Resolve. Is Resolve running?")
    pm = r.GetProjectManager()
    proj = pm.GetCurrentProject()
    if not proj:
        return pm, None, _err("No project open")
    return pm, proj, None


def _get_mp():
    """Returns (project_manager, project, media_pool, err)."""
    pm, proj, err = _check()
    if err:
        return None, None, None, err
    mp = proj.GetMediaPool()
    if not mp:
        return pm, proj, None, _err("Failed to get MediaPool")
    return pm, proj, mp, None


def _get_tl():
    """Returns (project, timeline, err)."""
    pm, proj, err = _check()
    if err:
        return None, None, err
    tl = proj.GetCurrentTimeline()
    if not tl:
        return proj, None, _err("No current timeline")
    return proj, tl, None


def _get_item(p: Dict[str, Any]):
    """Returns (timeline, timeline_item, err) for the item addressed by
    `track_type`, `track_index`, `item_index` in params dict."""
    proj, tl, err = _get_tl()
    if err:
        return None, None, err
    track_type = p.get("track_type", "video")
    track_index = p.get("track_index", 1)
    item_index = p.get("item_index", 0)
    items = tl.GetItemListInTrack(track_type, track_index)
    if not items or item_index >= len(items):
        return tl, None, _err(f"No item at index {item_index} on {track_type} track {track_index}")
    return tl, items[item_index], None


# ──────────────────────────────────────────────────────────────────────────────
# Media-pool navigation helpers
# ──────────────────────────────────────────────────────────────────────────────


def _find_clip(folder, clip_id: str):
    """DFS for a MediaPoolItem by UniqueId, starting at `folder`."""
    for clip in (folder.GetClipList() or []):
        if clip.GetUniqueId() == clip_id:
            return clip
    for sub in (folder.GetSubFolderList() or []):
        found = _find_clip(sub, clip_id)
        if found:
            return found
    return None


def _navigate_folder(mp, path: str):
    """Navigate from Master to the folder at `path` (e.g. 'Master/Clips/Raw').
    Returns folder object or None if any segment is missing."""
    root = mp.GetRootFolder()
    if not path or path in ("Master", "/", ""):
        return root
    parts = path.strip("/").split("/")
    if parts[0] == "Master":
        parts = parts[1:]
    current = root
    for part in parts:
        found = False
        for sub in (current.GetSubFolderList() or []):
            if sub.GetName() == part:
                current = sub
                found = True
                break
        if not found:
            return None
    return current


# ──────────────────────────────────────────────────────────────────────────────
# Serialization
# ──────────────────────────────────────────────────────────────────────────────


def _ser(obj: Any) -> Any:
    """Make Resolve proxy objects JSON-safe."""
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {k: _ser(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_ser(v) for v in obj]
    return str(obj)


# ──────────────────────────────────────────────────────────────────────────────
# Path sandboxing for stills / renders that Resolve can't write into system temp
# ──────────────────────────────────────────────────────────────────────────────


def _resolve_safe_dir(path: str) -> str:
    """Redirect system temp paths Resolve cannot access to ~/Documents/resolve-stills.

    Covers macOS (/var/folders, /private/var), Linux (/tmp, /var/tmp),
    and Windows (AppData\\Local\\Temp).
    """
    system_temp = tempfile.gettempdir()
    _is_sandbox = False
    sys_name = platform.system()
    if sys_name == "Darwin":
        _is_sandbox = path.startswith("/var/") or path.startswith("/private/var/")
    elif sys_name == "Linux":
        _is_sandbox = path.startswith("/tmp") or path.startswith("/var/tmp")
    elif sys_name == "Windows":
        try:
            _is_sandbox = os.path.commonpath(
                [os.path.abspath(path), os.path.abspath(system_temp)]
            ) == os.path.abspath(system_temp)
        except ValueError:
            _is_sandbox = False
    if _is_sandbox:
        return os.path.join(os.path.expanduser("~"), "Documents", "resolve-stills")
    return path


__all__ = [
    "bind_get_resolve",
    "get_resolve",
    "_err",
    "_ok",
    "_unknown",
    "_check",
    "_get_mp",
    "_get_tl",
    "_get_item",
    "_find_clip",
    "_navigate_folder",
    "_ser",
    "_resolve_safe_dir",
]
