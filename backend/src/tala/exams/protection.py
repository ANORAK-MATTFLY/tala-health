"""The key that encrypts the history, kept next to its database: `<database>.key`.

On Windows, Windows itself protects it for this Windows account (DPAPI): copied to another computer or account, the file
is of no use. On macOS (and in development), it is a file for its owner only, inside the app's sandbox: FileVault must
then be on. The keychain needs a signed app (#13).
"""
from __future__ import annotations

import base64
import contextlib
import ctypes
import json
import os
import sys
import threading
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

_WINDOWS, _PLAIN = b"DPAPI1:", b"PLAIN1:"
# For the hospital server: any account of the computer may read it, as its menu runs as an administrator and the
# server as Local Service. The folder lets only them in.
LOCAL_MACHINE = 0x4
_ENTROPY = b"TALA Health exam history"


class HistoryUnavailable(Exception):
    """With a message in French. Analyses still work, but are not kept."""


class Box:
    """Encrypts and decrypts what the history keeps about a patient."""

    def __init__(self, key: bytes):
        self._fernet = Fernet(key)

    def seal(self, content: object) -> bytes:
        return self._fernet.encrypt(json.dumps(content, ensure_ascii=False).encode())

    def open(self, sealed: bytes) -> object:
        try:
            return json.loads(self._fernet.decrypt(bytes(sealed)))
        except InvalidToken as exc:
            raise HistoryUnavailable(UNREADABLE) from exc


UNREADABLE = ("L'historique de ce poste ne peut pas être lu : sa clé a changé. Rien n'a été effacé. Si le mot de passe "
              "Windows de ce compte a été réinitialisé, ou si le dossier a été copié depuis un autre ordinateur, "
              "prévenez l'équipe TALA.")
_boxes: dict[Path, Box] = {}
_lock = threading.RLock()


def box(key_file: Path, may_create: bool, machine: bool = False) -> Box:
    """`may_create`: only when the history is empty, so that a lost key is never replaced by another one. `machine`:
    for this computer rather than this account."""
    with _lock:
        if key_file not in _boxes:
            _boxes[key_file] = Box(read_key(key_file) if key_file.exists() else _create(key_file, may_create, machine))
        return _boxes[key_file]


def write_key(key_file: Path, key: bytes, machine: bool) -> None:
    """A key brought back by a backup, protected again for this computer."""
    stored = _WINDOWS + base64.b64encode(_protect(key, machine)) if sys.platform == "win32" else _PLAIN + key
    key_file.parent.mkdir(parents=True, exist_ok=True)
    partial = key_file.with_name(key_file.name + ".partial")
    with contextlib.suppress(FileNotFoundError):
        partial.unlink()
    with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as output:
        output.write(stored)
    partial.replace(key_file)
    with _lock:
        _boxes.pop(key_file, None)


def read_key(key_file: Path) -> bytes:
    """Raises HistoryUnavailable."""
    content = key_file.read_bytes()
    try:
        if content.startswith(_WINDOWS):
            return _unprotect(base64.b64decode(content[len(_WINDOWS):]))
        if content.startswith(_PLAIN) and sys.platform != "win32":
            return content[len(_PLAIN):].strip()
    except (OSError, ValueError) as exc:
        raise HistoryUnavailable(UNREADABLE) from exc
    raise HistoryUnavailable(UNREADABLE)


def _create(key_file: Path, may_create: bool, machine: bool) -> bytes:
    if not may_create:
        raise HistoryUnavailable(UNREADABLE)
    key = Fernet.generate_key()
    write_key(key_file, key, machine)
    return key


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _call(name: str, content: bytes, flags: int = 0) -> bytes:
    """CryptProtectData or CryptUnprotectData, for the current Windows account."""
    crypt32, kernel32 = ctypes.WinDLL("crypt32"), ctypes.WinDLL("kernel32")  # type: ignore[attr-defined]
    given = ctypes.create_string_buffer(content, len(content))
    entropy = ctypes.create_string_buffer(_ENTROPY, len(_ENTROPY))
    blob_in = _Blob(len(content), ctypes.cast(given, ctypes.POINTER(ctypes.c_char)))
    blob_entropy = _Blob(len(_ENTROPY), ctypes.cast(entropy, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    ui_forbidden = 0x1
    # Both take the same arguments: in, description, entropy, reserved, prompt, flags, out.
    done = getattr(crypt32, name)(ctypes.byref(blob_in), None, ctypes.byref(blob_entropy), None, None,
                                  ui_forbidden | flags, ctypes.byref(blob_out))
    if not done:
        raise OSError(f"{name} failed")
    try:
        return ctypes.string_at(blob_out.data, blob_out.size)
    finally:
        kernel32.LocalFree(blob_out.data)


def _protect(content: bytes, machine: bool) -> bytes:
    return _call("CryptProtectData", content, LOCAL_MACHINE if machine else 0)


def _unprotect(content: bytes) -> bytes:
    if sys.platform != "win32":
        raise OSError("Protected by Windows")
    return _call("CryptUnprotectData", content)
