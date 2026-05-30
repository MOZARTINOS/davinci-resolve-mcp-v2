"""Timeline transitions via FCPXML round-trip.

BMD's Python Scripting API does NOT expose `AddTransition`. The only
reliable programmatic path to a clip transition is:

  timeline.Export(path, "FCPXML") -> parse XML -> inject <transitionitem>
  -> MediaPool.ImportTimelineFromFile(path) -> creates a NEW timeline

We never mutate the source timeline directly.

Constraints:
- Transition of N frames requires >= N/2 frames of unused media on each
  adjacent clip. If handles are insufficient, Resolve silently drops the
  transition on re-import. This tool validates up-front.
- Re-import produces a brand-new timeline; the caller typically switches
  to the new one via `timeline.set_current`.
- Resolve's FCPXML parser hangs on minified XML (verified 20.3.2.9).
  `formats.fcpxml._write_with_header` handles this by pretty-printing
  with CRLF + 4-space indent before the re-import.
"""
from __future__ import annotations

import os
import tempfile
import uuid
from typing import Any, Dict, Optional

from ._helpers import get_resolve, _ok, _err, _unknown, _check, _get_tl, _get_mp, _resolve_safe_dir
from ._safety import require_confirm
from ..formats import fcpxml


def _safe_fcpxml_path(prefix: str) -> str:
    """Return a writable path Resolve's sandbox can reach.

    Windows AppData\\Local\\Temp is blocked for Resolve — `_resolve_safe_dir`
    redirects to ~/Documents/resolve-stills. We use `.xml` (not `.fcpxml`)
    because we export in FCP 7 XML dialect; Resolve's ImportTimelineFromFile
    detects format by extension, and `.fcpxml` is reserved for the newer
    FCPXML 1.x bundle format.
    """
    safe = _resolve_safe_dir(tempfile.gettempdir())
    os.makedirs(safe, exist_ok=True)
    return os.path.join(safe, f"{prefix}_{uuid.uuid4().hex[:8]}.xml")


def _fcpxml_export_const(_project_ignored=None):
    """Resolve.Export() needs a numeric enum, not a string.

    We prefer FCP_7_XML because:
    1. It produces a SINGLE file (newer FCPXML 1.8+ exports as a `.fcpxml/`
       bundle directory — a package, not a file — which Python's ET.parse
       can't open directly).
    2. Its schema (`sequence/media/video/track/clipitem` with `<transitionitem>`)
       is what `formats.fcpxml` was built to parse and mutate. FCPXML 1.x uses
       a completely different `spine/asset-clip` schema.

    Constants live on the resolve handle via `__getattr__` (they don't show
    up in `dir(resolve)`).
    """
    r = get_resolve()
    if r is None:
        return None
    for name in ("EXPORT_FCP_7_XML", "EXPORT_FCPXML_1_8", "EXPORT_FCPXML_1_9",
                 "EXPORT_FCPXML_1_10", "EXPORT_FCPXML_1_11"):
        try:
            val = getattr(r, name)
        except AttributeError:
            continue
        if val is not None:
            return val
    return None


