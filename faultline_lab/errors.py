"""Typed errors for Faultline (no bare strings crossing layers)."""


class FaultlineError(Exception):
    """User-facing fatal error; CLI prints it and exits non-zero."""


class ManifestError(FaultlineError):
    pass


class SafetyError(FaultlineError):
    """Raised when a name/path/argument fails validation (§13.1, §13.2)."""
