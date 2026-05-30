"""Compound tool registry for the v2 rewrite.

`register_all(mcp)` registers every ported tool. Call once from `server.py`
AFTER `helpers.bind_get_resolve(fn)` has been called with the lazy-connect
function, otherwise tool invocations will raise `RuntimeError`.
"""
from __future__ import annotations

from . import app
from . import media
from . import timeline
from . import timeline_item
from . import color
from . import fusion
from . import render


_ALL_MODULES = [
    app,
    media,
    timeline,
    timeline_item,
    color,
    fusion,
    render,
]


def register_all(mcp) -> None:
    """Register every ported v2 tool on the given FastMCP instance.

    New tools added in Phase 3-5 (`fusion_animator`, `timeline_transitions`,
    `subtitles_styled`) will be appended here as they're implemented.
    """
    for mod in _ALL_MODULES:
        mod.register(mcp)

    # Phase 3-5 additions (guarded — modules may not yet be complete):
    try:
        from . import fusion_animator  # noqa: F401
        fusion_animator.register(mcp)
    except (ImportError, AttributeError):
        pass
    try:
        from . import transitions  # noqa: F401
        transitions.register(mcp)
    except (ImportError, AttributeError):
        pass
    try:
        from . import subtitles  # noqa: F401
        subtitles.register(mcp)
    except (ImportError, AttributeError):
        pass
