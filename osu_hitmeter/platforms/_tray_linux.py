"""Linux 托盘：优先 Tk 自带的 trayicon（Tk 8.7/9），其次 pystray。

两者都不可用时返回失败，由调用方降级（桌面菜单 / 快捷键）。
"""

import os

from ..config import log


class LinuxTray:
    def __init__(self, root, menu_spec, on_quit, tooltip):
        self.root = root
        self.menu_spec = menu_spec
        self.on_quit = on_quit
        self.tooltip = tooltip
        self.active = False
        self._impl = None

    def start(self):
        if self._start_tk():
            return True
        if self._start_pystray():
            return True
        return False

    # ---------------- Tk 9 / 8.7 ----------------
    def _start_tk(self):
        try:
            self.root.tk.call("tk::trayicon", ".osu_hitmeter_tray")
            self._impl = "tk"
            self.active = True
            return True
        except Exception:
            return False

    # ---------------- pystray ----------------
    def _start_pystray(self):
        try:
            import pystray
            from PIL import Image
        except Exception:
            return False
        try:
            from .tray import icon_path
            path = icon_path()
            image = (Image.open(path) if path else
                     Image.new("RGBA", (64, 64), (27, 27, 33, 255)))
            menu = pystray.Menu(*[self._to_pystray(item)
                                  for item in _top(self.menu_spec())])
            self._icon = pystray.Icon("osu-hitmeter", image, self.tooltip, menu)
            import threading
            threading.Thread(target=self._icon.run, daemon=True).start()
            self._impl = "pystray"
            self.active = True
            return True
        except Exception as exc:
            log("pystray 启动失败:", exc)
            return False

    def _to_pystray(self, item):
        import pystray
        kind = item.get("type", "command")
        if kind == "separator":
            return pystray.Menu.SEPARATOR
        if kind == "submenu":
            return pystray.MenuItem(item["label"],
                                    pystray.Menu(*[self._to_pystray(i)
                                                   for i in _top(item["items"])]))
        cmd = item.get("command")
        if kind == "check":
            return pystray.MenuItem(
                item["label"], self._wrap(cmd),
                checked=(lambda _i: bool(item["checked"]())) if callable(
                    item.get("checked")) else (lambda _i: bool(item.get("checked"))))
        return pystray.MenuItem(item["label"], self._wrap(cmd))

    def _wrap(self, cmd):
        def action(*_args):
            if cmd:
                self.root.after(0, cmd)
        return action

    def stop(self):
        try:
            if self._impl == "pystray":
                self._icon.stop()
            elif self._impl == "tk":
                self.root.tk.call("tk::trayicon", ".osu_hitmeter_tray", "destroy")
        except Exception:
            pass
        self._impl = None
        self.active = False


def _top(items):
    return list(items() if callable(items) else items)


def _flatten(items):
    for item in _top(items):
        if item.get("type") == "submenu":
            yield from _flatten(item["items"])
        else:
            yield item
