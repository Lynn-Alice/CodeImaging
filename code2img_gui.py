import os
import subprocess
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog
from tkinter import font as tkfont

from pygments.lexers import (get_lexer_by_name, get_lexer_for_filename,
                             guess_lexer, TextLexer)
from pygments.util import ClassNotFound

from code2img import render, save_png, THEMES, MAX_OUTPUT_MP, DEFAULT_MP, DEFAULT_SS

LANGS = ["自动识别", "python", "java", "swift", "javascript", "typescript",
         "c", "cpp", "html", "css", "sql", "bash", "json", "kotlin", "go", "rust"]
WEIGHT_MAP = {"常规": 0, "中等": 1, "半粗": 2}
BOOST_MAP = {"无": 0, "轻": 1, "中": 2}
SS_MAP = {"关": 1, "2×": 2, "3×": 3, "4×": 4}
TITLE_MAP = {"左上角小标签": "corner", "顶部标题栏": "bar", "不显示": None}

# 默认值统一从 code2img.py 里取，命令行和图形界面保持一致
DEFAULT_MP_TEXT = "%g" % DEFAULT_MP
DEFAULT_SS_TEXT = next(k for k, v in SS_MAP.items() if v == DEFAULT_SS)

# ---------- 按钮配色：fill 常态 / hover 鼠标悬停 / press 按下 / off_* 禁用 ----------
BUTTON_STYLES = {
    "primary": dict(fill="#F28BA8", hover="#EE7898", press="#E4607F", text="#FFFFFF",
                    off_fill="#F7CAD6", off_text="#FFFFFF"),          # 樱花粉主按钮
    "secondary": dict(fill="#ECECF0", hover="#E1E1E7", press="#D3D3DB", text="#3C3C43",
                      off_fill="#F4F4F6", off_text="#B4B4BA"),        # 浅灰次按钮
}

# ---------- 状态栏：不同类型的提示用不同颜色和前缀符号 ----------
STATUS_COLORS = {"info": "#6E6E73", "success": "#2E9E5B",
                 "warn": "#C77700", "error": "#D64545"}
STATUS_ICONS = {"info": "", "success": "✓ ", "warn": "⚠ ", "error": "✗ "}


class RoundButton(tk.Canvas):
    """这是一个 Python 类（不是接口），自绘的圆角按钮。
    macOS 上 tk.Button 改不了颜色，所以用 Canvas 画一个圆角矩形，再把文字叠在上面。
    状态：常态 / 悬停 / 按下 / 禁用；在按钮内松开鼠标才会触发 command。"""

    def __init__(self, master, text, command, kind="secondary",
                 min_width=88, height=34, radius=10, bg=None):
        self.colors = BUTTON_STYLES[kind]
        self.command = command
        self.enabled = True

        font = tkfont.nametofont("TkDefaultFont").copy()
        font.configure(size=13, weight="bold" if kind == "primary" else "normal")
        self.btn_font = font                       # 留一个引用，避免被回收
        self.btn_w = max(min_width, font.measure(text) + 40)   # 按文字宽度自动撑开
        self.btn_h = height

        super().__init__(master, width=self.btn_w, height=self.btn_h, bg=bg,
                         highlightthickness=0, bd=0, cursor="pointinghand")
        self.shape = self._round_rect(1, 1, self.btn_w - 1, self.btn_h - 1, radius,
                                      fill=self.colors["fill"], outline="")
        self.label = self.create_text(self.btn_w / 2, self.btn_h / 2, text=text,
                                      fill=self.colors["text"], font=font)

        self.bind("<Enter>", lambda e: self._paint("hover"))
        self.bind("<Leave>", lambda e: self._paint("fill"))
        self.bind("<ButtonPress-1>", lambda e: self._paint("press"))
        self.bind("<ButtonRelease-1>", self._on_release)

    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        # 经典画法：在四个角附近放控制点，再开启 smooth 就得到圆角
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
               x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _paint(self, key):
        if self.enabled:
            self.itemconfigure(self.shape, fill=self.colors[key])

    def _on_release(self, event):
        if not self.enabled:
            return
        inside = 0 <= event.x <= self.btn_w and 0 <= event.y <= self.btn_h
        self._paint("hover" if inside else "fill")
        if inside:
            self.command()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.itemconfigure(self.shape,
                           fill=self.colors["fill" if enabled else "off_fill"])
        self.itemconfigure(self.label,
                           fill=self.colors["text" if enabled else "off_text"])
        self.configure(cursor="pointinghand" if enabled else "arrow")


