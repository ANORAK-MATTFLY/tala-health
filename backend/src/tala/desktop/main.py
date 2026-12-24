"""The server inside the desktop app (packaging/tala_server.spec): started by the app, for this computer only.

    tala-server --ready-file <path> --parent-pid <pid>

It listens on 127.0.0.1 on a free port, writes {"url", "setup_needed"} to the ready file once the model is loaded, and
stops when the app does. The account database and the log are in `data_dir()`.

It is three programs: this one (server.py), Redis, and the Celery worker that holds the model (worker.py: this program
again, with --worker). Where the chest CT model is installed, a second worker holds it. If one stops, all do, and the
app offers to start again.

With --hospital-server and --hospital-server-code, logins are checked by the hospital server (tala.hospital_link).

server.py and worker.py use Django, so they are imported here only once it is set up.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from tala.chest.infrastructure.weights import is_installed, keep
from tala.desktop import programs
from tala.shared import config
from tala.shared.log_file import log_to, shorten
from tala.shared.server_code import normalise
from tala.updates.installed_model import BadModel, Models


def data_dir() -> Path:
    """Per user, and kept when the app is updated. On macOS the app's sandbox puts it in the app's own container."""
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "TALA Health"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TALA Health"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "tala-health"


def _run_server(args: argparse.Namespace, folder: Path) -> None:
    database = "tala.sqlite3"  # this computer's own account
    if args.hospital_server:
        # A separate file: its accounts are copies, and must not open or change the computer's own account.
        database = f"hospital-{args.hospital_server_code}.sqlite3"
        config.export(hospital_server=args.hospital_server, hospital_server_code=args.hospital_server_code)
    redis, redis_url = programs.start_redis(folder)
    running = [redis]
    if args.parent_pid:
        programs.stop_with(args.parent_pid, before=lambda: programs.kill(running))
    try:
        models = Models(folder / "models")
        try:
            config.export(model_dir=models.choose(config.REPO_ROOT / "model"))
        except BadModel as exc:
            if getattr(sys, "frozen", False):  # otherwise the repository's files are used
                raise SystemExit(f"No model here: install TALA Health with its full installer ({exc})") from exc
        sybil = keep(config.Settings.from_env().sybil_weights, folder / "chest-model")
        config.export(sybil_dir=sybil)
        config.export(standalone=True, database=folder / database, updates_dir=folder / "updates", redis_url=redis_url)
        running.append(programs.start_worker(folder))
        if is_installed(sybil):
            running.append(programs.start_worker(folder, "chest"))
        import django

        django.setup()
        from tala.desktop import server

        server.serve(args.ready_file, running)
    finally:
        programs.kill(running)


def _run_worker(args: argparse.Namespace) -> None:
    programs.stop_with(args.parent_pid, before=programs.stop_redis)
    import django

    django.setup()
    from tala.desktop import worker

    worker.run_chest() if args.worker == "chest" else worker.run()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tala-server")
    parser.add_argument("--ready-file", type=Path)
    parser.add_argument("--worker", choices=("breast", "chest"), help="used by the server to start its worker")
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
        _run_worker(args)
        return
    if not args.ready_file:
        parser.error("--ready-file is required")
    if args.hospital_server and not args.hospital_server_code:
        parser.error("--hospital-server-code is required")
    shorten(log)
    log_to(log)
    _run_server(args, folder)


if __name__ == "__main__":
    main()
