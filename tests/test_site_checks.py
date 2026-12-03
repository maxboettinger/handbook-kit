"""Tests for handbook_kit.site_checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from handbook_kit import site_checks as sc
from handbook_kit.errors import HandbookError


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_html_requests() -> None:
    html = (
        '<link rel="stylesheet" href="https://cdn.example.test/a.css">'
        '<img src="b.png"><a href="https://x.example.test/">x</a>'
    )
    assert sc.html_requests(html) == ["https://cdn.example.test/a.css", "b.png"]


def test_a_href_is_not_a_request() -> None:
    assert sc.html_requests('<a href="https://x.example.test/p">x</a>') == []


def test_srcset_entries() -> None:
    html = '<img srcset="a.png 1x, https://cdn.example.test/b.png 2x">'
    assert sc.html_requests(html) == ["a.png", "https://cdn.example.test/b.png"]


def test_attribute_without_value() -> None:
    assert sc.html_requests('<script async src="a.js"></script>') == ["a.js"]


def test_inline_style_and_script() -> None:
    html = (
        '<style>@import "https://f.example.test/x.css";</style>'
        '<script>load("https://cdn.example.test/m.js")</script>'
    )
    assert sc.html_requests(html) == [
        "https://f.example.test/x.css",
        "https://cdn.example.test/m.js",
    ]


def test_style_attribute() -> None:
    html = '<div style="background:url(https://f.example.test/i.png)"></div>'
    assert sc.html_requests(html) == ["https://f.example.test/i.png"]


def test_css_urls() -> None:
    css = "url('a.woff2') url(https://f.example.test/b.css)"
    assert sc.css_urls(css) == ["a.woff2", "https://f.example.test/b.css"]


def test_script_assets() -> None:
    assert sc.script_assets('"//cdn.example.test/x/y.mjs"') == ["//cdn.example.test/x/y.mjs"]
    assert sc.script_assets('"https://example.test/page"') == []


def test_is_remote() -> None:
    assert not sc.is_remote("https://docs.example.test/kit/a.js", "docs.example.test")
    assert sc.is_remote("//cdn.example.test/a.js", "docs.example.test")
    assert not sc.is_remote("data:image/png;base64,x", "docs.example.test")


def test_host_with_port_is_remote() -> None:
    assert sc.is_remote("https://docs.example.test:8443/a.js", "docs.example.test")


def test_remote_requests(tmp_path: Path) -> None:
    _write(tmp_path, "index.html", '<link rel="stylesheet" href="assets/a.css">')
    _write(tmp_path, "assets/a.css", "@font-face{src:url(https://f.example.test/f.woff2)}")
    assert sc.remote_requests(tmp_path, "docs.example.test") == {
        "https://f.example.test/f.woff2": "assets/a.css"
    }


def test_prefix_problems() -> None:
    assert sc.prefix_problems('<a href="/other/">x</a>', "/kit/", "docs.example.test") == [
        "a href=/other/ is outside /kit/"
    ]
    assert sc.prefix_problems('<a href="https://x.example.test/">x</a>', "/kit/", "h.test") == []
    assert sc.prefix_problems('<a href="mailto:a@example.test">x</a>', "/kit/", "h.test") == []
    assert sc.prefix_problems('<a href="#top">x</a>', "/kit/", "h.test") == []
    assert sc.prefix_problems('<img src="/kit/a.png">', "/kit/", "h.test") == []


def test_broken_links(tmp_path: Path) -> None:
    _write(tmp_path, "index.html", '<a href="guide/">g</a><a href="/kit/missing.html">m</a>')
    _write(tmp_path, "guide/index.html", "<p>ok</p>")
    assert sc.broken_links(tmp_path, "/kit/") == ["index.html: broken link /kit/missing.html"]


def test_prefix_without_trailing_slash(tmp_path: Path) -> None:
    html = '<a href="/kitchen/">k</a><a href="/kit/">h</a>'
    _write(tmp_path, "index.html", html)
    assert sc.prefix_problems(html, "/kit", "h.test") == ["a href=/kitchen/ is outside /kit/"]
    assert sc.broken_links(tmp_path, "/kit") == ["index.html: link outside /kit/: /kitchen/"]


def test_broken_links_strip_query_and_fragment(tmp_path: Path) -> None:
    _write(tmp_path, "index.html", '<a href="/kit/guide/?q=1#top">g</a>')
    _write(tmp_path, "guide/index.html", "<p>ok</p>")
    assert sc.broken_links(tmp_path, "/kit/") == []


def test_broken_links_outside_prefix(tmp_path: Path) -> None:
    _write(tmp_path, "index.html", '<a href="/other/x.html">o</a>')
    assert sc.broken_links(tmp_path, "/kit/") == ["index.html: link outside /kit/: /other/x.html"]


CLEAN = (
    "absolute_redirect off;\n"
    "set $prefix /kit;\n"
    "if (-d $request_filename) { rewrite ^(.*[^/])$ $prefix$uri/ permanent; }\n"
)


def test_redirect_problems_clean() -> None:
    assert sc.redirect_problems(CLEAN, "/kit/") == []


def test_redirect_problems_each_message() -> None:
    def probs(conf: str) -> list[str]:
        return sc.redirect_problems(conf, "/kit/")

    assert "absolute_redirect off; is missing" in probs(CLEAN.replace("absolute_redirect off;", ""))
    assert "set $prefix /kit; must appear exactly once" in probs(CLEAN + "set $prefix /kit;\n")
    assert "/kit appears outside the set $prefix line" in probs(CLEAN + "# x\nlocation /kit {}\n")
    assert "try_files or autoindex is used" in probs(CLEAN + "autoindex on;\n")
    assert "no folder redirect" in probs(CLEAN.replace("-d", "-f"))
    assert "no redirect found" in probs("absolute_redirect off;\nset $prefix /kit;\n")
    assert "redirect target /x/ does not start with $prefix$uri" in probs(
        CLEAN + "return 301 /x/;\n"
    )


def test_missing_build_dir_is_an_error(tmp_path: Path) -> None:
    missing = tmp_path / "nope"
    with pytest.raises(HandbookError, match="nope"):
        sc.remote_requests(missing, "docs.example.test")
    with pytest.raises(HandbookError, match="nope"):
        sc.broken_links(missing, "/kit/")


def test_non_utf8_file_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "bad.html").write_bytes(b"\xff\xfe\xfa")
    with pytest.raises(HandbookError, match=r"bad\.html"):
        sc.remote_requests(tmp_path, "docs.example.test")
    with pytest.raises(HandbookError, match=r"bad\.html"):
        sc.broken_links(tmp_path, "/kit/")


def test_malformed_url_is_an_error(tmp_path: Path) -> None:
    html = '<a href="http://[broken">x</a>'
    _write(tmp_path, "index.html", html)
    with pytest.raises(HandbookError, match=r"http://\[broken"):
        sc.broken_links(tmp_path, "/kit/")
    with pytest.raises(HandbookError, match=r"http://\[broken"):
        sc.prefix_problems(html, "/kit/", "docs.example.test")


def test_broken_links_percent_decoded(tmp_path: Path) -> None:
    _write(tmp_path, "index.html", '<a href="my%20page.html">a</a><a href="/kit/%C3%BC/">b</a>')
    _write(tmp_path, "my page.html", "<p>ok</p>")
    _write(tmp_path, "ü/index.html", "<p>ok</p>")
    assert sc.broken_links(tmp_path, "/kit/") == []


def test_broken_links_never_resolve_outside_build(tmp_path: Path) -> None:
    build = tmp_path / "build"
    _write(tmp_path, "secret.html", "<p>not part of the site</p>")
    outside = (tmp_path / "secret.html").as_posix()
    encoded = outside.replace("/", "%2F")
    urls = ["../secret.html", "/kit/../secret.html", f"/kit/{outside}", encoded]
    _write(build, "index.html", "".join(f'<a href="{url}">x</a>' for url in urls))
    assert sc.broken_links(build, "/kit/") == [f"index.html: broken link {url}" for url in urls]
