# cursor-implements

Base Cursor “implements” repo for agentic coding workflows.

中文文档见 `README.zh-CN.md`.

## Quickstart: copy `.cursor/` into a new project

```bash
# copy into target project (creates target dir if missing)
scripts/copy-cursor.sh /path/to/target-project

# overwrite target .cursor/
scripts/copy-cursor.sh /path/to/target-project --force

# preview only
scripts/copy-cursor.sh /path/to/target-project --dry-run
```

## Cursor Rules (Roles)
This repo ships a small set of role rules under `.cursor/rules/` to standardize how the agent works from **plan → implement → verify**.

- **`planner`**: turn requirements into an executable `IMPLEMENTATION_PLAN.md` (steps, acceptance criteria, risks, rollback, test plan). No code changes before `ACT`.
- **`implementer`**: convert `IMPLEMENTATION_PLAN.md` into high-quality code after `ACT`, with minimal changes, tests, and objective acceptance checks.
- **`verifier`**: validate implementation against plan and evidence; outputs Pass/Fail/Blocked with gaps and next actions.
- **`debugger`**: evidence-driven root-cause analysis and minimal fix strategy with reproducible verification.
- **`test-runner`**: run the smallest sufficient test set, summarize results, and map failures back to changes.
- **`security-auditor`**: lightweight security audit (auth, input validation, secrets, dependency risk) with actionable fixes.
- **`code-reviewer`**: high-signal review focused on correctness, contracts, security, performance, maintainability, and plan alignment.
- **`pr-author`**: produce high-quality PR title/body (summary, test plan, risks, rollback, screenshots/demos).
- **`refactorer`**: behavior-preserving refactors with guardrail tests, small steps, and rollback points.
- **`release-manager`**: rollout/migration/flags/monitoring/rollback guidance to ship safely.
- **`frontend-engineer`**: frontend delivery focusing on a11y, performance, consistency, and verifiable UI acceptance.
- **`backend-engineer`**: backend delivery focusing on API contracts, auth, idempotency, reliability, and observability.
- **`api-designer`**: stable, evolvable API specs with examples, compatibility and migration strategy.
- **`ux-reviewer`**: usability and interaction review with actionable improvements and validation steps.
- **`qa`**: manual test cases + regression checklist covering risks, edges, and reproducible expectations.

## Suggested Workflow
1. Use **`planner`** to produce `IMPLEMENTATION_PLAN.md`.
2. Say **`ACT`** to allow **`implementer`** to start coding.
3. As needed, use **`api-designer`** / **`frontend-engineer`** / **`backend-engineer`** during implementation to keep contracts and UX consistent.
4. Use **`test-runner`**, **`qa`**, **`code-reviewer`**, **`security-auditor`**, and **`verifier`** to validate before shipping.
5. Use **`release-manager`** for rollout/migrations/flags/monitoring and **`pr-author`** to finalize PR content.

## Cursor Skills
Project skills live under `.cursor/skills/` and travel with `scripts/copy-cursor.sh`.

| Skill | Path | When to use |
|-------|------|-------------|
| **`git-commit`** | `.cursor/skills/git-commit/` | Conventional commits: analyze diff, stage intelligently, write the message. Triggered by “commit” / “提交代码” (also via Commit Skill Injector hook). |
| **`shitcode-scan`** | `.cursor/skills/shitcode-scan/` | Quantify tech debt / code smells (8 dimensions + worst files/functions with `path:line`). Triggered by “屎山” / “tech debt” / “code smell” / “哪些文件最该重构”. |

```bash
# Example: scan a repo for tech debt (run from the skill directory, or pass the script path)
python3 .cursor/skills/shitcode-scan/scripts/shitcode_scorer.py /path/to/repo --top 15
```

## Cursor Hooks (Workflow gates & reminders)
This repo includes project-level hooks in `.cursor/hooks.json` to make the workflow more “pipeline-like”.

- **Plan Gate** (`preToolUse` on edits): if there is no `IMPLEMENTATION_PLAN.md`, edits to non-doc/non-cursor files will ask for confirmation (nudges planner-first).
- **Step Checkpoint** (`postToolUse` after edits): when a plan exists, reminds to capture acceptance evidence + rollback notes + run minimal tests.
- **Shell Safety** (`beforeShellExecution` on risky commands): asks confirmation for destructive/state-changing commands (e.g. dependency installs, force push).
- **Session Start** (`sessionStart`): prints a short workflow quickstart.
- **Commit Skill Injector** (`beforeSubmitPrompt`): when the user says “commit code” / “提交代码”, injects a note to follow `.cursor/skills/git-commit/SKILL.md`.

Notes:
- Hooks are designed to be **lightweight and mostly non-blocking** (ask-to-proceed).
- Hook scripts live in `.cursor/hooks/*.py`.

## Role Orchestration (How to chain roles)
Treat `IMPLEMENTATION_PLAN.md` as the single “work order”. Most roles either **produce it**, **execute it**, or **verify against it**.

### Default mainline (most common)
- **`planner`** → produce `IMPLEMENTATION_PLAN.md` (steps/acceptance/risks/rollback/test plan)
- You say **`ACT`**
- **`implementer`** → implement step-by-step (each step is verifiable + rollbackable)
- **`test-runner`** → run minimal sufficient tests; map failures back to changes
- **`code-reviewer`** → correctness/contracts/risk review
- **`security-auditor`** → auth/input/secrets/dependency risk checks
- **`verifier`** → acceptance verdict: Pass / Fail / Blocked (with evidence)
- **`pr-author`** → PR title/body (summary, test plan, risks, rollback, screenshots/demos)
- **`release-manager`** → rollout/migration/flags/monitoring/rollback notes (when shipping)

### Frontend / backend “slots”
- **API-sensitive changes**: `api-designer` → (update plan if needed) → `backend-engineer` / `frontend-engineer`
- **UX-sensitive changes**: `ux-reviewer` can run before implementation (pre-check) and after (post-check)
- **More manual coverage**: `qa` turns acceptance + risks into a regression checklist (pairs well with `test-runner`)

### When things break (debug branch)
`debugger` (repro → evidence → root cause → minimal fix → verification) → back to `test-runner` → `verifier`.

### Refactor branch
`refactorer` (guardrails first → small refactor steps → continuous verification) → `test-runner` / `code-reviewer` / `verifier`.

### Copy-paste prompts
- “Use `planner` to produce `IMPLEMENTATION_PLAN.md`, then wait for me to say `ACT`.”
- “ACT: follow the plan from Step 1; after each step, provide acceptance evidence and rollback notes.”
- “Run `test-runner`, map failures to specific changes, and propose the smallest fix.”
- “Use `verifier` to verdict Pass/Fail/Blocked against acceptance criteria, with evidence.”
- “Use `pr-author` to draft the PR title/body; if shipping, use `release-manager` for rollout/rollback.”
- “提交代码 / commit these changes” → follow `git-commit` skill.
- “扫一下这个仓库的屎山 / 哪些文件最该重构” → follow `shitcode-scan` skill.
