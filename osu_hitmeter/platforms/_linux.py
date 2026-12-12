"""Linux / X11：通过 XShape 把窗口输入区域置空实现点击穿透。"""

import ctypes
import ctypes.util


def prepare_window(root):
    """X11 下无需额外处理；窗口类型由 overlay 自己设置。"""
    return True


def set_click_through(root, enable):
    try:
        x11name = ctypes.util.find_library("X11")
        xextname = ctypes.util.find_library("Xext")
        if not x11name or not xextname:
            raise OSError("找不到 libX11/libXext")
        x11 = ctypes.CDLL(x11name)
        xext = ctypes.CDLL(xextname)

        x11.XOpenDisplay.restype = ctypes.c_void_p
        dpy = x11.XOpenDisplay(None)
        if not dpy:
            raise OSError("XOpenDisplay 失败（不是 X11/XWayland？）")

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

        ShapeInput, ShapeSet, Unsorted = 2, 0, 0
        root_win = x11.XDefaultRootWindow(dpy)

        def apply(win):
            if enable:
                # 空输入区域 => 鼠标事件穿透到下层窗口
                combine(dpy, win, ShapeInput, 0, 0, None, 0, ShapeSet, Unsorted)
            else:
                combine_mask(dpy, win, ShapeInput, 0, 0, 0, ShapeSet)
            ret = ctypes.c_ulong()
            parent = ctypes.c_ulong()
            kids = ctypes.POINTER(ctypes.c_ulong)()
            count = ctypes.c_uint()
            if x11.XQueryTree(dpy, win, ctypes.byref(ret), ctypes.byref(parent),
                              ctypes.byref(kids), ctypes.byref(count)):
                for i in range(count.value):
                    apply(kids[i])
                if kids:
                    x11.XFree(kids)

        # Tk 的 toplevel 外面还包了一层 wrapper，从最顶层祖先开始设置
        top = root.winfo_id()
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

        apply(top)
        x11.XFlush(dpy)
        root.update()
        return True
    except Exception:
        return False
