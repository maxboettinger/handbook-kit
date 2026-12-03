"""Checks of single handbook pages."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from handbook_kit.errors import HandbookError

_MATCHES = ("line", "prefix", "ordered")
_FENCE = re.compile(r"^(`{3,})[^`\n]*\n.*?^\1`*[ \t\r]*$", re.MULTILINE | re.DOTALL)
_RELATIVE_TARGET = re.compile(r"\]\((?![a-z][a-z0-9+.-]*:|/)[^)\s]*", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"<[a-z][\w.-]*(?: [\w.-]+)*>", re.IGNORECASE)
_TEMPLATE_HEADING = re.compile(r"^#+ .*<[^>\n]*>", re.MULTILINE)
_IMAGE = re.compile(r"!\[[^\]]*\]\(")


@dataclass(frozen=True, slots=True)
class PageType:
    """The shape of one kind of page."""

    name: str
    sections: tuple[str, ...] = ()
    match: str = "line"
    front_matter: bool = True
    lines: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class Forbidden:
    """A pattern that must not appear on pages."""

    pattern: str
    only_on: tuple[str, ...] = ()
    except_on: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PageRules:
    """All rules the page checks apply."""

    types: tuple[PageType, ...]
    stub: str | None = None
    forbidden: tuple[Forbidden, ...] = ()


def front_matter_sources(text: str) -> list[str] | None:
    """Return the sources of the front matter, or None when there is none."""
    lines = text.splitlines()
    if lines[:2] != ["---", "sources:"]:
        return None
    sources = []
    for line in lines[2:]:
        if not line.startswith("  - "):
            break
        sources.append(line[4:].strip())
    return sources


def check_page(
    path: str,
    page_type: str,
    title: str,
    text: str,
    rules: PageRules,
    root: Path | None = None,
) -> list[str]:
    """Return the problems of one page.

    Args:
        path: Page path relative to the pages folder.
        page_type: Name of one of the types in the rules.
        title: Expected top-level heading.
        text: Content of the page.
        rules: The rules to apply.
        root: Repository root; when given, the sources must exist under it.

    Returns:
        The problem messages, empty for a clean page.

    Raises:
        HandbookError: The page type or its match mode is unknown, or a forbidden
            pattern is not a valid regular expression.
    """
    kind = next((t for t in rules.types if t.name == page_type), None)
    if kind is None:
        raise HandbookError(f"{path}: unknown page type {page_type!r}")
    if kind.match not in _MATCHES:
        raise HandbookError(f"page type {kind.name!r}: unknown match {kind.match!r}")
    if rules.stub is not None and rules.stub in text:
        return ["stub marker left"]

    if kind.front_matter:
        problems = _front_matter_problems(title, text, root)
    else:
        h1 = next((x for x in text.splitlines() if x.startswith("# ")), None)
        problems = [] if h1 == f"# {title}" else [f"missing '# {title}'"]

    linkless = _RELATIVE_TARGET.sub("](", text)
    unfenced = _FENCE.sub("", text)
    if _PLACEHOLDER.search(linkless):
        problems.append("angle-bracket placeholder")
    problems += _section_problems(kind, unfenced)
    if _TEMPLATE_HEADING.search(unfenced):
        problems.append("a template heading is left as <...>")
    if _IMAGE.search(text):
        problems.append("image")
    if kind.lines is not None:
        low, high = kind.lines
        count = len(text.splitlines())
        if not low <= count <= high:
            problems.append(f"{count} lines; expected {low} to {high}")
    for rule in rules.forbidden:
        if (rule.only_on and path not in rule.only_on) or path in rule.except_on:
            continue
        try:
            pattern = re.compile(rule.pattern, re.IGNORECASE)
        except re.error as error:
            raise HandbookError(f"invalid forbidden pattern /{rule.pattern}/: {error}") from error
        if pattern.search(linkless):
            problems.append(f"forbidden text /{rule.pattern}/")
    return problems


def _front_matter_problems(title: str, text: str, root: Path | None) -> list[str]:
    """Return the problems of the front matter and the title after it."""
    sources = front_matter_sources(text)
    if sources is None:
        return ["missing front matter"]
    problems = [] if sources else ["missing source"]
    if root is not None:
        problems += [
            f"source does not exist: {source}"
            for source in sources
            if not source
            or Path(source).is_absolute()
            or ".." in Path(source).parts
            or not (root / source).exists()
        ]
    end = 2 + len(sources)
    if text.splitlines()[end : end + 3] != ["---", "", f"# {title}"]:
        problems.append(f"front matter is not followed by a blank line and '# {title}'")
    return problems


def _section_problems(kind: PageType, unfenced: str) -> list[str]:
    """Return the problems of the required sections, given text without fences."""
    lines = unfenced.splitlines()
    if kind.match != "ordered":
        found = str.__eq__ if kind.match == "line" else str.startswith
        return [
            f"missing section {heading}"
            for heading in kind.sections
            if not any(found(line, heading) for line in lines)
        ]
    headings = [line for line in lines if line.startswith("## ")]
    problems = []
    position = 0
    for heading in kind.sections:
        for index in range(position, len(headings)):
            if headings[index].startswith(heading):
                position = index + 1
                break
        else:
            problems.append(f"missing or misplaced section {heading}")
    return problems
