#!/usr/bin/env bash
# 在 macOS 上构建 -> dist/osu-hitmeter（可执行文件）与 dist/osu-hitmeter.app
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"

echo "==> 安装依赖"
"$PY" -m pip install --user -r requirements.txt "pyinstaller>=6" \
    "pyobjc-framework-Cocoa>=10" >/dev/null

echo "==> 构建"
"$PY" -m PyInstaller packaging/osu-hitmeter.spec \
    --noconfirm --clean --distpath dist --workpath build

echo
echo "完成: dist/osu-hitmeter.app"
ls -lh dist/
