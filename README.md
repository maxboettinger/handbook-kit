# handbook-kit

## What it is

A code-backed handbook is a documentation site whose lookup pages are rendered from the code, committed and guarded in CI, and whose hand-written pages are tied to the code they describe. handbook-kit is the shared machinery for that: a consumer keeps its own renderers, site configuration and pages. The package has eight parts:

- Generated pages: `handbook_kit.pages` writes and checks pages rendered from the code, with a generated-page header.
- Drift gate: `handbook_kit.drift` fails when mapped code changed and neither a mapped page nor the pull request body says it is unaffected.
- Configuration reference: `handbook_kit.config_ref` renders a reference page from pydantic-settings classes.
- Markdown helpers: `handbook_kit.markdown` builds tables, headings, fences and escapes cells.
- Page checks: `handbook_kit.page_checks` checks hand-written pages (front matter, sections per page type, stub marker, forbidden text); `handbook_kit.inventory` checks the inventory against the drift map and the navigation.
- Site-build checks: `handbook_kit.site_checks` scans a built site for foreign hosts and checks links and redirects under a path prefix.
- Output samples: `handbook_kit.samples` renders declared states of a program's output as generated pages and asserts that every section and absence state shows up.
- Command surface: `handbook_kit.cli` turns a configuration object into `generate`, `check` and `drift` commands.

## Install

```sh
uv add "handbook-kit @ git+https://github.com/OWNER/handbook-kit@v0.1.0"
```

The configuration reference needs pydantic-settings: install the `settings` extra (`handbook-kit[settings] @ git+...`). OWNER is the account that hosts this repository; consumers pin a tag.

## Wire it into a consumer

The consumer package here is `acme`. Both `src/acme/` and `src/acme/handbook/` hold an empty `__init__.py`.

The command module holds the configuration, one renderer and the samples:

```python
# file: src/acme/handbook/__main__.py
"""Generate, check and gate the acme handbook."""

from __future__ import annotations

from acme.handbook.samples import ARTEFACTS
from handbook_kit import markdown
from handbook_kit.cli import DriftSettings, HandbookConfig, run
from handbook_kit.pages import Renderer
from handbook_kit.samples import samples_renderer


def render_shelves() -> dict[str, str]:
    """Render the shelf lookup page."""
    rows = [["fiction", 120], ["travel", 45]]
    lines = [
        markdown.heading(1, "Shelves"),
        "",
        *markdown.table(["Shelf", "Books"], rows),
    ]
    return {"reference/shelves.md": markdown.page(lines)}


CONFIG = HandbookConfig(
    command="python -m acme.handbook",
    renderers=[Renderer("shelves", render_shelves), samples_renderer(ARTEFACTS)],
    owned=("reference/shelves.md", "reference/samples/"),
    drift=DriftSettings(),
)

if __name__ == "__main__":
    run(CONFIG)
```

Each output artefact is declared with its sections and their states, including an absence state:

```python
# file: src/acme/handbook/samples.py
"""The reader artefacts of acme, declared for the handbook samples."""

from __future__ import annotations

import json

from handbook_kit.samples import Artefact, SampleContext, Section, State, json_has


def with_warnings(context: SampleContext) -> str:
    """Build a report that carries a warning."""
    data = {"shelf": "fiction", "warnings": ["two books are overdue"]}
    return json.dumps(data, indent=2) + "\n"


def without_warnings(context: SampleContext) -> str:
    """Build a report with no warning."""
    return json.dumps({"shelf": "travel"}, indent=2) + "\n"


ARTEFACTS = (
    Artefact(
        "shelf-report",
        "Shelf report",
        "json",
        (
            Section(
                "warnings",
                "Warnings",
                json_has("warnings"),
                (
                    State("overdue", "Overdue books", "a book is overdue", with_warnings),
                    State(
                        "clean",
                        "Nothing overdue",
                        "no book is overdue",
                        without_warnings,
                        absent=True,
                    ),
                ),
            ),
        ),
    ),
)
```

The drift map ties a hand-written page to the code globs it describes:

```yaml
# file: handbook/pages.yaml
how-to/run.md:
  - src/acme/run.py
  - src/acme/cli/**
```

A test in the consumer's suite runs the page checks over the inventory:

```python
# file: tests/test_handbook_pages.py
"""The hand-written pages follow the page rules."""

from __future__ import annotations

from pathlib import Path

from handbook_kit.inventory import load_inventory
from handbook_kit.page_checks import PageRules, PageType, check_page

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "handbook" / "pages"
RULES = PageRules(
    types=(
        PageType("how-to", sections=("## Steps", "## See also")),
        PageType("concept", sections=("## Overview",), front_matter=False),
    ),
)


def test_pages_follow_the_rules() -> None:
    rows = load_inventory(ROOT / "handbook" / "page-inventory.md")
    for path, row in rows.items():
        if row.type == "index":
            continue
        text = (PAGES / path).read_text(encoding="utf-8")
        assert check_page(path, row.type, row.title, text, RULES, ROOT) == []
```

## Commands

`python -m acme.handbook <command>`:

- `generate` writes every rendered page under the pages folder and removes orphaned owned pages (one `removed: <path>` line each on stderr). Exit 0.
- `check` prints one `<reason>: <path>` line per page that is stale, missing or orphaned on stdout; when any exists it prints ``Run `python -m acme.handbook generate` and commit the result.`` on stderr and exits 1, otherwise 0.
- `drift --base REV [--body-file PATH]` compares the changed files since `REV` with the drift map; the pull request body from `PATH` may carry the line `Handbook: unaffected`. Results go to stdout; exit 1 when the gate fails, otherwise 0.

Exit codes: 0 success, 1 a failed check or drift gate, 2 a usage or input error (a malformed file, a git failure, an unknown command). Results go to stdout, everything else to stderr.

## Byte-identical switch

Pages written before the switch keep their bytes when the header is a parameter. The default header template is `<!-- generated by {command}; edit the source, not this file -->`. To keep another one, pass it as `HandbookConfig(header="<!-- built by {command} -->", ...)`; `{command}` is replaced by the configured command.

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

## License

MIT
