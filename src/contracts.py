"""Shared service limits and public error contract."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPACES = ("personal", "demo")
MAX_FILE = 8 * 1024 * 1024
MAX_REQUEST = 48 * 1024 * 1024
MAX_RECORDS = 100_000


class Invalid(ValueError):
    """A safe message for clients."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def stamp(now):
    return now.isoformat(timespec="seconds")
