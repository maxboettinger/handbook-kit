"""The drift gate: mapped code must not change without its handbook page."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Collection, Hashable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml

from handbook_kit import globs
from handbook_kit.errors import HandbookError

DEFAULT_MARKER = "Handbook: unaffected"


class _DuplicateKey(Exception):
    """A mapping lists one key twice."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects a repeated key instead of keeping the last entry."""

    def __init__(self, stream: str) -> None:
        super().__init__(stream)
        self._checked: set[yaml.MappingNode] = set()

    def flatten_mapping(self, node: yaml.MappingNode) -> None:
        # Runs before each mapping is built or merged. Only the first visit sees the
        # keys as written: flattening adds the merged ones to the node.
        if node not in self._checked:
            self._checked.add(node)
            seen: set[object] = set()
            for key_node, _ in node.value:
                if key_node.tag == "tag:yaml.org,2002:merge":
                    continue
                if key_node.tag == "tag:yaml.org,2002:value":
                    key = key_node.value
                else:
                    key = self.construct_object(key_node, deep=True)
                if not isinstance(key, Hashable):
                    continue  # construct_mapping rejects it
                if key in seen:
                    raise _DuplicateKey(f"{key} listed twice")
                seen.add(key)
        super().flatten_mapping(node)


def load_map(path: Path) -> dict[str, list[str]]:
    """Read a drift map: a YAML mapping of page path to a list of code globs.

    Raises HandbookError when the file cannot be read or has another shape.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise HandbookError(f"{path}: cannot read: {error}") from error
    try:
        data = yaml.load(text, Loader=_UniqueKeyLoader)
    except _DuplicateKey as error:
        raise HandbookError(f"{path}: {error}") from error
    except Exception as error:  # PyYAML leaks KeyError, IndexError, RecursionError
        raise HandbookError(f"{path}: invalid YAML: {type(error).__name__}: {error}") from error
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise HandbookError(f"{path}: expected a mapping of page to globs")
    mapping: dict[str, list[str]] = {}
    for page, patterns in data.items():
        if not isinstance(patterns, list):
            raise HandbookError(f"{path}: {page}: expected a list of globs")
        for pattern in patterns:
            if not isinstance(pattern, str):
                raise HandbookError(f"{path}: {page}: glob {pattern!r} is not a string")
        mapping[str(page)] = list(patterns)
    return mapping


def drifted_pages(
    changed: Sequence[str],
    mapping: Mapping[str, Sequence[str]],
    touches: Callable[[str], Collection[str]],
) -> dict[str, list[str]]:
    """Return each page whose mapped code changed while none of its files did.

    `touches(page)` names the files whose change counts as updating the page. The
    values are the changed files matching the page's globs, in `changed` order.
    """
    changed_set = set(changed)
    drifted: dict[str, list[str]] = {}
    for page, patterns in mapping.items():
        if not changed_set.isdisjoint(touches(page)):
            continue
        hits = [name for name in changed if globs.matches(name, patterns)]
        if hits:
            drifted[page] = hits
    return drifted


def has_marker(body: str, marker: str = DEFAULT_MARKER) -> bool:
    """Return whether a line of the pull request body is exactly the marker."""
    return re.search(r"^\s*" + re.escape(marker) + r"\s*$", body, re.MULTILINE) is not None


def changed_files(root: Path, base: str) -> list[str]:
    """Return the files changed between the merge base with `base` and HEAD.

    A rename lists both paths. Raises HandbookError for an invalid base or a git failure.
    """
    if not base or base.startswith("-"):
        raise HandbookError(f"invalid base revision: {base}")
    command = ["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"]
    failure = f"git diff against {base} failed"
    try:
        result = subprocess.run(command, cwd=root, capture_output=True)
    except OSError as error:
        raise HandbookError(f"{failure}: {error}") from error
    if result.returncode != 0:
        raise HandbookError(f"{failure}: {result.stderr.decode(errors='replace').strip()}")
    names = result.stdout.decode("utf-8", errors="surrogateescape")
    return [name for name in names.split("\0") if name]


@dataclass(frozen=True, slots=True)
class DriftResult:
    """The outcome of a drift run."""

    missing: list[str]
    drifted: dict[str, list[str]]
    waived: bool

    @property
    def failed(self) -> bool:
        """Whether the gate fails: a mapped page is missing, or drift is not waived."""
        return bool(self.missing) or (bool(self.drifted) and not self.waived)


def run_drift(
    root: Path,
    pages_dir: str,
    mapping: Mapping[str, Sequence[str]],
    base: str,
    body: str = "",
    marker: str = DEFAULT_MARKER,
    touches: Callable[[str], Collection[str]] | None = None,
) -> DriftResult:
    """Run the drift gate for the repository at `root` against `base`.

    Missing mapped pages are reported at once, without running git. By default only
    the page itself, under `pages_dir`, counts as updating it.
    """
    pages = root / pages_dir
    missing = [page for page in mapping if not (pages / page).is_file()]
    if missing:
        return DriftResult(missing, {}, False)

    def own_file(page: str) -> Collection[str]:
        return {PurePosixPath(pages_dir, page).as_posix()}

    drifted = drifted_pages(changed_files(root, base), mapping, touches or own_file)
    return DriftResult([], drifted, bool(drifted) and has_marker(body, marker))


def result_lines(result: DriftResult, marker: str = DEFAULT_MARKER) -> list[str]:
    """Return the report lines for a drift result; empty when there is nothing to say."""
    if result.missing:
        return [f"drift: mapped page does not exist: {page}" for page in result.missing]
    if result.waived:
        return [f"drift: {marker} declared; skipping {', '.join(sorted(result.drifted))}"]
    return [
        f"drift: {page} not updated; changed: {', '.join(files)}"
        for page, files in sorted(result.drifted.items())
    ]
