#!/usr/bin/env python3
import json
import sys


def main() -> int:
    # Cursor hook protocol: read JSON from stdin, write JSON to stdout.
    _ = sys.stdin.read()  # not used for now; keep for forward-compat

    msg = (
        "Workflow quickstart (see AGENTS.md):\n"
        "- Use `planner` to create IMPLEMENTATION_PLAN.md "
        "(template: templates/IMPLEMENTATION_PLAN.md), then wait for user `ACT`.\n"
        "- After `ACT`, `implementer` executes plan step-by-step.\n"
        "- Validate with `test-runner`, `code-reviewer`, `security-auditor`, `verifier`.\n"
        "- Wrap up with `pr-author` / `create-pr` skill, and `release-manager` when shipping.\n"
    )

    sys.stdout.write(json.dumps({"additional_context": msg}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

