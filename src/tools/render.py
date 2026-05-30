"""Render pipeline compound tool."""
from __future__ import annotations
from typing import Any, Dict, Optional

from ._helpers import _ok, _err, _unknown, _check, _ser
from ._safety import require_confirm


def register(mcp) -> None:
    @mcp.tool()
    def render(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Render pipeline: jobs, presets, formats, codecs, and rendering.

        Actions:
          add_job() -> {job_id}
          delete_job(job_id, confirm=True) -> {success}
          delete_all_jobs(confirm=True) -> {success}
          list_jobs() -> {jobs}
          get_job_status(job_id) -> {status}
          start(job_ids?, interactive?) -> {success}
          stop() -> {success}
          is_rendering() -> {rendering}
          get_formats() -> {formats}
          get_codecs(format) -> {codecs}
          get_format_and_codec() -> {format, codec}
          set_format_and_codec(format, codec) -> {success}
          get_mode() -> {mode}
          set_mode(mode) -> {success}
          get_resolutions(format, codec) -> {resolutions}
          set_settings(settings) -> {success}
          list_presets() -> {presets}
          load_preset(name) -> {success}
          save_preset(name) -> {success}
          delete_preset(name, confirm=True) -> {success}
          quick_export_presets() -> {presets}
          quick_export(preset, params?) -> {status}
        """
        p = params or {}
        _, proj, err = _check()
        if err:
            return err

        if action == "add_job":
            jid = proj.AddRenderJob()
            return {"job_id": jid} if jid else _err("Failed to add render job")
        elif action == "delete_job":
            warn = require_confirm(p, action="delete_job", target=f"render job {p.get('job_id')}")
            if warn:
                return warn
            return {"success": bool(proj.DeleteRenderJob(p["job_id"]))}
        elif action == "delete_all_jobs":
            warn = require_confirm(p, action="delete_all_jobs", target="all queued render jobs")
            if warn:
                return warn
            return {"success": bool(proj.DeleteAllRenderJobs())}
        elif action == "list_jobs":
            return {"jobs": _ser(proj.GetRenderJobList())}
        elif action == "get_job_status":
            return _ser(proj.GetRenderJobStatus(p["job_id"]))
        elif action == "start":
            job_ids = p.get("job_ids")
            interactive = p.get("interactive", False)
            if job_ids:
                return {"success": bool(proj.StartRendering(job_ids, interactive))}
            return {"success": bool(proj.StartRendering(interactive))}
        elif action == "stop":
            proj.StopRendering()
            return _ok()
        elif action == "is_rendering":
            return {"rendering": bool(proj.IsRenderingInProgress())}
        elif action == "get_formats":
            return {"formats": _ser(proj.GetRenderFormats())}
        elif action == "get_codecs":
            return {"codecs": _ser(proj.GetRenderCodecs(p["format"]))}
        elif action == "get_format_and_codec":
            return _ser(proj.GetCurrentRenderFormatAndCodec())
        elif action == "set_format_and_codec":
            return {"success": bool(proj.SetCurrentRenderFormatAndCodec(p["format"], p["codec"]))}
        elif action == "get_mode":
            return {"mode": proj.GetCurrentRenderMode()}
        elif action == "set_mode":
            return {"success": bool(proj.SetCurrentRenderMode(p["mode"]))}
        elif action == "get_resolutions":
            return {"resolutions": _ser(proj.GetRenderResolutions(p["format"], p["codec"]))}
        elif action == "set_settings":
            return {"success": bool(proj.SetRenderSettings(p["settings"]))}
        elif action == "list_presets":
            return {"presets": proj.GetRenderPresetList()}
        elif action == "load_preset":
            return {"success": bool(proj.LoadRenderPreset(p["name"]))}
        elif action == "save_preset":
            return {"success": bool(proj.SaveAsNewRenderPreset(p["name"]))}
        elif action == "delete_preset":
            warn = require_confirm(p, action="delete_preset", target=f"render preset '{p.get('name')}'")
            if warn:
                return warn
            return {"success": bool(proj.DeleteRenderPreset(p["name"]))}
        elif action == "quick_export_presets":
            return {"presets": proj.GetQuickExportRenderPresets()}
        elif action == "quick_export":
            return _ser(proj.RenderWithQuickExport(p["preset"], p.get("params", {})))
        return _unknown(action, ["add_job","delete_job","delete_all_jobs","list_jobs","get_job_status","start","stop","is_rendering","get_formats","get_codecs","get_format_and_codec","set_format_and_codec","get_mode","set_mode","get_resolutions","set_settings","list_presets","load_preset","save_preset","delete_preset","quick_export_presets","quick_export"])
