"""Glob matching shared by the drift gate and the inventory checks."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

from handbook_kit.errors import HandbookError

_TOKEN = re.compile(r"\*\*/|\*\*|\*|\?|.", re.DOTALL)
_WILDCARDS = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}


def compile_glob(glob: str) -> re.Pattern[str]:
    """Compile a glob into a pattern for `.match` against a whole path.

    `**/` spans zero or more folders, `**` anything, `*` and `?` stay within one
    segment; every other character is literal.
    """
    parts = [_WILDCARDS.get(token) or re.escape(token) for token in _TOKEN.findall(glob)]
    return re.compile("".join(parts) + r"\Z", re.DOTALL)


def matches(path: str, patterns: Sequence[str]) -> bool:
    """Return whether any of the glob patterns matches the whole path."""
    return any(compile_glob(pattern).match(path) for pattern in patterns)


def tracked_files(root: Path) -> list[str]:
    """Return the sorted paths git tracks under `root`, relative to it.

    Raises HandbookError when git cannot run or exits non-zero.
    """
    try:
        result = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True)
    except OSError as error:
        raise HandbookError(f"cannot run git in {root}: {error}") from error
    if result.returncode != 0:
        stderr = result.stderr.decode(errors="replace").strip()
        raise HandbookError(f"git ls-files failed in {root}: {stderr}")
    return sorted(os.fsdecode(name) for name in result.stdout.split(b"\0") if name)
