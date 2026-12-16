# CodeImaging

[中文](README.md) | **English**

**CodeImaging** · Render code as high-resolution, Xcode-style images in one step

Made for pasting code straight into Word, PowerPoint or lab reports. The project uses the macOS system fonts (SF Mono / SF Pro) and renders through CoreText, so text edges stay crisp. Output sharpness is controlled by a single metric, the output size in megapixels (MP). It comes as a command-line tool, `code2img`, and a graphical app, `CodeImaging.app`.

> **Workflow:** paste code → syntax highlighting → render → copy or save

This is a personal utility project and supports macOS only. The project and the app are named CodeImaging; the command-line command is `code2img`.

## Features

| Module | Description |
| --- | --- |
| Syntax highlighting | Pygments lexers, with built-in light and dark Xcode-style color themes |
| Rendering | Drawn with CoreText / Quartz through PyObjC; SF Mono (code) and SF Pro (title) are requested from the system, so no font files are needed |
| Sharpness | Output size in MP is the only metric; the image is first rendered at a supersampling factor, then scaled down to the target size with LANCZOS |
| Output | Rounded corners, transparent corner pixels and a thin border; dpi and ICC color profile are embedded, so size and color look right once placed in a document |
| Options | Theme, document font size, font weight, extra boldness, title style, line numbers, title-bar dots, output MP, supersampling factor |
| Command line | Set the options in one line, then paste code or pipe it in; supports standard input, copying to the clipboard, opening in the system Preview app, and quiet mode |
| Graphical app | Built with tkinter and [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter): code input on the left, settings on the right; preview, copy image, save as PNG; follows the system light / dark mode |
| Packaging | PyInstaller bundles the app into `CodeImaging.app`, which does not need Python (Apple silicon only) |

The program runs entirely on your Mac, and its code contains no networking features.

## Requirements

| Item | Requirement | Verified |
| --- | --- | --- |
| Operating system | **macOS** (relies on CoreText / Quartz; Windows and Linux are not supported) | Verified only on macOS 27.3 (Apple silicon); earlier versions are untested, and the `.app` does not declare a minimum system version |
| Python | 3.11 or later (required by the latest Pillow 13 and PyObjC 13.1) | Tested only on 3.14.3 |
| GUI (running from source) | A Python with Tk (the python.org installer, or `brew install python-tk@3.14`, matching your Python version) | Python 3.14.3 + Tk 9.0.3 + CustomTkinter 6.0.0 |
| Packaged app | No Python needed; Apple silicon (M-series) only | Built and accepted on the developer's Mac |

## Quick Start

Pick whichever fits: use the app if you want a window, install the command-line tool if you work in the terminal, or run from source if you want to change the code.

### 1. Download the app (graphical, recommended)

