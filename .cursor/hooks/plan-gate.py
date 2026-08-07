#!/usr/bin/env python3
"""preToolUse: nudge planner-first when editing non-allowlisted paths without a plan."""
from __future__ import annotations

import json
import os
import sys
from typing import Any

_HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from _common import (  # noqa: E402
    event_cwd,
    extract_paths,
    is_allowlisted_path,
    normalize_rel_path,
    plan_exists,
)


def _tool_input(event: dict[str, Any]) -> dict[str, Any]:
    for key in ("input", "tool_input", "arguments", "args"):
        val = event.get(key)
        if isinstance(val, dict):
            return val
    # Some payloads put path at the top level.
    return event if isinstance(event, dict) else {}


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        # Fail open: do not block tool use if hook can't parse input.
        return 0

    if not isinstance(event, dict):
        return 0

    tool_input = _tool_input(event)
    paths = extract_paths(tool_input)
    cwd = event_cwd(event)

    touches_non_allowlisted = False
    for p in paths:
        rel = normalize_rel_path(p, cwd)
        if not is_allowlisted_path(rel):
            touches_non_allowlisted = True
            break

    if (not plan_exists(event)) and touches_non_allowlisted:
        sys.stdout.write(
            json.dumps(
                {
                    "permission": "ask",
                    "user_message": (
                        "No `IMPLEMENTATION_PLAN.md` detected. Recommended flow is "
                        "`planner` → (you say) `ACT` → `implementer`. "
                        "Proceed with code changes anyway?"
                    ),
                    "agent_message": (
                        "Plan gate hook: suggest creating IMPLEMENTATION_PLAN.md "
                        "before editing code."
                    ),
                }
            )
        )
        return 0

    sys.stdout.write(json.dumps({"permission": "allow"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
