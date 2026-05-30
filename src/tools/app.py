"""App-level + project-management compound tools.

Groups:
- resolve_control — app page/version/keyframe-mode
- layout_presets — UI layout save/load/import/export
- render_presets — render + burn-in preset import/export
- project_manager — project CRUD, import/export/archive/restore
- project_manager_folders — Project Manager folder navigation
- project_manager_cloud — Blackmagic Cloud projects
- project_manager_database — DB selection
- project_settings — per-project settings, color groups, stills
"""
from __future__ import annotations
from typing import Any, Dict, Optional

from ._helpers import (
    get_resolve, _ok, _err, _unknown, _check, _ser,
)
from ._safety import require_confirm


def register(mcp) -> None:
    @mcp.tool()
    def resolve_control(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """App-level DaVinci Resolve operations.

        Actions:
          launch() -> {success, message}  — Launch DaVinci Resolve if not running.
          get_version() -> {product, version, version_string}
          get_page() -> {page}
          open_page(page) -> {success}  — page: edit, cut, color, fusion, fairlight, deliver
          get_keyframe_mode() -> {mode}
          set_keyframe_mode(mode) -> {success}
          quit(confirm=True) -> {success}  — destructive; requires confirm
        """
        p = params or {}
        if action == "launch":
            r = get_resolve()
            if r is not None:
                return _ok(message="DaVinci Resolve is running and connected.")
            return _err("Could not connect to DaVinci Resolve. Check that Resolve Studio is installed and 'External scripting using' is set to Local in Preferences.")

        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve after auto-launch attempt.")

        if action == "get_version":
            return {"product": r.GetProductName(), "version": r.GetVersion(), "version_string": r.GetVersionString()}
        elif action == "get_page":
            return {"page": r.GetCurrentPage()}
        elif action == "open_page":
            return {"success": bool(r.OpenPage(p["page"]))}
        elif action == "get_keyframe_mode":
            return {"mode": r.GetKeyframeMode()}
        elif action == "set_keyframe_mode":
            return {"success": bool(r.SetKeyframeMode(p["mode"]))}
        elif action == "quit":
            warn = require_confirm(p, action="quit", target="DaVinci Resolve application", reason="Quitting Resolve will close all unsaved work.")
            if warn:
                return warn
            r.Quit()
            return _ok()
        return _unknown(action, ["launch","get_version","get_page","open_page","get_keyframe_mode","set_keyframe_mode","quit"])

    @mcp.tool()
    def layout_presets(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Manage DaVinci Resolve UI layout presets.

        Actions:
          save(name) -> {success}
          load(name) -> {success}
          update(name) -> {success}
          export(name, path) -> {success}
          import_preset(path, name?) -> {success}
          delete(name, confirm=True) -> {success}
        """
        p = params or {}
        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve.")

        if action == "save":
            return {"success": bool(r.SaveLayoutPreset(p["name"]))}
        elif action == "load":
            return {"success": bool(r.LoadLayoutPreset(p["name"]))}
        elif action == "update":
            return {"success": bool(r.UpdateLayoutPreset(p["name"]))}
        elif action == "export":
            return {"success": bool(r.ExportLayoutPreset(p["name"], p["path"]))}
        elif action == "import_preset":
            if "name" in p:
                return {"success": bool(r.ImportLayoutPreset(p["path"], p["name"]))}
            return {"success": bool(r.ImportLayoutPreset(p["path"]))}
        elif action == "delete":
            warn = require_confirm(p, action="delete", target=f"layout preset '{p.get('name')}'")
            if warn:
                return warn
            return {"success": bool(r.DeleteLayoutPreset(p["name"]))}
        return _unknown(action, ["save","load","update","export","import_preset","delete"])

    @mcp.tool()
    def render_presets(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Import/export render and burn-in presets.

        Actions:
          import_render(path) -> {success}
          export_render(name, path) -> {success}
          import_burnin(path) -> {success}
          export_burnin(name, path) -> {success}
        """
        p = params or {}
        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve.")

        if action == "import_render":
            return {"success": bool(r.ImportRenderPreset(p["path"]))}
        elif action == "export_render":
            return {"success": bool(r.ExportRenderPreset(p["name"], p["path"]))}
        elif action == "import_burnin":
            return {"success": bool(r.ImportBurnInPreset(p["path"]))}
        elif action == "export_burnin":
            return {"success": bool(r.ExportBurnInPreset(p["name"], p["path"]))}
        return _unknown(action, ["import_render","export_render","import_burnin","export_burnin"])

    @mcp.tool()
    def project_manager(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Manage DaVinci Resolve projects.

        Actions:
          list() -> {projects}
          get_current() -> {name, id}
          create(name) -> {success, name}
          load(name) -> {success}
          save() -> {success}
          close() -> {success}
          delete(name, confirm=True) -> {success}  — destructive
          import_project(path, name?) -> {success}
          export_project(name, path, with_stills_and_luts?) -> {success}
          archive(name, path, src_media?, render_cache?, proxy_media?) -> {success}
          restore(path, name?) -> {success}
        """
        p = params or {}
        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve.")
        pm = r.GetProjectManager()

        if action == "list":
            return {"projects": pm.GetProjectListInCurrentFolder()}
        elif action == "get_current":
            proj = pm.GetCurrentProject()
            return {"name": proj.GetName(), "id": proj.GetUniqueId()} if proj else _err("No project open")
        elif action == "create":
            proj = pm.CreateProject(p["name"])
            return _ok(name=proj.GetName()) if proj else _err(f"Failed to create '{p['name']}'")
        elif action == "load":
            proj = pm.LoadProject(p["name"])
            return _ok() if proj else _err(f"Failed to load '{p['name']}'")
        elif action == "save":
            return {"success": bool(pm.SaveProject())}
        elif action == "close":
            proj = pm.GetCurrentProject()
            return {"success": bool(pm.CloseProject(proj))} if proj else _err("No project open")
        elif action == "delete":
            warn = require_confirm(p, action="delete", target=f"project '{p.get('name')}'", reason="Project deletion is permanent and cannot be undone via the MCP layer.")
            if warn:
                return warn
            return {"success": bool(pm.DeleteProject(p["name"]))}
        elif action == "import_project":
            return {"success": bool(pm.ImportProject(p["path"], p.get("name")))}
        elif action == "export_project":
            return {"success": bool(pm.ExportProject(p["name"], p["path"], p.get("with_stills_and_luts", True)))}
        elif action == "archive":
            return {"success": bool(pm.ArchiveProject(p["name"], p["path"],
                p.get("src_media", True), p.get("render_cache", True), p.get("proxy_media", False)))}
        elif action == "restore":
            return {"success": bool(pm.RestoreProject(p["path"], p.get("name")))}
        return _unknown(action, ["list","get_current","create","load","save","close","delete","import_project","export_project","archive","restore"])

    @mcp.tool()
    def project_manager_folders(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Navigate and manage project folders in the Project Manager.

        Actions:
          list() -> {folders}
          get_current() -> {folder}
          create(name) -> {success}
          delete(name, confirm=True) -> {success}
          open(name) -> {success}
          goto_root() -> {success}
          goto_parent() -> {success}
        """
        p = params or {}
        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve.")
        pm = r.GetProjectManager()

        if action == "list":
            return {"folders": pm.GetFolderListInCurrentFolder()}
        elif action == "get_current":
            return {"folder": pm.GetCurrentFolder()}
        elif action == "create":
            return {"success": bool(pm.CreateFolder(p["name"]))}
        elif action == "delete":
            warn = require_confirm(p, action="delete", target=f"PM folder '{p.get('name')}'")
            if warn:
                return warn
            return {"success": bool(pm.DeleteFolder(p["name"]))}
        elif action == "open":
            return {"success": bool(pm.OpenFolder(p["name"]))}
        elif action == "goto_root":
            return {"success": bool(pm.GotoRootFolder())}
        elif action == "goto_parent":
            return {"success": bool(pm.GotoParentFolder())}
        return _unknown(action, ["list","get_current","create","delete","open","goto_root","goto_parent"])

    @mcp.tool()
    def project_manager_cloud(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Cloud project operations (requires DaVinci Resolve cloud infrastructure).

        Actions:
          create(settings) -> {success}  — settings: {CLOUD_SETTING_PROJECT_NAME, ...}
          load(settings) -> {success}
          import_project(path, settings) -> {success}
          restore(folder_path, settings) -> {success}
        """
        p = params or {}
        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve.")
        pm = r.GetProjectManager()

        if action == "create":
            proj = pm.CreateCloudProject(p["settings"])
            return _ok(name=proj.GetName()) if proj else _err("Failed to create cloud project")
        elif action == "load":
            proj = pm.LoadCloudProject(p["settings"])
            return _ok(name=proj.GetName()) if proj else _err("Failed to load cloud project")
        elif action == "import_project":
            return {"success": bool(pm.ImportCloudProject(p["path"], p["settings"]))}
        elif action == "restore":
            return {"success": bool(pm.RestoreCloudProject(p["folder_path"], p["settings"]))}
        return _unknown(action, ["create","load","import_project","restore"])

    @mcp.tool()
    def project_manager_database(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Manage DaVinci Resolve project databases.

        Actions:
          get_current() -> {db_type, db_name}
          list() -> {databases}
          set_current(db_info) -> {success}  — db_info: {DbType, DbName}
        """
        p = params or {}
        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve.")
        pm = r.GetProjectManager()

        if action == "get_current":
            return pm.GetCurrentDatabase()
        elif action == "list":
            return {"databases": pm.GetDatabaseList()}
        elif action == "set_current":
            return {"success": bool(pm.SetCurrentDatabase(p["db_info"]))}
        return _unknown(action, ["get_current","list","set_current"])

    @mcp.tool()
    def project_settings(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Project metadata, settings, and color groups.

        Actions:
          get_name() -> {name}
          set_name(name) -> {success}
          get_setting(name?) -> {settings}  — omit name for all settings
          set_setting(name, value) -> {success}
          get_unique_id() -> {id}
          get_presets() -> {presets}
          set_preset(name) -> {success}
          refresh_luts() -> {success}
          get_gallery() -> {available}
          export_frame_as_still(path) -> {success}
          load_burnin_preset(name) -> {success}
          insert_audio(media_path, start_offset?, duration?) -> {success}
          get_color_groups() -> {groups}
          add_color_group(name) -> {success, name}
          delete_color_group(name, confirm=True) -> {success}
        """
        p = params or {}
        _, proj, err = _check()
        if err:
            return err

        if action == "get_name":
            return {"name": proj.GetName()}
        elif action == "set_name":
            return {"success": bool(proj.SetName(p["name"]))}
        elif action == "get_setting":
            return {"settings": _ser(proj.GetSetting(p.get("name", "")))}
        elif action == "set_setting":
            return {"success": bool(proj.SetSetting(p["name"], p["value"]))}
        elif action == "get_unique_id":
            return {"id": proj.GetUniqueId()}
        elif action == "get_presets":
            return {"presets": _ser(proj.GetPresetList())}
        elif action == "set_preset":
            return {"success": bool(proj.SetPreset(p["name"]))}
        elif action == "refresh_luts":
            return {"success": bool(proj.RefreshLUTList())}
        elif action == "get_gallery":
            g = proj.GetGallery()
            return {"available": g is not None}
        elif action == "export_frame_as_still":
            return {"success": bool(proj.ExportCurrentFrameAsStill(p["path"]))}
        elif action == "load_burnin_preset":
            return {"success": bool(proj.LoadBurnInPreset(p["name"]))}
        elif action == "insert_audio":
            return {"success": bool(proj.InsertAudioToCurrentTrackAtPlayhead(
                p["media_path"], p.get("start_offset", 0), p.get("duration", 0)))}
        elif action == "get_color_groups":
            groups = proj.GetColorGroupsList()
            return {"groups": [{"name": g.GetName()} for g in (groups or [])]}
        elif action == "add_color_group":
            g = proj.AddColorGroup(p["name"])
            return _ok(name=g.GetName()) if g else _err("Failed to add color group")
        elif action == "delete_color_group":
            warn = require_confirm(p, action="delete", target=f"color group '{p.get('name')}'")
            if warn:
                return warn
            groups = proj.GetColorGroupsList() or []
            for g in groups:
                if g.GetName() == p["name"]:
                    return {"success": bool(proj.DeleteColorGroup(g))}
            return _err(f"Color group '{p['name']}' not found")
        return _unknown(action, ["get_name","set_name","get_setting","set_setting","get_unique_id","get_presets","set_preset","refresh_luts","get_gallery","export_frame_as_still","load_burnin_preset","insert_audio","get_color_groups","add_color_group","delete_color_group"])
