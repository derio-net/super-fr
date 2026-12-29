"""The one shell every triage page is written into (spec 2026-12-batch-triage-shell R1-R6).
Every input is an in-memory fixture; nothing is read from the scope's state."""

from __future__ import annotations

import base64
import re
from importlib import resources

from fr.triage.components import NAV_BLOCK
from fr.triage.shell import FONT_FILES, SHELL_CSS, Source, font_faces, page_shell

HOSTILE = '<b x="1">&</b>'


def _page(**kw: object) -> str:
    args: dict[str, object] = {
        "scope": "owner/repo",
        "present": ("backlog", "issues", "history"),
        "sources": [Source("forge facts", "2026-12-29T22:33:07Z"), Source("ranking", None)],
        "command": "fr triage history render",
        "body": '<section id="s"><h2>Body</h2><p>text</p></section>',
        "counts": [("open", 3)],
        "notes": ["a note"],
        "banner": '<div class="skew">banner</div>',
    }
    args.update(kw)
    return page_shell("history", **args)  # type: ignore[arg-type]


def test_one_document_bar_masthead_body_footer_in_that_order() -> None:
    page = _page()
    assert page.count("<!DOCTYPE html>") == 1 and page.count("<html") == 1
    assert page.count("<head>") == 1 and page.count("<body") == 1
    bar = page.index('<div class="topbar">')
    scope = page.index('<span class="scope">owner/repo</span>')
    nav = page.index('<nav class="pages"')
    mast = page.index('<header class="mast">')
    body = page.index('<section id="s">')
    footer = page.index('<footer class="foot">')
    assert bar < scope < nav < mast < body < footer
    assert len(NAV_BLOCK.findall(page)) == 1, "the nav stays the one-line block"
    head = page[mast:body]
    assert "<h1>History</h1>" in head and '<p class="goal">How did we get here?</p>' in head
    assert '<p class="sources">' in head and '<span class="count"><b>3</b> open</span>' in head
    assert "<li>a note</li>" in head and '<div class="skew">banner</div>' in head
    assert "Rendered by <code>fr triage history render</code>" in page[footer:]
    assert re.search(r'<body data-scope="owner/repo" data-page="history">', page)


def test_every_callers_text_is_escaped() -> None:
    page = _page(
        scope=HOSTILE,
        sources=[Source(HOSTILE, HOSTILE)],
        command=HOSTILE,
        counts=[(HOSTILE, 1)],
        notes=[HOSTILE],
        attrs={"data-x": HOSTILE},
    )
    assert HOSTILE not in page
    assert page.count("&lt;b x=&quot;1&quot;&gt;&amp;&lt;/b&gt;") >= 6


def test_same_inputs_same_bytes() -> None:
    assert _page() == _page()


def test_five_font_faces_embed_the_shipped_files_and_the_licence_ships_beside_them() -> None:
    folder = resources.files("fr.triage").joinpath("fonts")
    urls = re.findall(r"url\(data:font/woff2;base64,([A-Za-z0-9+/=]+)\)", font_faces())
    assert len(urls) == 5 == font_faces().count("@font-face")
    for (family, weight, name), data in zip(FONT_FILES, urls, strict=True):
        assert base64.b64decode(data) == folder.joinpath(name).read_bytes(), name
        assert f'font-family: "{family}"; font-style: normal; font-weight: {weight};' in (
            font_faces()
        )
    assert {(f, w) for f, w, _ in FONT_FILES} == {
        ("IBM Plex Sans", 400), ("IBM Plex Sans", 500), ("IBM Plex Sans", 600),
        ("IBM Plex Mono", 400), ("IBM Plex Mono", 500),
    }  # fmt: skip
    assert "SIL OPEN FONT LICENSE" in folder.joinpath("LICENSE.txt").read_text(encoding="utf-8")
    page = _page()
    assert font_faces() in page and SHELL_CSS in page


def test_nothing_in_the_document_loads_from_the_network() -> None:
    page = _page()
    assert "<link" not in page and "@import" not in page
    assert not re.search(r"\ssrc\s*=", page), "no element names a source"
    assert all(u.startswith("data:") for u in re.findall(r"url\(([^)]*)\)", page))
    assert "googleapis" not in page and "http://" not in page and "https://" not in page
