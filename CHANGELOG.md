# Changelog

## 0.2.0

- Fix Plan Gate / Step Checkpoint matchers for `Write|StrReplace|Delete`.
- Add shared hook helpers (`_common.py`), secrets pre-commit, ACT-without-plan detector, verifier stop nudge.
- Tighten commit-skill injector keywords; widen plan-gate doc allowlist; expand shell-safety coverage.
- Add `AGENTS.md`, `templates/IMPLEMENTATION_PLAN.md`, `create-pr` skill.
- Enhance `copy-cursor.sh` with `--merge` and `--skip-go-fmt`; add hook unit tests and CI smoke.

## 0.1.0

- Initial roles, hooks, skills (`git-commit`, `shitcode-scan`), and `copy-cursor.sh`.
