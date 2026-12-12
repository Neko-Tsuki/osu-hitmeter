"""置顶悬浮窗：绘制 hit error 条形图、UR、平均偏差与判定计数。"""

import time
import tkinter as tk

from . import config
from .config import log, save_config
from .platforms import prepare_window, set_click_through
from .theme import (C_320, C_BG, C_BG2, C_DIM, C_EARLY, C_FG, C_GREAT,
                    C_LATE, C_MEH, C_MISS, C_OK, C_PINK, MODE_NAMES, font,
                    init_fonts)

QUEUE = 60            # 保留的 hit error 数量
RANGE_MS = 150.0      # 条形图显示范围 ±150ms


class Overlay:
    def __init__(self, shared, conf, args):
        self.shared = shared
        self.conf = conf
        self.scale = float(args.scale or conf.get("scale", 1.0))
        self.opacity = float(args.opacity or conf.get("opacity", 0.88))
        self.always = args.always
        self.interactive = args.interactive
        self.margin = 14
        self.W = int(440 * self.scale)
        self.H = int(176 * self.scale)

        self.root = tk.Tk()
        self.root.title("osu-hitmeter")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", self.opacity)
        except tk.TclError:
            self.opacity = 1.0
        self.root.configure(bg=C_BG)
        init_fonts(self.root)

        x, y = self._initial_pos()
        self.root.geometry(f"{self.W}x{self.H}+{x}+{y}")

        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H,
                                bg=C_BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        self.drag = None
        # 保留上次关掉穿透的状态（热键可以关掉穿透后再点开）
        self.through = bool(conf.get("click_through", not self.interactive))
        if self.interactive:
            self.canvas.bind("<Button-1>", self._drag_start)
            self.canvas.bind("<B1-Motion>", self._drag_move)
            self.canvas.bind("<ButtonRelease-1>", self._drag_end)
            self.through = False
        # 任何模式下都能右键：穿透模式里靠全局热键临时放开鼠标
        self.canvas.bind("<Button-3>", self._menu)
        self.canvas.bind("<Button-2>", self._menu)   # macOS 右键
        self._through_var = tk.BooleanVar(value=self.through)
        self.hidden = False
        self.user_hidden = False      # 用户主动隐藏（托盘左键 / 命令）
        self.menu = None
        self._build_menu()

        self.root.update_idletasks()
        prepare_window(self.root)
        if self.through:
            self._apply_click_through(True)
        self._through_var.set(self.through)
        self.feeder = None
        self.hotkey = None
        self.tray = None
        self.enable_tray = True
        self.cmd_server = None
        self._last_key = None
        self._last_draw_t = 0.0
        self._waiting_drawn = False
        self._alive = True
        self._tick()

    # ------------------------------------------------------------ 窗口
    def _initial_pos(self):
        if "x" in self.conf and "y" in self.conf:
            try:
                return int(self.conf["x"]), int(self.conf["y"])
            except (TypeError, ValueError):
                pass
        return self._default_pos()

    def _default_pos(self):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        return self.margin, sh - self.H - 60   # 左下角，避开任务栏

    def _apply_click_through(self, enable):
        ok = set_click_through(self.root, enable)
        if not ok:
            log("鼠标穿透不可用（平台不支持或缺少依赖）" if enable
                else "恢复鼠标事件失败")
        return ok

    def _drag_start(self, e):
        self.drag = (e.x_root - self.root.winfo_x(),
                     e.y_root - self.root.winfo_y())

    def _drag_move(self, e):
        if not self.drag:
            return
        self.root.geometry(f"+{e.x_root - self.drag[0]}+{e.y_root - self.drag[1]}")

    def _drag_end(self, _e):
        if not self.drag:
            return
        self.drag = None
        self.conf["x"] = self.root.winfo_x()
        self.conf["y"] = self.root.winfo_y()
        save_config(self.conf)

    # ------------------------------------------------------------ 菜单
    # 同一份 menu_spec 同时驱动：悬浮窗右键菜单、托盘菜单、Windows 原生菜单。
    # 托盘通过命令端口来取，所以托盘菜单永远和右键菜单一致。
    def menu_spec(self):
        return spec_from_overlay(self)

    def _build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0, bg=C_BG2, fg=C_FG,
                            activebackground=C_PINK, activeforeground="#1b1b21")
        self._tk_menu_items = {}

        def build(parent, items):
            for item in items:
                kind = item.get("type", "command")
                if kind == "separator":
                    parent.add_separator()
                elif kind == "submenu":
                    sub = tk.Menu(parent, tearoff=0, bg=C_BG2, fg=C_FG,
                                  activebackground=C_PINK,
                                  activeforeground="#1b1b21")
                    build(sub, item["items"])
                    parent.add_cascade(label=item["label"], menu=sub)
                elif kind == "check":
                    parent.add_checkbutton(
                        label=item["label"],
                        variable=self._through_var,
                        command=item["command"])
                else:
                    parent.add_command(label=item["label"], command=item["command"])
                    if item.get("id"):
                        self._tk_menu_items[item["id"]] = item

        build(self.menu, self.menu_spec())

    def _reset_position(self):
        self.conf.pop("x", None)
        self.conf.pop("y", None)
        save_config(self.conf)
        x, y = self._default_pos()
        self.root.geometry(f"+{x}+{y}")
        self.conf["x"], self.conf["y"] = x, y
        save_config(self.conf)

    def _hotkey_fire(self):
        """全局热键 / 托盘 / 命令：切换鼠标穿透。"""
        if not self._alive:
            return
        self.through = not self.through
        self._apply_click_through(self.through)
        self._through_var.set(self.through)
        self.conf["click_through"] = self.through
        save_config(self.conf)
        log("切换穿透:", self.through)

    def _toggle_through(self):
        """只响应右键菜单里的勾选（变量已先变）。"""
        if bool(self._through_var.get()) == self.through:
            return
        self.through = bool(self._through_var.get())
        self._apply_click_through(self.through)
        self.conf["click_through"] = self.through
        save_config(self.conf)

    def _set_opacity(self, o):
        self.opacity = o
        self.conf["opacity"] = o
        save_config(self.conf)
        try:
            self.root.attributes("-alpha", o)
        except tk.TclError:
            pass

    def _set_scale(self, s):
        self.conf["scale"] = s
        save_config(self.conf)
        log("缩放将在下次启动生效")

    def _menu(self, e):
        # 不直接用 tk_popup：它内部带一段「吃掉第一次点击」的防误触宽限期，
        # 表现为「菜单打开后，左键点别处关不掉」。
        # 改用 post + grab_set：点窗口外立即关闭，点菜单项正常执行。
        try:
            self.menu.post(e.x_root, e.y_root)
            self.menu.grab_set()
        except tk.TclError:
            return
        # 键盘操作（方向键/回车）也照常可用
        try:
            self.menu.focus_set()
            self.menu.bind("<Escape>", lambda _e: self.menu.unpost())
        except tk.TclError:
            pass

    def quit(self):
        self._alive = False
        for attr in ("cmd_server", "hotkey", "tray"):
            obj = getattr(self, attr, None)
            if obj is not None:
                try:
                    obj.stop()
                except Exception:
                    pass
        if self.feeder is not None:
            self.feeder.stop()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------ 主循环
    def _tick(self):
        if not self._alive:
            return
        snap = self.shared.snapshot()
        now = time.time()
        playing = snap["state"] == 2
        has_data = snap["last_data"] > 0 and now - snap["last_data"] < 20

        if has_data:
            show = (self.always or playing) and not self.user_hidden
        else:
            # 没有数据时只有显式开启（--always）才显示等待提示
            show = self.always and not self.user_hidden

        if show and self.hidden:
            self.root.deiconify()
            self.hidden = False
            if self.through:
                self._apply_click_through(True)
        elif not show and not self.hidden:
            self.root.withdraw()
            self.hidden = True
            self._waiting_drawn = False

        if show and has_data:
            self._waiting_drawn = False
            key = (snap["state"], snap["name"], snap["mode"], snap["paused"],
                   round(snap["ur"], 1), tuple(snap["counts"].items()),
                   tuple(snap["errors"]), tuple(snap["windows"].items()))
            if key != self._last_key and now - self._last_draw_t >= 0.08:
                self._last_key = key
                self._last_draw_t = now
                try:
                    self._draw(snap)
                except tk.TclError:
                    return
        elif show and not has_data:
            if not self._waiting_drawn:
                self._waiting_drawn = True
                try:
                    self._draw_waiting()
                except tk.TclError:
                    return
        if self._alive:
            self.root.after(50, self._tick)

    # ------------------------------------------------------------ 绘制
    def _draw_waiting(self):
        c = self.canvas
        c.delete("all")
        s = self.scale
        c.create_rectangle(0, 0, self.W, self.H, fill=C_BG, outline="")
        c.create_rectangle(1, 1, self.W - 1, self.H - 1, fill=C_BG2,
                           outline="#3a3a46")
        c.create_text(self.W / 2, self.H / 2 - 12 * s, text="等待 osu! 数据…",
                      fill=C_DIM, font=font(int(12 * s)))
        c.create_text(self.W / 2, self.H / 2 + 14 * s,
                      text=f"请确认 tosu 已运行 · {self.shared.host}:{self.shared.port}",
                      fill="#6b6b78", font=font(int(8 * s)))

    def _draw(self, snap):
        c = self.canvas
        c.delete("all")
        s = self.scale
        W, H = self.W, self.H
        errs = snap["errors"]
        ur = snap["ur"]
        counts = snap["counts"]
        win = snap["windows"]
        mode = MODE_NAMES.get(snap["mode"], "osu!")
        name = snap["name"] or "未登录"
        paused = snap["paused"]

        f_title = font(max(8, int(10 * s)))
        f_small = font(max(7, int(8 * s)))
        f_big = font(max(10, int(13 * s)), "bold")

        # 背景
        c.create_rectangle(0, 0, W, H, fill=C_BG, outline="")
        c.create_rectangle(1, 1, W - 1, H - 1, fill=C_BG2, outline="#3a3a46")

        # 标题栏
        c.create_text(int(14 * s), int(16 * s), anchor="w",
                      text=f"{name} · {mode}" + ("  ⏸" if paused else ""),
                      fill=C_FG, font=f_title)
        c.create_text(W - int(14 * s), int(16 * s), anchor="e",
                      text=f"UR {ur:.1f}", fill=C_PINK, font=f_big)

        # 条形图区域
        bx0, bx1 = int(16 * s), W - int(16 * s)
        by0, by1 = int(48 * s), int(104 * s)
        cx = (bx0 + bx1) / 2
        px = (bx1 - bx0) / (2 * RANGE_MS)
        cy = (by0 + by1) / 2

        c.create_rectangle(bx0, by0, bx1, by1, fill="#121216", outline="#3a3a46")

        # 判定窗口边界
        for key, col in (("miss", "#7a3a3a"), ("meh", "#7a6a2a"),
                         ("ok", "#2f6a8a"), ("perfect", "#3f8a4f")):
            width_ms = win.get(key, 0)
            if width_ms <= 0:
                continue
            for x in (cx - width_ms * px, cx + width_ms * px):
                if bx0 < x < bx1:
                    c.create_line(x, by0 + 3, x, by1 - 3, fill=col,
                                  width=max(1, int(s)))

        # 中轴线与刻度
        c.create_line(cx, by0, cx, by1, fill="#8a8a99", width=max(1, int(s)))
        for ms in (-100, -50, 50, 100):
            x = cx + ms * px
            c.create_line(x, by1 - int(6 * s), x, by1, fill="#55555f")

        # 历史点
        n = len(errs)
        for i, e in enumerate(errs):
            age = n - 1 - i
            if age > 32:
                continue
            x = max(bx0 + 3, min(bx1 - 3, cx + max(-RANGE_MS, min(RANGE_MS, e)) * px))
            col = self._err_color(e, win)
            if age > 0:
                col = self._blend(col, C_BG, min(1.0, age / 46.0) * 0.85)
            r = max(1.6, (2.6 - age * 0.03) * s)
            c.create_oval(x - r, cy - r, x + r, cy + r, fill=col, outline="")

        # 最新一次
        last_txt = "—"
        last_col = C_DIM
        if errs:
            last = errs[-1]
            last_txt = f"{last:+d} ms"
            last_col = self._err_color(last, win)
            x = max(bx0 + 2, min(bx1 - 2,
                                 cx + max(-RANGE_MS, min(RANGE_MS, last)) * px))
            c.create_oval(x - 5 * s, cy - 5 * s, x + 5 * s, cy + 5 * s,
                          outline="#ffffff", width=max(1, int(1.2 * s)))

        c.create_text(W - int(16 * s), int(34 * s), anchor="e", text=last_txt,
                      fill=last_col, font=f_big)

        # 平均偏差
        if errs:
            avg = sum(errs) / len(errs)
            side = "EARLY" if avg < 0 else "LATE"
            side_col = C_EARLY if avg < 0 else C_LATE
            early = sum(1 for v in errs if v < 0)
            late = sum(1 for v in errs if v > 0)
            c.create_text(int(14 * s), int(130 * s), anchor="w",
                          text=f"AVG {avg:+.1f} ms", fill=C_FG, font=f_title)
            c.create_text(int(14 * s), int(148 * s), anchor="w",
                          text=f"{side}  ·  {early}早 {late}晚", fill=side_col,
                          font=f_small)
        else:
            c.create_text(int(14 * s), int(132 * s), anchor="w",
                          text="等待第一个音符…", fill=C_DIM, font=f_small)

        # 判定计数
        c.create_text(W - int(14 * s), int(130 * s), anchor="e",
                      text=f"320 {counts['320']}    300 {counts['300']}",
                      fill=C_DIM, font=f_small)
        c.create_text(W - int(14 * s), int(148 * s), anchor="e",
                      text=f"100 {counts['100']}    50 {counts['50']}    "
                           f"X {counts['0']}",
                      fill=C_DIM, font=f_small)

        # 比例尺
        c.create_text(cx, int(114 * s), text="0", fill="#6b6b78", font=f_small)
        c.create_text(bx0 + 2, int(114 * s), anchor="w", text="-150",
                      fill="#55555f", font=f_small)
        c.create_text(bx1 - 2, int(114 * s), anchor="e", text="+150",
                      fill="#55555f", font=f_small)
        c.create_text(cx, int(164 * s), text="early ←｜→ late",
                      fill="#55555f", font=f_small)

    # ------------------------------------------------------------ 工具
    def _err_color(self, e, win):
        if e == 0:
            return C_320
        a = abs(e)
        if a <= win.get("perfect", 16.5):
            return C_GREAT
        if a <= win.get("great", 40.5):
            return C_GREAT
        if a <= win.get("ok", 103.5):
            return C_OK
        if a <= win.get("meh", 127.5):
            return C_MEH
        if a <= win.get("miss", 164.5):
            return C_LATE
        return C_MISS

    @staticmethod
    def _hex(color):
        color = color.lstrip("#")
        return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))

    @classmethod
    def _blend(cls, c1, c2, t):
        a, b = cls._hex(c1), cls._hex(c2)
        return "#%02x%02x%02x" % tuple(
            int(a[i] + (b[i] - a[i]) * t) for i in range(3))

    def run(self, feeder):
        self.feeder = feeder
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self._start_ipc()
        self._start_hotkey()
        if getattr(self, "enable_tray", True):
            self._start_tray()
        try:
            self.root.mainloop()
        finally:
            self._alive = False
            if self.cmd_server is not None:
                self.cmd_server.stop()
            if self.hotkey is not None:
                self.hotkey.stop()
            if self.tray is not None:
                self.tray.stop()
            feeder.stop()

    def _start_ipc(self):
        try:
            from .ipc import CommandServer
            self.cmd_server = CommandServer(self._on_command)
            self.cmd_server.start()
        except Exception as exc:
            log("命令端口启动失败:", exc)

    def _on_command(self, cmd):
        """处理来自托盘 / 命令行（`--toggle-click-through`）的请求。"""
        cmd = (cmd or "").strip()
        low = cmd.lower()
        if low in ("toggle", "toggle-click-through"):
            self.root.after(0, self._hotkey_fire)
            return "toggled"
        if low == "state":
            return f"through={int(self.through)}"
        if low == "menu":
            return menu_json(self)
        if low.startswith("menu "):
            return self._dispatch_menu(low[5:])
        if low == "show":
            self.root.after(0, self._ensure_visible)
            return "shown"
        if low == "hide":
            self.root.after(0, self._hide_window)
            return "hidden"
        if low == "toggle-visibility":
            self.root.after(0, self._toggle_visibility)
            return "toggled"
        if low == "reset-position":
            self.root.after(0, self._reset_position)
            return "reset"
        if low.startswith("opacity "):
            try:
                self.root.after(0, self._set_opacity, float(low.split()[1]))
                return "ok"
            except (ValueError, IndexError):
                return "bad"
        if low in ("quit", "tray-quit"):
            self.root.after(0, self.quit)
            return "bye"
        return f"unknown: {cmd}"

    def _dispatch_menu(self, item_id):
        """托盘点了菜单项，按 id 执行对应动作。"""
        if item_id.startswith("scale:"):
            self.root.after(0, self._set_scale, float(item_id.split(":")[1]))
            return "ok"
        if item_id.startswith("opacity:"):
            self.root.after(0, self._set_opacity, float(item_id.split(":")[1]))
            return "ok"
        actions = {
            "through": self._hotkey_fire,
            "toggle-visibility": self._toggle_visibility,
            "reset": self._reset_position,
            "quit": self.quit,
        }
        action = actions.get(item_id)
        if action is None:
            return f"unknown: {item_id}"
        self.root.after(0, action)
        return "ok"

    def _ensure_visible(self):
        """从托盘点「显示悬浮窗」时，临时取消穿透并显示出来。"""
        self.always = True
        self.user_hidden = False
        if self.hidden:
            self.root.deiconify()
            self.hidden = False
        if self.through:
            self._hotkey_fire()

    def _hide_window(self):
        """彻底隐藏（托盘左键/菜单「隐藏」）。不会再被 _tick 自动显示。"""
        self.user_hidden = True
        if not self.hidden:
            self.root.withdraw()
            self.hidden = True
            self._waiting_drawn = False

    def _toggle_visibility(self):
        if self.user_hidden or self.hidden:
            self._ensure_visible()
        else:
            self._hide_window()

    def _start_hotkey(self):
        try:
            from .platforms._hotkey import HotkeyWatcher
            import os
            key = os.environ.get("OSU_HITMETER_HOTKEY") or "ctrl+alt+h"
            self.hotkey = HotkeyWatcher(self.root, self._hotkey_fire, key)
            if self.hotkey.start():
                name = self.hotkey.hotkey.upper()
                log(f"全局热键已启用: {name}（切换鼠标穿透）")
            else:
                log("全局热键不可用")
            log("也可以用: osu-hitmeter --toggle-click-through"
                "（可绑成桌面快捷键）")
        except Exception as exc:
            log("热键初始化失败:", exc)

    def _start_tray(self):
        """托盘菜单和右键菜单共用 menu_spec()，所以两边永远一致。"""
        try:
            from .tray import create_tray
            self.tray = create_tray(self.root, self.menu_spec, self.quit,
                                    "osu-hitmeter")
        except Exception as exc:
            log("托盘启动失败:", exc)
        except Exception as exc:
            log("热键初始化失败:", exc)


