"""The server inside the desktop app (packaging/tala_server.spec): started by the app, for this computer only.

    tala-server --ready-file <path> --parent-pid <pid>

It listens on 127.0.0.1 on a free port, writes {"url", "setup_needed"} to the ready file once the model is loaded, and
stops when the app does. The account database and the log are in `data_dir()`.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path

MAX_LOG_BYTES = 5 * 1024 * 1024


def data_dir() -> Path:
    """Per user, and kept when the app is updated. On macOS the app's sandbox puts it in the app's own container."""
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "TALA Health"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TALA Health"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "tala-health"


def _log_to(path: Path) -> None:
    """Everything printed or logged goes to a file: the app has no console."""
    with contextlib.suppress(OSError):  # another copy of the app has it open (Windows)
        if path.stat().st_size > MAX_LOG_BYTES:
            path.replace(path.with_suffix(".old.log"))
    sys.stdout = sys.stderr = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115  (open until exit)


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


def _stop_with(pid: int) -> None:
    """The app may crash or be killed, so it cannot be trusted to stop us: we watch it instead."""
    def watch() -> None:
        _wait_for_end(pid)
        os._exit(0)  # at once, even in the middle of loading the model; nothing is left half-written

    threading.Thread(target=watch, daemon=True).start()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tala-server")
    parser.add_argument("--ready-file", type=Path, required=True)
    parser.add_argument("--parent-pid", type=int, help="stop when this process does")
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    folder = args.data_dir or data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    _log_to(folder / "server.log")
    if args.parent_pid:
        _stop_with(args.parent_pid)

    os.environ["TALA_DATABASE"] = str(folder / "tala.sqlite3")
    os.environ["TALA_STANDALONE"] = "1"
    os.environ.pop("TALA_REDIS_URL", None)  # no queue here: this server analyses the images itself
    os.environ["DJANGO_SETTINGS_MODULE"] = "tala.api.settings"
    import django
    import uvicorn
    from django.core.management import call_command

    django.setup()
    call_command("migrate", verbosity=0)
    from tala.accounts.models import Hospital
    from tala.api.asgi import application  # loads the model

    setup_needed = not Hospital.objects.exists()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()  # from here on, connections wait for uvicorn instead of being refused
        ready = {"url": f"http://127.0.0.1:{sock.getsockname()[1]}", "setup_needed": setup_needed}
        partial = args.ready_file.with_suffix(".partial")
        partial.write_text(json.dumps(ready), encoding="utf-8")
        partial.replace(args.ready_file)  # in one step: the app never reads half a file
        logging.getLogger("tala").info("Ready on %s", ready["url"])
        uvicorn.Server(uvicorn.Config(application, lifespan="off")).run(sockets=[sock])

