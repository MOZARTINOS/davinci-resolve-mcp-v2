"""Timeline compound tools.

Groups:
- timeline — sequencing, tracks, items, import/export, generators, titles
- timeline_markers — timeline-level markers + playhead
- timeline_ai — AI operations (subtitles, scene-cut detection, Dolby Vision, stills)
"""
from __future__ import annotations
from typing import Any, Dict, Optional

from ._helpers import (
    get_resolve, _ok, _err, _unknown, _check, _get_tl, _ser,
)
from ._safety import require_confirm


def register(mcp) -> None:
    @mcp.tool()
    def timeline(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Timeline operations: tracks, clips, import/export, generators, titles.

        Actions:
          list() -> {timelines}
          get_current() -> {name, id, start_frame, end_frame, start_timecode}
          set_current(index) -> {success}
          get_name() -> {name}
          set_name(name) -> {success}
          get_start_frame() -> {frame}
          get_end_frame() -> {frame}
          get_start_timecode() -> {timecode}
          set_start_timecode(timecode) -> {success}
          get_track_count(track_type) -> {count}
          add_track(track_type, sub_type?) -> {success}
          delete_track(track_type, index, confirm=True) -> {success}
          get_track_sub_type(track_type, index) -> {sub_type}
          set_track_enable(track_type, index, enabled) -> {success}
          get_track_enabled(track_type, index) -> {enabled}
          set_track_lock(track_type, index, locked) -> {success}
          get_track_locked(track_type, index) -> {locked}
          get_track_name(track_type, index) -> {name}
          set_track_name(track_type, index, name) -> {success}
          get_items(track_type, index) -> {items}
          delete_clips(clip_ids, ripple?, confirm=True) -> {success}
          set_clips_linked(clip_ids, linked) -> {success}
          duplicate(name?) -> {success, name}
          create_compound_clip(clip_ids, info?) -> {success}
          create_fusion_clip(clip_ids) -> {success}
          import_into_timeline(path, options?) -> {success}
          export(path, type, subtype?) -> {success}
          get_setting(name?) -> {settings}
          set_setting(name, value) -> {success}  — for custom-resolution: FIRST set useCustomSettings=1, THEN set width/height/framerate
          insert_generator(name) -> {success}
          insert_fusion_generator(name) -> {success}
          insert_fusion_composition() -> {success}
          insert_ofx_generator(name) -> {success}
          insert_title(name) -> {success}
          insert_fusion_title(name) -> {success}
          get_unique_id() -> {id}
          get_node_graph() -> {available}
          get_media_pool_item() -> {name, id}
          get_mark_in_out() -> {mark}
          set_mark_in_out(mark_in, mark_out, type?) -> {success}
          clear_mark_in_out(type?) -> {success}
          convert_to_stereo() -> {success}
        """
        p = params or {}
        pm, proj, err = _check()
        if err:
            return err

        if action == "list":
            count = proj.GetTimelineCount()
            timelines = []
            for i in range(1, count + 1):
                tl = proj.GetTimelineByIndex(i)
                if tl:
                    timelines.append({"name": tl.GetName(), "id": tl.GetUniqueId(), "index": i})
            return {"timelines": timelines}
        elif action == "set_current":
            tl = proj.GetTimelineByIndex(p["index"])
            return {"success": bool(proj.SetCurrentTimeline(tl))} if tl else _err(f"No timeline at index {p['index']}")

        tl = proj.GetCurrentTimeline()
        if not tl:
            return _err("No current timeline")

        if action == "get_current":
            return {"name": tl.GetName(), "id": tl.GetUniqueId(), "start_frame": tl.GetStartFrame(), "end_frame": tl.GetEndFrame(), "start_timecode": tl.GetStartTimecode()}
        elif action == "get_name":
            return {"name": tl.GetName()}
        elif action == "set_name":
            return {"success": bool(tl.SetName(p["name"]))}
        elif action == "get_start_frame":
            return {"frame": tl.GetStartFrame()}
        elif action == "get_end_frame":
            return {"frame": tl.GetEndFrame()}
        elif action == "get_start_timecode":
            return {"timecode": tl.GetStartTimecode()}
        elif action == "set_start_timecode":
            return {"success": bool(tl.SetStartTimecode(p["timecode"]))}
        elif action == "get_track_count":
            return {"count": tl.GetTrackCount(p["track_type"])}
        elif action == "add_track":
            # BMD's AddTrack(trackType, subTrackType?) treats empty string as
            # an invalid sub-type. Pass only when caller provides a real value.
            sub = p.get("sub_type")
            ok = tl.AddTrack(p["track_type"], sub) if sub else tl.AddTrack(p["track_type"])
            return {"success": bool(ok)}
        elif action == "delete_track":
            warn = require_confirm(p, action="delete_track", target=f"{p.get('track_type')} track {p.get('index')} (and all clips on it)")
            if warn:
                return warn
            return {"success": bool(tl.DeleteTrack(p["track_type"], p["index"]))}
        elif action == "get_track_sub_type":
            return {"sub_type": tl.GetTrackSubType(p["track_type"], p["index"])}
        elif action == "set_track_enable":
            return {"success": bool(tl.SetTrackEnable(p["track_type"], p["index"], p["enabled"]))}
        elif action == "get_track_enabled":
            return {"enabled": bool(tl.GetIsTrackEnabled(p["track_type"], p["index"]))}
        elif action == "set_track_lock":
            return {"success": bool(tl.SetTrackLock(p["track_type"], p["index"], p["locked"]))}
        elif action == "get_track_locked":
            return {"locked": bool(tl.GetIsTrackLocked(p["track_type"], p["index"]))}
        elif action == "get_track_name":
            return {"name": tl.GetTrackName(p["track_type"], p["index"])}
        elif action == "set_track_name":
            return {"success": bool(tl.SetTrackName(p["track_type"], p["index"], p["name"]))}
        elif action == "get_items":
            items = tl.GetItemListInTrack(p["track_type"], p["index"])
            return {"items": [{"name": it.GetName(), "id": it.GetUniqueId(), "start": it.GetStart(), "end": it.GetEnd(), "duration": it.GetDuration()} for it in (items or [])]}
        elif action == "delete_clips":
            warn = require_confirm(p, action="delete_clips", target=f"{len(p.get('clip_ids') or [])} timeline clips (ripple={p.get('ripple', False)})")
            if warn:
                return warn
            ids_set = set(p["clip_ids"])
            found = []
            for tt in ["video", "audio", "subtitle"]:
                for ti in range(1, tl.GetTrackCount(tt) + 1):
                    for it in (tl.GetItemListInTrack(tt, ti) or []):
                        if it.GetUniqueId() in ids_set:
                            found.append(it)
            return {"success": bool(tl.DeleteClips(found, p.get("ripple", False)))}
        elif action == "set_clips_linked":
            ids_set = set(p["clip_ids"])
            found = []
            for tt in ["video", "audio"]:
                for ti in range(1, tl.GetTrackCount(tt) + 1):
                    for it in (tl.GetItemListInTrack(tt, ti) or []):
                        if it.GetUniqueId() in ids_set:
                            found.append(it)
            return {"success": bool(tl.SetClipsLinked(found, p["linked"]))}
        elif action == "duplicate":
            dup = tl.DuplicateTimeline(p.get("name", tl.GetName() + " Copy"))
            return _ok(name=dup.GetName()) if dup else _err("Failed to duplicate")
        elif action == "create_compound_clip":
            ids_set = set(p["clip_ids"])
            found = []
            for it in (tl.GetItemListInTrack("video", 1) or []):
                if it.GetUniqueId() in ids_set:
                    found.append(it)
            result = tl.CreateCompoundClip(found, p.get("info", {}))
            return _ok() if result else _err("Failed to create compound clip")
        elif action == "create_fusion_clip":
            ids_set = set(p["clip_ids"])
            found = []
            for it in (tl.GetItemListInTrack("video", 1) or []):
                if it.GetUniqueId() in ids_set:
                    found.append(it)
            result = tl.CreateFusionClip(found)
            return _ok() if result else _err("Failed to create Fusion clip")
        elif action == "import_into_timeline":
            return {"success": bool(tl.ImportIntoTimeline(p["path"], p.get("options", {})))}
        elif action == "export":
            # BMD's Timeline.Export takes numeric constants, not strings. Accept
            # a human-readable name and resolve it to the matching EXPORT_*
            # attribute on the Resolve handle.
            r = get_resolve()
            t_raw = p["type"]
            if isinstance(t_raw, str):
                # Allow both fully-qualified ("EXPORT_FCP_7_XML") and short
                # aliases ("FCPXML", "FCP_7_XML", "AAF", "EDL", "DRT", "OTIO").
                aliases = {
                    "FCPXML": "EXPORT_FCPXML_1_10",
                    "FCP_7_XML": "EXPORT_FCP_7_XML",
                    "AAF": "EXPORT_AAF",
                    "EDL": "EXPORT_EDL",
                    "DRT": "EXPORT_DRT",
                    "OTIO": "EXPORT_OTIO",
                    "ALE": "EXPORT_ALE",
                }
                attr = aliases.get(t_raw.upper(), t_raw if t_raw.startswith("EXPORT_") else f"EXPORT_{t_raw.upper()}")
                t_const = getattr(r, attr, None)
                if t_const is None:
                    return _err(f"Unknown export type '{t_raw}' (resolved to attribute '{attr}' which is not exposed by this Resolve build)")
            else:
                t_const = t_raw  # caller already passed numeric
            sub_raw = p.get("subtype", "")
            if isinstance(sub_raw, str) and sub_raw:
                sub_attr = sub_raw if sub_raw.startswith("EXPORT_") else f"EXPORT_{sub_raw.upper()}"
                sub_const = getattr(r, sub_attr, sub_raw)
            else:
                sub_const = sub_raw
            return {"success": bool(tl.Export(p["path"], t_const, sub_const))}
        elif action == "get_setting":
            return {"settings": _ser(tl.GetSetting(p.get("name", "")))}
        elif action == "set_setting":
            return {"success": bool(tl.SetSetting(p["name"], p["value"]))}
        elif action == "insert_generator":
            r = tl.InsertGeneratorIntoTimeline(p["name"])
            return _ok() if r else _err("Failed to insert generator")
        elif action == "insert_fusion_generator":
            r = tl.InsertFusionGeneratorIntoTimeline(p["name"])
            return _ok() if r else _err("Failed to insert Fusion generator")
        elif action == "insert_fusion_composition":
            r = tl.InsertFusionCompositionIntoTimeline()
            return _ok() if r else _err("Failed to insert Fusion composition")
        elif action == "insert_ofx_generator":
            r = tl.InsertOFXGeneratorIntoTimeline(p["name"])
            return _ok() if r else _err("Failed to insert OFX generator")
        elif action == "insert_title":
            r = tl.InsertTitleIntoTimeline(p["name"])
            return _ok() if r else _err("Failed to insert title")
        elif action == "insert_fusion_title":
            r = tl.InsertFusionTitleIntoTimeline(p["name"])
            return _ok() if r else _err("Failed to insert Fusion title")
        elif action == "get_unique_id":
            return {"id": tl.GetUniqueId()}
        elif action == "get_node_graph":
            g = tl.GetNodeGraph()
            return {"available": g is not None}
        elif action == "get_media_pool_item":
            mpi = tl.GetMediaPoolItem()
            return {"name": mpi.GetName(), "id": mpi.GetUniqueId()} if mpi else {"name": None, "id": None}
        elif action == "get_mark_in_out":
            return _ser(tl.GetMarkInOut())
        elif action == "set_mark_in_out":
            return {"success": bool(tl.SetMarkInOut(p["mark_in"], p["mark_out"], p.get("type", "all")))}
        elif action == "clear_mark_in_out":
            return {"success": bool(tl.ClearMarkInOut(p.get("type", "all")))}
        elif action == "convert_to_stereo":
            return {"success": bool(tl.ConvertTimelineToStereo())}
        return _unknown(action, ["list","get_current","set_current","get_name","set_name","get_start_frame","get_end_frame","get_start_timecode","set_start_timecode","get_track_count","add_track","delete_track","get_track_sub_type","set_track_enable","get_track_enabled","set_track_lock","get_track_locked","get_track_name","set_track_name","get_items","delete_clips","set_clips_linked","duplicate","create_compound_clip","create_fusion_clip","import_into_timeline","export","get_setting","set_setting","insert_generator","insert_fusion_generator","insert_fusion_composition","insert_ofx_generator","insert_title","insert_fusion_title","get_unique_id","get_node_graph","get_media_pool_item","get_mark_in_out","set_mark_in_out","clear_mark_in_out","convert_to_stereo"])

    @mcp.tool()
    def timeline_markers(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Markers and playhead operations on the current timeline.

        Actions:
          add(frame, color, name, note, duration, custom_data?) -> {success}
          get_all() -> {markers}
          get_by_custom_data(custom_data) -> {markers}
          update_custom_data(frame, custom_data) -> {success}
          get_custom_data(frame) -> {data}
          delete_by_color(color) -> {success}
          delete_at_frame(frame) -> {success}
          delete_by_custom_data(custom_data) -> {success}
          get_current_timecode() -> {timecode}
          set_current_timecode(timecode) -> {success}
          get_current_video_item() -> {name, id}
          get_thumbnail() -> {thumbnail}

        NOTE: frame is relative to timeline start (0-based). If timeline starts
        at 01:00:00:00, that is frame 0 for markers — not 90000. Convert from
        timeline item's absolute frames by subtracting timeline.GetStartFrame().
        """
        p = params or {}
        _, tl, err = _get_tl()
        if err:
            return err

        if action == "add":
            return {"success": bool(tl.AddMarker(p["frame"], p["color"], p["name"], p["note"], p["duration"], p.get("custom_data", "")))}
        elif action == "get_all":
            return {"markers": _ser(tl.GetMarkers())}
        elif action == "get_by_custom_data":
            return {"markers": _ser(tl.GetMarkerByCustomData(p["custom_data"]))}
        elif action == "update_custom_data":
            return {"success": bool(tl.UpdateMarkerCustomData(p["frame"], p["custom_data"]))}
        elif action == "get_custom_data":
            return {"data": tl.GetMarkerCustomData(p["frame"])}
        elif action == "delete_by_color":
            return {"success": bool(tl.DeleteMarkersByColor(p["color"]))}
        elif action == "delete_at_frame":
            return {"success": bool(tl.DeleteMarkerAtFrame(p["frame"]))}
        elif action == "delete_by_custom_data":
            return {"success": bool(tl.DeleteMarkerByCustomData(p["custom_data"]))}
        elif action == "get_current_timecode":
            return {"timecode": tl.GetCurrentTimecode()}
        elif action == "set_current_timecode":
            return {"success": bool(tl.SetCurrentTimecode(p["timecode"]))}
        elif action == "get_current_video_item":
            it = tl.GetCurrentVideoItem()
            return {"name": it.GetName(), "id": it.GetUniqueId()} if it else {"name": None, "id": None}
        elif action == "get_thumbnail":
            return _ser(tl.GetCurrentClipThumbnailImage())
        return _unknown(action, ["add","get_all","get_by_custom_data","update_custom_data","get_custom_data","delete_by_color","delete_at_frame","delete_by_custom_data","get_current_timecode","set_current_timecode","get_current_video_item","get_thumbnail"])

    @mcp.tool()
    def timeline_ai(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """AI and analysis operations on the current timeline.

        Actions:
          create_subtitles(settings?) -> {success}  — omit settings for default English; full ASS styling is NOT preserved (see subtitles_styled tool for workaround)
          detect_scene_cuts() -> {success}
          analyze_dolby_vision(clip_ids?, analysis_type?) -> {success}
          grab_still() -> {success}
          grab_all_stills(source?) -> {count}
        """
        p = params or {}
        _, tl, err = _get_tl()
        if err:
            return err

        if action == "create_subtitles":
            return {"success": bool(tl.CreateSubtitlesFromAudio(p.get("settings", {})))}
        elif action == "detect_scene_cuts":
            return {"success": bool(tl.DetectSceneCuts())}
        elif action == "analyze_dolby_vision":
            clip_ids = p.get("clip_ids", [])
            items = []
            if clip_ids:
                for tt in ["video"]:
                    for ti in range(1, tl.GetTrackCount(tt) + 1):
                        for it in (tl.GetItemListInTrack(tt, ti) or []):
                            if it.GetUniqueId() in clip_ids:
                                items.append(it)
            analysis_type = p.get("analysis_type")
            return {"success": bool(tl.AnalyzeDolbyVision(items, analysis_type))}
        elif action == "grab_still":
            still = tl.GrabStill()
            return _ok() if still else _err("Failed to grab still")
        elif action == "grab_all_stills":
            stills = tl.GrabAllStills(p.get("source", 1))
            return {"count": len(stills) if stills else 0}
        return _unknown(action, ["create_subtitles","detect_scene_cuts","analyze_dolby_vision","grab_still","grab_all_stills"])
