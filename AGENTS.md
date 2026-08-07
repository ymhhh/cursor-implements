# AGENTS.md — cursor-implements workflow

Default guidance for agents working in a project that copied this kit’s `.cursor/`.

## Mainline

1. Use **`planner`** to produce `IMPLEMENTATION_PLAN.md` (or copy `templates/IMPLEMENTATION_PLAN.md`).
2. Wait for the user to say **`ACT`** (or “开始实现” / “按计划执行”).
3. Use **`implementer`** to execute plan steps (each step: evidence + rollback).
4. Validate with **`test-runner`**, **`code-reviewer`**, **`security-auditor`**, **`verifier`**.
5. Ship with **`pr-author`** / **`release-manager`** as needed.

Use **`orchestrator`** for copy-paste prompt chains and role selection.

## Role RACI (quick)

| Concern | Own | Consult |
|---------|-----|---------|
| Plan / work order | `planner` | `orchestrator` |
| General code execution | `implementer` | FE/BE specialists |
| Frontend / a11y / UI | `frontend-engineer` | `ux-reviewer`, `implementer` |
| Backend / API reliability | `backend-engineer` | `api-designer`, `implementer` |
| API contract design | `api-designer` | FE/BE |
| Automated tests | `test-runner` | `qa` |
| Manual / regression cases | `qa` | `test-runner`, `verifier` |
| Correctness / maintainability review | `code-reviewer` | `security-auditor` |
| Auth / secrets / vuln patterns | `security-auditor` | `code-reviewer` |
| Acceptance Pass/Fail/Blocked | `verifier` | plan + test evidence |
| Root-cause / minimal fix | `debugger` | `test-runner` |
| Behavior-preserving structure | `refactorer` | `test-runner`, `code-reviewer` |
| PR text | `pr-author` | `release-manager` |
| Rollout / flags / rollback | `release-manager` | `pr-author` |

**Slots:** `implementer` is the default executor. Call `frontend-engineer` / `backend-engineer` when domain constraints (a11y, idempotency, observability) matter. `code-reviewer` covers broad quality; `security-auditor` is security-first; `qa` is human-reproducible checklists.

## Skills

| Trigger | Skill |
|---------|-------|
| “提交代码” / “commit these changes” / `/commit` | `.cursor/skills/git-commit/SKILL.md` |
| “屎山” / tech debt / code smell | `.cursor/skills/shitcode-scan/SKILL.md` |
| “开 PR” / create pull request | `.cursor/skills/create-pr/SKILL.md` |

## Hooks (pipeline gates)

- **Plan Gate**: editing non-doc code without `IMPLEMENTATION_PLAN.md` asks for confirmation.
- **Step Checkpoint / stop nudge**: with a plan present, remind acceptance evidence and `verifier`.
- **Shell Safety**: ask on destructive commands / dependency installs.
- **Go Fmt Pre-Commit** (optional): auto-`gofmt` staged `*.go` before commit (skip via `copy-cursor.sh --skip-go-fmt`).
- **Secrets Pre-Commit**: deny commit if staged `.env` / keys / credential files.
- **Commit / ACT injectors**: inject skill or planner guidance from the user prompt.

## Hard rules

- No business-code changes before `ACT` when a plan is required.
- Prefer minimal diffs; update the plan before diverging from it.
- Do not commit secrets. Do not skip hooks unless the user explicitly asks.
