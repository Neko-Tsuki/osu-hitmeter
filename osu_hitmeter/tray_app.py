#!/usr/bin/env python3
"""系统托盘图标，菜单与悬浮窗右键菜单完全一致。

用法:
    osu-tray            # 显示托盘图标（悬浮窗需先运行）
    osu-tray --stop     # 关闭托盘图标

原理：悬浮窗进程带一个本地命令端口，托盘从它取菜单项（JSON）、
把点击转发回去。菜单定义只有 overlay.spec_from_overlay() 一份，
所以托盘菜单和右键菜单永远同步。
"""

import argparse
import json
import sys

import tkinter as tk

from . import ipc
from .config import log
from .tray import create_tray


def _to_spec(items):
    """悬浮窗的菜单 JSON → 托盘 menu_spec。

    勾选状态是建菜单那一刻的快照，所以托盘每次弹菜单都会重新取一次
    （menu_spec 是可调用对象，Windows/macOS/Linux 三种托盘都会重新求值）。
    """
    out = []
    for item in items:
        kind = item.get("type", "command")
        if kind == "separator":
            out.append({"type": "separator"})
            continue
        if kind == "submenu":
            out.append({"type": "submenu", "label": item["label"],
                        "items": _to_spec(item.get("items", []))})
            continue
        cmd_id = item.get("id") or ""

        def run(c=cmd_id):
            ipc.send(f"menu {c}")

        out.append({"type": "check" if kind == "check" else "command",
                    "label": item["label"],
                    "checked": bool(item.get("checked")), "command": run})
    return out


def main():
    ap = argparse.ArgumentParser(prog="osu-tray")
    ap.add_argument("--stop", action="store_true", help="关闭托盘图标")
    args = ap.parse_args()

    if args.stop:
        ipc.send("tray-quit")
        return 0

    raw = ipc.send("menu")
    if not raw:
        log("悬浮窗没在运行，请先启动 osu-hitmeter")
        return 1

    root = tk.Tk()
    root.withdraw()
    root.title("osu-tray")

    def menu_spec():
        reply = ipc.send("menu")
        if not reply:
            return []
        try:
            items = _to_spec(json.loads(reply))
        except ValueError:
            return []
        # 第一项固定是「隐藏/显示悬浮窗」
        return items

    def on_quit():
        try:
            tray.stop()
        except Exception:
            pass
        root.destroy()

    tray = create_tray(root, menu_spec, on_quit, "osu-hitmeter")
    if tray is None:
        log("托盘不可用（Tk 9 的 trayicon / pystray 都不可用）")
        return 2

    def watch():
        if ipc.send("state") is None:
            on_quit()
            return
        root.after(2000, watch)

    root.after(2000, watch)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
