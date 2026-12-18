import sqlite3
import sys

from tala.updates import before_update


def accounts(file):
    with sqlite3.connect(file) as connection:
        return [name for (name,) in connection.execute("SELECT name FROM accounts")]


def database(tmp_path):
    file = tmp_path / "tala.sqlite3"
    with sqlite3.connect(file) as connection:
        connection.execute("CREATE TABLE accounts (name)")
        connection.execute("INSERT INTO accounts VALUES ('Chef')")
    return file


def test_the_copy_is_complete_and_private(tmp_path):
    file = database(tmp_path)
    copy = before_update.copy_database(file)
    with sqlite3.connect(file) as connection:
        connection.execute("DELETE FROM accounts")
    assert accounts(copy) == ["Chef"]
    assert copy.parent == tmp_path / "backups"
    if sys.platform != "win32":
        assert copy.stat().st_mode & 0o077 == 0


def test_only_the_last_copies_are_kept(tmp_path):
    file, folder = database(tmp_path), tmp_path / "backups"
    folder.mkdir()
    for year in range(2020, 2026):
        (folder / f"tala-{year}-01-01-000000-avant-mise-a-jour.sqlite3").touch()
    (folder / "hospital-X-2020-01-01-000000-avant-mise-a-jour.sqlite3").touch()  # another database's
    copy = before_update.copy_database(file)
    assert sorted(f.name[:9] for f in folder.glob("tala-*")) == ["tala-2024", "tala-2025", copy.name[:9]]
    assert len(list(folder.glob("hospital-*"))) == 1


def test_the_app_starts_even_when_the_copy_fails(tmp_path):
    file = database(tmp_path)
    (tmp_path / "backups").touch()  # a file where the folder should be
    assert before_update.copy_database(file) is None
    assert accounts(file) == ["Chef"]


def test_what_is_deleted_for_good_leaves_the_copies_too(tmp_path):
    file = database(tmp_path)
    with sqlite3.connect(file) as connection:
        connection.execute("CREATE TABLE exams_exam (id, sealed)")
        connection.executemany("INSERT INTO exams_exam VALUES (?, ?)", [("a", "SECRET-A" * 50), ("b", "KEEP")])
    copy = before_update.copy_database(file)
    old = tmp_path / "backups" / "tala-2020-01-01-000000-avant-mise-a-jour.sqlite3"
    database(tmp_path / "old" if (tmp_path / "old").mkdir() is None else tmp_path).replace(old)  # without the table
    before_update.forget(file, "exams_exam", ["a"])
    with sqlite3.connect(copy) as connection:
        assert [row for (row,) in connection.execute("SELECT id FROM exams_exam")] == ["b"]
    assert b"SECRET-A" not in copy.read_bytes()

