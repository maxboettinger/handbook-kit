"""Tests for the output samples."""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

import pytest

from handbook_kit.errors import HandbookError
from handbook_kit.samples import (
    SAMPLE_NOW,
    Artefact,
    SampleContext,
    Section,
    State,
    assert_samples,
    check_samples,
    contains,
    json_has,
    render_samples,
    samples_renderer,
)


def make_queue(idle: str = "backlog: 0\n", intro: str = "", off: str = "") -> Artefact:
    return Artefact(
        "queue-status",
        "Queue status",
        "text",
        (
            Section(
                "backlog",
                "Backlog line",
                contains("backlog:"),
                (
                    State("idle", "Idle queue", "nothing waits", lambda c: idle),
                    State(
                        "off",
                        "Switched off",
                        "the queue is switched off",
                        lambda c: off,
                        absent=True,
                    ),
                ),
            ),
        ),
        intro=intro,
    )


QUEUE = make_queue()

EXPECTED = (
    "# Queue status\n\n## Backlog line\n\n### Idle queue\n\n"
    "Condition: nothing waits\n\n```text\nbacklog: 0\n```\n\n"
    "### Switched off\n\nCondition: the queue is switched off\n\n"
    "Absent in this state.\n\n```text\n\n```\n"
)


def one_state(build, fmt: str = "text", present=None, absent: bool = False) -> Artefact:
    return Artefact(
        "a",
        "A",
        fmt,
        (
            Section(
                "s",
                "S",
                present or (lambda t: True),
                (State("n", "N", "w", build, absent=absent),),
            ),
        ),
    )


def test_render_samples_page() -> None:
    assert render_samples([QUEUE], "reference/samples") == {
        "reference/samples/queue-status.md": EXPECTED
    }


def test_intro_line() -> None:
    page = render_samples([make_queue(intro="Shown on the shelf screen.")], "o")[
        "o/queue-status.md"
    ]
    assert page.startswith("# Queue status\n\nShown on the shelf screen.\n\n## ")


def test_check_samples_clean() -> None:
    assert check_samples([QUEUE]) == []


def test_absence_state_must_lack_section() -> None:
    assert check_samples([make_queue(off="backlog: 0\n")]) == [
        "queue-status/backlog/off: section backlog present in an absence state"
    ]


def test_present_state_must_show_section() -> None:
    assert check_samples([make_queue(idle="idle\n")]) == [
        "queue-status/backlog/idle: section backlog missing from the output"
    ]


def test_builder_raises() -> None:
    def boom(c: SampleContext) -> str:
        raise ValueError("boom")

    art = Artefact(
        "queue-status",
        "Queue status",
        "text",
        (
            Section(
                "backlog",
                "Backlog line",
                contains("backlog:"),
                (State("idle", "Idle queue", "nothing waits", boom),),
            ),
        ),
    )
    assert check_samples([art]) == ["queue-status/backlog/idle: builder raised ValueError: boom"]


def test_declaration_problems() -> None:
    def ok(c: SampleContext) -> str:
        return "x"

    def sec(key: str = "s", states: tuple[State, ...] | None = None) -> Section:
        if states is None:
            states = (State("n", "N", "w", ok),)
        return Section(key, "S", lambda t: True, states)

    cases = {
        "duplicate artefact key a": [
            Artefact("a", "A", "text", (sec(),)),
            Artefact("a", "A", "text", (sec(),)),
        ],
        "Bad: key must match ^[a-z0-9][a-z0-9-]*$": [Artefact("Bad", "A", "text", (sec(),))],
        "a: unknown format yaml": [Artefact("a", "A", "yaml", (sec(),))],
        "a: no sections": [Artefact("a", "A", "text", ())],
        "a/s: no states": [Artefact("a", "A", "text", (sec(states=()),))],
        "a: duplicate section key s": [Artefact("a", "A", "text", (sec(), sec()))],
        "a/s: duplicate state name n": [
            Artefact(
                "a",
                "A",
                "text",
                (sec(states=(State("n", "N", "w", ok), State("n", "N", "w", ok))),),
            )
        ],
        "a/s: every state is an absence state": [
            Artefact(
                "a",
                "A",
                "text",
                (sec(states=(State("n", "N", "w", ok, absent=True),)),),
            )
        ],
    }
    for message, artefacts in cases.items():
        assert message in check_samples(artefacts), message
        with pytest.raises(HandbookError) as exc:
            render_samples(artefacts, "o")
        assert message in str(exc.value)


def test_samples_renderer() -> None:
    renderer = samples_renderer([QUEUE])
    assert renderer.name == "samples"
    assert renderer.render() == render_samples([QUEUE], "reference/samples")


def test_assert_samples_raises() -> None:
    assert_samples([QUEUE])
    with pytest.raises(AssertionError, match="section backlog missing"):
        assert_samples([make_queue(idle="idle\n")])


def test_json_has() -> None:
    assert json_has("totals", "count")('{"totals": {"count": 2}}') is True
    assert json_has("warnings")('{"totals": {}}') is False
    assert json_has("a")("not json") is False


def test_today(tmp_path: Path) -> None:
    assert SampleContext(SAMPLE_NOW, tmp_path).today == date(2026, 1, 15)


def test_nondeterministic_builder_flagged() -> None:
    art = one_state(lambda c: str(uuid.uuid4()))
    assert check_samples([art]) == ["a/s/n: output differs between two runs"]


def test_scratch_is_fresh_and_removed() -> None:
    seen: list[Path] = []

    def build(c: SampleContext) -> str:
        assert not (c.scratch / "db").exists()
        (c.scratch / "db").write_text("x")
        seen.append(c.scratch)
        return "x"

    render_samples([one_state(build)], "o")
    assert seen
    assert not seen[0].exists()


def test_next_id_restarts_per_build() -> None:
    art = one_state(lambda c: c.next_id() + c.next_id())
    assert check_samples([art]) == []
    assert "id-0001id-0002" in render_samples([art], "o")["o/a.md"]


def test_bytes_output_decoded() -> None:
    page = render_samples([one_state(lambda c: "é".encode())], "o")["o/a.md"]
    assert "é" in page
    with pytest.raises(HandbookError, match="a/s/n: output is not UTF-8"):
        render_samples([one_state(lambda c: b"\xff")], "o")


def test_fence_survives_markdown_output() -> None:
    art = one_state(lambda c: "```text\nx\n```\n", fmt="markdown")
    page = render_samples([art], "o")["o/a.md"]
    assert "````markdown\n```text\nx\n```\n````" in page


def test_builder_raising_handbook_error_is_labelled() -> None:
    def boom(c: SampleContext) -> str:
        raise HandbookError("bad map")

    assert check_samples([one_state(boom)]) == ["a/s/n: builder raised HandbookError: bad map"]


def test_key_with_trailing_newline_rejected() -> None:
    art = Artefact("a\n", "A", "text", one_state(lambda c: "x").sections)
    assert check_samples([art]) == ["a\n: key must match ^[a-z0-9][a-z0-9-]*$"]
