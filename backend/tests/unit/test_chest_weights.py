"""The chest CT model on a computer, when the app is installed and replaced."""
import shutil

import pytest

from tala.chest.infrastructure.weights import CALIBRATION, NETWORKS, is_installed, keep


@pytest.fixture
def inside(tmp_path):
    folder = tmp_path / "app"
    folder.mkdir()
    for name in (CALIBRATION, *(f"{n}.ckpt" for n in range(NETWORKS))):
        (folder / name).write_text("first")
    return folder


@pytest.fixture
def kept(tmp_path):
    return tmp_path / "data" / "chest-model"


def test_it_stays_when_the_app_is_replaced_by_one_without(inside, kept):
    assert keep(inside, kept) == kept
    shutil.rmtree(inside)
    assert is_installed(keep(inside, kept))


def test_a_computer_that_never_had_it_has_none(tmp_path, kept):
    assert not is_installed(keep(tmp_path / "absent", kept))


def test_a_newer_one_replaces_it_whole(inside, kept):
    keep(inside, kept)
    (inside / "0.ckpt").rename(inside / "new.ckpt")
    keep(inside, kept)
    assert is_installed(kept)
    assert (kept / "new.ckpt").is_file()


def test_a_full_disk_does_not_stop_the_app(inside, kept, monkeypatch):
    def full(*_):
        raise OSError("No space left on device")

    monkeypatch.setattr(shutil, "copytree", full)
    assert keep(inside, kept) == inside
