#!/usr/bin/env bash
# 把图形界面打包成 dist/CodeImaging.app（并生成 dist/CodeImaging.zip），仅限 Apple 芯片的 macOS。
# 用法（在项目根目录或任意位置执行均可）：
#   packaging/build_app.sh
#   PYTHON=python3.14 packaging/build_app.sh      # 指定带 Tk 的 Python
# 图标：packaging/Code2Img.icon（需要 Xcode 的 actool，没有则使用默认图标）。
# 许可证：把项目的 LICENSE（GPL-3.0）和 packaging/THIRD_PARTY_LICENSES（第三方软件许可证声明）复制进 .app。
# 版本号：取自 pyproject.toml 的 version，写入 Info.plist（访达里显示的 App 版本）。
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

# 随附许可证文件；必须放在重新签名之前。
APP=dist/CodeImaging.app
cp LICENSE packaging/THIRD_PARTY_LICENSES "$APP/Contents/Resources/"

# 版本号取自 pyproject.toml，写入 Info.plist；PyInstaller 默认写的是 0.0.0，且没有 CFBundleVersion。
VERSION=$("$PYTHON" -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
VERSION_PLIST="$APP/Contents/Info.plist"
for key in CFBundleShortVersionString CFBundleVersion; do
    /usr/libexec/PlistBuddy -c "Set :$key $VERSION" "$VERSION_PLIST" 2>/dev/null \
        || /usr/libexec/PlistBuddy -c "Add :$key string $VERSION" "$VERSION_PLIST"
done

# 编译图标（Icon Composer 的 .icon）：生成 Assets.car（含深色、色调等外观）和备用 .icns，
# 写进 .app 并更新 Info.plist。没有 Xcode 的 actool 时跳过，使用 PyInstaller 的默认图标。
ICON=packaging/Code2Img.icon
ICON_NAME=Code2Img
ICON_OUT=build/icon
if [ -d "$ICON" ] && xcrun --find actool >/dev/null 2>&1; then
    rm -rf "$ICON_OUT" && mkdir -p "$ICON_OUT"
    xcrun actool "$ICON" --compile "$ICON_OUT" \
        --output-format human-readable-text --notices --warnings --errors \
        --output-partial-info-plist "$ICON_OUT/partial.plist" \
        --app-icon "$ICON_NAME" --include-all-app-icons \
        --enable-on-demand-resources NO --development-region en \
        --target-device mac --platform macosx --minimum-deployment-target 26.0
    cp "$ICON_OUT/Assets.car" "$ICON_OUT/$ICON_NAME.icns" "$APP/Contents/Resources/"
    rm -f "$APP/Contents/Resources/icon-windowed.icns"
    PLIST="$APP/Contents/Info.plist"
    for key in CFBundleIconFile CFBundleIconName; do
        /usr/libexec/PlistBuddy -c "Set :$key $ICON_NAME" "$PLIST" 2>/dev/null \
            || /usr/libexec/PlistBuddy -c "Add :$key string $ICON_NAME" "$PLIST"
    done
else
    echo "提示：没有找到 $ICON 或 Xcode 的 actool，跳过图标，使用默认图标。" >&2
fi

# .app 内容被修改过（许可证文件、图标），重新做 ad-hoc 签名并验签。
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

rm -f dist/CodeImaging.zip
# --norsrc：不把扩展属性（如系统自动加的 com.apple.provenance）存成 ._ 文件，否则 zip 里会多出近一倍的 ._ 条目。
ditto -c -k --norsrc --keepParent dist/CodeImaging.app dist/CodeImaging.zip
echo "完成：dist/CodeImaging.app（压缩包：dist/CodeImaging.zip）"
