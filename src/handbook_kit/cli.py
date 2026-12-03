"""The command surface: `generate`, `check` and `drift` for a consumer's configuration."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TextIO

from handbook_kit import drift, pages
from handbook_kit.errors import HandbookError


@dataclass(frozen=True, slots=True)
class DriftSettings:
    """How a consumer's drift gate is set up; `map_path` is relative to the root."""

    map_path: str = "handbook/pages.yaml"
    marker: str = drift.DEFAULT_MARKER
    touches: Callable[[str], Collection[str]] | None = None


@dataclass(frozen=True, slots=True)
class HandbookConfig:
    """A consumer's handbook: how it is invoked, what it renders and where it lives.

    `root` is the repository root; None means the working directory at call time.
    """

    command: str
    renderers: Sequence[pages.Renderer]
    owned: tuple[str, ...]
    pages_dir: str = "handbook/pages"
    header: str = pages.DEFAULT_HEADER
    drift: DriftSettings | None = None
    root: Path | None = None


def _emit(line: str, stream: TextIO) -> None:
    # A file name that is not UTF-8 arrives with surrogates, which a strict stream rejects.
    print(line.encode("utf-8", "backslashreplace").decode("utf-8"), file=stream)


def _error(message: object) -> int:
    _emit(f"error: {message}", sys.stderr)
    return 2


def _build(config: HandbookConfig) -> dict[str, str]:
    header = pages.header_line(config.command, config.header)
    return pages.build_pages(config.renderers, header)


def _generate(config: HandbookConfig, root: Path) -> int:
    out = root / config.pages_dir
    for path in pages.write_pages(out, _build(config), config.owned):
        _emit(f"removed: {path}", sys.stderr)
    return 0


def _check(config: HandbookConfig, root: Path) -> int:
    stale = pages.stale_pages(root / config.pages_dir, _build(config), config.owned)
    for page in stale:
        _emit(f"{page.reason}: {page.path}", sys.stdout)
    if not stale:
        return 0
    _emit(f"Run `{config.command} generate` and commit the result.", sys.stderr)
    return 1


def _drift(config: HandbookConfig, root: Path, argv: Sequence[str]) -> int:
    settings = config.drift
    if settings is None:
        return _error("drift is not configured")
    parser = argparse.ArgumentParser(prog=f"{config.command} drift")
    parser.add_argument("--base", required=True, metavar="REV")
    parser.add_argument("--body-file", type=Path, metavar="PATH")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_request:
        return int(exit_request.code or 0)
    body = ""
    if args.body_file is not None:
        try:
            body = args.body_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            return _error(f"{args.body_file}: cannot read: {error}")
    result = drift.run_drift(
        root,
        config.pages_dir,
        drift.load_map(root / settings.map_path),
        args.base,
        body=body,
        marker=settings.marker,
        touches=settings.touches,
    )
    for line in drift.result_lines(result, settings.marker):
        _emit(line, sys.stdout)
    if result.drifted and not result.waived and not result.missing:
        _emit(
            f"Update the mapped page or add a line `{settings.marker}` to the pull request body.",
            sys.stderr,
        )
    return 1 if result.failed else 0


def main(config: HandbookConfig, argv: Sequence[str] | None = None) -> int:
    """Run one command and return its exit code.

    0 is success, 1 a failed check or drift gate, 2 a usage or input error.
    Results go to stdout, everything else to stderr.
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    root = Path.cwd() if config.root is None else config.root
    try:
        match arguments:
            case ["generate"]:
                return _generate(config, root)
            case ["check"]:
                return _check(config, root)
            case ["drift", *rest]:
                return _drift(config, root, rest)
    except HandbookError as error:
        return _error(error)
    _emit(
        f"usage: {config.command} generate|check|drift --base REV [--body-file PATH]",
        sys.stderr,
    )
    return 2


def run(config: HandbookConfig) -> NoReturn:
    """Run `main` on the process arguments and exit with its code."""
    raise SystemExit(main(config))
