"""Tests for the inventory checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from handbook_kit.errors import HandbookError
from handbook_kit.inventory import (
    InventoryRow,
    coverage_problems,
    glob_problems,
    load_inventory,
    map_problems,
    navigation_problems,
    parse_inventory,
)

TEXT = (
    "| Path | Type | Title | Sources | Globs |\n"
    "|---|---|---|---|---|\n"
    "| how-to/run.md | how-to | Run it | src/run.py | `src/run.py`, `src/cli/**` |\n"
    "| index.md | index | Home | none | none |\n"
)

ROWS = {
    "how-to/run.md": InventoryRow(
        "how-to/run.md", "how-to", "Run it", ("src/run.py", "src/cli/**")
    ),
    "index.md": InventoryRow("index.md", "index", "Home", ()),
}


def test_parse_inventory() -> None:
    assert parse_inventory(TEXT) == ROWS


def test_parse_inventory_duplicate() -> None:
    with pytest.raises(HandbookError, match="listed twice"):
        parse_inventory(TEXT + "| index.md | index | Again | none | none |\n")


def test_load_inventory_missing(tmp_path: Path) -> None:
    with pytest.raises(HandbookError, match="cannot read"):
        load_inventory(tmp_path / "nope.md")


def test_load_inventory_not_utf8(tmp_path: Path) -> None:
    f = tmp_path / "inv.md"
    f.write_bytes(b"\xff\xfe")
    with pytest.raises(HandbookError, match="cannot read"):
        load_inventory(f)


def test_load_inventory(tmp_path: Path) -> None:
    f = tmp_path / "inv.md"
    f.write_text(TEXT, encoding="utf-8")
    assert load_inventory(f) == ROWS


def test_backticked_path_cell() -> None:
    rows = parse_inventory("| `how-to/run.md` | how-to | Run | none | none |\n")
    assert list(rows) == ["how-to/run.md"]


def test_pipe_in_title_row_skipped() -> None:
    assert parse_inventory("| a.md | how-to | A | B | none | none |\n") == {}
    assert parse_inventory("| a.md | how-to | A | B | none |\n") != {}


def test_map_problems() -> None:
    mapping = {
        "how-to/run.md": ["src/run.py", "src/cli/**"],
        "reference/x.md": ["src/x.py"],
    }
    assert map_problems(ROWS, mapping) == [
        "reference/x.md: in the drift map but not in the inventory"
    ]


def test_map_problems_each_message() -> None:
    assert map_problems(
        ROWS, {"index.md": ["a"], "how-to/run.md": ["src/run.py", "src/cli/**"]}
    ) == ["index.md: index pages take no drift map entry"]
    assert map_problems(ROWS, {}) == ["how-to/run.md: no drift map entry"]
    assert map_problems(ROWS, {"how-to/run.md": ["src/cli/**", "src/run.py"]}) == [
        "how-to/run.md: drift map globs differ from the inventory"
    ]
    mapping = {"how-to/run.md": ["src/run.py", "src/cli/**"], "reference/g.md": ["x"]}
    assert map_problems(ROWS, mapping, generated=["reference/g.md"]) == []


def test_glob_problems() -> None:
    assert glob_problems({"a.md": ["src/**", "nope/*.py"]}, ["src/x.py"]) == [
        "a.md: nope/*.py matches no tracked file"
    ]


def write(root: Path, rel: str, text: str = "x\n") -> None:
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


NAV_ROWS = {
    "index.md": InventoryRow("index.md", "index", "Home", ()),
    "how-to/run.md": InventoryRow("how-to/run.md", "how-to", "Run", ()),
}


def nav_tree(root: Path, how_to_nav: str = "[Run it](run.md)\n") -> None:
    write(root, "index.md")
    write(root, "how-to/run.md")
    write(root, "how-to/SUMMARY.md", how_to_nav)
    write(root, "SUMMARY.md", "[Home](index.md)\n")


def test_navigation_problems(tmp_path: Path) -> None:
    nav_tree(tmp_path)
    assert navigation_problems(tmp_path, NAV_ROWS) == []
    write(tmp_path, "how-to/stray.md")
    assert navigation_problems(tmp_path, NAV_ROWS) == ["how-to/stray.md: page not in the inventory"]
    assert navigation_problems(tmp_path, NAV_ROWS, generated=["how-to/stray.md"]) == []


def test_navigation_missing_link(tmp_path: Path) -> None:
    nav_tree(tmp_path, how_to_nav="nothing\n")
    assert navigation_problems(tmp_path, NAV_ROWS) == [
        "how-to/run.md: not linked from how-to/SUMMARY.md"
    ]


def test_navigation_missing_files(tmp_path: Path) -> None:
    write(tmp_path, "index.md")
    assert navigation_problems(tmp_path, NAV_ROWS) == [
        "index.md: SUMMARY.md missing",
        "how-to/run.md: page file missing",
    ]


def test_nav_link_split_over_lines(tmp_path: Path) -> None:
    nav_tree(tmp_path, how_to_nav="[Run\nit](run.md)\n")
    assert navigation_problems(tmp_path, NAV_ROWS) == []


def cover_tree(root: Path) -> list[str]:
    write(root, "src/acme/a.py")
    write(root, "src/acme/b.py")
    return ["src/acme/a.py", "src/acme/b.py"]


def test_coverage_problems(tmp_path: Path) -> None:
    tracked = cover_tree(tmp_path)
    page = "how-to/run.md"
    assert coverage_problems(tmp_path, page, ["src/acme"], {page: ["src/acme/a.py"]}, tracked) == [
        "src/acme: not covered by the drift map entry of how-to/run.md"
    ]
    assert coverage_problems(tmp_path, page, ["src/acme"], {page: ["src/acme/**"]}, tracked) == []
    assert coverage_problems(tmp_path, page, ["src/none.py"], {}, tracked) == [
        "src/none.py: source does not exist"
    ]
    assert coverage_problems(tmp_path, page, ["src"], {}, ["x.py"]) == [
        "src: no tracked file under the source"
    ]


def test_coverage_ignores_empty_files(tmp_path: Path) -> None:
    tracked = cover_tree(tmp_path)
    write(tmp_path, "src/acme/__init__.py", "")
    tracked.append("src/acme/__init__.py")
    page = "how-to/run.md"
    mapping = {page: ["src/acme/a.py", "src/acme/b.py"]}
    assert coverage_problems(tmp_path, page, ["src/acme"], mapping, tracked) == []


def test_nested_page_linked_from_first_level_nav(tmp_path: Path) -> None:
    write(tmp_path, "reference/outputs/a.md")
    write(tmp_path, "reference/SUMMARY.md", "[A](outputs/a.md)\n")
    rows = {"reference/outputs/a.md": InventoryRow("reference/outputs/a.md", "reference", "A", ())}
    assert navigation_problems(tmp_path, rows) == []
    write(tmp_path, "reference/SUMMARY.md", "[A](a.md)\n")
    assert navigation_problems(tmp_path, rows) == [
        "reference/outputs/a.md: not linked from reference/SUMMARY.md"
    ]


def test_file_source_covers_itself_untracked(tmp_path: Path) -> None:
    write(tmp_path, "src/run.py")
    page = "how-to/run.md"
    assert coverage_problems(tmp_path, page, ["src/run.py"], {page: ["src/other.py"]}, []) == [
        "src/run.py: not covered by the drift map entry of how-to/run.md"
    ]
    assert coverage_problems(tmp_path, page, ["src/run.py"], {page: ["src/run.py"]}, []) == []


def test_nav_file_not_utf8(tmp_path: Path) -> None:
    nav_tree(tmp_path)
    (tmp_path / "how-to/SUMMARY.md").write_bytes(b"\xff\xfe")
    with pytest.raises(HandbookError, match=r"SUMMARY\.md: cannot read"):
        navigation_problems(tmp_path, NAV_ROWS)


def test_coverage_skips_deleted_and_dangling_files(tmp_path: Path) -> None:
    tracked = cover_tree(tmp_path)
    (tmp_path / "src/acme/link.py").symlink_to("nowhere.py")
    tracked += ["src/acme/gone.py", "src/acme/link.py"]
    page = "how-to/run.md"
    mapping = {page: ["src/acme/a.py", "src/acme/b.py"]}
    assert coverage_problems(tmp_path, page, ["src/acme"], mapping, tracked) == []
