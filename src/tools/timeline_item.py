"""Timeline-item compound tools.

Groups:
- timeline_item — clip properties, transform, crop, composite, audio, retime.
  KEYFRAME ACTIONS REMOVED in v2 — BMD's TimelineItem class has no
  AddKeyframe / ModifyKeyframe / DeleteKeyframe / SetKeyframeInterpolation
  methods. The v1 dispatch would throw `'NoneType' object is not callable`.
  All keyframe work must go through the new `fusion_animator` tool.
- timeline_item_markers — per-clip markers, flags, clip color
- timeline_item_takes — take management
"""
from __future__ import annotations
from typing import Any, Dict, Optional

from ._helpers import (
    _ok, _err, _unknown, _get_item, _get_mp, _find_clip, _ser,
)


_KEYFRAME_REDIRECT = {
    "error": "keyframing_unavailable_on_timeline_item",
    "message": (
        "Edit-page keyframes (AddKeyframe / ModifyKeyframe / DeleteKeyframe / "
        "SetKeyframeInterpolation) do NOT exist in BMD's Python Scripting API. "
        "They were present in v1 of this MCP server and silently threw "
        "'NoneType object is not callable'. For animated transforms use the "
        "`fusion_animator` tool instead — it drives animation through Fusion "
        "BezierSpline (1D inputs) or Path (2D inputs) with correct Lock/Unlock "
        "semantics. See deep research/§3 for details."
    ),
    "redirect_to": "fusion_animator",
}


