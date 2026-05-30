"""Media-related compound tools.

Groups:
- media_storage — storage volume browsing + import into Media Pool
- media_pool — Media Pool folders, clips, timelines CRUD
- folder — operations on a specific Media Pool folder
- media_pool_item — per-clip metadata/properties/proxy/transcription/marks
- media_pool_item_markers — clip-level markers and flags
"""
from __future__ import annotations
from typing import Any, Dict, Optional

from ._helpers import (
    get_resolve, _ok, _err, _unknown, _check, _get_mp, _ser,
    _find_clip, _navigate_folder,
)
from ._safety import require_confirm


def register(mcp) -> None:
    @mcp.tool()
    def media_storage(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Browse storage volumes and import media into the Media Pool.

        Actions:
          get_volumes() -> {volumes}
          get_subfolders(path) -> {subfolders}
          get_files(path) -> {files}
          reveal(path) -> {success}
          import_to_pool(items) -> {imported}
          add_clip_mattes(clip_id, paths, stereo_eye?) -> {success}
          add_timeline_mattes(paths) -> {items}
        """
        p = params or {}
        r = get_resolve()
        if r is None:
            return _err("Could not connect to DaVinci Resolve.")
        ms = r.GetMediaStorage()

        if action == "get_volumes":
            return {"volumes": ms.GetMountedVolumeList()}
        elif action == "get_subfolders":
            return {"subfolders": ms.GetSubFolderList(p["path"])}
        elif action == "get_files":
            return {"files": ms.GetFileList(p["path"])}
        elif action == "reveal":
            return {"success": bool(ms.RevealInStorage(p["path"]))}
        elif action == "import_to_pool":
            result = ms.AddItemListToMediaPool(p["items"])
            return {"imported": len(result) if result else 0}
        elif action == "add_clip_mattes":
            _, proj, mp, err = _get_mp()
            if err:
                return err
            clip = _find_clip(mp.GetRootFolder(), p["clip_id"])
            if not clip:
                return _err(f"Clip not found: {p['clip_id']}")
            eye = p.get("stereo_eye", "")
            return {"success": bool(ms.AddClipMattesToMediaPool(clip, p["paths"], eye))}
        elif action == "add_timeline_mattes":
            result = ms.AddTimelineMattesToMediaPool(p["paths"])
            return {"items": len(result) if result else 0}
        return _unknown(action, ["get_volumes","get_subfolders","get_files","reveal","import_to_pool","add_clip_mattes","add_timeline_mattes"])

    @mcp.tool()
    def media_pool(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Manage the Media Pool: folders, clips, timelines, import/export.

        Actions:
          get_root_folder() -> {name, id}
          get_current_folder() -> {name, id}
          set_current_folder(path) -> {success}
          add_subfolder(name, parent_path?) -> {success, name, id}
          delete_folders(folder_ids, confirm=True) -> {success}
          move_folders(folder_ids, target_path) -> {success}
          refresh() -> {success}
          create_timeline(name) -> {success, name, id}
          create_timeline_from_clips(name, clip_ids) -> {success, name, id}
          import_timeline(path, options?) -> {success, name}
          delete_timelines(timeline_ids, confirm=True) -> {success}
          append_to_timeline(clip_ids) -> {success, count}
          import_media(paths) -> {imported}
          delete_clips(clip_ids, confirm=True) -> {success}
          move_clips(clip_ids, target_path) -> {success}
          relink(clip_ids, folder_path) -> {success}
          unlink(clip_ids) -> {success}
          export_metadata(path, clip_ids?) -> {success}
          get_unique_id() -> {id}
          create_stereo_clip(left_id, right_id) -> {success, name}
          auto_sync_audio(clip_ids, settings?) -> {success}
          get_selected() -> {clips}
          set_selected(clip_id) -> {success}
          get_clip_mattes(clip_id) -> {mattes}
          get_timeline_mattes(folder_path?) -> {mattes}
          delete_clip_mattes(clip_id, paths) -> {success}
          import_folder(path, source_clips_path?) -> {success}
        """
        p = params or {}
        _, proj, mp, err = _get_mp()
        if err:
            return err
        root = mp.GetRootFolder()

        if action == "get_root_folder":
            return {"name": root.GetName(), "id": root.GetUniqueId()}
        elif action == "get_current_folder":
            f = mp.GetCurrentFolder()
            return {"name": f.GetName(), "id": f.GetUniqueId()} if f else _err("No current folder")
        elif action == "set_current_folder":
            f = _navigate_folder(mp, p.get("path", ""))
            if not f:
                return _err(f"Folder not found: {p.get('path')}")
            return {"success": bool(mp.SetCurrentFolder(f))}
        elif action == "add_subfolder":
            parent = _navigate_folder(mp, p.get("parent_path", "")) or mp.GetCurrentFolder()
            f = mp.AddSubFolder(parent, p["name"])
            return _ok(name=f.GetName(), id=f.GetUniqueId()) if f else _err("Failed to create subfolder")
        elif action == "delete_folders":
            warn = require_confirm(p, action="delete_folders", target=f"{len(p.get('folder_ids') or [])} folders (and contained clips)")
            if warn:
                return warn
            folders = []
            for fid in p["folder_ids"]:
                for sub in (root.GetSubFolderList() or []):
                    if sub.GetUniqueId() == fid:
                        folders.append(sub)
            return {"success": bool(mp.DeleteFolders(folders))} if folders else _err("No folders found")
        elif action == "move_folders":
            target = _navigate_folder(mp, p["target_path"])
            if not target:
                return _err(f"Target folder not found: {p['target_path']}")
            folders = []
            for fid in p["folder_ids"]:
                for sub in (root.GetSubFolderList() or []):
                    if sub.GetUniqueId() == fid:
                        folders.append(sub)
            return {"success": bool(mp.MoveFolders(folders, target))}
        elif action == "refresh":
            return {"success": bool(mp.RefreshFolders())}
        elif action == "create_timeline":
            tl = mp.CreateEmptyTimeline(p["name"])
            return _ok(name=tl.GetName(), id=tl.GetUniqueId()) if tl else _err("Failed to create timeline")
        elif action == "create_timeline_from_clips":
            clips = [_find_clip(root, cid) for cid in p["clip_ids"]]
            clips = [c for c in clips if c]
            if not clips:
                return _err("No valid clips found")
            tl = mp.CreateTimelineFromClips(p["name"], clips)
            return _ok(name=tl.GetName(), id=tl.GetUniqueId()) if tl else _err("Failed to create timeline")
        elif action == "import_timeline":
            tl = mp.ImportTimelineFromFile(p["path"], p.get("options", {}))
            return _ok(name=tl.GetName()) if tl else _err("Failed to import timeline")
        elif action == "delete_timelines":
            warn = require_confirm(p, action="delete_timelines", target=f"{len(p.get('timeline_ids') or [])} timelines")
            if warn:
                return warn
            count = proj.GetTimelineCount()
            timelines = []
            for i in range(1, count + 1):
                tl = proj.GetTimelineByIndex(i)
                if tl and tl.GetUniqueId() in p["timeline_ids"]:
                    timelines.append(tl)
            return {"success": bool(mp.DeleteTimelines(timelines))} if timelines else _err("No timelines found")
        elif action == "append_to_timeline":
            clips = [_find_clip(root, cid) for cid in p["clip_ids"]]
            clips = [c for c in clips if c]
            result = mp.AppendToTimeline(clips)
            return _ok(count=len(result) if result else 0)
        elif action == "import_media":
            result = mp.ImportMedia(p["paths"])
            return {"imported": len(result) if result else 0}
        elif action == "delete_clips":
            warn = require_confirm(p, action="delete_clips", target=f"{len(p.get('clip_ids') or [])} clips")
            if warn:
                return warn
            clips = [_find_clip(root, cid) for cid in p["clip_ids"]]
            clips = [c for c in clips if c]
            return {"success": bool(mp.DeleteClips(clips))} if clips else _err("No clips found")
        elif action == "move_clips":
            target = _navigate_folder(mp, p["target_path"])
            if not target:
                return _err(f"Target folder not found: {p['target_path']}")
            clips = [_find_clip(root, cid) for cid in p["clip_ids"]]
            clips = [c for c in clips if c]
            return {"success": bool(mp.MoveClips(clips, target))}
        elif action == "relink":
            clips = [_find_clip(root, cid) for cid in p["clip_ids"]]
            clips = [c for c in clips if c]
            return {"success": bool(mp.RelinkClips(clips, p["folder_path"]))}
        elif action == "unlink":
            clips = [_find_clip(root, cid) for cid in p["clip_ids"]]
            clips = [c for c in clips if c]
            return {"success": bool(mp.UnlinkClips(clips))}
        elif action == "export_metadata":
            clip_ids = p.get("clip_ids")
            if clip_ids:
                clips = [_find_clip(root, cid) for cid in clip_ids]
                clips = [c for c in clips if c]
                return {"success": bool(mp.ExportMetadata(p["path"], clips))}
            return {"success": bool(mp.ExportMetadata(p["path"]))}
        elif action == "get_unique_id":
            return {"id": mp.GetUniqueId()}
        elif action == "create_stereo_clip":
            left = _find_clip(root, p["left_id"])
            right = _find_clip(root, p["right_id"])
            if not left or not right:
                return _err("Left or right clip not found")
            result = mp.CreateStereoClip(left, right)
            return _ok(name=result.GetName()) if result else _err("Failed to create stereo clip")
        elif action == "auto_sync_audio":
            clips = [_find_clip(root, cid) for cid in p["clip_ids"]]
            clips = [c for c in clips if c]
            return {"success": bool(mp.AutoSyncAudio(clips, p.get("settings", {})))}
        elif action == "get_selected":
            sel = mp.GetSelectedClips()
            if not sel:
                return {"clips": []}
            return {"clips": [{"name": c.GetName(), "id": c.GetUniqueId()} for c in sel]}
        elif action == "set_selected":
            clip = _find_clip(root, p["clip_id"])
            return {"success": bool(mp.SetSelectedClip(clip))} if clip else _err("Clip not found")
        elif action == "get_clip_mattes":
            clip = _find_clip(root, p["clip_id"])
            return {"mattes": mp.GetClipMatteList(clip)} if clip else _err("Clip not found")
        elif action == "get_timeline_mattes":
            folder = _navigate_folder(mp, p.get("folder_path", "")) or mp.GetCurrentFolder()
            result = mp.GetTimelineMatteList(folder)
            return {"mattes": len(result) if result else 0}
        elif action == "delete_clip_mattes":
            clip = _find_clip(root, p["clip_id"])
            if not clip:
                return _err("Clip not found")
            return {"success": bool(mp.DeleteClipMattes(clip, p["paths"]))}
        elif action == "import_folder":
            return {"success": bool(mp.ImportFolderFromFile(p["path"], p.get("source_clips_path", "")))}
        return _unknown(action, ["get_root_folder","get_current_folder","set_current_folder","add_subfolder","delete_folders","move_folders","refresh","create_timeline","create_timeline_from_clips","import_timeline","delete_timelines","append_to_timeline","import_media","delete_clips","move_clips","relink","unlink","export_metadata","get_unique_id","create_stereo_clip","auto_sync_audio","get_selected","set_selected","get_clip_mattes","get_timeline_mattes","delete_clip_mattes","import_folder"])

    @mcp.tool()
    def folder(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Operations on Media Pool folders.

        Actions:
          get_clips(path?) -> {clips}
          get_name(path?) -> {name}
          get_subfolders(path?) -> {subfolders}
          is_stale(path?) -> {stale}
          get_unique_id(path?) -> {id}
          export(path?, export_path) -> {success}
          transcribe_audio(path?) -> {success}
          clear_transcription(path?) -> {success}
        """
        p = params or {}
        _, _, mp, err = _get_mp()
        if err:
            return err

        folder_path = p.get("path", "")
        f = _navigate_folder(mp, folder_path) if folder_path else mp.GetCurrentFolder()
        if not f:
            return _err(f"Folder not found: {folder_path}")

        if action == "get_clips":
            clips = f.GetClipList() or []
            return {"clips": [{"name": c.GetName(), "id": c.GetUniqueId()} for c in clips]}
        elif action == "get_name":
            return {"name": f.GetName()}
        elif action == "get_subfolders":
            subs = f.GetSubFolderList() or []
            return {"subfolders": [{"name": s.GetName(), "id": s.GetUniqueId()} for s in subs]}
        elif action == "is_stale":
            return {"stale": bool(f.GetIsFolderStale())}
        elif action == "get_unique_id":
            return {"id": f.GetUniqueId()}
        elif action == "export":
            return {"success": bool(f.Export(p["export_path"]))}
        elif action == "transcribe_audio":
            return {"success": bool(f.TranscribeAudio())}
        elif action == "clear_transcription":
            return {"success": bool(f.ClearTranscription())}
        return _unknown(action, ["get_clips","get_name","get_subfolders","is_stale","get_unique_id","export","transcribe_audio","clear_transcription"])

    @mcp.tool()
    def media_pool_item(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Operations on a media pool clip. Identify clip by clip_id.

        Actions:
          get_name(clip_id) -> {name}
          get_metadata(clip_id, key?) -> {metadata}
          set_metadata(clip_id, key, value) OR set_metadata(clip_id, metadata) -> {success}
          get_third_party_metadata(clip_id, key?) -> {metadata}
          set_third_party_metadata(clip_id, key, value) -> {success}
          get_media_id(clip_id) -> {media_id}
          get_clip_property(clip_id, key?) -> {properties}
          set_clip_property(clip_id, key, value) -> {success}
          get_clip_color(clip_id) -> {color}
          set_clip_color(clip_id, color) -> {success}
          clear_clip_color(clip_id) -> {success}
          link_proxy(clip_id, proxy_path) -> {success}
          unlink_proxy(clip_id) -> {success}
          replace_clip(clip_id, path) -> {success}
          get_unique_id(clip_id) -> {id}
          transcribe_audio(clip_id) -> {success}
          clear_transcription(clip_id) -> {success}
          get_audio_mapping(clip_id) -> {mapping}
          get_mark_in_out(clip_id) -> {mark}
          set_mark_in_out(clip_id, mark_in, mark_out, type?) -> {success}
          clear_mark_in_out(clip_id, type?) -> {success}
        """
        p = params or {}
        _, _, mp, err = _get_mp()
        if err:
            return err

        clip = _find_clip(mp.GetRootFolder(), p.get("clip_id", ""))
        if not clip:
            return _err(f"Clip not found: {p.get('clip_id')}")

        if action == "get_name":
            return {"name": clip.GetName()}
        elif action == "get_metadata":
            return {"metadata": _ser(clip.GetMetadata(p.get("key", "")))}
        elif action == "set_metadata":
            if "metadata" in p:
                return {"success": bool(clip.SetMetadata(p["metadata"]))}
            return {"success": bool(clip.SetMetadata(p["key"], p["value"]))}
        elif action == "get_third_party_metadata":
            return {"metadata": _ser(clip.GetThirdPartyMetadata(p.get("key", "")))}
        elif action == "set_third_party_metadata":
            return {"success": bool(clip.SetThirdPartyMetadata(p["key"], p["value"]))}
        elif action == "get_media_id":
            return {"media_id": clip.GetMediaId()}
        elif action == "get_clip_property":
            return {"properties": _ser(clip.GetClipProperty(p.get("key", "")))}
        elif action == "set_clip_property":
            return {"success": bool(clip.SetClipProperty(p["key"], p["value"]))}
        elif action == "get_clip_color":
            return {"color": clip.GetClipColor()}
        elif action == "set_clip_color":
            return {"success": bool(clip.SetClipColor(p["color"]))}
        elif action == "clear_clip_color":
            return {"success": bool(clip.ClearClipColor())}
        elif action == "link_proxy":
            return {"success": bool(clip.LinkProxyMedia(p["proxy_path"]))}
        elif action == "unlink_proxy":
            return {"success": bool(clip.UnlinkProxyMedia())}
        elif action == "replace_clip":
            return {"success": bool(clip.ReplaceClip(p["path"]))}
        elif action == "get_unique_id":
            return {"id": clip.GetUniqueId()}
        elif action == "transcribe_audio":
            return {"success": bool(clip.TranscribeAudio())}
        elif action == "clear_transcription":
            return {"success": bool(clip.ClearTranscription())}
        elif action == "get_audio_mapping":
            return {"mapping": clip.GetAudioMapping()}
        elif action == "get_mark_in_out":
            return _ser(clip.GetMarkInOut())
        elif action == "set_mark_in_out":
            return {"success": bool(clip.SetMarkInOut(p["mark_in"], p["mark_out"], p.get("type", "all")))}
        elif action == "clear_mark_in_out":
            return {"success": bool(clip.ClearMarkInOut(p.get("type", "all")))}
        return _unknown(action, ["get_name","get_metadata","set_metadata","get_third_party_metadata","set_third_party_metadata","get_media_id","get_clip_property","set_clip_property","get_clip_color","set_clip_color","clear_clip_color","link_proxy","unlink_proxy","replace_clip","get_unique_id","transcribe_audio","clear_transcription","get_audio_mapping","get_mark_in_out","set_mark_in_out","clear_mark_in_out"])

    @mcp.tool()
    def media_pool_item_markers(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Markers and flags on media pool clips. Identify clip by clip_id.

        Actions:
          add(clip_id, frame, color, name, note, duration, custom_data?) -> {success}
          get_all(clip_id) -> {markers}
          get_by_custom_data(clip_id, custom_data) -> {markers}
          update_custom_data(clip_id, frame, custom_data) -> {success}
          get_custom_data(clip_id, frame) -> {data}
          delete_by_color(clip_id, color) -> {success}
          delete_at_frame(clip_id, frame) -> {success}
          delete_by_custom_data(clip_id, custom_data) -> {success}
          add_flag(clip_id, color) -> {success}
          get_flags(clip_id) -> {flags}
          clear_flags(clip_id, color) -> {success}
        """
        p = params or {}
        _, _, mp, err = _get_mp()
        if err:
            return err
        clip = _find_clip(mp.GetRootFolder(), p.get("clip_id", ""))
        if not clip:
            return _err(f"Clip not found: {p.get('clip_id')}")

        if action == "add":
            return {"success": bool(clip.AddMarker(p["frame"], p["color"], p["name"], p["note"], p["duration"], p.get("custom_data", "")))}
        elif action == "get_all":
            return {"markers": _ser(clip.GetMarkers())}
        elif action == "get_by_custom_data":
            return {"markers": _ser(clip.GetMarkerByCustomData(p["custom_data"]))}
        elif action == "update_custom_data":
            return {"success": bool(clip.UpdateMarkerCustomData(p["frame"], p["custom_data"]))}
        elif action == "get_custom_data":
            return {"data": clip.GetMarkerCustomData(p["frame"])}
        elif action == "delete_by_color":
            return {"success": bool(clip.DeleteMarkersByColor(p["color"]))}
        elif action == "delete_at_frame":
            return {"success": bool(clip.DeleteMarkerAtFrame(p["frame"]))}
        elif action == "delete_by_custom_data":
            return {"success": bool(clip.DeleteMarkerByCustomData(p["custom_data"]))}
        elif action == "add_flag":
            return {"success": bool(clip.AddFlag(p["color"]))}
        elif action == "get_flags":
            return {"flags": clip.GetFlagList()}
        elif action == "clear_flags":
            return {"success": bool(clip.ClearFlags(p["color"]))}
        return _unknown(action, ["add","get_all","get_by_custom_data","update_custom_data","get_custom_data","delete_by_color","delete_at_frame","delete_by_custom_data","add_flag","get_flags","clear_flags"])
