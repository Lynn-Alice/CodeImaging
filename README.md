# CodeImaging

把代码一键变成 **Xcode 风格** 的高清图片，方便直接粘贴进 Word、PPT 或实验报告。

- 语法高亮配色取自 Xcode（亮色 / 暗色两套主题）
- 直接调用 macOS 系统字体（SF Mono / SF Pro），借助 CoreText 渲染，文字边缘清晰
- 超采样 + LANCZOS 缩放，输出清晰度可调
- 圆角、细边框、透明四角，并写入 dpi 与 ICC 颜色配置，放进文档后大小和颜色都正常
- 提供命令行和图形界面两种使用方式，图形界面基于 tkinter 和 [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)，深色 / 浅色模式跟随系统

## 环境要求

| 项目 | 要求 |
| --- | --- |
| 操作系统 | **macOS**（依赖 CoreText / Quartz，不支持 Windows 与 Linux）；打包好的 App 仅支持 Apple 芯片 |
| Python | 已在 3.14.3 上测试；依赖的最新版本（Pillow 13、PyObjC 13.1）要求 3.11 及以上 |
| 图形界面 | 需要带 Tk 的 Python（python.org 安装包或 `brew install python-tk@3.14`，版本号与所用 Python 一致） |

## 安装

### 作为命令行工具安装（推荐）

