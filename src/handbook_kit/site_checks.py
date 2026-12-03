"""Checks over a built site: remote requests, prefix use, broken links and nginx redirects."""

from __future__ import annotations

import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import SplitResult, unquote, urlsplit

from handbook_kit.errors import HandbookError

_SRC_TAGS = frozenset({"script", "img", "iframe", "source", "video", "audio", "embed", "track"})
_LINK_RELS = frozenset(
    {
        "stylesheet",
        "preload",
        "modulepreload",
        "prefetch",
        "preconnect",
        "dns-prefetch",
        "icon",
        "manifest",
    }
)
_CSS_URL = re.compile(r"url\(\s*['\"]?([^'\")\s]+)|@import\s+['\"]([^'\"]+)")
_JS_ASSET = re.compile(
    r"[\"'`]((?:https?:)?//[A-Za-z0-9.-]+\.[a-z]{2,}/[^\"'`\s?#<>]*\.(?:js|mjs|css|woff2?|json))\b"
)


class _Collector(HTMLParser):
    """Collect start tags (with attributes) and inline style and script text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.styles: list[str] = []
        self.scripts: list[str] = []
        self._open: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, {k: v or "" for k, v in attrs}))
        if tag in {"style", "script"}:
            self._open = tag

    def handle_endtag(self, tag: str) -> None:
        if tag == self._open:
            self._open = None

    def handle_data(self, data: str) -> None:
        if self._open == "style":
            self.styles.append(data)
        elif self._open == "script":
            self.scripts.append(data)


def _parse(html: str) -> _Collector:
    parser = _Collector()
    parser.feed(html)
    parser.close()
    return parser


def css_urls(css: str) -> list[str]:
    """Return the url() and @import targets of a CSS text, in order."""
    return [a or b for a, b in _CSS_URL.findall(css) if a or b]


def script_assets(js: str) -> list[str]:
    """Return absolute asset urls quoted inside a script text."""
    return [str(m) for m in _JS_ASSET.findall(js)]


def html_requests(html: str) -> list[str]:
    """Return every url the page requests when loaded (anchors excluded)."""
    parser = _parse(html)
    found: list[str] = []
    for tag, attrs in parser.tags:
        if tag in _SRC_TAGS:
            found.append(attrs.get("src", ""))
        if "srcset" in attrs:
            for entry in attrs["srcset"].split(","):
                words = entry.split()
                if words:
                    found.append(words[0])
        if tag == "link" and _LINK_RELS & set(attrs.get("rel", "").lower().split()):
            found.append(attrs.get("href", ""))
        if "style" in attrs:
            found.extend(css_urls(attrs["style"]))
    for text in parser.styles:
        found.extend(css_urls(text))
    for text in parser.scripts:
        found.extend(script_assets(text))
    return [url for url in found if url]


def _split(url: str) -> SplitResult:
    try:
        return urlsplit(url)
    except ValueError as error:
        raise HandbookError(f"malformed url {url}: {error}") from error


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise HandbookError(f"cannot read {path}: {error}") from error


def _require_build(build_dir: Path) -> None:
    if not build_dir.is_dir():
        raise HandbookError(f"build folder {build_dir} does not exist")


def is_remote(url: str, site_host: str) -> bool:
    """Return whether the url points to a host other than the site's own."""
    parts = _split(url)
    return parts.scheme in {"", "http", "https"} and parts.netloc not in {"", site_host}


def _urls_of(path: Path, text: str) -> list[str]:
    if path.suffix == ".html":
        return html_requests(text)
    if path.suffix == ".css":
        return css_urls(text)
    return script_assets(text)


def remote_requests(build_dir: Path, site_host: str) -> dict[str, str]:
    """Map each remote url requested by the build to the first file that requests it."""
    _require_build(build_dir)
    result: dict[str, str] = {}
    for path in sorted(build_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".html", ".css", ".js"}:
            continue
        rel = path.relative_to(build_dir).as_posix()
        for url in _urls_of(path, _read(path)):
            if is_remote(url, site_host) and url not in result:
                result[url] = rel
    return result


def _non_http(url: str) -> bool:
    return _split(url).scheme not in {"", "http", "https"}


def prefix_problems(html: str, prefix: str, site_host: str) -> list[str]:
    """Return href and src values that do not start with the site prefix."""
    prefix = prefix.rstrip("/") + "/"
    problems: list[str] = []
    for tag, attrs in _parse(html).tags:
        for attr in ("href", "src"):
            url = attrs.get(attr)
            if not url or url.startswith("#") or _non_http(url):
                continue
            if tag == "a" and is_remote(url, site_host):
                continue
            if not url.startswith(prefix):
                problems.append(f"{tag} {attr}={url} is outside {prefix}")
    return problems


def broken_links(build_dir: Path, prefix: str) -> list[str]:
    """Return links in the built pages whose target file does not exist."""
    _require_build(build_dir)
    prefix = prefix.rstrip("/") + "/"
    problems: list[str] = []
    for path in sorted(build_dir.rglob("*.html")):
        rel = path.relative_to(build_dir)
        text = _read(path)
        urls = [a.get("href", "") for t, a in _parse(text).tags if t == "a"]
        urls += html_requests(text)
        for url in urls:
            if not url or url.startswith("#") or _non_http(url) or is_remote(url, ""):
                continue
            target = _split(url).path
            if not target:
                continue
            if target.startswith(prefix):
                resolved = unquote(target[len(prefix) :]).lstrip("/")
            elif target.startswith("/"):
                problems.append(f"{rel.as_posix()}: link outside {prefix}: {url}")
                continue
            else:
                resolved = posixpath.join(rel.parent.as_posix(), unquote(target))
            resolved = posixpath.normpath(resolved)
            full = build_dir / resolved
            if target.endswith("/") or full.is_dir():
                full = full / "index.html"
            if posixpath.isabs(resolved) or resolved.split("/")[0] == ".." or not full.is_file():
                problems.append(f"{rel.as_posix()}: broken link {url}")
    return problems


def redirect_problems(conf: str, prefix: str) -> list[str]:
    """Return problems in an nginx config that serves the site under a prefix."""
    conf = re.sub(r"#.*", "", conf)
    p = prefix.rstrip("/")
    problems: list[str] = []
    if not re.search(r"^\s*absolute_redirect\s+off;", conf, re.MULTILINE):
        problems.append("absolute_redirect off; is missing")
    if re.findall(r"set\s+\$prefix\s+(\S+);", conf) != [p]:
        problems.append(f"set $prefix {p}; must appear exactly once")
    if conf.count(p) != 1:
        problems.append(f"{p} appears outside the set $prefix line")
    if re.search(r"try_files|autoindex", conf):
        problems.append("try_files or autoindex is used")
    if not re.search(r"if\s*\(-d\s+\$request_filename\)\s*\{\s*rewrite\s", conf):
        problems.append("no folder redirect")
    targets = re.findall(r"\brewrite\s+\S+\s+(\S+)\s+(?:permanent|redirect);", conf)
    targets += re.findall(r"\breturn\s+30\d\s+(\S+);", conf)
    if not targets:
        problems.append("no redirect found")
    problems += [
        f"redirect target {t} does not start with $prefix$uri"
        for t in targets
        if not t.startswith("$prefix$uri")
    ]
    return problems
