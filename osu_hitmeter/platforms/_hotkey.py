"""在穿透模式下用全局热键临时放开鼠标，方便右键改设置。

默认热键：Linux/Windows 为 Ctrl+Alt+H，macOS 为 ⌃⌥H。
各平台的实现：
  * Windows —— RegisterHotKey + 独立线程消息循环
  * macOS   —— NSEvent.addGlobalMonitorForEvents 需要辅助功能权限，失败就静默禁用
  * Linux   —— XGrabKey（X11 / XWayland）
"""

import sys

from ..config import log

DEFAULT_HOTKEY = "ctrl+alt+h"


class HotkeyWatcher:
    """统一接口：start() / stop()。失败时静默降级，不影响悬浮窗本身。"""

    def __init__(self, root, callback, hotkey=DEFAULT_HOTKEY):
        self.root = root
        self.callback = callback
        self.hotkey = hotkey
        self._impl = None

    def start(self):
        try:
            if sys.platform.startswith("win"):
                from ._hotkey_windows import WindowsHotkey
                self._impl = WindowsHotkey(self.root, self.callback, self.hotkey)
            elif sys.platform == "darwin":
                from ._hotkey_macos import MacHotkey
                self._impl = MacHotkey(self.root, self.callback, self.hotkey)
            else:
                from ._hotkey_x11 import HotkeyWatcher as X11Hotkey
                self._impl = X11Hotkey(self.root, self.callback, self.hotkey)
                ok = self._impl.start()
                if ok and self._impl.registered:
                    self.hotkey = self._impl.registered
                return ok
            return bool(self._impl.start())
        except Exception as exc:
            log("热键不可用:", exc)
            return False

    def stop(self):
        if self._impl is not None:
            try:
                self._impl.stop()
            except Exception:
                pass
