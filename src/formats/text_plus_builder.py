"""Build Fusion Title (Text+) generator clips on a Resolve timeline from parsed ASS events.

DaVinci's native subtitle importer flattens all `.ass` V4+ styling on
ingestion. To preserve font/colour/outline we drop one Fusion Text+
title clip per dialogue event onto a dedicated video track.

This module exposes `build_text_plus_track(tl, events, styles, ...)` that:
1. Ensures there's a video track reserved for captions (adds if needed).
2. Inserts a Fusion-title generator for every event via
   `timeline.InsertFusionTitleIntoTimeline(name)`.
3. Adjusts each new item's Start/End to the event's frame range.
4. Opens the item's Fusion comp and configures its Text+ node with the
   event's styling (font, size, primary colour, outline).

Limitation: steps 3-4 depend on the Resolve UI state being permissive.
Inserted Fusion titles land under the playhead in Edit-mode 'Insert' or
'Overwrite' depending on user setting. Setting Start/End can be done
via `SetProperty` in some versions but is not universal; this module
falls back to placing items sequentially and relying on the caller
to align the playhead between inserts.
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from .ass_parser import AssEvent, AssFile, AssStyle, ass_color_to_rgba


# The Text+ generator's name in the media pool (user-locale independent).
# Resolve 18/19/20 ship it as "Text+" on the default generators list.
TEXT_PLUS_GENERATOR_NAME = "Text+"


def build_text_plus_track(
    tl,
    ass: AssFile,
    *,
    target_track_index: int = 2,
    framerate: float = 25.0,
    timeline_start_frame: int = 0,
    progress_cb=None,
) -> dict:
    """Drop one Fusion Text+ clip per ASS event on video track `target_track_index`.

    Returns a dict with `{inserted, skipped, track}` counts + diagnostic list.
    The caller must:
    - Open the Edit page (otherwise Resolve may refuse insert calls).
    - Clear or lock any existing content on the target track before calling,
      since v1's Resolve API has no "insert at exact frame" primitive — we
      rely on sequential playhead positioning.
    """
    inserted = []
    skipped: List[Tuple[int, str]] = []

    # Ensure the video track exists.
    while tl.GetTrackCount("video") < target_track_index:
        tl.AddTrack("video", "")

    for idx, event in enumerate(ass.events):
        start_frame = _seconds_to_frame(event.start_seconds, framerate) + timeline_start_frame
        end_frame = _seconds_to_frame(event.end_seconds, framerate) + timeline_start_frame
        duration = max(1, end_frame - start_frame)

        # Move the playhead so the Fusion title lands at the right place.
        try:
            tl.SetCurrentTimecode(_frame_to_timecode(start_frame, framerate))
        except Exception:
            pass

        if progress_cb:
            try:
                progress_cb(idx, len(ass.events), event.text[:40])
            except Exception:
                pass

        ok = tl.InsertFusionTitleIntoTimeline(TEXT_PLUS_GENERATOR_NAME)
        if not ok:
            skipped.append((idx, f"InsertFusionTitleIntoTimeline('{TEXT_PLUS_GENERATOR_NAME}') returned False"))
            continue

        # Find the last inserted item on the target track — it's the one we just created.
        items = tl.GetItemListInTrack("video", target_track_index) or []
        if not items:
            skipped.append((idx, "no item found after insert"))
            continue
        # The newly inserted item is the one whose start frame matches our target.
        new_item = None
        for it in items:
            if it.GetStart() == start_frame:
                new_item = it
                break
        if new_item is None:
            new_item = items[-1]

        # Duration: no generic SetDuration, but SetProperty("Duration", ...) works
        # in some versions. Fall back to leaving default generator length.
        try:
            new_item.SetProperty("Duration", duration)
        except Exception:
            pass

        # Style the Text+ node inside the clip's Fusion comp.
        style = ass.styles.get(event.style) or AssStyle(name=event.style)
        styled = _apply_style_to_item(new_item, event, style)
        inserted.append({
            "event_index": idx,
            "text": event.text,
            "start_frame": start_frame,
            "end_frame": end_frame,
            "text_plus_configured": styled,
        })

    return {
        "inserted": len(inserted),
        "skipped": len(skipped),
        "track": target_track_index,
        "events": inserted,
        "errors": [{"event_index": i, "reason": r} for i, r in skipped],
    }


def _apply_style_to_item(item, event: AssEvent, style: AssStyle) -> bool:
    """Open the item's Fusion comp and configure its Text+ node."""
    if item.GetFusionCompCount() < 1:
        if not item.AddFusionComp():
            return False
    comp = item.GetFusionCompByIndex(1)
    if not comp:
        return False
    # Find the Text+ tool. Resolve's Fusion title template typically names it "Template".
    text_tool = None
    try:
        tools = comp.GetToolList(False, "TextPlus")
    except Exception:
        tools = None
    if tools:
        # Pick the first TextPlus tool.
        for key in tools:
            text_tool = tools[key]
            break
    if text_tool is None:
        try:
            text_tool = comp.FindToolByID("TextPlus")
        except Exception:
            text_tool = None
    if text_tool is None:
        return False

    # Strip ASS override tags so only readable text reaches the caption.
    plain = _strip_ass_tags(event.text)

    r, g, b, a = ass_color_to_rgba(style.primary_colour)
    or_, og, ob, _ = ass_color_to_rgba(style.outline_colour)

    try:
        text_tool.StyledText = plain
    except Exception:
        pass
    try:
        text_tool.Size = style.fontsize / 1000.0  # Fusion expects normalised
    except Exception:
        pass
    try:
        text_tool.Font = style.fontname
    except Exception:
        pass
    try:
        text_tool.Red = r
        text_tool.Green = g
        text_tool.Blue = b
    except Exception:
        pass
    if style.outline > 0:
        try:
            # Border enabling attributes vary across Resolve versions.
            text_tool.Border = style.outline / 1000.0
            text_tool.BorderRed = or_
            text_tool.BorderGreen = og
            text_tool.BorderBlue = ob
        except Exception:
            pass
    return True


_ASS_TAG_RE = None


def _strip_ass_tags(text: str) -> str:
    global _ASS_TAG_RE
    if _ASS_TAG_RE is None:
        import re
        _ASS_TAG_RE = re.compile(r"\{[^}]*\}")
    return _ASS_TAG_RE.sub("", text or "").replace("\\N", "\n")


def _seconds_to_frame(seconds: float, fps: float) -> int:
    return int(round(seconds * fps))


def _frame_to_timecode(frame: int, fps: float) -> str:
    total_seconds = frame / fps
    h = int(total_seconds // 3600)
    m = int((total_seconds % 3600) // 60)
    s = int(total_seconds % 60)
    f = int(round((total_seconds - int(total_seconds)) * fps))
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


__all__ = ["build_text_plus_track", "TEXT_PLUS_GENERATOR_NAME"]
