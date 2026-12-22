"""Tests for the markdown helpers."""

from __future__ import annotations

import pytest

from handbook_kit import markdown


def test_escape_cell() -> None:
    assert markdown.escape_cell("a|b\nc") == "a\\|b c"
    assert markdown.escape_cell(3) == "3"


def test_escape_cell_keeps_backslash_and_cr() -> None:
    assert markdown.escape_cell("a\\b\rc") == "a\\b\rc"


def test_escape_cell_preserves_literal_angle_brackets() -> None:
    assert markdown.escape_cell("<FILE>|<DIR>\n&lt;OLD&gt;") == (
        "&lt;FILE&gt;\\|&lt;DIR&gt; &lt;OLD&gt;"
    )


def test_table() -> None:
    assert markdown.table(["A", "B"], [["x|y", "1\n2"]]) == [
        "| A | B |",
        "| --- | --- |",
        "| x\\|y | 1 2 |",
    ]
    assert markdown.table(["A"], []) == ["| A |", "| --- |"]


def test_table_renders_a_cli_placeholder_as_text() -> None:
    assert markdown.table(["Usage"], [["--input <FILE>"]]) == [
        "| Usage |",
        "| --- |",
        "| --input &lt;FILE&gt; |",
    ]


def test_table_preserves_a_code_span_with_angle_brackets() -> None:
    usage = markdown.code("--input <FILE>")
    assert markdown.table(["Usage"], [[usage]])[-1] == "| `--input <FILE>` |"


def test_escape_cell_handles_mixed_text_and_code_spans() -> None:
    text = "Use ``a`<B>`` or `<C>` with <DIR>|<FILE>."
    assert markdown.escape_cell(text) == "Use ``a`<B>`` or `<C>` with &lt;DIR&gt;\\|&lt;FILE&gt;."


def test_escape_cell_escapes_text_after_unmatched_or_escaped_backticks() -> None:
    assert markdown.escape_cell(r"\`<DIR>` and ``<FILE>") == r"\`&lt;DIR&gt;` and ``&lt;FILE&gt;"


def test_heading() -> None:
    assert markdown.heading(2, "Shop") == "## Shop"
    for level in (0, 7):
        with pytest.raises(ValueError):
            markdown.heading(level, "x")


def test_code() -> None:
    assert markdown.code("a") == "`a`"
    assert markdown.code("a`b") == "``a`b``"
    assert markdown.code("`a") == "`` `a ``"
    assert markdown.code("") == ""


def test_fence() -> None:
    assert markdown.fence('{"a": 1}', "json") == '```json\n{"a": 1}\n```'
    assert markdown.fence("x\n", "") == "```\nx\n```"


def test_fence_longer_than_inner_run() -> None:
    out = markdown.fence("````x", "markdown")
    assert out.startswith("`````markdown\n")
    assert out.endswith("\n`````")


def test_snippet() -> None:
    assert markdown.snippet("data/x.md") == '--8<-- "data/x.md"'


def test_page() -> None:
    assert (
        markdown.page(["# Title", "", "| A |", "| --- |"], "data/x.md")
        == '\n# Title\n\n| A |\n| --- |\n\n--8<-- "data/x.md"\n'
    )
    assert markdown.page(["# T"]) == "\n# T\n"
