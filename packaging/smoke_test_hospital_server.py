"""Check a packaged hospital server as a hospital uses it: create an account, start it, sign in from a computer.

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

START_TIMEOUT = 120


def check(server: Path, folder: Path) -> None:
    started = time.time()
    menu = subprocess.run([server, "--data-dir", folder], input="2\nHopital d'essai\n4826\n4826\n0\n", text=True,
                          errors="replace", capture_output=True, timeout=START_TIMEOUT)
    sys.stdout.reconfigure(errors="replace")  # Windows: not every character can be printed when there is no console
    print(menu.stdout, menu.stderr)
    code = re.search(r"Code +: ([A-Z2-7-]{19})", menu.stdout)
    assert menu.returncode == 0 and code, "the menu failed"

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen([server, "run", "--data-dir", folder, "--port", str(port)])
    try:
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if process.poll() is not None or time.time() - started > START_TIMEOUT:
                    raise SystemExit("It did not start") from None
                time.sleep(0.2)
        sign_in(f"127.0.0.1:{port}", code[1])
        print(f"Signed in through it after {time.time() - started:.1f} s")
    except BaseException:
        print((folder / "server.log").read_text(encoding="utf-8", errors="replace")[-8000:], file=sys.stderr)
        raise
    finally:
        process.kill()
        process.wait()


def sign_in(address: str, code: str) -> None:
    """With the code a computer uses."""
    os.environ.update(DJANGO_SETTINGS_MODULE="tala.api.settings", TALA_HOSPITAL_SERVER=address,
                      TALA_HOSPITAL_SERVER_CODE=code)
    import django

    django.setup()
    from tala.api import hospital_link

    status, body = hospital_link._ask("hopital d'essai", "4826")
    assert (status, body["hospital"]["name"]) == (200, "Hopital d'essai"), (status, body)
    assert hospital_link._ask("hopital d'essai", "0000")[0] == 401


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    # ignore_cleanup_errors: Windows may still hold the log for an instant after the server ends.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        check(Path(sys.argv[1]).resolve(), Path(tmp))
