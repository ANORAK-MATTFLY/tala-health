"""A copy of the data just before a new version converts the database: an older version may not read it afterwards."""
from __future__ import annotations

import contextlib
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

LABEL = "avant-mise-a-jour"
KEPT = 3
log = logging.getLogger("tala")


def will_convert() -> bool:
    """Whether `migrate` is about to change a database that is already in use."""
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    return bool(executor.loader.applied_migrations) and bool(
        executor.migration_plan(executor.loader.graph.leaf_nodes()))


def copy_database(database: Path) -> Path | None:
    """For a computer: next to its database, in `backups`. The last ones are kept.

    When it fails, such as on a full disk, the app must still start: doctors need the analysis more than the list of
    accounts. To reconsider once exams are stored here.
    """
    folder = database.parent / "backups"
    try:
        folder.mkdir(exist_ok=True, mode=0o700)
        file = folder / f"{database.stem}-{datetime.now():%Y-%m-%d-%H%M%S}-{LABEL}.sqlite3"
        partial = file.with_suffix(".partial")
        partial.unlink(missing_ok=True)
        with (contextlib.closing(sqlite3.connect(database)) as source,
              contextlib.closing(sqlite3.connect(partial)) as to):
            source.backup(to)  # also right if another program is writing to it
        partial.chmod(0o600)
        partial.replace(file)
        for old in sorted(folder.glob(f"{database.stem}-*-{LABEL}.sqlite3"), reverse=True)[KEPT:]:
            old.unlink()
    except (OSError, sqlite3.Error):
        log.exception("The database could not be copied before the update")
        return None
    log.info("Database copied to %s before the update", file)
    return file
