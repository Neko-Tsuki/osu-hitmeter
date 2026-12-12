"""Windows 全局热键：RegisterHotKey + 独立线程消息循环。"""

import ctypes
import ctypes.wintypes as wt

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_REMOVE = 0x0001


def _parse(hotkey):
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    mods = MOD_NOREPEAT
    key = None
    for p in parts:
        if p in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif p == "alt":
            mods |= MOD_ALT
        elif p == "shift":
            mods |= MOD_SHIFT
        elif p in ("super", "win", "meta"):
            mods |= MOD_WIN
        else:
            key = p
    if not key or len(key) != 1:
        raise ValueError(f"不支持的热键: {hotkey}")
    vk = ord(key.upper())
    return mods, vk


class WindowsHotkey:
    def __init__(self, root, callback, hotkey):
        self.root = root
        self.callback = callback
        self.mods, self.vk = _parse(hotkey)
        self._tid = None
        self._thread = None

    def start(self):
        import threading
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="win-hotkey")
        self._thread.start()
        return True

    def _run(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()

        if not user32.RegisterHotKey(None, 1, self.mods, self.vk):
            return

        msg = wt.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    try:
                        self.root.after(0, self.callback)
                    except Exception:
                        break
        finally:
            user32.UnregisterHotKey(None, 1)

    def stop(self):
        try:
            ctypes.windll.user32.PostThreadMessageW(self._tid or 0, WM_QUIT, 0, 0)
        except Exception:
            pass
