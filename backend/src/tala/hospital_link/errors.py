"""Why the hospital server cannot be used, with a message in French for the user."""


class HospitalServerProblem(Exception):
    """The hospital server is needed and cannot be used."""


class IncompatibleVersions(HospitalServerProblem):
    """This computer or its server must be updated first."""
