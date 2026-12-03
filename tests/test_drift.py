"""Tests for the drift gate."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from handbook_kit import drift
from handbook_kit.errors import HandbookError

MAPPING = {"reference/a.md": ["src/a/**"]}


def touches(page):
    return {"handbook/pages/" + page}


@pytest.fixture(autouse=True)
def _no_git_env(monkeypatch):
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)


def git(repo, *args):
    config = ["-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *config, *args], cwd=repo, check=True, capture_output=True)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "change")


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    write(root / "handbook/pages/reference/a.md", "# A\n")
    write(root / "src/a.py", "x = 1\n")
    git(root, "init")
    commit(root)
    git(root, "tag", "base")
    return root


def test_load_map(tmp_path):
    path = tmp_path / "map.yml"
    write(path, "reference/a.md:\n  - src/a/**\n")
    assert drift.load_map(path) == {"reference/a.md": ["src/a/**"]}
    write(path, "")
    assert drift.load_map(path) == {}
    write(path, "<<: {a.md: [old]}\na.md: [new]\n")
    assert drift.load_map(path) == {"a.md": ["new"]}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("a.md: src/**\n", "a.md: expected a list of globs"),
        ("- a\n", "expected a mapping of page to globs"),
        ("a: [\n", "invalid YAML"),
        ("- 2026-99-99\n", "invalid YAML"),
        ("- 0x_\n", "invalid YAML"),
        ("a.md:\n  - [src/**]\n", r"a\.md: glob \['src/\*\*'\] is not a string"),
        ("a.md:\n  - null\n", r"a\.md: glob None is not a string"),
        ("- !!bool src/**\n", "invalid YAML: KeyError"),
        ("- !!timestamp x\n", "invalid YAML: AttributeError"),
        ("- !!int ''\n", "invalid YAML: IndexError"),
        ("[" * 5000, "invalid YAML"),
        ("a.md:\n  - src/a/**\na.md:\n  - src/b/**\n", r"map\.yml: a\.md listed twice"),
    ],
    ids=[
        "scalar_value",
        "not_mapping",
        "invalid_yaml",
        "bad_timestamp",
        "bad_int",
        "nested_list_glob",
        "null_glob",
        "tag_bool",
        "tag_timestamp",
        "tag_int_empty",
        "deep_nesting",
        "duplicate_page",
    ],
)
def test_load_map_rejects(tmp_path, text, message):
    path = tmp_path / "map.yml"
    write(path, text)
    with pytest.raises(HandbookError, match=message) as error:
        drift.load_map(path)
    assert str(path) in str(error.value)


def test_load_map_missing_file(tmp_path):
    with pytest.raises(HandbookError, match=r"nope\.yml: cannot read"):
        drift.load_map(tmp_path / "nope.yml")


def test_load_map_not_utf8(tmp_path):
    path = tmp_path / "map.yml"
    path.write_bytes(b"\xff\xfe\xff")
    with pytest.raises(HandbookError, match=r"map\.yml: cannot read"):
        drift.load_map(path)


def test_drifted_pages():
    assert drift.drifted_pages(["src/a/x.py", "README.md"], MAPPING, touches) == {
        "reference/a.md": ["src/a/x.py"]
    }


def test_drifted_pages_touch_skips():
    changed = ["src/a/x.py", "handbook/pages/reference/a.md"]
    assert drift.drifted_pages(changed, MAPPING, touches) == {}


def test_custom_touches():
    changed = ["src/a/x.py", "handbook/prose/a.md"]
    assert drift.drifted_pages(changed, MAPPING, lambda page: {"handbook/prose/a.md"}) == {}


def test_has_marker():
    assert drift.has_marker("Some text\n\nHandbook: unaffected\n")
    assert not drift.has_marker("Handbook: affected")
    assert drift.has_marker("x\nDocs: none\n", "Docs: none")
    assert not drift.has_marker("Handbook: unaffected", "Docs: none")


def test_marker_crlf_body():
    assert drift.has_marker("Fixes x\r\nHandbook: unaffected\r\n")


def test_marker_not_in_list_item():
    assert not drift.has_marker("- Handbook: unaffected")
    assert not drift.has_marker("Handbook: unaffected.")


def test_result_lines():
    drifted = {"reference/b.md": ["src/b.py"], "reference/a.md": ["src/a.py", "src/c.py"]}
    assert drift.result_lines(drift.DriftResult([], drifted, False)) == [
        "drift: reference/a.md not updated; changed: src/a.py, src/c.py",
        "drift: reference/b.md not updated; changed: src/b.py",
    ]
    assert drift.result_lines(drift.DriftResult([], drifted, True)) == [
        "drift: Handbook: unaffected declared; skipping reference/a.md, reference/b.md"
    ]
    assert drift.result_lines(drift.DriftResult(["reference/x.md"], {}, False)) == [
        "drift: mapped page does not exist: reference/x.md"
    ]
    assert drift.result_lines(drift.DriftResult([], {}, False)) == []


def test_run_drift_in_repo(repo):
    write(repo / "src/a.py", "x = 2\n")
    commit(repo)
    mapping = {"reference/a.md": ["src/a.py"]}
    result = drift.run_drift(repo, "handbook/pages/", mapping, "base")
    assert result.drifted == {"reference/a.md": ["src/a.py"]}
    assert result.failed
    waived = drift.run_drift(repo, "handbook/pages", mapping, "base", body="Handbook: unaffected\n")
    assert waived.waived
    assert not waived.failed


@pytest.mark.parametrize("pages_dir", ["./handbook/pages", "handbook//pages", "./handbook/pages/"])
def test_run_drift_unnormalised_pages_dir(repo, pages_dir):
    write(repo / "src/a.py", "x = 2\n")
    write(repo / "handbook/pages/reference/a.md", "# A2\n")
    commit(repo)
    result = drift.run_drift(repo, pages_dir, {"reference/a.md": ["src/a.py"]}, "base")
    assert result.drifted == {}
    assert not result.failed


def test_run_drift_missing_page_skips_git(tmp_path):
    result = drift.run_drift(tmp_path, "handbook/pages", {"reference/x.md": ["src/**"]}, "main")
    assert result.missing == ["reference/x.md"]
    assert result.drifted == {}
    assert result.failed


def test_bad_base(repo):
    with pytest.raises(HandbookError, match="nope"):
        drift.run_drift(repo, "handbook/pages", {}, base="nope")


def test_base_starting_with_dash_rejected(repo):
    with pytest.raises(HandbookError, match="invalid base revision"):
        drift.changed_files(repo, "--output=x")
    assert not (repo / "x").exists()
    with pytest.raises(HandbookError, match="invalid base revision"):
        drift.changed_files(repo, "")


def test_changed_files_non_ascii(repo):
    write(repo / "docs/é.md", "e\n")
    commit(repo)
    assert drift.changed_files(repo, "base") == ["docs/é.md"]


def test_rename_lists_old_path(repo):
    git(repo, "mv", "src/a.py", "src/b.py")
    commit(repo)
    assert drift.changed_files(repo, "base") == ["src/a.py", "src/b.py"]
