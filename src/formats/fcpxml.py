"""FCP 7 XML round-trip support for transition injection.

DaVinci Resolve's public Python API exposes NO `AddTransition` method
(Igor Riđanović, BMD staff, confirmed this on the forum:
https://forum.blackmagicdesign.com/viewtopic.php?f=21&t=175315).
The accepted workaround is:

1. Export the current timeline as FCPXML via `Timeline.Export(path, "FCPXML")`.
2. Inject `<transitionitem>` blocks at the desired cut positions.
3. Re-import via `MediaPool.ImportTimelineFromFile(path)` (creates a new timeline).

Handle constraint: a transition of N frames requires at least N/2 frames of
unused media (trim handles) on each adjacent clip. Without them Resolve's
FCPXML parser silently rejects the transition block.

Format reference: deep research/DaVinci Resolve Scripting Research Report.md §6.
FCPXML is Apple's Final Cut Pro XML v1 format (DaVinci uses the fcp-7 dialect).
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Optional, Tuple


# Resolve's FCP 7 XML export begins with:
#   <?xml version="1.0" encoding="UTF-8"?>\r\n
#   <!DOCTYPE xmeml>\r\n
#
# DaVinci's import parser hangs Resolve (instead of returning an error) when
# given a minified XML body: `ET.tostring` emits the whole document on one
# line with LF terminators, and the parser apparently waits forever on such
# input. Verified 2026-04-24: the same tree re-serialised with 4-space
# indentation and CRLF line terminators imports cleanly via
# `MediaPool.ImportTimelineFromFile` on Resolve 20.3.2.9. We therefore
# write XML pretty-printed with Resolve-style whitespace.
_FCP7_HEADER = (
    b'<?xml version="1.0" encoding="UTF-8"?>\r\n'
    b'<!DOCTYPE xmeml>\r\n'
)


def _strip_whitespace(elem: "ET.Element") -> None:
    """Remove whitespace-only text/tails left by prior pretty-printing so
    a re-serialization doesn't compound indentation."""
    if elem.text is not None and not elem.text.strip():
        elem.text = None
    if elem.tail is not None and not elem.tail.strip():
        elem.tail = None
    for child in elem:
        _strip_whitespace(child)


def _write_with_header(tree: "ET.ElementTree", path: str) -> None:
    """Serialize `tree` to `path` in the dialect Resolve's FCP 7 XML parser
    accepts: declaration + DOCTYPE verbatim, 4-space indent, CRLF endings."""
    root = tree.getroot()
    _strip_whitespace(root)
    # ET.indent (Python 3.9+) pretty-prints in place.
    ET.indent(tree, space="    ", level=0)
    body_lf = ET.tostring(root, encoding="UTF-8", xml_declaration=False)
    # Normalise any stray \r then convert to CRLF.
    body_crlf = body_lf.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    with open(path, "wb") as fh:
        fh.write(_FCP7_HEADER)
        fh.write(body_crlf)
        if not body_crlf.endswith(b"\r\n"):
            fh.write(b"\r\n")


@dataclass
class ClipHandles:
    """Handle availability on a clip — how many frames of trim are available."""
    clip_id: str  # FCPXML element id (e.g. "clipitem-1")
    start: int    # timeline start frame
    end: int      # timeline end frame
    in_point: int  # source media in-point (left handle = in_point)
    out_point: int # source media out-point (duration - out_point = right handle on media)
    media_duration: int  # source media total frames

    @property
    def left_handle(self) -> int:
        return max(0, self.in_point)

    @property
    def right_handle(self) -> int:
        return max(0, self.media_duration - self.out_point)


def validate_handles(
    left_clip: ClipHandles,
    right_clip: ClipHandles,
    transition_duration_frames: int,
) -> Tuple[bool, str]:
    """Return (ok, diagnostic). `diagnostic` is empty if ok."""
    half = (transition_duration_frames + 1) // 2
    if left_clip.right_handle < half:
        return (
            False,
            f"Left clip '{left_clip.clip_id}' has only {left_clip.right_handle} frames of right-side "
            f"handle; transition needs {half}.",
        )
    if right_clip.left_handle < half:
        return (
            False,
            f"Right clip '{right_clip.clip_id}' has only {right_clip.left_handle} frames of left-side "
            f"handle; transition needs {half}.",
        )
    return (True, "")


