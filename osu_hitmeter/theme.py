"""配色与字体。"""

# osu! 风格配色
C_BG = "#1b1b21"
C_BG2 = "#26262e"
C_FG = "#f2f2f5"
C_DIM = "#8d8d99"
C_PINK = "#ff66aa"
C_EARLY = "#66ccff"
C_LATE = "#ff9e66"
C_GREAT = "#7ee787"
C_OK = "#66ccff"
C_MEH = "#e3c14b"
C_MISS = "#ff5f5f"
C_320 = "#e9e9f2"

MODE_NAMES = {0: "osu!", 1: "taiko", 2: "catch", 3: "mania"}

FAMILY = "TkDefaultFont"

_CANDIDATES = {
    "win32": ["Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Arial"],
    "darwin": ["PingFang SC", "Hiragino Sans GB", "Helvetica Neue", "Arial"],
}
_LINUX = ["Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Micro Hei",
          "Noto Sans", "DejaVu Sans"]


def init_fonts(root):
    """在 Tk 根窗口创建后挑选一个可用的中文字体。"""
    global FAMILY
    try:
        import tkinter.font as tkfont
        available = {f.strip() for f in tkfont.families(root)}
    except Exception:
        return FAMILY

    import sys
    if sys.platform.startswith("win"):
        choices = _CANDIDATES["win32"]
    elif sys.platform == "darwin":
        choices = _CANDIDATES["darwin"]
    else:
        choices = _LINUX
    for name in choices:
        if name in available:
            FAMILY = name
            break
    return FAMILY


def font(size, weight=None):
    if weight:
        return (FAMILY, size, weight)
    return (FAMILY, size)
