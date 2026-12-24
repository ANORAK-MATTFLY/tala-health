from __future__ import annotations


class ChestDomainError(Exception):
    """Base class: errors with a message safe to show to the user (in French, like the interface)."""


class UnreadableSlice(ChestDomainError):
    """This file is not a slice of a CT scan. The others may still make a complete one."""


class UnsuitableScan(ChestDomainError):
    """The files do not make one complete chest CT scan: a risk computed from them would mean nothing."""

    def __init__(self, message: str, problems: list[tuple[str, str]] | None = None):
        super().__init__(message)
        self.problems = problems or []


class ModelNotInstalled(ChestDomainError):
    def __init__(self) -> None:
        super().__init__("L'analyse des scanners du thorax n'est pas installée sur cet ordinateur.")
