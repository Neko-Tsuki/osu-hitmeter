"""Linux / X11：通过 XShape 把窗口输入区域置空实现点击穿透。

另外用 XGrabKey 注册一个全局热键（默认 Win+A），在穿透模式下按下时
临时把输入区域还回来，方便右键改设置。热键不会抢游戏里的按键，
因为它只处理带 Super 的组合键。
"""

import ctypes
import ctypes.util

DEFAULT_HOTKEY = "super+a"

_SHAPE_INPUT = 2
_SHAPE_SET = 0
_UNSORTED = 0

# X11 常量
_GrabModeAsync = 1
_GrabModeSync = 0
_LockMask = 1 << 1
_Mod1Mask = 1 << 3
_Mod4Mask = 1 << 6
_KeyPress = 2
_KeyRelease = 3
_XK_a = 0x0061
_XK_A = 0x0041


def _load():
    x11name = ctypes.util.find_library("X11")
    xextname = ctypes.util.find_library("Xext")
    if not x11name or not xextname:
        raise OSError("找不到 libX11/libXext")
    x11 = ctypes.CDLL(x11name)
    xext = ctypes.CDLL(xextname)

    x11.XOpenDisplay.restype = ctypes.c_void_p
    dpy = x11.XOpenDisplay(None)
    if not dpy:
        raise OSError("XOpenDisplay 失败（不是 X11/XWayland 会话？）")

    combine = xext.XShapeCombineRectangles
    combine.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                        ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                        ctypes.c_int, ctypes.c_int, ctypes.c_int]
    combine.restype = None

    combine_mask = xext.XShapeCombineMask
    combine_mask.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_ulong,
                             ctypes.c_int]
    combine_mask.restype = None

    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XFlush.restype = None
    x11.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                               ctypes.POINTER(ctypes.c_ulong),
                               ctypes.POINTER(ctypes.c_ulong),
                               ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
                               ctypes.POINTER(ctypes.c_uint)]
    x11.XQueryTree.restype = ctypes.c_int
    x11.XFree.argtypes = [ctypes.c_void_p]
    x11.XFree.restype = ctypes.c_int
    x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    return x11, xext, dpy


def _top_ancestor(x11, dpy, win, root_win):
    top = win
    for _ in range(10):
        ret = ctypes.c_ulong()
        parent = ctypes.c_ulong()
        kids = ctypes.POINTER(ctypes.c_ulong)()
        count = ctypes.c_uint()
        if not x11.XQueryTree(dpy, top, ctypes.byref(ret),
                              ctypes.byref(parent), ctypes.byref(kids),
                              ctypes.byref(count)):
            break
        if kids:
            x11.XFree(kids)
        if not parent.value or parent.value == root_win:
            break
        top = parent.value
    return top


def _apply(x11, xext, dpy, win, enable):
    if enable:
        # 空输入区域 => 鼠标事件穿透到下层窗口
        xext.XShapeCombineRectangles(dpy, win, _SHAPE_INPUT, 0, 0, None, 0,
                                     _SHAPE_SET, _UNSORTED)
    else:
        xext.XShapeCombineMask(dpy, win, _SHAPE_INPUT, 0, 0, 0, _SHAPE_SET)


def prepare_window(root):
    """X11 下窗口类型由 overlay 自己设置。"""
    return True


def set_click_through(root, enable):
    try:
        x11, xext, dpy = _load()
        root_win = x11.XDefaultRootWindow(dpy)

        def walk(win):
            _apply(x11, xext, dpy, win, enable)
            ret = ctypes.c_ulong()
            parent = ctypes.c_ulong()
            kids = ctypes.POINTER(ctypes.c_ulong)()
            count = ctypes.c_uint()
            if x11.XQueryTree(dpy, win, ctypes.byref(ret), ctypes.byref(parent),
                              ctypes.byref(kids), ctypes.byref(count)):
                for i in range(count.value):
                    walk(kids[i])
                if kids:
                    x11.XFree(kids)

        # Tk 的 toplevel 外面还包了一层 wrapper，从最顶层祖先开始设置
        walk(_top_ancestor(x11, dpy, root.winfo_id(), root_win))
        x11.XFlush(dpy)
        root.update()
        return True
    except Exception:
        return False


