---
name: shitcode-scan
description: 多语言"屎山代码"扫描器 —— 对任意代码仓库跑出量化的技术债/坏味道评分,并给出可定位到 文件 + 函数(带行号) 的"最烂代码排行榜"。零依赖(仅 Python 标准库),支持 python2/python3、go、java、rust、c/c++、js/ts、sql。Use when the user 想找出项目里的屎山/烂代码/技术债/坏味道、评估代码健康度、定位最复杂/最长/嵌套最深的函数、做重构选型或代码审计。触发词:"屎山"、"烂代码"、"技术债"、"代码坏味道"、"code smell"、"扫一下这个仓库有多烂"、"哪些文件/函数最该重构"、"代码健康度"、"spaghetti code"、"tech debt scan"。
---

# Shitcode Scan · 多语言屎山代码扫描

对一个代码仓库量化"有多屎",输出 8 维度加权总分(0–100,越高越屎)+ 字母等级,
并给出 **最烂文件 Top-N** 与 **最烂函数 Top-N(带 `path:line`)**,让"重构从哪下手"有据可依。

## Agent 工作流（必读）

1. **先读本文件**,再用本 skill 目录下的脚本扫描(勿用 `~/.claude/...` 或其他副本)。
2. **默认目标**:用户未指定路径时,扫当前 workspace root。
3. **执行**(在本 skill 目录下,或对脚本用绝对/相对路径均可):

```bash
python3 scripts/shitcode_scorer.py <repo_path> --top 15
```

4. **汇报结构**(简洁,可直接给用户):
   - 屎山指数 + 等级 + 语言分布
   - 得分最高的 2–3 个短板维度(带关键 evidence)
   - 最烂文件 Top(含坏味道标签)
   - 最烂函数 Top(`name @ path:line`,便于跳转)
   - 一句重构建议(从 Top 函数/文件入手,勿空谈)

需要结构化结果时加 `--json /tmp/shitcode-scan.json`。

## 用法

引擎脚本(相对本 skill 根目录):

```
scripts/shitcode_scorer.py
```

```bash
python3 scripts/shitcode_scorer.py <repo_path> [选项]
```

| 选项 | 说明 | 默认 |
|------|------|------|
| `<repo_path>` | 待评估仓库路径(必填) | — |
| `--top N` | 排行榜条数(文件榜/函数榜各 N 条) | 20 |
| `--lang a,b` | 限定语言:`py3,go,java,rust,cpp,js,sql`(逗号分隔)。`py`/`py2`/`py3` 均扫 `.py`,py2-isms 由 LEG 维度检测 | 全部 |
| `--json out.json` | 结果写入 JSON(含 `worst_files`/`worst_functions`/8维`dimensions`/`summary`) | — |
| `--warehouse auto\|on\|off` | 数仓专属启发式。`auto` 仅当命中数仓指纹(分层目录/Modify By 头/ETL工具函数)才启用 | auto |
| `--no-inspect-zips` | 不开箱 zip(快扫或无文件权限时);此时 zip 一律不计入死重以免误伤源码 | 开箱 |

**典型调用**:
```bash
# 最常用:跑分 + 看排行榜
python3 scripts/shitcode_scorer.py /path/to/repo --top 15

# 出结构化结果给后续处理/写报告
python3 scripts/shitcode_scorer.py /path/to/repo --json /tmp/scan.json

# 只看 go 代码
python3 scripts/shitcode_scorer.py /path/to/repo --lang go --top 20
```

## 8 个维度(权重)

