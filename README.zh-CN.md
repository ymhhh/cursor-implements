# cursor-implements

这是一个用于“vibe coding / agentic coding”工作流的 Cursor 基础仓库，内置一组角色规则（`.cursor/rules/`），把协作过程标准化为 **规划 → 实现 → 验证 → 发布**。

English version: `README.md`.

套件版本见 [`VERSION`](VERSION) / [`CHANGELOG.md`](CHANGELOG.md)。Agent 入口：[`AGENTS.md`](AGENTS.md)。

## 快速开始：复制 `.cursor/` 到新工程

```bash
# 复制到目标工程（目标不存在会自动创建）
scripts/copy-cursor.sh /path/to/target-project

# 强制覆盖目标工程已有的 .cursor/
scripts/copy-cursor.sh /path/to/target-project --force

# 合并进已有 .cursor/（覆盖同源文件）
scripts/copy-cursor.sh /path/to/target-project --merge

# 跳过 Go fmt 提交前钩子（非 Go 项目）
scripts/copy-cursor.sh /path/to/target-project --force --skip-go-fmt

# 仅预览，不做改动
scripts/copy-cursor.sh /path/to/target-project --dry-run
```

同时会复制 `AGENTS.md`、`VERSION`、`CHANGELOG.md` 与 `templates/`（若存在）。

## Cursor 规则（角色）
这些角色规则用于约束 AI 的行为边界与交付质量。

### 核心
- **`workflow-bootstrap`**（`alwaysApply`）：始终指向 `AGENTS.md` 与主线流程。
- **`orchestrator`**：多角色编排 / 可复制提示词库（planner→implement→verify→PR）。
- **`planner`**：把需求拆成可执行的 `IMPLEMENTATION_PLAN.md`（步骤、验收标准、风险、回滚、测试计划）。未收到 `ACT` 前不允许改代码。
- **`implementer`**：在收到 `ACT` 后严格按 `IMPLEMENTATION_PLAN.md` 落地高质量代码（最小变更、测试、客观验收）。
- **`verifier`**：对照计划逐条验收，输出 Pass/Fail/Blocked，并给出证据与缺口。
- **`debugger`**：证据驱动定位根因，给出最小修复与可复现验证步骤。
- **`test-runner`**：选择并运行“最小但充分”的测试集合，汇总结果并将失败映射到改动点。
- **`security-auditor`**：轻量安全审计（鉴权、输入校验、敏感数据、依赖风险）并输出可执行修复清单。
- **`code-reviewer`**：高信号审查（正确性、契约、风险、安全、性能、可维护性、与计划对齐）。

### 交付与发布相关
- **`pr-author`**：生成高质量 PR 文案（标题、摘要、测试计划、风险、回滚、截图/演示）。
- **`release-manager`**：上线/灰度/迁移/开关/监控/回滚方案，保证可安全发布。

### 工程与代码结构相关
- **`refactorer`**：专注“行为不变”的结构重构；先加护栏测试，小步推进、可回滚。

### 前后端常用角色
- **`frontend-engineer`**：前端实现与体验质量（a11y、性能、一致性、可验证的 UI 交付）。
- **`backend-engineer`**：后端实现与可靠性（API 契约、鉴权、幂等、可观测性）。
- **`api-designer`**：接口契约设计（schema、错误语义、版本化/兼容/迁移、示例）。
- **`ux-reviewer`**：可用性与交互审查（反馈、错误态、表单、边界场景、a11y）。
- **`qa`**：手工用例与回归清单（关键路径、风险项、边界条件、可复现步骤）。

角色职责边界见 [`AGENTS.md`](AGENTS.md) 中的 RACI。

## 推荐工作流
1. 先用 **`planner`** 产出 `IMPLEMENTATION_PLAN.md`（模板：[`templates/IMPLEMENTATION_PLAN.md`](templates/IMPLEMENTATION_PLAN.md)）。
2. 说 **`ACT`**，允许 **`implementer`** 开始写代码。
3. 需要时用 **`api-designer`** / **`frontend-engineer`** / **`backend-engineer`** 保持契约与体验一致。
4. 上线前用 **`test-runner`**、**`qa`**、**`code-reviewer`**、**`security-auditor`**、**`verifier`** 做验证闭环。
5. 用 **`release-manager`** 产出发布与回滚方案，并由 **`pr-author`** 完成 PR 文案。

## Cursor Skills（技能）
项目级 skills 位于 `.cursor/skills/`，会随 `scripts/copy-cursor.sh` 一起复制到新工程。

| Skill | 路径 | 何时用 |
|-------|------|--------|
| **`git-commit`** | `.cursor/skills/git-commit/` | Conventional Commits：分析 diff、智能暂存、生成提交信息。触发词：“提交代码 / commit these changes”。也会被 Commit Skill Injector hook 自动注入。 |
| **`create-pr`** | `.cursor/skills/create-pr/` | 用 `gh` 创建 GitHub PR（必要时 push，正文对齐 pr-author）。 |
| **`shitcode-scan`** | `.cursor/skills/shitcode-scan/` | 量化技术债/坏味道（8 维评分 + 最烂文件/函数榜，带 `path:line`）。触发词：“屎山 / 技术债 / code smell”。 |

