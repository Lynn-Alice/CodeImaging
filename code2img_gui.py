import os
import subprocess
import tempfile
import tkinter as tk
from tkinter import filedialog

try:
    import customtkinter as ctk
except ImportError:
    raise SystemExit("缺少 CustomTkinter，请先执行：pip install customtkinter\n"
                     "（通过 pip / pipx 安装本项目时，用 code2img[gui] 一并安装）")
from pygments.lexers import (get_lexer_by_name, get_lexer_for_filename,
                             guess_lexer, TextLexer)
from pygments.util import ClassNotFound

from code2img import (render, save_png, THEMES, MAX_OUTPUT_MP,
                      DEFAULT_MP, DEFAULT_SS, DEFAULT_WEIGHT)

LANGS = ["自动识别", "python", "java", "swift", "javascript", "typescript",
         "c", "cpp", "html", "css", "sql", "bash", "json", "kotlin", "go", "rust"]
THEME_MAP = {"亮色": "light", "暗色": "dark"}            # 图片本身的配色，和窗口深浅色无关
WEIGHT_MAP = {"常规": 0, "中等": 1, "半粗": 2}
BOOST_MAP = {"无": 0, "轻": 1, "中": 2}
SS_MAP = {"关": 1, "2×": 2, "3×": 3, "4×": 4}
TITLE_MAP = {"左上角": "corner", "顶部栏": "bar", "不显示": None}

# 默认值统一从 code2img.py 里取，命令行和图形界面保持一致
DEFAULT_SS_TEXT = next(k for k, v in SS_MAP.items() if v == DEFAULT_SS)
DEFAULT_WEIGHT_TEXT = next(k for k, v in WEIGHT_MAP.items() if v == DEFAULT_WEIGHT)
DEFAULT_SIZE = 11.0

# ---------- 配色：每个颜色都是 (浅色模式, 深色模式) 一对，CustomTkinter 会按系统外观自动选 ----------
WINDOW_BG = ("#EFEFF4", "#1C1C1E")        # 窗口底色
PANEL_BG = ("#FFFFFF", "#2C2C2E")         # 右侧设置面板（卡片）
EDITOR_BG = ("#FFFFFF", "#242426")        # 左侧代码输入区
EDITOR_BORDER = ("#DCDCE2", "#3A3A3C")
FIELD_BG = ("#EFEFF4", "#3A3A3C")         # 输入框、下拉框、分段按钮未选中的底色
FIELD_HOVER = ("#E3E3EA", "#48484A")
TEXT = ("#1D1D1F", "#F2F2F7")
MUTED = ("#6E6E73", "#A1A1A6")
DIVIDER = ("#E5E5EA", "#3A3A3C")
ACCENT = ("#AF2B3D", "#CE3B4F")           # 强调色：浅色模式 #AF2B3D，深色模式是同一种红再亮一点
ACCENT_HOVER = ("#972635", "#BC2F42")     # 悬停：两种模式都比原色略暗一点
SELECTED_TEXT = "#FFFFFF"                 # 选中的分段按钮上的文字（强调色底上用白字）
STATUS_COLORS = {"info": MUTED, "success": ("#2E9E5B", "#4CC38A"),
                 "warn": ("#B26A00", "#E6A23C"), "error": ("#D64545", "#FF6B6B")}
STATUS_ICONS = {"info": "", "success": "✓ ", "warn": "⚠ ", "error": "✗ "}

SIDEBAR_W = 340


