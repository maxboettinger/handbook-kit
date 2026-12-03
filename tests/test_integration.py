"""End-to-end tests of the parts wired together through the command surface."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from handbook_kit import cli, pages, samples
from handbook_kit.config_ref import config_page
from tests.golden_settings import ExampleSettings, _ShopSettings

GOLDEN = Path(__file__).parent / "golden" / "configuration.md"
COMMAND = "python -m example.handbook"
PAGE = "reference/configuration.md"
SAMPLE_PAGE = "reference/samples/queue-status.md"

CONFIGURATION = pages.Renderer(
    "configuration",
    lambda: {PAGE: config_page([("Core", ExampleSettings), ("Shop", _ShopSettings)])},
)
QUEUE = samples.Artefact(
    "queue-status",
    "Queue status",
    "text",
    (
        samples.Section(
            "backlog",
            "Backlog line",
            samples.contains("backlog:"),
            (
                samples.State("idle", "Idle queue", "nothing waits", lambda c: "backlog: 0\n"),
                samples.State(
                    "off", "Switched off", "the queue is switched off", lambda c: "", absent=True
                ),
            ),
        ),
    ),
)


@pytest.fixture(autouse=True)
def _no_git_env(monkeypatch):
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)


def git(repo, *args):
    base = ["-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
    done = subprocess.run(
        ["git", *base, *args], cwd=repo, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def run_main(config, capsys, *argv):
    code = cli.main(config, list(argv))
    return code, capsys.readouterr().out


def test_reference_bytes_end_to_end(tmp_path):
    config = cli.HandbookConfig(
        command=COMMAND, renderers=[CONFIGURATION], owned=(PAGE,), root=tmp_path
    )
    assert cli.main(config, ["generate"]) == 0
    assert (tmp_path / "handbook/pages" / PAGE).read_bytes() == GOLDEN.read_bytes()


def test_generate_then_check_round_trip(tmp_path, capsys):
    config = cli.HandbookConfig(
        command=COMMAND,
        renderers=[CONFIGURATION, samples.samples_renderer([QUEUE])],
        owned=(PAGE, "reference/samples/"),
        root=tmp_path,
    )
    out = tmp_path / "handbook/pages"
    assert run_main(config, capsys, "generate") == (0, "")
    assert run_main(config, capsys, "check") == (0, "")

    (out / PAGE).write_text("edited\n", encoding="utf-8")
    assert run_main(config, capsys, "check") == (1, f"stale: {PAGE}\n")
    assert run_main(config, capsys, "generate") == (0, "")

    (out / SAMPLE_PAGE).unlink()
    assert run_main(config, capsys, "check") == (1, f"missing: {SAMPLE_PAGE}\n")
    assert run_main(config, capsys, "generate") == (0, "")

    (out / "reference/samples/old.md").write_text("old\n", encoding="utf-8")
    assert run_main(config, capsys, "check") == (1, "orphaned: reference/samples/old.md\n")
    assert run_main(config, capsys, "generate") == (0, "")
    assert run_main(config, capsys, "check") == (0, "")
    assert not (out / "reference/samples/old.md").exists()


def test_samples_second_run_identical():
    renderers = [samples.samples_renderer([QUEUE])]
    header = pages.header_line(COMMAND)
    first = pages.build_pages(renderers, header)
    assert list(first) == [SAMPLE_PAGE]
    assert pages.build_pages(renderers, header) == first


def test_drift_end_to_end(tmp_path, capsys):
    config = cli.HandbookConfig(
        command=COMMAND,
        renderers=[CONFIGURATION],
        owned=(PAGE,),
        root=tmp_path,
        drift=cli.DriftSettings(),
    )
    source = tmp_path / "src/acme/app.py"
    source.parent.mkdir(parents=True)
    source.write_text("x = 1\n", encoding="utf-8")
    assert cli.main(config, ["generate"]) == 0
    (tmp_path / "handbook/pages.yaml").write_text(f"{PAGE}:\n  - src/acme/**\n", encoding="utf-8")
    git(tmp_path, "init")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-m", "base")
    base = git(tmp_path, "rev-parse", "HEAD")

    source.write_text("x = 2\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "code")
    code, out = run_main(config, capsys, "drift", "--base", base)
    assert (code, out) == (1, f"drift: {PAGE} not updated; changed: src/acme/app.py\n")

    page = tmp_path / "handbook/pages" / PAGE
    page.write_text(page.read_text(encoding="utf-8") + "\nUpdated.\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "page")
    assert run_main(config, capsys, "drift", "--base", base) == (0, "")


def test_core_imports_no_pydantic():
    code = (
        "import sys\n"
        "from handbook_kit import (cli, drift, globs, inventory, markdown, page_checks,\n"
        "    pages, samples, site_checks)\n"
        "print(any(name.startswith('pydantic') for name in sys.modules))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (0, "False\n"), done.stderr
