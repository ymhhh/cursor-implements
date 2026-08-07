#!/usr/bin/env python3
"""beforeShellExecution: ask before risky / state-changing commands."""
from __future__ import annotations

import json
import re
import sys
from typing import Any

# Destructive / hard-to-undo (matcher already filters; keep script-side severity).
HIGH_RISK_RE = re.compile(
    r"("
    r"rm\s+-rf|"
    r"git\s+push\s+--force|"
    r"git\s+reset\s+--hard|"
    r"git\s+clean\s+-fd"
    r")",
    re.IGNORECASE,
)

DEP_INSTALL_RE = re.compile(
    r"("
    r"npm\s+install|"
    r"pnpm\s+add|"
    r"yarn\s+add|"
    r"bun\s+add|"
    r"pip\s+install|"
    r"poetry\s+add|"
    r"cargo\s+add|"
    r"go\s+get"
    r")",
    re.IGNORECASE,
)


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0

    cmd = ""
    if isinstance(event, dict):
        cmd = event.get("command") or ""
        if not isinstance(cmd, str):
            cmd = ""

    if HIGH_RISK_RE.search(cmd):
        severity = "high-risk"
        hint = (
            "This looks destructive or hard to undo. Double-check the target paths "
            "and recovery plan before proceeding."
        )
    elif DEP_INSTALL_RE.search(cmd):
        severity = "dependency-change"
        hint = (
            "This may change dependencies/lockfiles. Prefer updating "
            "`IMPLEMENTATION_PLAN.md` (risks/rollback/test plan) if not already covered."
        )
    else:
        severity = "state-change"
        hint = (
            "If this is part of the plan, proceed. Otherwise consider updating "
            "`IMPLEMENTATION_PLAN.md` first."
        )

    sys.stdout.write(
        json.dumps(
            {
                "permission": "ask",
                "user_message": (
                    f"Shell safety ({severity}): confirmation requested.\n"
                    f"Command: {cmd}\n\n"
                    f"{hint}"
                ),
                "agent_message": f"Shell safety hook ({severity}): ask confirmation.",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
