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
    """Some images do not say which breast and view they show. `images` holds their (position, file name)."""

    def __init__(self, images: list[tuple[int, str]]):
        super().__init__("Indiquez le sein et la vue de chaque image.")
        self.images = images


class UnknownDemoCase(BreastDomainError):
    pass
