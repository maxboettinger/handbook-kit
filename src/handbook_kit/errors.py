"""Errors raised by handbook_kit."""

from __future__ import annotations


class HandbookError(Exception):
    """Bad handbook input: a malformed file, a failed git call or an invalid declaration."""
