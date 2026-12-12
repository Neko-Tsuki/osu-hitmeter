"""跨平台的配置 / 运行期文件路径与进程管理。"""

import json
import os
import sys
import tempfile

from . import APP_NAME


def data_dir():
    """返回本应用的配置目录（自动创建）。"""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        path = os.path.join(base, APP_NAME)
    elif sys.platform == "darwin":
        path = os.path.join(os.path.expanduser("~/Library/Application Support"),
                            APP_NAME)
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        path = os.path.join(base, APP_NAME)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def config_path():
    return os.path.join(data_dir(), "config.json")


def pid_path():
    return os.path.join(data_dir(), "instance.pid")


def log_path():
    return os.path.join(data_dir(), "hitmeter.log")


def load_config():
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_config(conf):
    path = config_path()
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(conf, f, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except Exception:
            pass


# ---------------------------------------------------------------- 进程管理

def pid_alive(pid):
    if pid <= 0:
        return False
    if sys.platform.startswith("win"):
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def read_pid():
    try:
        with open(pid_path(), encoding="utf-8") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


def write_pid(pid=None):
    pid = os.getpid() if pid is None else pid
    try:
        with open(pid_path(), "w", encoding="utf-8") as f:
            f.write(str(pid))
    except OSError:
        pass


def clear_pid():
    try:
        os.unlink(pid_path())
    except OSError:
        pass


def running_pid():
    """返回正在运行的实例 PID（0 表示没有）。会自动清理过期文件。"""
    pid = read_pid()
    if pid and pid != os.getpid() and pid_alive(pid):
        return pid
    if pid:
        clear_pid()
    return 0


def terminate(pid):
    if pid <= 0:
        return False
    if sys.platform.startswith("win"):
        import ctypes
        PROCESS_TERMINATE = 0x0001
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if not handle:
            return False
        try:
            return bool(kernel32.TerminateProcess(handle, 0))
        finally:
            kernel32.CloseHandle(handle)
    import signal
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- 日志

_log_file = None
_log_ready = False


def log(*args):
    global _log_file, _log_ready
    line = "[hitmeter] " + " ".join(str(a) for a in args)

    # 窗口化的打包版本里 stderr 可能不存在
    stream = getattr(sys, "stderr", None)
    if stream is not None:
        try:
            print(line, file=stream, flush=True)
        except Exception:
            pass

    if not _log_ready:
        _log_ready = True
        try:
            _log_file = open(log_path(), "a", encoding="utf-8")
        except OSError:
            _log_file = None
    if _log_file is not None:
        try:
            _log_file.write(line + "\n")
            _log_file.flush()
        except Exception:
            pass
