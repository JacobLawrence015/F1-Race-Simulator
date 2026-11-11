"""Error types. Every error the simulator raises on purpose derives from F1SimError.

Each class carries the command-line exit code from CONTRACTS.md section 8.
"""
from __future__ import annotations


class F1SimError(Exception):
    """Base class for all deliberate errors."""

    exit_code = 1


class ConfigError(F1SimError):
    """Bad or contradictory configuration."""

    exit_code = 2


class ValidationError(F1SimError):
    """An imported or downloaded dataset breaks a rule. `problems` is the row-level report."""

    exit_code = 3

    def __init__(self, message: str, problems: list[str] | None = None) -> None:
        super().__init__(message)
        self.problems = list(problems or [])


class MissingDataError(F1SimError):
    """Required data is absent, or a missing value reached a calculation."""

    exit_code = 4


class LeakageError(F1SimError):
    """A read asked for information later than `as_of`."""

    exit_code = 5


class IntegrityError(F1SimError):
    """A simulated race failed an integrity check."""

    exit_code = 6


class RegulationLookupError(F1SimError):
    """No single regulation version applies on the date."""

    exit_code = 7


class CrosswalkError(F1SimError):
    """An identifier cannot be mapped between sources."""

    exit_code = 7


class StrategyValidationError(F1SimError):
    """A strategy breaks the regulations or uses tyres that are not available."""

    exit_code = 8


class SourceError(F1SimError):
    """A data source could not be reached, or kept refusing a request after polite retries."""

    exit_code = 9
