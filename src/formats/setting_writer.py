"""Emit valid Fusion `.setting` / `.comp` files (plain-text Lua-table format).

DaVinci Resolve's Fusion stores macros and node graphs as Lua-table text.
Since `TimelineItem.ImportFusionComp(path)` accepts these files, we can
synthesize animations offline and drop them onto a clip — the only
reliable path to pre-built keyframed animation in v2.

Format references:
- deep research/DaVinci Resolve MCP Server — Python Scripting Cheat Sheet (A–J).md §C
- deep research/DaVinci Resolve Scripting Research Report.md §4
- https://www.steakunderwater.com/wesuckless/viewtopic.php?t=1581

Format rules:
- File starts with `{` at root level (NOT `Composition { ... }`).
- `ordered() { ... }` preserves tool evaluation order.
- BezierSpline knots: `{Value = v, RH = {tHandle, vHandle}, LH = {tHandle, vHandle}, Flags = {Smooth = true/false, Linear = true/false}}`.
- Ease-in/out: set `Flags = {Linear = false}` and tangent handles at ±1/3 of the distance to neighboring knots.
- Without MediaIn/MediaOut, ImportFusionComp overlays on existing comp (usually desired).
"""
from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple, Union


Knot1D = Tuple[float, float]  # (time, value)
Knot2D = Tuple[float, Tuple[float, float]]  # (time, (x, y))
Easing = str  # "linear" | "smooth" | "ease_in" | "ease_out" | "ease_in_out"


