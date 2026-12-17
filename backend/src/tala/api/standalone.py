"""The server inside the desktop app (packaging/tala_server.spec): started by the app, for this computer only.

    tala-server --ready-file <path> --parent-pid <pid>

It listens on 127.0.0.1 on a free port, writes {"url", "setup_needed"} to the ready file once the model is loaded, and
stops when the app does. The account database and the log are in `data_dir()`.

It is three programs: this one, Redis, and the Celery worker that holds the model (this program again, with --worker).
If one stops, all do, and the app offers to start again.

With --hospital-server and --hospital-server-code, logins are checked by the hospital server (hospital_link.py).
"""
from __future__ import annotations

import argparse
import contextlib
import json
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

from tala.shared.config import redis_server_path
from tala.shared.log_file import log_to, shorten
from tala.shared.server_code import normalise

WORKER_READY = "tala:worker-ready"


def data_dir() -> Path:
    """Per user, and kept when the app is updated. On macOS the app's sandbox puts it in the app's own container."""
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "TALA Health"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TALA Health"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "tala-health"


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


def _stop_with(pid: int, before: Callable[[], None] = lambda: None) -> None:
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


def _start_redis(folder: Path) -> tuple[subprocess.Popen, str]:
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
    process.stdin.write("".join(f"{key} {value}\n" for key, value in config.items()).encode())
    process.stdin.close()
    return process, f"redis://:{password}@127.0.0.1:{port}/0"


def _start_worker(folder: Path) -> subprocess.Popen:
    program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "tala.api.standalone"]
    return _start([*program, "--worker", "--parent-pid", str(os.getpid()), "--data-dir", str(folder)],
                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _run_worker() -> None:
    import django
    from celery.signals import worker_ready
    from redis import Redis

    django.setup()
    from tala.api.container import use_cases
    from tala.api.queue import app

    use_cases()  # loads the model; if it fails, everything stops
    redis = Redis.from_url(os.environ["TALA_REDIS_URL"])
    worker_ready.connect(lambda **_: redis.set(WORKER_READY, 1), weak=False)
    # "solo": analyse in this process. Celery's usual way, a process that copies itself, does not exist on Windows.
    app.worker_main(["worker", "--pool", "solo", "--loglevel", "INFO", "--without-gossip", "--without-mingle"])


def _stop_redis() -> None:
    """Done by the worker when the server is gone, which may have been killed without a chance to do it."""
    from redis import Redis

    Redis.from_url(os.environ["TALA_REDIS_URL"]).shutdown(nosave=True)


def _wait_for_worker(programs: list[subprocess.Popen]) -> None:
    from redis.exceptions import RedisError

    from tala.api import queue

    while all(p.poll() is None for p in programs):
        with contextlib.suppress(RedisError):  # still starting
            if queue.connection().exists(WORKER_READY):
                return
        time.sleep(0.2)
    raise SystemExit("Redis or the worker stopped while starting")


def _stop_if_one_stops(programs: list[subprocess.Popen]) -> None:
    def watch() -> None:
        while all(p.poll() is None for p in programs):
            time.sleep(1)
        logging.getLogger("tala").error("Redis or the worker has stopped: stopping")
        _kill(programs)
        os._exit(1)

    threading.Thread(target=watch, daemon=True).start()


def _kill(programs: list[subprocess.Popen]) -> None:
    for program in programs:
        with contextlib.suppress(OSError):
            program.kill()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tala-server")
    parser.add_argument("--ready-file", type=Path)
    parser.add_argument("--worker", action="store_true", help="used by the server to start its worker")
    parser.add_argument("--parent-pid", type=int, help="stop when this process does")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--hospital-server", help="address of the hospital server, e.g. 192.168.1.20:8443")
    parser.add_argument("--hospital-server-code", type=normalise, help="the code it shows")
    args = parser.parse_args(argv)

    folder = args.data_dir or data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "server.log"
    if args.worker:
        log_to(log)
        _stop_with(args.parent_pid, before=_stop_redis)
        _run_worker()
        return
    if not args.ready_file:
        parser.error("--ready-file is required")
    if args.hospital_server and not args.hospital_server_code:
        parser.error("--hospital-server-code is required")
    shorten(log)
    log_to(log)

    database = "tala.sqlite3"  # this computer's own account
    if args.hospital_server:
        # A separate file: its accounts are copies, and must not open or change the computer's own account.
        database = f"hospital-{args.hospital_server_code}.sqlite3"
        os.environ["TALA_HOSPITAL_SERVER"] = args.hospital_server
        os.environ["TALA_HOSPITAL_SERVER_CODE"] = args.hospital_server_code
    os.environ["TALA_DATABASE"] = str(folder / database)
    os.environ["TALA_UPDATES_DIR"] = str(folder / "updates")
    os.environ["TALA_STANDALONE"] = "1"
    os.environ["DJANGO_SETTINGS_MODULE"] = "tala.api.settings"
    redis, os.environ["TALA_REDIS_URL"] = _start_redis(folder)
    programs = [redis]
    if args.parent_pid:
        _stop_with(args.parent_pid, before=lambda: _kill(programs))
    try:
        programs.append(_start_worker(folder))
        _serve(args.ready_file, programs)
    finally:
        _kill(programs)


def _serve(ready_file: Path, programs: list[subprocess.Popen]) -> None:
    import django
    import uvicorn
    from django.conf import settings
    from django.core.management import call_command

    from tala.api import before_update

    django.setup()
    if before_update.will_convert():
        before_update.copy_database(Path(os.environ["TALA_DATABASE"]))
    call_command("migrate", verbosity=0)
    from tala.accounts.models import Account
    from tala.api import hospital_link
    from tala.api.asgi import application
    from tala.central import service as central
    from tala.updates import service as updates

    _wait_for_worker(programs)  # the model is loaded
    if settings.HOSPITAL_SERVER:
        central.start(relay=hospital_link.relay)
    else:
        central.start(status=lambda: {"accounts": Account.objects.filter(is_active=True).count()})
        updates.start(central.update_url)
    _stop_if_one_stops(programs)
    setup_needed = not settings.HOSPITAL_SERVER and not Account.objects.exists()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()  # from here on, connections wait for uvicorn instead of being refused
        ready = {"url": f"http://127.0.0.1:{sock.getsockname()[1]}", "setup_needed": setup_needed}
        partial = ready_file.with_suffix(".partial")
        partial.write_text(json.dumps(ready), encoding="utf-8")
        partial.replace(ready_file)  # in one step: the app never reads half a file
        logging.getLogger("tala").info("Ready on %s", ready["url"])
        uvicorn.Server(uvicorn.Config(application, lifespan="off")).run(sockets=[sock])


if __name__ == "__main__":
    main()
