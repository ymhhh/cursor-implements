#!/usr/bin/env python3
import json
import os
import re
import sys
from typing import Any


ALLOWLIST_PATH_RE = re.compile(
    r"^("
    r"\.cursor/|"
    r"README(\..+)?$|"
    r"IMPLEMENTATION_PLAN\.md$|"
    r"README\.zh-CN\.md$"
    r")"
)


def _extract_paths(payload: dict[str, Any]) -> list[str]:
    # Best-effort: Cursor may pass tool input in different shapes.
    paths: list[str] = []

    # Common keys we might see.
    for key in ("path", "filePath", "filepath", "target_file", "targetPath"):
        val = payload.get(key)
        if isinstance(val, str) and val:
            paths.append(val)

    # ApplyPatch: patch text might include "Update File: <abs path>" lines.
    patch_text = payload.get("patch")
    if isinstance(patch_text, str) and patch_text:
        for m in re.finditer(r"^\*\*\* (?:Add|Update) File:\s+(.+)$", patch_text, re.M):
            paths.append(m.group(1).strip())

    # De-dup while keeping order.
    seen = set()
    uniq: list[str] = []
    for p in paths:
        if p not in seen:
            uniq.append(p)
            seen.add(p)
    return uniq


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        # Fail open: do not block tool use if hook can't parse input.
        return 0

    tool_input = event.get("input") if isinstance(event.get("input"), dict) else {}
    paths = _extract_paths(tool_input)

    # If no plan exists yet, and this edit touches non-allowlisted paths,
    # we request confirmation (ask), nudging to use planner first.
    plan_exists = os.path.exists("IMPLEMENTATION_PLAN.md")

    touches_non_allowlisted = False
    for p in paths:
        rel = p
        if os.path.isabs(rel):
            # Convert absolute paths under repo to repo-relative if possible.
            cwd = os.path.abspath(os.getcwd())
            try:
                rel = os.path.relpath(p, cwd)
            except Exception:
                rel = p
        rel = rel.replace("\\", "/")
        if not ALLOWLIST_PATH_RE.search(rel):
            touches_non_allowlisted = True
            break

    if (not plan_exists) and touches_non_allowlisted:
        sys.stdout.write(
            json.dumps(
                {
                    "permission": "ask",
                    "user_message": (
                        "No `IMPLEMENTATION_PLAN.md` detected. Recommended flow is "
                        "`planner` → (you say) `ACT` → `implementer`. "
                        "Proceed with code changes anyway?"
                    ),
                    "agent_message": "Plan gate hook: suggest creating IMPLEMENTATION_PLAN.md before editing code.",
                }
            )
        )
        return 0

    sys.stdout.write(json.dumps({"permission": "allow"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

