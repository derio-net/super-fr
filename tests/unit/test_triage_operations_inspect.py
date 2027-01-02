"""Batches in the inspector (spec 2027-01-batch-wave-operations R4, R16-R19, R21): each
batch's record with its four tabs, rendered from in-memory boards, and the page's own markup
under node with the address script and the inspector.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from fr.triage import activity, dwell
from fr.triage.components import FOLD_SCRIPT, batch_key
from fr.triage.inspector import ADDRESS_SCRIPT, INSPECT_SCRIPT
from fr.triage.kanban import Board, ColumnView, Gates, build_board
from fr.triage.lanes import LaneVerdict
from fr.triage.operations_render import SCRIPT, render_operations
from fr.triage.records import forge_records

from tests.unit.node_dom import DOM, needs_node, run_node
from tests.unit.triage_board_fixtures import REPO
from tests.unit.triage_kanban_fixtures import HOSTILE, item, world

AT = datetime(2026, 10, 5, 21, 30, tzinfo=UTC)
SCOPE = ["--repo", REPO]


def _world(**kw: object) -> tuple[Board, object, object]:
    f, jd, statuses, _ = world(**kw)  # type: ignore[arg-type]
    return build_board(f, jd, statuses), f, jd  # type: ignore[arg-type]


def _record(seen: activity.Seen | None, bid: str = "r-run") -> activity.Record:
    """The activity record of batch *bid* with its session read as *seen* at `AT`."""
    flight = activity.Flight(
        batch=bid, repo=REPO, issues=(f"{REPO}#1",), forge=activity.Forge(read_at=AT),
        items=(activity.Item(id=item(bid), runner="herdr-core", repo=REPO),),
    )  # fmt: skip
    record, _ = activity.observe(
        activity.Record(), activity.Published((flight,), frozenset({REPO})),
        {item(bid): seen} if seen is not None else {}, AT,
    )  # fmt: skip
    return record


def _page(board: Board, f: object = None, jd: object = None, **kw: object) -> str:
    linker_records = {}
    if f is not None:
        linker, records = forge_records(f, jd, issues_link=False, inspect_batches=True)  # type: ignore[arg-type]
        linker_records = {"linker": linker, "records": records}
    return render_operations(
        board, scope_args=SCOPE, rendered_at=AT, refresh=0, notes=[],
        **linker_records, **kw,  # type: ignore[arg-type]
    )  # fmt: skip


def _template(page: str, key: str) -> str:
    m = re.search(rf'<template data-record="{re.escape(key)}">(.*?)</template>', page, re.S)
    assert m, key
    return m.group(1)


def _panel(record: str, name: str) -> str:
    m = re.search(rf'<section data-tab="{name}"[^>]*>(.*?)</section>', record, re.S)
    assert m, name
    return m.group(1)


# ---------------------------------------------------------------- the record (R17, R19)


def _timed_record() -> activity.Record:
    """Five times apart (p2-r15): r-run's session last read well at 20:40, the record's last
    good read (of r-blocked's session) at 21:10, the record observed at 21:20 when no read
    succeeded; the forge facts are of 2026-10-02 12:00 and the page renders at 21:30."""
    flights = tuple(
        activity.Flight(
            batch=bid, repo=REPO, issues=(f"{REPO}#1",),
            forge=activity.Forge(read_at=AT - timedelta(minutes=60)),
            items=(activity.Item(id=item(bid), runner="herdr-core", repo=REPO),),
        )
        for bid in ("r-run", "r-blocked")
    )  # fmt: skip
    published = activity.Published(flights, frozenset({REPO}))
    seen = activity.Seen(status="working", changed_at=AT - timedelta(minutes=70))
    reads = {item("r-run"): seen, item("r-blocked"): seen}
    record, _ = activity.observe(activity.Record(), published, reads, AT - timedelta(minutes=50))
    record, _ = activity.observe(
        record, published, {item("r-blocked"): seen}, AT - timedelta(minutes=20)
    )
    record, _ = activity.observe(record, published, {}, AT - timedelta(minutes=10))
    return record


def test_a_batch_has_four_panels_each_naming_its_source_and_its_time() -> None:
    board, _, _ = _world()
    record = _timed_record()
    assert (record.read_at, record.observed_at) == (
        AT - timedelta(minutes=20), AT - timedelta(minutes=10)
    )  # fmt: skip
    kept = dwell.Entry(column="waiting", column_since=AT - timedelta(minutes=90),
                       column_first_seen=False, wait="dependency",
                       wait_since=AT - timedelta(minutes=80), wait_first_seen=False)  # fmt: skip
    page = _page(board, record=record, dwell=dwell.Ledger(batches={"w-wait": kept}))
    rec = _template(page, "batch:r-run")
    names = re.findall(r'<section data-tab="([a-z]+)" data-label="([A-Za-z]+)">', rec)
    assert names == [
        ("summary", "Summary"), ("session", "Session"), ("ci", "CI"), ("timeline", "Timeline"),
    ]  # fmt: skip
    summary = _panel(rec, "summary")
    for name in ("Stage", "Now", "Waits for", "Issues", "Wave", "After", "Gates", "Rationale",
                 "Next action"):  # fmt: skip
        assert f"<dt>{name}</dt>" in summary, name
    assert _sources(summary) == (
        "Read from the forge facts of 2026-10-02 12:00 UTC and the activity record of "
        "2026-10-05 21:10 UTC."
    ), "the record's last good read, never its last observation or the render"
    session = _panel(rec, "session")
    assert "<dt>Status</dt><dd>working</dd>" in session
    assert "<dt>Last read</dt><dd>2026-10-05 20:40 UTC</dd>" in session
    assert "<dt>Reads fail since</dt><dd>2026-10-05 21:10 UTC</dd>" in session
    assert "<dt>Runner</dt><dd>herdr-core</dd>" in session
    assert _sources(session) == "Read from the session reads of 2026-10-05 20:40 UTC."
    assert _sources(_panel(rec, "ci")) == "Read from the forge facts of 2026-10-02 12:00 UTC."
    assert _sources(_panel(rec, "timeline")) == (
        "Read from the recorded events of 2026-10-01 10:00 UTC."
    )
    waiting = _panel(_template(page, "batch:w-wait"), "summary")
    assert _sources(waiting) == (
        "Read from the forge facts of 2026-10-02 12:00 UTC and the dwell ledger of "
        "2026-10-05 21:30 UTC."
    ), "the ledger the page observed as it rendered, for the row it dated"


def _sources(panel: str) -> str:
    m = re.search(r'<p class="record-src">(.*?)</p>', panel)
    return m.group(1) if m else ""


def test_each_tab_names_only_the_sources_it_used_and_says_a_read_that_failed() -> None:
    """p2-r7: a read that failed or never happened is said, never dated by the render; the
    activity record is named only for a batch it holds, the dwell ledger only when it dated
    the row, the recorded events only when there are some."""
    board, _, _ = _world()
    unread = _page(board, record=_record(None), dwell=dwell.Ledger())
    rec = _template(unread, "batch:r-run")
    assert "activity record" not in _sources(_panel(rec, "summary"))
    assert "The activity record holds no good read of a session." in _panel(rec, "summary")
    assert "No session read." in _panel(rec, "session")
    assert "session reads" not in _sources(_panel(rec, "session"))
    records = "".join(re.findall(r"<template data-record=.*?</template>", unread, re.S))
    assert "dwell ledger" not in records, "no batch has a ledger entry"
    held = _page(board, record=_record(activity.Seen(status="working")))
    closed = _template(held, "batch:c-none")
    assert _sources(_panel(closed, "summary")) == (
        "Read from the forge facts of 2026-10-02 12:00 UTC."
    )
    assert _sources(_panel(closed, "session")) == ""
    plain = _page(board)
    never = _panel(_template(plain, "batch:p-queued"), "session")
    assert "Not dispatched: no session yet." in never and _sources(never) == ""
    assert "No events yet." not in _template(plain, "batch:p-queued")
    assert _sources(_panel(_template(plain, "batch:p-queued"), "timeline")) == ""
    failed = _panel(_template(plain, "batch:o-ready"), "session")
    assert "This page could not read its session." in failed and _sources(failed) == ""
    read = _panel(_template(plain, "batch:r-run"), "session")
    assert _sources(read) == "Read from the session reads of 2026-10-05 21:30 UTC.", "this page's"


def _said(summary: str, name: str) -> str:
    m = re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", summary, re.S)
    assert m, name
    return m.group(1)


def test_summary_gives_the_next_action_of_whom_the_batch_waits_for() -> None:
    """p2-r8: the next action comes with the party, a question's and a gate's too; it is
    never `none` for a batch that waits for you, nor a status hint."""
    f, jd, statuses, _ = world()
    board = build_board(f, jd, statuses)  # type: ignore[arg-type]
    question = activity.Seen(status="blocked", reason="question", changed_at=AT)
    page = _page(board, record=_record(question, "r-blocked"))
    wanted = {
        "r-blocked": ("you", "answer it in its session"),
        "r-run": ("the agent", "nothing for you to do: the agent works on it"),
        "w-wait": ("other batches: p-queued", "waits for p-queued (it is proposed)"),
        "p-queued": ("the driver", "nothing for you to do: the driver acts next"),
    }
    for bid, (party, action) in wanted.items():
        summary = _panel(_template(page, f"batch:{bid}"), "summary")
        assert _said(summary, "Waits for").startswith(html.escape(party)), bid
        assert _said(summary, "Next action") == html.escape(action), bid
    ready = _panel(_template(page, "batch:o-ready"), "summary")
    verdict = board.card("o-ready").readiness
    assert verdict is not None and _said(ready, "Waits for") == "you · unknown"
    assert f"{html.escape(verdict.facts.next_action)}</a>" in _said(ready, "Next action")
    reason = "PR #22 is delivered: approve it"
    delivered = replace(board.card("o-ready"), delivered=True,
                        lane=LaneVerdict("needs-reviewer", reason))  # fmt: skip
    one = Board(board.scope, board.collected_at, (ColumnView("done", "Done", (delivered,)),))
    review = _panel(_template(_page(one), "batch:o-ready"), "summary")
    assert _said(review, "Waits for").startswith("you · reviewer")
    linked = rf'<a href="https://github.com/{REPO}/pull/22"[^>]*>{reason}</a>'
    assert re.fullmatch(linked, _said(review, "Next action")), "a review links its PR"
    command = "merged, held by gate:tester (`fr gate pass --pr 12 --gate tester`)"
    gated = replace(board.card("c-none"), gates=Gates(LaneVerdict("needs-tester", command),
                                                      ("tester",), ()))  # fmt: skip
    one = Board(board.scope, board.collected_at, (ColumnView("done", "Done", (gated,)),))
    summary = _panel(_template(_page(one), "batch:c-none"), "summary")
    assert _said(summary, "Waits for").startswith("you · tester")
    assert _said(summary, "Next action") == html.escape(command)


def test_the_session_panel_names_the_place_a_person_reads_and_the_command_that_reaches_it() -> None:
    board, _, _ = _world()
    seen = activity.Seen(status="blocked", reason="question", changed_at=AT, handle="t1",
                         where="drive-wave-1 / <b>r-run</b>", reach="hc attach t1")  # fmt: skip
    session = _panel(_template(_page(board, record=_record(seen)), "batch:r-run"), "session")
    assert "<dt>Read it at</dt><dd>tab “drive-wave-1 / &lt;b&gt;r-run&lt;/b&gt;”</dd>" in session
    assert '<dt>Reach it</dt><dd><code class="cmd">hc attach t1</code></dd>' in session
    assert "<b>r-run</b>" not in session


def test_the_session_panel_holds_the_close_out_session_and_the_command_that_focuses_it() -> None:
    """R17, R19: with no record here, both sessions this page read are in the tab, each with its
    role, status and focus command."""
    board, _, _ = _world()
    session = _panel(_template(_page(board), "batch:c-session"), "session")
    roles = re.findall(r"<dt>Role</dt><dd>([a-z]+)</dd><dt>Status</dt><dd>([a-z]+)</dd>", session)
    assert roles == [("batch", "done"), ("closeout", "idle")]
    commands = re.findall(r'Focus it: <code class="cmd">([^<]*)</code>', session)
    assert [" --closeout" in c for c in commands] == [False, True]
    assert all("c-session" in c for c in commands)


def test_what_the_page_does_not_hold_is_said() -> None:
    board, _, _ = _world()
    page = _page(board)
    running = _template(page, "batch:r-run")
    assert "No record of this batch&#x27;s sessions on this host." in _panel(running, "session")
    assert "No PR yet." in _panel(running, "ci") and "PR CI: no PR yet" in running
    assert "<li>queue CI: no PR yet</li>" in _panel(running, "ci")
    merged = _panel(_template(page, "batch:c-none"), "ci")
    assert "<li>PR CI: #12 merged</li><li>queue CI: none, the PR is not open</li>" in merged
    assert "Not dispatched: no session yet." in _panel(_template(page, "batch:p-queued"), "session")
    unread = _page(board, record=_record(None))
    assert "No session read." in _panel(_template(unread, "batch:r-run"), "session")
    red = _panel(_template(page, "batch:o-red"), "ci")
    assert "PR CI" in red and "1 passed, 2 failed, 0 running" in red
    card = board.card("o-draft")
    assert card.pr is not None
    unread_checks = replace(card, pr=replace(card.pr, checks=None))
    one = Board(
        board.scope, board.collected_at, (ColumnView("pr-open", "PR open", (unread_checks,)),)
    )
    assert "PR CI" in (ci := _panel(_template(_page(one), "batch:o-draft"), "ci"))
    assert "checks not read" in ci


def test_the_record_does_not_write_twice_what_its_card_holds() -> None:
    """p2-r11: the verdict's facts, the PR and the timeline are the card's; the record holds
    only the places the inspector fills from it."""
    board, _, _ = _world()
    page = _page(board)
    rec = _template(page, "batch:o-red")
    for held in ("<dt>Checks</dt>", "<dt>Delivered</dt>", "<ol>", "<h4>Pull request</h4>"):
        assert held not in rec, held
    card = re.search(r'<details class="card[^"]*" id="card-o-red".*?</details>', page, re.S)
    assert card
    for part in ("readiness", "pr", "timeline"):
        assert f'<div data-from="card-o-red" data-part="{part}"></div>' in rec, part
        assert f'<div data-part="{part}">' in card.group(0), part


def test_a_blocked_cloud_sessions_words_stay_on_its_card_alone() -> None:
    """R19: the runner's hint is on the Kanban card as today, never in Flow or the record."""
    f, jd, statuses, _ = world()
    words = "approve the push to origin"
    board = build_board(f, jd, statuses, notes={item("r-blocked"): words})  # type: ignore[arg-type]
    page = _page(board)
    card = re.search(r'<details class="card[^"]*" id="card-r-blocked".*?</details>', page, re.S)
    assert card and words in card.group(0)
    flow = page[page.index('id="flow"') : page.index('id="kanban"')]
    assert words not in flow and words not in _template(page, "batch:r-blocked")
    assert "needs you: session blocked" in _template(page, "batch:r-blocked")


def test_text_from_the_record_and_the_facts_is_escaped_in_the_record() -> None:
    board, _, _ = _world(hostile=True)
    rec = _template(_page(board), "batch:r-run")
    assert HOSTILE not in rec and "&lt;script&gt;alert(1)&lt;/script&gt;" in rec


def test_batch_and_issue_keys_never_meet() -> None:
    board, f, jd = _world()
    page = _page(board, f, jd)
    keys = re.findall(r'<template data-record="([^"]+)">', page)
    batches = [k for k in keys if k.startswith("batch:")]
    issues = [k for k in keys if not k.startswith("batch:")]
    assert batches and issues
    assert all("#" not in k for k in batches) and all("#" in k and ":" not in k for k in issues)
    assert batch_key("Mixed-Case") == "batch:mixed-case"


def test_only_operations_embeds_batches_and_marks_the_batch_an_issue_names() -> None:
    board, f, jd = _world()
    _, plain = forge_records(f, jd, issues_link=False)  # type: ignore[arg-type]
    assert 'data-inspect="batch:' not in (plain.record("widgets#1") or "")
    linker, records = forge_records(f, jd, issues_link=False, inspect_batches=True)  # type: ignore[arg-type]
    assert ">p-queued</a>" in (records.record("widgets#1") or "")
    assert 'data-inspect="batch:p-queued"' in (records.record("widgets#1") or "")
    page = _page(board, f, jd)
    assert '<template data-record="batch:p-queued">' in page


def test_flow_names_and_card_links_open_the_batch_and_are_links_to_its_card() -> None:
    board, _, _ = _world()
    page = _page(board)
    assert '<a class="name" href="#card-r-run" data-inspect="batch:r-run">r-run</a>' in page
    card = re.search(r'<details class="card[^"]*" id="card-r-run".*?</summary>', page, re.S)
    assert card and (
        '<a class="card-inspect" href="#card-r-run" data-inspect="batch:r-run" hidden>inspect</a>'
    ) in card.group(0)


def test_the_record_renders_the_same_bytes_and_reads_no_clock() -> None:
    board, _, _ = _world()
    rec = _record(activity.Seen(status="idle"))
    assert _page(board, record=rec) == _page(board, record=rec)


# ------------------------------------------------------------------ under node (R16, R18)

_BODY = re.compile(r"<body[^>]*>(.*?)<script>", re.S)


def _markup(page: str) -> str:
    """The body's markup the renderers write, before the first script."""
    m = _BODY.search(page)
    assert m
    return m.group(1)


PAGE = """
const SCRIPT = %s;
const MARKUP = %s;
function memory() {
  const data = {};
  return { data: data, getItem: (k) => (k in data ? data[k] : null),
           setItem: (k, v) => { data[k] = String(v); } };
}
function load(opts) {
  opts = opts || {};
  const body = new El("body", { "data-scope": "o/r", "data-page": opts.page || "operations" },
    fromHtml(MARKUP));
  const p = openPage(body, SCRIPT, Object.assign({ storage: memory(), height: 1600 }, opts));
  p.panel = () => body.querySelector("aside.inspector");
  p.shows = () => {
    const t = p.panel().hidden ? null : p.panel().querySelector(".record-title");
    return t ? t.textContent : "";
  };
  p.tabs = () => p.panel().querySelectorAll('[role="tab"]');
  p.tab = () => p.tabs().find((t) => t.getAttribute("aria-selected") === "true").textContent;
  p.link = (sel) => body.querySelector(sel);
  return p;
}
"""


def _node(page: str, scenario: str) -> None:
    script = ADDRESS_SCRIPT + SCRIPT + FOLD_SCRIPT + INSPECT_SCRIPT
    run_node(DOM + PAGE % (json.dumps(script), json.dumps(_markup(page))) + scenario)


@needs_node
def test_a_batch_opens_from_flow_from_its_card_and_from_an_issues_record() -> None:
    board, f, jd = _world()
    _node(
        _page(board, f, jd),
        """
const p = load();
const name = p.link('a.name[data-inspect="batch:r-run"]');
let e = p.click(name);
assert.ok(e.defaultPrevented, "a plain activation opens it");
assert.strictEqual(p.shows(), "batch r-run");
assert.deepStrictEqual(p.tabs().map((t) => t.textContent), ["Summary", "Session", "CI",
  "Timeline"]);
assert.strictEqual(p.location.hash, "#inspect=batch%3Ar-run&tab=summary");
assert.ok(!p.click(name, { metaKey: true }).defaultPrevented, "a modified one is the browser's");
const card = p.link('a.card-inspect[data-inspect="batch:o-red"]');
assert.strictEqual(card.hidden, false, "the page's script shows the card's link");
p.click(card);
assert.strictEqual(p.shows(), "batch o-red");
p.click(p.link('a[data-inspect="widgets#1"]'));
const named = p.panel().querySelector('a[data-inspect="batch:p-queued"]');
assert.ok(named, "the issue's record names its batch, marked");
p.click(named);
assert.strictEqual(p.shows(), "batch p-queued");
assert.strictEqual(p.panel().getAttribute("aria-label"), "Item inspector");
""",
    )


@needs_node
def test_the_ci_and_timeline_tabs_say_what_the_card_says_but_whose_move() -> None:
    """p2-r11: the inspector builds the CI facts, the PR and the timeline from the card, in its
    words, without the card's "Whose move", "Next action" and "Command" (Summary has the one
    party and the one action), and adds no id to the document."""
    board, _, _ = _world()
    _node(
        _page(board),
        """
const p = load();
const card = p.document.getElementById("card-o-red");
const text = (n) => n.textContent.replace(/\\s+/g, " ").trim();
p.click(p.link('a.card-inspect[data-inspect="batch:o-red"]'));
const panels = p.panel().querySelectorAll('[role="tabpanel"]');
const ci = panels[2], timeline = panels[3];
const said = (root) => root.querySelectorAll("dt").map((dt) => dt.textContent);
const ANSWERED = ["Whose move", "Next action", "Command"];
assert.ok(said(card).indexOf("Whose move") >= 0, "the card says whose move");
assert.ok(said(card).indexOf("Next action") >= 0, "and its verdict's next action");
assert.deepStrictEqual(said(ci), said(card.querySelector('[data-part="readiness"]'))
  .filter((n) => ANSWERED.indexOf(n) < 0).concat(said(card.querySelector('[data-part="pr"]'))));
for (const part of ["readiness", "pr"]) {
  const dds = card.querySelector('[data-part="' + part + '"]').querySelectorAll("dd")
    .map(text).filter((v, i, all) =>
      ANSWERED.indexOf(said(card.querySelector('[data-part="' + part + '"]'))[i]) < 0);
  dds.forEach((v) => assert.ok(text(ci).indexOf(v) >= 0, part + ": " + v));
}
assert.ok(text(timeline).indexOf(text(card.querySelector('[data-part="timeline"]'))) >= 0);
assert.ok(text(card.querySelector('[data-part="timeline"]')).length > 0);
assert.deepStrictEqual(p.panel().querySelectorAll("[id]").map((n) => n.getAttribute("id"))
  .filter((id) => id.indexOf("insp-") !== 0), [], "no id of the card is copied");
assert.ok(p.panel().querySelectorAll("[data-part]").every((n) => n.getAttribute("data-from")),
  "only the places filled are marked, never what fills them");
""",
    )


@needs_node
def test_j_and_k_walk_the_batches_and_issues_flow_shows() -> None:
    board, f, jd = _world()
    _node(
        _page(board, f, jd),
        """
const p = load();
const keys = () => p.document.body.querySelector("section#flow")
  .querySelectorAll("a[data-inspect]").filter((a) => a.checkVisibility())
  .map((a) => a.getAttribute("data-inspect"));
const order = keys().filter((k, i, all) => i === 0 || all[i - 1] !== k);
assert.ok(order.some((k) => k.indexOf("batch:") === 0) && order.some((k) => k.indexOf("#") > 0));
p.click(p.link('a[data-inspect="' + order[0] + '"]'));
const walked = [order[0]];
for (let i = 1; i < order.length; i += 1) {
  p.key(p.document.body, "j");
  walked.push(/inspect=([^&]*)/.exec(p.location.hash)[1].replace("%3A", ":").replace("%23", "#"));
}
assert.deepStrictEqual(walked, order);
p.key(p.document.body, "k");
assert.ok(p.location.hash.indexOf(encodeURIComponent(order[order.length - 2])) >= 0);
""",
    )


@needs_node
def test_the_tabs_by_mouse_and_by_arrow_keys_home_and_end() -> None:
    board, _, _ = _world()
    _node(
        _page(board),
        """
const p = load();
p.click(p.link('a.name[data-inspect="r-run"], a.name[data-inspect="batch:r-run"]'));
p.click(p.tabs()[2]);
assert.strictEqual(p.tab(), "CI");
assert.ok(/tab=ci/.test(p.location.hash));
const panels = p.panel().querySelectorAll('[role="tabpanel"]');
assert.deepStrictEqual(panels.map((x) => x.hidden), [true, true, false, true]);
assert.strictEqual(p.tabs()[2].getAttribute("tabindex"), "0");
p.key(p.tabs()[2], "ArrowRight");
assert.strictEqual(p.tab(), "Timeline");
p.key(p.tabs()[3], "ArrowRight");
assert.strictEqual(p.tab(), "Summary", "the arrows wrap");
p.key(p.tabs()[0], "ArrowLeft");
assert.strictEqual(p.tab(), "Timeline");
p.key(p.tabs()[3], "Home");
assert.strictEqual(p.tab(), "Summary");
p.key(p.tabs()[0], "End");
assert.strictEqual(p.tab(), "Timeline");
assert.ok(/tab=timeline/.test(p.location.hash));
""",
    )


@needs_node
def test_a_batch_the_page_does_not_hold_links_to_operations_and_an_issue_to_issues() -> None:
    nav = (
        '<div class="topbar"><div class="topbar-in"><nav class="pages">'
        '<a href="issues.html">Issues</a><a href="operations.html">Operations</a></nav></div>'
        '</div><main><a href="https://forge/k" data-inspect="k#1">k</a></main>'
        '<template data-record="k#1"><div class="detail record">'
        '<h2 class="record-title">k</h2></div></template>'
    )
    run_node(
        DOM
        + PAGE % (json.dumps(ADDRESS_SCRIPT + INSPECT_SCRIPT), json.dumps(nav))
        + """
const p = load({ page: "overview", hash: "#inspect=batch%3Agone" });
const a = p.panel().querySelector(".insp-body a");
assert.strictEqual(a.textContent, "Look for it on the Operations page");
assert.strictEqual(a.getAttribute("href"), "operations.html#inspect=batch%3Agone");
assert.ok(!/tab=/.test(p.location.hash), "nothing shown has tabs");
const q = load({ page: "overview", hash: "#inspect=k%231" });
assert.strictEqual(q.shows(), "k");
assert.ok(!q.panel().querySelector('[role="tab"]'), "an issue has no tabs");
assert.strictEqual(q.panel().getAttribute("aria-label"), "Issue inspector", "its words stay");
q.click(q.document.body.querySelector("button.insp-close"));
q.settle();
q.click(q.document.body.querySelector('main a[data-inspect="k#1"]'));
assert.strictEqual(q.location.hash, "#inspect=k%231", "an issue's address carries no tab");
"""
    )


def test_the_scripts_stay_constants() -> None:
    """R24: the record adds no script; the page's scripts are the module constants."""
    board, f, jd = _world(hostile=True)
    page = _page(board, f, jd)
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(scripts) == 3 and all("alert(" not in s for s in scripts)
    assert html.unescape(HOSTILE) not in page
