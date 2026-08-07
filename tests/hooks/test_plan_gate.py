#!/usr/bin/env python3
"""Minimal stdin→stdout fixtures for plan-gate / commit injector / common helpers."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOKS = REPO_ROOT / ".cursor" / "hooks"


def run_hook(script: str, payload: dict, cwd: Path | None = None) -> tuple[int, dict | None, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(HOOKS) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, str(HOOKS / script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(cwd or REPO_ROOT),
        env=env,
        check=False,
    )
    out = proc.stdout.strip()
    parsed = json.loads(out) if out else None
    return proc.returncode, parsed, proc.stderr


class PlanGateTests(unittest.TestCase):
    def test_ask_when_no_plan_and_code_edit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code, data, _ = run_hook(
                "plan-gate.py",
                {
                    "cwd": str(root),
                    "workspace_roots": [str(root)],
                    "input": {"path": "src/main.go"},
                },
                cwd=root,
            )
            self.assertEqual(code, 0)
            assert data is not None
            self.assertEqual(data.get("permission"), "ask")

    def test_allow_markdown_without_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code, data, _ = run_hook(
                "plan-gate.py",
                {
                    "cwd": str(root),
                    "workspace_roots": [str(root)],
                    "input": {"path": "docs/notes.md"},
                },
                cwd=root,
            )
            self.assertEqual(code, 0)
            assert data is not None
            self.assertEqual(data.get("permission"), "allow")

    def test_allow_when_plan_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "IMPLEMENTATION_PLAN.md").write_text("# plan\n", encoding="utf-8")
            code, data, _ = run_hook(
                "plan-gate.py",
                {
                    "cwd": str(root),
                    "workspace_roots": [str(root)],
                    "input": {"path": "src/main.go"},
                },
                cwd=root,
            )
            self.assertEqual(code, 0)
            assert data is not None
            self.assertEqual(data.get("permission"), "allow")

    def test_extract_strreplace_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code, data, _ = run_hook(
                "plan-gate.py",
                {
                    "cwd": str(root),
                    "workspace_roots": [str(root)],
                    "input": {
                        "file_path": "pkg/util.go",
                        "old_string": "a",
                        "new_string": "b",
                    },
                },
                cwd=root,
            )
            self.assertEqual(code, 0)
            assert data is not None
            self.assertEqual(data.get("permission"), "ask")


class CommitInjectorTests(unittest.TestCase):
    def test_inject_on_commit_these_changes(self) -> None:
        code, data, _ = run_hook(
            "commit-skill-injector.py",
            {"prompt": "Please commit these changes"},
        )
        self.assertEqual(code, 0)
        assert data is not None
        self.assertIn("git-commit", data.get("additional_context", ""))

    def test_ignore_commitment_false_positive(self) -> None:
        code, data, _ = run_hook(
            "commit-skill-injector.py",
            {"prompt": "I commit to improving the docs tomorrow"},
        )
        self.assertEqual(code, 0)
        self.assertIsNone(data)

    def test_chinese_submit(self) -> None:
        code, data, _ = run_hook(
            "commit-skill-injector.py",
            {"prompt": "帮我提交代码"},
        )
        self.assertEqual(code, 0)
        assert data is not None
        self.assertIn("additional_context", data)


class ActDetectorTests(unittest.TestCase):
    def test_act_without_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code, data, _ = run_hook(
                "act-plan-detector.py",
                {
                    "cwd": str(root),
                    "workspace_roots": [str(root)],
                    "prompt": "ACT: start from step 1",
                },
                cwd=root,
            )
            self.assertEqual(code, 0)
            assert data is not None
            self.assertIn("planner", data.get("additional_context", ""))

    def test_act_with_plan_silent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "IMPLEMENTATION_PLAN.md").write_text("# plan\n", encoding="utf-8")
            code, data, _ = run_hook(
                "act-plan-detector.py",
                {
                    "cwd": str(root),
                    "workspace_roots": [str(root)],
                    "prompt": "ACT",
                },
                cwd=root,
            )
            self.assertEqual(code, 0)
            self.assertIsNone(data)


if __name__ == "__main__":
    unittest.main()
