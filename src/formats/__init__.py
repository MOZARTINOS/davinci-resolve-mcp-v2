"""Offline file-format adapters for DaVinci Resolve.

Resolve's Python API is missing several features that have to be synthesised
as files on disk and ingested via `ImportFusionComp` / `ImportIntoTimeline`:

- setting_writer — emit valid `.setting` Lua-table files (Fusion macros / comps).
- fcpxml — parse + inject `<transitionitem>` blocks, round-trip via FCPXML export.
- ass_parser — read Advanced SubStation Alpha V4+ files (preserves styling the
  native subtitle importer flattens).
- text_plus_builder — turn parsed ASS events into Fusion Text+ clips on a timeline.

See `deep research/DaVinci Resolve MCP Server — Python Scripting Cheat Sheet (A–J).md`
sections C, E, F for the format contracts.
"""
