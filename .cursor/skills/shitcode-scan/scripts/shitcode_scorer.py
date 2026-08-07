#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
shitcode_scorer.py —— 多语言屎山代码扫描引擎 (Multi-language Tech-Debt / Spaghetti-Code Scorer)

一个零依赖(仅 Python 标准库)的脚本, 对任意代码仓库计算 8 维度的"屎山指数",
并产出可定位到 文件 + 函数(带行号) 的"最烂代码排行榜".

用法:
    python3 shitcode_scorer.py <repo_path> [--lang py3,go,java,rust,cpp,js,sql] [--top 20] [--json out.json]

设计目标:
  1. 可复用: 换一个 <repo_path> 就能评估别的工程, 自动按扩展名识别语言.
  2. 可解释: 每个扣分项都给出证据(文件数/占比/样例路径), 排行榜给出 path:line.
  3. 可量化: 输出 0-100 的加权总分(越高越"屎")与字母等级.
  4. 多语言: python2/python3、go、java、rust、c/c++、js/ts、sql 各有语言档案,
             注释/字符串/函数边界/复杂度按语言正确解析, 不再是 Python 专属.

8 个维度(权重见 WEIGHTS):
  DUP  重复度        —— 完全重复文件、副本簇、变体命名
  DEAD 死重/僵尸     —— 制品包/备份占比、死注释密度(zip 开箱按内容分类, 绝不凭扩展名删)
  SIZE 体量          —— 单文件行数分布、超大文件占比
  CPX  复杂度        —— 圈复杂度、最大嵌套深度、超长函数占比 (逐函数解析, 屎山核心)
  GOV  工程治理      —— 测试/CI/依赖声明/README 缺失(按语言判定)
  ORG  组织结构      —— 逗号目录、嵌套 .git、tmp/sandbox 散落; 人名目录仅数仓模式计入
  DOC  可维护性      —— 注释率异常
  LEG  语言遗留/EOL  —— python2-isms、各语言废弃 API (老代码腐坏信号)

数仓专属启发式(COPYPASTA 工具函数 / Modify By 头 / 硬编码日期 / 人名目录)默认按
--warehouse auto 自动探测: 仅当 SQL 密集且命中特征时启用, 通用多语言仓不受污染.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from collections import defaultdict

