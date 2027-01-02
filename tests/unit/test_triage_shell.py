"""The one shell every triage page is written into (spec 2026-12-batch-triage-shell R1-R6).
Every input is an in-memory fixture; nothing is read from the scope's state."""

from __future__ import annotations

import base64
import html
import json
import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from importlib import resources
from pathlib import Path

import pytest
from fr.triage.components import NAV_BLOCK, PAGES
from fr.triage.fragments import Entry, Resolved
from fr.triage.model import Scope
from fr.triage.origins import OriginsFacts
from fr.triage.records import published_copy
from fr.triage.shell import FONT_FILES, SHELL_CSS, Source, font_faces, page_shell
from fr.triage.snapshot import Snapshot, take_snapshot

from tests.unit.node_dom import DOM, needs_node, run_node
from tests.unit.triage_board_fixtures import busy

HOSTILE = '<b x="1">&</b>'


def _page(**kw: object) -> str:
    args: dict[str, object] = {
        "scope": "owner/repo",
        "present": ("overview", "issues", "history"),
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
    assert '<li class="warn"><b>Warning:</b> a note</li>' in head
    assert '<div class="skew">banner</div>' in head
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


# ---------------------------------------------------------- all seven pages (R1-R3)

AT = datetime(2026, 12, 29, 22, 37, tzinfo=UTC)
KEYS = tuple(p.key for p in PAGES)
RENDERERS = (
    "render.py", "roadmap_render.py", "kanban_render.py", "history.py", "origins.py",
    "architecture.py",
)  # fmt: skip


def _origins_facts(scope: str, collected_at: str = "2026-12-29T22:00:00Z") -> OriginsFacts:
    return OriginsFacts(scope=scope, since="2026-09-01", collected_at=collected_at, issues=[])


def _snapshots() -> list[tuple[datetime, Snapshot]]:
    """Three snapshots, the newest neither first nor last."""
    snap = take_snapshot(*busy(), acceptance=None)
    return [
        (datetime(2026, 12, 28, 9, 0, tzinfo=UTC), snap),
        (datetime(2026, 12, 29, 21, 5, tzinfo=UTC), snap),
        (datetime(2026, 12, 27, 9, 0, tzinfo=UTC), snap),
    ]


def six(
    present: Sequence[str] = KEYS,
    *,
    at: datetime | None = AT,
    collected: str | None = None,
    snapshots: Sequence[tuple[datetime, Snapshot]] | None = None,
) -> dict[str, str]:
    """The seven pages from the shared fixtures, each linking *present*; *collected* replaces
    both facts files' collect time and *snapshots* the ones History reads."""
    from fr.triage.architecture import GENERATED as A
    from fr.triage.architecture import render_architecture
    from fr.triage.definitions import Entry as Recorded
    from fr.triage.definitions import Record, canonical
    from fr.triage.history import GENERATED as H
    from fr.triage.history import render_history
    from fr.triage.kanban import build_board
    from fr.triage.kanban_render import render_board
    from fr.triage.lifecycle import workstreams
    from fr.triage.origins import Origins, render_origins
    from fr.triage.records import forge_records
    from fr.triage.render import render_issues, render_overview
    from fr.triage.roadmap import initiatives
    from fr.triage.roadmap_links import dependencies
    from fr.triage.roadmap_render import render_roadmap

    from tests.unit.test_triage_architecture import _subsystems

    f, jd = busy()
    snaps = _snapshots() if snapshots is None else snapshots
    origins = _origins_facts("Example-Org/Widgets")
    if collected is not None:
        f = f.model_copy(update={"collected_at": collected})
        origins = _origins_facts("Example-Org/Widgets", collected)
    linker, records = forge_records(f, jd, issues_link="issues" in present)
    return {
        "overview": render_overview(f, jd, present=present, rendered_at=at),
        "roadmap": render_roadmap(
            f, jd, found := initiatives(f, jd, {}), {},
            lifecycles=(lc := workstreams(found, f, {})), links=dependencies(found, f, {}, lc),
            present=present, rendered_at=at,
        ),
        "issues": render_issues(f, jd, present=present, rendered_at=at),
        "batches": render_board(
            build_board(f, jd, {}, now=at), scope_args=["--repo", f.scope], rendered_at=at or AT,
            refresh=0, notes=[], present=present, linker=linker, records=records,
        ),
        "origins": render_origins(
            origins, Origins(classified_at=date(2026, 12, 20)), present=present, scope=f.scope,
            rendered_at=at, forge=f, scope_args=["--repo", "Example-Org/Widgets"],
        ),
        "architecture": render_architecture(
            f, jd, subsystems=_subsystems(), measurement=None,
            record=Record((Recorded(
                recorded_at=datetime(2026, 12, 29, 20, tzinfo=UTC),
                definitions=canonical(_subsystems().subsystems),
            ),)),
            resolved=Resolved(order=[Entry(g) for g in A]), present=present, rendered_at=at,
        ),
        "history": render_history(
            f, jd, snapshots=snaps, resolved=Resolved(order=[Entry(g) for g in H]),
            present=present, rendered_at=at,
        ),
    }  # fmt: skip


def _bar(page: str) -> str:
    found = re.findall(r'<div class="topbar">.*?</nav></div></div>', page)
    assert len(found) == 1
    return str(found[0])


@pytest.mark.parametrize("key", KEYS)
def test_every_page_is_written_through_the_shell(key: str) -> None:
    pages = six()
    page = pages[key]
    assert _bar(page).replace(' aria-current="page"', "") == _bar(pages["issues"]).replace(
        ' aria-current="page"', ""
    ), "the same bar on every page, but for the current link"
    assert f'aria-current="page">{page_title(key)}</a>' in _bar(page)
    assert page.count("<h1") == 1 and f"<h1>{page_title(key)}</h1>" in page
    assert f'<p class="goal">{html.escape(page_goal(key))}</p>' in page
    assert len(re.findall(r"<footer\b", page)) == 1
    assert re.search(
        r'<footer class="foot">.*<p>Rendered by <code>fr triage [a-z ]+</code>\.</p></footer>', page
    )
    assert re.search(rf'<body data-scope="[^"]+" data-page="{key}"', page)
    assert f"<style>{font_faces()}{SHELL_CSS}" in page
    assert page.count("<!DOCTYPE html>") == 1


@pytest.mark.parametrize(
    ("scope", "name"),
    [
        (Scope("repo", "Example-Org/Widgets"), "example-org--widgets"),
        (Scope("org", "Example-Org"), "example-org"),
        (Scope.group(["Example-Org/Widgets", "example-org/gears"]),
         "example-org--gears+example-org--widgets"),
    ],
    ids=["repo", "org", "group"],
)  # fmt: skip
def test_origins_names_its_scope_as_every_other_page_does(
    tmp_path: Path, scope: Scope, name: str
) -> None:
    """The origins facts hold the scope's target; the bar and the key its folds are stored
    under hold its name, as the forge facts of the other pages do."""
    from fr.commands.triage_origins_cmd import write_origins
    from fr.triage.origins import write_facts

    assert scope.name == name
    write_facts(tmp_path / "origins-facts.json", _origins_facts(scope.target))
    page = write_origins(scope, tmp_path, now=AT, scope_args=[]).path.read_text(encoding="utf-8")
    assert f'<span class="scope">{name}</span>' in _bar(page)
    assert f'<body data-scope="{name}" data-page="origins"' in page


@pytest.mark.parametrize("name", RENDERERS)
def test_no_renderer_writes_its_own_document(name: str) -> None:
    text = (resources.files("fr.triage") / name).read_text(encoding="utf-8")
    for needle in ("<!DOCTYPE", "<head>", "fonts.googleapis", 'class="mast"'):
        assert needle not in text, f"{name} holds {needle}"


def test_the_published_batches_copy_keeps_a_bar_with_no_links() -> None:
    copy = published_copy(six()["batches"])
    bar = re.search(r'<div class="topbar">.*?</div></div>', copy)
    assert bar is not None and '<span class="scope">' in bar.group(0)
    assert "<a " not in bar.group(0) and "<nav" not in copy


def test_refresh_navs_still_updates_a_page_an_older_fr_wrote(tmp_path: Path) -> None:
    from fr.triage.components import page, refresh_navs

    old = (
        '<!DOCTYPE html>\n<html><body><main><header class="mast"><h1>Issues</h1></header>\n'
        f'<nav class="pages" aria-label="Triage pages"><a href="{page("issues").file}" '
        'aria-current="page">Issues</a></nav><p class="goal">old goal</p>\n</main></body></html>\n'
    )
    (tmp_path / page("issues").file).write_text(old, encoding="utf-8")
    (tmp_path / page("history").file).write_text(six(("issues", "history"))["history"])
    refresh_navs(tmp_path, "history")
    now = (tmp_path / page("issues").file).read_text(encoding="utf-8")
    assert f'<a href="{page("history").file}">History</a>' in now
    assert NAV_BLOCK.sub("", now) == NAV_BLOCK.sub("", old), "nothing around the nav block changes"


def page_title(key: str) -> str:
    from fr.triage.components import page

    return page(key).title


def page_goal(key: str) -> str:
    from fr.triage.components import page

    return page(key).goal


# ------------------------------------------------------------- source dates (R5, R6)

SOURCES = {
    "overview": ["forge facts", "ranking", "rendered"],
    "roadmap": ["forge facts", "chart branch not read", "ranking", "rendered"],
    "issues": ["forge facts", "ranking", "rendered"],
    "batches": ["forge facts", "rendered"],
    "origins": ["defect facts", "classification", "forge facts", "rendered"],
    "architecture": ["forge facts", "code measured", "definitions", "rendered"],
    "history": ["forge facts", "latest snapshot", "rendered"],
}


def _sources(page: str) -> list[str]:
    line = re.search(r'<p class="sources">(.*?)</p>', page)
    assert line is not None
    return re.findall(r'<span class="source">(.*?)(?:<span class="age"></span>)?</span>', line[1])


@pytest.mark.parametrize("key", KEYS)
def test_each_page_names_its_sources_in_order_with_exact_utc_times(key: str) -> None:
    shown = _sources(six()[key])
    assert [s.split(" <time", 1)[0].removesuffix(" never") for s in shown] == SOURCES[key]
    rendered = shown[-1]
    assert rendered == 'rendered <time datetime="2026-12-29T22:37:00Z">2026-12-29 22:37 UTC</time>'
    if key == "origins":
        assert shown[:2] == [
            'defect facts <time datetime="2026-12-29T22:00:00Z">2026-12-29 22:00 UTC</time>',
            'classification <time datetime="2026-12-20">2026-12-20</time>',
        ]
        assert shown[2].startswith('forge facts <time datetime="')
    if key == "architecture":
        assert shown[1:3] == [
            "code measured never",
            'definitions <time datetime="2026-12-29T20:00:00Z">2026-12-29 20:00 UTC</time>',
        ]
    if key == "history":
        assert shown[1] == (
            'latest snapshot <time datetime="2026-12-29T21:05:00Z">2026-12-29 21:05 UTC</time>'
        )


def test_history_with_no_snapshot_says_never() -> None:
    assert _sources(six(snapshots=[])["history"])[1] == "latest snapshot never"


def test_a_ranking_is_a_date_and_a_missing_or_unreadable_time_is_plain_text() -> None:
    from fr.triage.shell import source_html

    ranked = source_html(Source("ranking", date(2026, 12, 29)))
    assert ranked == (
        '<span class="source">ranking <time datetime="2026-12-29">2026-12-29</time>'
        '<span class="age"></span></span>'
    )
    assert source_html(Source("ranking", None)) == '<span class="source">ranking never</span>'
    # an empty time is no time (phase 1 lesson): never `forge facts ` with nothing after it
    empty = source_html(Source("forge facts", ""))
    assert empty == '<span class="source">forge facts never</span>'
    for text in ("yesterday-ish", "2026-12-29T10:00:00"):  # unreadable, and no zone
        assert source_html(Source("forge facts", text)) == (
            f'<span class="source">forge facts {text}</span>'
        )
    aware = datetime(2026, 12, 29, 23, 30, tzinfo=timezone(timedelta(hours=2)))
    assert '<time datetime="2026-12-29T21:30:00Z">2026-12-29 21:30 UTC</time>' in source_html(
        Source("rendered", aware)
    )
    assert "rendered never" in six(at=None)["issues"]


AGE_HARNESS = """
const vm = require("vm");
let now = Date.parse(%s);
const ticks = [];
const times = %s.map((at) => ({ getAttribute: () => at,
  nextElementSibling: { className: "age", textContent: "untouched" } }));
const FakeDate = { parse: Date.parse, now: () => now };
vm.runInNewContext(%s, {
  Date: FakeDate, Math: Math, isNaN: isNaN, Array: Array,
  document: { querySelectorAll: () => times },
  setInterval: (f, ms) => ticks.push([f, ms]),
});
const out = [times.map((t) => t.nextElementSibling.textContent)];
now = Date.parse(%s);
ticks.forEach(([f]) => f());
out.push(times.map((t) => t.nextElementSibling.textContent));
out.push(ticks.map(([, ms]) => ms));
console.log(JSON.stringify(out));
"""


@needs_node
def test_the_age_script_counts_from_a_fixed_clock() -> None:
    from fr.triage.shell import AGE_SCRIPT

    stamps = [
        "2026-12-30T00:00:10Z",  # 20 seconds before
        "2026-12-29T23:45:30Z",  # 15 minutes
        "2026-12-29T21:00:30Z",  # 3 hours
        "2026-12-27T00:00:30Z",  # 3 days
        "2026-12-29",  # a date: one UTC day boundary back
        "2026-12-30",  # a date: today
        "2026-12-30T00:00:50Z",  # 20 seconds ahead: no more than a minute
        "2026-12-30T00:01:30Z",  # a minute ahead
        "2026-12-30T00:05:30Z",  # more than a minute ahead
        "not a time",
    ]
    program = AGE_HARNESS % (
        json.dumps("2026-12-30T00:00:30Z"),
        json.dumps(stamps),
        json.dumps(AGE_SCRIPT),
        json.dumps("2026-12-30T00:20:30Z"),
    )
    first, later, intervals = json.loads(run_node(program))
    assert first == [
        " (20 s ago)", " (15 min ago)", " (3 h ago)", " (3 days ago)", " (1 day ago)",
        " (today)", " (0 s ago)", "", "", "",
    ]  # fmt: skip
    assert later == [
        " (20 min ago)", " (35 min ago)", " (3 h ago)", " (3 days ago)", " (1 day ago)",
        " (today)", " (19 min ago)", " (19 min ago)", " (15 min ago)", "",
    ]  # fmt: skip
    assert intervals == [30000]


# A bar whose nav shows *width* px of six 100 px links, *here* the current one (-1: none); what
# it is scrolled to once `BAR_SCRIPT` ran. `offsetLeft` counts from the page, as in a browser.
BAR_HARNESS = """
function scrolled(width, here) {
  const left = 40;
  const nav = new El("nav", { class: "pages" }, [0, 1, 2, 3, 4, 5].map((i) => {
    const a = new El("a", i === here ? { "aria-current": "page" } : {});
    a.offsetLeft = left + 100 * i; a.offsetWidth = 100;
    return a;
  }));
  Object.assign(nav, { offsetLeft: left, clientWidth: width, scrollWidth: Math.max(600, width),
                       scrollLeft: 0 });
  openPage(new El("body", {}, [new El("div", { class: "topbar" }, [nav])]), %s);
  return nav.scrollLeft;
}
"""


@needs_node
def test_the_bar_script_brings_the_current_link_into_view_and_only_when_it_must() -> None:
    """R3: on a phone the bar shows about two links, and History is the sixth."""
    from fr.triage.shell import BAR_SCRIPT

    run_node(
        DOM
        + BAR_HARNESS % json.dumps(BAR_SCRIPT)
        + """
for (const here of [2, 5]) {
  const x = scrolled(250, here);
  assert.ok(x <= 100 * here && 100 * (here + 1) <= x + 250, here + " is cut off at " + x);
}
assert.strictEqual(scrolled(600, 5), 0, "every link fits");
assert.strictEqual(scrolled(250, -1), 0, "no current link");
"""
    )


# ------------------------------------------------------ review p1-r5, p1-r1, p1-r3, p1-r6, p1-r7


@pytest.mark.parametrize("key", KEYS)
def test_every_page_renders_a_collect_time_it_cannot_read_as_written(key: str) -> None:
    """R5: a time fr cannot read is shown as written. The decision views take the render
    time for "now" (review p1-r5)."""
    page = six(collected="2026-10-02 around noon")[key]
    assert '<span class="source">forge facts 2026-10-02 around noon</span>' in page
    if key == "origins":
        assert '<span class="source">defect facts 2026-10-02 around noon</span>' in page


def test_the_driver_still_refuses_a_collect_time_it_cannot_read() -> None:
    from fr.triage.views import drive_snapshot

    f, jd = busy()
    with pytest.raises(ValueError, match="not an aware timestamp"):
        drive_snapshot(f.model_copy(update={"collected_at": "2026-10-02 around noon"}), jd)


def _rule(css: str, selector: str) -> str:
    found = re.search(rf"(?m)^{re.escape(selector)} \{{([^}}]*)\}}", css)
    assert found is not None, selector
    return found[1]


def test_the_body_switches_off_the_fonts_mark_feature() -> None:
    """Review p1-r1: IBM Plex Sans's `mark` feature sets a backtick after a letter as an accent
    over it; the files stay as shipped and the page turns the feature off."""
    assert 'font-feature-settings: "mark" 0;' in _rule(SHELL_CSS, "body")


def test_masthead_notes_share_the_prose_cap() -> None:
    """Review p1-r3: a note is prose, held to the same line length as a paragraph."""
    capped = re.search(r"(?m)^([^{\n]*\bmain p\b[^{]*)\{[^}]*max-width: (\d+)ch", SHELL_CSS)
    assert capped is not None and "header.mast .notes li" in capped[1]


def test_every_page_styles_the_show_all_control() -> None:
    for key, page in six().items():
        assert "details.show-all > summary {" in page, key


def test_no_page_sizes_a_section_heading_apart_from_the_shell() -> None:
    """Review p1-r6, R4: h2 and h3 take the shell's sizes on every page; a board column's
    title is the only heading sized on its own."""
    from fr.triage import architecture, history, kanban_render, origins, render

    shell = {"h2": "1.15rem", "h3": "1rem"}
    for css in (SHELL_CSS, render.CSS, kanban_render.CSS, history.CSS, origins.CSS,
                architecture.CSS):  # fmt: skip
        for selector, body in re.findall(r"(?m)^([^{}\n]*\bh[23]\b[^{}\n]*)\{([^}]*)\}", css):
            size = re.search(r"font-size: ([^;]+);", body)
            if size is None or selector.strip() == ".col > h2":
                continue
            for tag in set(re.findall(r"\bh[23]\b", selector)):
                assert size[1] == shell[tag], selector


def test_focusing_or_typing_in_a_stuck_bar_does_not_scroll_the_page() -> None:
    """A control of a bar stuck at the window's top lies in the scroll padding that keeps an
    anchor below it: each such bar takes the padding back, or the browser scrolls to it."""
    from fr.triage import architecture, history, kanban_render, origins, render
    from fr.triage.filters import FILTER_CSS

    padding = re.search(r"(?m)^html \{ scroll-padding-top: (calc\(.*\)); \}", SHELL_CSS)
    back = re.search(
        r"(?m)^:is\(([^)]*)\), :is\(\1\) \* \{\s*scroll-margin-top: calc\(-1 \* \((.*)\)\); \}",
        SHELL_CSS,
    )
    assert padding and back and padding[1] == f"calc({back[2]})"
    css = "\n".join(
        (SHELL_CSS, FILTER_CSS, architecture.CSS, history.CSS, kanban_render.CSS, origins.CSS,
         render.CSS)
    )  # fmt: skip
    stuck = set(re.findall(r"(?m)^([^{}\n]+) \{ position: sticky; top:", css))
    assert ".fbar" in stuck and stuck == set(back[1].split(", "))
    assert _rule(FILTER_CSS, "html:has(.fbar-q:focus)").strip() == "scroll-padding-top: 0;"


def test_a_note_is_a_warning_or_information_and_a_text_is_a_warning() -> None:
    """super-fr#2383 R7, R12: a warning is marked in words and in colour, information in the
    muted ink; a page's own text notes stay warnings, with no details."""
    from fr.triage.page_notes import Note

    info = Note("limits", "info", "Limits: fine. No action is needed.", ("a long cause",))
    head = _page(notes=["a note", info])
    assert '<li class="warn"><b>Warning:</b> a note</li>' in head
    assert '<li class="info">Limits: fine. No action is needed.<details id="note-limits"' in head
    warn = _rule(SHELL_CSS, "header.mast .notes .warn")
    # the amber is a bar beside the text, never the text: it reads at full contrast
    assert "border-left: 3px solid var(--sev-2)" in warn and "color: var(--ink)" in warn
    assert "var(--muted)" in _rule(SHELL_CSS, "header.mast .notes .info")
    assert "margin-top" in _rule(SHELL_CSS, "header.mast .notes > li + li"), "notes stay apart"


def test_a_notes_details_open_by_keyboard_and_wrap_a_long_cause() -> None:
    """The details are a native `details`, so its summary opens and closes by keyboard and the
    shell's script remembers it by its id over a reload; a long cause wraps at phone width."""
    from fr.triage.components import FOLD_SCRIPT
    from fr.triage.page_notes import Note

    head = _page(notes=[Note("unread-sessions", "warning", "x", ("y" * 300,))])
    assert '<details id="note-unread-sessions" data-remember><summary>Details</summary>' in head
    assert FOLD_SCRIPT in head and 'hasAttribute("data-remember")' in FOLD_SCRIPT
    assert "overflow-wrap: anywhere" in _rule(SHELL_CSS, "header.mast .notes li")
    assert "cursor: pointer" in _rule(SHELL_CSS, "header.mast .notes summary")


def test_the_current_bar_link_has_the_weight_of_the_others() -> None:
    """Review p1-r7: a bolder current link would push the links after it."""
    assert "font-weight" not in _rule(SHELL_CSS, 'nav.pages a[aria-current="page"]')
