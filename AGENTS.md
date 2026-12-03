# handbook-kit

Typed Python library with the shared machinery for code-backed handbooks.

## Public repository

- Nothing here names a private project, host, home path, person or email.
- Examples and fixtures use invented values.

## Commands

- Setup: `uv sync --locked --all-extras`
- Build: `uv build`
- Test: `uv run pytest`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .` (check: `uv run ruff format --check .`)
- Types: `uv run ty check`
- Before finishing: lint, format check, type check, tests.

## Project facts

- Layout: `src/handbook_kit/`, `tests/`, `docs/`.
- Stack: Python 3.12+, uv, uv_build, pyyaml, pydantic-settings (optional extra `settings`), ruff,
  ty, pytest.
- Tracker: GitHub issues.
- Releases: a `vX.Y.Z` tag on `main`, recorded in `CHANGELOG.md`, only when the maintainer says so.
  Consumers pin the tag as a git dependency. Nothing is published to a package index.
- CI: `.github/workflows/ci.yml`, on GitHub-hosted `ubuntu-latest` only, never a self-hosted runner.