# =============================== 语言档案表 ===================================
# 每种语言一条档案, 把"注释/字符串/函数边界/复杂度/依赖清单/测试信号/遗留模式"参数化.
#   line_comment   : 行注释前缀(元组)
#   block_comment  : 块注释 (起, 止) 列表; docstring 也当块注释处理
#   string_delims  : 字符串定界符(用于状态机, 避免把字符串里的 # // 误判为注释)
#   nesting        : "indent"(按缩进算嵌套) 或 "brace"(按 {} 算嵌套)
#   func_re        : 函数/方法起始行正则(命中即认为一个函数从此行开始)
#   decision_kw    : 圈复杂度决策点(正则), 每命中一次复杂度 +1
#   manifests      : 依赖/构建清单文件名(GOV 判定)
#   test_signal    : (文件名子串, 内容正则) —— 命中才算"真实测试"
#   legacy_re      : 语言遗留/EOL 模式(正则), 命中即 LEG 扣分
#   comment_style  : 便于报告展示
LANGUAGE_PROFILES = {
    "python3": {
        "exts": {"py", "pyw"},
        "line_comment": ("#",),
        "block_comment": [('"""', '"""'), ("'''", "'''")],
        "string_delims": ('"', "'"),
        "nesting": "indent",
        "func_re": re.compile(r"^\s*(async\s+)?def\s+[A-Za-z_]\w*\s*\("),
        "decision_kw": re.compile(r"\b(if|elif|for|while|except|and|or)\b|(?<![=!<>])\bassert\b"),
        "manifests": ["requirements.txt", "setup.py", "pyproject.toml", "Pipfile", "setup.cfg"],
        "test_signal": ("test", re.compile(r"(import\s+(pytest|unittest)|from\s+unittest|^\s*def\s+test_)", re.M)),
        # py2-isms: print 语句、except x, e:、iteritems/iterkeys、xrange、旧 urllib、has_key、<>、raise "str"
        "legacy_re": re.compile(
            r"^\s*print\s+[^\s(=]"                       # print 语句(非函数调用)
            r"|except\s+[\w.]+\s*,\s*\w+\s*:"            # except Exc, e:
            r"|\.(iteritems|iterkeys|itervalues|has_key)\s*\("
            r"|\bxrange\s*\("
            r"|\bunicode\s*\(|\bbasestring\b"
            r"|\bimport\s+urllib2\b|\bimport\s+urlparse\b|\bimport\s+cStringIO\b|\bimport\s+cPickle\b"
            r"|\bexec\s+[^\s(]"                          # exec 语句
            r"|[^=!<>]\s<>\s",                           # 旧不等号 <>
            re.M,
        ),
        "comment_style": "# ... / \"\"\"docstring\"\"\"",
    },
    # python2 与 python3 共用 .py; py2-isms 由 legacy_re 计入 LEG / [py2遗留] 标签(无独立语言档案).
    "go": {
        "exts": {"go"},
        "line_comment": ("//",),
        "block_comment": [("/*", "*/")],
        "string_delims": ('"', "'", "`"),
        "nesting": "brace",
        "func_re": re.compile(r"^\s*func\s+(\([^)]*\)\s*)?[A-Za-z_]\w*\s*\("),
        "decision_kw": re.compile(r"\b(if|for|case)\b|&&|\|\|"),
        "manifests": ["go.mod", "go.sum", "Gopkg.toml", "glide.yaml"],
        "test_signal": ("_test", re.compile(r"func\s+(Test|Benchmark|Fuzz)\w*\s*\(|\"testing\"")),
        # 旧 io/ioutil (Go1.16 废弃)、golang.org/x/net/context (应用标准库 context)
        "legacy_re": re.compile(r"\bioutil\.\w+|\"io/ioutil\"|golang\.org/x/net/context"),
        "comment_style": "// ... /* ... */",
    },
    "java": {
        "exts": {"java"},
        "line_comment": ("//",),
        "block_comment": [("/*", "*/")],   # 含 javadoc /** */
        "string_delims": ('"', "'"),
        "nesting": "brace",
        # 方法: [修饰符...] 返回类型 名字(...) { —— 排除 if/for/while/switch/catch 等控制关键字
        "func_re": re.compile(
            r"^\s*(public|private|protected|static|final|synchronized|abstract|default|native|\s)*"
            r"[A-Za-z_][\w<>\[\],.\s]*\s+[A-Za-z_]\w*\s*\([^;]*\)\s*(throws[\w\s,.]*)?\{?\s*$"
        ),
        "decision_kw": re.compile(r"\b(if|for|while|case|catch)\b|&&|\|\||\?(?=[^:]*:)"),
        "manifests": ["pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "ivy.xml"],
        "test_signal": ("test", re.compile(r"@Test|import\s+org\.junit|import\s+org\.testng")),
        # 老容器/线程 API、Date 弃用构造、Runtime.exec
        "legacy_re": re.compile(r"\bnew\s+(Vector|Hashtable|Stack)\s*[(<]|\bStringBuffer\b|\.stop\(\)|\bnew\s+Date\(\d"),
        "comment_style": "// ... /* ... */ /** javadoc */",
    },
    "rust": {
        "exts": {"rs"},
        "line_comment": ("//",),                 # 含 /// 文档注释
        "block_comment": [("/*", "*/")],
        "string_delims": ('"',),
        "nesting": "brace",
        "func_re": re.compile(r"^\s*(pub\s+)?(async\s+)?(unsafe\s+)?fn\s+[A-Za-z_]\w*\s*[(<]"),
        "decision_kw": re.compile(r"\b(if|for|while|match)\b|&&|\|\||=>"),
        "manifests": ["Cargo.toml", "Cargo.lock"],
        "test_signal": ("test", re.compile(r"#\[test\]|#\[cfg\(test\)\]|#\[tokio::test\]")),
        # try! 宏(已弃, 用 ?)、std::mem::uninitialized(已弃)
        "legacy_re": re.compile(r"\btry!\s*\(|std::mem::uninitialized|#!\[feature"),
        "comment_style": "// ... /* ... */ /// doc",
    },
    "cpp": {
        "exts": {"cpp", "cc", "cxx", "c", "hpp", "hh", "hxx", "h", "cu"},
        "line_comment": ("//",),
        "block_comment": [("/*", "*/")],
        "string_delims": ('"', "'"),
        "nesting": "brace",
        # 函数定义: 返回类型 名字(...) {  —— 尽量排除控制关键字与声明(以 ; 结尾)
        "func_re": re.compile(
            r"^\s*[A-Za-z_][\w:<>,\*&\s]*\s+[A-Za-z_]\w*\s*\([^;{]*\)\s*(const)?\s*(noexcept)?\s*\{?\s*$"
        ),
        "decision_kw": re.compile(r"\b(if|for|while|case|catch)\b|&&|\|\||\?(?=[^:]*:)"),
        "manifests": ["CMakeLists.txt", "Makefile", "makefile", "configure.ac", "meson.build", "conanfile.txt"],
        "test_signal": ("test", re.compile(r"TEST(_F|_P)?\s*\(|CATCH_|BOOST_AUTO_TEST|#include\s*<gtest")),
        # C 时代危险/废弃函数
        "legacy_re": re.compile(r"\bgets\s*\(|\bstrcpy\s*\(|\bstrcat\s*\(|\bsprintf\s*\(|\bscanf\s*\(|\bmktemp\s*\("),
        "comment_style": "// ... /* ... */",
    },
    "js": {
        "exts": {"js", "jsx", "ts", "tsx", "mjs", "cjs"},
        "line_comment": ("//",),
        "block_comment": [("/*", "*/")],
        "string_delims": ('"', "'", "`"),
        "nesting": "brace",
        "func_re": re.compile(
            r"^\s*(export\s+)?(default\s+)?(async\s+)?function\s*\*?\s*[A-Za-z_$]?\w*\s*\("
            r"|^\s*(export\s+)?(const|let|var)\s+[A-Za-z_$][\w$]*\s*=\s*(async\s+)?\([^)]*\)\s*=>"
        ),
        "decision_kw": re.compile(r"\b(if|for|while|case|catch)\b|&&|\|\||\?\?|\?(?=[^:]*:)"),
        "manifests": ["package.json", "tsconfig.json", "yarn.lock", "pnpm-lock.yaml"],
        "test_signal": ("test", re.compile(r"\b(describe|it|test|expect)\s*\(|from\s+['\"](jest|vitest|mocha)")),
        "legacy_re": re.compile(r"\bvar\s+\w+\s*=|==(?!=)|!=(?!=)|\bnew\s+Array\(|\bnew\s+Object\("),
        "comment_style": "// ... /* ... */",
    },
    "sql": {
        "exts": {"sql", "hql", "ddl", "dml"},
        "line_comment": ("--", "#"),
        "block_comment": [("/*", "*/")],
        "string_delims": ("'", '"'),
        "nesting": "none",
        "func_re": None,        # SQL 不做函数级排行
        "decision_kw": re.compile(r"\b(case|when|and|or|join|union)\b", re.I),
        "manifests": [],
        "test_signal": None,
        "legacy_re": None,
        "comment_style": "-- ... /* ... */",
    },
}

# 反查: 扩展名 -> 语言 key. python2/python3 共用 py, 默认归 python3(分析阶段再校正).
EXT_TO_LANG = {}
for _lang, _prof in LANGUAGE_PROFILES.items():
    for _e in _prof["exts"]:
        EXT_TO_LANG[_e.strip()] = _lang

# =============================== 可调参数 =====================================

# 各维度权重(总和=1.0). DUP/GOV/CPX 权重最高: 重复、治理缺失、复杂度对可维护性影响最大.
WEIGHTS = {
    "DUP": 0.18,
    "DEAD": 0.10,
    "SIZE": 0.10,
    "CPX": 0.22,
    "GOV": 0.17,
    "ORG": 0.10,
    "DOC": 0.05,
    "LEG": 0.08,
}

ARTIFACT_EXTS = {"zip", "jar", "tar", "gz", "tgz", "rar", "7z", "war", "ear", "egg", "whl",
                 "pyc", "class", "o", "obj", "a", "so", "dll", "dylib", "exe", "bin"}

# 单文件行数阈值
BIG_FILE_LOC = 1000
HUGE_FILE_LOC = 3000

# 函数级阈值(超过即计入"坏函数")
FUNC_LOC_BIG = 80          # 超长函数
FUNC_CPX_HIGH = 15         # 高圈复杂度 (McCabe 常用告警线 10~15)
FUNC_NEST_DEEP = 5         # 深嵌套

# 变体/副本命名标记
VARIANT_MARKERS = re.compile(
    r"(_copy|_bak\b|_backup|_history|_old\b|_tmp\b|_test\b|brush_back|副本|临时|测试|废弃"
    r"|_v\d+([._]\d+)?|20\d{6}|_0[1-9]\b|\bupload\b|\(\d+\))",
    re.IGNORECASE,
)

# ---- 数仓专属启发式(默认 auto, 仅数仓触发) ----
LAYER_KEYWORDS = re.compile(
    r"(sdm|idm|dim|dwd|dws|ods|odm|edw|stg|dm|ads|app|core|common|public|template|src|test|util"
    r"|kefu|deal|dep|mart|risk|com|pay|user|order|sku|shequ)",
    re.IGNORECASE,
)
PERSON_DIR = re.compile(r"^[a-z]+[a-z_]*\d*(\.\d+)?$", re.IGNORECASE)
HARDCODE_DATE = re.compile(r"['\"]20\d{2}[-/]?\d{2}[-/]?\d{2}['\"]")
COPYPASTA_FUNCS = ["strtodatetime", "datetostr", "datetostr_secod", "week_start_days", "datediff"]
# 数仓分层前缀目录 (sdm_/idm_/dwd_/dws_/ods_/ads_/edw_... 后接业务域). 这是数仓最强指纹,
# 通用 go/java 仓不会有. 用作 --warehouse auto 的判定信号之一.
DW_LAYER_DIR = re.compile(r"^(sdm|idm|dim|dwd|dws|ods|odm|edw|stg|ads|dwm|dmy)[_\-]", re.IGNORECASE)

GENERIC_GOV_FILES = ["README.md", "README", "README.rst", "README.txt",
                     "Jenkinsfile", ".gitlab-ci.yml", ".github", ".circleci", ".travis.yml",
                     "Makefile", "makefile"]
LINTER_FILES = [".flake8", ".pylintrc", "pyproject.toml", ".pre-commit-config.yaml", "tox.ini",
                ".golangci.yml", ".golangci.yaml", ".eslintrc", ".eslintrc.js", ".eslintrc.json",
                "rustfmt.toml", ".clang-tidy", ".clang-format", "checkstyle.xml", ".editorconfig"]

SKIP_DIRS = {".git", ".svn", ".hg", "node_modules", "__pycache__", ".idea", ".vscode",
             "vendor", "target", "build", "dist", ".venv", "venv", "site-packages",
             ".mypy_cache", ".pytest_cache", "code_health_analysis", "analysis_out"}

# =============================== 工具函数 =====================================


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def ext_of(path):
    _, e = os.path.splitext(path)
    return e[1:].lower() if e else ""


def lang_of(path):
    """按扩展名返回语言 key, 未知返回 None."""
    return EXT_TO_LANG.get(ext_of(path))


def read_lines(path, limit_bytes=4_000_000):
    """安全读取文本行; 超大或二进制文件跳过内容分析."""
    try:
        if os.path.getsize(path) > limit_bytes:
            return None
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except (OSError, ValueError):
        return None


def md5_of(path, limit_bytes=8_000_000):
    try:
        if os.path.getsize(path) > limit_bytes:
            return None
        h = hashlib.md5()
        with open(path, "rb") as f:
            h.update(f.read())
        return h.hexdigest()
    except OSError:
        return None


def strip_variant(basename):
    """把文件名里的变体后缀/日期戳剥掉, 归并到"逻辑同名"家族."""
    name = re.sub(r"\.[^.]+$", "", basename)
    name = re.sub(r"[_(（ ]?20\d{6}.*$", "", name)
    name = re.sub(r"_(copy|bak|backup|history|old|tmp|test|upload|brush_back)(_?\d+)?$",
                  "", name, flags=re.IGNORECASE)
    name = re.sub(r"_v\d+([._]\d+)?$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"_0[1-9]$", "", name)
    name = re.sub(r"\s*\(\d+\)$", "", name)
    return name.strip()


def classify_zip(path):
    """按 zip 内部文件扩展名分类, 只读清单(namelist)绝不解压.
    返回 'source' | 'artifact' | 'unknown'. 教训: 严禁仅凭 .zip 扩展名判死重."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
    except Exception:
        return "unknown"
    exts = {n.rsplit(".", 1)[-1].lower() for n in names if "." in n}
    if exts & set(EXT_TO_LANG.keys()):
        return "source"
    return "artifact"


# --------- 注释/字符串状态机: 精确区分 代码行 / 注释行 / 空行, 消除误判 ----------

def classify_lines(lines, prof):
    """逐行分类为 'code' | 'comment' | 'blank', 用状态机跨越块注释与字符串.
    返回 (labels, code_line_flags): labels 与 lines 等长; code_line_flags[i]=该行是否含真实代码.
    正确处理: 块注释(/* */、docstring)、行内注释、字符串内的注释符号(不误判)."""
    line_comments = prof["line_comment"]
    blocks = prof["block_comment"]
    strings = prof["string_delims"]
    labels = []
    in_block = None          # 当前所在块注释的结束串; None 表示不在块注释中
    for raw in lines:
        s = raw.strip()
        if not s:
            labels.append("blank")
            continue
        if in_block is not None:
            labels.append("comment")
            if in_block in raw:
                in_block = None
            continue
        # 扫描该行, 判断首个"非字符串"位置出现的是 行注释 还是 块注释起始
        i = 0
        n = len(raw)
        has_code = False
        started_comment = False
        cur_str = None
        while i < n:
            ch = raw[i]
            two = raw[i:i + 2]
            if cur_str is not None:
                if ch == "\\":
                    i += 2
                    continue
                if ch == cur_str:
                    cur_str = None
                i += 1
                continue
            # 不在字符串中
            hit_line = next((lc for lc in line_comments if raw.startswith(lc, i)), None)
            hit_block = next((b for b in blocks if raw.startswith(b[0], i)), None)
            if hit_line is not None:
                break                       # 行内其余是注释
            if hit_block is not None:
                # 块注释起始; 看是否本行闭合
                end = hit_block[1]
                close = raw.find(end, i + len(hit_block[0]))
                if close == -1:
                    in_block = end
                    started_comment = not has_code
                    i = n
                    break
                else:
                    i = close + len(end)
                    continue
            if ch in strings:
                cur_str = ch
                has_code = True
                i += 1
                continue
            if not ch.isspace():
                has_code = True
            i += 1
        if has_code:
            labels.append("code")
        else:
            labels.append("comment")
    return labels


# --------- 函数边界 + 复杂度: 逐函数解析(仅对有 func_re 的语言) --------------

def _leading_indent(line):
    return len(line) - len(line.lstrip(" \t"))


def extract_functions(lines, labels, prof, rel_path):
    """切出函数体并计算 圈复杂度 / 最大嵌套 / 函数LOC. 返回函数记录列表.
    - indent 语言(python): 靠缩进回落判定函数结束, 嵌套=最大相对缩进层级.
    - brace 语言(go/java/rust/c++/js): 靠 {} 配平判定结束, 嵌套=最大花括号深度.
    只统计 label=='code' 的行参与复杂度/嵌套, 注释与字符串行不计."""
    func_re = prof.get("func_re")
    if not func_re:
        return []
    nesting_mode = prof["nesting"]
    decision = prof["decision_kw"]
    funcs = []
    n = len(lines)
    i = 0
    while i < n:
        if labels[i] == "code" and func_re.search(lines[i]):
            start = i
            name = _func_name(lines[i], prof)
            if nesting_mode == "indent":
                body_end, cpx, max_nest = _scan_indent_func(lines, labels, decision, i)
            else:
                scanned = _scan_brace_func(lines, labels, decision, i)
                if scanned is None:        # 仅声明/宏/原型, 非函数定义 —— 跳过
                    i += 1
                    continue
                body_end, cpx, max_nest = scanned
            loc = body_end - start + 1
            funcs.append({
                "path": rel_path,
                "name": name,
                "start_line": start + 1,     # 1-based
                "loc": loc,
                "cyclomatic": cpx,
                "nesting": max_nest,
            })
            i = max(body_end + 1, i + 1)
        else:
            i += 1
    return funcs


def _func_name(line, prof):
    m = re.search(r"(def|func|fn)\s+([A-Za-z_]\w*)", line)
    if m:
        return m.group(2)
    m = re.search(r"([A-Za-z_$][\w$]*)\s*\(", line)
    return m.group(1) if m else "<anonymous>"


def _scan_indent_func(lines, labels, decision, start):
    """python 缩进型: 函数体是缩进 > def 行缩进的连续块."""
    base = _leading_indent(lines[start])
    cpx = 1
    max_nest = 0
    end = start
    j = start + 1
    seen_body = False
    while j < len(lines):
        raw = lines[j]
        if labels[j] == "blank":
            j += 1
            continue
        ind = _leading_indent(raw)
        if labels[j] == "code" and ind <= base and seen_body:
            break                         # 缩进回落到 def 层级, 函数结束
        seen_body = True
        end = j
        if labels[j] == "code":
            cpx += len(decision.findall(raw))
            rel = (ind - base)
            # 每级缩进按 4 空格估算(tab 计 1 级)
            level = raw[:ind].count("\t") + (ind - raw[:ind].count("\t")) // 4
            max_nest = max(max_nest, max(0, level - 1))
        j += 1
    return end, cpx, max_nest


def _scan_brace_func(lines, labels, decision, start):
    """花括号型: 从函数起始行找到第一个 {, 配平到 depth 归零.
    返回 None 表示这不是真正的函数定义(仅声明/宏/原型: 在遇到 { 之前先遇到 ; 或
    始终没等到 {), 调用方应跳过 —— 否则会把 C 头文件里的一串声明当成一个巨型函数,
    复杂度虚高(实测 proto.h 曾被算出 cpx=74)."""
    cpx = 1
    depth = 0
    max_nest = 0
    end = start
    started = False
    j = start
    while j < len(lines):
        raw = lines[j]
        if labels[j] == "code":
            # 尚未进入函数体前: 若先遇到 ';' 则是声明/原型, 不是定义
            if not started and ";" in raw and "{" not in raw:
                return None
            cpx += len(decision.findall(raw))
            for ch in raw:
                if ch == "{":
                    depth += 1
                    started = True
                    max_nest = max(max_nest, depth)
                elif ch == "}":
                    depth -= 1
            end = j
            if started and depth <= 0:
                break
            # 开箱前的探测窗口: 连续多行都等不到 '{', 判定为非函数(宏/多行声明)
            if not started and (j - start) > 6:
                return None
        j += 1
        if j - start > 5000:              # 保险丝: 括号不配平时不失控
            break
    # cyclomatic 已把决策点累加; nesting 用最大括号深度(减去函数自身那层)
    return end, cpx, max(0, max_nest - 1)


def detect_real_tests(code_files, profiles_present):
    """真实测试信号: 按各语言 test_signal 判定. 文件名含 test 但内容无信号 => 假测试, 不算."""
    checks = [(lang, LANGUAGE_PROFILES[lang]["test_signal"]) for lang in profiles_present
              if LANGUAGE_PROFILES[lang].get("test_signal")]
    if not checks:
        return False
    checked = 0
    for p in code_files:
        base = os.path.basename(p).lower()
        lang = lang_of(p)
        if not lang:
            continue
        sig = LANGUAGE_PROFILES[lang].get("test_signal")
        if not sig:
            continue
        name_hint, content_re = sig
        if name_hint not in base and "test" not in base and "spec" not in base:
            continue
        checked += 1
        if checked > 120:
            break
        lines = read_lines(p)
        if not lines:
            continue
        head = "\n".join(lines[:400])
        if content_re.search(head):
            return True
    return False


# =============================== 扫描仓库 =====================================


def scan(repo, code_exts, inspect_zips=True):
    """遍历一次仓库, 收集原始事实."""
    code_files, artifact_files, other_files = [], [], []
    nested_git = 0
    person_dirs, comma_dirs, tmp_dirs = [], [], []
    dw_layer_dirs = []

    for root, dirs, files in os.walk(repo):
        if ".git" in dirs:
            nested_git += 1
        base = os.path.basename(root)
        rel_root = os.path.relpath(root, repo)
        if DW_LAYER_DIR.match(base):
            dw_layer_dirs.append(rel_root)
        if base in {"tmp", "temp", "sandbox", "test", "Test", "废弃", "history", "his"} \
           and rel_root != ".":
            tmp_dirs.append(rel_root)
        if "," in base or "，" in base:
            comma_dirs.append(rel_root)
        elif base not in SKIP_DIRS and rel_root != "." and PERSON_DIR.match(base) \
                and not LAYER_KEYWORDS.search(base):
            person_dirs.append(rel_root)

        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]

        for fn in files:
            p = os.path.join(root, fn)
            e = ext_of(fn)
            if e in code_exts:
                code_files.append(p)
            elif e in ARTIFACT_EXTS:
                artifact_files.append(p)
            else:
                other_files.append(p)

    # zip 开箱分类(只读清单不解压): 源码包 / 制品包 / 待确认.
    zip_source, zip_artifact, zip_unknown = [], [], []
    if inspect_zips:
        for p in artifact_files:
            if ext_of(p) != "zip":
                continue
            kind = classify_zip(p)
            if kind == "source":
                zip_source.append(p)
            elif kind == "artifact":
                zip_artifact.append(p)
            else:
                zip_unknown.append(p)

    return {
        "repo": repo,
        "code_files": code_files,
        "artifact_files": artifact_files,
        "other_files": other_files,
        "nested_git": nested_git,
        "person_dirs": person_dirs,
        "comma_dirs": comma_dirs,
        "tmp_dirs": tmp_dirs,
        "dw_layer_dirs": dw_layer_dirs,
        "inspect_zips": inspect_zips,
        "zip_source": zip_source,
        "zip_artifact": zip_artifact,
        "zip_unknown": zip_unknown,
    }


def analyze(facts):
    """对代码文件做内容级分析(多语言), 补全 facts, 并产出文件级/函数级排行原料."""
    code = facts["code_files"]
    total_loc = code_loc = comment_loc = blank_loc = 0
    loc_list = []
    big = huge = 0
    variant_named = []
    hardcode_files = 0
    hash_groups = defaultdict(list)
    family = defaultdict(list)
    func_defs = defaultdict(int)
    empty_modify_hdr = 0
    modify_hdr_files = 0
    total_bytes = 0
    langs_seen = defaultdict(int)
    py2_hits = 0

    file_records = []          # 文件级排行原料
    all_functions = []         # 函数级排行原料
    legacy_hit_files = 0
    legacy_hit_total = 0

    for p in code:
        base = os.path.basename(p)
        rel = os.path.relpath(p, facts["repo"])
        lang = lang_of(p)
        try:
            total_bytes += os.path.getsize(p)
        except OSError:
            pass

        if VARIANT_MARKERS.search(base):
            variant_named.append(rel)
        family[strip_variant(base)].append(p)

        h = md5_of(p)
        if h:
            hash_groups[h].append(p)

        lines = read_lines(p)
        if lines is None or lang is None:
            continue
        prof = LANGUAGE_PROFILES[lang]
        langs_seen[lang] += 1

        n = len(lines)
        loc_list.append(n)
        total_loc += n
        if n > BIG_FILE_LOC:
            big += 1
        if n > HUGE_FILE_LOC:
            huge += 1

        # 精确注释/代码/空行分类
        labels = classify_lines(lines, prof)
        f_code = labels.count("code")
        f_comment = labels.count("comment")
        f_blank = labels.count("blank")
        code_loc += f_code
        comment_loc += f_comment
        blank_loc += f_blank

        # 语言遗留/EOL
        f_legacy = 0
        legacy_re = prof.get("legacy_re")
        if legacy_re:
            for idx, ln in enumerate(lines):
                if labels[idx] == "code" and legacy_re.search(ln):
                    f_legacy += 1
        if f_legacy:
            legacy_hit_files += 1
            legacy_hit_total += f_legacy
            if lang == "python3":
                py2_hits += f_legacy

        # 数仓专属(硬编码日期 / Modify By 头 / COPYPASTA)—— 事实照收, 是否计分由 profile 决定
        file_has_hardcode = False
        file_has_modify_hdr = False
        modify_hdr_filled = False
        head_text = "\n".join(lines[:200])
        for ln in lines:
            if HARDCODE_DATE.search(ln):
                file_has_hardcode = True
            if "Modify By" in ln:
                file_has_modify_hdr = True
                after = ln.split("Modify By", 1)[-1].replace(":", "").replace("：", "").strip()
                if after:
                    modify_hdr_filled = True
        if file_has_hardcode:
            hardcode_files += 1
        if file_has_modify_hdr:
            modify_hdr_files += 1
        if file_has_modify_hdr and not modify_hdr_filled:
            empty_modify_hdr += 1
        for fn_name in COPYPASTA_FUNCS:
            if re.search(r"\b(def|func|fn)\s+" + re.escape(fn_name) + r"\s*\(", head_text):
                func_defs[fn_name] += 1

        # 函数级解析
        funcs = extract_functions(lines, labels, prof, rel)
        all_functions.extend(funcs)
        worst_cpx = max((fn["cyclomatic"] for fn in funcs), default=0)
        max_nest = max((fn["nesting"] for fn in funcs), default=0)
        worst_func_loc = max((fn["loc"] for fn in funcs), default=0)

        # 文件坏味道综合分(用于文件排行)
        fscore = (
            max(0, n - BIG_FILE_LOC) / 40.0
            + worst_cpx * 1.5
            + max(0, max_nest - 3) * 4.0
            + max(0, worst_func_loc - FUNC_LOC_BIG) / 10.0
            + f_legacy * 3.0
            + (10 if VARIANT_MARKERS.search(base) else 0)
        )
        tags = []
        if n > HUGE_FILE_LOC:
            tags.append("巨型文件")
        elif n > BIG_FILE_LOC:
            tags.append("超大文件")
        if worst_cpx >= FUNC_CPX_HIGH:
            tags.append("高复杂度")
        if max_nest >= FUNC_NEST_DEEP:
            tags.append("深嵌套")
        if worst_func_loc >= FUNC_LOC_BIG:
            tags.append("超长函数")
        if f_legacy:
            tags.append("py2遗留" if lang == "python3" else "遗留API")
        if VARIANT_MARKERS.search(base):
            tags.append("变体命名")
        file_records.append({
            "path": rel, "lang": lang, "loc": n,
            "worst_cyclomatic": worst_cpx, "max_nesting": max_nest,
            "worst_func_loc": worst_func_loc, "legacy_hits": f_legacy,
            "score": round(fscore, 1), "tags": tags,
        })

    exact_dup_groups = {h: g for h, g in hash_groups.items() if len(g) > 1}
    exact_dup_redundant = sum(len(g) - 1 for g in exact_dup_groups.values())
    variant_families = {k: g for k, g in family.items() if len(g) > 1}
    variant_family_extra = sum(len(g) - 1 for g in variant_families.values())

    # 函数排行综合分: 圈复杂度为主, 叠加嵌套与长度
    for fn in all_functions:
        fn["score"] = round(fn["cyclomatic"] * 2.0 + max(0, fn["nesting"] - 3) * 5.0
                            + max(0, fn["loc"] - FUNC_LOC_BIG) / 8.0, 1)

    facts.update({
        "n_code": len(code),
        "total_loc": total_loc,
        "code_loc": code_loc,
        "comment_loc": comment_loc,
        "blank_loc": blank_loc,
        "loc_list": loc_list,
        "big_files": big,
        "huge_files": huge,
        "variant_named": variant_named,
        "hardcode_files": hardcode_files,
        "exact_dup_groups": exact_dup_groups,
        "exact_dup_redundant": exact_dup_redundant,
        "variant_families": variant_families,
        "variant_family_extra": variant_family_extra,
        "copypasta_funcs": dict(func_defs),
        "empty_modify_hdr": empty_modify_hdr,
        "modify_hdr_files": modify_hdr_files,
        "total_code_bytes": total_bytes,
        "langs_seen": dict(langs_seen),
        "py2_hits": py2_hits,
        "legacy_hit_files": legacy_hit_files,
        "legacy_hit_total": legacy_hit_total,
        "file_records": file_records,
        "all_functions": all_functions,
    })
    return facts


# =============================== 数仓 profile 探测 ============================

def detect_warehouse(facts, mode):
    """返回是否启用数仓专属启发式. mode: 'auto'|'on'|'off'.

    auto 判定用"数仓专有指纹"而非 SQL 占比 —— 因为很多数仓仓库其实是 Python/Shell ETL,
    SQL 只占少数. 三个可靠信号(通用 go/java/rust 仓不会命中):
      1) 数仓分层前缀目录 (SDM_/IDM_/DWD_/DWS_/ODS_/ADS_...): 最强指纹
      2) 'Modify By' 头注释: 数仓脚本模板特征
      3) COPYPASTA ETL 工具函数 (datetostr/strtodatetime...): 跨脚本复制的日期工具
    命中 >=2 个信号, 或分层目录 >=3 个, 即判为数仓. (person_dirs 与 SQL% 均不可靠, 弃用)"""
    if mode == "on":
        return True
    if mode == "off":
        return False
    n_layer = len(facts.get("dw_layer_dirs", []))
    has_modify_hdr = facts.get("modify_hdr_files", 0) > 0
    has_copypasta = any(v > 0 for v in facts.get("copypasta_funcs", {}).values())
    signals = sum([n_layer > 0, has_modify_hdr, has_copypasta])
    return n_layer >= 3 or signals >= 2


# =============================== 打分(每维 0-100)=============================


def score_dup(f):
    n = max(1, f["n_code"])
    dup_pct = pct(f["exact_dup_redundant"], n)
    variant_pct = pct(len(f["variant_named"]), n)
    family_pct = pct(f["variant_family_extra"], n)
    cp = max(f["copypasta_funcs"].values()) if (f["_warehouse"] and f["copypasta_funcs"]) else 0
    cp_pct = pct(cp, n)
    raw = dup_pct * 3.0 + variant_pct * 1.5 + family_pct * 1.5 + cp_pct * 1.0
    evidence = {
        "exact_duplicate_files": f["exact_dup_redundant"],
        "exact_dup_pct": round(dup_pct, 1),
        "variant_named_files": len(f["variant_named"]),
        "variant_named_pct": round(variant_pct, 1),
        "variant_family_extra": f["variant_family_extra"],
        "biggest_exact_dup_group": max((len(g) for g in f["exact_dup_groups"].values()), default=0),
    }
    if f["_warehouse"]:
        evidence["copypasted_func_max"] = cp
    return clamp(raw), evidence


def score_dead(f):
    inspect = f.get("inspect_zips", False)
    all_artifacts = f["artifact_files"]
    nonzip_artifacts = [p for p in all_artifacts if ext_of(p) != "zip"]
    if inspect:
        dead_files = nonzip_artifacts + f.get("zip_artifact", [])
        excluded = len(f.get("zip_source", [])) + len(f.get("zip_unknown", []))
    else:
        dead_files = nonzip_artifacts
        excluded = len([p for p in all_artifacts if ext_of(p) == "zip"])
    n_all = max(1, f["n_code"] + len(dead_files))
    artifact_pct = pct(len(dead_files), n_all)
    try:
        art_bytes = sum(os.path.getsize(p) for p in dead_files)
    except OSError:
        art_bytes = 0
    total_bytes = art_bytes + f.get("total_code_bytes", 1)
    art_byte_pct = pct(art_bytes, max(1, total_bytes))
    comment_ratio = pct(f["comment_loc"], max(1, f["total_loc"]))
    dead_comment = max(0, comment_ratio - 25) * 1.5      # 注释率畸高才疑似死注释
    raw = art_byte_pct * 0.8 + artifact_pct * 0.5 + dead_comment
    evidence = {
        "inspected_zips": inspect,
        "dead_artifact_files": len(dead_files),
        "dead_artifact_pct": round(artifact_pct, 1),
        "dead_artifact_byte_pct": round(art_byte_pct, 1),
        "excluded_from_dead(source/unknown zip)": excluded,
        "zip_source": len(f.get("zip_source", [])),
        "zip_artifact": len(f.get("zip_artifact", [])),
        "zip_unknown": len(f.get("zip_unknown", [])),
    }
    return clamp(raw), evidence


def score_size(f):
    n = max(1, f["n_code"])
    locs = sorted(f["loc_list"])
    p50 = locs[int(len(locs) * 0.5)] if locs else 0
    p90 = locs[int(len(locs) * 0.9)] if locs else 0
    mx = locs[-1] if locs else 0
    big_pct = pct(f["big_files"], n)
    huge_pct = pct(f["huge_files"], n)
    raw = max(0, (p50 - 300) / 20.0) + big_pct * 1.2 + huge_pct * 2.5 + max(0, (p90 - 1500) / 100.0)
    evidence = {
        "loc_p50": p50, "loc_p90": p90, "loc_max": mx,
        "files_gt_1000": f["big_files"], "files_gt_1000_pct": round(big_pct, 1),
        "files_gt_3000": f["huge_files"],
    }
    return clamp(raw), evidence


def score_cpx(f):
    """复杂度: 高圈复杂度/深嵌套/超长 函数的占比. 屎山核心维度."""
    funcs = f["all_functions"]
    nf = len(funcs)
    if nf == 0:
        return 0.0, {"functions_analyzed": 0, "note": "无可解析函数(纯 SQL/配置或语言不支持函数级)"}
    high_cpx = [x for x in funcs if x["cyclomatic"] >= FUNC_CPX_HIGH]
    deep = [x for x in funcs if x["nesting"] >= FUNC_NEST_DEEP]
    longf = [x for x in funcs if x["loc"] >= FUNC_LOC_BIG]
    hc_pct = pct(len(high_cpx), nf)
    deep_pct = pct(len(deep), nf)
    long_pct = pct(len(longf), nf)
    avg_cpx = sum(x["cyclomatic"] for x in funcs) / nf
    max_cpx = max(x["cyclomatic"] for x in funcs)
    raw = hc_pct * 2.2 + deep_pct * 2.0 + long_pct * 1.2 + max(0, avg_cpx - 4) * 3.0
    evidence = {
        "functions_analyzed": nf,
        "avg_cyclomatic": round(avg_cpx, 1),
        "max_cyclomatic": max_cpx,
        "high_cpx_funcs(>=%d)" % FUNC_CPX_HIGH: len(high_cpx),
        "high_cpx_pct": round(hc_pct, 1),
        "deep_nesting_funcs(>=%d)" % FUNC_NEST_DEEP: len(deep),
        "long_funcs(>=%dloc)" % FUNC_LOC_BIG: len(longf),
    }
    return clamp(raw), evidence


def score_gov(f):
    repo = f["repo"]
    langs_present = set(f.get("langs_seen", {}).keys())
    present = []
    # 通用治理文件
    for g in GENERIC_GOV_FILES + LINTER_FILES:
        if os.path.exists(os.path.join(repo, g)):
            present.append(g)
    # 各语言依赖清单
    manifest_names = set()
    for lang in langs_present:
        manifest_names.update(LANGUAGE_PROFILES[lang].get("manifests", []))
    manifest_present = [m for m in manifest_names if os.path.exists(os.path.join(repo, m))]
    has_tests = detect_real_tests(f["code_files"], langs_present)

    missing = []
    if manifest_names and not manifest_present:
        missing.append("dependency-manifest")
    if not any(x in present for x in ["README.md", "README", "README.rst", "README.txt"]):
        missing.append("README")
    if not any(x in present for x in ["Jenkinsfile", ".gitlab-ci.yml", ".github", ".circleci", ".travis.yml"]):
        missing.append("CI")
    if not any(x in present for x in LINTER_FILES):
        missing.append("linter")
    if not has_tests:
        missing.append("tests")

    empty_hdr_pct = pct(f["empty_modify_hdr"], max(1, f["n_code"])) if f["_warehouse"] else 0.0
    n_source_zip = len(f.get("zip_source", []))
    source_zip_pct = pct(n_source_zip, max(1, f["n_code"]))
    opaque_penalty = min(20.0, source_zip_pct * 1.5)
    raw = len(missing) * 15.0 + empty_hdr_pct * 0.5 + opaque_penalty
    evidence = {
        "missing": missing,
        "manifests_present": manifest_present,
        "has_real_tests": has_tests,
        "opaque_source_zips": n_source_zip,
        "unknown_zips(待人工确认,勿删)": len(f.get("zip_unknown", [])),
    }
    if f["_warehouse"]:
        evidence["empty_modify_header_files"] = f["empty_modify_hdr"]
    return clamp(raw), evidence


def score_org(f):
    raw = 0.0
    if f["_warehouse"]:
        raw += min(40, len(f["person_dirs"]) * 1.2)
    raw += min(25, len(f["comma_dirs"]) * 1.5)
    raw += min(20, len(f["tmp_dirs"]) * 2.0)
    raw += min(30, f["nested_git"] * 0.5) if f["nested_git"] > 1 else 0
    evidence = {
        "comma_joined_dirs": len(f["comma_dirs"]),
        "tmp_sandbox_dirs": len(f["tmp_dirs"]),
        "nested_git_repos": f["nested_git"],
    }
    if f["_warehouse"]:
        evidence["person_named_dirs"] = len(f["person_dirs"])
        evidence["person_dir_samples"] = f["person_dirs"][:8]
    return clamp(raw), evidence


def score_doc(f):
    n = max(1, f["n_code"])
    comment_ratio = pct(f["comment_loc"], max(1, f["total_loc"]))
    low_doc = max(0, 3 - comment_ratio) * 8.0
    raw = low_doc
    evidence = {"comment_ratio_pct": round(comment_ratio, 1)}
    if f["_warehouse"]:
        hardcode_pct = pct(f["hardcode_files"], n)
        raw += hardcode_pct * 1.5
        evidence["hardcoded_date_files"] = f["hardcode_files"]
        evidence["hardcoded_date_pct"] = round(hardcode_pct, 1)
    return clamp(raw), evidence


def score_leg(f):
    """语言遗留/EOL: py2-isms 与各语言废弃 API 命中密度."""
    n = max(1, f["n_code"])
    leg_file_pct = pct(f["legacy_hit_files"], n)
    py2 = f.get("py2_hits", 0)
    # py2 残留是高危遗留债, 加权更重
    raw = leg_file_pct * 2.0 + min(30, py2 * 0.8)
    evidence = {
        "legacy_hit_files": f["legacy_hit_files"],
        "legacy_hit_files_pct": round(leg_file_pct, 1),
        "legacy_hits_total": f["legacy_hit_total"],
        "python2_isms": py2,
    }
    return clamp(raw), evidence


DIMENSIONS = [
    ("DUP", "重复度", score_dup),
    ("DEAD", "死重/僵尸文件", score_dead),
    ("SIZE", "体量", score_size),
    ("CPX", "复杂度", score_cpx),
    ("GOV", "工程治理", score_gov),
    ("ORG", "组织结构", score_org),
    ("DOC", "可维护性/文档", score_doc),
    ("LEG", "语言遗留/EOL", score_leg),
]


def grade(total):
    if total < 15:
        return "A", "健康 (Clean)"
    if total < 30:
        return "B", "轻度技术债 (Minor debt)"
    if total < 45:
        return "C", "中度屎山 (Moderate)"
    if total < 60:
        return "D", "重度屎山 (Heavy)"
    return "E", "严重屎山 (Critical)"


# =============================== 主流程 =======================================


def run(repo, code_exts, inspect_zips=True, warehouse_mode="auto", top=20):
    facts = scan(repo, code_exts, inspect_zips=inspect_zips)
    facts = analyze(facts)
    facts["_warehouse"] = detect_warehouse(facts, warehouse_mode)

    dim_scores = {}
    for key, name, fn in DIMENSIONS:
        s, ev = fn(facts)
        dim_scores[key] = {"name": name, "score": round(s, 1), "weight": WEIGHTS[key], "evidence": ev}
    total = sum(dim_scores[k]["score"] * WEIGHTS[k] for k in WEIGHTS)
    g, label = grade(total)

    worst_files = sorted(facts["file_records"], key=lambda x: x["score"], reverse=True)[:top]
    worst_functions = sorted(facts["all_functions"], key=lambda x: x["score"], reverse=True)[:top]

    return {
        "repo": os.path.abspath(repo),
        "summary": {
            "code_files": facts["n_code"],
            "languages": facts["langs_seen"],
            "artifact_files": len(facts["artifact_files"]),
            "zip_inspected": facts.get("inspect_zips", False),
            "zip_source": len(facts.get("zip_source", [])),
            "zip_artifact": len(facts.get("zip_artifact", [])),
            "zip_unknown": len(facts.get("zip_unknown", [])),
            "total_loc": facts["total_loc"],
            "functions_analyzed": len(facts["all_functions"]),
            "warehouse_profile": facts["_warehouse"],
            "shitcode_index": round(total, 1),
            "grade": g,
            "grade_label": label,
        },
        "dimensions": dim_scores,
        "worst_files": worst_files,
        "worst_functions": worst_functions,
    }


def print_report(r, top):
    s = r["summary"]
    W = 78
    print("=" * W)
    print(f"  多语言屎山扫描报告  —  {r['repo']}")
    print("=" * W)
    langs = "  ".join(f"{k}:{v}" for k, v in sorted(s["languages"].items(), key=lambda x: -x[1]))
    print(f"  代码文件: {s['code_files']:>6}   制品文件: {s['artifact_files']:>6}   总行数: {s['total_loc']:,}   函数: {s['functions_analyzed']:,}")
    print(f"  语言分布: {langs or '(无已识别语言)'}")
    if s.get("zip_inspected"):
        print(f"  zip 开箱: 源码包 {s['zip_source']}  制品包 {s['zip_artifact']}  待确认 {s['zip_unknown']}  (仅制品包计死重, 源码/待确认勿删)")
    print(f"  数仓启发式: {'启用' if s['warehouse_profile'] else '关闭'}")
    print(f"  屎山指数: {s['shitcode_index']:>5} / 100   等级: {s['grade']} ({s['grade_label']})")
    print("-" * W)
    print(f"  {'维度':<16}{'得分':>8}{'权重':>8}{'加权':>8}")
    for k, name, _ in DIMENSIONS:
        d = r["dimensions"][k]
        print(f"  [{k}] {d['name']:<11}{d['score']:>8}{d['weight']:>8}{round(d['score']*d['weight'],1):>8}")
    print("-" * W)

    print(f"  最烂文件 Top {min(top, len(r['worst_files']))}:")
    print(f"  {'#':>2}  {'得分':>6}  {'行数':>6}  {'复杂度':>5}  {'嵌套':>4}  文件 / 坏味道")
    for i, fr in enumerate(r["worst_files"], 1):
        tags = ",".join(fr["tags"]) or "-"
        print(f"  {i:>2}  {fr['score']:>6}  {fr['loc']:>6}  {fr['worst_cyclomatic']:>5}  {fr['max_nesting']:>4}  {fr['path']}  [{tags}]")
    print("-" * W)

    print(f"  最烂函数 Top {min(top, len(r['worst_functions']))}  (定位: path:line):")
    print(f"  {'#':>2}  {'得分':>6}  {'圈复杂度':>7}  {'嵌套':>4}  {'LOC':>5}  函数 @ path:line")
    for i, fn in enumerate(r["worst_functions"], 1):
        print(f"  {i:>2}  {fn['score']:>6}  {fn['cyclomatic']:>7}  {fn['nesting']:>4}  {fn['loc']:>5}  {fn['name']}()  @ {fn['path']}:{fn['start_line']}")
    print("=" * W)
    print("  证据明细:")
    for k, name, _ in DIMENSIONS:
        d = r["dimensions"][k]
        print(f"  [{k}] {d['name']} (score={d['score']})")
        for ek, ev in d["evidence"].items():
            print(f"        - {ek}: {ev}")
    print("=" * W)


def main():
    ap = argparse.ArgumentParser(description="多语言屎山代码扫描引擎 (零依赖)")
    ap.add_argument("repo", help="待评估仓库路径")
    ap.add_argument("--lang", default="",
                    help="限定语言(逗号分隔): py3,go,java,rust,cpp,js,sql. "
                         "py/py2/py3 均扫 .py(无独立 py2 过滤; py2-isms 由 LEG 检测). 默认全部")
    ap.add_argument("--top", type=int, default=20, help="排行榜条数(默认 20)")
    ap.add_argument("--json", help="将结果写入 JSON 文件")
    ap.add_argument("--warehouse", choices=["auto", "on", "off"], default="auto",
                    help="数仓专属启发式开关(默认 auto: SQL 密集且命中特征才启用)")
    ap.add_argument("--inspect-zips", dest="inspect_zips", action="store_true", default=True,
                    help="打开每个 zip 判定源码/制品(默认开启, 只读清单不解压)")
    ap.add_argument("--no-inspect-zips", dest="inspect_zips", action="store_false",
                    help="不开箱 zip(快扫或无权限时用); zip 一律不计入死重以免误伤源码")
    args = ap.parse_args()

    if not os.path.isdir(args.repo):
        print(f"错误: 路径不存在或不是目录: {args.repo}", file=sys.stderr)
        sys.exit(1)

    # 解析 --lang -> 扩展名集合
    alias = {"py": "python3", "py3": "python3", "python": "python3", "py2": "python3",
             "c": "cpp", "c++": "cpp", "cxx": "cpp", "golang": "go", "ts": "js",
             "javascript": "js", "typescript": "js"}
    if args.lang.strip():
        wanted = set()
        for tok in args.lang.split(","):
            tok = tok.strip().lower()
            if not tok:
                continue
            key = alias.get(tok, tok)
            if key in LANGUAGE_PROFILES:
                wanted |= LANGUAGE_PROFILES[key]["exts"]
            else:
                print(f"警告: 未知语言 '{tok}', 已忽略", file=sys.stderr)
        code_exts = wanted or set(EXT_TO_LANG.keys())
    else:
        code_exts = set(EXT_TO_LANG.keys())

    result = run(args.repo, code_exts, inspect_zips=args.inspect_zips,
                 warehouse_mode=args.warehouse, top=args.top)
    print_report(result, args.top)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print(f"\nJSON 已写入: {args.json}")


if __name__ == "__main__":
    main()
