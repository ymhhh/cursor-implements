#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Copy this repo's .cursor/ configuration into another project.

Usage:
  scripts/copy-cursor.sh /path/to/target-project [options]

Options:
  --force         Replace existing target .cursor/ (wipe then copy)
  --merge         Merge into existing .cursor/ (overwrite files that exist in source)
  --skip-go-fmt   Do not install the Go fmt pre-commit hook
  --dry-run       Print what would be copied (no changes)
  -h, --help      Show this help

Examples:
  scripts/copy-cursor.sh ../my-new-app
  scripts/copy-cursor.sh ../my-new-app --force
  scripts/copy-cursor.sh ../my-new-app --merge --skip-go-fmt
  scripts/copy-cursor.sh ../my-new-app --dry-run

Notes:
  - Copies rules, hooks, skills under .cursor/
  - Also copies AGENTS.md / VERSION / CHANGELOG.md / templates/ when present
  - Skips __pycache__, *.pyc, .DS_Store
  - Makes hook / skill scripts executable
  - Go fmt pre-commit hook needs `gofmt` on PATH (omit with --skip-go-fmt)
EOF
}

if [[ $# -lt 1 ]]; then
  usage
  exit 2
fi

TARGET_DIR="$1"
shift

FORCE=0
MERGE=0
DRY_RUN=0
SKIP_GO_FMT=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force) FORCE=1 ;;
    --merge) MERGE=1 ;;
    --skip-go-fmt) SKIP_GO_FMT=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 2
      ;;
  esac
  shift
done

if [[ $FORCE -eq 1 && $MERGE -eq 1 ]]; then
  echo "Use only one of --force or --merge." >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC="$REPO_ROOT/.cursor"
DEST="$TARGET_DIR/.cursor"

if [[ ! -d "$SRC" ]]; then
  echo "Source .cursor directory not found at: $SRC" >&2
  exit 1
fi

# Collect source files while skipping local junk that should not ship.
# Paths are relative to $SRC (no leading ./).
collect_files() {
  (
    cd "$SRC"
    find . -type f \
      ! -path '*/__pycache__/*' \
      ! -name '*.pyc' \
      ! -name '*.pyo' \
      ! -name '.DS_Store' \
      | sed 's|^\./||' \
      | sort
  )
}

should_skip_file() {
  local f="$1"
  if [[ $SKIP_GO_FMT -eq 1 ]]; then
    case "$f" in
      hooks/go-fmt-pre-commit.py) return 0 ;;
    esac
  fi
  return 1
}

FILES=()
while IFS= read -r f; do
  [[ -n "$f" ]] || continue
  if should_skip_file "$f"; then
    continue
  fi
  FILES+=("$f")
done < <(collect_files)