Apple silicon (M-series) Macs only. Download `CodeImaging.zip` from the [Releases](https://github.com/Lynn-Alice/CodeImaging/releases) page, unzip it, and drag `CodeImaging.app` into Applications. You do not need to install Python or any dependencies.

> On first launch, macOS warns that it cannot verify the developer, because the app is not signed with an Apple Developer ID. Open "System Settings → Privacy & Security", scroll down and click "Open Anyway". After that it opens normally.

### 2. Install the command-line tool

Install with [pipx](https://pipx.pypa.io) or [uv](https://docs.astral.sh/uv/). Either one creates an isolated environment and puts the `code2img` command on your PATH, so it works from any directory.

With pipx:

~~~bash
pipx install git+https://github.com/Lynn-Alice/CodeImaging.git
~~~

Or with uv:

~~~bash
uv tool install git+https://github.com/Lynn-Alice/CodeImaging.git
~~~

Upgrade and uninstall:

~~~bash
pipx upgrade code2img
pipx uninstall code2img
~~~

With uv, the equivalent commands are `uv tool upgrade code2img` and `uv tool uninstall code2img`.

> pipx / uv install the command-line tool only; the graphical app is not part of the package. This project is not published on PyPI, and PyPI already has an unrelated project named `code2img`, so **do not install it with `pip install code2img`**.

### 3. Run from source / contribute

~~~bash
git clone https://github.com/Lynn-Alice/CodeImaging.git
cd CodeImaging

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
~~~

`requirements.txt` contains every dependency needed by both the command line and the GUI. The last line, an editable install, is optional: it gives you the `code2img` command, and code changes take effect immediately. Without it you can still run `python code2img.py` and `python code2img_gui.py` directly.

## Usage

### Graphical app

1. Paste your code into the input area on the left, and enter a file name in the settings panel on the right (the language is detected from the file name by default).
2. Adjust the theme, font weight, boldness, title style, output MP, supersampling, document font size and other options on the right.
3. Click "Preview", "Copy image" or "Save as PNG". The result is shown in the status bar at the bottom left of the window.

The interface follows the system light / dark mode automatically. To run the GUI from source:

~~~bash
python code2img_gui.py
~~~

### Command line

The defaults are identical to the graphical app, so you only need to write what you want to change.

Set the options in one line, press Enter, paste your code, and finish with Ctrl-D. The image is copied to the clipboard, ready to paste into Word:

~~~bash
code2img -n Main.java -t dark
~~~

With a pipe: turn the code on the clipboard into an image and put it back on the clipboard:

~~~bash
pbpaste | code2img -n Main.java
~~~

Also save to a file (when `-o` is given the image is no longer copied by default; add `-c` to do both):

~~~bash
pbpaste | code2img -n Main.java -o Main.png
~~~

With a file: writes a `.png` with the same name next to the source file:

~~~bash
code2img Main.java
~~~

Dark theme, with the language and output path specified:

~~~bash
code2img demo.txt -l python -t dark -o demo.png
~~~

Hide line numbers and the file name, and output 10 MP:

~~~bash
code2img Main.java --no-lines --no-title --mp 10
~~~

Common options:

| Option | Description | Default |
| --- | --- | --- |
| `file` | Path to the code file; omit it or write `-` to read from standard input (paste or pipe) | standard input |
| `-n, --name` | File name shown in the image | the original file name; `Main.java` for standard input |
| `-l, --lang` | Language, such as `python` / `java` / `swift` | guessed from the extension |
| `-t, --theme` | `light` or `dark` | `light` |
| `-s, --size` | Font size in the document (pt); only affects how large the image appears in the document | `11` |
| `--mp` | Total output size in MP, up to 20 | `12` |
| `--ss` | Supersampling factor `1`–`4`; `1` turns it off | `2` |
| `-w, --weight` | Font weight: `regular` / `medium` / `semibold` | `medium` |
| `--boost` | Extra boldness: `0` none / `1` light / `2` medium | `1` |
| `--title-style` | `corner` small label in the top-left / `bar` title bar at the top | `corner` |
| `--dots` | Show three dots on the left of the title bar | off |
| `--no-title` | Do not show the file name | off |
| `--no-lines` | Do not show line numbers | off |
| `-o, --out` | Output image path | a `.png` with the same name for file input; copied to the clipboard for standard input |
| `-c, --copy` | Copy the image to the clipboard (used alone, no file is saved; combined with `-o`, both happen) | off |
| `--open` | Open the result in the system Preview app | off |
| `-q, --quiet` | Quiet mode: only print errors | off |

Run `code2img -h` for the full list of options.

## How It Works

1. Pygments splits the code into tokens, which are grouped by line into (text, color, bold) segments.
2. The layout is computed in units of the document font size to get the canvas size, then the number of pixels per point is derived from the target MP.
3. The supersampling factor is limited by a 100 MP canvas cap and is lowered automatically when it would exceed that.
4. The background, title, line numbers and code are drawn in a CoreGraphics bitmap context, using fonts supplied by the system.
5. The result is handed to Pillow, scaled down with LANCZOS when needed, and given rounded corners, transparent corner pixels and a thin border.
6. When saving the PNG, the dpi and ICC color profile are written according to the image scale.

Sharpness is determined by the output size in MP; the document font size only decides how large the image appears once placed in a document.

## Building the App Yourself

~~~bash
PYTHON=python3.14 packaging/build_app.sh
~~~

This needs a Python with Tk. The products, `CodeImaging.app` and `CodeImaging.zip`, are written to `dist/`.

The build uses Xcode's `actool` to compile `packaging/Code2Img.icon` into the app icon (Xcode must be installed); if the icon or `actool` is missing, this step is skipped and the default icon is used.

The build also copies the project's `LICENSE` and `packaging/THIRD_PARTY_LICENSES` (license notices for third-party software) into the app's `Contents/Resources/`, and re-signs the app with an ad-hoc signature (not an Apple Developer ID).

## Project Structure

~~~text
CodeImaging/
├── code2img.py        # Core rendering logic + command-line entry point
├── code2img_gui.py    # CustomTkinter GUI (reuses the rendering functions of code2img)
├── packaging/
│   ├── build_app.sh   # Bundles the GUI into a .app (PyInstaller), compiles and installs the icon
│   ├── THIRD_PARTY_LICENSES  # License notices for third-party software shipped in the .app
│   └── Code2Img.icon/ # App icon (Icon Composer project)
├── pyproject.toml     # Packaging configuration (the code2img command-line tool)
├── requirements.txt   # Runtime dependencies
├── LICENSE            # Full text of the GPL-3.0
├── .gitignore
├── README.md          # Chinese README
└── README.en.md       # English README
~~~

## Limitations and Notes

1. **macOS only:** rendering depends on CoreText / Quartz; Windows and Linux are not supported.
2. **The app is not signed by Apple:** on first launch you must allow it manually in "Privacy & Security". It supports Apple silicon only and does not declare a minimum system version.
3. **The GUI freezes while rendering:** rendering runs synchronously on the main thread, so the window is unresponsive for a moment on large images.
4. **High memory use:** with the defaults, a canvas of about 48 MP is rendered first and then scaled down. Memory use has not been measured precisely; when the image is too large the program lowers the supersampling factor automatically.
5. **One snippet or file at a time:** batch conversion is not supported.
6. **No automated tests:** features are verified by hand on the developer's machine; please check other environments and usages yourself.
7. **The color themes are approximations:** the light theme is taken from Xcode screenshots and the dark theme follows Xcode's default dark theme, so they may not match Xcode exactly.

## FAQ

**A "PyObjC is missing" message appears at startup?**
Run `pip install -r requirements.txt`, and make sure the terminal or PyCharm you are using runs in the virtual environment where the dependencies are installed.

**"Not enough memory to create a canvas this large"?**
Lower `--mp` (output size) or `--ss` (supersampling factor). The program also lowers the supersampling factor automatically when the image is too large.

**The image looks too big or too small in Word?**
Adjust `--size` (document font size). The dpi is already embedded in the image: a larger font size makes the image appear larger in the document, and sharpness is not affected.

## Disclaimer and Acknowledgements

This is an independent project. It is not affiliated with or endorsed by Apple Inc. Xcode, macOS, SF Mono, SF Pro and others are trademarks or products of Apple Inc. This project does not distribute any Apple fonts; it only uses the fonts that ship with the system at run time.

Thanks to the following open-source projects: [Pygments](https://pygments.org) (syntax highlighting), [Pillow](https://python-pillow.org) (image processing), [PyObjC](https://pyobjc.readthedocs.io) (access to macOS system APIs), [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (graphical interface) and [PyInstaller](https://pyinstaller.org) (app packaging).

## License

This project is licensed under the [GNU General Public License v3.0 (GPL-3.0)](LICENSE). This program comes with no warranty.

The packaged `CodeImaging.app` also contains third-party software such as Python, Tcl/Tk and Pillow; their licenses are listed in [`packaging/THIRD_PARTY_LICENSES`](packaging/THIRD_PARTY_LICENSES).

Copyright (C) 2026 Lynn-Alice
