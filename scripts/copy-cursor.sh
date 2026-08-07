#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Copy this repo's .cursor/ configuration into another project.

Usage:
  scripts/copy-cursor.sh /path/to/target-project [--force] [--dry-run]

Options:
  --force    Overwrite existing files under target .cursor/
  --dry-run  Print what would be copied (no changes)

Examples:
  scripts/copy-cursor.sh ../my-new-app
  scripts/copy-cursor.sh ../my-new-app --force
  scripts/copy-cursor.sh ../my-new-app --dry-run

Notes:
  - Copies rules, hooks, skills under .cursor/
  - Skips __pycache__, *.pyc, .DS_Store
  - Makes hook / skill scripts executable
  - Go fmt pre-commit hook needs `gofmt` on PATH in the target environment
EOF
}

if [[ $# -lt 1 ]]; then
  usage
  exit 2
fi

TARGET_DIR="$1"
shift

FORCE=0
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force) FORCE=1 ;;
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

FILES=()
while IFS= read -r f; do
  [[ -n "$f" ]] && FILES+=("$f")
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

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] Would copy ${#FILES[@]} files:"
  echo "  from: $SRC/"
  echo "  to:   $DEST/"
  echo "  rules:  $RULES_N"
  echo "  hooks:  $HOOKS_N"
  echo "  skills: $SKILLS_N"
  echo "  (excluding __pycache__, *.pyc, .DS_Store)"
  exit 0
fi

mkdir -p "$TARGET_DIR"

if [[ -e "$DEST" && $FORCE -ne 1 ]]; then
  echo "Target already has .cursor at: $DEST" >&2
  echo "Re-run with --force to overwrite." >&2
  exit 1
fi

rm -rf "$DEST"
mkdir -p "$DEST"

for f in "${FILES[@]}"; do
  mkdir -p "$DEST/$(dirname "$f")"
  cp "$SRC/$f" "$DEST/$f"
done

# Ensure runnable scripts stay executable after copy (best-effort).
if [[ -d "$DEST/hooks" ]]; then
  chmod +x "$DEST/hooks/"*.py 2>/dev/null || true
  chmod +x "$DEST/hooks/"*.sh 2>/dev/null || true
fi
if [[ -d "$DEST/skills" ]]; then
  # skill engines under skills/*/scripts/
  find "$DEST/skills" -type f \( -name '*.py' -o -name '*.sh' \) -path '*/scripts/*' \
    -exec chmod +x {} + 2>/dev/null || true
fi

echo "Copied .cursor to: $DEST"
echo "  files:  ${#FILES[@]}  (rules=$RULES_N hooks=$HOOKS_N skills=$SKILLS_N)"
if [[ -f "$DEST/hooks/go-fmt-pre-commit.py" ]]; then
  echo "  note:   Go fmt pre-commit hook requires \`gofmt\` on PATH"
fi
