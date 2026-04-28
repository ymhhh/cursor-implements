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

mkdir -p "$TARGET_DIR"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] Would copy:"
  echo "  from: $SRC/"
  echo "  to:   $DEST/"
  exit 0
fi

if [[ -e "$DEST" && $FORCE -ne 1 ]]; then
  echo "Target already has .cursor at: $DEST" >&2
  echo "Re-run with --force to overwrite." >&2
  exit 1
fi

rm -rf "$DEST"
mkdir -p "$DEST"

cp -R "$SRC/" "$DEST/"

# Ensure hook scripts are executable if present (best-effort).
if [[ -d "$DEST/hooks" ]]; then
  chmod +x "$DEST/hooks/"*.py 2>/dev/null || true
  chmod +x "$DEST/hooks/"*.sh 2>/dev/null || true
fi

echo "Copied .cursor to: $DEST"