| 维度 | 名称 | 看什么 | 权重 |
|------|------|--------|------|
| **DUP** | 重复度 | 完全重复文件、副本簇、变体命名(`_copy`/`_bak`/日期戳) | 0.18 |
| **DEAD** | 死重/僵尸 | 制品包/二进制占比(zip **开箱按内容**分类,源码包绝不当死重) | 0.10 |
| **SIZE** | 体量 | 单文件行数分布、超大(>1000)/巨型(>3000)文件占比 | 0.10 |
| **CPX** | 复杂度 | **逐函数**算圈复杂度、最大嵌套、超长函数占比(屎山核心) | 0.22 |
| **GOV** | 工程治理 | 依赖清单/README/CI/linter/**真实测试**缺失(按语言判定) | 0.17 |
| **ORG** | 组织结构 | 逗号目录、tmp/sandbox 散落、嵌套 `.git`;人名目录仅数仓模式计入 | 0.10 |
| **DOC** | 可维护性 | 注释率异常 | 0.05 |
| **LEG** | 语言遗留/EOL | python2-isms、各语言废弃 API(见下) | 0.08 |

等级:`A 健康(<15) · B 轻度(<30) · C 中度(<45) · D 重度(<60) · E 严重(≥60)`。

## 排行榜怎么读

- **最烂文件榜**:每行给 `得分 / 行数 / 最坏圈复杂度 / 最大嵌套 / 路径 [坏味道标签]`。
  标签如 `巨型文件`/`高复杂度`/`深嵌套`/`超长函数`/`py2遗留`/`遗留API`/`变体命名`。
- **最烂函数榜**:每行给 `得分 / 圈复杂度 / 嵌套 / LOC / 函数名 @ path:line`。
  直接跳到 `path:line` 即是该函数起始行,重构从这里下手。

## 多语言支持

| 语言 | 扩展名 | 注释解析 | 函数级排行 | 遗留/EOL 检测 |
|------|--------|----------|:---:|------|
| python3 | py, pyw | `#` + `"""docstring"""` | ✓(按缩进) | — |
| python2 | py(自动识别) | 同上 | ✓ | `print`语句/`except x,e:`/`iteritems`/`xrange`/`urllib2`… |
| go | go | `//` `/* */` | ✓(按花括号) | `io/ioutil`、`x/net/context` |
| java | java | `//` `/* */` `/** */` | ✓ | `Vector/Hashtable/Stack`、`Thread.stop`、`StringBuffer` |
| rust | rs | `//` `/* */` `///` | ✓ | `try!`、`mem::uninitialized`、`#![feature]` |
| c/c++ | c, cc, cpp, cxx, h, hpp… | `//` `/* */` | ✓ | `gets/strcpy/strcat/sprintf/scanf` |
| js/ts | js, jsx, ts, tsx, mjs, cjs | `//` `/* */` | ✓(function/箭头) | `var`、`==`/`!=`、`new Array()` |
| sql | sql, hql, ddl, dml | `--` `#` `/* */` | —(无函数级) | — |

**要点**:注释/字符串走状态机精确区分 —— 块注释、docstring、以及字符串里的 `//`/`#`/`--` **不会**被误判为注释或代码。圈复杂度 = 1 + 决策点(`if/for/while/case/&&/||/?:` 等按语言)。python2/python3 共用 `.py`;无独立 `--lang py2` 过滤,py2-isms 计入 LEG 与文件标签 `[py2遗留]`。

## 关键设计(继承并强化原方法论)

- **zip 绝不凭扩展名判死重**:每个 zip 只读清单(`namelist`,不解压)分类为 源码包/制品包/待确认;
  只有制品包计入 DEAD,源码包计入 GOV(不透明源码,但**永不建议删除**),待确认保守保留。
- **文件名含 `test` ≠ 真测试**:必须命中语言对应的测试信号(pytest/`@Test`/`func TestXxx`/`TEST(`/`#[test]`…)才算有测试。
- **数仓启发式自动隔离**:`Modify By` 空头、人名目录、硬编码日期、ETL 工具函数复制 —— 这些数仓专属扣分项
  默认 `auto`,仅当命中数仓指纹(分层目录 SDM_/IDM_/DWD_… ≥3 个,或多信号)才启用,通用多语言仓不受污染。

## 局限

- 纯启发式(零依赖):圈复杂度是**近似值**(不建 AST),给的是"坏味道指示强度",不是缺陷证明。
- 生成代码(`.pb.go`、Cython `.cpp`、protobuf)可能因体量/复杂度进榜 —— 属真实存在的债,但重构优先级应人工判断。
- 函数边界靠正则+括号/缩进配平,极端宏/模板/单行压缩代码可能有偏差。
- 单文件超过 4MB 跳过内容分析(仅计文件数);二进制/编码异常文件自动跳过。
- 结论用于**排序与定位**,最终重构决策仍需人工审阅(见任一维度的 `evidence` 明细)。

## 常见工作流

```
用户:"扫一下这个仓库有多屎,哪些文件最该重构"
→ python3 scripts/shitcode_scorer.py <workspace_root> --top 15
→ 按「Agent 工作流」汇报结构输出

用户:"这个老 python 项目还有多少 python2 代码"
→ python3 scripts/shitcode_scorer.py <repo> --lang py3 --json /tmp/s.json
→ 看 LEG 维度 evidence 的 python2_isms 与最烂文件里的 [py2遗留] 标签
```
