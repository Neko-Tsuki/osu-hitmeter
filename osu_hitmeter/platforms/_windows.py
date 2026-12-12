"""Windows：用扩展窗口样式实现点击穿透。"""

import ctypes

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000

HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


def _user32():
    return ctypes.windll.user32


def _toplevel_hwnd(root):
    user32 = _user32()
    hwnd = root.winfo_id()
    parent = user32.GetParent(hwnd)
    return parent if parent else hwnd


def _get_style(hwnd):
    user32 = _user32()
    try:
        get_long = user32.GetWindowLongPtrW
        get_long.restype = ctypes.c_longlong
        return int(get_long(hwnd, GWL_EXSTYLE))
    except AttributeError:
        get_long = user32.GetWindowLongW
        get_long.restype = ctypes.c_long
        return int(get_long(hwnd, GWL_EXSTYLE))


def _set_style(hwnd, style):
    user32 = _user32()
    try:
        set_long = user32.SetWindowLongPtrW
        set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong]
        set_long.restype = ctypes.c_longlong
        set_long(hwnd, GWL_EXSTYLE, style)
    except AttributeError:
        set_long = user32.SetWindowLongW
        set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        set_long.restype = ctypes.c_long
        set_long(hwnd, GWL_EXSTYLE, style)


def prepare_window(root):
    """让窗口不出现在任务栏 / Alt-Tab，并保持置顶。"""
    try:
        hwnd = _toplevel_hwnd(root)
        style = _get_style(hwnd)
        style = (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
        _set_style(hwnd, style)
        user32 = _user32()
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        return True
    except Exception:
        return False


def set_click_through(root, enable):
    try:
        hwnd = _toplevel_hwnd(root)
        style = _get_style(hwnd)
        if enable:
            style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
            style &= ~WS_EX_APPWINDOW
        else:
            style &= ~(WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW)
        _set_style(hwnd, style)
        return True
    except Exception:
        return False
