#!/usr/bin/env python3
"""beforeShellExecution: deny git commit if staged files look like secrets."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any

COMMIT_RE = re.compile(r"\bgit\s+commit\b", re.IGNORECASE)

SECRET_NAME_RE = re.compile(
    r"("
    r"(^|/)\.env($|\.)|"
    r"(^|/)credentials\.json$|"
    r"(^|/)secrets\.json$|"
    r"\.pem$|"
    r"\.key$|"
    r"id_rsa$|"
    r"id_ed25519$|"
    r"\.p12$|"
    r"\.pfx$"
    r")",
    re.IGNORECASE,
)


def _cwd(event: dict[str, Any]) -> str:
    cwd = event.get("cwd") or ""
    if isinstance(cwd, str) and cwd.strip():
        return cwd
    roots = event.get("workspace_roots") or []
    if isinstance(roots, list) and roots and isinstance(roots[0], str) and roots[0]:
        return roots[0]
    return os.getcwd()


def _staged_files(cwd: str) -> list[str]:
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0

    if not isinstance(event, dict):
        return 0

    cmd = event.get("command") or ""
    if not isinstance(cmd, str) or not COMMIT_RE.search(cmd):
        sys.stdout.write(json.dumps({"permission": "allow"}))
        return 0

    cwd = _cwd(event)
    hits = [f for f in _staged_files(cwd) if SECRET_NAME_RE.search(f)]
    if hits:
        listed = "\n".join(f"- {h}" for h in hits[:20])
        sys.stdout.write(
            json.dumps(
                {
                    "permission": "deny",
                    "user_message": (
                        "Commit blocked: staged files look like secrets/credentials.\n"
                        f"{listed}\n\n"
                        "Unstage them or move secrets out of the commit."
                    ),
                    "agent_message": "Secrets pre-commit hook: deny commit with secret-like files.",
                }
            )
        )
        return 0

    sys.stdout.write(json.dumps({"permission": "allow"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
