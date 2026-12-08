import math
import os
import subprocess
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog
from tkinter import font as tkfont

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

# ---------- 按钮配色：fill 常态 / hover 鼠标悬停 / press 按下 / off_* 禁用 ----------
BUTTON_STYLES = {
    "primary": dict(fill="#F28BA8", hover="#EE7898", press="#E4607F", text="#FFFFFF",
                    off_fill="#F7CAD6", off_text="#FFFFFF"),          # 樱花粉主按钮
    "secondary": dict(fill="#ECECF0", hover="#E1E1E7", press="#D3D3DB", text="#3C3C43",
                      off_fill="#F4F4F6", off_text="#B4B4BA"),        # 浅灰次按钮
}

# ---------- 输入框配色：白底 + 细边框，悬停变深，获得焦点时边框变樱花粉 ----------
FIELD = dict(fill="#FFFFFF", border="#D9D9DE", hover="#BDBDC4", focus="#F28BA8",
             text="#262626", hint="#8E8E93", arrow_hover="#F28BA8", select="#FBD3DE")
LABEL_COLOR = "#6E6E73"       # 输入框前面的标题文字颜色
FIELD_H = 34                  # 输入框高度，和按钮一样高

# ---------- 状态栏：不同类型的提示用不同颜色和前缀符号 ----------
STATUS_COLORS = {"info": "#6E6E73", "success": "#2E9E5B",
                 "warn": "#C77700", "error": "#D64545"}
STATUS_ICONS = {"info": "", "success": "✓ ", "warn": "⚠ ", "error": "✗ "}


def make_font(size=13, weight="normal"):
    """基于系统默认字体复制一个，保证中文也用系统字体显示"""
    font = tkfont.nametofont("TkDefaultFont").copy()
    font.configure(size=size, weight=weight)
    return font


def round_rect(canvas, x1, y1, x2, y2, r, **kw):
    """在画布上画规整的圆角矩形：四个角都是标准的 1/4 圆弧，四条边是笔直的线。
    （之前用 smooth 样条曲线的画法，边会微微鼓起来，看起来歪歪扭扭，所以改成沿圆弧取点）"""
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    steps = 14                                  # 每个角取 14 段，肉眼看不出折线
    pts = []
    # 四个角：(圆心 x, 圆心 y, 起始角度)；屏幕坐标里 y 向下，角度按顺时针走
    for cx, cy, start in ((x1 + r, y1 + r, 180), (x2 - r, y1 + r, 270),
                          (x2 - r, y2 - r, 0), (x1 + r, y2 - r, 90)):
        for i in range(steps + 1):
            a = math.radians(start + 90 * i / steps)
            pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    kw.setdefault("joinstyle", "round")
    return canvas.create_polygon(pts, smooth=False, **kw)


class RoundButton(tk.Canvas):
    """这是一个 Python 类（不是接口），自绘的圆角按钮。
    macOS 上 tk.Button 改不了颜色，所以用 Canvas 画一个圆角矩形，再把文字叠在上面。
    状态：常态 / 悬停 / 按下 / 禁用；在按钮内松开鼠标才会触发 command。"""

    def __init__(self, master, text, command, kind="secondary",
                 min_width=88, height=FIELD_H, radius=10, bg=None):
        self.colors = BUTTON_STYLES[kind]
        self.command = command
        self.enabled = True

        font = make_font(13, "bold" if kind == "primary" else "normal")
        self.btn_font = font                       # 留一个引用，避免被回收
        self.btn_w = max(min_width, font.measure(text) + 40)   # 按文字宽度自动撑开
        self.btn_h = height

        super().__init__(master, width=self.btn_w, height=self.btn_h, bg=bg,
                         highlightthickness=0, bd=0, cursor="pointinghand")
        self.shape = round_rect(self, 1, 1, self.btn_w - 1, self.btn_h - 1, radius,
                                fill=self.colors["fill"], outline="")
        self.label = self.create_text(self.btn_w / 2, self.btn_h / 2, text=text,
                                      fill=self.colors["text"], font=font)

        self.bind("<Enter>", lambda e: self._paint("hover"))
        self.bind("<Leave>", lambda e: self._paint("fill"))
        self.bind("<ButtonPress-1>", lambda e: self._paint("press"))
        self.bind("<ButtonRelease-1>", self._on_release)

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


