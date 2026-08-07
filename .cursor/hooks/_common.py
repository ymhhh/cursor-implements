#!/usr/bin/env python3
"""Shared helpers for project Cursor hooks."""
from __future__ import annotations

import os
import re
from typing import Any

PLAN_BASENAME = "IMPLEMENTATION_PLAN.md"

# Docs / kit files that may be edited without a plan.
ALLOWLIST_PATH_RE = re.compile(
    r"^("
    r"\.cursor/|"
    r"docs/|"
    r"templates/|"
    r"examples/|"
    r"AGENTS\.md$|"
    r"VERSION$|"
    r"CHANGELOG(\..+)?$|"
    r"LICENSE(\..+)?$|"
    r"README(\..+)?$|"
    r"IMPLEMENTATION_PLAN\.md$|"
    r".+\.md$"
    r")"
)


def workspace_roots(event: dict[str, Any]) -> list[str]:
    roots = event.get("workspace_roots") or []
    out: list[str] = []
    if isinstance(roots, list):
        for r in roots:
            if isinstance(r, str) and r.strip():
                out.append(os.path.abspath(r))
    return out


def event_cwd(event: dict[str, Any]) -> str:
    cwd = event.get("cwd") or ""
    if isinstance(cwd, str) and cwd.strip():
        return os.path.abspath(cwd)
    roots = workspace_roots(event)
    if roots:
        return roots[0]
    return os.path.abspath(os.getcwd())


def find_plan_path(event: dict[str, Any] | None = None) -> str | None:
    """Locate IMPLEMENTATION_PLAN.md via cwd, parents, or workspace_roots."""
    event = event or {}
    candidates: list[str] = []

    cwd = event_cwd(event)
    candidates.append(cwd)
    # Walk up a few levels for monorepo / nested cwd.
    parent = cwd
    for _ in range(6):
        parent = os.path.dirname(parent)
        if not parent or parent == candidates[-1]:
            break
        candidates.append(parent)

    for root in workspace_roots(event):
        if root not in candidates:
            candidates.append(root)

    seen: set[str] = set()
    for base in candidates:
        if base in seen:
            continue
        seen.add(base)
        path = os.path.join(base, PLAN_BASENAME)
        if os.path.isfile(path):
            return path
    return None


def plan_exists(event: dict[str, Any] | None = None) -> bool:
    return find_plan_path(event) is not None


def normalize_rel_path(path: str, cwd: str) -> str:
    rel = path
    if os.path.isabs(rel):
        try:
            rel = os.path.relpath(path, cwd)
        except Exception:
            rel = path
    return rel.replace("\\", "/")


def extract_paths(payload: dict[str, Any]) -> list[str]:
    """Best-effort path extraction for Write / StrReplace / Delete / ApplyPatch."""
    paths: list[str] = []

    for key in (
        "path",
        "filePath",
        "filepath",
        "file_path",
        "target_file",
        "targetPath",
        "target_path",
    ):
        val = payload.get(key)
        if isinstance(val, str) and val:
            paths.append(val)

    # Nested shapes some clients use.
    for nest_key in ("file", "target", "args"):
        nested = payload.get(nest_key)
        if isinstance(nested, dict):
            for key in ("path", "filePath", "filepath", "file_path", "target_file"):
                val = nested.get(key)
                if isinstance(val, str) and val:
                    paths.append(val)

    patch_text = payload.get("patch")
    if isinstance(patch_text, str) and patch_text:
        for m in re.finditer(
            r"^\*\*\* (?:Add|Update|Delete) File:\s+(.+)$", patch_text, re.M
        ):
            paths.append(m.group(1).strip())

    seen: set[str] = set()
    uniq: list[str] = []
    for p in paths:
        if p not in seen:
            uniq.append(p)
            seen.add(p)
    return uniq


def is_allowlisted_path(rel: str) -> bool:
    return bool(ALLOWLIST_PATH_RE.search(rel))
