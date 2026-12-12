"""实例间通信：切换穿透 / 退出。

悬浮窗运行时会在本地端口上监听，任何时刻都能用一个轻量命令
（`osu-hitmeter --toggle-click-through`）让它切换鼠标穿透。
这样即使全局热键失效（例如 KDE Wayland 下的 XWayland），
也能把它绑到桌面环境的快捷键上。
"""

import json
import os
import socket

from .config import data_dir, log

LOOPBACK = "127.0.0.1"


def port_path():
    return os.path.join(data_dir(), "port")


def write_port(port):
    try:
        with open(port_path(), "w", encoding="utf-8") as f:
            f.write(str(port))
    except OSError:
        pass


def _read_port():
    try:
        with open(port_path(), encoding="utf-8") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


def send(command, timeout=2.0):
    """向运行中的实例发送命令。成功返回响应字符串，失败返回 None。"""
    port = _read_port()
    if not port:
        return None
    for _attempt in range(2):
        try:
            with socket.create_connection((LOOPBACK, port), timeout=timeout) as s:
                s.sendall((command.strip() + "\n").encode())
                s.settimeout(timeout)
                return s.recv(4096).decode(errors="replace").strip()
        except OSError:
            return None
    return None


class CommandServer:
    """在悬浮窗进程里监听本地命令。"""

    def __init__(self, handler):
        self.handler = handler
        self.port = 0
        self._sock = None
        self._thread = None

    def start(self):
        import threading
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((LOOPBACK, 0))
            sock.listen(8)
            sock.settimeout(1.0)
        except OSError as exc:
            log("命令端口监听失败:", exc)
            return False
        self._sock = sock
        self.port = sock.getsockname()[1]
        write_port(self.port)
        self._thread = threading.Thread(target=self._serve, daemon=True,
                                        name="cmd-server")
        self._thread.start()
        log("命令端口:", self.port)
        return True

    def _serve(self):
        while self._sock is not None:
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                conn.settimeout(2.0)
                data = conn.recv(512).decode(errors="replace").strip()
                reply = self.handler(data) or "ok"
                conn.sendall((reply + "\n").encode())
            except OSError:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def stop(self):
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        try:
            os.unlink(port_path())
        except OSError:
            pass


def dump(state):
    return json.dumps(state, ensure_ascii=False)
