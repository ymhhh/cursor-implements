#!/usr/bin/env python3
"""beforeShellExecution: require gofmt on staged Go files before git commit.

If staged *.go files are not gofmt-clean:
  1) run `gofmt -w` on them
  2) re-stage with `git add`
  3) allow the commit to proceed

If gofmt is missing / formatting fails: deny the commit.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from typing import Any


COMMIT_RE = re.compile(r"\bgit\s+commit\b", re.IGNORECASE)


def _cwd(event: dict[str, Any]) -> str:
    cwd = event.get("cwd") or ""
    if isinstance(cwd, str) and cwd.strip():
        return cwd
    roots = event.get("workspace_roots") or []
    if isinstance(roots, list) and roots and isinstance(roots[0], str) and roots[0]:
        return roots[0]
    return os.getcwd()


def _run(argv: list[str], cwd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def _staged_go_files(cwd: str) -> list[str]:
    proc = _run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        cwd,
    )
    if proc.returncode != 0:
        return []
    files: list[str] = []
    for line in proc.stdout.splitlines():
        path = line.strip()
        if not path or not path.endswith(".go"):
            continue
        # Skip deleted / missing paths defensively.
        abs_path = path if os.path.isabs(path) else os.path.join(cwd, path)
        if os.path.isfile(abs_path):
            files.append(path)
    return files


def _gofmt_dirty(files: list[str], cwd: str) -> list[str] | None:
    """Return files that need formatting, or None if gofmt failed to run."""
    if not files:
        return []
    proc = _run(["gofmt", "-l", *files], cwd)
    if proc.returncode != 0:
        return None
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def _deny(user_message: str, agent_message: str) -> int:
    sys.stdout.write(
        json.dumps(
            {
                "permission": "deny",
                "user_message": user_message,
                "agent_message": agent_message,
            }
        )
    )
    return 0


def _allow(agent_message: str = "") -> int:
    payload: dict[str, str] = {"permission": "allow"}
    if agent_message:
        payload["agent_message"] = agent_message
    sys.stdout.write(json.dumps(payload))
    return 0


def main() -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0

    cmd = ""
    if isinstance(event, dict):
        cmd = event.get("command") or ""
    if not isinstance(cmd, str) or not COMMIT_RE.search(cmd):
        return _allow()

    cwd = _cwd(event if isinstance(event, dict) else {})
    go_files = _staged_go_files(cwd)
    if not go_files:
        return _allow()

    if not shutil.which("gofmt"):
        return _deny(
            "Blocked git commit: staged Go files present but `gofmt` is not on PATH.",
            "Go fmt pre-commit hook: install Go toolchain (`gofmt`) then retry the commit. "
            f"Staged Go files: {', '.join(go_files)}",
        )

    dirty = _gofmt_dirty(go_files, cwd)
    if dirty is None:
        return _deny(
            "Blocked git commit: `gofmt -l` failed on staged Go files.",
            "Go fmt pre-commit hook: fix gofmt errors, then retry the commit.",
        )
    if not dirty:
        return _allow()

    fmt = _run(["gofmt", "-w", *dirty], cwd)
    if fmt.returncode != 0:
        detail = (fmt.stderr or fmt.stdout or "").strip()
        return _deny(
            "Blocked git commit: `gofmt -w` failed.",
            "Go fmt pre-commit hook: gofmt failed.\n"
            + (detail or "unknown error")
            + f"\nFiles: {', '.join(dirty)}",
        )

    add = _run(["git", "add", "--", *dirty], cwd)
    if add.returncode != 0:
        detail = (add.stderr or add.stdout or "").strip()
        return _deny(
            "Blocked git commit: formatted Go files but failed to re-stage them.",
            "Go fmt pre-commit hook: ran gofmt -w but `git add` failed.\n"
            + (detail or "unknown error")
            + f"\nPlease `git add` these files and retry commit: {', '.join(dirty)}",
        )

    return _allow(
        "Go fmt pre-commit hook: ran `gofmt -w` and re-staged: "
        + ", ".join(dirty)
        + ". Proceeding with commit."
    )


if __name__ == "__main__":
    raise SystemExit(main())
