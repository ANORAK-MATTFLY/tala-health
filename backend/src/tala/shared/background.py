"""Work done again and again in its own thread, for as long as the server runs."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable


class Background:
    def __init__(self, every_seconds: float, when_it_fails: str):
        """`when_it_fails`: for the log. The work is then tried again at the next turn."""
        self._every_seconds = every_seconds
        self._when_it_fails = when_it_fails
        self._wake = threading.Event()

    def soon(self) -> None:
        """There is something to do: do not wait for the next turn."""
        self._wake.set()

    def start(self, work: Callable[[], object]) -> None:
        def loop() -> None:
            while True:
                self._wake.clear()  # before the work: what is asked meanwhile needs another turn
                try:
                    work()
                except Exception:
                    logging.getLogger("tala").exception(self._when_it_fails)
                self._wake.wait(self._every_seconds)

        threading.Thread(target=loop, daemon=True).start()
