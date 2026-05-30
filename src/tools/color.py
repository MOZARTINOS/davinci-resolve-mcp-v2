"""Color and gallery compound tools.

Groups:
- timeline_item_color — color grading, versions, LUTs, cache, AI tools per clip
- color_group — color group CRUD and node graphs
- graph — Color-page node graph operations (timeline / item / color-group)
- gallery — still album management
- gallery_stills — stills CRUD + grab-and-export pipeline
"""
from __future__ import annotations
import base64
import os
import time
from typing import Any, Dict, Optional

from ._helpers import (
    get_resolve, _ok, _err, _unknown, _check, _get_item, _get_tl, _ser, _resolve_safe_dir,
)
from ._safety import require_confirm


def register(mcp) -> None:
    @mcp.tool()
    def timeline_item_color(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Color grading, versions, LUTs, cache, and AI tools on timeline items.
        Identify by track_type, track_index, item_index.

        Actions:
          set_cdl(cdl, ...) -> {success}
          copy_grades(target_ids, ...) -> {success}
          add_version(name, type?, ...) -> {success}
          get_current_version(...) -> {version}
          get_version_names(type?, ...) -> {names}
          load_version(name, type?, ...) -> {success}
          rename_version(old_name, new_name, type?, ...) -> {success}
          delete_version(name, type?, confirm=True, ...) -> {success}
          get_node_graph(layer_index?, ...) -> {available}
          get_color_group(...) -> {name}
          assign_color_group(group_name, ...) -> {success}
          remove_from_color_group(...) -> {success}
          export_lut(type, path, ...) -> {success}
          get_color_cache(...) -> {enabled}
          set_color_cache(enabled, ...) -> {success}
          get_fusion_cache(...) -> {enabled}
          set_fusion_cache(enabled, ...) -> {success}
          stabilize(...) -> {success}
          smart_reframe(...) -> {success}
          create_magic_mask(mode, ...) -> {success}  — "F"/"B"/"BI"
          regenerate_magic_mask(...) -> {success}

        Default: track_type="video", track_index=1, item_index=0
        """
        p = params or {}
        _, item, err = _get_item(p)
        if err:
            return err

        _, proj, _ = _check()

        if action == "set_cdl":
            return {"success": bool(item.SetCDL(p["cdl"]))}
        elif action == "copy_grades":
            _, tl, _ = _get_tl()
            targets = []
            target_ids = set(p["target_ids"])
            if tl:
                for tt in ["video"]:
                    for ti in range(1, tl.GetTrackCount(tt) + 1):
                        for it in (tl.GetItemListInTrack(tt, ti) or []):
                            if it.GetUniqueId() in target_ids:
                                targets.append(it)
            return {"success": bool(item.CopyGrades(targets))}
        elif action == "add_version":
            return {"success": bool(item.AddVersion(p["name"], p.get("type", 0)))}
        elif action == "get_current_version":
            return {"version": _ser(item.GetCurrentVersion())}
        elif action == "get_version_names":
            return {"names": _ser(item.GetVersionNameList(p.get("type", 0)))}
        elif action == "load_version":
            return {"success": bool(item.LoadVersionByName(p["name"], p.get("type", 0)))}
        elif action == "rename_version":
            return {"success": bool(item.RenameVersionByName(p["old_name"], p["new_name"], p.get("type", 0)))}
        elif action == "delete_version":
            warn = require_confirm(p, action="delete_version", target=f"grade version '{p.get('name')}'")
            if warn:
                return warn
            return {"success": bool(item.DeleteVersionByName(p["name"], p.get("type", 0)))}
        elif action == "get_node_graph":
            g = item.GetNodeGraph(p["layer_index"]) if "layer_index" in p else item.GetNodeGraph()
            return {"available": g is not None}
        elif action == "get_color_group":
            g = item.GetColorGroup()
            return {"name": g.GetName() if g else None}
        elif action == "assign_color_group":
            groups = proj.GetColorGroupsList() or []
            for g in groups:
                if g.GetName() == p["group_name"]:
                    return {"success": bool(item.AssignToColorGroup(g))}
            return _err(f"Color group '{p['group_name']}' not found")
        elif action == "remove_from_color_group":
            return {"success": bool(item.RemoveFromColorGroup())}
        elif action == "export_lut":
            # BMD's ExportLUT takes a numeric constant (EXPORT_LUT_17PTCUBE /
            # 33PTCUBE / 65PTCUBE / PANASONICVLUT), not a raw int or string.
            # Accept a human-readable string and resolve via getattr on the
            # Resolve handle.
            r = get_resolve()
            t_raw = p["type"]
            if isinstance(t_raw, str):
                attr = t_raw if t_raw.startswith("EXPORT_LUT_") else f"EXPORT_LUT_{t_raw.upper()}"
                t_const = getattr(r, attr, None)
                if t_const is None:
                    return _err(f"Unknown LUT export type '{t_raw}' (resolved to attribute '{attr}' — not exposed by this Resolve build)")
            else:
                t_const = t_raw
            return {"success": bool(item.ExportLUT(t_const, p["path"]))}
        elif action == "get_color_cache":
            return {"enabled": item.GetIsColorOutputCacheEnabled()}
        elif action == "set_color_cache":
            return {"success": bool(item.SetColorOutputCache(p["enabled"]))}
        elif action == "get_fusion_cache":
            return {"enabled": item.GetIsFusionOutputCacheEnabled()}
        elif action == "set_fusion_cache":
            return {"success": bool(item.SetFusionOutputCache(p["enabled"]))}
        elif action == "stabilize":
            return {"success": bool(item.Stabilize())}
        elif action == "smart_reframe":
            return {"success": bool(item.SmartReframe())}
        elif action == "create_magic_mask":
            return {"success": bool(item.CreateMagicMask(p.get("mode", "F")))}
        elif action == "regenerate_magic_mask":
            return {"success": bool(item.RegenerateMagicMask())}
        return _unknown(action, ["set_cdl","copy_grades","add_version","get_current_version","get_version_names","load_version","rename_version","delete_version","get_node_graph","get_color_group","assign_color_group","remove_from_color_group","export_lut","get_color_cache","set_color_cache","get_fusion_cache","set_fusion_cache","stabilize","smart_reframe","create_magic_mask","regenerate_magic_mask"])

    @mcp.tool()
    def color_group(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Manage color groups and their node graphs.

        Actions:
          list() -> {groups}
          get_name(group_name) -> {name}
          set_name(group_name, new_name) -> {success}
          get_clips(group_name) -> {clips}
          get_pre_clip_graph(group_name) -> {available, num_nodes}
          get_post_clip_graph(group_name) -> {available, num_nodes}
        """
        p = params or {}
        _, proj, err = _check()
        if err:
            return err

        if action == "list":
            groups = proj.GetColorGroupsList() or []
            return {"groups": [g.GetName() for g in groups]}

        groups = proj.GetColorGroupsList() or []
        group = None
        for g in groups:
            if g.GetName() == p.get("group_name"):
                group = g
                break
        if not group:
            return _err(f"Color group '{p.get('group_name')}' not found")

        if action == "get_name":
            return {"name": group.GetName()}
        elif action == "set_name":
            return {"success": bool(group.SetName(p["new_name"]))}
        elif action == "get_clips":
            tl = proj.GetCurrentTimeline()
            clips = group.GetClipsInTimeline(tl) if tl else []
            return {"clips": [{"name": c.GetName(), "id": c.GetUniqueId()} for c in (clips or [])]}
        elif action == "get_pre_clip_graph":
            g = group.GetPreClipNodeGraph()
            return {"available": g is not None, "num_nodes": g.GetNumNodes() if g else 0}
        elif action == "get_post_clip_graph":
            g = group.GetPostClipNodeGraph()
            return {"available": g is not None, "num_nodes": g.GetNumNodes() if g else 0}
        return _unknown(action, ["list","get_name","set_name","get_clips","get_pre_clip_graph","get_post_clip_graph"])

    @mcp.tool()
    def graph(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Node graph operations. Source: "timeline" (default), "item", "color_group_pre", "color_group_post".

        Actions:
          get_num_nodes(source?, ...) -> {count}
          get_lut(node_index, source?, ...) -> {lut}
          set_lut(node_index, lut_path, source?, ...) -> {success}
          get_node_cache(node_index, source?, ...) -> {cache}
          set_node_cache(node_index, cache_value, source?, ...) -> {success}
          get_node_label(node_index, source?, ...) -> {label}
          get_tools_in_node(node_index, source?, ...) -> {tools}
          set_node_enabled(node_index, enabled, source?, ...) -> {success}
          apply_grade_from_drx(path, grade_mode?, source?, ...) -> {success}
          apply_arri_cdl_lut(source?, ...) -> {success}
          reset_all_grades(source?, confirm=True, ...) -> {success}
        """
        p = params or {}
        source = p.get("source", "timeline")

        g = None
        if source == "timeline":
            _, tl, err = _get_tl()
            if err:
                return err
            g = tl.GetNodeGraph()
        elif source == "item":
            _, item, err = _get_item(p)
            if err:
                return err
            g = item.GetNodeGraph(p["layer_index"]) if "layer_index" in p else item.GetNodeGraph()
        elif source in ("color_group_pre", "color_group_post"):
            _, proj, err = _check()
            if err:
                return err
            groups = proj.GetColorGroupsList() or []
            for cg in groups:
                if cg.GetName() == p.get("group_name"):
                    g = cg.GetPreClipNodeGraph() if source == "color_group_pre" else cg.GetPostClipNodeGraph()
                    break
            if g is None:
                return _err(f"Color group '{p.get('group_name')}' not found")

        if not g:
            return _err("No node graph available for the specified source")

        if action == "get_num_nodes":
            return {"count": g.GetNumNodes()}
        elif action == "get_lut":
            return {"lut": g.GetLUT(p["node_index"])}
        elif action == "set_lut":
            return {"success": bool(g.SetLUT(p["node_index"], p["lut_path"]))}
        elif action == "get_node_cache":
            return {"cache": g.GetNodeCacheMode(p["node_index"])}
        elif action == "set_node_cache":
            return {"success": bool(g.SetNodeCacheMode(p["node_index"], p["cache_value"]))}
        elif action == "get_node_label":
            return {"label": g.GetNodeLabel(p["node_index"])}
        elif action == "get_tools_in_node":
            return {"tools": _ser(g.GetToolsInNode(p["node_index"]))}
        elif action == "set_node_enabled":
            return {"success": bool(g.SetNodeEnabled(p["node_index"], p["enabled"]))}
        elif action == "apply_grade_from_drx":
            return {"success": bool(g.ApplyGradeFromDRX(p["path"], p.get("grade_mode", p.get("mode", 0))))}
        elif action == "apply_arri_cdl_lut":
            return {"success": bool(g.ApplyArriCdlLut())}
        elif action == "reset_all_grades":
            warn = require_confirm(p, action="reset_all_grades", target=f"node graph ({source})")
            if warn:
                return warn
            return {"success": bool(g.ResetAllGrades())}
        return _unknown(action, ["get_num_nodes","get_lut","set_lut","get_node_cache","set_node_cache","get_node_label","get_tools_in_node","set_node_enabled","apply_grade_from_drx","apply_arri_cdl_lut","reset_all_grades"])

    @mcp.tool()
    def gallery(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Gallery album management.

        Actions:
          get_album_name(album_index?) -> {name}
          set_album_name(name, album_index?) -> {success}
          get_current_album() -> {available}
          set_current_album(album_index) -> {success}
          get_still_albums() -> {albums}
          get_power_grade_albums() -> {albums}
          create_still_album() -> {success}
          create_power_grade_album() -> {success}
        """
        p = params or {}
        _, proj, err = _check()
        if err:
            return err
        gal = proj.GetGallery()
        if not gal:
            return _err("Gallery not available")

        if action == "get_album_name":
            albums = gal.GetGalleryStillAlbums() or []
            idx = p.get("album_index", 0)
            if idx < len(albums):
                return {"name": gal.GetAlbumName(albums[idx])}
            return _err("Album index out of range")
        elif action == "set_album_name":
            albums = gal.GetGalleryStillAlbums() or []
            idx = p.get("album_index", 0)
            if idx < len(albums):
                return {"success": bool(gal.SetAlbumName(albums[idx], p["name"]))}
            return _err("Album index out of range")
        elif action == "get_current_album":
            album = gal.GetCurrentStillAlbum()
            return {"available": album is not None}
        elif action == "set_current_album":
            albums = gal.GetGalleryStillAlbums() or []
            idx = p.get("album_index", 0)
            if idx < len(albums):
                return {"success": bool(gal.SetCurrentStillAlbum(albums[idx]))}
            return _err("Album index out of range")
        elif action == "get_still_albums":
            albums = gal.GetGalleryStillAlbums() or []
            return {"albums": [{"name": gal.GetAlbumName(a), "index": i} for i, a in enumerate(albums)]}
        elif action == "get_power_grade_albums":
            albums = gal.GetGalleryPowerGradeAlbums() or []
            return {"albums": [{"name": gal.GetAlbumName(a), "index": i} for i, a in enumerate(albums)]}
        elif action == "create_still_album":
            album = gal.CreateGalleryStillAlbum()
            return _ok() if album else _err("Failed to create still album")
        elif action == "create_power_grade_album":
            album = gal.CreateGalleryPowerGradeAlbum()
            return _ok() if album else _err("Failed to create power grade album")
        return _unknown(action, ["get_album_name","set_album_name","get_current_album","set_current_album","get_still_albums","get_power_grade_albums","create_still_album","create_power_grade_album"])

    @mcp.tool()
    def gallery_stills(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Manage stills in gallery albums (best results on Color page).

        Actions:
          get_stills(album_index?) -> {count}
          get_label(still_index, album_index?) -> {label}
          set_label(still_index, label, album_index?) -> {success}
          import_stills(paths, album_index?) -> {success}
          export_stills(folder_path, prefix?, format?, album_index?) -> {success}
          grab_and_export(folder_path, prefix?, format?, album_index?, delete_after?, cleanup?, include_data?) -> {files}
            include_data defaults to False — files list contains only
            {name, path, size}. Set include_data=True to inline the bytes
            (decoded UTF-8 for .drx, base64 otherwise); this can blow the
            MCP response size limit for large images so use sparingly.
          delete_stills(still_indices, album_index?, confirm=True) -> {success}
        """
        p = params or {}
        _, proj, err = _check()
        if err:
            return err
        gal = proj.GetGallery()
        if not gal:
            return _err("Gallery not available")

        album_idx = p.get("album_index")
        if album_idx is not None:
            albums = gal.GetGalleryStillAlbums() or []
            if album_idx < len(albums):
                album = albums[album_idx]
            else:
                return _err("Album index out of range")
        else:
            album = gal.GetCurrentStillAlbum()
            if not album:
                albums = gal.GetGalleryStillAlbums() or []
                album = albums[0] if albums else None
        if not album:
            return _err("No still album available")

        if action == "get_stills":
            stills = album.GetStills() or []
            return {"count": len(stills)}
        elif action == "get_label":
            stills = album.GetStills() or []
            idx = p.get("still_index", 0)
            if idx < len(stills):
                return {"label": album.GetLabel(stills[idx])}
            return _err("Still index out of range")
        elif action == "set_label":
            stills = album.GetStills() or []
            idx = p.get("still_index", 0)
            if idx < len(stills):
                return {"success": bool(album.SetLabel(stills[idx], p["label"]))}
            return _err("Still index out of range")
        elif action == "import_stills":
            return {"success": bool(album.ImportStills(p["paths"]))}
        elif action == "export_stills":
            stills = album.GetStills() or []
            if not stills:
                return _err("No stills to export")
            return {"success": bool(album.ExportStills(stills, p["folder_path"], p.get("prefix", "still"), p.get("format", "dpx")))}
        elif action == "grab_and_export":
            folder_path = p.get("folder_path")
            if not folder_path:
                return _err("folder_path is required")
            prefix = p.get("prefix", "still")
            fmt = p.get("format", "dpx")
            delete_after = p.get("delete_after", True)
            folder_path = _resolve_safe_dir(folder_path)
            os.makedirs(folder_path, exist_ok=True)
            before = set(os.listdir(folder_path))
            _, tl, err2 = _get_tl()
            if err2:
                return err2
            still = tl.GrabStill()
            if not still:
                return _err("GrabStill failed — ensure Color page is active with a clip under the playhead")
            time.sleep(0.5)
            export_ok = False
            used_format = fmt
            for try_fmt in [fmt, "tif", "dpx"]:
                result = album.ExportStills([still], folder_path, prefix, try_fmt)
                if result:
                    export_ok = True
                    used_format = try_fmt
                    break
                time.sleep(0.3)
            if delete_after:
                album.DeleteStills([still])
            if not export_ok:
                return _err("ExportStills failed — ensure the Gallery panel is open on the Color page")
            time.sleep(0.3)
            after = set(os.listdir(folder_path))
            new_files = sorted(after - before)
            # Previously this always inlined file contents (`data`/`data_base64`)
            # which blew up the MCP response for anything non-trivial — a single
            # 30 KB .drx grade file + JPG still exceeded Claude's per-tool token
            # limit. Now we return metadata only unless the caller explicitly
            # opts in via include_data=true AND cleanup=true (the only case
            # where inlining is useful: files are about to be deleted).
            include_data = bool(p.get("include_data", False))
            file_details = []
            for f in new_files:
                fpath = os.path.join(folder_path, f)
                entry = {"name": f, "path": fpath, "size": os.path.getsize(fpath)}
                if include_data:
                    try:
                        with open(fpath, "rb") as fh:
                            raw = fh.read()
                        if f.endswith(".drx"):
                            try:
                                entry["data"] = raw.decode("utf-8")
                            except UnicodeDecodeError:
                                entry["data_base64"] = base64.b64encode(raw).decode("ascii")
                        else:
                            entry["data_base64"] = base64.b64encode(raw).decode("ascii")
                    except OSError:
                        pass
                file_details.append(entry)
            cleanup = p.get("cleanup", True)
            if cleanup:
                for f in file_details:
                    try:
                        os.remove(f["path"])
                    except OSError:
                        pass
                try:
                    if os.path.isdir(folder_path) and not os.listdir(folder_path):
                        os.rmdir(folder_path)
                except OSError:
                    pass
            return {"files": file_details, "format": used_format, "folder": folder_path, "cleaned_up": cleanup}
        elif action == "delete_stills":
            warn = require_confirm(p, action="delete_stills", target=f"{len(p.get('still_indices') or [])} stills from album")
            if warn:
                return warn
            stills = album.GetStills() or []
            to_delete = [stills[i] for i in p["still_indices"] if i < len(stills)]
            return {"success": bool(album.DeleteStills(to_delete))} if to_delete else _err("No valid still indices")
        return _unknown(action, ["get_stills","get_label","set_label","import_stills","export_stills","grab_and_export","delete_stills"])
