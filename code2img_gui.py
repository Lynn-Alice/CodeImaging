import os
import subprocess
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from pygments.lexers import (get_lexer_by_name, get_lexer_for_filename,
                             guess_lexer, TextLexer)
from pygments.util import ClassNotFound

from code2img import render, save_png, THEMES, MAX_OUTPUT_MP

LANGS = ["自动识别", "python", "java", "swift", "javascript", "typescript",
         "c", "cpp", "html", "css", "sql", "bash", "json", "kotlin", "go", "rust"]
WEIGHT_MAP = {"常规": 0, "中等": 1, "半粗": 2}
BOOST_MAP = {"无": 0, "轻": 1, "中": 2}
SS_MAP = {"关": 1, "2×": 2, "3×": 3, "4×": 4}
TITLE_MAP = {"左上角小标签": "corner", "顶部标题栏": "bar", "不显示": None}


class App:
    """这是一个 Python 类（不是接口），负责整个窗口"""

    def __init__(self, root):
        self.root = root
        root.title("代码转图片")
        root.geometry("900x690")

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
        self.mp_var = tk.StringVar(value="6")
        ttk.Spinbox(opt, from_=1, to=MAX_OUTPUT_MP, increment=1, textvariable=self.mp_var,
                    width=6).grid(row=2, column=1, sticky="w", padx=4, pady=(8, 0))

        ttk.Label(opt, text="超采样").grid(row=2, column=2, pady=(8, 0))
        self.ss_var = tk.StringVar(value="3×")
        ttk.Combobox(opt, textvariable=self.ss_var, values=list(SS_MAP),
                     width=5, state="readonly").grid(row=2, column=3, padx=(4, 16), pady=(8, 0))

        self.dots_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="顶部标题栏左侧小圆点", variable=self.dots_var).grid(
            row=2, column=4, columnspan=4, sticky="w", pady=(8, 0))

        # ---- 代码输入区 ----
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

        # ---- 按钮区 ----
        btn = ttk.Frame(root, padding=10)
        btn.pack(fill="x")
        ttk.Button(btn, text="清空", command=lambda: self.text.delete("1.0", "end")).pack(side="left")
        self.status = tk.StringVar(value="")
        ttk.Label(btn, textvariable=self.status).pack(side="left", padx=12)
        ttk.Button(btn, text="保存为 PNG", command=self.save).pack(side="right")
        ttk.Button(btn, text="复制图片", command=self.copy).pack(side="right", padx=8)
        ttk.Button(btn, text="预览", command=self.preview).pack(side="right")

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
        code = self.text.get("1.0", "end-1c").expandtabs(4).rstrip("\n")
        if not code.strip():
            messagebox.showwarning("提示", "先把代码粘贴进来喵～")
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
            mp = 6.0
        mp = max(0.5, min(mp, MAX_OUTPUT_MP))
        theme = THEMES["dark" if self.theme_var.get() == "暗色" else "light"]
        ss = SS_MAP.get(self.ss_var.get(), 3)
        weight = WEIGHT_MAP.get(self.weight_var.get(), 0)
        boost = BOOST_MAP.get(self.boost_var.get(), 1)

        self.status.set("渲染中，请稍等…")
        self.root.update()
        try:
            img = render(code, title, self.pick_lexer(code, name), theme, size, mp,
                         self.lines_var.get(), self.dots_var.get(), weight, boost,
                         style or "corner", ss)
        except RuntimeError as e:
            self.status.set("")
            messagebox.showerror("出错了", str(e))
            return None
        w, h = img.size
        self.status.set("完成：%d×%d 像素（%.1f MP），超采样 %d×"
                        % (w, h, w * h / 1e6, img.info.get("ss", 1)))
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
            return
        save_png(img, path)
        messagebox.showinfo("完成", "已保存到：\n" + path)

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

    def copy(self):
        path = self.temp_png()
        if not path:
            return
        script = f'set the clipboard to (read (POSIX file "{path}") as «class PNGf»)'
        subprocess.run(["osascript", "-e", script])
        messagebox.showinfo("完成", "已复制，可以直接去 Word 里粘贴喵～")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()