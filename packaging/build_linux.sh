#!/usr/bin/env bash
# 在 Linux 上构建单文件可执行程序 -> dist/osu-hitmeter
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"

echo "==> 安装依赖"
"$PY" -m pip install --user -r requirements.txt "pyinstaller>=6" >/dev/null

echo "==> 构建"
"$PY" -m PyInstaller packaging/osu-hitmeter.spec \
    --noconfirm --clean --distpath dist --workpath build

echo
if [ -n "${PACKAGE_NAME:-}" ]; then
    mv -f dist/osu-hitmeter "dist/$PACKAGE_NAME"
    echo "完成: dist/$PACKAGE_NAME"
else
    echo "完成: dist/osu-hitmeter"
fi
ls -lh dist/
