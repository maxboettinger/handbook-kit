"""Small helpers that build markdown text."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Sequence


def _longest_run(text: str) -> int:
    """Return the length of the longest backtick run in ``text``."""
    return max((len(m) for m in re.findall(r"`+", text)), default=0)


_ANGLE_ENTITIES = str.maketrans({"<": "&lt;", ">": "&gt;"})


def _escape_angles_outside_code(text: str) -> str:
    """Escape literal angles, leaving spans delimited by equal backtick runs alone."""
    runs = list(re.finditer(r"`+", text))
    runs_by_width: dict[int, list[int]] = {}
    for run in runs:
        runs_by_width.setdefault(len(run[0]), []).append(run.start())

    segments: list[str] = []
    cursor = 0
    for run in runs:
        start = run.start()
        if start < cursor:
            continue
        # A backslash can escape the first backtick of an opener, but is
        # literal inside a code span.
        slash = start
        while slash > cursor and text[slash - 1] == "\\":
            slash -= 1
        opener = start + (start - slash) % 2
        width = run.end() - opener
        ends = runs_by_width.get(width, [])
        close = bisect_right(ends, start)
        if close == len(ends):
            continue
        segments.append(text[cursor:opener].translate(_ANGLE_ENTITIES))
        cursor = ends[close] + width
        segments.append(text[opener:cursor])

    segments.append(text[cursor:].translate(_ANGLE_ENTITIES))
    return "".join(segments)


def escape_cell(text: object) -> str:
    """Escape table pipes and plain-text angle brackets, and flatten newlines."""
    escaped = _escape_angles_outside_code(str(text))
    return escaped.replace("|", "\\|").replace("\n", " ")


def table(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    """Return the lines of a markdown table."""
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(" --- " for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(escape_cell(c) for c in row) + " |" for row in rows)
    return lines


def heading(level: int, text: str) -> str:
    """Return a heading line of the given level (1 to 6)."""
    if not 1 <= level <= 6:
        raise ValueError(f"heading level must be 1..6, got {level}")
    return "#" * level + " " + text


def code(text: str) -> str:
    """Return ``text`` as an inline code span."""
    if not text:
        return ""
    inner = _longest_run(text)
    ticks = "`" * (1 if inner == 0 else inner + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{ticks}{pad}{text}{pad}{ticks}"


def fence(text: str, lang: str = "") -> str:
    """Return ``text`` in a fenced code block, without a trailing newline."""
    ticks = "`" * max(3, _longest_run(text) + 1)
    end = "" if text.endswith("\n") else "\n"
    return f"{ticks}{lang}\n{text}{end}{ticks}"


def snippet(path: str) -> str:
    """Return the include directive for ``path``."""
    return f'--8<-- "{path}"'


def page(lines: Sequence[str], include: str | None = None) -> str:
    """Return the page body that follows the generated-page header."""
    parts = ["", *lines]
    if include:
        parts += ["", snippet(include)]
    return "\n".join(parts) + "\n"
