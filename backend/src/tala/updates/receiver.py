"""Brings installers here, one at a time, and remembers why one has not arrived yet."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from tala.updates import store
from tala.updates.manifest import File, Manifest
from tala.updates.store import CannotReceive, Source

log = logging.getLogger("tala")


class Receiver:
    def __init__(self) -> None:
        self._busy = threading.Lock()
        self._problems: dict[str, str] = {}  # by system

    def problem(self, system: str) -> str:
        """In French for the user; "" for none."""
        return self._problems.get(system, "")

    def forget_problems(self) -> None:
        self._problems.clear()

    def fetch(self, system: str, manifest: Manifest, file: File, source: Source,
              then: Callable[[], None] = lambda: None) -> None:
        """Can take long, and does not use the database. What was received stays after a cut: calling it again
        continues. `then`: what to do with the file; it may raise CannotReceive too."""
        if not self._busy.acquire(blocking=False):
            return  # already on it
        try:
            store.receive(manifest, file, source)
            then()
            self._problems.pop(system, None)
            log.info("Update %s received for %s", manifest.folder, system)
        except CannotReceive as exc:
            log.error("Update: %s", exc)
            self._problems[system] = str(exc)
        except (OSError, ValueError) as exc:  # no internet, cut connection
            log.warning("Update not received yet: %r", exc)
            self._problems[system] = "La connexion a été coupée. Le téléchargement continuera tout seul."
        finally:
            self._busy.release()
