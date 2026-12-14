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


class UnknownDemoCase(BreastDomainError):
    pass
