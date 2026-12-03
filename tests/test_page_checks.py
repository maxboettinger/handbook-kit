"""Tests for handbook_kit.page_checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from handbook_kit.errors import HandbookError
from handbook_kit.page_checks import (
    Forbidden,
    PageRules,
    PageType,
    check_page,
    front_matter_sources,
)

HOW_TO = PageType("how-to", ("## Steps", "## Check it worked", "## See also"))
RULES = PageRules((HOW_TO,))
HEAD = "---\nsources:\n  - src/run.py\n---\n\n# Run it\n"
CLEAN = HEAD + "\n## Steps\n\n## Check it worked\n\n## See also\n"


def plain(text: str, rules: PageRules | None = None, path: str = "a.md") -> list[str]:
    """Check a page of a type without front matter, titled T."""
    rules = rules or PageRules((PageType("p", front_matter=False),))
    return check_page(path, "p", "T", text, rules)


def typed(page_type: PageType, body: str) -> list[str]:
    """Check a body under the title T for one page type without front matter."""
    return plain("# T\n" + body, PageRules((page_type,)))


def forbidding(*forbidden: Forbidden) -> PageRules:
    """Rules with one plain page type and the given forbidden patterns."""
    return PageRules((PageType("p", front_matter=False),), forbidden=forbidden)


def test_sections_inside_fence_do_not_count() -> None:
    page_type = PageType("p", ("## Steps",), match="ordered", front_matter=False)
    problems = typed(page_type, "\n```sh\n## Steps\n```\n")
    assert problems == ["missing or misplaced section ## Steps"]


def test_fence_closes_only_at_a_run_as_long_as_its_opening() -> None:
    page_type = PageType("p", ("## Steps",), match="ordered", front_matter=False)
    nested = "\n````markdown\n```sh\n## Steps\n```\n````\n"
    assert typed(page_type, nested) == ["missing or misplaced section ## Steps"]
    unpaired = "\n````markdown\n```\n````\n\n## Steps\n\n```sh\n```\n"
    assert typed(page_type, unpaired) == []
    crlf = "\r\n```sh\r\n```\r\n\r\n## Steps\r\n\r\n```sh\r\n## x\r\n```\r\n"
    assert typed(page_type, crlf) == []


def test_ordered_sections_out_of_order() -> None:
    page_type = PageType("p", ("## A", "## B"), match="ordered", front_matter=False)
    assert typed(page_type, "\n## B\n\n## A\n") == ["missing or misplaced section ## B"]
    assert typed(page_type, "\n## A one\n\n## B two\n") == []


def test_forbidden_ignores_relative_link_target() -> None:
    rules = forbidding(Forbidden("secret-name"))
    assert plain("# T\n\n[x](secret-name.md)\n", rules) == []
    assert plain("# T\n\nsecret-name\n", rules) == ["forbidden text /secret-name/"]


def test_forbidden_checks_urls() -> None:
    rules = forbidding(Forbidden("secret-name"))
    problems = plain("# T\n\n[x](https://secret-name.example.test)\n", rules)
    assert problems == ["forbidden text /secret-name/"]


def test_front_matter_sources() -> None:
    assert front_matter_sources("---\nsources:\n  - src/run.py\n---\n\n# Run it\n") == [
        "src/run.py"
    ]
    assert front_matter_sources("# Run it\n") is None


def test_check_page_missing_section() -> None:
    text = HEAD + "\n## Steps\n\n## See also\n"
    problems = check_page("how-to/run.md", "how-to", "Run it", text, RULES)
    assert problems == ["missing section ## Check it worked"]


def test_check_page_clean() -> None:
    assert check_page("how-to/run.md", "how-to", "Run it", CLEAN, RULES) == []


def test_stub_marker_only_problem() -> None:
    rules = PageRules((HOW_TO,), stub="Written later.")
    text = "# Run it\n\nWritten later. <name>\n"
    problems = check_page("a.md", "how-to", "Run it", text, rules)
    assert problems == ["stub marker left"]


def test_missing_front_matter() -> None:
    text = "# Run it\n\n## Steps\n\n## Check it worked\n\n## See also\n"
    assert check_page("a.md", "how-to", "Run it", text, RULES) == ["missing front matter"]


def test_missing_source() -> None:
    rules = PageRules((PageType("p"),))
    problems = check_page("a.md", "p", "T", "---\nsources:\n---\n\n# T\n", rules)
    assert problems[0] == "missing source"


def test_source_does_not_exist(tmp_path: Path) -> None:
    text = CLEAN.replace("src/run.py", "src/nope.py")
    problems = check_page("a.md", "how-to", "Run it", text, RULES, root=tmp_path)
    assert problems == ["source does not exist: src/nope.py"]


def test_absolute_source_does_not_exist(tmp_path: Path) -> None:
    source = tmp_path / "run.py"
    source.write_text("")
    text = CLEAN.replace("src/run.py", str(source))
    problems = check_page("a.md", "how-to", "Run it", text, RULES, root=tmp_path)
    assert problems == [f"source does not exist: {source}"]


def test_source_outside_root_does_not_exist(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "run.py").write_text("")
    text = CLEAN.replace("src/run.py", "../run.py")
    problems = check_page("a.md", "how-to", "Run it", text, RULES, root=root)
    assert problems == ["source does not exist: ../run.py"]


def test_title_mismatch() -> None:
    text = CLEAN.replace("# Run it", "# Other")
    assert check_page("a.md", "how-to", "Run it", text, RULES) == [
        "front matter is not followed by a blank line and '# Run it'"
    ]


def test_type_without_front_matter() -> None:
    rules = PageRules((PageType("index", front_matter=False),))
    assert check_page("index.md", "index", "Home", "# Home\n", rules) == []
    assert check_page("index.md", "index", "Start", "# Home\n", rules) == ["missing '# Start'"]


def test_placeholder() -> None:
    assert plain("# T\n\nuse <name>\n") == ["angle-bracket placeholder"]
    assert plain("# T\n\n<!-- c -->\n") == []
    assert plain("# T\n\n[a](<b>.md)\n") == []


def test_prefix_match() -> None:
    page_type = PageType("p", ("## 1.",), match="prefix", front_matter=False)
    assert typed(page_type, "\n## 1. Install\n") == []
    assert typed(page_type, "\n## 2. Run\n") == ["missing section ## 1."]


def test_template_heading() -> None:
    assert plain("# T\n\n## <Title>\n") == [
        "angle-bracket placeholder",
        "a template heading is left as <...>",
    ]


def test_image() -> None:
    assert plain("# T\n\n![a](b.png)\n") == ["image"]


def test_line_range() -> None:
    page_type = PageType("p", front_matter=False, lines=(3, 5))
    assert typed(page_type, "x\n") == ["2 lines; expected 3 to 5"]
    assert typed(page_type, "x\ny\n") == []


def test_forbidden_only_on_and_except_on() -> None:
    rules = forbidding(
        Forbidden("alpha", only_on=("a.md",)),
        Forbidden("beta", except_on=("a.md",)),
    )
    text = "# T\n\nALPHA beta\n"
    assert plain(text, rules, "a.md") == ["forbidden text /alpha/"]
    assert plain(text, rules, "b.md") == ["forbidden text /beta/"]


def test_invalid_forbidden_pattern_raises() -> None:
    with pytest.raises(HandbookError, match="broken\\("):
        plain("# T\n", forbidding(Forbidden("broken(")))


def test_unknown_type_raises() -> None:
    with pytest.raises(HandbookError, match="nope"):
        check_page("a.md", "nope", "T", "# T\n", RULES)


def test_unknown_match_raises() -> None:
    with pytest.raises(HandbookError, match="fuzzy"):
        typed(PageType("p", match="fuzzy", front_matter=False), "")