用 [pipx](https://pipx.pypa.io) 或 [uv](https://docs.astral.sh/uv/) 安装，会自动建一个独立的环境，并把 `code2img` 命令放进 PATH，装完在任意目录都能直接用：

```bash
pipx install git+https://github.com/Lynn-Alice/CodeImaging.git
# 或
uv tool install git+https://github.com/Lynn-Alice/CodeImaging.git
```

### 从源码运行 / 参与开发

```bash
git clone https://github.com/Lynn-Alice/CodeImaging.git
cd CodeImaging

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt     # 命令行和图形界面需要的全部依赖
pip install -e .                    # 可选：可编辑安装，得到 code2img 命令，改了代码立即生效
```

不做可编辑安装也可以直接运行 `python code2img.py`、`python code2img_gui.py`。

> 通过 pipx / uv 安装的只有命令行工具；图形界面不随安装包提供，需要从源码运行（或使用打包好的 .app）。

## 使用

### 图形界面

**方式一：下载打包好的 App（推荐，不需要装 Python 和依赖）**

仅支持 Apple 芯片（M 系列）的 Mac。下载 `CodeImaging.zip`，解压后把 `CodeImaging.app` 拖进「应用程序」即可。

首次打开时 macOS 会提示无法验证开发者（App 没有 Apple 开发者签名）：打开「系统设置 → 隐私与安全性」，在页面下方点击「仍要打开」，之后就可以正常使用。

**方式二：从源码运行**

```bash
python code2img_gui.py     # 先按上面「从源码运行」装好依赖
```

**自己打包 App：**

```bash
PYTHON=python3.14 packaging/build_app.sh     # 需要带 Tk 的 Python；产物在 dist/ 下
```

打包时会用 Xcode 的 `actool` 把 `packaging/Code2Img.icon` 编译成 App 图标（需要已安装 Xcode）；找不到图标或 `actool` 时跳过这一步，使用默认图标。

打包时还会把项目的 `LICENSE` 和 `packaging/THIRD_PARTY_LICENSES`（第三方软件的许可证声明）复制进 `.app` 的 `Contents/Resources/`。

1. 把代码粘贴进左侧的输入区，在右侧设置面板填写文件名（语言默认按文件名自动识别）。
2. 按需调整右侧的主题、字重、加厚、标题样式、输出像素、超采样、文档字号等选项。
3. 点击「预览」「复制图片」或「保存为 PNG」，操作结果会显示在窗口左下角的状态栏里。

界面会跟随系统的深色 / 浅色模式自动切换。

### 命令行

默认参数和图形界面完全一致，只写想改的就行。

```bash
# 一行设好参数，回车后直接粘贴代码，按 Ctrl-D 结束；图片会复制到剪贴板，去 Word 里粘贴即可
code2img -n Main.java -t dark

# 配合管道：把剪贴板里的代码直接转成图片，再放回剪贴板
pbpaste | code2img -n Main.java

# 同时保存成文件（有 -o 时不再默认复制，想要两者都做就再加 -c）
pbpaste | code2img -n Main.java -o Main.png

# 文件用法：在源文件旁生成同名 .png
code2img Main.java

# 暗色主题，指定语言和输出路径
code2img demo.txt -l python -t dark -o demo.png

# 不显示行号和文件名，输出 10 百万像素
code2img Main.java --no-lines --no-title --mp 10
```

常用参数：

| 参数 | 说明 | 默认值 |
| --- | --- | --- |
| `file` | 代码文件路径；省略或写 `-` 则从标准输入读取（粘贴或管道） | 标准输入 |
| `-n, --name` | 图片中显示的文件名 | 原文件名；标准输入时为 `Main.java` |
| `-l, --lang` | 语言，如 `python` / `java` / `swift` | 按扩展名猜测 |
| `-t, --theme` | `light` 或 `dark` | `light` |
| `-s, --size` | 文档里的字号（pt），只影响图片在文档中的大小 | `11` |
| `--mp` | 输出总像素数（百万像素），上限 20 | `12` |
| `--ss` | 超采样倍数 `1`~`4`，`1` 表示关闭 | `2` |
| `-w, --weight` | 字重：`regular` / `medium` / `semibold` | `medium` |
| `--boost` | 额外加厚：`0` 无 / `1` 轻 / `2` 中 | `1` |
| `--title-style` | `corner` 左上角小标签 / `bar` 顶部标题栏 | `corner` |
| `--dots` | 顶部标题栏左侧显示三个小圆点 | 关 |
| `--no-title` | 不显示文件名 | 关 |
| `--no-lines` | 不显示行号 | 关 |
| `-o, --out` | 输出图片路径 | 文件输入时为同名 `.png`；标准输入时复制到剪贴板 |
| `-c, --copy` | 把图片复制到剪贴板（单独使用时不保存文件，和 `-o` 一起用则两者都做） | 关 |
| `--open` | 生成后用系统「预览」打开 | 关 |
| `-q, --quiet` | 安静模式：只在出错时输出 | 关 |

完整参数可运行 `code2img -h` 查看。

## 项目结构

```text
CodeImaging/
├── code2img.py        # 核心渲染逻辑 + 命令行入口
├── code2img_gui.py    # CustomTkinter 图形界面（复用 code2img 的渲染函数）
├── packaging/
│   ├── build_app.sh   # 把图形界面打包成 .app（PyInstaller），并编译、写入图标
│   ├── THIRD_PARTY_LICENSES  # .app 随附的第三方软件许可证声明
│   └── Code2Img.icon/ # App 图标（Icon Composer 工程）
├── pyproject.toml     # 打包配置（命令行工具 code2img）
├── requirements.txt   # 运行依赖
├── LICENSE            # GPL-3.0 许可证全文
├── .gitignore
└── README.md
```

## 常见问题

**启动时提示「缺少 PyObjC」？**
执行 `pip install -r requirements.txt`，并确认当前终端或 PyCharm 使用的是安装了依赖的那个虚拟环境。

**提示「内存不够，创建不了这么大的画布」？**
降低 `--mp`（输出像素）或 `--ss`（超采样倍数）。图片过大时程序也会自动降低超采样倍数。

**图片放进 Word 后太大或太小？**
调整 `--size`（文档字号）。图片已写入 dpi 信息，字号越大，图片在文档里显示得越大，清晰度不受影响。

## 许可证

本项目采用 [GNU 通用公共许可证第 3 版（GPL-3.0）](LICENSE)。

打包出的 `CodeImaging.app` 还包含 Python、Tcl/Tk、Pillow 等第三方软件，它们的许可证见 [`packaging/THIRD_PARTY_LICENSES`](packaging/THIRD_PARTY_LICENSES)。

Copyright (C) 2026 Lynn-Alice
