"""Output samples: pages that show the real output of declared states."""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from handbook_kit.errors import HandbookError
from handbook_kit.markdown import fence
from handbook_kit.pages import Renderer

SAMPLE_NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)

FORMATS = ("json", "markdown", "text")
_KEY = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class SampleContext:
    """What a state builder gets: a fixed clock, a scratch folder, an id counter."""

    def __init__(self, now: datetime, scratch: Path) -> None:
        """Create a context for one build."""
        self.now = now
        self.scratch = scratch
        self._ids = 0

    @property
    def today(self) -> date:
        """The date of ``now``."""
        return self.now.date()

    def next_id(self) -> str:
        """Return ``id-0001``, ``id-0002``, ... for this context."""
        self._ids += 1
        return f"id-{self._ids:04d}"


@dataclass(frozen=True, slots=True)
class State:
    """One state of a section: how to build its output."""

    name: str
    title: str
    when: str
    build: Callable[[SampleContext], str | bytes]
    absent: bool = False


@dataclass(frozen=True, slots=True)
class Section:
    """A part of an artefact and the states that show or hide it."""

    key: str
    title: str
    present: Callable[[str], bool]
    states: tuple[State, ...]


@dataclass(frozen=True, slots=True)
class Artefact:
    """An output the program produces, shown as one sample page."""

    key: str
    title: str
    format: str
    sections: tuple[Section, ...]
    intro: str = ""


def contains(fragment: str) -> Callable[[str], bool]:
    """Return a predicate: the text holds ``fragment``."""

    def present(text: str) -> bool:
        return fragment in text

    return present


def json_has(*path: str) -> Callable[[str], bool]:
    """Return a predicate: the text is JSON holding the nested key ``path``."""

    def present(text: str) -> bool:
        try:
            node = json.loads(text)
        except ValueError:
            return False
        for key in path:
            if not isinstance(node, dict) or key not in node:
                return False
            node = node[key]
        return True

    return present


def _declaration_problems(artefacts: Sequence[Artefact]) -> list[str]:
    """Return what is wrong with the declarations themselves."""
    problems: list[str] = []
    seen: set[str] = set()
    for art in artefacts:
        k = art.key
        if k in seen:
            problems.append(f"duplicate artefact key {k}")
        seen.add(k)
        if not _KEY.fullmatch(k):
            problems.append(f"{k}: key must match ^[a-z0-9][a-z0-9-]*$")
        if art.format not in FORMATS:
            problems.append(f"{k}: unknown format {art.format}")
        if not art.sections:
            problems.append(f"{k}: no sections")
        section_keys: set[str] = set()
        for sec in art.sections:
            if sec.key in section_keys:
                problems.append(f"{k}: duplicate section key {sec.key}")
            section_keys.add(sec.key)
            if not sec.states:
                problems.append(f"{k}/{sec.key}: no states")
                continue
            names: set[str] = set()
            for st in sec.states:
                if st.name in names:
                    problems.append(f"{k}/{sec.key}: duplicate state name {st.name}")
                names.add(st.name)
            if all(st.absent for st in sec.states):
                problems.append(f"{k}/{sec.key}: every state is an absence state")
    return problems


class _NotUtf8Error(HandbookError):
    """The kit's own decode error, told apart from what a builder raises."""


def _build(label: str, state: State, now: datetime) -> str:
    """Run a builder with a fresh context and scratch folder."""
    with tempfile.TemporaryDirectory() as scratch:
        out = state.build(SampleContext(now, Path(scratch)))
    if isinstance(out, bytes):
        try:
            return out.decode("utf-8")
        except UnicodeDecodeError:
            raise _NotUtf8Error(f"{label}: output is not UTF-8") from None
    return out


def render_samples(
    artefacts: Sequence[Artefact], out_dir: str, now: datetime = SAMPLE_NOW
) -> dict[str, str]:
    """Return the sample pages, keyed by page path under ``out_dir``."""
    problems = _declaration_problems(artefacts)
    if problems:
        raise HandbookError("; ".join(problems))
    pages: dict[str, str] = {}
    for art in artefacts:
        lines = ["# " + art.title]
        if art.intro:
            lines += ["", art.intro]
        for sec in art.sections:
            lines += ["", "## " + sec.title]
            for st in sec.states:
                output = _build(f"{art.key}/{sec.key}/{st.name}", st, now)
                lines += ["", "### " + st.title, "", "Condition: " + st.when]
                if st.absent:
                    lines += ["", "Absent in this state."]
                lines += ["", fence(output, art.format)]
        pages[f"{out_dir}/{art.key}.md"] = "\n".join(lines) + "\n"
    return pages


def samples_renderer(
    artefacts: Sequence[Artefact],
    out_dir: str = "reference/samples",
    now: datetime = SAMPLE_NOW,
) -> Renderer:
    """Return a renderer for the sample pages."""
    return Renderer("samples", lambda: render_samples(artefacts, out_dir, now))


def check_samples(artefacts: Sequence[Artefact], now: datetime = SAMPLE_NOW) -> list[str]:
    """Return the problems of the declarations and of what the builders produce."""
    problems = _declaration_problems(artefacts)
    if problems:
        return problems
    for art in artefacts:
        for sec in art.sections:
            for st in sec.states:
                label = f"{art.key}/{sec.key}/{st.name}"
                try:
                    first = _build(label, st, now)
                    second = _build(label, st, now)
                except _NotUtf8Error as e:
                    problems.append(str(e))
                    continue
                except Exception as e:
                    problems.append(f"{label}: builder raised {type(e).__name__}: {e}")
                    continue
                if first != second:
                    problems.append(f"{label}: output differs between two runs")
                    continue
                shown = sec.present(first)
                if st.absent and shown:
                    problems.append(f"{label}: section {sec.key} present in an absence state")
                elif not st.absent and not shown:
                    problems.append(f"{label}: section {sec.key} missing from the output")
    return problems


def assert_samples(artefacts: Sequence[Artefact], now: datetime = SAMPLE_NOW) -> None:
    """Raise ``AssertionError`` when ``check_samples`` finds problems."""
    problems = check_samples(artefacts, now)
    if problems:
        raise AssertionError("\n".join(problems))
