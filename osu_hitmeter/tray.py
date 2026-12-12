"""系统托盘图标 + 右键菜单（与悬浮窗右键菜单同一套菜单）。

三平台实现：
  * Windows —— shell32.Shell_NotifyIconW（无第三方依赖）
  * macOS   —— AppKit NSStatusItem（PyObjC）
  * Linux   —— 优先 Tk 9 的 tk::trayicon，其次 pystray，
              都没有则退化为「用桌面/菜单项切换」

托盘不可用时不影响悬浮窗本身，所有功能仍可从右键菜单 / 命令行使用。
"""

import os
import sys

from .config import log


class TrayBase:
    def __init__(self, root, menu_spec, on_quit, tooltip="osu-hitmeter"):
        self.root = root
        self.menu_spec = menu_spec
        self.on_quit = on_quit
        self.tooltip = tooltip
        self.active = False

    def start(self):
        raise NotImplementedError

    def stop(self):
        raise NotImplementedError


def create_tray(root, menu_spec, on_quit, tooltip="osu-hitmeter"):
    """按平台创建托盘。返回 TrayBase 实例（可能 start() 失败）。"""
    try:
        if sys.platform.startswith("win"):
            from .platforms._tray_windows import WindowsTray
            tray = WindowsTray(root, menu_spec, on_quit, tooltip)
        elif sys.platform == "darwin":
            from .platforms._tray_macos import MacTray
            tray = MacTray(root, menu_spec, on_quit, tooltip)
        else:
            from .platforms._tray_linux import LinuxTray
            tray = LinuxTray(root, menu_spec, on_quit, tooltip)
        if tray.start():
            log("托盘图标已启用")
            return tray
        log("托盘不可用（可用桌面菜单/快捷键操作）")
    except Exception as exc:
        log("托盘初始化失败:", exc)
    return None


def icon_path():
    """找一个可用的图标文件（打包后位于 _MEIPASS）。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    for name in ("icon.png", os.path.join("packaging", "icon.png")):
        path = os.path.join(base, name)
        if os.path.exists(path):
            return path
    return None
