#!/usr/bin/env python3
import argparse
import io
import math
import os
import subprocess
import sys
import tempfile

try:
    import Quartz
    import CoreText as CT
    from AppKit import (NSBitmapImageRep, NSFont, NSAttributedString,
                        NSMutableAttributedString)
except ImportError:
    raise SystemExit("缺少 PyObjC，请先在终端执行：\n"
                     "pip3 install pyobjc-framework-Cocoa pyobjc-framework-Quartz "
                     "pyobjc-framework-CoreText")

try:
    from AppKit import NSBitmapImageFileTypePNG
except ImportError:
    NSBitmapImageFileTypePNG = 4

from pygments import lex
from pygments.lexers import get_lexer_by_name, get_lexer_for_filename, TextLexer
from pygments.token import Token
from pygments.util import ClassNotFound
from PIL import Image, ImageDraw

# ---------- 可调参数 ----------
DEFAULT_MP = 12.0                       # 默认输出像素（百万像素）
DEFAULT_SS = 2                          # 默认超采样倍数：12MP × 2×2 = 先渲染 48MP，再缩回 12MP
DEFAULT_WEIGHT = 1                      # 默认字重：0 常规 / 1 中等 / 2 半粗
Image.MAX_IMAGE_PIXELS = None           # 超大图不触发 Pillow 的大图警告
RESAMPLE = Image.LANCZOS                # 缩回最终分辨率的方法；想要更柔和可改成 Image.BOX
MAX_OUTPUT_MP = 20.0                    # 最终输出的像素上限（百万像素）
MAX_RENDER_PIXELS = 100_000_000         # 超采样大图的像素上限，超过会自动降低超采样倍数
LINE_HEIGHT = 1.27                      # 行高 = 字号 × 这个数（按 Xcode 截屏量出来的）
WEIGHT_PAIRS = [(0.0, 0.3),             # 常规：正文 Regular，关键字 Semibold（Xcode 默认）
                (0.23, 0.4),            # 中等：正文 Medium，关键字 Bold
                (0.3, 0.56)]            # 半粗：正文 Semibold，关键字 Heavy
STROKES = [0.0, 1.2, 2.4]               # 加厚：无 / 轻 / 中（描边占字号的百分比）
TITLE_SCALE = 0.8                       # 左上角小标签的字号 = 代码字号 × 这个数
TITLE_WEIGHT = -0.4                     # 小标签字重：-0.4 细体，-0.2 偏细，0 常规


# ---------- 配色（亮色取自 Xcode 截屏，暗色参考 Xcode 默认暗色） ----------
def make_tokens(c):
    return {
        Token.Comment: (c["comment"], False),
        Token.Keyword: (c["kw"], True),
        Token.Keyword.Constant: (c["kw"], True),
        Token.Keyword.Type: (c["type"], False),
        Token.Operator.Word: (c["kw"], True),
        Token.Name.Class: (c["type"], False),
        Token.Name.Function: (c["func"], False),
        Token.Name.Decorator: (c["deco"], False),
        Token.Literal.String: (c["string"], False),
        Token.Literal.Number: (c["number"], False),
    }


THEMES = {
    "light": dict(
        bg="#FFFFFF", text="#262626", header="#F4F4F5", border="#D9D9DC",
        lineno="#A8A8A8", title="#3C3C43", label="#8E8E93",
        tokens=make_tokens(dict(
            comment="#6A6F82", kw="#B4346C", string="#B93A29", number="#3375B2",
            type="#285F76", func="#285F76", deco="#643820"))),
    "dark": dict(
        bg="#1F1F24", text="#FFFFFF", header="#2A2A30", border="#3A3A41",
        lineno="#6C6C74", title="#D8D8DC", label="#9A9AA0",
        tokens=make_tokens(dict(
            comment="#7F8C98", kw="#FC5FA3", string="#FC6A5D", number="#D0BF69",
            type="#5DD8FF", func="#67B7A4", deco="#FD8F3F"))),
}


def style_for(ttype, theme):
    # 沿着 token 的父类一路往上找，直到命中配色表（Token 本身是空元组，为假值）
    while ttype:
        if ttype in theme["tokens"]:
            return theme["tokens"][ttype]
        ttype = ttype.parent
    return theme["text"], False


