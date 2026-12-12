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
        self._build_menu()

        self.root.update_idletasks()
        prepare_window(self.root)
        if self.through:
            self._apply_click_through(True)
        if not self.interactive:
            self._through_var.set(self.through)

        self.hidden = False
        self.feeder = None
        self.hotkey = None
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

    def _build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0, bg=C_BG2, fg=C_FG,
                            activebackground=C_PINK, activeforeground="#1b1b21")
        through = tk.BooleanVar(value=self.through)
        self.menu.add_checkbutton(label="鼠标穿透", variable=through,
                                  command=self._toggle_through)
        self._through_var = through
        self.menu.add_separator()

        sub = tk.Menu(self.menu, tearoff=0, bg=C_BG2, fg=C_FG)
        for s in (0.8, 1.0, 1.2, 1.5, 2.0):
            sub.add_command(label=f"{int(s * 100)}%",
                            command=lambda s=s: self._set_scale(s))
        self.menu.add_cascade(label="缩放", menu=sub)

        sub2 = tk.Menu(self.menu, tearoff=0, bg=C_BG2, fg=C_FG)
        for o in (0.5, 0.6, 0.75, 0.88, 1.0):
            sub2.add_command(label=f"{int(o * 100)}%",
                             command=lambda o=o: self._set_opacity(o))
        self.menu.add_cascade(label="不透明度", menu=sub2)

        self.menu.add_separator()
        self.menu.add_command(label="恢复位置（默认左下角）",
                              command=self._reset_position)
        self.menu.add_separator()
        self.menu.add_command(label="退出", command=self.quit)

    def _reset_position(self):
        self.conf.pop("x", None)
        self.conf.pop("y", None)
        save_config(self.conf)
        x, y = self._default_pos()
        self.root.geometry(f"+{x}+{y}")
        self.conf["x"], self.conf["y"] = x, y
        save_config(self.conf)

    def _hotkey_fire(self):
        """全局热键：在穿透 / 不穿透之间切换。"""
        if not self._alive:
            return
        if not self.root.winfo_viewable():
            self.root.deiconify()
            self.hidden = False
        self.through = not self.through
        if not self._apply_click_through(self.through):
            self.through = not self.through
            return
        self._through_var.set(self.through)
        self.conf["click_through"] = self.through
        save_config(self.conf)
        log("热键切换穿透:", self.through)

    def _toggle_through(self):
        # checkbutton 先改了变量再回调，所以直接用变量里的新值
        want = bool(self._through_var.get())
        if not self._apply_click_through(want):
            # 平台不支持时回退，别让菜单状态和实际不一致
            self._through_var.set(self.through)
            return
        self.through = want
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
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def quit(self):
        self._alive = False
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
            show = self.always or playing
        else:
            # 没有数据时只有显式开启（--always）才显示等待提示
            show = self.always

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
        try:
            self.root.mainloop()
        finally:
            self._alive = False
            if self.cmd_server is not None:
                self.cmd_server.stop()
            if self.hotkey is not None:
                self.hotkey.stop()
            feeder.stop()

    def _start_ipc(self):
        try:
            from .ipc import CommandServer
            self.cmd_server = CommandServer(self._on_command)
            self.cmd_server.start()
        except Exception as exc:
            log("命令端口启动失败:", exc)

    def _on_command(self, cmd):
        """处理来自 `osu-hitmeter --toggle-click-through` 等命令。"""
        cmd = (cmd or "").strip().lower()
        if cmd in ("toggle", "toggle-click-through"):
            self.root.after(0, self._hotkey_fire)
            return "toggled"
        if cmd == "state":
            return f"through={int(self.through)}"
        if cmd == "quit":
            self.root.after(0, self.quit)
            return "bye"
        return f"unknown: {cmd}"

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