class App:
    """这是一个 Python 类（不是接口），负责整个窗口。
    左边是代码输入区，右边是设置面板，底部是状态栏和按钮；
    控件来自 CustomTkinter，深色 / 浅色模式跟随系统自动切换。"""

    def __init__(self, root):
        self.root = root
        self.busy = False          # 渲染中不接受新的点击
        self.last_info = ""        # 最近一次渲染的尺寸信息，预览/复制时接在提示后面
        root.title("代码转图片")
        root.geometry("1080x720")
        root.minsize(1000, 680)
        root.configure(fg_color=WINDOW_BG)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(0, weight=1)

        self.font = ctk.CTkFont(size=13)
        self.font_bold = ctk.CTkFont(size=14, weight="bold")

        # 设置项对应的变量
        self.theme_var = tk.StringVar(value="亮色")
        self.weight_var = tk.StringVar(value=DEFAULT_WEIGHT_TEXT)
        self.boost_var = tk.StringVar(value="轻")
        self.name_var = tk.StringVar(value="Main.java")
        self.lang_var = tk.StringVar(value="自动识别")
        self.title_var = tk.StringVar(value="左上角")
        self.lines_var = tk.BooleanVar(value=True)
        self.dots_var = tk.BooleanVar(value=False)
        self.mp_var = tk.DoubleVar(value=DEFAULT_MP)
        self.ss_var = tk.StringVar(value=DEFAULT_SS_TEXT)
        self.size_var = tk.DoubleVar(value=DEFAULT_SIZE)

        self.build_editor()
        self.build_sidebar()
        self.build_bottom_bar()
        root.bind_all("<Button-1>", self.release_focus, add="+")
        self.set_status("就绪喵～ 把代码粘贴进来就可以开始啦")

    # ---------- 界面搭建 ----------
    def build_editor(self):
        self.text = ctk.CTkTextbox(
            self.root, font=("Menlo", 13), wrap="none", undo=True,
            corner_radius=14, border_width=1, border_color=EDITOR_BORDER,
            fg_color=EDITOR_BG, text_color=TEXT)
        self.text.grid(row=0, column=0, sticky="nsew", padx=(18, 8), pady=(18, 10))

    def build_sidebar(self):
        side = ctk.CTkFrame(self.root, width=SIDEBAR_W, corner_radius=16, fg_color=PANEL_BG)
        side.grid(row=0, column=1, sticky="ns", padx=(8, 18), pady=(18, 10))
        side.grid_propagate(False)                       # 固定宽度，不被内容撑开
        side.grid_columnconfigure(1, weight=1)
        self.row = 0

        def label(text, col=0, color=TEXT):
            return ctk.CTkLabel(side, text=text, font=self.font, text_color=color, anchor="w")

        def put(widget, col=1, span=2, pady=(0, 12), **kw):
            widget.grid(row=self.row, column=col, columnspan=span, sticky="ew",
                        padx=(0, 18), pady=pady, **kw)

        def next_row():
            self.row += 1

        def segmented(text, var, values):
            label(text).grid(row=self.row, column=0, sticky="w", padx=(18, 8), pady=(0, 12))
            seg = ctk.CTkSegmentedButton(
                side, values=values, variable=var, height=30, corner_radius=10,
                font=self.font, fg_color=FIELD_BG, unselected_color=FIELD_BG,
                unselected_hover_color=FIELD_HOVER, selected_color=ACCENT,
                selected_hover_color=ACCENT_HOVER, text_color=TEXT)
            # 选中项的底色是深色强调色，文字要换成白色才看得清；点选后跟着更新
            self.paint_segments(seg, var.get())
            seg.configure(command=lambda value, s=seg: self.paint_segments(s, value))
            put(seg)
            next_row()

        def divider():
            line = ctk.CTkFrame(side, height=1, fg_color=DIVIDER)
            line.grid(row=self.row, column=0, columnspan=3, sticky="ew", padx=18, pady=(2, 14))
            next_row()

        # —— 第一组：图片外观 ——
        self.row = 0
        ctk.CTkLabel(side, text="外观", font=self.font_bold, text_color=TEXT, anchor="w").grid(
            row=0, column=0, columnspan=3, sticky="w", padx=18, pady=(18, 10))
        self.row = 1
        segmented("主题", self.theme_var, list(THEME_MAP))
        segmented("字重", self.weight_var, list(WEIGHT_MAP))
        segmented("加厚", self.boost_var, list(BOOST_MAP))
        divider()

        # —— 第二组：标题和代码 ——
        label("文件名").grid(row=self.row, column=0, sticky="w", padx=(18, 8), pady=(0, 12))
        put(ctk.CTkEntry(side, textvariable=self.name_var, height=32, corner_radius=10,
                         border_width=0, fg_color=FIELD_BG, text_color=TEXT, font=self.font))
        next_row()

        label("语言").grid(row=self.row, column=0, sticky="w", padx=(18, 8), pady=(0, 12))
        put(ctk.CTkOptionMenu(
            side, values=LANGS, variable=self.lang_var, height=32, corner_radius=10,
            font=self.font, dropdown_font=self.font, dynamic_resizing=False,
            fg_color=FIELD_BG, button_color=FIELD_BG, button_hover_color=FIELD_HOVER,
            text_color=TEXT, dropdown_fg_color=PANEL_BG, dropdown_hover_color=FIELD_BG,
            dropdown_text_color=TEXT))
        next_row()

        segmented("标题", self.title_var, list(TITLE_MAP))

        switches = ctk.CTkFrame(side, fg_color="transparent")
        for i, (text, var) in enumerate((("显示行号", self.lines_var),
                                         ("顶部栏圆点", self.dots_var))):
            ctk.CTkSwitch(switches, text=text, variable=var, onvalue=True, offvalue=False,
                          font=self.font, text_color=TEXT, progress_color=ACCENT,
                          button_hover_color=("#FFFFFF", "#FFFFFF")).grid(
                row=0, column=i, sticky="w", padx=(0, 16))
        switches.grid(row=self.row, column=0, columnspan=3, sticky="w", padx=18, pady=(0, 12))
        next_row()
        divider()

        # —— 第三组：输出 ——
        self.mp_entry = self.slider_row(
            side, "输出像素", self.mp_var, 1, MAX_OUTPUT_MP, int(MAX_OUTPUT_MP - 1), "MP")
        segmented("超采样", self.ss_var, list(SS_MAP))
        self.size_entry = self.slider_row(
            side, "文档字号", self.size_var, 6, 30, 48, "pt")

    def release_focus(self, event):
        """点到输入框和代码区以外的地方时，让输入框失去焦点（正在输入的数值会随之确认）"""
        if not isinstance(event.widget, (tk.Entry, tk.Text)):
            self.root.focus_set()

    def paint_segments(self, seg, selected):
        """分段按钮：选中项文字用白色，其余用普通文字色"""
        for value, button in seg._buttons_dict.items():
            button.configure(text_color=SELECTED_TEXT if value == selected else TEXT)

    def slider_row(self, side, text, var, lo, hi, steps, unit):
        """一行：名称 | 滑块 | 数值（可编辑）+ 单位。
        数值平时只是淡色文字，鼠标悬停时变成输入框，点进去可以直接输入精确的值。
        返回数值输入框。"""
        ctk.CTkLabel(side, text=text, font=self.font, text_color=TEXT, anchor="w").grid(
            row=self.row, column=0, sticky="w", padx=(18, 8), pady=(0, 12))
        slider = ctk.CTkSlider(
            side, from_=lo, to=hi, number_of_steps=steps, variable=var, height=18,
            progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOVER,
            fg_color=FIELD_BG)
        slider.grid(row=self.row, column=1, sticky="ew", padx=(0, 6), pady=(0, 12))

        box = ctk.CTkFrame(side, fg_color="transparent")
        box.grid(row=self.row, column=2, sticky="e", padx=(0, 18), pady=(0, 12))
        # CTkEntry 创建后不能再改成透明，所以平时用和面板一样的底色，看起来就像没有框
        entry = ctk.CTkEntry(box, width=48, height=26, corner_radius=8, border_width=0,
                             fg_color=PANEL_BG, text_color=MUTED, justify="right",
                             font=self.font)
        entry.grid(row=0, column=0)
        ctk.CTkLabel(box, text=unit, font=self.font, text_color=MUTED, width=28,
                     anchor="w").grid(row=0, column=1, padx=(2, 0))
        self.row += 1
        self.bind_value_entry(entry, var, lo, hi, (hi - lo) / steps)
        return entry

    def bind_value_entry(self, entry, var, lo, hi, step):
        """让数值输入框和滑块的变量互相同步。
        悬停 → 显示输入框底色；点进去 → 出现强调色边框，可以输入；
        回车或点别处 → 确认；Esc → 放弃修改。
        输入的值会按滑块的步长取整，超出范围会被限制在范围内。"""
        state = {"hover": False, "focus": False}

        def fmt(value):
            return "%g" % round(value, 4)

        def show(value):
            entry.delete(0, "end")
            entry.insert(0, fmt(value))

        def paint():
            active = state["hover"] or state["focus"]
            entry.configure(fg_color=FIELD_BG if active else PANEL_BG,
                            border_width=1 if state["focus"] else 0,
                            border_color=ACCENT,
                            text_color=TEXT if active else MUTED)

        def refresh(*_):
            # 拖动滑块时同步文字；正在输入时不去覆盖用户打的字
            if not state["focus"]:
                show(var.get())

        def commit():
            try:
                typed = float(entry.get().strip())
            except ValueError:
                self.set_status("请输入数字喵～", "warn")
                show(var.get())
                return
            snapped = round(lo + round((typed - lo) / step) * step, 4)
            final = min(hi, max(lo, snapped))
            if final != snapped:
                self.set_status("超出范围，已调整为 %s（范围 %s～%s）"
                                % (fmt(final), fmt(lo), fmt(hi)), "warn")
            var.set(final)
            show(final)

        def on_hover(hover):
            state["hover"] = hover
            paint()

        def on_focus_in(_event):
            state["focus"] = True
            paint()

        def on_focus_out(_event):
            state["focus"] = False
            commit()
            paint()

        def on_return(_event):
            commit()
            self.root.focus_set()          # 离开输入框，边框随之消失

        def on_escape(_event):
            show(var.get())
            self.root.focus_set()

        entry.bind("<Enter>", lambda e: on_hover(True))
        entry.bind("<Leave>", lambda e: on_hover(False))
        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)
        entry.bind("<Return>", on_return)
        entry.bind("<KP_Enter>", on_return)
        entry.bind("<Escape>", on_escape)
        var.trace_add("write", refresh)
        show(var.get())
        paint()

    def build_bottom_bar(self):
        bar = ctk.CTkFrame(self.root, fg_color="transparent")
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 16))
        bar.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(bar, text="", font=self.font, anchor="w",
                                         text_color=MUTED)
        self.status_label.grid(row=0, column=0, sticky="ew", padx=(4, 12))

        def button(text, command, col, primary=False):
            b = ctk.CTkButton(
                bar, text=text, command=command, height=36, corner_radius=10,
                width=124 if primary else 92,
                font=self.font_bold if primary else self.font,
                fg_color=ACCENT if primary else FIELD_BG,
                hover_color=ACCENT_HOVER if primary else FIELD_HOVER,
                text_color="#FFFFFF" if primary else TEXT,
                text_color_disabled=("#B8B8BE", "#6E6E73"))
            b.grid(row=0, column=col, padx=(8, 0))
            return b

        self.buttons = [button("清空", self.clear, 1),
                        button("预览", self.preview, 2),
                        button("复制图片", self.copy, 3),
                        button("保存为 PNG", self.save, 4, primary=True)]

    # ---------- 状态栏 / 忙碌状态 ----------
    def set_status(self, msg, kind="info"):
        """在左下角状态栏显示提示。kind：info / success / warn / error"""
        self.status_label.configure(text=STATUS_ICONS[kind] + msg,
                                    text_color=STATUS_COLORS[kind])
        self.root.update_idletasks()

    def set_busy(self, busy):
        self.busy = busy
        for b in self.buttons:
            b.configure(state="disabled" if busy else "normal")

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
        size = round(self.size_var.get() * 2) / 2
        mp = max(0.5, min(round(self.mp_var.get()), MAX_OUTPUT_MP))
        theme = THEMES[THEME_MAP[self.theme_var.get()]]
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


def main():
    ctk.set_appearance_mode("system")      # 跟随系统的深色 / 浅色模式
    root = ctk.CTk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
