# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-04

### Added

- Generated pages: a renderer registry with `generate` and a `check` for missing, stale and orphaned pages.
- Drift gate: a map from hand-written pages to code globs, plus map and inventory completeness checks.
- Configuration reference: a page rendered from pydantic-settings classes.
- Markdown helpers: tables, headings and escaping.
- Page checks: front matter, required sections, stub markers, forbidden text and completeness.
- Site-build checks: external loads, links and redirects under a path prefix.
- Output samples: declared artefacts, sections and states rendered as generated pages.
- Command surface: `generate`, `check` and `drift` from one configuration object.