class RoundField(tk.Canvas):
    """这是一个 Python 类（不是接口），圆角输入框的底座。
    画白色圆角底和细边框，获得焦点时边框变樱花粉、变粗。
    文字输入框 / 数字输入框 / 下拉选择框都继承它。"""

    def __init__(self, master, width, height=FIELD_H, radius=10, bg=None):
        self.box_w, self.box_h = width, height
        self.focused = False
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0)
        self.shape = round_rect(self, 1, 1, width - 1, height - 1, radius,
                                fill=FIELD["fill"], outline=FIELD["border"], width=1)

    def set_focus(self, focused):
        self.focused = focused
        self.itemconfigure(self.shape, width=2 if focused else 1,
                           outline=FIELD["focus"] if focused else FIELD["border"])

    def set_hover(self, hover):
        if not self.focused:
            self.itemconfigure(self.shape,
                               outline=FIELD["hover"] if hover else FIELD["border"])

    def make_entry(self, textvariable, width, x=12):
        """在圆角底里放一个没有边框的 Entry，输入文字时看起来就是圆角输入框"""
        self.field_font = make_font(13)            # 留一个引用，避免被回收
        entry = tk.Entry(self, textvariable=textvariable, bd=0, highlightthickness=0,
                         relief="flat", bg=FIELD["fill"], fg=FIELD["text"],
                         insertbackground=FIELD["text"], selectbackground=FIELD["select"],
                         selectforeground=FIELD["text"], font=self.field_font)
        self.create_window(x, self.box_h / 2, window=entry, anchor="w", width=width)
        entry.bind("<FocusIn>", lambda e: self.set_focus(True))
        entry.bind("<FocusOut>", lambda e: self.set_focus(False))
        return entry


class RoundEntry(RoundField):
    """这是一个 Python 类（不是接口），圆角文字输入框"""

    def __init__(self, master, textvariable, width=160, bg=None):
        super().__init__(master, width, bg=bg)
        self.entry = self.make_entry(textvariable, width - 24)
        self.bind("<Button-1>", lambda e: self.entry.focus_set())


class RoundSpin(RoundField):
    """这是一个 Python 类（不是接口），圆角数字输入框：右侧有上下小箭头，
    也可以按键盘 ↑ ↓ 调整。数值会被限制在 from_ 到 to 之间。"""

    def __init__(self, master, textvariable, from_, to, increment=1, width=96, bg=None):
        super().__init__(master, width, bg=bg)
        self.var, self.lo, self.hi, self.inc = textvariable, from_, to, increment
        self.entry = self.make_entry(textvariable, width - 12 - 28)

        arrow_font = make_font(8)
        self.arrow_font = arrow_font
        ax = width - 16
        self.up = self.create_text(ax, self.box_h / 2 - 7, text="▲",
                                   fill=FIELD["hint"], font=arrow_font)
        self.down = self.create_text(ax, self.box_h / 2 + 7, text="▼",
                                     fill=FIELD["hint"], font=arrow_font)
        self.bind("<Button-1>", self._click)
        self.entry.bind("<Up>", lambda e: self.step(+1))
        self.entry.bind("<Down>", lambda e: self.step(-1))

    def _click(self, event):
        # 点右侧箭头区域：上半部分加、下半部分减；点其他空白处就让输入框获得焦点
        if event.x >= self.box_w - 30:
            self.step(+1 if event.y < self.box_h / 2 else -1)
        else:
            self.entry.focus_set()

    def step(self, direction):
        try:
            value = float(self.var.get())
        except ValueError:
            value = self.lo
        value = min(self.hi, max(self.lo, round(value + direction * self.inc, 4)))
        self.var.set("%g" % value)
        return "break"                              # 不让 Entry 再处理一遍方向键


class RoundSelect(RoundField):
    """这是一个 Python 类（不是接口），圆角下拉选择框：点一下弹出选项菜单，
    选中的值写回 textvariable。"""

    def __init__(self, master, textvariable, values, width=110, bg=None):
        super().__init__(master, width, bg=bg, )
        self.var = textvariable
        self.select_font = make_font(13)           # 留一个引用，避免被回收
        self.text_id = self.create_text(12, self.box_h / 2, text=self.var.get(),
                                        anchor="w", fill=FIELD["text"], font=self.select_font)
        self.create_text(width - 16, self.box_h / 2, text="▾",
                         fill=FIELD["hint"], font=self.select_font)

        self.menu = tk.Menu(self, tearoff=0)
        for v in values:
            self.menu.add_command(label=v, command=lambda v=v: self.var.set(v))
        self.var.trace_add("write",
                           lambda *args: self.itemconfigure(self.text_id, text=self.var.get()))

        self.configure(cursor="pointinghand")
        self.bind("<Button-1>", self._open)
        self.bind("<Enter>", lambda e: self.set_hover(True))
        self.bind("<Leave>", lambda e: self.set_hover(False))

    def _open(self, event):
        self.set_focus(True)                        # 菜单打开时边框保持樱花粉
        try:
            self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.box_h + 2)
        finally:
            self.menu.grab_release()
            self.set_focus(False)