def register(mcp) -> None:
    @mcp.tool()
    def timeline_item(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Properties, transforms, crop, composite, audio, retime. Identify by
        track_type, track_index, item_index.

        KEYFRAMING removed — use `fusion_animator` tool (Edit-page keyframes
        are not exposed by BMD's Python API).

        Actions:
          get_name(track_type?, track_index?, item_index?) -> {name}
          get_property(key?, ...) -> {properties}
          set_property(key, value, ...) -> {success}
          get_duration(...) -> {duration}
          get_start(...) -> {start}
          get_end(...) -> {end}
          get_source_start_frame(...) -> {frame}
          get_source_end_frame(...) -> {frame}
          get_source_start_time(...) -> {time}
          get_source_end_time(...) -> {time}
          get_left_offset(...) -> {offset}
          get_right_offset(...) -> {offset}
          set_clip_enabled(enabled, ...) -> {success}
          get_clip_enabled(...) -> {enabled}
          update_sidecar(...) -> {success}
          get_unique_id(...) -> {id}
          get_media_pool_item(...) -> {name, id}
          get_stereo_convergence(...) -> {values}
          get_stereo_left_window(...) -> {params}
          get_stereo_right_window(...) -> {params}
          get_linked_items(...) -> {items}
          get_track_type_and_index(...) -> {track_type, track_index}
          get_source_audio_mapping(...) -> {mapping}
          load_burnin_preset(name, ...) -> {success}
          get_retime(...) -> {process, motion_estimation}
          set_retime(process?, motion_estimation?, ...) -> {success}
          get_transform(...) -> {Pan, Tilt, ZoomX, ZoomY, RotationAngle, ...}
          set_transform(Pan?, Tilt?, ZoomX?, ZoomY?, RotationAngle?, ...) -> {success}
          get_crop(...) -> {CropLeft, CropRight, CropTop, CropBottom, CropSoftness, CropRetain}
          set_crop(CropLeft?, CropRight?, CropTop?, CropBottom?, ...) -> {success}
          get_composite(...) -> {Opacity, CompositeMode}
          set_composite(Opacity?, CompositeMode?, ...) -> {success}
          get_audio(...) -> {Volume, Pan, AudioSyncOffset, ...}
          set_audio(Volume?, Pan?, ...) -> {success}

        Default: track_type="video", track_index=1, item_index=0
        """
        p = params or {}

        if action in ("get_keyframes", "add_keyframe", "modify_keyframe", "delete_keyframe", "set_keyframe_interpolation"):
            return _KEYFRAME_REDIRECT

        tl, item, err = _get_item(p)
        if err:
            return err

        if action == "get_name":
            return {"name": item.GetName()}
        elif action == "get_property":
            # BMD's GetProperty() with no args returns a dict of all properties;
            # with a key it returns that one value. Don't pass an empty string
            # — it's treated as an unknown key and returns null.
            key = p.get("key")
            val = item.GetProperty(key) if key else item.GetProperty()
            return {"properties": _ser(val)}
        elif action == "set_property":
            return {"success": bool(item.SetProperty(p["key"], p["value"]))}
        elif action == "get_duration":
            return {"duration": item.GetDuration()}
        elif action == "get_start":
            return {"start": item.GetStart()}
        elif action == "get_end":
            return {"end": item.GetEnd()}
        elif action == "get_source_start_frame":
            return {"frame": item.GetSourceStartFrame()}
        elif action == "get_source_end_frame":
            return {"frame": item.GetSourceEndFrame()}
        elif action == "get_source_start_time":
            return {"time": item.GetSourceStartTime()}
        elif action == "get_source_end_time":
            return {"time": item.GetSourceEndTime()}
        elif action == "get_left_offset":
            return {"offset": item.GetLeftOffset()}
        elif action == "get_right_offset":
            return {"offset": item.GetRightOffset()}
        elif action == "set_clip_enabled":
            return {"success": bool(item.SetClipEnabled(p["enabled"]))}
        elif action == "get_clip_enabled":
            return {"enabled": bool(item.GetClipEnabled())}
        elif action == "update_sidecar":
            return {"success": bool(item.UpdateSidecar())}
        elif action == "get_unique_id":
            return {"id": item.GetUniqueId()}
        elif action == "get_media_pool_item":
            mpi = item.GetMediaPoolItem()
            return {"name": mpi.GetName(), "id": mpi.GetUniqueId()} if mpi else {"name": None, "id": None}
        elif action == "get_stereo_convergence":
            return {"values": _ser(item.GetStereoConvergenceValues())}
        elif action == "get_stereo_left_window":
            return {"params": _ser(item.GetStereoLeftFloatingWindowParams())}
        elif action == "get_stereo_right_window":
            return {"params": _ser(item.GetStereoRightFloatingWindowParams())}
        elif action == "get_linked_items":
            linked = item.GetLinkedItems() or []
            return {"items": [{"name": it.GetName(), "id": it.GetUniqueId()} for it in linked]}
        elif action == "get_track_type_and_index":
            result = item.GetTrackTypeAndIndex()
            return {"track_type": result[0], "track_index": result[1]} if result else _err("Failed")
        elif action == "get_source_audio_mapping":
            return {"mapping": item.GetSourceAudioChannelMapping()}
        elif action == "load_burnin_preset":
            return {"success": bool(item.LoadBurnInPreset(p["name"]))}

        elif action == "get_retime":
            return {"process": item.GetProperty("RetimeProcess"), "motion_estimation": item.GetProperty("MotionEstimation")}
        elif action == "set_retime":
            process_map = {"project": 0, "nearest": 1, "frame_blend": 2, "optical_flow": 3}
            results = {}
            if "process" in p:
                val = p["process"]
                if isinstance(val, str):
                    val = process_map.get(val.lower())
                    if val is None:
                        return _err(f"Invalid process. Use: {', '.join(process_map.keys())} or integer 0-3")
                results["process"] = bool(item.SetProperty("RetimeProcess", val))
            if "motion_estimation" in p:
                results["motion_estimation"] = bool(item.SetProperty("MotionEstimation", p["motion_estimation"]))
            return _ok(**results) if results else _err("Specify process (0-3 or name) and/or motion_estimation (0-6)")

        elif action == "get_transform":
            keys = ["Pan", "Tilt", "ZoomX", "ZoomY", "ZoomGang", "RotationAngle", "AnchorPointX", "AnchorPointY", "Pitch", "Yaw", "FlipX", "FlipY"]
            return {k: item.GetProperty(k) for k in keys}
        elif action == "set_transform":
            valid = {"Pan", "Tilt", "ZoomX", "ZoomY", "ZoomGang", "RotationAngle", "AnchorPointX", "AnchorPointY", "Pitch", "Yaw", "FlipX", "FlipY"}
            results = {}
            for k, v in p.items():
                if k in valid:
                    results[k] = bool(item.SetProperty(k, v))
            return _ok(**results) if results else _err(f"Specify one or more of: {', '.join(sorted(valid))}")

        elif action == "get_crop":
            keys = ["CropLeft", "CropRight", "CropTop", "CropBottom", "CropSoftness", "CropRetain"]
            return {k: item.GetProperty(k) for k in keys}
        elif action == "set_crop":
            valid = {"CropLeft", "CropRight", "CropTop", "CropBottom", "CropSoftness", "CropRetain"}
            results = {}
            for k, v in p.items():
                if k in valid:
                    results[k] = bool(item.SetProperty(k, v))
            return _ok(**results) if results else _err(f"Specify one or more of: {', '.join(sorted(valid))}")

        elif action == "get_composite":
            return {"Opacity": item.GetProperty("Opacity"), "CompositeMode": item.GetProperty("CompositeMode")}
        elif action == "set_composite":
            results = {}
            if "Opacity" in p:
                results["Opacity"] = bool(item.SetProperty("Opacity", p["Opacity"]))
            if "CompositeMode" in p:
                results["CompositeMode"] = bool(item.SetProperty("CompositeMode", p["CompositeMode"]))
            return _ok(**results) if results else _err("Specify Opacity and/or CompositeMode")

        elif action == "get_audio":
            keys = ["Volume", "Pan", "AudioSyncOffsetIsManual", "AudioSyncOffset"]
            return {k: item.GetProperty(k) for k in keys}
        elif action == "set_audio":
            valid = {"Volume", "Pan", "AudioSyncOffsetIsManual", "AudioSyncOffset"}
            results = {}
            for k, v in p.items():
                if k in valid:
                    results[k] = bool(item.SetProperty(k, v))
            return _ok(**results) if results else _err(f"Specify one or more of: {', '.join(sorted(valid))}")

        return _unknown(action, ["get_name","get_property","set_property","get_duration","get_start","get_end","get_source_start_frame","get_source_end_frame","get_source_start_time","get_source_end_time","get_left_offset","get_right_offset","set_clip_enabled","get_clip_enabled","update_sidecar","get_unique_id","get_media_pool_item","get_stereo_convergence","get_stereo_left_window","get_stereo_right_window","get_linked_items","get_track_type_and_index","get_source_audio_mapping","load_burnin_preset","get_retime","set_retime","get_transform","set_transform","get_crop","set_crop","get_composite","set_composite","get_audio","set_audio"])

    @mcp.tool()
    def timeline_item_markers(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Markers, flags, and clip color on timeline items. Identify by track_type, track_index, item_index.

        Actions:
          add(frame, color, name, note, duration, custom_data?, ...) -> {success}
          get_all(...) -> {markers}
          get_by_custom_data(custom_data, ...) -> {markers}
          update_custom_data(frame, custom_data, ...) -> {success}
          get_custom_data(frame, ...) -> {data}
          delete_by_color(color, ...) -> {success}
          delete_at_frame(frame, ...) -> {success}
          delete_by_custom_data(custom_data, ...) -> {success}
          add_flag(color, ...) -> {success}
          get_flags(...) -> {flags}
          clear_flags(color, ...) -> {success}
          get_clip_color(...) -> {color}
          set_clip_color(color, ...) -> {success}
          clear_clip_color(...) -> {success}

        NOTE: Placing a marker whose duration terminates at the clip's last
        frame fails silently (BMD C-binding bug). Project onto MediaPoolItem
        via `media_pool_item_markers` as workaround.
        """
        p = params or {}
        _, item, err = _get_item(p)
        if err:
            return err

        if action == "add":
            return {"success": bool(item.AddMarker(p["frame"], p["color"], p["name"], p["note"], p["duration"], p.get("custom_data", "")))}
        elif action == "get_all":
            return {"markers": _ser(item.GetMarkers())}
        elif action == "get_by_custom_data":
            return {"markers": _ser(item.GetMarkerByCustomData(p["custom_data"]))}
        elif action == "update_custom_data":
            return {"success": bool(item.UpdateMarkerCustomData(p["frame"], p["custom_data"]))}
        elif action == "get_custom_data":
            return {"data": item.GetMarkerCustomData(p["frame"])}
        elif action == "delete_by_color":
            return {"success": bool(item.DeleteMarkersByColor(p["color"]))}
        elif action == "delete_at_frame":
            return {"success": bool(item.DeleteMarkerAtFrame(p["frame"]))}
        elif action == "delete_by_custom_data":
            return {"success": bool(item.DeleteMarkerByCustomData(p["custom_data"]))}
        elif action == "add_flag":
            return {"success": bool(item.AddFlag(p["color"]))}
        elif action == "get_flags":
            return {"flags": item.GetFlagList()}
        elif action == "clear_flags":
            return {"success": bool(item.ClearFlags(p["color"]))}
        elif action == "get_clip_color":
            return {"color": item.GetClipColor()}
        elif action == "set_clip_color":
            return {"success": bool(item.SetClipColor(p["color"]))}
        elif action == "clear_clip_color":
            return {"success": bool(item.ClearClipColor())}
        return _unknown(action, ["add","get_all","get_by_custom_data","update_custom_data","get_custom_data","delete_by_color","delete_at_frame","delete_by_custom_data","add_flag","get_flags","clear_flags","get_clip_color","set_clip_color","clear_clip_color"])

    @mcp.tool()
    def timeline_item_takes(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Take management on timeline items. Identify by track_type, track_index, item_index.

        Actions:
          add(clip_id, start_frame?, end_frame?, ...) -> {success}
          get_count(...) -> {count}
          get_selected_index(...) -> {index}
          get_by_index(index, ...) -> {take}
          select(index, ...) -> {success}
          delete(index, ...) -> {success}
          finalize(...) -> {success}

        Default: track_type="video", track_index=1, item_index=0
        """
        p = params or {}
        _, item, err = _get_item(p)
        if err:
            return err

        if action == "add":
            _, _, mp, mp_err = _get_mp()
            if mp_err:
                return mp_err
            clip = _find_clip(mp.GetRootFolder(), p["clip_id"])
            if not clip:
                return _err(f"Clip not found: {p['clip_id']}")
            return {"success": bool(item.AddTake(clip, p.get("start_frame", 0), p.get("end_frame", 0)))}
        elif action == "get_count":
            return {"count": item.GetTakesCount()}
        elif action == "get_selected_index":
            return {"index": item.GetSelectedTakeIndex()}
        elif action == "get_by_index":
            return _ser(item.GetTakeByIndex(p["index"]))
        elif action == "select":
            return {"success": bool(item.SelectTakeByIndex(p["index"]))}
        elif action == "delete":
            return {"success": bool(item.DeleteTakeByIndex(p["index"]))}
        elif action == "finalize":
            return {"success": bool(item.FinalizeTake())}
        return _unknown(action, ["add","get_count","get_selected_index","get_by_index","select","delete","finalize"])
