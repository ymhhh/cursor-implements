#!/usr/bin/env python3
import json
import os
import sys


def main() -> int:
    _ = sys.stdin.read()  # event payload not required for this lightweight reminder

    if not os.path.exists("IMPLEMENTATION_PLAN.md"):
        return 0

    msg = (
        "Step checkpoint reminder:\n"
        "- If you're implementing a plan step, capture acceptance evidence (tests/behavior) and rollback notes.\n"
        "- Consider running `test-runner` for the smallest sufficient test set.\n"
        "- Before finishing, use `verifier` to verdict Pass/Fail/Blocked against acceptance criteria.\n"
    )
    sys.stdout.write(json.dumps({"additional_context": msg}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

