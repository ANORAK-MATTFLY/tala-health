from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tala.breast.domain.model import Mammogram


class BreastDomainError(Exception):
    """Base class: errors with a message safe to show to the user (in French, like the interface)."""


class UnreadableImage(BreastDomainError):
    pass


class TooManyImages(BreastDomainError):
    pass


class NothingToAnalyse(BreastDomainError):
    def __init__(self, message: str, problems: list[tuple[str, str]]):
        super().__init__(message)
        self.problems = problems


class LabelsNeeded(BreastDomainError):
    """Some images do not say which breast and view they show. `images` holds them by position."""

    def __init__(self, images: list[tuple[int, Mammogram]]):
        super().__init__("Indiquez le sein et la vue de chaque image.")
        self.images = images


class MixedPatients(BreastDomainError):
    """The images of one exam are of two different women: their results would be mixed up."""


class UnknownDemoCase(BreastDomainError):
    pass
