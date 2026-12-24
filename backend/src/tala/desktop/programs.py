"""The programs that the server of the desktop app starts, and how they all stop together."""
from __future__ import annotations

import contextlib
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from tala.shared.config import ServerConfig, redis_server_path


def _wait_for_end(pid: int) -> None:
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        synchronize, infinite = 0x00100000, 0xFFFFFFFF
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if handle:
            kernel32.WaitForSingleObject(handle, infinite)
        return
    while os.getppid() == pid:
        time.sleep(1)


def stop_with(pid: int, before: Callable[[], None] = lambda: None) -> None:
    """The app may crash or be killed, so it cannot be trusted to stop us: we watch it instead."""
    def watch() -> None:
        _wait_for_end(pid)
        try:
            before()
        finally:
            os._exit(0)  # at once, even in the middle of an analysis; nothing is left half-written

    threading.Thread(target=watch, daemon=True).start()


def _start(command: list[str], **options) -> subprocess.Popen:
    # On Windows, a console program would open a black window.
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.Popen(command, creationflags=flags, **options)


def start_redis(folder: Path) -> tuple[subprocess.Popen, str]:
    """For this computer only, in memory only (patient images must not be written to disk), and with a password: other
    users of the computer could connect to it. The password goes through stdin, as they can also see command lines."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = secrets.token_hex(32)
    process = _start([str(redis_server_path()), "-"], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    config = {"bind": "127.0.0.1", "port": port, "requirepass": password, "save": '""', "appendonly": "no",
              "maxmemory": "2gb", "maxmemory-policy": "noeviction"}
    assert process.stdin is not None  # it is a pipe
    process.stdin.write("".join(f"{key} {value}\n" for key, value in config.items()).encode())
    process.stdin.close()
    return process, f"redis://:{password}@127.0.0.1:{port}/0"


def start_worker(folder: Path, kind: str = "breast") -> subprocess.Popen:
    program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "tala.desktop.main"]
    return _start([*program, "--worker", kind, "--parent-pid", str(os.getpid()), "--data-dir", str(folder)],
                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop_redis() -> None:
    """Done by the worker when the server is gone, which may have been killed without a chance to do it."""
    from redis import Redis

    Redis.from_url(ServerConfig.from_env().redis_url).shutdown(nosave=True)


def stop_if_one_stops(programs: list[subprocess.Popen]) -> None:
    def watch() -> None:
        while all(p.poll() is None for p in programs):
            time.sleep(1)
        logging.getLogger("tala").error("Redis or the worker has stopped: stopping")
        kill(programs)
        os._exit(1)

    threading.Thread(target=watch, daemon=True).start()


def kill(programs: list[subprocess.Popen]) -> None:
    for program in programs:
        with contextlib.suppress(OSError):
            program.kill()
