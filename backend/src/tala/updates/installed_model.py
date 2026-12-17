"""The model on this computer. It is in the data folder, apart from the app: replacing one leaves the other.

    models/state.json       which one is used, and which one to try at the next start
    models/1.0.0/           model.json, card.json, weights/, and head.pt when its last layer was re-trained

A new model is tried at the next start of the app. It replaces the one in use only after it has loaded: if it cannot,
the one in use stays. Made by packaging/build_model.py. No Django here: the model is chosen before it starts.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import re
import shutil
import zipfile
from pathlib import Path

# How a package is laid out, and what the engine must know to run it. Raise it when an older app could not use it.
FORMAT = 1
MAX_STARTS = 3  # a start may also be cut by a power failure: that does not condemn the model
MAX_BYTES = 4 * 1024**3
log = logging.getLogger("tala")


class BadModel(Exception):
    """This package cannot be used."""


def describe(folder: Path) -> dict:
    """`version`, `format` and `files`, with the fingerprint of each."""
    try:
        return _description((folder / "model.json").read_text(encoding="utf-8"))
    except OSError as exc:
        raise BadModel(f"No model in {folder}") from exc


def _description(text: str) -> dict:
    try:
        described = json.loads(text)
        names = list(described["files"])
        sound = (re.fullmatch(r"\d+\.\d+\.\d+", described["version"]) and "card.json" in names and all(
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*", name) for name in names))
    except (ValueError, KeyError, TypeError) as exc:
        raise BadModel("model.json cannot be read") from exc
    if not sound:
        raise BadModel("model.json is wrong")
    if described.get("format") != FORMAT:
        raise BadModel(f"Model {described['version']} has format {described.get('format')}: this app knows {FORMAT}")
    return described


class Models:
    def __init__(self, folder: Path):
        self._folder = folder
        self._file = folder / "state.json"

    def _state(self) -> dict:
        state = {"active": "", "next": "", "starts": 0, "refused": ""}
        with contextlib.suppress(OSError, ValueError):
            state.update(json.loads(self._file.read_text(encoding="utf-8")))
        return state

    def _change(self, **changes: object) -> None:
        self._folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        partial = self._file.with_suffix(".partial")
        partial.write_text(json.dumps({**self._state(), **changes}), encoding="utf-8")
        partial.replace(self._file)

    @property
    def waiting(self) -> str:
        """The version to use from the next start on; "" for none."""
        return self._state()["next"]

    @property
    def refused(self) -> str:
        """The last version that could not be used here; "" for none."""
        return self._state()["refused"]

    def choose(self, in_the_app: Path) -> Path:
        """The model to load now. The one that came inside the app is only for a computer that has none it can use: a
        newer one must be allowed like any other."""
        state = self._state()
        if state["next"]:
            if state["starts"] < MAX_STARTS and self._usable(state["next"]):
                self._change(starts=state["starts"] + 1)
                return self._folder / state["next"]
            self.refuse(state["next"])
        if state["active"] and self._usable(state["active"]):
            return self._folder / state["active"]
        version = describe(in_the_app)["version"]
        partial = self._folder / f"{version}.partial"
        shutil.rmtree(partial, ignore_errors=True)
        shutil.copytree(in_the_app, partial)
        self._put(partial, version)
        self._change(active=version)
        return self._folder / version

    def _usable(self, version: str) -> bool:
        try:
            files = describe(self._folder / version)["files"]
        except BadModel as exc:
            log.error("%s", exc)
            return False
        return all((self._folder / version / name).is_file() for name in files)

    def _put(self, partial: Path, version: str) -> None:
        shutil.rmtree(self._folder / version, ignore_errors=True)
        partial.rename(self._folder / version)

    def loaded(self, version: str) -> None:
        """It works: from now on, it is the one in use. The one before is kept."""
        state = self._state()
        if version != state["next"]:
            return
        self._change(active=version, next="", starts=0, refused="")
        log.info("Model %s replaces %s", version, state["active"])
        for other in self._folder.iterdir():
            if other.is_dir() and other.name not in (version, state["active"]):
                shutil.rmtree(other, ignore_errors=True)

    def refuse(self, version: str) -> None:
        """It could not be loaded: the one in use stays."""
        if version and version == self._state()["next"]:
            log.error("Model %s cannot be used here", version)
            self._change(next="", starts=0, refused=version)

    def install(self, package: Path, version: str) -> None:
        """From the zip file of a version, whose signature was checked: for the next start."""
        try:
            with zipfile.ZipFile(package) as archive:
                described = _description(archive.read("model.json").decode("utf-8"))
                if described["version"] != version:
                    raise BadModel(f"This package is version {described['version']}, not {version}")
                if sum(info.file_size for info in archive.infolist()) > MAX_BYTES:
                    raise BadModel("This package is too big")
                partial = self._folder / f"{version}.partial"
                shutil.rmtree(partial, ignore_errors=True)
                for name, expected in described["files"].items():  # only these, whatever else is inside
                    target = partial / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(name) as content, open(target, "wb") as output:
                        shutil.copyfileobj(content, output, 1024 * 1024)
                    with open(target, "rb") as written:
                        if hashlib.file_digest(written, "sha256").hexdigest() != expected:
                            raise BadModel(f"{name} is damaged")
                (partial / "model.json").write_bytes(archive.read("model.json"))
        except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as exc:
            raise BadModel("This package cannot be read") from exc
        self._put(partial, version)
        self._change(next=version, starts=0)
