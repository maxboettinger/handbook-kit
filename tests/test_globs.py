"""Tests for handbook_kit.globs."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from handbook_kit.errors import HandbookError
from handbook_kit.globs import compile_glob, matches, tracked_files


@pytest.fixture(autouse=True)
def _no_git_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def _repo(root: Path, *names: str) -> Path:
    _git(root, "init")
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-m", "init")
    return root


def test_glob_escapes_metacharacters() -> None:
    pattern = compile_glob("a+b.(x).md")
    assert pattern.match("a+b.(x).md")
    assert pattern.match("aab.(x)Xmd") is None


def test_tracked_files_non_ascii(tmp_path: Path) -> None:
    assert tracked_files(_repo(tmp_path, "dé.md")) == ["dé.md"]


def test_double_star_positions() -> None:
    assert compile_glob("**/x.md").match("x.md")
    assert compile_glob("**/x.md").match("a/b/x.md")
    assert compile_glob("src/**").match("src/a/b")
    assert compile_glob("a/**/b").match("a/b")
    assert compile_glob("a/**/b").match("a/x/y/b")


def test_compile_glob_star_stays_in_segment() -> None:
    assert compile_glob("src/**/*.py").match("src/a/b.py")
    assert compile_glob("src/*.py").match("src/a/b.py") is None


def test_question_mark() -> None:
    assert compile_glob("a?.md").match("ab.md")
    assert compile_glob("a?.md").match("a/.md") is None


def test_brackets_are_literal() -> None:
    assert compile_glob("a[1].md").match("a[1].md")
    assert compile_glob("a[1].md").match("a1.md") is None


def test_double_star_spans_newline_in_name() -> None:
    assert compile_glob("src/**").match("src/a\nb.py")
    assert compile_glob("**/x.md").match("a\nb/x.md")


def test_matches() -> None:
    assert matches("docs/x.md", ["src/**", "docs/*.md"]) is True
    assert matches("x", []) is False


def test_tracked_files(tmp_path: Path) -> None:
    root = _repo(tmp_path, "b.txt", "a/c.txt")
    (root / "untracked.txt").write_text("x\n", encoding="utf-8")
    assert tracked_files(root) == ["a/c.txt", "b.txt"]


def test_tracked_files_outside_git(tmp_path: Path) -> None:
    with pytest.raises(HandbookError, match="not a git repository") as info:
        tracked_files(tmp_path)
    assert str(tmp_path) in str(info.value)


def test_tracked_files_missing_root(tmp_path: Path) -> None:
    with pytest.raises(HandbookError, match="missing"):
        tracked_files(tmp_path / "missing")
