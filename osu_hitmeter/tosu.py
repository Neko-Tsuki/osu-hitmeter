"""从 tosu 的 WebSocket 接口读取实时数据。"""

import asyncio
import json
import threading
import time

from .config import log


class Shared:
    """后台线程写入、UI 线程读取的共享状态。"""

    def __init__(self, host="127.0.0.1", port=24050):
        self.lock = threading.Lock()
        self.host = host
        self.port = port
        self.state = None          # 0 菜单 / 2 游玩 / 7 结算 ...
        self.paused = False
        self.name = ""
        self.mode = 0
        self.ur = 0.0
        self.counts = {"320": 0, "300": 0, "100": 0, "50": 0, "0": 0}
        self.errors = []           # 最近 hit error（ms，早负晚正）
        self.windows = {"perfect": 16.5, "great": 40.5, "ok": 103.5,
                        "meh": 127.5, "miss": 164.5}
        self.last_data = 0.0       # 最近一次收到真实游戏数据的时间
        self.t0 = time.time()
        self.connected = False
        self.paused_bg = False

    @property
    def base_url(self):
        return f"ws://{self.host}:{self.port}"

    def snapshot(self):
        with self.lock:
            return {
                "state": self.state,
                "paused": self.paused,
                "name": self.name,
                "mode": self.mode,
                "ur": self.ur,
                "counts": dict(self.counts),
                "errors": list(self.errors[-60:]),
                "windows": dict(self.windows),
                "last_data": self.last_data,
                "connected": self.connected,
                "t0": self.t0,
            }


def _as_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _as_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def parse_state(d, shared):
    """处理 /ws 主数据流。"""
    menu = d.get("menu") or {}
    gp = d.get("gameplay") or {}
    state = menu.get("state")

    with shared.lock:
        shared.connected = True
        shared.last_data = time.time()
        if state is not None:
            shared.state = _as_int(state, 0)
        if gp:
            shared.name = (gp.get("name") or "").strip()
            m = gp.get("mode", gp.get("gameMode"))
            if isinstance(m, dict):
                shared.mode = _as_int(m.get("number"), shared.mode)
            elif isinstance(m, int):
                shared.mode = m
            hits = gp.get("hits") or {}
            shared.counts = {
                "320": _as_int(hits.get("geki")),
                "300": _as_int(hits.get("300")),
                "100": _as_int(hits.get("100")),
                "50": _as_int(hits.get("50")),
                "0": _as_int(hits.get("0")),
            }
            shared.ur = _as_float(hits.get("unstableRate"))
            arr = hits.get("hitErrorArray")
            if isinstance(arr, list) and arr:
                shared.errors = [int(x) for x in arr
                                 if isinstance(x, (int, float))]


def parse_precise(d, shared):
    """处理 /websocket/v2/precise 数据流（更实时的 hit error）。"""
    arr = d.get("hitErrors")
    if isinstance(arr, list) and arr:
        with shared.lock:
            shared.connected = True
            shared.last_data = time.time()
            shared.errors = [int(x) for x in arr
                             if isinstance(x, (int, float))]


async def _pump(url, handler, shared, stop_evt):
    import websockets

    backoff = 0.5
    while not stop_evt.is_set():
        try:
            async with websockets.connect(
                    url, ping_interval=5, ping_timeout=5,
                    max_size=8 * 1024 * 1024) as ws:
                backoff = 0.5
                log("已连接", url)
                while not stop_evt.is_set():
                    raw = await asyncio.wait_for(ws.recv(), timeout=15)
                    try:
                        handler(json.loads(raw), shared)
                    except (ValueError, KeyError, TypeError):
                        pass
        except Exception:
            with shared.lock:
                shared.connected = False
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 5.0)


class Feeder(threading.Thread):
    """后台线程：同时消费 /ws 与 /v2/precise 两个数据流。"""

    def __init__(self, shared):
        super().__init__(daemon=True, name="tosu-feeder")
        self.shared = shared
        self.stop_evt = threading.Event()

    def run(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(asyncio.gather(
                _pump(self.shared.base_url + "/ws", parse_state,
                      self.shared, self.stop_evt),
                _pump(self.shared.base_url + "/websocket/v2/precise",
                      parse_precise, self.shared, self.stop_evt),
            ))
        except Exception as exc:  # pragma: no cover - 线程兜底
            log("数据线程异常:", exc)
        finally:
            loop.close()

    def stop(self):
        self.stop_evt.set()


class DemoFeeder(Feeder):
    """无 tosu 时用于预览界面的模拟数据源。"""

    def run(self):
        import math
        import random
        import statistics

        t = 0.0
        while not self.stop_evt.is_set():
            with self.shared.lock:
                self.shared.connected = True
                self.shared.last_data = time.time()
                self.shared.state = 2
                self.shared.name = "Kitamori"
                self.shared.mode = 0
                self.shared.errors.append(
                    int(50 * math.sin(t / 6) + random.gauss(0, 14)))
                self.shared.errors = self.shared.errors[-60:]
                if len(self.shared.errors) > 1:
                    self.shared.ur = statistics.pstdev(self.shared.errors) * 10
                self.shared.counts = {"320": 0, "300": len(self.shared.errors),
                                      "100": 0, "50": 0, "0": 0}
            t += 1
            time.sleep(0.16)
