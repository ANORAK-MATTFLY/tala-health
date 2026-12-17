"""Signed manifests and files that arrive in pieces."""
import base64
import hashlib
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.test import override_settings

from tala.updates import store
from tala.updates.manifest import NotAnUpdate, numbers, read

KEY = Ed25519PrivateKey.generate()
PUBLIC = base64.b64encode(KEY.public_key().public_bytes_raw()).decode()
CONTENT = bytes(range(256)) * 20_000  # 5 MB


def entry(content=CONTENT, name="Setup.exe", **more):
    return {"name": name, "size": len(content), "sha256": hashlib.sha256(content).hexdigest(),
            "url": "https://x/Setup.exe", **more}


def signed(version="9.1.0", key=KEY, prefix="TALAU1", files=None, **more):
    def encode(data):
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    content = {"version": version, "notes": "Mieux", "files": files or {"windows": entry()}, **more}
    text = f"{prefix}.{encode(json.dumps(content).encode())}"
    return f"{text}.{encode(key.sign(text.encode()))}"


def test_only_our_signature_is_accepted():
    assert read(signed() + "\n", PUBLIC).files["windows"].name == "Setup.exe"
    content, signature = signed().split(".")[1], signed("9.9.9").split(".")[2]
    for wrong in (signed(key=Ed25519PrivateKey.generate()), f"TALAU1.{content}.{signature}", "", "TALAU1.x.y",
                  signed(prefix="TALA1")):  # a licence cannot pass for an update
        with pytest.raises(NotAnUpdate):
            read(wrong, PUBLIC)
    with pytest.raises(NotAnUpdate):
        read(signed(), "")  # no key in this version


@pytest.mark.parametrize("wrong", [{"name": "../Setup.exe"}, {"name": "a/b"}, {"name": ".."}, {"size": 0},
                                   {"size": 5 * 1024**4}, {"sha256": "x"}, {"url": "http://x/Setup.exe"}])
def test_a_mistake_in_a_signed_file_is_refused(wrong):
    with pytest.raises(NotAnUpdate):
        read(signed(files={"windows": entry(**wrong)}), PUBLIC)


def test_versions_are_compared_as_numbers():
    assert numbers("1.10.0") > numbers("1.9.9") and numbers("1.2") < numbers("1.2.1")


@pytest.fixture
def update(tmp_path):
    manifest = read(signed(), PUBLIC)
    with override_settings(UPDATES_DIR=tmp_path):
        yield manifest, manifest.files["windows"]


def test_a_cut_download_continues_where_it_stopped(update):
    starts = []

    def source(start):
        starts.append(start)
        yield CONTENT[start:start + 2_000_000]
        if start < 4_000_000:
            raise ConnectionError

    for _ in range(2):
        with pytest.raises(ConnectionError):
            store.receive(*update, source)
        assert not store.is_complete(*update)
    target = store.receive(*update, source)
    assert starts == [0, 2_000_000, 4_000_000]
    assert target.read_bytes() == CONTENT
    store.receive(*update, lambda start: pytest.fail("already here"))


def test_a_connection_that_ends_early_is_a_cut(update):
    with pytest.raises(ConnectionError):
        store.receive(*update, lambda start: [CONTENT[:10]])
    assert store.received(*update) == 10


def test_a_changed_file_is_deleted(update):
    with pytest.raises(store.CannotReceive, match="équipe TALA"):
        store.receive(*update, lambda start: [b"x" * len(CONTENT)])
    assert store.received(*update) == 0


def test_an_endless_file_does_not_fill_the_disk(update):
    def endless(start):
        while True:
            yield b"x" * 1_000_000

    with pytest.raises(store.CannotReceive):
        store.receive(*update, endless)


def test_a_full_disk_is_said(update, monkeypatch):
    monkeypatch.setattr(store.shutil, "disk_usage", lambda _: type("Usage", (), {"free": 1000}))
    with pytest.raises(store.CannotReceive, match="place"):
        store.receive(*update, lambda start: [CONTENT])


def test_other_versions_are_deleted(update, tmp_path):
    store.receive(*update, lambda start: [CONTENT[start:]])
    (tmp_path / "1.0.0").mkdir()
    store.keep_only(update[0])
    assert [f.name for f in tmp_path.iterdir()] == ["9.1.0"]