if [[ ${#FILES[@]} -eq 0 ]]; then
  echo "No files found under: $SRC" >&2
  exit 1
fi

count_prefix() {
  local prefix="$1"
  local n=0
  local f
  for f in "${FILES[@]}"; do
    [[ "$f" == "$prefix"* ]] && n=$((n + 1))
  done
  echo "$n"
}

RULES_N="$(count_prefix "rules/")"
HOOKS_N="$(count_prefix "hooks/")"
SKILLS_N="$(count_prefix "skills/")"

# Extra root assets that travel with the kit (optional).
EXTRA_ROOT_FILES=(AGENTS.md VERSION CHANGELOG.md)
EXTRA_DIRS=(templates)

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] Would copy ${#FILES[@]} .cursor files:"
  echo "  from: $SRC/"
  echo "  to:   $DEST/"
  echo "  mode: $([[ $MERGE -eq 1 ]] && echo merge || echo replace)"
  echo "  rules:  $RULES_N"
  echo "  hooks:  $HOOKS_N"
  echo "  skills: $SKILLS_N"
  echo "  skip-go-fmt: $SKIP_GO_FMT"
  echo "  (excluding __pycache__, *.pyc, .DS_Store)"
  for f in "${EXTRA_ROOT_FILES[@]}"; do
    [[ -f "$REPO_ROOT/$f" ]] && echo "  + root: $f"
  done
  for d in "${EXTRA_DIRS[@]}"; do
    [[ -d "$REPO_ROOT/$d" ]] && echo "  + dir:  $d/"
  done
  exit 0
fi

mkdir -p "$TARGET_DIR"

if [[ -e "$DEST" ]]; then
  if [[ $MERGE -eq 1 ]]; then
    :
  elif [[ $FORCE -eq 1 ]]; then
    echo "Warning: replacing existing .cursor at: $DEST" >&2
    rm -rf "$DEST"
    mkdir -p "$DEST"
  else
    echo "Target already has .cursor at: $DEST" >&2
    echo "Re-run with --force (replace) or --merge (overwrite files)." >&2
    exit 1
  fi
else
  mkdir -p "$DEST"
fi

for f in "${FILES[@]}"; do
  mkdir -p "$DEST/$(dirname "$f")"
  cp "$SRC/$f" "$DEST/$f"
done

# When skipping Go fmt, strip that hook entry from copied hooks.json if present.
if [[ $SKIP_GO_FMT -eq 1 && -f "$DEST/hooks.json" ]]; then
  python3 - "$DEST/hooks.json" <<'PY'
import json, sys
path = sys.argv[1]
with open(path, encoding="utf-8") as f:
    data = json.load(f)
hooks = data.get("hooks") or {}
shell = hooks.get("beforeShellExecution") or []
filtered = []
for h in shell:
    cmd = (h.get("command") or "") if isinstance(h, dict) else ""
    if "go-fmt-pre-commit" in cmd:
        continue
    filtered.append(h)
hooks["beforeShellExecution"] = filtered
data["hooks"] = hooks
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
    f.write("\n")
PY
fi

# Ensure runnable scripts stay executable after copy (best-effort).
if [[ -d "$DEST/hooks" ]]; then
  chmod +x "$DEST/hooks/"*.py 2>/dev/null || true
  chmod +x "$DEST/hooks/"*.sh 2>/dev/null || true
fi
if [[ -d "$DEST/skills" ]]; then
  find "$DEST/skills" -type f \( -name '*.py' -o -name '*.sh' \) -path '*/scripts/*' \
    -exec chmod +x {} + 2>/dev/null || true
fi

# Copy kit entrypoints / templates alongside .cursor/
for f in "${EXTRA_ROOT_FILES[@]}"; do
  if [[ -f "$REPO_ROOT/$f" ]]; then
    cp "$REPO_ROOT/$f" "$TARGET_DIR/$f"
  fi
done
for d in "${EXTRA_DIRS[@]}"; do
  if [[ -d "$REPO_ROOT/$d" ]]; then
    mkdir -p "$TARGET_DIR/$d"
    # shellcheck disable=SC2086
    find "$REPO_ROOT/$d" -type f ! -name '.DS_Store' -print0 \
      | while IFS= read -r -d '' src; do
          rel="${src#"$REPO_ROOT/$d/"}"
          mkdir -p "$TARGET_DIR/$d/$(dirname "$rel")"
          cp "$src" "$TARGET_DIR/$d/$rel"
        done
  fi
done

echo "Copied .cursor to: $DEST"
echo "  files:  ${#FILES[@]}  (rules=$RULES_N hooks=$HOOKS_N skills=$SKILLS_N)"
echo "  mode:   $([[ $MERGE -eq 1 ]] && echo merge || echo replace)"
if [[ $SKIP_GO_FMT -eq 1 ]]; then
  echo "  note:   Go fmt pre-commit hook skipped"
elif [[ -f "$DEST/hooks/go-fmt-pre-commit.py" ]]; then
  echo "  note:   Go fmt pre-commit hook requires \`gofmt\` on PATH (optional; use --skip-go-fmt)"
fi
