#!/usr/bin/env python3
"""beforeSubmitPrompt: if user says ACT without a plan, inject planner guidance."""
from __future__ import annotations

import json
import os
import re
import sys
from typing import Any

_HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from _common import plan_exists  # noqa: E402

ACT_RE = re.compile(
    r"(^\s*ACT\b|\bACT\s*:|开始实现|按计划执行)",
    re.IGNORECASE | re.MULTILINE,
)


def _extract_prompt(event: dict[str, Any]) -> str:
    for key in ("prompt", "text", "input", "message", "content"):
        val = event.get(key)
        if isinstance(val, str) and val.strip():
            return val
    inp = event.get("input")
    if isinstance(inp, dict):
        for key in ("prompt", "text", "message", "content"):
            val = inp.get(key)
            if isinstance(val, str) and val.strip():
                return val
    return ""


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0

    if not isinstance(event, dict):
        return 0

    prompt = _extract_prompt(event)
    if not prompt or not ACT_RE.search(prompt):
        return 0

    if plan_exists(event):
        return 0

    msg = (
        "NOTE (hook): User said ACT / start implementing, but no "
        "`IMPLEMENTATION_PLAN.md` was found. Use `planner` first to produce the plan "
        "(or create one from `templates/IMPLEMENTATION_PLAN.md`), then wait for ACT "
        "again before changing business code."
    )
    sys.stdout.write(
        json.dumps(
            {
                "additional_context": msg,
                "agent_message": "ACT without plan detected; inject planner guidance.",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
