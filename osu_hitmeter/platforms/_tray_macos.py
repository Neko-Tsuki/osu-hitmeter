"""macOS 托盘：NSStatusItem + NSMenu（PyObjC）。

左键点图标 = 显示/隐藏悬浮窗；右键点图标 = 弹出菜单。
（不希望「左键出菜单、再点一下菜单不消失」，所以菜单只绑右键。）
"""

import os


class MacTray:
    def __init__(self, root, menu_spec, on_quit, tooltip):
        self.root = root
        self.menu_spec = menu_spec
        self.on_quit = on_quit
        self.tooltip = tooltip
        self.active = False
        self._status_item = None
        self._target = None

    def start(self):
        try:
            from AppKit import NSStatusBar, NSVariableStatusItemLength, NSImage
        except Exception:
            return False

        try:
            bar = NSStatusBar.systemStatusBar()
            self._status_item = bar.statusItemWithLength_(
                NSVariableStatusItemLength)

            from .tray import icon_path
            path = icon_path()
            img = None
            if path and os.path.exists(path):
                img = NSImage.alloc().initWithContentsOfFile_(path)
                if img is not None:
                    img.setSize_((18, 18))
                    img.setTemplate_(True)
            button = self._status_item.button()
            if img is not None:
                button.setImage_(img)
            else:
                button.setTitle_("osu!")

            target = self._make_target()
            # 只绑右键菜单；左键留给「显示/隐藏悬浮窗」
            menu = self._build_nsmenu(target)
            self._status_item.setMenu_(menu)
            self._status_item.menu().setAutoenablesItems_(False)
            self._target = target
            self.active = True
            return True
        except Exception:
            return False

    def _make_target(self):
        from AppKit import NSObject

        root = self.root
        tray = self

        class TrayTarget(NSObject):
            def handle_(self, sender):
                cmd_id = int(sender.tag())
                for item in _flatten(tray.menu_spec()):
                    if item.get("id") == cmd_id and callable(item.get("command")):
                        root.after(0, item["command"])
                        return

            def toggle_(self, _sender):
                root.after(0, lambda: None)

        return TrayTarget.alloc().init()

    def _build_nsmenu(self, target):
        from AppKit import NSMenu, NSMenuItem

        def make(items):
            menu = NSMenu.alloc().init()
            menu.setAutoenablesItems_(False)
            for item in items:
                kind = item.get("type", "command")
                if kind == "separator":
                    menu.addItem_(NSMenuItem.separatorItem())
                    continue
                if kind == "submenu":
                    parent = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                        item["label"], None, "")
                    parent.setSubmenu_(make(item["items"]))
                    menu.addItem_(parent)
                    continue
                mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                    item["label"], b"handle:", "")
                mi.setTarget_(target)
                mi.setTag_(int(_stable_id(item.get("id"))))
                if kind == "check":
                    mi.setState_(1 if item.get("checked") else 0)
                menu.addItem_(mi)
            return menu

        return make(self.menu_spec())

    def stop(self):
        try:
            if self._status_item is not None:
                from AppKit import NSStatusBar
                NSStatusBar.systemStatusBar().removeStatusItem_(self._status_item)
        except Exception:
            pass
        self._status_item = None
        self.active = False


def _stable_id(cmd_id):
    """NSMenuItem 的 tag 是整数，把 "scale:1.2" 这类映射成数字。"""
    if isinstance(cmd_id, int):
        return cmd_id
    if not cmd_id:
        return 0
    table = {"through": 1, "reset": 2, "quit": 3}
    if cmd_id in table:
        return table[cmd_id]
    if cmd_id.startswith("scale:"):
        return 100 + int(round(float(cmd_id.split(":")[1]) * 10))
    if cmd_id.startswith("opacity:"):
        return 200 + int(round(float(cmd_id.split(":")[1]) * 100))
    return abs(hash(cmd_id)) % 1000


def _flatten(items):
    for item in items:
        if item.get("type") == "submenu":
            yield from _flatten(item["items"])
        else:
            yield item
