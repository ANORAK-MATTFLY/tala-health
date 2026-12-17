import sys

import pytest

from tala.exams import protection
from tala.exams.protection import HistoryUnavailable


@pytest.fixture(autouse=True)
def _fresh():
    protection._boxes.clear()
    yield
    protection._boxes.clear()


def test_a_key_is_made_once_and_only_for_an_empty_history(tmp_path):
    key = tmp_path / "tala.sqlite3.key"
    with pytest.raises(HistoryUnavailable, match="Rien n'a été effacé"):
        protection.box(key, may_create=False)  # exams exist but their key is gone: never replace it
    sealed = protection.box(key, may_create=True).seal({"name": "Espérance"})
    assert b"Esp" not in sealed
    if sys.platform != "win32":
        assert key.stat().st_mode & 0o077 == 0
    protection._boxes.clear()
    assert protection.box(key, may_create=False).open(sealed) == {"name": "Espérance"}


def test_another_key_cannot_read_and_says_so(tmp_path):
    sealed = protection.box(tmp_path / "a.key", may_create=True).seal({"x": 1})
    with pytest.raises(HistoryUnavailable):
        protection.box(tmp_path / "b.key", may_create=True).open(sealed)
    (tmp_path / "c.key").write_bytes(b"DPAPI1:bm9wZQ==")  # protected by Windows, and on another computer
    with pytest.raises(HistoryUnavailable):
        protection.box(tmp_path / "c.key", may_create=True)
