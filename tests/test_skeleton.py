"""Skeleton checks: the package imports, its error type and its typing marker."""

from __future__ import annotations

from pathlib import Path

import handbook_kit
from handbook_kit.errors import HandbookError


def test_package_imports() -> None:
    assert handbook_kit.__doc__


def test_handbook_error_is_exception() -> None:
    assert issubclass(HandbookError, Exception)
    assert str(HandbookError("x.md: bad")) == "x.md: bad"


def test_py_typed_ships() -> None:
    assert Path(handbook_kit.__file__).with_name("py.typed").is_file()
