#!/usr/bin/env python3
"""beforeSubmitPrompt: inject git-commit skill guidance for commit intents."""
from __future__ import annotations

import json
import re
import sys
from typing import Any

# Intentional commit requests only (avoid "I commit to…", "commitment").
KEYWORD_RE = re.compile(
    r"("
    r"提交代码|"
    r"提交\s*commit|"
    r"commit\s*(these\s+)?(changes|code)|"
    r"create\s+a\s+(git\s+)?commit|"
    r"git\s+commit|"
    r"/commit\b|"
    r"帮我提交|"
    r"请提交"
    r")",
    re.IGNORECASE,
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
    if not prompt or not KEYWORD_RE.search(prompt):
        return 0

    msg = (
        "NOTE (hook): The user is asking to commit code. Follow the repository skill "
        "`./.cursor/skills/git-commit/SKILL.md` strictly (git safety protocol, required "
        "git commands, heredoc commit message, no destructive operations unless "
        "explicitly requested)."
    )
    sys.stdout.write(
        json.dumps(
            {
                "additional_context": msg,
                "agent_message": "Commit keyword detected; injecting git-commit skill guidance.",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
