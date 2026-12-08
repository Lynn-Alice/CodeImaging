import os
import subprocess
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog

from pygments.lexers import (get_lexer_by_name, get_lexer_for_filename,
                             guess_lexer, TextLexer)
from pygments.util import ClassNotFound

from code2img import (render, save_png, THEMES, MAX_OUTPUT_MP,
                      DEFAULT_MP, DEFAULT_SS, DEFAULT_WEIGHT)

LANGS = ["自动识别", "python", "java", "swift", "javascript", "typescript",
         "c", "cpp", "html", "css", "sql", "bash", "json", "kotlin", "go", "rust"]
WEIGHT_MAP = {"常规": 0, "中等": 1, "半粗": 2}
BOOST_MAP = {"无": 0, "轻": 1, "中": 2}
SS_MAP = {"关": 1, "2×": 2, "3×": 3, "4×": 4}
TITLE_MAP = {"左上角小标签": "corner", "顶部标题栏": "bar", "不显示": None}

# 默认值统一从 code2img.py 里取，命令行和图形界面保持一致
DEFAULT_MP_TEXT = "%g" % DEFAULT_MP
DEFAULT_SS_TEXT = next(k for k, v in SS_MAP.items() if v == DEFAULT_SS)
DEFAULT_WEIGHT_TEXT = next(k for k, v in WEIGHT_MAP.items() if v == DEFAULT_WEIGHT)

# 状态栏提示的颜色和前缀符号。普通提示（info）不写死颜色，直接用系统文字色，
# 这样深色 / 浅色模式都能看清；成功、警告、出错三种用醒目的固定色。
STATUS_COLORS = {"success": "#2E9E5B", "warn": "#C77700", "error": "#D64545"}
STATUS_ICONS = {"info": "", "success": "✓ ", "warn": "⚠ ", "error": "✗ "}


def make_combo(parent, var, values, width):
    """系统原生下拉框（只能选，不能手输）"""
    box = ttk.Combobox(parent, textvariable=var, values=values,
                       width=width, state="readonly")
    box.bind("<<ComboboxSelected>>", lambda e: e.widget.selection_clear())
    return box


def make_spin(parent, var, from_, to, increment, width):
    """系统原生数字框；format 用 %g，让 12 显示成 12 而不是 12.0"""
    return ttk.Spinbox(parent, from_=from_, to=to, increment=increment,
                       textvariable=var, width=width, format="%g")


