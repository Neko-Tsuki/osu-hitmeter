"""macOS 全局热键：用 PyObjC 的 NSEvent 全局监听。

需要「辅助功能」权限，未授权时会静默失败（悬浮窗照常工作）。
"""


class MacHotkey:
    def __init__(self, root, callback, hotkey):
        self.root = root
        self.callback = callback
        self.hotkey = hotkey
        self._monitor = None

    def start(self):
        try:
            import objc
            from AppKit import (NSEvent, NSEventMaskKeyDown,
                                NSEventModifierFlagControl,
                                NSEventModifierFlagOption)
            parts = [p.lower() for p in self.hotkey.split("+")]
            want_ctrl = "ctrl" in parts or "control" in parts
            want_alt = "alt" in parts or "option" in parts
            key = next((p for p in parts
                        if p not in ("ctrl", "control", "alt", "option",
                                     "shift", "cmd", "command", "super")), "h")
            target = ord(key.upper())

            def handler(event):
                flags = event.modifierFlags()
                if want_ctrl and not (flags & NSEventModifierFlagControl):
                    return
                if want_alt and not (flags & NSEventModifierFlagOption):
                    return
                chars = event.charactersIgnoringModifiers()
                if chars and ord(chars[0].upper()) == target:
                    try:
                        self.callback()
                    except Exception:
                        pass

            self._monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                NSEventMaskKeyDown, handler)
            return self._monitor is not None
        except Exception:
            return False

    def stop(self):
        try:
            from AppKit import NSEvent
            if self._monitor is not None:
                NSEvent.removeMonitor_(self._monitor)
        except Exception:
            pass
        self._monitor = None
