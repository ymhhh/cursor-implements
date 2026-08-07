#!/usr/bin/env python3
"""postToolUse: remind acceptance evidence when a plan exists."""
from __future__ import annotations

import json
import os
import sys

_HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
if _HOOKS_DIR not in sys.path:
    sys.path.insert(0, _HOOKS_DIR)

from _common import plan_exists  # noqa: E402


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        event = {}

    if not isinstance(event, dict):
        event = {}

    if not plan_exists(event):
        return 0

    msg = (
        "Step checkpoint reminder:\n"
        "- If you're implementing a plan step, capture acceptance evidence (tests/behavior) "
        "and rollback notes.\n"
        "- Consider running `test-runner` for the smallest sufficient test set.\n"
        "- Before finishing, use `verifier` to verdict Pass/Fail/Blocked against "
        "acceptance criteria.\n"
    )
    sys.stdout.write(json.dumps({"additional_context": msg}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