class App:
    """这是一个 Python 类（不是接口），负责整个窗口。
    所有控件都用系统原生的 ttk 控件，深色 / 浅色模式、强调色都由 macOS 自动处理。"""

    def __init__(self, root):
        self.root = root
        self.busy = False          # 渲染中不接受新的点击
        self.last_info = ""        # 最近一次渲染的尺寸信息，预览/复制时接在提示后面
        root.title("代码转图片")
        root.geometry("900x700")
        root.minsize(760, 540)

        # 普通提示用的系统文字色（拿不到就退回 Tk 的系统颜色名）
        self.default_fg = ttk.Style().lookup("TLabel", "foreground") or "systemTextColor"

        # ---- 底部状态栏（先 pack，才会贴在窗口最底部）----
        bar = ttk.Frame(root)
        bar.pack(side="bottom", fill="x")
        ttk.Separator(bar, orient="horizontal").pack(fill="x")
        self.status_var = tk.StringVar()
        self.status_label = ttk.Label(bar, textvariable=self.status_var,
                                      anchor="w", padding=(12, 6))
        self.status_label.pack(side="left", fill="x", expand=True)
        self.set_status("就绪喵～ 把代码粘贴进来就可以开始啦")

        # ---- 按钮区（在状态栏上方）----
        btn = ttk.Frame(root, padding=(10, 8))
        btn.pack(side="bottom", fill="x")
        b_clear = ttk.Button(btn, text="清空", command=self.clear)
        # Accent.TButton 是系统的「强调色按钮」，颜色跟随 系统设置 → 外观 → 强调色
        b_save = ttk.Button(btn, text="保存为 PNG", command=self.save,
                            style="Accent.TButton")
        b_copy = ttk.Button(btn, text="复制图片", command=self.copy)
        b_preview = ttk.Button(btn, text="预览", command=self.preview)
        b_clear.pack(side="left")
        b_save.pack(side="right")
        b_copy.pack(side="right", padx=8)
        b_preview.pack(side="right")
        self.buttons = [b_clear, b_save, b_copy, b_preview]

        # ---- 选项区 ----
        opt = ttk.Frame(root, padding=10)
        opt.pack(fill="x")

        ttk.Label(opt, text="文件名").grid(row=0, column=0, sticky="w")
        self.name_var = tk.StringVar(value="Main.java")
        ttk.Entry(opt, textvariable=self.name_var, width=22).grid(
            row=0, column=1, sticky="w", padx=(4, 16))

        ttk.Label(opt, text="语言").grid(row=0, column=2)
        self.lang_var = tk.StringVar(value="自动识别")
        make_combo(opt, self.lang_var, LANGS, 10).grid(row=0, column=3, padx=(4, 16))

        ttk.Label(opt, text="主题").grid(row=0, column=4)
        self.theme_var = tk.StringVar(value="亮色")
        make_combo(opt, self.theme_var, ["亮色", "暗色"], 6).grid(
            row=0, column=5, padx=(4, 16))

        ttk.Label(opt, text="文档字号").grid(row=0, column=6)
        self.size_var = tk.StringVar(value="11")
        make_spin(opt, self.size_var, 6, 30, 0.5, 5).grid(row=0, column=7, padx=4)

        ttk.Label(opt, text="标题").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.title_var = tk.StringVar(value="左上角小标签")
        make_combo(opt, self.title_var, list(TITLE_MAP), 14).grid(
            row=1, column=1, sticky="w", padx=(4, 16), pady=(8, 0))

        self.lines_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="显示行号", variable=self.lines_var).grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Label(opt, text="字重").grid(row=1, column=4, pady=(8, 0))
        self.weight_var = tk.StringVar(value=DEFAULT_WEIGHT_TEXT)
        make_combo(opt, self.weight_var, list(WEIGHT_MAP), 6).grid(
            row=1, column=5, padx=(4, 16), pady=(8, 0))

        ttk.Label(opt, text="加厚").grid(row=1, column=6, pady=(8, 0))
        self.boost_var = tk.StringVar(value="轻")
        make_combo(opt, self.boost_var, list(BOOST_MAP), 5).grid(
            row=1, column=7, padx=4, pady=(8, 0))

        ttk.Label(opt, text="输出像素 (MP)").grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.mp_var = tk.StringVar(value=DEFAULT_MP_TEXT)
        make_spin(opt, self.mp_var, 1, MAX_OUTPUT_MP, 1, 6).grid(
            row=2, column=1, sticky="w", padx=4, pady=(8, 0))

        ttk.Label(opt, text="超采样").grid(row=2, column=2, pady=(8, 0))
        self.ss_var = tk.StringVar(value=DEFAULT_SS_TEXT)
        make_combo(opt, self.ss_var, list(SS_MAP), 5).grid(
            row=2, column=3, padx=(4, 16), pady=(8, 0))

        self.dots_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="顶部标题栏左侧小圆点", variable=self.dots_var).grid(
            row=2, column=4, columnspan=4, sticky="w", pady=(8, 0))

        # ---- 代码输入区（占满中间剩余空间）----
        box = ttk.Frame(root, padding=(10, 0))
        box.pack(fill="both", expand=True)
        self.text = tk.Text(box, font=("Menlo", 13), undo=True, wrap="none")
        ys = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(box, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)

    # ---------- 状态栏 / 忙碌状态 ----------
    def set_status(self, msg, kind="info"):
        """在左下角状态栏显示提示。kind：info / success / warn / error"""
        self.status_var.set(STATUS_ICONS[kind] + msg)
        self.status_label.configure(foreground=STATUS_COLORS.get(kind, self.default_fg))
        self.root.update_idletasks()

    def set_busy(self, busy):
        self.busy = busy
        for b in self.buttons:
            b.state(["disabled"] if busy else ["!disabled"])

    # ---------- 功能 ----------
    def clear(self):
        self.text.delete("1.0", "end")
        self.set_status("已清空喵～")

    def pick_lexer(self, code, name):
        """语言只看「文件名」和「语言」两项，和是否显示标题无关"""
        lang = self.lang_var.get()
        try:
            if lang != "自动识别":
                return get_lexer_by_name(lang)
            if name and "." in name:
                return get_lexer_for_filename(name, code)
            return guess_lexer(code)
        except ClassNotFound:
            return TextLexer()

    def make_image(self):
        if self.busy:
            return None
        code = self.text.get("1.0", "end-1c").expandtabs(4).rstrip("\n")
        if not code.strip():
            self.set_status("先把代码粘贴进来喵～", "warn")
            return None
        name = self.name_var.get().strip()
        style = TITLE_MAP[self.title_var.get()]
        title = (name or "Untitled") if style else None
        try:
            size = float(self.size_var.get())
        except ValueError:
            size = 11
        try:
            mp = float(self.mp_var.get())
        except ValueError:
            mp = DEFAULT_MP
        mp = max(0.5, min(mp, MAX_OUTPUT_MP))
        theme = THEMES["dark" if self.theme_var.get() == "暗色" else "light"]
        ss = SS_MAP.get(self.ss_var.get(), DEFAULT_SS)
        weight = WEIGHT_MAP.get(self.weight_var.get(), DEFAULT_WEIGHT)
        boost = BOOST_MAP.get(self.boost_var.get(), 1)

        self.set_busy(True)
        self.set_status("渲染中，请稍等…")
        self.root.update()
        try:
            img = render(code, title, self.pick_lexer(code, name), theme, size, mp,
                         self.lines_var.get(), self.dots_var.get(), weight, boost,
                         style or "corner", ss)
        except Exception as e:
            self.set_status("出错了：%s" % e, "error")
            return None
        finally:
            self.set_busy(False)
        w, h = img.size
        self.last_info = "%d×%d 像素（%.1f MP），超采样 %d×" % (
            w, h, w * h / 1e6, img.info.get("ss", 1))
        self.set_status("完成：" + self.last_info, "success")
        return img, name

    def save(self):
        result = self.make_image()
        if not result:
            return
        img, name = result
        default = os.path.splitext(name)[0] if name else "code"
        path = filedialog.asksaveasfilename(
            defaultextension=".png", initialfile=default + ".png",
            filetypes=[("PNG 图片", "*.png")])
        if not path:
            self.set_status("已取消保存")
            return
        save_png(img, path)
        self.set_status("已保存到：" + path, "success")

    def temp_png(self):
        result = self.make_image()
        if not result:
            return None
        img, _ = result
        path = os.path.join(tempfile.gettempdir(), "code2img_tmp.png")
        save_png(img, path)
        return path

    def preview(self):
        path = self.temp_png()
        if path:
            subprocess.run(["open", path])  # 用系统「预览」打开
            self.set_status("已在「预览」中打开 · " + self.last_info, "success")

    def copy(self):
        path = self.temp_png()
        if not path:
            return
        script = f'set the clipboard to (read (POSIX file "{path}") as «class PNGf»)'
        result = subprocess.run(["osascript", "-e", script],
                                capture_output=True, text=True)
        if result.returncode != 0:
            self.set_status("复制失败：" + (result.stderr.strip() or "未知错误"), "error")
            return
        self.set_status("已复制，可以直接去 Word 里粘贴喵～ · " + self.last_info, "success")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