class App:
    """这是一个 Python 类（不是接口），负责整个窗口"""

    def __init__(self, root):
        self.root = root
        self.busy = False          # 渲染中不接受新的点击
        self.last_info = ""        # 最近一次渲染的尺寸信息，预览/复制时接在提示后面
        root.title("代码转图片")
        root.geometry("960x770")
        root.minsize(930, 580)
        try:
            self.bg = root.cget("bg")          # 让自绘控件的画布底色和窗口一致
        except tk.TclError:
            self.bg = "#ECECEC"

        # 输入框前面的标题：统一字号和颜色
        self.label_font = make_font(13)
        style = ttk.Style()
        style.configure("Field.TLabel", font=self.label_font, foreground=LABEL_COLOR)
        style.configure("Field.TCheckbutton", font=self.label_font)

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

        # ---- 选项区：标题 + 圆角输入框 ----
        opt = ttk.Frame(root, padding=(14, 12, 14, 6))
        opt.pack(fill="x")
        bg = self.bg

        def title(text, row, col, sticky="e"):
            ttk.Label(opt, text=text, style="Field.TLabel").grid(
                row=row, column=col, sticky=sticky, pady=(0, 10))

        def place(widget, row, col, last=False, **grid):
            widget.grid(row=row, column=col, sticky="w", pady=(0, 10),
                        padx=(8, 0 if last else 22), **grid)

        # 第一行：文件名 / 语言 / 主题 / 文档字号
        title("文件名", 0, 0, "w")
        self.name_var = tk.StringVar(value="Main.java")
        place(RoundEntry(opt, self.name_var, 190, bg=bg), 0, 1)

        title("语言", 0, 2)
        self.lang_var = tk.StringVar(value="自动识别")
        place(RoundSelect(opt, self.lang_var, LANGS, 120, bg=bg), 0, 3)

        title("主题", 0, 4)
        self.theme_var = tk.StringVar(value="亮色")
        place(RoundSelect(opt, self.theme_var, ["亮色", "暗色"], 84, bg=bg), 0, 5)

        title("文档字号", 0, 6)
        self.size_var = tk.StringVar(value="11")
        place(RoundSpin(opt, self.size_var, 6, 30, 0.5, 92, bg=bg), 0, 7, last=True)

        # 第二行：标题 / 显示行号 / 字重 / 加厚
        title("标题", 1, 0, "w")
        self.title_var = tk.StringVar(value="左上角小标签")
        place(RoundSelect(opt, self.title_var, list(TITLE_MAP), 140, bg=bg), 1, 1)

        self.lines_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="显示行号", variable=self.lines_var,
                        style="Field.TCheckbutton").grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(0, 10), padx=(8, 0))

        title("字重", 1, 4)
        self.weight_var = tk.StringVar(value=DEFAULT_WEIGHT_TEXT)
        place(RoundSelect(opt, self.weight_var, list(WEIGHT_MAP), 84, bg=bg), 1, 5)

        title("加厚", 1, 6)
        self.boost_var = tk.StringVar(value="轻")
        place(RoundSelect(opt, self.boost_var, list(BOOST_MAP), 92, bg=bg), 1, 7, last=True)

        # 第三行：输出像素 / 超采样 / 小圆点
        title("输出像素 (MP)", 2, 0, "w")
        self.mp_var = tk.StringVar(value=DEFAULT_MP_TEXT)
        place(RoundSpin(opt, self.mp_var, 1, MAX_OUTPUT_MP, 1, 92, bg=bg), 2, 1)

        title("超采样", 2, 2)
        self.ss_var = tk.StringVar(value=DEFAULT_SS_TEXT)
        place(RoundSelect(opt, self.ss_var, list(SS_MAP), 84, bg=bg), 2, 3)

        self.dots_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="顶部标题栏左侧小圆点", variable=self.dots_var,
                        style="Field.TCheckbutton").grid(
            row=2, column=4, columnspan=4, sticky="w", pady=(0, 10), padx=(8, 0))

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