# ---------------------------------------------------------------- 共用菜单定义
# 右键菜单 / 托盘菜单 / Windows 原生菜单都用这一份。
# overlay → 右键菜单；托盘通过命令端口拿 JSON 版本（见 tray_app.py）。

SCALES = (0.8, 1.0, 1.2, 1.5, 2.0)
OPACITIES = (0.5, 0.6, 0.75, 0.88, 1.0)


def spec_from_overlay(ov):
    """根据当前状态生成菜单项（含 ⏸ 勾选标记）。"""
    return [
        {"type": "command", "id": "toggle-visibility",
         "label": "隐藏悬浮窗" if not ov.user_hidden else "显示悬浮窗",
         "command": ov._toggle_visibility},
        {"type": "check", "id": "through",
         "label": "鼠标穿透  (Ctrl+Alt+H)",
         "checked": lambda: ov.through,
         "command": ov._toggle_through},
        {"type": "separator"},
        {"type": "submenu", "label": "缩放", "items": [
            {"type": "command", "id": f"scale:{s}",
             "label": f"{int(s * 100)}%" + ("  ✓" if abs(ov.scale - s) < 0.01 else ""),
             "command": (lambda s=s: ov._set_scale(s))}
            for s in SCALES]},
        {"type": "submenu", "label": "不透明度", "items": [
            {"type": "command", "id": f"opacity:{o}",
             "label": f"{int(o * 100)}%" + ("  ✓" if abs(ov.opacity - o) < 0.01 else ""),
             "command": (lambda o=o: ov._set_opacity(o))}
            for o in OPACITIES]},
        {"type": "separator"},
        {"type": "command", "id": "reset", "label": "恢复位置（默认左下角）",
         "command": ov._reset_position},
        {"type": "separator"},
        {"type": "command", "id": "quit", "label": "退出", "command": ov.quit},
    ]


def menu_json(ov):
    """给托盘用的纯数据版本（不含 callable）。"""
    import json

    def plain(items):
        out = []
        for item in items:
            if item.get("type") == "submenu":
                out.append({"type": "submenu", "label": item["label"],
                            "items": plain(item["items"])})
            elif item.get("type") == "separator":
                out.append({"type": "separator"})
            else:
                entry = {"type": item.get("type", "command"),
                         "label": item["label"], "id": item.get("id")}
                if item.get("type") == "check":
                    entry["checked"] = bool(item["checked"]())
                out.append(entry)
        return out

    return json.dumps(plain(spec_from_overlay(ov)), ensure_ascii=False)