def inject_cross_dissolve(
    fcpxml_path: str,
    *,
    cut_frame: int,
    duration_frames: int,
    timebase: int = 25,
    ntsc: bool = False,
) -> None:
    """Mutate an FCPXML file in place: add a `<transitionitem>` at the specified cut.

    `cut_frame` is the timeline frame where two adjacent clips meet. The transition
    is centred on that cut (half the duration before, half after).
    """
    tree = ET.parse(fcpxml_path)
    root = tree.getroot()

    # FCPXML dialect: find the first video track (descend through any wrapper).
    # Structure (fcp-7 dialect): sequence/media/video/track
    track = _find_first_video_track(root)
    if track is None:
        raise ValueError(f"No video <track> found in {fcpxml_path}")

    # FCP 7 XML transitionitem must sit BETWEEN the two clipitems it bridges,
    # in document order, so insert it at the correct index in the <track>.
    insert_idx = None
    for i, child in enumerate(list(track)):
        if child.tag == "clipitem":
            try:
                s = int((child.findtext("start") or "0"))
            except ValueError:
                continue
            if s >= cut_frame:
                insert_idx = i
                break
    transition = ET.Element("transitionitem")
    if insert_idx is None:
        track.append(transition)
    else:
        track.insert(insert_idx, transition)

    start_frame = cut_frame - duration_frames // 2
    end_frame = start_frame + duration_frames

    ET.SubElement(transition, "start").text = str(start_frame)
    ET.SubElement(transition, "end").text = str(end_frame)
    ET.SubElement(transition, "alignment").text = "center"

    rate = ET.SubElement(transition, "rate")
    ET.SubElement(rate, "timebase").text = str(timebase)
    ET.SubElement(rate, "ntsc").text = "TRUE" if ntsc else "FALSE"

    # FCP 7 XML requires a nested <effect> block describing the transition.
    effect = ET.SubElement(transition, "effect")
    ET.SubElement(effect, "name").text = "Cross Dissolve"
    ET.SubElement(effect, "effectid").text = "Cross Dissolve"
    ET.SubElement(effect, "effectcategory").text = "Dissolve"
    ET.SubElement(effect, "effecttype").text = "transition"
    ET.SubElement(effect, "mediatype").text = "video"

    _write_with_header(tree, fcpxml_path)


def enumerate_cuts(fcpxml_path: str) -> List[Tuple[int, str, str]]:
    """Return a list of (cut_frame, left_clip_id, right_clip_id) for every
    clip boundary on the first video track. Useful to pick targets for
    `inject_cross_dissolve`."""
    tree = ET.parse(fcpxml_path)
    root = tree.getroot()
    track = _find_first_video_track(root)
    if track is None:
        return []
    clips: List[Tuple[int, int, str]] = []  # (start, end, id)
    for ci in track.findall("clipitem"):
        cid = ci.get("id", "")
        s = int((ci.findtext("start") or "0"))
        e = int((ci.findtext("end") or "0"))
        clips.append((s, e, cid))
    clips.sort(key=lambda t: t[0])
    cuts: List[Tuple[int, str, str]] = []
    for i in range(len(clips) - 1):
        left_start, left_end, left_id = clips[i]
        right_start, _, right_id = clips[i + 1]
        if left_end == right_start:  # adjacent
            cuts.append((left_end, left_id, right_id))
    return cuts


def read_clip_handles(fcpxml_path: str) -> List[ClipHandles]:
    """Extract handle info per clip on the first video track.

    FCP 7 XML emits `<file id="X"><duration>...</duration>...</file>` on first
    occurrence and a bare `<file id="X"/>` back-reference for every later clipitem
    that uses the same source. We resolve the reference via a first-pass id-map.
    """
    tree = ET.parse(fcpxml_path)
    root = tree.getroot()
    # First pass: build file-id -> duration map from every <file> element with children.
    file_durations: dict[str, int] = {}
    for fe in root.iter("file"):
        fid = fe.get("id")
        dur_text = fe.findtext("duration")
        if fid and dur_text:
            try:
                file_durations[fid] = int(dur_text)
            except ValueError:
                pass
    track = _find_first_video_track(root)
    if track is None:
        return []
    result: List[ClipHandles] = []
    for ci in track.findall("clipitem"):
        cid = ci.get("id", "")
        s = int((ci.findtext("start") or "0"))
        e = int((ci.findtext("end") or "0"))
        ip = int((ci.findtext("in") or "0"))
        op = int((ci.findtext("out") or "0"))
        file_el = ci.find("file")
        dur = 0
        if file_el is not None:
            inline_dur = file_el.findtext("duration")
            if inline_dur:
                try:
                    dur = int(inline_dur)
                except ValueError:
                    dur = 0
            else:
                fid = file_el.get("id")
                if fid:
                    dur = file_durations.get(fid, 0)
        result.append(ClipHandles(
            clip_id=cid, start=s, end=e, in_point=ip, out_point=op, media_duration=dur,
        ))
    return result


def _find_first_video_track(root: ET.Element) -> Optional[ET.Element]:
    # Search any nested <video><track> path (xpath ancestor-agnostic).
    for video in root.iter("video"):
        track = video.find("track")
        if track is not None:
            return track
    return None


def set_sequence_name(fcpxml_path: str, new_name: str) -> bool:
    """Rewrite `<sequence><name>...</name>` in a FCP 7 XML export.

    Resolve's export auto-appends ' (Resolve)' to the sequence name, so a
    naive re-import conflicts with itself on the second round-trip. Call
    this before `ImportTimelineFromFile` to avoid duplicate-name rejection.
    """
    tree = ET.parse(fcpxml_path)
    root = tree.getroot()
    changed = False
    for seq in root.iter("sequence"):
        name_el = seq.find("name")
        if name_el is not None:
            name_el.text = new_name
            changed = True
            break
    if changed:
        _write_with_header(tree, fcpxml_path)
    return changed


__all__ = [
    "ClipHandles",
    "validate_handles",
    "inject_cross_dissolve",
    "enumerate_cuts",
    "read_clip_handles",
    "set_sequence_name",
]
