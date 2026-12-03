"""Configuration reference page rendered from pydantic-settings classes."""

from __future__ import annotations

import importlib
import json
import pkgutil
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePath
from types import UnionType
from typing import Annotated, Union, get_args, get_origin

from pydantic import AliasChoices
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings

from handbook_kit.errors import HandbookError

SECRET_WORDS: tuple[str, ...] = ("token", "key", "secret", "password")


@dataclass(frozen=True, slots=True)
class EnvRow:
    """One environment variable: its name, type, default text and description."""

    env: str
    type: str
    default: str
    doc: str


def _prefix(cls: type[BaseSettings]) -> str:
    return str(cls.model_config.get("env_prefix") or "")


def _env_name(cls: type[BaseSettings], name: str, alias: object) -> str:
    if isinstance(alias, str):
        return alias
    if isinstance(alias, AliasChoices) and alias.choices and isinstance(alias.choices[0], str):
        return alias.choices[0]
    return (_prefix(cls) + name).upper()


def _drop_addresses(text: str) -> str:
    # Default object reprs carry a memory address, which differs per process.
    return re.sub(r" at 0x[0-9a-fA-F]+", "", text)


def _stable_repr(value: object) -> str:
    # repr, but with set elements sorted: their order follows the hash seed.
    if isinstance(value, set | frozenset) and value:
        body = "{" + ", ".join(sorted(map(_stable_repr, value))) + "}"
        return body if type(value) is set else f"{type(value).__name__}({body})"
    if type(value) is tuple:
        body = ", ".join(map(_stable_repr, value))
        return f"({body},)" if len(value) == 1 else f"({body})"
    if isinstance(value, str | bytes):
        return repr(value)
    return _drop_addresses(repr(value))


def _type_text(annotation: object) -> str:
    if isinstance(annotation, type) and not hasattr(annotation, "__origin__"):
        return annotation.__name__
    return _drop_addresses(str(annotation).replace("pathlib.", "").replace("typing.", ""))


def _is_path_type(annotation: object) -> bool:
    if isinstance(annotation, type) and issubclass(annotation, PurePath):
        return True
    origin = get_origin(annotation)
    if origin is Annotated:
        return _is_path_type(get_args(annotation)[0])
    # Only unions are looked into: a container of paths may still hold secrets.
    if origin in (Union, UnionType):
        return any(_is_path_type(arg) for arg in get_args(annotation))
    return False


def _default_text(name: str, field: FieldInfo, secret_words: Sequence[str]) -> str:
    if field.is_required():
        return "(required)"
    lowered = name.lower()
    if (
        any(word.lower() in lowered for word in secret_words)
        and not lowered.endswith("_file")
        and not _is_path_type(field.annotation)
    ):
        return "(secret)"
    value = field.get_default(call_default_factory=True)
    if value is None:
        return "(none)"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, PurePath):
        return value.as_posix()
    if isinstance(value, list | tuple | dict):
        return json.dumps(value)
    if isinstance(value, set | frozenset):
        # str is stable for numbers only; otherwise sort inside str's own form.
        if all(isinstance(item, int | float) for item in value):
            return str(value)
        return _stable_repr(value)
    if isinstance(value, str | bytes):
        return str(value)
    return _drop_addresses(str(value))


def env_rows(cls: type[BaseSettings], secret_words: Sequence[str] = SECRET_WORDS) -> list[EnvRow]:
    """List one row per field of ``cls`` in declaration order."""
    rows = []
    for name, field in cls.model_fields.items():
        try:
            default = _default_text(name, field, secret_words)
        except (TypeError, ValueError) as error:
            # The cause is not quoted: it may carry the default's value.
            raise HandbookError(f"{cls.__name__}.{name}: cannot render the default") from error
        rows.append(
            EnvRow(
                _env_name(cls, name, field.validation_alias),
                _type_text(field.annotation),
                default,
                " ".join((field.description or "").split()),
            )
        )
    return rows


def discover_settings(
    root_package: str, base: type[BaseSettings] = BaseSettings
) -> list[type[BaseSettings]]:
    """Import every module under ``root_package`` and return its settings classes."""
    pkg = importlib.import_module(root_package)
    modules = [pkg]
    if not hasattr(pkg, "__path__"):
        raise HandbookError(f"{root_package}: not a package")
    for info in pkgutil.walk_packages(pkg.__path__, root_package + "."):
        modules.append(importlib.import_module(info.name))
    found: dict[type[BaseSettings], None] = {}
    for module in modules:
        for obj in vars(module).values():
            if (
                isinstance(obj, type)
                and issubclass(obj, base)
                and obj is not base
                and obj.model_fields
                and (
                    obj.__module__ == root_package or obj.__module__.startswith(root_package + ".")
                )
            ):
                found[obj] = None
    return sorted(found, key=lambda c: (_prefix(c), c.__name__))


def sections(
    classes: Sequence[type[BaseSettings]],
    titles: Mapping[type[BaseSettings], str] | None = None,
) -> list[tuple[str, type[BaseSettings]]]:
    """Pair each class with its section title."""
    return [
        (
            (titles or {}).get(cls) or cls.__name__.removesuffix("Settings"),
            cls,
        )
        for cls in classes
    ]


def _code(text: str) -> str:
    text = " ".join(text.splitlines())
    return f"`{text}`" if text else ""


def config_page(
    sections: Sequence[tuple[str, type[BaseSettings]]],
    title: str = "Configuration",
    secret_words: Sequence[str] = SECRET_WORDS,
) -> str:
    """Render the configuration page: one table per settings class."""
    lines = ["# " + title]
    for section_title, cls in sections:
        lines += [
            "",
            f"## {section_title} {{ #{_prefix(cls).lower()} }}",
            "",
            "| Variable | Type | Default | Description |",
            "|---|---|---|---|",
        ]
        for row in env_rows(cls, secret_words):
            doc = row.doc.replace("|", "\\|")
            lines.append(f"| {_code(row.env)} | {_code(row.type)} | {_code(row.default)} | {doc} |")
    return "\n".join(lines) + "\n"
