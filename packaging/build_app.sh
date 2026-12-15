#!/usr/bin/env bash
# 把图形界面打包成 dist/CodeImaging.app（并生成 dist/CodeImaging.zip），仅限 Apple 芯片的 macOS。
# 用法（在项目根目录或任意位置执行均可）：
#   packaging/build_app.sh
#   PYTHON=python3.14 packaging/build_app.sh      # 指定带 Tk 的 Python
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"

if [ "$(uname -m)" != "arm64" ]; then
    echo "提示：当前不是 Apple 芯片，打出来的 .app 只能在同架构的 Mac 上运行。" >&2
fi
if ! "$PYTHON" -c "import tkinter" 2>/dev/null; then
    echo "错误：$PYTHON 没有 Tk，无法打包图形界面。" >&2
    echo "请指定带 Tk 的 Python，例如：PYTHON=python3.14 packaging/build_app.sh" >&2
    echo "（Homebrew 的 Python 需要另装 Tk：brew install python-tk@3.14）" >&2
    exit 1
fi

VENV=build/app-venv
[ -d "$VENV" ] || "$PYTHON" -m venv "$VENV"
"$VENV/bin/python" -m pip install -q -r requirements.txt pyinstaller

"$VENV/bin/pyinstaller" --noconfirm --windowed --name CodeImaging \
    --distpath dist --workpath build/pyinstaller --specpath build \
    --paths . \
    --collect-all customtkinter --collect-all pygments \
    --hidden-import darkdetect --hidden-import objc --hidden-import AppKit \
    --hidden-import Foundation --hidden-import Quartz --hidden-import CoreText \
    code2img_gui.py

rm -f dist/CodeImaging.zip
ditto -c -k --keepParent dist/CodeImaging.app dist/CodeImaging.zip
echo "完成：dist/CodeImaging.app（压缩包：dist/CodeImaging.zip）"
