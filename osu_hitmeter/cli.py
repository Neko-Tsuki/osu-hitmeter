"""命令行入口。"""

import argparse
import os
import signal
import sys

from . import __version__
from .config import (clear_pid, data_dir, load_config, log, running_pid,
                     save_config, terminate, write_pid)
from .overlay import Overlay
from .tosu import DemoFeeder, Feeder, Shared


def build_parser():
    p = argparse.ArgumentParser(
        prog="osu-hitmeter",
        description="osu!stable 实时打击延迟（hit error / UR）悬浮窗，"
                    "数据来自 tosu。",
    )
    p.add_argument("--host", default=None, help="tosu 主机（默认 127.0.0.1）")
    p.add_argument("--port", type=int, default=None, help="tosu 端口（默认 24050）")
    p.add_argument("--scale", type=float, default=None, help="界面缩放，如 1.2")
    p.add_argument("--opacity", type=float, default=None, help="不透明度 0.3~1.0")
    p.add_argument("--always", action="store_true",
                   help="不在游玩时也显示（等待数据 / 菜单）")
    p.add_argument("--interactive", action="store_true",
                   help="可拖动 + 右键菜单模式（默认鼠标穿透）")
    p.add_argument("--demo", action="store_true", help="使用模拟数据预览界面")
    p.add_argument("--tray", action="store_true",
                   help="同时显示系统托盘图标（不穿透、可绕过全屏遮挡）")
    p.add_argument("--no-tray", action="store_true", help="不显示系统托盘图标")
    p.add_argument("--stop", action="store_true", help="关闭正在运行的悬浮窗")
    p.add_argument("--toggle-click-through", action="store_true",
                   help="切换运行中实例的鼠标穿透（可绑到桌面快捷键）")
    p.add_argument("--force", action="store_true", help="若已有实例则先关闭再启动")
    p.add_argument("--reset-position", action="store_true", help="重置窗口位置")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def cmd_stop():
    pid = running_pid()
    if not pid:
        log("没有正在运行的实例")
        return 0
    if terminate(pid):
        log("已关闭", pid)
    else:
        log("关闭失败", pid)
        return 1
    clear_pid()
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.stop:
        return cmd_stop()

    if args.toggle_click_through:
        from .ipc import send
        reply = send("toggle")
        if reply is None:
            log("没有正在运行的实例")
            return 1
        print(reply)
        return 0

    if args.force:
        pid = running_pid()
        if pid:
            terminate(pid)
            clear_pid()

    existing = running_pid()
    if existing:
        log(f"已有实例在运行（PID {existing}），如需重启请加 --force")
        return 0

    conf = load_config()
    if args.reset_position:
        conf.pop("x", None)
        conf.pop("y", None)
        save_config(conf)

    host = args.host or conf.get("host") or "127.0.0.1"
    port = int(args.port or conf.get("port") or 24050)
    log(f"osu-hitmeter {__version__} · 数据源 ws://{host}:{port}")
    log("配置文件:", os.path.join(data_dir(), "config.json"))

    shared = Shared(host=host, port=port)
    feeder = DemoFeeder(shared) if args.demo else Feeder(shared)

    write_pid()
    overlay = None
    try:
        overlay = Overlay(shared, conf, args)
        overlay.enable_tray = not args.no_tray
        if args.tray:
            overlay.enable_tray = True
        feeder.start()

        def _shutdown(_signum=None, _frame=None):
            if overlay is not None:
                overlay.quit()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _shutdown)
            except (ValueError, OSError):
                pass

        overlay.run(feeder)
    except Exception as exc:
        log("启动失败:", exc)
        if os.environ.get("OSU_HITMETER_DEBUG"):
            raise
        return 1
    finally:
        feeder.stop()
        clear_pid()
    return 0