# ---------- CoreText / CoreGraphics 小工具 ----------
def rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


_make_color = getattr(Quartz, "CGColorCreateSRGB", None) or Quartz.CGColorCreateGenericRGB


def cgcolor(hexstr):
    r, g, b = rgb(hexstr)
    return _make_color(r, g, b, 1.0)


def make_line(segments, fonts, stroke=0.0):
    """segments: [(文字, 颜色, 是否加粗)]，返回 CTLine"""
    s = NSMutableAttributedString.alloc().init()
    for text, color, bold in segments:
        col = cgcolor(color)
        attrs = {CT.kCTFontAttributeName: fonts["bold" if bold else "mono"],
                 CT.kCTForegroundColorAttributeName: col}
        if stroke:
            attrs[CT.kCTStrokeWidthAttributeName] = -stroke   # 负数 = 填充 + 描边
            attrs[CT.kCTStrokeColorAttributeName] = col
        s.appendAttributedString_(
            NSAttributedString.alloc().initWithString_attributes_(text, attrs))
    return CT.CTLineCreateWithAttributedString(s)


def line_width(line):
    r = CT.CTLineGetTypographicBounds(line, None, None, None)
    return float(r[0]) if isinstance(r, (tuple, list)) else float(r)


def render(code, title, lexer, theme, size=11, mp=DEFAULT_MP, show_lines=True,
           dots=False, weight=DEFAULT_WEIGHT, boost=1, title_style="corner", ss=DEFAULT_SS):
    """size：文档里的字号（pt），只决定图片放进文档后的大小，和清晰度无关；
    mp：最终输出的总像素数（百万像素），最大 MAX_OUTPUT_MP；
    ss：超采样倍数，先渲染成「输出的 ss 倍宽高」，再缩回输出大小；1 表示不超采样；
    weight：0 常规 / 1 中等 / 2 半粗；boost：0 无 / 1 轻 / 2 中（额外加厚）；
    title：文件名，None 表示不显示；title_style："corner" 左上角小标签 / "bar" 顶部标题栏。
    返回的图片带有 info["px_per_pt"]（每 pt 多少像素）和 info["ss"]（实际用的超采样倍数）"""
    S = float(size)
    base_w, bold_w = WEIGHT_PAIRS[weight]
    stroke = STROKES[boost]

    # 字体：直接向系统要 SF Mono / SF Pro，不依赖文件路径
    mono = NSFont.monospacedSystemFontOfSize_weight_(S, base_w)
    bold = NSFont.monospacedSystemFontOfSize_weight_(S, bold_w)
    digit = NSFont.monospacedDigitSystemFontOfSize_weight_(S * 0.9, 0.0)
    ui = NSFont.systemFontOfSize_weight_(S * 0.95, 0.3)                 # 顶部标题栏用
    tag = NSFont.systemFontOfSize_weight_(S * TITLE_SCALE, TITLE_WEIGHT)  # 左上角小标签用
    code_fonts = {"mono": mono, "bold": bold}
    digit_fonts = {"mono": digit, "bold": digit}
    ui_fonts = {"mono": ui, "bold": ui}
    tag_fonts = {"mono": tag, "bold": tag}

    # 切分成行
    lines = [[]]
    for ttype, val in lex(code, lexer):
        color, is_bold = style_for(ttype, theme)
        for i, part in enumerate(val.split("\n")):
            if i > 0:
                lines.append([])
            if part:
                lines[-1].append((part, color, is_bold))
    if not lines[-1]:
        lines.pop()

    ct_lines, max_w = [], 0.0
    for ln in lines:
        if ln:
            cl = make_line(ln, code_fonts, stroke)
            max_w = max(max_w, line_width(cl))
        else:
            cl = None
        ct_lines.append(cl)

    # 版面尺寸（单位：pt）
    line_h = S * LINE_HEIGHT
    pad = S * 1.3
    pad_v = S * 1.0
    corner = bool(title) and title_style == "corner"

    title_line, title_w = None, 0.0
    tag_baseline = 0.0
    if not title:
        header_h, top_gap = 0, pad_v
    elif corner:
        tag_baseline = S * 0.9 + tag.capHeight()
        header_h = round(tag_baseline + S * 0.45)
        top_gap = S * 0.35
        title_line = make_line([(title, theme["label"], False)], tag_fonts)
        title_w = line_width(title_line)
    else:
        header_h, top_gap = round(S * 2.7), pad_v
        title_line = make_line([(title, theme["title"], False)], ui_fonts)
        title_w = line_width(title_line)
    code_top = header_h + top_gap

    num_w = 0.0
    if show_lines:
        digits = "0" * len(str(len(lines)))
        num_w = line_width(make_line([(digits, theme["lineno"], False)], digit_fonts))
    text_x = pad + num_w + (S * 1.2 if show_lines else 0)
    W = int(math.ceil(max(text_x + max_w + pad, S * 24, title_w + pad * 2)))
    H = int(math.ceil(code_top + len(lines) * line_h + pad_v))
    hair = 0.5                                   # 细线宽度（pt）

    # 按目标兆像素反推放大倍数（每 pt 多少像素）
    mp = max(0.05, min(float(mp), MAX_OUTPUT_MP))
    scale = math.sqrt(mp * 1e6 / (W * H))
    ow, oh = int(math.ceil(W * scale)), int(math.ceil(H * scale))   # 最终输出的像素
    Wc, Hc = ow / scale, oh / scale              # 画布尺寸（pt），比 W、H 略大不到 1 个像素

    # 超采样：先渲染成输出的 ss 倍宽高，最后缩回；太大就自动降低倍数
    while ss > 1 and ow * oh * ss * ss > MAX_RENDER_PIXELS:
        ss -= 1
    R = scale * ss                               # 实际渲染倍数

    # 不透明的位图上下文（不透明才会触发字体平滑）
    cs = Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB)
    ctx = Quartz.CGBitmapContextCreate(
        None, ow * ss, oh * ss, 8, 0, cs,
        Quartz.kCGImageAlphaNoneSkipFirst | Quartz.kCGBitmapByteOrder32Little)
    if ctx is None:
        raise RuntimeError("内存不够，创建不了这么大的画布，请降低输出 MP 或超采样倍数")
    Quartz.CGContextScaleCTM(ctx, R, R)
    for name in ("CGContextSetAllowsFontSmoothing", "CGContextSetShouldSmoothFonts",
                 "CGContextSetAllowsAntialiasing", "CGContextSetShouldAntialias",
                 "CGContextSetAllowsFontSubpixelPositioning",
                 "CGContextSetShouldSubpixelPositionFonts",
                 "CGContextSetAllowsFontSubpixelQuantization",
                 "CGContextSetShouldSubpixelQuantizeFonts"):
        fn = getattr(Quartz, name, None)
        if fn:
            fn(ctx, True)

    def fill_rect(x, y, w, h, color):             # y 从顶部往下数
        r, g, b = rgb(color)
        Quartz.CGContextSetRGBFillColor(ctx, r, g, b, 1.0)
        Quartz.CGContextFillRect(ctx, Quartz.CGRectMake(x, Hc - y - h, w, h))

    def snap(v):                                  # 基线对齐到「最终输出」的像素格
        return round(v * scale) / scale

    def draw_line(cl, x, baseline_y):
        Quartz.CGContextSetTextPosition(ctx, x, Hc - snap(baseline_y))
        CT.CTLineDraw(cl, ctx)

    fill_rect(0, 0, Wc, Hc, theme["bg"])

    # 文件名
    if title and corner:
        draw_line(title_line, pad, tag_baseline)              # 左上角小标签
    elif title:
        fill_rect(0, 0, Wc, header_h, theme["header"])         # 顶部标题栏
        fill_rect(0, header_h - hair, Wc, hair, theme["border"])
        draw_line(title_line, (W - title_w) / 2, header_h / 2 + ui.capHeight() / 2)
        if dots:
            for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
                cx, cy, r = pad + i * S * 1.5, header_h / 2, S * 0.38
                red, green, blue = rgb(c)
                Quartz.CGContextSetRGBFillColor(ctx, red, green, blue, 1.0)
                Quartz.CGContextFillEllipseInRect(
                    ctx, Quartz.CGRectMake(cx - r, Hc - cy - r, 2 * r, 2 * r))

    # 代码正文
    asc, desc = mono.ascender(), -mono.descender()
    offset = (line_h - (asc + desc)) / 2 + asc    # 基线在行内的位置
    for i, cl in enumerate(ct_lines):
        baseline = code_top + i * line_h + offset
        if show_lines:
            nl = make_line([(str(i + 1), theme["lineno"], False)], digit_fonts)
            draw_line(nl, pad + num_w - line_width(nl), baseline)
        if cl is not None:
            draw_line(cl, text_x, baseline)

    # 取出大图，再缩回最终输出大小
    cg_img = Quartz.CGBitmapContextCreateImage(ctx)
    rep = NSBitmapImageRep.alloc().initWithCGImage_(cg_img)
    data = rep.representationUsingType_properties_(NSBitmapImageFileTypePNG, {})
    img = Image.open(io.BytesIO(bytes(data)))
    img.load()
    icc = img.info.get("icc_profile")
    del data, rep, cg_img, ctx                    # 尽早释放大块内存
    if img.mode != "RGB":
        img = img.convert("RGB")
    if ss > 1:
        img = img.resize((ow, oh), RESAMPLE)

    # 圆角 + 透明四角 + 细边框（图越大，圆角边缘的像素越细，超采样倍数可以越低）
    PW, PH = img.size
    r = int(S * scale * 0.7)
    bw = max(1, round(scale * hair))
    npx = PW * PH
    k = 4 if npx <= 3e6 else (2 if npx <= 8e6 else 1)
    big = Image.new("L", (PW * k, PH * k), 0)
    ImageDraw.Draw(big).rounded_rectangle(
        (0, 0, PW * k - 1, PH * k - 1), radius=r * k, fill=255)
    mask = big.resize((PW, PH), Image.LANCZOS) if k > 1 else big
    out = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    del img, big, mask

    ring = Image.new("RGBA", (PW * k, PH * k), (0, 0, 0, 0))
    ImageDraw.Draw(ring).rounded_rectangle(
        (0, 0, PW * k - 1, PH * k - 1), radius=r * k,
        outline=theme["border"], width=bw * k)
    out.alpha_composite(ring.resize((PW, PH), Image.LANCZOS) if k > 1 else ring)
    del ring

    if icc:
        out.info["icc_profile"] = icc          # 保留颜色配置，颜色才和 Xcode 截屏一致
    out.info["px_per_pt"] = scale
    out.info["ss"] = ss
    return out


