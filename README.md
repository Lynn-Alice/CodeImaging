# CodeImaging

**中文** | [English](README.en.md)

**CodeImaging** · 把代码一键渲染成 Xcode 风格的高清图片

<p align="center">
  <img src="assets/icon.png" alt="CodeImaging 图标" width="128">
</p>

方便直接粘贴进 Word、PPT 或实验报告。项目直接调用 macOS 系统字体（SF Mono / SF Pro），通过 CoreText 渲染，文字边缘清晰；输出清晰度以「输出像素（MP）」为唯一指标，可自由调节；提供命令行工具 `code2img` 和图形界面 `CodeImaging.app` 两种使用方式。

> **使用流程：** 粘贴代码 → 语法高亮 → 渲染 → 复制或保存

<p align="center">
  <img src="assets/gui.png" alt="CodeImaging 主界面" width="800">
</p>

生成效果示例：

<p align="center">
  <img src="assets/hello.png" alt="CodeImaging 生成的代码图片示例" width="640">
</p>

本项目是个人开发的工具型项目，仅支持 macOS。项目与 App 的名称是 CodeImaging，命令行工具的命令名是 `code2img`。

## 核心内容

| 模块 | 内容 |
| --- | --- |
| 语法高亮 | 使用 Pygments 词法分析，内置亮色和暗色两套 Xcode 风格配色 |
| 渲染 | 通过 PyObjC 调用 CoreText / Quartz 绘制，直接向系统索取 SF Mono（代码）和 SF Pro（标题），不依赖字体文件 |
| 清晰度 | 以输出像素（MP）为唯一指标；先按超采样倍数渲染大图，再用 LANCZOS 缩回目标大小 |
| 输出 | 圆角、透明四角、细边框，并写入 dpi 与 ICC 颜色配置，放进文档后大小和颜色都正常 |
| 可调项 | 主题、文档字号、字重、额外加厚、标题样式、行号、标题栏小圆点、输出像素、超采样倍数 |
| 命令行 | 一行设好参数，粘贴代码或接管道即可出图；支持标准输入、复制到剪贴板、用系统「预览」打开、安静模式 |
| 图形界面 | 基于 tkinter 和 [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)，左侧输入代码、右侧调整设置，支持预览、复制图片、保存为 PNG，深色 / 浅色模式跟随系统 |
| 打包 | 用 PyInstaller 把图形界面打包成不依赖 Python 的 `CodeImaging.app`（仅 Apple 芯片） |

程序完全在本机运行，代码中没有任何联网功能。

## 环境要求

| 项目 | 要求 | 验证情况 |
| --- | --- | --- |
| 操作系统 | **macOS**（依赖 CoreText / Quartz，不支持 Windows 与 Linux） | 仅在 macOS 27.3（Apple 芯片）上验证；更早的系统未测试，`.app` 也没有声明最低系统版本 |
| Python | 3.11 及以上（依赖的最新版本 Pillow 13、PyObjC 13.1 的要求） | 仅在 3.14.3 上测试 |
| 图形界面（从源码运行） | 带 Tk 的 Python（python.org 安装包，或 `brew install python-tk@3.14`，版本号与所用 Python 一致） | Python 3.14.3 + Tk 9.0.3 + CustomTkinter 6.0.0 |
| 打包好的 App | 不需要 Python；仅支持 Apple 芯片（M 系列） | 在本机构建并验收 |

## 快速开始

三种方式按需选择：想要窗口，用 App；想在终端里使用，装命令行工具；想改代码，从源码运行。

### 1. 下载 App（图形界面，推荐）

