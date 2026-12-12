#!/usr/bin/env bash
# 启用仓库内 hooks：git config core.hooksPath .githooks
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
git config core.hooksPath .githooks
chmod +x .githooks/pre-commit .githooks/pre-push .githooks/install-hooks.sh
echo "Git hooks enabled: .githooks"
