"""X11 全局热键：在穿透模式下用热键临时放开鼠标。

默认 Ctrl+Alt+H，可用环境变量 OSU_HITMETER_HOTKEY 覆盖（如 "super+h"）。
热键被别的程序占用时依次尝试备用组合。

注意：KDE Wayland 会话下的 XWayland 只把**指向 X 窗口的**按键送进来，
系统级热键注册不生效；这种情况下改用桌面自带的快捷键绑定
`osu-hitmeter --toggle-click-through`。
"""

import threading
import time

from Xlib import X, XK, display, error
from Xlib.protocol.event import KeyPress

DEFAULT_HOTKEYS = ("ctrl+alt+h", "ctrl+shift+h", "super+alt+h")

_MODIFIERS = {
    "ctrl": X.ControlMask,
    "control": X.ControlMask,
    "alt": X.Mod1Mask,
    "option": X.Mod1Mask,
    "shift": X.ShiftMask,
    "super": X.Mod4Mask,
    "win": X.Mod4Mask,
    "meta": X.Mod4Mask,
}

_LOCK_VARIANTS = (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask)


def parse(hotkey):
    """把 "ctrl+alt+h" 解析成 (mask, 键名字符)，失败返回 None。"""
    mask = 0
    key = None
    for part in (p.strip().lower() for p in hotkey.split("+") if p.strip()):
        if part in _MODIFIERS:
            mask |= _MODIFIERS[part]
        elif len(part) == 1:
            key = part
        else:
            return None
    if key is None:
        return None
    return mask, key


class HotkeyWatcher:
    def __init__(self, root, callback, hotkey=DEFAULT_HOTKEYS[0]):
        self.root = root
        self.callback = callback
        self.hotkey = hotkey
        self.active = False
        self.registered = None
        self._failed = False
        self._stop = threading.Event()

    def start(self):
        candidates = [self.hotkey] + [h for h in DEFAULT_HOTKEYS
                                      if h != self.hotkey]
        candidates = [c for c in candidates if parse(c)]
        if not candidates:
            return False
        threading.Thread(target=self._run, args=(candidates,), daemon=True,
                         name="x11-hotkey").start()
        for _ in range(80):
            if self.active or self._failed:
                break
            time.sleep(0.01)
        return self.active

    def _run(self, candidates):
        try:
            xd = display.Display()
        except Exception:
            self._failed = True
            return
        xroot = xd.screen().root
        err = [None]
        xd.set_error_handler(lambda e, r: err.__setitem__(0, e))

        chosen = None
        for name in candidates:
            mask, key = parse(name)
            code = xd.keysym_to_keycode(XK.string_to_keysym(key.upper()))
            if not code:
                continue
            err[0] = None
            xroot.grab_key(code, mask, True, X.GrabModeAsync, X.GrabModeAsync)
            xd.sync()
            if isinstance(err[0], error.BadAccess):
                xroot.ungrab_key(code, mask)
                xd.sync()
                continue
            for extra in _LOCK_VARIANTS[1:]:
                xroot.grab_key(code, mask | extra, True,
                               X.GrabModeAsync, X.GrabModeAsync)
            xd.sync()
            chosen = (name, mask, code)
            break

        if chosen is None:
            self._failed = True
            return

        name, mask, code = chosen
        self.registered = name
        self.active = True

        try:
            while not self._stop.is_set():
                if xd.pending_events() <= 0:
                    time.sleep(0.02)
                    continue
                ev = xd.next_event()
                if not isinstance(ev, KeyPress):
                    continue
                try:
                    self.root.after(0, self.callback)
                except Exception:
                    return
                time.sleep(0.2)     # 防止连击刷屏
        finally:
            try:
                for extra in _LOCK_VARIANTS:
                    xroot.ungrab_key(code, mask | extra)
                xd.sync()
            except Exception:
                pass
            self.active = False

    def stop(self):
        self._stop.set()
