"""Checks on the project documents and the CI workflow."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".github" / "workflows" / "ci.yml"


def _jobs():
    return yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]


def _steps():
    return [step for job in _jobs().values() for step in job["steps"]]


def test_ci_runs_on_github_hosted_only():
    assert _jobs()
    assert all(job["runs-on"] == "ubuntu-latest" for job in _jobs().values())
    assert "self-hosted" not in CI.read_text(encoding="utf-8")


def test_ci_actions_pinned_by_sha():
    uses = [step["uses"] for step in _steps() if "uses" in step]
    assert uses
    for value in uses:
        assert re.match(r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$", value), value


def test_ci_steps():
    assert [step["run"] for step in _steps() if "run" in step] == [
        "uv sync --locked --all-extras",
        "uv run ruff check .",
        "uv run ruff format --check .",
        "uv run ty check",
        "uv run pytest",
    ]


def test_agents_names_commands():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for command in (
        "uv run pytest",
        "uv run ruff check .",
        "uv run ruff format --check .",
        "uv run ty check",
    ):
        assert command in text


def test_no_home_paths():
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE")
    }
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, env=env, check=True, capture_output=True
    ).stdout.decode()
    names = [name for name in listed.split("\0") if name]
    assert names
    found = []
    for name in names:
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if re.search(r"/(Users|home)/[a-z]", text):
            found.append(name)
    assert found == []
