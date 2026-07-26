#!/usr/bin/env bash
# Push storage-steward to GitHub (run once after: gh auth login)
set -euo pipefail

cd "$(dirname "$0")/.."

if ! gh auth status >/dev/null 2>&1; then
  echo "GitHub CLI is not authenticated."
  echo "Run:  gh auth login"
  echo "Then re-run this script."
  exit 1
fi

gh repo create storage-steward \
  --public \
  --source=. \
  --remote=origin \
  --description="Organize Downloads, audit disk usage, and reclaim space on macOS" \
  --push

echo ""
echo "Repository: https://github.com/$(gh api user -q .login)/storage-steward"