def write_transform_size_bezier(
    path: str,
    knots: Sequence[Knot1D],
    *,
    easing: Easing = "smooth",
    tool_name: str = "Transform1",
) -> None:
    """Write a `.setting` file containing a `Transform` node whose `Size` input
    is driven by a BezierSpline with the given 1D knots.

    knots: sequence of (time, value) pairs. Time in composition frames.
    """
    content = _build_transform_1d(tool_name=tool_name, input_name="Size", knots=knots, easing=easing)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def write_1d_input_bezier(
    path: str,
    tool_type: str,
    input_name: str,
    knots: Sequence[Knot1D],
    *,
    easing: Easing = "smooth",
    tool_name: str = "Tool1",
) -> None:
    """Generic: write a node of `tool_type` with `input_name` driven by a 1D BezierSpline."""
    content = _build_tool_1d(
        tool_type=tool_type,
        tool_name=tool_name,
        input_name=input_name,
        knots=knots,
        easing=easing,
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def write_2d_input_path(
    path: str,
    tool_type: str,
    input_name: str,
    knots: Sequence[Knot2D],
    *,
    tool_name: str = "Tool1",
) -> None:
    """Write a node with a 2D vector input driven by a Path modifier.

    Used for Center / Position / anchor point style inputs. Path knots are
    (time, (x, y)) tuples.
    """
    content = _build_tool_2d(
        tool_type=tool_type,
        tool_name=tool_name,
        input_name=input_name,
        knots=knots,
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


# ──────────────────────────────────────────────────────────────────────────────
# Lua-table builders
# ──────────────────────────────────────────────────────────────────────────────


def _bezier_flags(easing: Easing) -> str:
    easing = easing.lower()
    if easing == "linear":
        return "Flags = { Linear = true }"
    if easing == "ease_in":
        return "Flags = { Smooth = true, EaseIn = true }"
    if easing == "ease_out":
        return "Flags = { Smooth = true, EaseOut = true }"
    if easing in ("smooth", "ease_in_out"):
        return "Flags = { Smooth = true }"
    return "Flags = { Linear = true }"


def _compute_tangents(knots: Sequence[Knot1D], i: int) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """Return (LH, RH) tangent pairs for knot i using the 1/3-distance heuristic."""
    t, v = knots[i]
    # RH points toward next knot; LH points toward previous knot. At 1/3 distance.
    rh_time = t
    rh_val = v
    if i + 1 < len(knots):
        nt, nv = knots[i + 1]
        rh_time = t + (nt - t) / 3.0
        rh_val = v + (nv - v) / 3.0
    lh_time = t
    lh_val = v
    if i > 0:
        pt, pv = knots[i - 1]
        lh_time = t - (t - pt) / 3.0
        lh_val = v - (v - pv) / 3.0
    return (lh_time, lh_val), (rh_time, rh_val)


def _format_knots_1d(knots: Sequence[Knot1D], easing: Easing) -> str:
    out_lines: List[str] = []
    for i, (t, v) in enumerate(knots):
        lh, rh = _compute_tangents(knots, i)
        lh_part = f"LH = {{ {lh[0]}, {lh[1]} }}"
        rh_part = f"RH = {{ {rh[0]}, {rh[1]} }}"
        flags = _bezier_flags(easing)
        out_lines.append(
            f"                [{t}] = {{ {v}, {lh_part}, {rh_part}, {flags} }},"
        )
    return "\n".join(out_lines)


def _build_tool_1d(
    *,
    tool_type: str,
    tool_name: str,
    input_name: str,
    knots: Sequence[Knot1D],
    easing: Easing,
) -> str:
    spline_name = f"{tool_name}{input_name}"
    knot_lines = _format_knots_1d(knots, easing)
    return f"""{{
    Tools = ordered() {{
        {tool_name} = {tool_type} {{
            Inputs = {{
                {input_name} = Input {{
                    SourceOp = "{spline_name}",
                    Source = "Value",
                }},
            }},
            ViewInfo = OperatorInfo {{ Pos = {{ 0, 0 }} }},
        }},
        {spline_name} = BezierSpline {{
            SplineColor = {{ Red = 225, Green = 255, Blue = 0 }},
            CtrlWZoom = false,
            KeyFrames = {{
{knot_lines}
            }},
        }},
    }},
    ActiveTool = "{tool_name}"
}}
"""


def _build_transform_1d(
    *,
    tool_name: str,
    input_name: str,
    knots: Sequence[Knot1D],
    easing: Easing,
) -> str:
    """Transform convenience — includes Center at (0.5, 0.5) so the node evaluates properly."""
    spline_name = f"{tool_name}{input_name}"
    knot_lines = _format_knots_1d(knots, easing)
    return f"""{{
    Tools = ordered() {{
        {tool_name} = Transform {{
            Inputs = {{
                Center = Input {{ Value = {{ 0.5, 0.5 }} }},
                {input_name} = Input {{
                    SourceOp = "{spline_name}",
                    Source = "Value",
                }},
            }},
            ViewInfo = OperatorInfo {{ Pos = {{ 0, 0 }} }},
        }},
        {spline_name} = BezierSpline {{
            SplineColor = {{ Red = 225, Green = 255, Blue = 0 }},
            CtrlWZoom = false,
            KeyFrames = {{
{knot_lines}
            }},
        }},
    }},
    ActiveTool = "{tool_name}"
}}
"""


def _build_tool_2d(
    *,
    tool_type: str,
    tool_name: str,
    input_name: str,
    knots: Sequence[Knot2D],
) -> str:
    """2D animation via Path modifier."""
    path_name = f"{tool_name}{input_name}Path"
    # Path entries: [time] = { X = x, Y = y, Interpolation = "Linear" }
    path_lines = []
    for t, (x, y) in knots:
        path_lines.append(
            f"                [{t}] = {{ X = {x}, Y = {y}, LH = {{ {t}, 0 }}, RH = {{ {t}, 0 }} }},"
        )
    path_block = "\n".join(path_lines)
    return f"""{{
    Tools = ordered() {{
        {tool_name} = {tool_type} {{
            Inputs = {{
                {input_name} = Input {{
                    SourceOp = "{path_name}",
                    Source = "Position",
                }},
            }},
            ViewInfo = OperatorInfo {{ Pos = {{ 0, 0 }} }},
        }},
        {path_name} = PolyPath {{
            PolyLine = {{
                Points = {{
{path_block}
                }},
            }},
        }},
    }},
    ActiveTool = "{tool_name}"
}}
"""


__all__ = [
    "write_transform_size_bezier",
    "write_1d_input_bezier",
    "write_2d_input_path",
    "Knot1D",
    "Knot2D",
    "Easing",
]
