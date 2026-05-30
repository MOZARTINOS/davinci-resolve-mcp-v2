"""Standalone import-timeline worker.

Called as a subprocess so the parent MCP server can enforce a timeout on
`MediaPool.ImportTimelineFromFile()` — the BMD API call that is known to
hang Resolve's UI on 20.3.2.9 when given a FCP 7 XML we exported ourselves.

Usage: python _import_helper.py <path> [<import_source_clips 0|1>]
       Prints one JSON line to stdout and exits 0 on success, non-zero on failure.
"""
from __future__ import annotations

import json
import os
import sys


def _connect():
    api = r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting"
    lib = r"C:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll"
    os.environ["RESOLVE_SCRIPT_API"] = api
    os.environ["RESOLVE_SCRIPT_LIB"] = lib
    sys.path.insert(0, os.path.join(api, "Modules"))
    import DaVinciResolveScript as dvr  # noqa: WPS433
    r = dvr.scriptapp("Resolve")
    if r is None:
        return None, None, None
    pm = r.GetProjectManager()
    proj = pm.GetCurrentProject() if pm else None
    mp = proj.GetMediaPool() if proj else None
    return r, proj, mp


def main(argv):
    if len(argv) < 2:
        print(json.dumps({"success": False, "error": "usage: _import_helper.py <path> [import_source_clips]"}))
        return 2
    path = argv[1]
    import_source_clips = argv[2] == "1" if len(argv) > 2 else True

    _, _, mp = _connect()
    if mp is None:
        print(json.dumps({"success": False, "error": "Could not connect to Resolve media pool"}))
        return 3

    options = {"importSourceClips": import_source_clips}
    try:
        tl = mp.ImportTimelineFromFile(path, options)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"success": False, "error": f"ImportTimelineFromFile raised: {exc!r}"}))
        return 4

    if tl is None:
        print(json.dumps({"success": False, "error": "ImportTimelineFromFile returned None"}))
        return 5

    try:
        name = tl.GetName()
        uid = tl.GetUniqueId()
    except Exception as exc:  # noqa: BLE001
        name, uid = None, None
    print(json.dumps({"success": True, "name": name, "id": uid}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
