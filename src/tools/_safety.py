"""Confirm-flag gate for destructive actions.

Per the MCP 2025-11-25 spec and the v2 rewrite plan, any action that deletes,
overwrites, or affects shared state requires the caller to pass
``"confirm": true`` in the params dict. Without it, we return a structured
warning describing the intended operation so the LLM can reissue with the flag.

Source: deep research/DaVinci Resolve Scripting Research Report.md §9 —
"Idempotency and the Dry-Run Constraint".
"""

from __future__ import annotations

from typing import Any, Dict, Optional


def require_confirm(
    params: Optional[Dict[str, Any]],
    *,
    action: str,
    target: str,
    reason: str = "This action is destructive and cannot be undone via the MCP layer.",
) -> Optional[Dict[str, Any]]:
    """If params["confirm"] is not True, return a warning dict describing what
    would happen. Callers should do::

        warn = require_confirm(p, action="delete", target=f"project '{name}'")
        if warn:
            return warn

    Returns None when the confirm flag is set — caller may proceed.
    """
    if params and params.get("confirm") is True:
        return None
    return {
        "error": "confirm_required",
        "action": action,
        "target": target,
        "message": (
            f"{reason} Re-issue with \"confirm\": true in params to proceed. "
            f"Intended operation: {action} on {target}."
        ),
    }


__all__ = ["require_confirm"]
