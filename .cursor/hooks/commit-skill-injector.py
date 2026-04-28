#!/usr/bin/env python3
import json
import re
import sys
from typing import Any


KEYWORD_RE = re.compile(
    r"(提交代码|提交\s*commit|commit\s*code|git\s*commit|commit\b)", re.IGNORECASE
)


def _extract_prompt(event: dict[str, Any]) -> str:
    """
    Cursor hook payloads may vary by version; do best-effort extraction.
    """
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

    prompt = _extract_prompt(event)
    if not prompt or not KEYWORD_RE.search(prompt):
        return 0

    injected = (
        "NOTE (hook): The user is asking to commit code. Follow the repository skill "
        "`./.cursor/skills/git-commit/SKILL.md` strictly (git safety protocol, required git commands, "
        "heredoc commit message, no destructive operations unless explicitly requested).\n\n"
        + prompt
    )

    # Best-effort: use updated_input if supported by this event.
    sys.stdout.write(
        json.dumps(
            {
                "updated_input": injected,
                "agent_message": "Commit keyword detected; injecting git-commit skill guidance.",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

