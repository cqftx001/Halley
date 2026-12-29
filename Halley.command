#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x .venv/bin/bagu || ! -f frontend/dist/index.html ]]; then
  echo "请先按 README.md 安装依赖并构建前端。"
  exit 1
fi
exec .venv/bin/bagu "$@"
