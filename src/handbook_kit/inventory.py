"""Inventory checks: the page inventory against the drift map, navigation and sources."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from handbook_kit.errors import HandbookError
from handbook_kit.globs import matches


@dataclass(frozen=True, slots=True)
class InventoryRow:
    """One page of the inventory."""

    path: str
    type: str
    title: str
    globs: tuple[str, ...]


def parse_inventory(text: str) -> dict[str, InventoryRow]:
    """Parse the inventory table rows of ``text``, keyed by page path."""
    rows: dict[str, InventoryRow] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split(" | ")]
        if len(cells) != 5:
            continue
        path = cells[0].replace("`", "")
        if not path.endswith(".md"):
            continue
        if path in rows:
            raise HandbookError(f"inventory: {path} listed twice")
        globs = () if cells[4] in ("", "none") else tuple(re.findall(r"`([^`]+)`", cells[4]))
        rows[path] = InventoryRow(path, cells[1], cells[2], globs)
    return rows


def load_inventory(path: Path) -> dict[str, InventoryRow]:
    """Read and parse the inventory file at ``path``."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise HandbookError(f"{path}: cannot read: {e}") from e
    return parse_inventory(text)


def map_problems(
    rows: Mapping[str, InventoryRow],
    mapping: Mapping[str, Sequence[str]],
    generated: Collection[str] = (),
    unmapped_types: Collection[str] = ("index",),
) -> list[str]:
    """Compare the inventory with the drift map."""
    problems: list[str] = []
    for path, row in rows.items():
        if row.type in unmapped_types:
            if path in mapping:
                problems.append(f"{path}: {row.type} pages take no drift map entry")
        elif path not in mapping:
            problems.append(f"{path}: no drift map entry")
        elif list(mapping[path]) != list(row.globs):
            problems.append(f"{path}: drift map globs differ from the inventory")
    for page in mapping:
        if page not in rows and page not in generated:
            problems.append(f"{page}: in the drift map but not in the inventory")
    return problems


def glob_problems(mapping: Mapping[str, Sequence[str]], tracked: Collection[str]) -> list[str]:
    """Return every map glob that matches no tracked file."""
    problems: list[str] = []
    for page, globs in mapping.items():
        for glob in globs:
            if not any(matches(t, [glob]) for t in tracked):
                problems.append(f"{page}: {glob} matches no tracked file")
    return problems


def navigation_problems(
    pages_dir: Path,
    rows: Mapping[str, InventoryRow],
    generated: Collection[str] = (),
    nav_file: str = "SUMMARY.md",
) -> list[str]:
    """Check that every inventory page exists, is linked, and no page is unlisted."""
    problems: list[str] = []
    for path in rows:
        if not (pages_dir / path).is_file():
            problems.append(f"{path}: page file missing")
            continue
        folder, sep, rest = path.partition("/")
        nav = f"{folder}/{nav_file}" if sep else nav_file
        link = rest if sep else path
        nav_path = pages_dir / nav
        if not nav_path.is_file():
            problems.append(f"{path}: {nav} missing")
            continue
        try:
            text = nav_path.read_text(encoding="utf-8").replace("\n", " ")
        except (OSError, UnicodeDecodeError) as e:
            raise HandbookError(f"{nav_path}: cannot read: {e}") from e
        if f"]({link})" not in text:
            problems.append(f"{path}: not linked from {nav}")
    for file in sorted(p.relative_to(pages_dir).as_posix() for p in pages_dir.rglob("*.md")):
        if file.rpartition("/")[2] == nav_file:
            continue
        if file not in rows and file not in generated:
            problems.append(f"{file}: page not in the inventory")
    return problems


def coverage_problems(
    root: Path,
    page: str,
    sources: Sequence[str],
    mapping: Mapping[str, Sequence[str]],
    tracked: Collection[str],
) -> list[str]:
    """Check that the map entry of ``page`` covers every file under its sources."""
    problems: list[str] = []
    patterns = mapping.get(page, [])
    for source in sources:
        target = root / source
        if not target.exists():
            problems.append(f"{source}: source does not exist")
            continue
        if target.is_dir():
            prefix = source.rstrip("/") + "/"
            files = [t for t in tracked if t.startswith(prefix) and (root / t).is_file()]
            covered = [t for t in files if (root / t).stat().st_size > 0]
        else:
            covered = [source]
        if not covered:
            problems.append(f"{source}: no tracked file under the source")
        elif any(not matches(t, patterns) for t in covered):
            problems.append(f"{source}: not covered by the drift map entry of {page}")
    return problems
