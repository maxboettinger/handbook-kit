"""Invented settings classes for the configuration page golden test."""

from pathlib import Path
from typing import Optional

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ExampleSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EXAMPLE_", use_attribute_docstrings=True)
    greeting: str = "hello"
    """Greeting shown | to users."""
    retries: int
    """How many
    tries."""
    tags: Optional[list[str]] = None  # noqa: UP045 - the reference renders this spelling
    """Tag list."""
    api_token: str = "abc"
    """Token for the API."""
    token_file: Path = Path("/run/secrets/token")
    """Where the token lives."""
    debug: bool = False
    hosts: list[str] = ["a", "b"]
    """Hosts."""
    level: int | None = None
    """Level."""
    mode: str = Field("fast", validation_alias=AliasChoices("EXAMPLE_MODE_OVERRIDE", "other"))
    """Mode | with pipe."""
    empty: str = ""
    """Empty default."""


class _ShopSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EXAMPLE_SHOP_", use_attribute_docstrings=True)
    url: str = "http://shop.invalid"
    """Shop URL."""
