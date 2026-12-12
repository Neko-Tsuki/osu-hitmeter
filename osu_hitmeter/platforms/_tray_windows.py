"""Windows 托盘：shell32.Shell_NotifyIconW + 独立线程消息窗口。

菜单用原生 TrackPopupMenu，菜单项由 overlay 构建（与右键菜单共用）。
"""

import ctypes
import ctypes.wintypes as wt

WM_APP = 0x8000
WM_TRAYICON = WM_APP + 1
WM_COMMAND = 0x0111
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_RBUTTONUP = 0x0205
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_MESSAGE = 0x01
NIF_ICON = 0x02
NIF_TIP = 0x04
MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_CHECKED = 0x0008
MF_GRAYED = 0x0001
MF_POPUP = 0x0010
TPM_RIGHTBUTTON = 0x0002
TPM_BOTTOMALIGN = 0x0020
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040
IDI_APPLICATION = 32512
SM_CXSMICON = 49


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uTimeoutOrVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
    ]


class WindowsTray:
    def __init__(self, root, menu_spec, on_quit, tooltip):
        self.root = root
        self.menu_spec = menu_spec
        self.on_quit = on_quit
        self.tooltip = tooltip
        self.active = False
        self._hwnd = None
        self._thread_id = None

    def start(self):
        import threading
        t = threading.Thread(target=self._run, daemon=True, name="win-tray")
        t.start()
        import time
        for _ in range(100):
            if self.active:
                break
            time.sleep(0.01)
        return self.active

    def _run(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        shell32 = ctypes.windll.shell32
        self._thread_id = kernel32.GetCurrentThreadId()

        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, wt.HWND, wt.UINT,
                                     wt.WPARAM, wt.LPARAM)

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_TRAYICON:
                event = lparam & 0xFFFF
                if event in (WM_RBUTTONUP, WM_LBUTTONUP):
                    self.root.after(0, self._popup)
                elif event == WM_LBUTTONDBLCLK:
                    self.root.after(0, self._activate)
            elif msg == WM_COMMAND:
                self.root.after(0, self._dispatch, int(wparam) & 0xFFFF)
            elif msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc = WNDPROC(wndproc)
        hinst = kernel32.GetModuleHandleW(None)
        cls = WNDCLASSW()
        cls.lpfnWndProc = ctypes.cast(self._wndproc, ctypes.c_void_p)
        cls.hInstance = hinst
        cls.lpszClassName = "OsuHitmeterTrayWnd"
        user32.RegisterClassW(ctypes.byref(cls))

        hwnd = user32.CreateWindowExW(0, "OsuHitmeterTrayWnd",
                                      "osu-hitmeter", 0, 0, 0, 0, 0,
                                      None, None, hinst, None)
        if not hwnd:
            return
        self._hwnd = hwnd

        from .tray import icon_path
        size = user32.GetSystemMetrics(SM_CXSMICON)
        hicon = 0
        path = icon_path()
        if path and __import__("os").path.exists(path):
            hicon = user32.LoadImageW(None, path, IMAGE_ICON, size, size,
                                      LR_LOADFROMFILE)
        if not hicon:
            hicon = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
        self._hicon = hicon

        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = hicon
        nid.szTip = self.tooltip[:127]
        if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            return
        shell32.Shell_NotifyIconW(NIM_SETVERSION, ctypes.byref(nid))
        self._nid = nid
        self.active = True

        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    # ---- 菜单 ----
    def _build_native_menu(self, parent=None):
        user32 = ctypes.windll.user32
        hmenu = user32.CreatePopupMenu()
        for item in self.menu_spec():
            kind = item.get("type", "command")
            if kind == "separator":
                user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
            elif kind == "submenu":
                sub = self._build_native_menu(item["items"])
                user32.AppendMenuW(hmenu, MF_POPUP, sub, item["label"])
            elif kind == "check":
                flags = MF_STRING | (MF_CHECKED if item.get("checked")
                                     else 0)
                user32.AppendMenuW(hmenu, flags, item["id"], item["label"])
            else:
                flags = MF_STRING
                if item.get("enabled") is False:
                    flags |= MF_GRAYED
                user32.AppendMenuW(hmenu, flags, item["id"], item["label"])
        return hmenu

    def _popup(self):
        user32 = ctypes.windll.user32
        hmenu = self._build_native_menu()
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        # 必须设前台，否则点别处菜单不消失
        user32.SetForegroundWindow(self._hwnd)
        user32.TrackPopupMenuEx(hmenu, TPM_RIGHTBUTTON | TPM_BOTTOMALIGN,
                                pt.x, pt.y, self._hwnd, None)
        user32.PostMessageW(self._hwnd, 0x0000, 0, 0)   # WM_NULL
        user32.DestroyMenu(hmenu)

    def _dispatch(self, cmd_id):
        for item in _flatten(self.menu_spec()):
            if item.get("id") == cmd_id and item.get("type") in (None, "command", "check"):
                self.root.after(0, item["command"])
                return

    def _activate(self):
        pass

    def stop(self):
        try:
            import ctypes.wintypes as wt
            if self._hwnd:
                ctypes.windll.user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
        except Exception:
            pass
        self.active = False


def _flatten(items):
    for item in items:
        if item.get("type") == "submenu":
            yield from _flatten(item["items"])
        else:
            yield item
