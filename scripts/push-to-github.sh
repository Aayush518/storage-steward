#!/usr/bin/env bash
# Push storage-steward to GitHub via SSH
set -euo pipefail

cd "$(dirname "$0")/.."
REMOTE="${1:-git@github.com:Aayush518/storage-steward.git}"

if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "${REMOTE}"
else
  git remote add origin "${REMOTE}"
fi

ssh-add ~/.ssh/id_ed25519 2>/dev/null || true
git push -u origin main

echo ""
echo "Repository: https://github.com/Aayush518/storage-steward"