仅支持 Apple 芯片（M 系列）的 Mac。在 [Releases](https://github.com/Lynn-Alice/CodeImaging/releases) 页面下载 `CodeImaging.zip`，解压后把 `CodeImaging.app` 拖进「应用程序」即可，不需要安装 Python 和依赖。

> 首次打开时 macOS 会提示无法验证开发者（App 没有 Apple 开发者签名）：打开「系统设置 → 隐私与安全性」，在页面下方点击「仍要打开」，之后就可以正常使用。

### 2. 安装命令行工具

用 [pipx](https://pipx.pypa.io) 或 [uv](https://docs.astral.sh/uv/) 安装，会自动建一个独立的环境，并把 `code2img` 命令放进 PATH，装完在任意目录都能直接用。

使用 pipx：

~~~bash
pipx install git+https://github.com/Lynn-Alice/CodeImaging.git
~~~

或者使用 uv：

~~~bash
uv tool install git+https://github.com/Lynn-Alice/CodeImaging.git
~~~

升级与卸载：

~~~bash
pipx upgrade code2img
pipx uninstall code2img
~~~

使用 uv 的对应命令是 `uv tool upgrade code2img` 和 `uv tool uninstall code2img`。

> 通过 pipx / uv 安装的只有命令行工具，图形界面不随安装包提供。本项目暂未发布到 PyPI，而 PyPI 上已有一个同名的 `code2img`，那是另一个项目，**请不要使用 `pip install code2img` 安装**。

### 3. 从源码运行 / 参与开发

~~~bash
git clone https://github.com/Lynn-Alice/CodeImaging.git
cd CodeImaging

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
~~~

`requirements.txt` 包含命令行和图形界面需要的全部依赖。最后一行的可编辑安装是可选的，会得到 `code2img` 命令，改了代码立即生效；不做可编辑安装也可以直接运行 `python code2img.py`、`python code2img_gui.py`。

## 使用

### 图形界面

1. 把代码粘贴进左侧的输入区，在右侧设置面板填写文件名（语言默认按文件名自动识别）。
2. 按需调整右侧的主题、字重、加厚、标题样式、输出像素、超采样、文档字号等选项。
3. 点击「预览」「复制图片」或「保存为 PNG」，操作结果会显示在窗口左下角的状态栏里。

界面会跟随系统的深色 / 浅色模式自动切换。从源码运行图形界面的命令是：

~~~bash
python code2img_gui.py
~~~

### 命令行

默认参数和图形界面完全一致，只写想改的就行。

一行设好参数，回车后直接粘贴代码，按 Ctrl-D 结束；图片会复制到剪贴板，去 Word 里粘贴即可：

~~~bash
code2img -n Main.java -t dark
~~~

配合管道：把剪贴板里的代码直接转成图片，再放回剪贴板：

~~~bash
pbpaste | code2img -n Main.java
~~~

同时保存成文件（有 `-o` 时不再默认复制，想要两者都做就再加 `-c`）：

~~~bash
pbpaste | code2img -n Main.java -o Main.png
~~~

文件用法，在源文件旁生成同名 `.png`：

~~~bash
code2img Main.java
~~~

暗色主题，指定语言和输出路径：

~~~bash
code2img demo.txt -l python -t dark -o demo.png
~~~

不显示行号和文件名，输出 10 MP：

~~~bash
code2img Main.java --no-lines --no-title --mp 10
~~~

常用参数：

| 参数 | 说明 | 默认值 |
| --- | --- | --- |
| `file` | 代码文件路径；省略或写 `-` 则从标准输入读取（粘贴或管道） | 标准输入 |
| `-n, --name` | 图片中显示的文件名 | 原文件名；标准输入时为 `Main.java` |
| `-l, --lang` | 语言，如 `python` / `java` / `swift` | 按扩展名猜测 |
| `-t, --theme` | `light` 或 `dark` | `light` |
| `-s, --size` | 文档里的字号（pt），只影响图片在文档中的大小 | `11` |
| `--mp` | 输出总像素数（MP），上限 20 | `12` |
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

## 渲染原理

1. 用 Pygments 把代码切成 token，按行整理成（文字、颜色、是否加粗）片段。
2. 以文档字号为单位计算版面，得到画布大小，再按目标 MP 反推每 pt 对应的像素数。
3. 超采样倍数受 100 MP 的画布上限限制，超过时自动下调。
4. 在 CoreGraphics 位图上下文中绘制背景、标题、行号和代码，字体由系统提供。
5. 交给 Pillow，必要时用 LANCZOS 缩回目标大小，再生成圆角、透明四角和细边框。
6. 保存 PNG 时按画面比例写入 dpi 和 ICC 颜色配置。

输出清晰度由「输出像素（MP）」决定；文档字号只决定图片放进文档后显示得多大。

## 自己打包 App

~~~bash
PYTHON=python3.14 packaging/build_app.sh
~~~

需要带 Tk 的 Python；产物（`CodeImaging.app` 和 `CodeImaging.zip`）在 `dist/` 下。

打包时会用 Xcode 的 `actool` 把 `packaging/Code2Img.icon` 编译成 App 图标（需要已安装 Xcode）；找不到图标或 `actool` 时跳过这一步，使用默认图标。

打包时还会把项目的 `LICENSE` 和 `packaging/THIRD_PARTY_LICENSES`（第三方软件的许可证声明）复制进 `.app` 的 `Contents/Resources/`，并做 ad-hoc 重新签名（不是 Apple 开发者签名）。

## 项目结构

~~~text
CodeImaging/
├── assets/
│   ├── icon.png       # README 用的 App 图标
│   ├── gui.png        # README 用的图形界面截图
│   └── hello.png      # README 用的生成效果示例图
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
├── README.md          # 中文说明
└── README.en.md       # English README
~~~

## 局限性与注意事项

1. **仅支持 macOS：** 渲染依赖 CoreText / Quartz，不支持 Windows 和 Linux。
2. **App 没有 Apple 签名：** 首次打开需要在「隐私与安全性」里手动允许；App 仅支持 Apple 芯片，也没有声明最低系统版本。
3. **图形界面渲染会卡住窗口：** 渲染在主线程中同步执行，渲染大图时窗口会暂时无响应。
4. **内存占用较大：** 默认设置会先渲染约 48 MP 的大图再缩小，占用的内存没有做过精确测量；图片过大时程序会自动降低超采样倍数。
5. **一次只处理一段代码或一个文件：** 暂不支持批量转换。
6. **没有自动化测试：** 功能由开发者在本机人工验收，未覆盖的环境和用法请自行确认。
7. **配色是近似还原：** 亮色配色取自 Xcode 截屏，暗色配色参考 Xcode 默认暗色，不保证与 Xcode 完全一致。

## 常见问题

**启动时提示「缺少 PyObjC」？**
执行 `pip install -r requirements.txt`，并确认当前终端或 PyCharm 使用的是安装了依赖的那个虚拟环境。

**提示「内存不够，创建不了这么大的画布」？**
降低 `--mp`（输出像素）或 `--ss`（超采样倍数）。图片过大时程序也会自动降低超采样倍数。

**图片放进 Word 后太大或太小？**
调整 `--size`（文档字号）。图片已写入 dpi 信息，字号越大，图片在文档里显示得越大，清晰度不受影响。

## 声明与致谢

本项目为独立项目，与 Apple Inc. 没有关联，也未获得其背书。Xcode、macOS、SF Mono、SF Pro 等是 Apple Inc. 的商标或产品，本项目不分发任何 Apple 字体，只在运行时调用系统自带的字体。

感谢以下开源项目：[Pygments](https://pygments.org)（语法高亮）、[Pillow](https://python-pillow.org)（图像处理）、[PyObjC](https://pyobjc.readthedocs.io)（调用 macOS 系统接口）、[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)（图形界面）和 [PyInstaller](https://pyinstaller.org)（打包 App）。

## 许可证

本项目采用 [GNU 通用公共许可证第 3 版（GPL-3.0）](LICENSE)，本程序不提供任何担保。

打包出的 `CodeImaging.app` 还包含 Python、Tcl/Tk、Pillow 等第三方软件，它们的许可证见 [`packaging/THIRD_PARTY_LICENSES`](packaging/THIRD_PARTY_LICENSES)。

Copyright (C) 2026 Lynn-Alice