class HotkeyWatcher:
    """在穿透模式下用全局热键临时放开鼠标。

    XGrabKey 对带 Super 的组合键几乎不会和游戏冲突；监听在独立线程，
    按下热键就调用 callback(False) 关闭穿透（窗口钉住鼠标），
    再按一次或点「恢复穿透」重新打开。
    """

    def __init__(self, root, callback, hotkey=DEFAULT_HOTKEY):
        self.root = root
        self.callback = callback
        self.hotkey = hotkey
        self._stop = False
        self._thread = None
        self._dpy = None
        self._grabbed = False

    def start(self):
        if not _parse(self.hotkey):
            return False
        import threading
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="hotkey")
        self._thread.start()
        return True

    def _run(self):
        try:
            x11, _xext, dpy = _load()
        except Exception:
            return
        self._dpy = dpy
        root_win = x11.XDefaultRootWindow(dpy)
        mods, key = _parse(self.hotkey)

        x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XKeysymToKeycode.restype = ctypes.c_ubyte
        code = x11.XKeysymToKeycode(dpy, key)
        if not code:
            return

        x11.XGrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint,
                                 ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int]
        x11.XUngrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint,
                                   ctypes.c_ulong]
        # 各种锁键组合都要抓，否则按住 NumLock 时热键失效
        for extra in (0, _LockMask, _Mod1Mask, _LockMask | _Mod1Mask):
            x11.XGrabKey(dpy, code, mods | extra, root_win, True,
                         _GrabModeAsync, _GrabModeAsync)
        x11.XFlush(dpy)
        self._grabbed = True
        self._code = code
        self._mods = mods

        # 事件循环包一层 Python 回调
        HANDLER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p,
                                   ctypes.c_void_p)
        x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        x11.XNextEvent.restype = ctypes.c_int

        x11.XPending.argtypes = [ctypes.c_void_p]
        x11.XPending.restype = ctypes.c_int

        ev_buf = (ctypes.c_char * 192)()

        while not self._stop:
            try:
                if x11.XPending(dpy) > 0:
                    x11.XNextEvent(dpy, ctypes.byref(ev_buf))
                    # XKeyEvent: type, serial, send_event, display, window, root,
                    # subwindow, time, x, y, x_root, y_root, state, keycode
                    typ = ctypes.cast(ev_buf, ctypes.POINTER(ctypes.c_int))[0]
                    if typ in (_KeyPress, _KeyRelease):
                        keycode = ctypes.cast(
                            ctypes.byref(ev_buf, 84),
                            ctypes.POINTER(ctypes.c_uint))[0] & 0xFF
                        state = ctypes.cast(
                            ctypes.byref(ev_buf, 80),
                            ctypes.POINTER(ctypes.c_uint))[0]
                        if keycode == code and typ == _KeyPress:
                            # 只在真的按了 Super+A 时触发
                            if state & _Mod4Mask:
                                self.root.after(0, self.callback)
                                # 等 UI 线程处理完，避免事件风暴
                                import time
                                time.sleep(0.15)
                else:
                    import time
                    time.sleep(0.02)
            except Exception:
                import time
                time.sleep(0.05)
        self._ungrab(x11, dpy, root_win, code, mods)

    def _ungrab(self, x11, dpy, root_win, code, mods):
        try:
            for extra in (0, _LockMask, _Mod1Mask, _LockMask | _Mod1Mask):
                x11.XUngrabKey(dpy, code, mods | extra, root_win)
            x11.XFlush(dpy)
        except Exception:
            pass
        self._grabbed = False

    def stop(self):
        self._stop = True


def _parse(hotkey):
    """把 "super+a" / "ctrl+alt+m" 解析成 (modifier mask, keysym)。"""
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    key_name = "a"
    for p in parts:
        if p in ("super", "win", "meta"):
            mods |= _Mod4Mask
        elif p in ("alt", "option"):
            mods |= _Mod1Mask
        elif p.startswith("ctrl") or p.startswith("control"):
            mods |= 1 << 2
        else:
            key_name = p
    if len(key_name) == 1:
        return mods, ord(key_name)
    return mods, _XK_a