```bash
# 示例：扫描仓库技术债（在 skill 目录下执行，或写明脚本路径）
python3 .cursor/skills/shitcode-scan/scripts/shitcode_scorer.py /path/to/repo --top 15
```

## Cursor Hooks（流程闸门与提醒）
本仓库在 `.cursor/hooks.json` 提供了项目级 hooks，让流程更像“流水线”。

- **Plan Gate（规划闸门）**：在没有 `IMPLEMENTATION_PLAN.md` 时，对非文档/非 `.cursor/` 的 `Write|StrReplace|Delete` 编辑会弹出确认（引导先用 `planner`）。Markdown / `docs/` / `templates/` 等在白名单内。
- **Step Checkpoint（步骤检查点）**：当计划存在时，在编辑后提醒补齐“验收证据 + 回滚点 + 最小测试集”。
- **Shell Safety（命令安全提醒）**：对高风险/改状态命令（如 `rm -rf`、`git reset --hard`、force push、装依赖）弹出确认，并区分严重度提示。
- **Go Fmt Pre-Commit（Go 提交前格式化，可选）**：在 `git commit` 前检查暂存区 `*.go`；未通过 `gofmt` 的文件会自动 `gofmt -w` 并重新 `git add`，然后放行；若缺少 `gofmt` 或格式化失败则 **deny**。非 Go 项目可用 `--skip-go-fmt` 跳过。
- **Secrets Pre-Commit（密钥拦截）**：暂存区含 `.env` / 私钥 / credentials 类文件时 **deny** 提交。
- **Session Start（会话开始提示）**：会话开始时输出一段快速工作流提示。
- **Commit Skill Injector（提交技能注入）**：当用户提到“提交代码 / commit these changes”等意图时，注入 `git-commit` skill 指引。
- **ACT Plan Detector**：用户说 `ACT` 但没有计划时，注入 `planner` 引导。
- **Verifier Stop Nudge**：存在计划时，在 stop 阶段提醒跑 `verifier`。

说明：
- 这些 hooks **尽量轻量、默认不强制阻断**（以 ask-to-proceed 为主）；Go fmt / secrets 等质量闸门可能 **deny**。
- 脚本位于 `.cursor/hooks/*.py`。
- Go fmt hook 依赖 `PATH` 上的 `gofmt`（Go 工具链）；非 Go 项目请用 `--skip-go-fmt`。

## 角色如何串联（Role Orchestration）
把 `IMPLEMENTATION_PLAN.md` 当作唯一“工单主线”：大多数角色要么**产出它**、要么**按它实现**、要么**对照它验证**。可直接使用 **`orchestrator`** 规则中的提示词模板。

### 默认主线（最常用）
- **`planner`** → 产出 `IMPLEMENTATION_PLAN.md`（步骤/验收/风险/回滚/测试计划）
- 你说 **`ACT`**
- **`implementer`** → 按 Step 逐个实现（每步可验收、可回滚）
- **`test-runner`** → 跑最小充分测试集，并把失败映射到改动点
- **`code-reviewer`** → 正确性/契约/风险审查
- **`security-auditor`** → 鉴权/输入/敏感数据/依赖风险检查
- **`verifier`** → 对照验收标准给 Pass/Fail/Blocked（附证据）
- **`pr-author`** → 输出 PR 标题与正文（摘要、测试计划、风险、回滚、截图/演示）
- **`release-manager`** → 输出灰度/迁移/开关/监控/回滚说明（需要上线时）

### 前后端“插槽”
- **接口敏感改动**：`api-designer` →（必要时更新计划）→ `backend-engineer` / `frontend-engineer`
- **体验敏感改动**：`ux-reviewer` 可在实现前做预检、实现后做复核
- **更多手工覆盖**：`qa` 把验收标准与风险项转成回归清单（和 `test-runner` 配合）

### 出问题时（故障支线）
`debugger`（复现→证据→根因→最小修复→验证）→ 回到 `test-runner` → `verifier`。

### 重构支线
`refactorer`（先护栏→小步重构→持续验证）→ `test-runner` / `code-reviewer` / `verifier`。

### 可直接复制的提示词
- “用 `planner` 产出 `IMPLEMENTATION_PLAN.md`，完成后等我说 `ACT`。”
- “ACT：按计划从 Step 1 开始实现；每步完成后给出验收证据与回滚点。”
- “跑 `test-runner`，把失败映射到具体改动并给最小修复建议。”
- “用 `verifier` 对照验收标准输出 Pass/Fail/Blocked，并附证据。”
- “用 `pr-author` 生成 PR 标题和正文；如要上线，再用 `release-manager` 输出 rollout/rollback。”
- “提交代码 / commit these changes” → 走 `git-commit` skill。
- “帮我开一个 PR” → 走 `create-pr` skill。
- “扫一下这个仓库的屎山 / 哪些文件最该重构” → 走 `shitcode-scan` skill。

## 测试 / CI

```bash
python3 -m unittest discover -s tests -v
bash scripts/copy-cursor.sh /tmp/demo --dry-run
```

GitHub Actions：对 `.cursor/hooks/` 跑 pylint，并对 hooks 测试 + 复制脚本做冒烟。
