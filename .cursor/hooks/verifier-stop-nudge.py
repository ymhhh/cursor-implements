#!/usr/bin/env python3
"""stop: when a plan exists, nudge verifier before ending the turn."""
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

    # Lightweight always-on nudge when finishing with an active plan.
    # Cursor stop hooks may support followup_message; also emit additional_context.
    msg = (
        "Plan is present (`IMPLEMENTATION_PLAN.md`). Before stopping, consider running "
        "`verifier` for Pass/Fail/Blocked against acceptance criteria, with evidence."
    )
    out = {
        "additional_context": msg,
        "followup_message": (
            "A plan exists. If implementation changed this session, run `verifier` "
            "for Pass/Fail/Blocked against acceptance criteria before considering the work done."
        ),
    }
    sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
