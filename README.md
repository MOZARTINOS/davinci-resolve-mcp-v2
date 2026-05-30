# DaVinci Resolve MCP — v2 architecture rebuild

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10--3.14-green.svg)](https://www.python.org/downloads/)
[![DaVinci Resolve](https://img.shields.io/badge/DaVinci%20Resolve-18.5+-darkred.svg)](https://www.blackmagicdesign.com/products/davinciresolve)

> **Attribution.** This repository is an **independent v2 re-architecture and extension** of
> **[samuelgursky/davinci-resolve-mcp](https://github.com/samuelgursky/davinci-resolve-mcp)** (MIT,
> © DaVinci Resolve MCP Contributors). The upstream project is the source of the DaVinci Resolve
> Scripting API coverage and the legacy 342-tool granular server. Its original README is preserved
> verbatim here as [`README.upstream.md`](README.upstream.md), including the author's credits and
> acknowledgments. The work *described in this file* — the modular rewrite, the safety layer, and the
> three new capability modules below — is my contribution on top of that base. See
> [What's mine vs. upstream](#whats-mine-vs-upstream) for an honest split.

A [Model Context Protocol](https://modelcontextprotocol.io) server that lets an AI assistant
(Claude, Cursor, Windsurf) drive **DaVinci Resolve Studio** through its Python Scripting API —
import media, build timelines, grade, animate Fusion, render.

---

## Why a v2 rebuild

The upstream server is feature-complete but ships as a **single 2,500-line `server.py`** alongside an
8,500-line granular variant. That monolith is hard to extend, test in isolation, or reason about. v2
keeps full backward compatibility (`--full` still launches the legacy 342-tool server) while
restructuring the default path around three ideas:

### 1. Modular, slim entry point
`src/server.py` drops from ~2,500 lines to **~90**. It only wires up logging, the lazy Resolve
connection, and a tool registry. Every tool now lives in a focused module under `src/tools/`
(`app`, `media`, `timeline`, `timeline_item`, `color`, `fusion`, `render`, …), registered via a
single `register_all(mcp)` call. New tool groups are added by dropping in a module and appending one
line — no edits to a mega-file.

### 2. A confirm-gate safety layer (`tools/_safety.py`)
Any destructive action (delete a project, overwrite a timeline, clear markers) must be re-issued with
`"confirm": true`. Without the flag the tool returns a **structured warning** describing exactly what
*would* happen, so the model can decide and re-call — instead of silently mutating shared project
state. This is the "safe-mode / dry-run before destructive op" pattern that an autonomous agent layer
needs to be trusted against a real editing project.

```python
warn = require_confirm(params, action="delete", target=f"project '{name}'")
if warn:
    return warn   # → {"error": "confirm_required", "action": ..., "message": "Re-issue with \"confirm\": true"}
# ... safe to proceed
```

### 3. Resilient lazy connection
`get_resolve()` auto-launches Resolve if it isn't running and **validates the cached handle on every
call** — a Resolve restart leaves a stale C-extension handle that fails with a cryptic `'NoneType'
object is not callable`; v2 detects that, invalidates the cache, and reconnects transparently.

---

## New capabilities the BMD API doesn't expose directly

The interesting engineering in v2 is working *around* gaps in Blackmagic's public scripting API.
Three things Resolve simply does not let you script were rebuilt on top of formats it *does* round-trip:

| Module | Gap in BMD's API | Approach |
|---|---|---|
| **`fusion_animator`** | No edit-page keyframe API (`AddKeyframe`/`ModifyKeyframe` aren't exposed) | Drives animation through the **Fusion comp node graph** instead, where keyframes *are* scriptable. |
| **`timeline_transitions`** | No `AddTransition` call exists | Round-trips the timeline through **FCPXML** (`formats/fcpxml.py`) to insert transitions, then re-imports. |
| **`subtitles_styled`** | The native subtitle importer flattens `.ass` V4+ styling | Parses `.ass` (`formats/ass_parser.py`) and **translates each styled line into a Text+ macro** (`formats/text_plus_builder.py`). |

These are the kind of "the platform says no, so route through a format it can't refuse" solutions that
don't show up in the API docs — they came out of live testing against Resolve 18/19/20.

---

## What's mine vs. upstream

**Honest split**, because it matters:

- **Upstream (samuelgursky):** the entire DaVinci Resolve Scripting API coverage, the 342-tool granular
  server (`src/resolve_mcp_server.py`), the installer, the cross-platform path detection, and the
  original test suite. This is the foundation and the bulk of the line count.
- **This v2 layer (mine):** the modular `src/tools/` architecture and slim `server.py`, the
  `_safety.py` confirm-gate, the resilient lazy-connect, and the three `formats/`-backed capability
  modules above (`fusion_animator`, `timeline_transitions`, `subtitles_styled`).

If you want the canonical, fully-documented tool catalogue and the upstream author's own framing, read
[`README.upstream.md`](README.upstream.md).

---

## Quick start

```bash
# 1. Install (detects your OS + Resolve install, sets up the venv)
python install.py

# 2. Run the default v2 compound server
python src/server.py

# 3. Or the legacy granular 342-tool server
python src/server.py --full
```

Requires **DaVinci Resolve Studio 18.5+** with external scripting enabled, and Python 3.10–3.14.
Point your MCP client at `python src/server.py`. Full install/config details are in
[`README.upstream.md`](README.upstream.md).

---

## License

MIT — see [`LICENSE`](LICENSE). The license is inherited from the upstream project and applies to this
fork unchanged; see [`NOTICE`](NOTICE) for the attribution chain.

## Acknowledgments

- **[Samuel Gursky](https://github.com/samuelgursky)** — author of the upstream `davinci-resolve-mcp`
  this builds on.
- Blackmagic Design — DaVinci Resolve and its scripting API.
- The Model Context Protocol team.

---

*Maintained by [MOZARTINOS](https://github.com/MOZARTINOS) — AI / Agentic Systems Architect, Norway.*
