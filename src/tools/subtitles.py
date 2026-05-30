"""Styled subtitles via Fusion Text+ macro injection.

DaVinci's native subtitle track flattens all `.ass` V4+ styling on import.
To preserve font / colour / outline we translate each dialogue event into a
dedicated Fusion Title clip on a reserved video track. The Text+ node
inside each clip is configured from the event's style.

See deep research/§5 (Gemini report) for the workaround background.
"""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

from ._helpers import _ok, _err, _unknown, _get_tl, _check
from ..formats import ass_parser, text_plus_builder


def register(mcp) -> None:
    @mcp.tool()
    def subtitles_styled(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Inject styled subtitles by generating one Fusion Text+ clip per event.

        Actions:
          preview(path) -> {events, styles, play_res_x, play_res_y}
            Parse an .ass file without touching Resolve. Safe.

          plan(path, target_track?, framerate?) -> {events_plan}
            Dry-run: shows what from_ass(do_insert=true) would attempt, with
            each event's computed timeline frame range + resolved style. Does
            not touch Resolve. Safe.

          from_ass(path, target_track?, framerate?, do_insert=false) -> {plan | inserted, skipped, events}
            Default (do_insert=false): returns the same info as `plan`.

            OPT-IN risky (do_insert=true): actually calls
            Timeline.InsertFusionTitleIntoTimeline per event and rewrites
            each clip's Fusion Text+ node. OBSERVED TO HANG RESOLVE on
            v20.3.2.9 — BMD's Fusion-title insert APIs intermittently block
            forever when the Edit page state is "wrong" for them. Do NOT
            opt in unless you've verified this works on your Resolve build.

        Recommendation: duplicate the current timeline first
        (`timeline.duplicate`), so if the risky path hangs, the original is
        untouched.
        """
        p = params or {}

        if action == "preview":
            path = _resolve_path(p.get("path"))
            if not path or not os.path.exists(path):
                return _err(f"ASS file not found: {p.get('path')}")
            af = ass_parser.parse(path)
            return {
                "events": [{
                    "index": i,
                    "start_seconds": e.start_seconds,
                    "end_seconds": e.end_seconds,
                    "style": e.style,
                    "text_raw": e.text,
                } for i, e in enumerate(af.events)],
                "styles": [{
                    "name": s.name,
                    "font": s.fontname,
                    "size": s.fontsize,
                    "primary_colour": s.primary_colour,
                    "outline_colour": s.outline_colour,
                    "outline": s.outline,
                } for s in af.styles.values()],
                "play_res_x": af.play_res_x,
                "play_res_y": af.play_res_y,
            }

        elif action in ("from_ass", "plan"):
            path = _resolve_path(p.get("path"))
            if not path or not os.path.exists(path):
                return _err(f"ASS file not found: {p.get('path')}")
            _, tl, err = _get_tl()
            if err:
                return err
            af = ass_parser.parse(path)
            target_track = int(p.get("target_track", 2))
            framerate = float(p.get("framerate", 25.0))
            timeline_start = tl.GetStartFrame() or 0

            # Build the plan (what would be inserted). Safe — no Resolve writes.
            plan_events = []
            for i, ev in enumerate(af.events):
                start_f = int(round(ev.start_seconds * framerate)) + timeline_start
                end_f = int(round(ev.end_seconds * framerate)) + timeline_start
                style = af.styles.get(ev.style)
                plan_events.append({
                    "index": i,
                    "start_frame": start_f,
                    "end_frame": end_f,
                    "duration_frames": max(1, end_f - start_f),
                    "style": ev.style,
                    "text": ev.text,
                    "font": style.fontname if style else None,
                    "font_size": style.fontsize if style else None,
                    "primary_colour": style.primary_colour if style else None,
                    "outline_colour": style.outline_colour if style else None,
                    "outline": style.outline if style else 0,
                })

            if action == "plan" or not p.get("do_insert", False):
                return _ok(
                    mode="plan",
                    track=target_track,
                    framerate=framerate,
                    timeline_start_frame=timeline_start,
                    events_plan=plan_events,
                    note=(
                        "This is a dry-run plan. To attempt the actual insertion, "
                        "re-call with params.do_insert=true (KNOWN TO HANG RESOLVE "
                        "on v20.3.2.9 — use at your own risk)."
                    ),
                )

            # Risky path — actually insert Fusion Text+ clips.
            result = text_plus_builder.build_text_plus_track(
                tl,
                af,
                target_track_index=target_track,
                framerate=framerate,
                timeline_start_frame=timeline_start,
            )
            return _ok(mode="inserted", **result)

        return _unknown(action, ["preview", "plan", "from_ass"])


def _resolve_path(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    if os.path.isabs(path):
        return path
    fixtures_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures"
    )
    candidate = os.path.join(fixtures_dir, path)
    if os.path.exists(candidate):
        return candidate
    return path
