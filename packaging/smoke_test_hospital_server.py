"""Check a packaged hospital server as a hospital uses it: start it, create an account, sign in from a computer.

    python packaging/smoke_test_hospital_server.py <tala-hospital-server executable>
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TIMEOUT = 180


def check(server: Path, folder: Path) -> None:
    from tala.hospital_server import database

    sys.stdout.reconfigure(errors="replace")  # Windows: not every character can be printed when there is no console
    started = time.time()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen([server, "run", "--data-dir", folder, "--port", str(port)])
    try:
        # The menu waits for the server.
        menu = subprocess.run([server, "--data-dir", folder, "--port", str(port)], text=True, errors="replace",
                              input="2\nDr d'essai\n4826\n4826\n2\n7\n\n6\n0\n", capture_output=True, timeout=TIMEOUT)
        print(menu.stdout, menu.stderr)
        code = re.search(r"Code +: ([A-Z2-7-]{19})", menu.stdout)
        assert menu.returncode == 0 and code, "the menu failed"
        assert list((folder / "backups").glob("*.talabackup")), "no backup"
        sign_in(f"127.0.0.1:{port}", code[1])
        print(f"Signed in through it after {time.time() - started:.1f} s")
    except BaseException:
        for log in ("server.log", "postgres.log"):
            if (folder / log).exists():
                print((folder / log).read_text(encoding="utf-8", errors="replace")[-8000:], file=sys.stderr)
        raise
    finally:
        process.kill()
        process.wait()
        database.stop(folder)  # killed, the server could not do it


def sign_in(address: str, code: str) -> None:
    """With the code a computer uses."""
    os.environ.update(DJANGO_SETTINGS_MODULE="tala.api.settings", TALA_HOSPITAL_SERVER=address,
                      TALA_HOSPITAL_SERVER_CODE=code)
    import django

    django.setup()
    from tala.hospital_link import connection

    def login(pin: str) -> tuple[int, dict]:
        return connection.ask("POST", "/api/auth/login", {"name": "dr d'essai", "password": pin})

    status, body = login("4826")
    assert (status, body["account"]) == (200, {"name": "Dr d'essai", "role": "administrator"}), (status, body)
    assert login("0000")[0] == 401

    # The history of exams: a computer gives one, and finds it again with its patient.
    patient = {"name": "Essai Paquet", "number": "PKG-4242", "birth_date": "", "study_date": "", "accession_number": "",
               "study_uid": ""}
    exam = {"id": "b2" * 16, "at": "2026-12-18T10:00:00+01:00", "analysed_by": "Dr d'essai", "model": "test",
            "model_version": "1.0.0", "threshold": 0.42, "app_version": "1.0.0",
            "summary": [{"side": "L", "outcome": "no_sign"}],
            "result": {"breasts": [], "views": [], "problems": [], "evaluation": {"threshold": 0.42}}, "patient": patient}
    token = body["token"]
    status, answer = connection.ask("POST", "/api/breast/exams/incoming", [exam], token)
    assert status == 204, (status, answer)
    status, found = connection.ask("GET", "/api/breast/exams?q=PKG-4242", token=token)
    assert status == 200 and [e["patient"]["name"] for e in found["exams"]] == ["Essai Paquet"], (status, found)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    # ignore_cleanup_errors: Windows may still hold the logs for an instant after the server ends.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        check(Path(sys.argv[1]).resolve(), Path(tmp))
