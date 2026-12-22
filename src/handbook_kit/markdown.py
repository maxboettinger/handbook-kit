"""Small helpers that build markdown text."""

from __future__ import annotations

import re
from collections.abc import Sequence


def _longest_run(text: str) -> int:
    """Return the length of the longest backtick run in ``text``."""
    return max((len(m) for m in re.findall(r"`+", text)), default=0)


def escape_cell(text: object) -> str:
    """Escape pipes and angle brackets in a table cell and flatten newlines."""
    escaped = str(text).replace("<", "&lt;").replace(">", "&gt;")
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
