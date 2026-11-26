"""Exceptions raised by the TRONITY Driver client."""

from __future__ import annotations


class TronityError(Exception):
    """Base class for all errors of this library."""


class TronityConnectionError(TronityError):
    """Network problem, timeout or server error (retry later)."""


class TronityApiError(TronityError):
    """The API answered with an unexpected status or payload."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class TronityAuthError(TronityError):
    """The credentials were rejected."""


class TronityMfaRequiredError(TronityAuthError):
    """The account requires a second factor, which is not supported yet."""


class TronityLoginFlowError(TronityError):
    """The login pages changed in a way this library does not understand."""
