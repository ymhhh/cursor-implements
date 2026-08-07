---
name: create-pr
description: >-
  Create a GitHub pull request with gh: push branch if needed, draft title/body
  from IMPLEMENTATION_PLAN.md and recent commits (pr-author style), and open the
  PR. Use when the user asks to open/create a PR, “开 PR”, or finalize shipping.
---

# Create Pull Request (`gh`)

## Overview

Turn current branch work into a PR using `gh pr create`, with summary/test plan/risks/rollback aligned to `pr-author` and `IMPLEMENTATION_PLAN.md`.

## Preconditions

- `gh` authenticated for the repo remote
- Branch is not bare `main`/`master` unless the user explicitly wants that
- Do **not** update git config; do **not** force-push to main/master

## Workflow

1. Gather state in parallel:
   - `git status`
   - `git diff` and `git diff --staged`
   - `git log --oneline` (and vs base: `git log origin/main...HEAD` or default branch)
   - `git rev-parse --abbrev-ref HEAD` / upstream tracking
2. If there are uncommitted changes the user intended to include: stop and ask to commit first (or run `git-commit` skill).
3. Analyze **all** commits that will be in the PR (not only the latest).
4. Draft title + body (pr-author structure):
   - Summary (1–3 bullets)
   - Test plan (checklist)
   - Risks / Rollback
   - Link acceptance criteria from `IMPLEMENTATION_PLAN.md` when present
5. Push if needed: `git push -u origin HEAD` (request network/`all` permissions as required).
6. Create PR:

```bash
gh pr create --title "the pr title" --body "$(cat <<'EOF'
## Summary
- …

## Test plan
- [ ] …

## Risks / Rollback
- …

EOF
)"
```

7. Return the PR URL.

## Notes

- Prefer the repo’s default base branch (`gh repo view --json defaultBranchRef`).
- If `pr-author` was already used in-session, reuse that draft rather than rewriting from scratch.
- Do not open a PR with empty commits / no diff vs base.
