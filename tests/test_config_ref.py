"""Tests for handbook_kit.config_ref."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_settings")

from pydantic import Field, FilePath, create_model
from pydantic_settings import BaseSettings

from handbook_kit.config_ref import (
    EnvRow,
    config_page,
    discover_settings,
    env_rows,
    sections,
)
from handbook_kit.errors import HandbookError
from tests.golden_settings import ExampleSettings, _ShopSettings

GOLDEN = Path(__file__).parent / "golden" / "configuration.md"


def _page() -> str:
    return config_page([("Core", ExampleSettings), ("Shop", _ShopSettings)])


def test_golden_page_bytes() -> None:
    data = GOLDEN.read_bytes()
    assert data[data.index(b"\n") + 1 :] == _page().encode()


def test_env_rows_order_and_values() -> None:
    rows = env_rows(ExampleSettings)
    assert rows[0] == EnvRow("EXAMPLE_GREETING", "str", "hello", "Greeting shown | to users.")
    assert rows[8].env == "EXAMPLE_MODE_OVERRIDE"


def test_secret_default_hidden() -> None:
    by_env = {r.env: r for r in env_rows(ExampleSettings)}
    assert by_env["EXAMPLE_API_TOKEN"].default == "(secret)"
    assert by_env["EXAMPLE_TOKEN_FILE"].default == "/run/secrets/token"


def test_custom_secret_words() -> None:
    rows = env_rows(ExampleSettings, secret_words=("greet",))
    assert rows[0].default == "(secret)"


def test_empty_description_cell() -> None:
    assert "| `EXAMPLE_DEBUG` | `bool` | `false` |  |" in _page().splitlines()


def test_sections_titles() -> None:
    assert sections([ExampleSettings, _ShopSettings], titles={_ShopSettings: "Shop"}) == [
        ("Example", ExampleSettings),
        ("Shop", _ShopSettings),
    ]


def _write_package(tmp_path: Path) -> None:
    pkg = tmp_path / "acme_conf"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "core.py").write_text(
        "from pydantic_settings import BaseSettings, SettingsConfigDict\n\n\n"
        "class CoreSettings(BaseSettings):\n"
        '    model_config = SettingsConfigDict(env_prefix="ACME_")\n'
        "    name: str = 'x'\n"
    )
    (pkg / "web.py").write_text(
        "from pydantic_settings import BaseSettings, SettingsConfigDict\n\n"
        "from acme_conf.core import CoreSettings\n\n\n"
        "class WebSettings(BaseSettings):\n"
        '    model_config = SettingsConfigDict(env_prefix="ACME_WEB_")\n'
        "    port: int = 80\n\n\n"
        "__all__ = ['CoreSettings', 'WebSettings']\n"
    )
    (pkg / "base.py").write_text(
        "from pydantic_settings import BaseSettings\n\n\n"
        "class BaseSection(BaseSettings):\n    pass\n"
    )


def _unload() -> None:
    for name in [m for m in sys.modules if m == "acme_conf" or m.startswith("acme_conf.")]:
        del sys.modules[name]


def test_discover_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_package(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = discover_settings("acme_conf")
        assert [c.__name__ for c in found] == ["CoreSettings", "WebSettings"]
    finally:
        _unload()


def test_discover_dedupes_reimports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_package(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        names = [c.__name__ for c in discover_settings("acme_conf")]
        assert names.count("CoreSettings") == 1
    finally:
        _unload()


def test_custom_title() -> None:
    page = config_page([("Core", ExampleSettings)], title="Settings")
    assert page.startswith("# Settings\n")


def test_path_exemption_covers_unions_only() -> None:
    class PathSecrets(BaseSettings):
        signing_key: Path | None = Path("/run/secrets/signing")
        pub_key: FilePath | None = Path("/run/secrets/pub")
        tokens: dict[str, Path | str] = {"main": "s3cret"}

    assert [r.default for r in env_rows(PathSecrets)] == [
        "/run/secrets/signing",
        "/run/secrets/pub",
        "(secret)",
    ]


def test_secret_words_ignore_case() -> None:
    assert env_rows(ExampleSettings, secret_words=("Greet",))[0].default == "(secret)"


@pytest.mark.parametrize(
    "field",
    [
        Field(default_factory=lambda: [Path("a")]),
        Field(default_factory=lambda data: data),
    ],
)
def test_unrenderable_default_names_field(field: object) -> None:
    cls = create_model("OddSettings", __base__=BaseSettings, paths=(object, field))
    with pytest.raises(HandbookError, match=r"OddSettings\.paths"):
        env_rows(cls)


def test_discover_rejects_plain_module(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "acme_conf.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        with pytest.raises(HandbookError, match="acme_conf"):
            discover_settings("acme_conf")
    finally:
        _unload()


def test_set_default_follows_str_form() -> None:
    class SetSettings(BaseSettings):
        empty: set[int] = set()
        one: set[int] = {1}
        nums: set[int] = {3, 1, 2}
        tags: set[str] = {"b", "a"}
        frozen: frozenset[str] = frozenset({"b", "a"})

    assert [r.default for r in env_rows(SetSettings)] == [
        "set()",
        "{1}",
        str({3, 1, 2}),
        "{'a', 'b'}",
        "frozenset({'a', 'b'})",
    ]


def test_set_of_paths_is_hash_seed_independent() -> None:
    code = (
        "from pathlib import Path\n"
        "from pydantic_settings import BaseSettings\n"
        "from handbook_kit.config_ref import env_rows\n"
        "class S(BaseSettings):\n"
        "    dirs: set[Path] = {Path('x'), Path('y'), Path('z')}\n"
        "print(env_rows(S)[0].default)\n"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for seed in ("1", "2", "3")
    }
    assert len(outputs) == 1


def _pages_under_two_seeds(body: str) -> list[bytes]:
    code = (
        "import sys\n"
        "from typing import Annotated\n"
        "from pydantic import AfterValidator\n"
        "from pydantic_settings import BaseSettings\n"
        "from handbook_kit.config_ref import config_page\n"
        "def check(value):\n"
        "    return value\n"
        "class S(BaseSettings):\n"
        f"{body}"
        "sys.stdout.write(config_page([('S', S)]))\n"
    )
    return [
        subprocess.run(
            [sys.executable, "-c", code],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            check=True,
        ).stdout
        for seed in ("1", "2")
    ]


def test_page_has_no_memory_addresses() -> None:
    first, second = _pages_under_two_seeds(
        "    port: Annotated[int, AfterValidator(check)] | None = None\n    hook: object = check\n"
    )
    assert first == second
    assert b" at 0x" not in first
    assert b"AfterValidator(func=<function check>)" in first
    assert b"| `<function check>` |" in first


def test_nested_set_default_is_hash_seed_independent() -> None:
    first, second = _pages_under_two_seeds(
        "    single: set[frozenset[str]] = {frozenset('fedcba')}\n"
        "    nested: frozenset[object] = frozenset({('x', frozenset('fedcba'))})\n"
    )
    assert first == second
    inner = "frozenset({'a', 'b', 'c', 'd', 'e', 'f'})"
    assert f"`{{{inner}}}`".encode() in first
    assert f"`frozenset({{('x', {inner})}})`".encode() in first


def test_multiline_default_stays_in_one_row() -> None:
    class TextSettings(BaseSettings):
        banner: str = "one\ntwo\r\nthree"

    page = config_page([("Text", TextSettings)])
    row = next(line for line in page.splitlines() if "BANNER" in line)
    assert "`one two three`" in row