class App:
    """这是一个 Python 类（不是接口），负责整个窗口"""

    def __init__(self, root):
        self.root = root
        self.busy = False          # 渲染中不接受新的点击
        self.last_info = ""        # 最近一次渲染的尺寸信息，预览/复制时接在提示后面
        root.title("代码转图片")
        root.geometry("900x730")
        root.minsize(760, 560)
        try:
            self.bg = root.cget("bg")          # 让按钮画布的底色和窗口一致
        except tk.TclError:
            self.bg = "#ECECEC"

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
        b_clear = RoundButton(btn, "清空", self.clear, "secondary", bg=self.bg)
        b_save = RoundButton(btn, "保存为 PNG", self.save, "primary", bg=self.bg)
        b_copy = RoundButton(btn, "复制图片", self.copy, "secondary", bg=self.bg)
        b_preview = RoundButton(btn, "预览", self.preview, "secondary", bg=self.bg)
        b_clear.pack(side="left")
        b_save.pack(side="right")
        b_copy.pack(side="right", padx=10)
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
        ttk.Combobox(opt, textvariable=self.lang_var, values=LANGS,
                     width=10, state="readonly").grid(row=0, column=3, padx=(4, 16))

        ttk.Label(opt, text="主题").grid(row=0, column=4)
        self.theme_var = tk.StringVar(value="亮色")
        ttk.Combobox(opt, textvariable=self.theme_var, values=["亮色", "暗色"],
                     width=6, state="readonly").grid(row=0, column=5, padx=(4, 16))

        ttk.Label(opt, text="文档字号").grid(row=0, column=6)
        self.size_var = tk.StringVar(value="11")
        ttk.Spinbox(opt, from_=6, to=30, increment=0.5, textvariable=self.size_var,
                    width=5).grid(row=0, column=7, padx=4)

        ttk.Label(opt, text="标题").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.title_var = tk.StringVar(value="左上角小标签")
        ttk.Combobox(opt, textvariable=self.title_var, values=list(TITLE_MAP),
                     width=14, state="readonly").grid(row=1, column=1, sticky="w",
                                                      padx=(4, 16), pady=(8, 0))

        self.lines_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="显示行号", variable=self.lines_var).grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Label(opt, text="字重").grid(row=1, column=4, pady=(8, 0))
        self.weight_var = tk.StringVar(value="常规")
        ttk.Combobox(opt, textvariable=self.weight_var, values=list(WEIGHT_MAP),
                     width=6, state="readonly").grid(row=1, column=5, padx=(4, 16), pady=(8, 0))

        ttk.Label(opt, text="加厚").grid(row=1, column=6, pady=(8, 0))
        self.boost_var = tk.StringVar(value="轻")
        ttk.Combobox(opt, textvariable=self.boost_var, values=list(BOOST_MAP),
                     width=5, state="readonly").grid(row=1, column=7, padx=4, pady=(8, 0))

        ttk.Label(opt, text="输出像素 (MP)").grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.mp_var = tk.StringVar(value=DEFAULT_MP_TEXT)
        ttk.Spinbox(opt, from_=1, to=MAX_OUTPUT_MP, increment=1, textvariable=self.mp_var,
                    width=6).grid(row=2, column=1, sticky="w", padx=4, pady=(8, 0))

        ttk.Label(opt, text="超采样").grid(row=2, column=2, pady=(8, 0))
        self.ss_var = tk.StringVar(value=DEFAULT_SS_TEXT)
        ttk.Combobox(opt, textvariable=self.ss_var, values=list(SS_MAP),
                     width=5, state="readonly").grid(row=2, column=3, padx=(4, 16), pady=(8, 0))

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
        self.status_label.configure(foreground=STATUS_COLORS[kind])
        self.root.update_idletasks()

    def set_busy(self, busy):
        self.busy = busy
        for b in self.buttons:
            b.set_enabled(not busy)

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
        weight = WEIGHT_MAP.get(self.weight_var.get(), 0)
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
