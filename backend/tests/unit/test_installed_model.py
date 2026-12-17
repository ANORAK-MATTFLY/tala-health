"""The model of a computer: which one is loaded, and what happens when a new one cannot be."""
import hashlib
import json
import zipfile

import pytest

from tala.updates.installed_model import MAX_STARTS, BadModel, Models, describe


def package(folder, version="1.0.0", **changes):
    contents = {"card.json": b"{}", "weights/cancer/a.pth": version.encode() * 100}
    described = {"version": version, "format": 1,
                 "files": {name: hashlib.sha256(content).hexdigest() for name, content in contents.items()}, **changes}
    for name, content in {**contents, "model.json": json.dumps(described).encode()}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(content)
    return folder


def zipped(tmp_path, version="1.1.0", **changes):
    folder, archive = package(tmp_path / f"made-{version}", version, **changes), tmp_path / f"{version}.zip"
    with zipfile.ZipFile(archive, "w") as output:
        for file in folder.rglob("*"):
            output.write(file, file.relative_to(folder).as_posix())
    return archive


@pytest.fixture
def inside(tmp_path):
    return package(tmp_path / "app" / "model")


@pytest.fixture
def models(tmp_path):
    return Models(tmp_path / "data" / "models")


def start(models, inside, works=True):
    version = describe(models.choose(inside))["version"]
    (models.loaded if works else models.refuse)(version)
    return version


def test_the_model_stays_when_the_app_is_replaced_by_one_without(models, inside):
    with pytest.raises(BadModel):
        models.choose(inside.parent / "absent")
    assert start(models, inside) == "1.0.0"
    assert start(models, inside.parent / "absent") == "1.0.0"


def test_a_newer_model_that_comes_with_the_app_is_not_used_without_being_allowed(models, inside, tmp_path):
    start(models, inside)
    assert start(models, package(tmp_path / "newer", "2.0.0")) == "1.0.0"


def test_a_new_model_is_used_from_the_next_start_and_the_one_before_is_kept(models, inside, tmp_path):
    start(models, inside)
    for version in ("1.1.0", "1.2.0"):
        models.install(zipped(tmp_path, version), version)
        assert models.waiting == version
        assert start(models, inside) == version
        assert models.waiting == ""
    kept = sorted(p.name for p in (tmp_path / "data" / "models").iterdir() if p.is_dir())
    assert kept == ["1.1.0", "1.2.0"]


def test_a_model_that_cannot_be_loaded_leaves_the_one_in_use(models, inside, tmp_path):
    start(models, inside)
    models.install(zipped(tmp_path), "1.1.0")
    assert start(models, inside, works=False) == "1.1.0"
    assert (models.refused, models.waiting) == ("1.1.0", "")
    assert start(models, inside) == "1.0.0"


def test_a_model_that_crashes_everything_is_given_up_but_not_after_one_power_cut(models, inside, tmp_path):
    start(models, inside)
    models.install(zipped(tmp_path), "1.1.0")
    tried = [describe(models.choose(inside))["version"] for _ in range(MAX_STARTS + 1)]  # nobody says how it ended
    assert tried == ["1.1.0"] * MAX_STARTS + ["1.0.0"]
    assert models.refused == "1.1.0"


def test_when_the_model_in_use_is_damaged_the_one_of_the_app_is_used(models, inside, tmp_path):
    start(models, inside)
    (tmp_path / "data" / "models" / "1.0.0" / "card.json").unlink()
    assert start(models, package(tmp_path / "newer", "2.0.0")) == "2.0.0"


@pytest.mark.parametrize("changes", [
    {"format": 2}, {"version": "1.1"}, {"files": {}}, {"files": {"card.json": "0" * 64}},
    {"files": {"card.json": "0" * 64, "../../evil": "0" * 64}}, {"files": {"card.json": "0" * 64, "/evil": "0" * 64}}])
def test_a_wrong_package_changes_nothing(models, inside, tmp_path, changes):
    start(models, inside)
    with pytest.raises(BadModel):
        models.install(zipped(tmp_path, **changes), "1.1.0")
    assert models.waiting == ""
    (tmp_path / "cut.zip").write_bytes(b"PK")
    with pytest.raises(BadModel):
        models.install(tmp_path / "cut.zip", "1.1.0")
    with pytest.raises(BadModel, match="not 1.2.0"):  # another version than the one that was signed
        models.install(zipped(tmp_path), "1.2.0")
    assert start(models, inside) == "1.0.0"
