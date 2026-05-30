"""Minimal parser for Advanced SubStation Alpha (ASS V4+) subtitle files.

Handles the `[Script Info]`, `[V4+ Styles]`, and `[Events]` sections. V4+
override tags inside dialogue text (e.g. `{\\c&H00FF00&}`) are preserved as
literal strings — downstream code (text_plus_builder) may strip or apply
them to Fusion Text+ properties.

Format reference: http://www.tcax.org/docs/ass-specs.htm
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


ASS_COLOUR_RE = re.compile(r"&H(?P<val>[0-9A-Fa-f]{2,8})&?")


@dataclass
class AssStyle:
    name: str
    fontname: str = "Arial"
    fontsize: float = 48.0
    primary_colour: str = "&H00FFFFFF"  # AABBGGRR
    secondary_colour: str = "&H000000FF"
    outline_colour: str = "&H00000000"
    back_colour: str = "&H00000000"
    bold: bool = False
    italic: bool = False
    outline: float = 2.0
    shadow: float = 0.0
    alignment: int = 2  # 1-9 numpad layout
    margin_l: int = 10
    margin_r: int = 10
    margin_v: int = 10
    raw: Dict[str, str] = field(default_factory=dict)


@dataclass
class AssEvent:
    layer: int
    start_seconds: float
    end_seconds: float
    style: str
    name: str
    margin_l: int
    margin_r: int
    margin_v: int
    effect: str
    text: str
    raw: Dict[str, str] = field(default_factory=dict)


@dataclass
class AssFile:
    play_res_x: int = 1920
    play_res_y: int = 1080
    styles: Dict[str, AssStyle] = field(default_factory=dict)
    events: List[AssEvent] = field(default_factory=list)


def parse(path: str) -> AssFile:
    with open(path, "r", encoding="utf-8-sig") as f:
        text = f.read()
    return parse_string(text)


def parse_string(text: str) -> AssFile:
    af = AssFile()
    section: Optional[str] = None
    style_format: List[str] = []
    event_format: List[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(";") or line.startswith("!:"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue

        if section == "Script Info":
            if ":" in line:
                k, _, v = line.partition(":")
                k = k.strip()
                v = v.strip()
                if k.lower() == "playresx":
                    try:
                        af.play_res_x = int(v)
                    except ValueError:
                        pass
                elif k.lower() == "playresy":
                    try:
                        af.play_res_y = int(v)
                    except ValueError:
                        pass

        elif section == "V4+ Styles":
            if line.lower().startswith("format:"):
                style_format = [c.strip() for c in line.split(":", 1)[1].split(",")]
            elif line.lower().startswith("style:"):
                vals = [c.strip() for c in line.split(":", 1)[1].split(",")]
                row = dict(zip(style_format, vals))
                style = AssStyle(
                    name=row.get("Name", "Default"),
                    fontname=row.get("Fontname", "Arial"),
                    fontsize=_as_float(row.get("Fontsize"), 48),
                    primary_colour=row.get("PrimaryColour", "&H00FFFFFF"),
                    secondary_colour=row.get("SecondaryColour", "&H000000FF"),
                    outline_colour=row.get("OutlineColour", "&H00000000"),
                    back_colour=row.get("BackColour", "&H00000000"),
                    bold=_as_bool(row.get("Bold")),
                    italic=_as_bool(row.get("Italic")),
                    outline=_as_float(row.get("Outline"), 2.0),
                    shadow=_as_float(row.get("Shadow"), 0.0),
                    alignment=int(_as_float(row.get("Alignment"), 2)),
                    margin_l=int(_as_float(row.get("MarginL"), 10)),
                    margin_r=int(_as_float(row.get("MarginR"), 10)),
                    margin_v=int(_as_float(row.get("MarginV"), 10)),
                    raw=row,
                )
                af.styles[style.name] = style

        elif section == "Events":
            if line.lower().startswith("format:"):
                event_format = [c.strip() for c in line.split(":", 1)[1].split(",")]
            elif line.lower().startswith("dialogue:"):
                payload = line.split(":", 1)[1]
                # Text field may contain commas, so only split on the first N-1 commas.
                n = len(event_format)
                parts = payload.split(",", n - 1)
                parts = [part.strip() for part in parts]
                row = dict(zip(event_format, parts))
                af.events.append(AssEvent(
                    layer=int(_as_float(row.get("Layer"), 0)),
                    start_seconds=_timestamp_to_seconds(row.get("Start", "0:00:00.00")),
                    end_seconds=_timestamp_to_seconds(row.get("End", "0:00:00.00")),
                    style=row.get("Style", "Default"),
                    name=row.get("Name", ""),
                    margin_l=int(_as_float(row.get("MarginL"), 0)),
                    margin_r=int(_as_float(row.get("MarginR"), 0)),
                    margin_v=int(_as_float(row.get("MarginV"), 0)),
                    effect=row.get("Effect", ""),
                    text=row.get("Text", ""),
                    raw=row,
                ))
    return af


def _timestamp_to_seconds(ts: str) -> float:
    # "H:MM:SS.cs"
    try:
        h, m, s = ts.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    except (ValueError, AttributeError):
        return 0.0


def _as_float(x, default):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _as_bool(x) -> bool:
    # ASS uses -1 for true, 0 for false.
    try:
        return int(float(x)) != 0
    except (TypeError, ValueError):
        return False


def ass_color_to_rgba(ass: str) -> tuple[float, float, float, float]:
    """Convert ASS colour (&HAABBGGRR) to normalised (R, G, B, A) floats in 0-1."""
    m = ASS_COLOUR_RE.search(ass or "")
    if not m:
        return (1.0, 1.0, 1.0, 1.0)
    val = m.group("val")
    # Pad to 8 hex digits (AABBGGRR)
    val = val.rjust(8, "0")
    aa = int(val[0:2], 16)
    bb = int(val[2:4], 16)
    gg = int(val[4:6], 16)
    rr = int(val[6:8], 16)
    # ASS alpha is inverse (0 = opaque). Convert to 1 = opaque.
    alpha = 1.0 - (aa / 255.0)
    return (rr / 255.0, gg / 255.0, bb / 255.0, alpha)


__all__ = [
    "AssStyle",
    "AssEvent",
    "AssFile",
    "parse",
    "parse_string",
    "ass_color_to_rgba",
]