def save_png(img, path):
    px_per_pt = img.info.get("px_per_pt", 2)
    kw = {"dpi": (72 * px_per_pt, 72 * px_per_pt)}   # 写入 dpi，Word 里大小才正常
    if img.info.get("icc_profile"):
        kw["icc_profile"] = img.info["icc_profile"]
    img.save(path, **kw)


DEFAULT_NAME = "Main.java"                      # 从标准输入读取时默认显示的文件名（和图形界面一致）


def read_code(path, quiet=False):
    """path 为空或 "-" 时从标准输入读取；在终端里直接运行时先给一句提示"""
    if path and path != "-":
        with open(path, encoding="utf-8") as f:
            return f.read()
    if sys.stdin.isatty() and not quiet:
        print("粘贴代码，按 Ctrl-D 结束：", file=sys.stderr)
    return sys.stdin.read()


def copy_png(path):
    """把 PNG 图片放进系统剪贴板，可以直接粘贴到 Word、PPT"""
    path = os.path.abspath(path).replace("\\", "\\\\").replace('"', '\\"')
    script = 'set the clipboard to (read (POSIX file "%s") as «class PNGf»)' % path
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "未知错误")


def main():
    ap = argparse.ArgumentParser(
        description="把代码变成 Xcode 风格的图片",
        epilog="示例：\n"
               "  code2img Main.java                        在源文件旁生成 Main.png\n"
               "  pbpaste | code2img -n Main.java -t dark   剪贴板里的代码 → 暗色图片 → 剪贴板\n"
               "  code2img -t dark                          回车后粘贴代码，Ctrl-D 结束",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?",
                    help="代码文件路径；省略或写 - 则从标准输入读取（粘贴或管道）")
    ap.add_argument("-n", "--name",
                    help="显示的文件名（默认用原文件名；从标准输入读取时默认 %s）" % DEFAULT_NAME)
    ap.add_argument("-l", "--lang", help="语言，如 swift / python / java（默认按扩展名猜）")
    ap.add_argument("-t", "--theme", choices=THEMES, default="light")
    ap.add_argument("-s", "--size", type=float, default=11,
                    help="文档里的字号（pt），只决定大小，不影响清晰度，默认 11")
    ap.add_argument("--mp", type=float, default=DEFAULT_MP,
                    help="输出总像素数（百万像素），最大 %g，默认 %g" % (MAX_OUTPUT_MP, DEFAULT_MP))
    ap.add_argument("--ss", type=int, choices=[1, 2, 3, 4], default=DEFAULT_SS,
                    help="超采样倍数，默认 %d；1 表示不超采样" % DEFAULT_SS)
    ap.add_argument("-w", "--weight", choices=["regular", "medium", "semibold"],
                    default=["regular", "medium", "semibold"][DEFAULT_WEIGHT],
                    help="字重，默认 medium")
    ap.add_argument("--boost", type=int, choices=[0, 1, 2], default=1,
                    help="额外加厚：0 无 / 1 轻（默认） / 2 中")
    ap.add_argument("--title-style", choices=["corner", "bar"], default="corner",
                    help="corner 左上角小标签（默认） / bar 顶部标题栏")
    ap.add_argument("-o", "--out",
                    help="输出图片路径（从标准输入读取且没有 -o 时，默认复制到剪贴板）")
    ap.add_argument("-c", "--copy", action="store_true",
                    help="把图片复制到剪贴板（单独使用时不保存文件，和 -o 一起用则两者都做）")
    ap.add_argument("--open", action="store_true", help="生成后用系统「预览」打开")
    ap.add_argument("-q", "--quiet", action="store_true", help="安静模式：只在出错时输出")
    ap.add_argument("--no-title", action="store_true", help="不显示文件名")
    ap.add_argument("--no-lines", action="store_true", help="不显示行号")
    ap.add_argument("--dots", action="store_true", help="顶部标题栏左侧显示三个小圆点")
    args = ap.parse_args()

    from_stdin = args.file in (None, "-")
    try:
        code = read_code(args.file, args.quiet).expandtabs(4).rstrip("\n")
    except (OSError, UnicodeDecodeError) as e:
        raise SystemExit("读取失败：%s" % e)
    if not code.strip():
        raise SystemExit("没有读到代码")

    name = args.name or (DEFAULT_NAME if from_stdin else os.path.basename(args.file))
    try:
        lexer = (get_lexer_by_name(args.lang) if args.lang
                 else get_lexer_for_filename(name, code))
    except ClassNotFound:
        lexer = TextLexer()

    title = None if args.no_title else name
    if args.out:
        out_path = args.out
    elif from_stdin or args.copy:
        out_path = None
    else:
        out_path = os.path.splitext(args.file)[0] + ".png"
    to_clipboard = args.copy or (from_stdin and not args.out)
    weight = {"regular": 0, "medium": 1, "semibold": 2}[args.weight]
    try:
        img = render(code, title, lexer, THEMES[args.theme], args.size, args.mp,
                     not args.no_lines, args.dots, weight, args.boost,
                     args.title_style, args.ss)
    except RuntimeError as e:
        raise SystemExit("出错了：%s" % e)

    # 不保存文件、只复制或预览时，借用系统临时目录里的文件
    path = out_path or (os.path.join(tempfile.gettempdir(), "code2img_tmp.png")
                        if (to_clipboard or args.open) else None)
    if path:
        save_png(img, path)
    if to_clipboard:
        try:
            copy_png(path)
        except RuntimeError as e:
            raise SystemExit("复制失败：%s" % e)
    if args.open:
        subprocess.run(["open", path])

    if not args.quiet:
        done = []
        if out_path:
            done.append("已保存到 " + out_path)
        if to_clipboard:
            done.append("已复制到剪贴板")
        if args.open:
            done.append("已在「预览」中打开")
        w, h = img.size
        ss = img.info.get("ss", 1)
        note = "超采样 %d×" % ss
        if ss != args.ss:
            note += "，图片太大，已从 %d× 自动降低" % args.ss
        print("%s · %d×%d（%.1f MP），%s" % ("，".join(done), w, h, w * h / 1e6, note))


if __name__ == "__main__":
    main()