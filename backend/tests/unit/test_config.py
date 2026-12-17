import os

import pytest

from tala.shared import config
from tala.shared.config import ServerConfig


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    """`export` changes the real one: put it back after each test."""
    before = dict(os.environ)
    for name in [n for n in before if n.startswith("TALA_")]:
        del os.environ[name]
    yield
    os.environ.clear()
    os.environ.update(before)


def test_a_process_finds_what_the_one_that_started_it_chose(tmp_path):
    chosen = {"is_hospital_server": True, "postgres_port": 5433, "postgres_password": "secret",
              "updates_dir": tmp_path / "updates", "allowed_hosts": ("*", "192.168.1.20"), "redis_url": None}
    config.export(**chosen)
    read = ServerConfig.from_env()
    assert {name: getattr(read, name) for name in chosen} == chosen
    assert (read.standalone, read.hospital_server, read.time_zone) == (False, None, "Africa/Kinshasa")


def test_updates_wait_next_to_the_database_unless_told_otherwise(tmp_path):
    config.export(database=tmp_path / "tala.sqlite3")
    assert ServerConfig.from_env().updates_dir == tmp_path / "updates"


def test_a_misspelt_name_is_refused():
    with pytest.raises(TypeError):
        config.export(standalon=True)
    assert "TALA_STANDALON" not in os.environ