def register(mcp) -> None:
    @mcp.tool()
    def timeline_transitions(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Inject cross-dissolves (and other transitions) via FCPXML round-trip.

        Actions:
          list_cuts() -> {cuts}
            Returns every clip boundary on video track 1 that a transition
            can target: [{cut_frame, left_clip_id, right_clip_id, left_handle, right_handle}, ...].
            Use these frame numbers with add_cross_dissolve.

          validate(cut_frame, duration_frames) -> {ok, diagnostic, left_handle, right_handle}
            Pre-flight the handle constraint for a specific cut before inserting.

          add_cross_dissolve(cut_frames, duration_frames, new_timeline_name?, do_import?, confirm=True) -> {success, new_timeline, fcpxml_path}
            cut_frames: single int OR list of ints - frame positions on the
              current timeline where clip boundaries live (use list_cuts first).
            duration_frames: e.g. 24 (for ~1-second crossfade at 24fps).

            Exports the current timeline as FCP 7 XML, injects the
            transition(s), renames the sequence, and re-imports as a NEW
            timeline. The original timeline is not modified.

            `do_import=False` opts out of the re-import step and returns
            `fcpxml_path` for the caller to import via Resolve's UI.
            Default is True since the 2026-04-24 formatter fix (CRLF + 4-space
            indent on the mutated XML) eliminated the import hang that
            previously affected 20.3.2.9.

        Typical usage (add 12-frame dissolves at every boundary):
          cuts = timeline_transitions.list_cuts()["cuts"]
          frames = [c["cut_frame"] for c in cuts if min(c["left_handle"], c["right_handle"]) >= 6]
          result = timeline_transitions.add_cross_dissolve(cut_frames=frames, duration_frames=12, confirm=True)
          # -> result["new_timeline"] - name of the imported timeline
        """
        p = params or {}
        _, proj, err = _check()
        if err:
            return err
        _, tl, err = _get_tl()
        if err:
            return err

        if action == "list_cuts":
            fcpxml_type = _fcpxml_export_const(proj)
            if fcpxml_type is None:
                return _err("Resolve exposes no EXPORT_FCPXML_* constant on this version.")
            path = _safe_fcpxml_path("_list_cuts")
            try:
                if not tl.Export(path, fcpxml_type):
                    return _err("Timeline.Export FCPXML failed - ensure the active timeline has clips and Resolve supports FCPXML export on this version.")
                if not os.path.exists(path):
                    return _err(f"FCPXML export reported success but file not found at {path}")
                cuts = fcpxml.enumerate_cuts(path)
                handles = {h.clip_id: h for h in fcpxml.read_clip_handles(path)}
            finally:
                try:
                    os.unlink(path)
                except OSError:
                    pass
            out = []
            for cut_frame, left_id, right_id in cuts:
                lh = handles.get(left_id)
                rh = handles.get(right_id)
                out.append({
                    "cut_frame": cut_frame,
                    "left_clip_id": left_id,
                    "right_clip_id": right_id,
                    "left_handle": lh.right_handle if lh else 0,
                    "right_handle": rh.left_handle if rh else 0,
                })
            return {"cuts": out}

        elif action == "validate":
            cut_frame = p.get("cut_frame")
            dur = p.get("duration_frames")
            if cut_frame is None or dur is None:
                return _err("cut_frame and duration_frames required")
            fcpxml_type = _fcpxml_export_const(proj)
            if fcpxml_type is None:
                return _err("Resolve exposes no EXPORT_FCPXML_* constant on this version.")
            path = _safe_fcpxml_path("_validate")
            try:
                if not tl.Export(path, fcpxml_type):
                    return _err("Timeline.Export FCPXML failed")
                if not os.path.exists(path):
                    return _err(f"FCPXML export reported success but file not found at {path}")
                cuts = fcpxml.enumerate_cuts(path)
                handles = {h.clip_id: h for h in fcpxml.read_clip_handles(path)}
            finally:
                try:
                    os.unlink(path)
                except OSError:
                    pass
            match = next((c for c in cuts if c[0] == cut_frame), None)
            if not match:
                return _err(f"No adjacent clip boundary found at frame {cut_frame}. Use list_cuts.")
            _, left_id, right_id = match
            lh = handles.get(left_id)
            rh = handles.get(right_id)
            if lh is None or rh is None:
                return _err(f"Could not resolve handle info for clip_ids {left_id}/{right_id}")
            ok, diag = fcpxml.validate_handles(lh, rh, int(dur))
            return {"ok": ok, "diagnostic": diag, "left_handle": lh.right_handle, "right_handle": rh.left_handle}

        elif action == "add_cross_dissolve":
            warn = require_confirm(
                p,
                action="add_cross_dissolve",
                target="new timeline (via FCPXML round-trip)",
                reason="Creates a NEW timeline with the transitions applied. The original timeline is preserved.",
            )
            if warn:
                return warn
            cut_frames = p.get("cut_frames")
            dur = p.get("duration_frames")
            if cut_frames is None or dur is None:
                return _err("cut_frames (int or list) and duration_frames required")
            if isinstance(cut_frames, int):
                cut_frames = [cut_frames]
            new_name = p.get("new_timeline_name") or f"{tl.GetName()} with_transitions"

            fcpxml_type = _fcpxml_export_const(proj)
            if fcpxml_type is None:
                return _err("Resolve exposes no EXPORT_FCPXML_* constant on this version.")

            # Export to a persistent, Resolve-reachable path (re-imported below).
            path = _safe_fcpxml_path("_add_dissolve")
            if not tl.Export(path, fcpxml_type):
                return _err("Timeline.Export FCPXML failed")
            if not os.path.exists(path):
                return _err(f"FCPXML export reported success but file not found at {path}")

            # Validate handles up-front; skip any cut that would be silently dropped.
            cuts = fcpxml.enumerate_cuts(path)
            handles = {h.clip_id: h for h in fcpxml.read_clip_handles(path)}
            injected = []
            skipped = []
            for frame in cut_frames:
                match = next((c for c in cuts if c[0] == frame), None)
                if not match:
                    skipped.append({"cut_frame": frame, "reason": "no adjacent boundary"})
                    continue
                _, left_id, right_id = match
                lh = handles.get(left_id)
                rh = handles.get(right_id)
                if lh is None or rh is None:
                    skipped.append({"cut_frame": frame, "reason": "missing handle info"})
                    continue
                ok, diag = fcpxml.validate_handles(lh, rh, int(dur))
                if not ok:
                    skipped.append({"cut_frame": frame, "reason": diag})
                    continue
                fcpxml.inject_cross_dissolve(
                    path, cut_frame=frame, duration_frames=int(dur),
                )
                injected.append(frame)

            if not injected:
                return _err(f"No transitions were valid to inject. Skipped: {skipped}")

            # Resolve's FCPXML parser previously hung on our mutated output
            # because `ET.tostring` emits minified, LF-terminated XML that the
            # parser does not accept. `formats.fcpxml._write_with_header` now
            # pretty-prints with CRLF + 4-space indent and the programmatic
            # re-import works reliably. `do_import=False` is still offered for
            # callers who want to inspect the mutated XML before importing.
            if not p.get("do_import", True):
                fcpxml.set_sequence_name(path, new_name)
                return _ok(
                    fcpxml_path=path,
                    injected=injected,
                    skipped=skipped,
                    next_step=(
                        "Skipped programmatic import (do_import=false). "
                        "Import `fcpxml_path` via File > Import > Timeline... or "
                        "re-run with do_import=true."
                    ),
                )

            # Resolve's export auto-names the sequence 'X (Resolve)', which
            # would conflict with an existing '(Resolve)'-suffixed timeline
            # on re-import. Rewrite to our desired unique name first.
            fcpxml.set_sequence_name(path, new_name)

            # Re-import the mutated FCPXML as a new timeline.
            _, _, mp, mperr = _get_mp()
            if mperr:
                return mperr
            new_tl = mp.ImportTimelineFromFile(path)
            if not new_tl:
                return _err(
                    "ImportTimelineFromFile returned None. Common causes: "
                    "duplicate timeline name (another timeline already uses this name), "
                    "XML schema incompatibility, or desynced clip UUIDs."
                )
            return _ok(
                new_timeline=new_tl.GetName(),
                injected=injected,
                skipped=skipped,
                fcpxml_path=path,
            )

        return _unknown(action, ["list_cuts", "validate", "add_cross_dissolve"])
