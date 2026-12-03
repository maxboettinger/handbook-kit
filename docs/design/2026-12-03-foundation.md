# handbook-kit: foundation design

Issue: #1. This repository is public: nothing in it names a private project, host, path or person. Examples and fixtures use invented values.

## Purpose

A code-backed handbook is a documentation site whose lookup pages are rendered from the code, committed, and guarded in CI, and whose hand-written pages are tied to the code they describe. Several repositories need the same machinery for that. This package is its one canonical place; a consumer keeps only its own renderers, its site configuration and its pages.

## What the package provides (version 0.1.0)

Each part is a module with a typed, documented public interface and no knowledge of a consumer.

1. **Generated pages.** A registry of renderers (a name and a callable that returns a mapping of page path to text). `generate` writes the pages with a generated-page header; `check` reports every page that is missing, stale or orphaned and exits non-zero. The header text, the command it names and the owned output paths are parameters.
2. **Drift gate.** A drift map (a YAML file: hand-written page to code globs). Given a base revision and a pull request body, the gate fails when mapped code changed and neither a mapped page changed nor the body carries the "unaffected" line. The marker line is a parameter. Also: a check that the map and the page inventory are complete against each other.
3. **Configuration reference.** Renders a reference page from settings classes (pydantic-settings): environment prefix, sections, variables, types, defaults, descriptions from attribute docstrings. Settings discovery by root package.
4. **Markdown helpers.** Tables, headings, escaping; the small pieces every renderer needs.
5. **Page checks.** A checker for hand-written pages, usable from a consumer's tests: front matter, the required sections per page type, no stub marker, no forbidden text, navigation and drift map complete. The page types, their section lists and the forbidden list are parameters.
6. **Site-build checks.** Helpers that scan a built site (HTML, CSS, JavaScript) for anything loaded from another host, and that check links and redirects under a path prefix. The site host and the prefix are parameters.
7. **Output samples (new).** A consumer declares its reader artefacts: for each artefact its sections, and for each section its states, including the absence states (the conditions under which the section does not appear). The consumer supplies a builder per state that runs its real code over a synthetic input. The kit renders the samples as generated pages (through part 1, so `check` covers them) and offers one assertion for the consumer's tests: every declared section kind and every absence state appears in the generated samples, and a second run produces identical bytes.
8. **Command surface.** One function that turns a consumer's configuration object into a command line with `generate`, `check` and `drift`, so a consumer's `python -m <package>.handbook` is a few lines. Results on stdout, everything else on stderr, stable exit codes.

## Rules

- A switch of an existing handbook onto this package must be mechanical: with the same parameters the generated pages are byte-identical to what the reference implementation writes today. The header format is therefore a parameter with a default, never a fixed string.
- Out of scope: site configuration, images and web server files, writer templates and writing guides, any consumer-specific renderer. Those stay in the consumer.
- Dependencies stay minimal (a YAML reader; pydantic-settings only for part 3, as an optional extra if that keeps the core light). No site generator is imported.
- Python 3.12 or newer; uv, ruff, ty, pytest; tests first, each new test seen red once. The package is typed (`py.typed`).
- Continuous integration runs on GitHub-hosted runners only (a public repository never uses a self-hosted runner): lint, format check, type check, tests.
- A consumer pins a tag of this repository as a git dependency. A release is a tag on `main`; `CHANGELOG.md` records it.

## Definition of done

- Parts 1 to 8 exist with tests; the suite, lint, format check and type check are green locally and in CI.
- `README.md` shows, with invented names, how a consumer wires the package: the configuration object, one renderer, the drift map, the page checks in a test, an artefact declaration with one absence state.
- `AGENTS.md` (from the project template) names the commands and the public-repository rule.
- The final review approved.

## Stop conditions

- Byte-identical output for the reference implementation cannot be reached with parameters alone.
- A part needs knowledge of a consumer to work.
- A dependency beyond the ones named above looks necessary.
