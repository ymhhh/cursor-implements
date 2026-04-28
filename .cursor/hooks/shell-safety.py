#!/usr/bin/env python3
import json
import sys


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0

    cmd = ""
    if isinstance(event, dict):
        cmd = event.get("command") or ""

    # Non-blocking safety nudge for risky or state-changing commands.
    sys.stdout.write(
        json.dumps(
            {
                "permission": "ask",
                "user_message": (
                    "This shell command may be risky or change dependencies/state.\n"
                    f"Command: {cmd}\n\n"
                    "If this is part of the plan, proceed. Otherwise consider updating "
                    "`IMPLEMENTATION_PLAN.md` (risks/rollback/test plan) first."
                ),
                "agent_message": "Shell safety hook: ask confirmation for risky commands.",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

