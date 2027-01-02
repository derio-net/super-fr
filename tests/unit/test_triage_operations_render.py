"""The Operations page (spec 2027-01-batch-wave-operations R3, R4, R7-R9, R21-R24): Flow, the
Kanban beside it and the view control, rendered from in-memory boards and run under node.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from fr.triage.components import FOLD_SCRIPT
from fr.triage.inspector import ADDRESS_SCRIPT
from fr.triage.kanban import Board, Card, ColumnView, QueueEntry, build_board
from fr.triage.kanban_render import SCRIPT as KANBAN_SCRIPT
from fr.triage.lanes import LaneVerdict
from fr.triage.operations_render import SCRIPT, VIEW_SCRIPT, commit_checks, render_operations

from tests.unit.node_dom import DOM, needs_node, run_node
from tests.unit.triage_board_fixtures import DELIVERED, batch, dispatch, facts, issue, j, judgements
from tests.unit.triage_board_fixtures import pr as pr_
from tests.unit.triage_kanban_fixtures import HOSTILE, world

AT = datetime(2026, 10, 5, 21, 30, tzinfo=UTC)
SCOPE = ["--repo", "example-org/widgets"]
SHA = "0123456789abcdef0123456789abcdef01234567"


def _page(board: Board, **kw: object) -> str:
    return render_operations(
        board,
        scope_args=SCOPE,
        rendered_at=AT,
        refresh=0,
        notes=[],
        **kw,  # type: ignore[arg-type]
    )


def _world(**kw: object) -> Board:
    f, jd, statuses, _ = world(**kw)  # type: ignore[arg-type]
    return build_board(f, jd, statuses)  # type: ignore[arg-type]


def _row(page: str, bid: str) -> str:
    m = re.search(rf'<tr data-batch="{bid}">.*?</tr>', page, re.S)
    assert m, bid
    return m.group(0)


PR_URL = "https://github.com/example-org/widgets/pull/7"


def _queued_card(url: str = PR_URL, tip: str = SHA) -> Card:
    """A delivered batch whose PR CI still runs while its queue entry stands in slot 2."""
    checks = {"pass": 14, "fail": 0, "pending": 12}
    f = facts([issue(1, prs=[pr_(7, "feat/batch-b", checks=checks, **DELIVERED)])])
    jd = judgements({"widgets#1": j()}, [batch("b", [1], wave=40, events=[dispatch("b")])])
    card = build_board(f, jd, {}).card("b")
    assert card.pr is not None
    entry = QueueEntry("in train abc slot 2", slot=2, base="b" * 40, tip=tip, built_at=AT)
    return replace(card, pr=replace(card.pr, url=url), queue=entry)


def _board_of(*cards: Card) -> Board:
    return Board(
        scope="example-org--widgets",
        collected_at="2026-10-05T21:00:00Z",
        columns=(ColumnView("pr-open", "PR open", cards),),
    )


# ------------------------------------------------------------------ the document


def test_the_page_holds_flow_then_the_kanban_each_with_its_heading() -> None:
    page = _page(_world())
    flow = page.index('<section class="view" id="flow"><h2>Flow</h2>')
    kanban = page.index('<section class="view" id="kanban"><h2>Kanban</h2>')
    assert page.index('id="views"') < flow < kanban
    assert "<h1>Operations</h1>" in page


def test_the_view_control_the_cutoff_and_the_jump_buttons_are_hidden_until_a_script_runs() -> None:
    page = _page(_world())
    assert re.search(r'<div class="views" id="views"[^>]* hidden>', page)
    toolbar = r'<div class="toolbar" role="toolbar"[^>]* hidden><button[^>]*id="cutoff"'
    assert re.search(toolbar, page)
    jumps = re.findall(r'<button type="button" class="jump"[^>]*>', page)
    assert jumps and all(j.endswith(" hidden>") for j in jumps)
    assert "<section" in page and not re.search(r'<section class="view"[^>]* hidden', page)


def test_the_page_script_is_the_view_script_then_the_kanbans() -> None:
    from fr.triage.shell import SHELL_SCRIPT

    assert SCRIPT == VIEW_SCRIPT + KANBAN_SCRIPT
    for page in (_page(_world()), _page(_world(hostile=True))):
        assert re.findall(r"<script>(.*?)</script>", page, re.S) == [
            ADDRESS_SCRIPT, SCRIPT, SHELL_SCRIPT,
        ]  # fmt: skip


def test_the_same_inputs_give_the_same_bytes() -> None:
    assert _page(_world()) == _page(_world())


def test_text_from_the_facts_is_escaped_and_reaches_no_script() -> None:
    page = _page(_world(hostile=True))
    assert HOSTILE not in page
    flow = page[page.index('id="flow"') : page.index('id="kanban"')]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in flow
    for script in re.findall(r"<script>(.*?)</script>", page, re.S):
        assert "alert(" not in script


def test_nothing_is_loaded_from_the_network() -> None:
    page = _page(_world())
    assert not re.search(r'<(script|link|img|iframe)[^>]+(src|href)="https?:', page)


# ------------------------------------------------------------------------ a row


def test_a_row_holds_its_name_its_issues_its_strip_what_happens_whom_and_how_long() -> None:
    row = _row(_page(_world()), "r-run")
    assert '<a class="name" href="#card-r-run" data-inspect="batch:r-run">r-run</a>' in row
    assert row.count('<span class="pill">') == 2  # each issue with its own stage
    assert row.count('<li class="st ') == 6
    assert '<td class="party" data-label="waits for">' in row
    assert '<td class="for" data-label="for">unknown</td>' in row  # no record, no ledger


def test_the_strip_names_each_stage_and_its_state_in_text() -> None:
    row = _row(_page(_world()), "r-run")
    states = re.findall(r'<span class="sr">([^<]*)</span>', row)
    assert states == [
        "Design: not reached", "Build: not reached", "PR CI: not reached",
        "Approval: not reached", "Queue: not reached", "After merge: not reached",
    ]  # fmt: skip
    assert '<span class="stage-words">step not read</span>' in row
    signs = re.findall(r'<span aria-hidden="true">(.)</span>', row)
    assert signs == ["·"] * 6


def test_pr_ci_and_queue_ci_are_two_entries_each_with_its_own_checks() -> None:
    row = _row(_page(_board_of(_queued_card())), "b")
    pr_ci = re.search(r'<li class="pr-ci">(.*?)</li>', row)
    queue_ci = re.search(r'<li class="queue-ci">(.*?)</li>', row)
    assert pr_ci and queue_ci
    assert 'href="https://github.com/example-org/widgets/pull/7/checks"' in pr_ci.group(1)
    assert "14 passed, 0 failed, 12 running" in pr_ci.group(1)
    assert "queue CI: in train abc slot 2" in queue_ci.group(1)
    assert "slot 2 on bbbbbbbbbbbb" in queue_ci.group(1)
    assert "since 2026-10-05 21:30 UTC" in queue_ci.group(1)
    assert f'href="https://github.com/example-org/widgets/commit/{SHA}/checks"' in queue_ci.group(1)
    assert "the results of a queue build are not on this page" in queue_ci.group(1)
    assert "/commit/" not in pr_ci.group(1) and "/pull/7/checks" not in queue_ci.group(1)


@pytest.mark.parametrize(
    ("url", "tip"),
    [
        ("https://git.example.com/example-org/widgets/pull/7", SHA),
        ("https://github.com/example-org/widgets/pull/7", "not-a-sha"),
    ],
)
def test_a_combination_links_its_checks_only_on_github_with_a_hex_sha(url: str, tip: str) -> None:
    assert commit_checks(url, tip) is None
    row = _row(_page(_board_of(_queued_card(url, tip))), "b")
    queue_ci = re.search(r'<li class="queue-ci">(.*?)</li>', row)
    assert queue_ci and "/commit/" not in queue_ci.group(1)
    assert f"commit {tip[:12]}" in queue_ci.group(1)


def test_flow_and_the_kanban_say_a_prs_checks_in_the_same_words() -> None:
    page = _page(_board_of(_queued_card()))
    card = re.search(r'<details class="card[^"]*" id="card-b".*?</details>', page, re.S)
    assert card and "<dt>Checks</dt><dd>14 passed, 0 failed, 12 running</dd>" in card.group(0)


def test_a_wave_is_a_fold_whose_line_counts_its_batches() -> None:
    """Wave 2 waits for you for w-blocked, o-ready and the two PRs no run cursor names
    (o-draft, o-red), whose verdict is the operator's move (p2-r20)."""
    page = _page(_world())
    assert re.search(r'<details id="flow-wave-1" class="fold" data-rev="[0-9a-f]{12}" open>', page)
    line = re.search(r'id="flow-wave-2".*?<span class="fold-line">([^<]*)</span>', page)
    assert line and line.group(1) == "3 in flight, 3 waiting · 4 wait for you"


def test_a_waves_fold_is_marked_changed_by_what_a_row_of_it_says() -> None:
    """R21, S1's `changed` mark: another stage or party of a batch is another set of items; the
    same rows are the same set."""

    def mark(card: Card) -> str:
        m = re.search(r'id="flow-wave-40" class="fold" data-rev="([0-9a-f]+)"',
                      _page(_board_of(card)))  # fmt: skip
        assert m
        return m.group(1)

    card = _queued_card()
    assert mark(card) == mark(_queued_card())
    waits = replace(card, queue=None, lane=None, status="working")
    assert mark(card) != mark(waits), "another stage"
    held = replace(waits, lane=LaneVerdict("needs-developer", "r"))
    assert mark(waits) != mark(held), "another party at the same stage"


def test_flow_says_when_no_batch_owes_anything() -> None:
    """The state `no-active-wave`: Flow is one sentence, and the finished wave is a line."""
    done = replace(_queued_card(), stage="cancelled", queue=None)
    page = _page(_board_of(done))
    flow = page[page.index('id="flow"') : page.index('id="kanban"')]
    assert '<p class="quiet">No batch owes anything now.</p>' in flow
    assert "<tr data-batch=" not in flow and "1 finished wave: " in flow


# ------------------------------------------------------------- the view control


HARNESS = """
const SCRIPT = %s;
function memory(seed) {
  const data = Object.assign({}, seed || {});
  return { data: data, getItem: (k) => (k in data ? data[k] : null),
           setItem: (k, v) => { data[k] = String(v); } };
}
function broken() {
  return { getItem() { throw new Error("denied"); }, setItem() { throw new Error("denied"); } };
}
const KEY = "fr-triage:o/r:operations:view";
function load(storage, opts) {
  opts = opts || {};
  const flowBtn = new El("button", { "data-view": "flow", "aria-pressed": "true" });
  const kanbanBtn = new El("button", { "data-view": "kanban", "aria-pressed": "false" });
  const control = new El("div", { id: "views", hidden: "" }, [flowBtn, kanbanBtn]);
  const link = new El("a", { id: "flow-link", href: "#card-b1" });
  const flow = new El("section", { id: "flow" }, [new El("h2"), link]);
  const card = new El("details", { id: "card-b1", class: "card" }, [new El("summary")]);
  const col = new El("section", { class: "col", "data-column": "running" },
    [new El("div", { id: "col-running" }, [card])]);
  const kanban = new El("section", { id: "kanban" }, [new El("h2"), col]);
  const body = new El("body", { "data-scope": "o/r", "data-page": "operations" },
    [control, flow, kanban]);
  const p = openPage(body, SCRIPT, { hash: opts.hash, storage: storage, loaded: false,
    navigation: opts.navigation });
  card.scrollIntoView = function () { this.scrolled = true; this.kanbanShown = !kanban.hidden; };
  p.ready();
  p.flow = flow; p.kanban = kanban; p.card = card; p.control = control;
  p.flowBtn = flowBtn; p.kanbanBtn = kanbanBtn;
  p.shown = () => (flow.hidden ? "" : "flow") + (kanban.hidden ? "" : "kanban");
  return p;
}
"""


def _node(scenario: str) -> None:
    script = ADDRESS_SCRIPT + VIEW_SCRIPT + FOLD_SCRIPT
    run_node(DOM + HARNESS % json.dumps(script) + scenario)


@needs_node
def test_flow_is_the_view_when_nothing_else_names_one_and_the_control_shows() -> None:
    _node("""
const p = load(memory());
assert.strictEqual(p.shown(), "flow");
assert.strictEqual(p.control.hidden, false, "the script shows the control");
assert.strictEqual(p.flowBtn.getAttribute("aria-pressed"), "true");
assert.strictEqual(p.kanbanBtn.getAttribute("aria-pressed"), "false");
""")


@needs_node
def test_the_address_then_what_is_remembered_then_flow() -> None:
    _node("""
assert.strictEqual(load(memory({ [KEY]: "kanban" })).shown(), "kanban", "what is remembered");
assert.strictEqual(load(memory({ [KEY]: "kanban" }), { hash: "#view=flow" }).shown(), "flow",
  "the address wins over what is remembered");
assert.strictEqual(load(memory(), { hash: "#view=kanban" }).shown(), "kanban");
assert.strictEqual(load(memory({ [KEY]: "nonsense" })).shown(), "flow");
""")


@needs_node
def test_choosing_a_view_remembers_it_and_writes_it_to_the_address() -> None:
    _node("""
const store = memory();
const p = load(store);
p.click(p.kanbanBtn);
assert.strictEqual(p.shown(), "kanban");
assert.strictEqual(store.data[KEY], "kanban");
assert.ok(/view=kanban/.test(p.location.hash), p.location.hash);
assert.strictEqual(p.kanbanBtn.getAttribute("aria-pressed"), "true");
assert.strictEqual(load(store).shown(), "kanban", "a reload keeps it");
""")


@needs_node
def test_a_link_to_a_card_shows_the_kanban_before_the_fold_script_scrolls_and_is_not_kept() -> None:
    _node("""
const store = memory({ [KEY]: "flow" });
const p = load(store, { hash: "#card-b1" });
assert.strictEqual(p.shown(), "kanban");
assert.ok(p.card.scrolled && p.card.kanbanShown, "the card is in view when it is scrolled to");
assert.strictEqual(store.data[KEY], "flow", "a link does not change what is remembered");
assert.strictEqual(load(store).shown(), "flow", "the next visit is as remembered");
""")


@needs_node
def test_a_link_to_a_column_or_one_followed_on_the_page_shows_the_kanban_and_is_not_kept() -> None:
    _node("""
const store = memory();
assert.strictEqual(load(store, { hash: "#col-running" }).shown(), "kanban");
const p = load(store);
assert.strictEqual(p.shown(), "flow");
p.go("#card-b1");
assert.strictEqual(p.shown(), "kanban");
assert.ok(p.card.scrolled && p.card.kanbanShown);
assert.ok(!(KEY in store.data), "nothing is remembered");
const q = load(store);
q.go("#view=kanban");
assert.strictEqual(q.shown(), "kanban", "an address that names the view");
assert.ok(!(KEY in store.data));
""")


@needs_node
def test_storage_that_throws_changes_nothing() -> None:
    _node("""
const p = load(broken());
assert.strictEqual(p.shown(), "flow");
p.click(p.kanbanBtn);
assert.strictEqual(p.shown(), "kanban");
assert.strictEqual(load(broken()).shown(), "flow", "nothing is remembered");
""")


@needs_node
def test_the_kanbans_script_shows_the_cutoff_and_the_jump_buttons() -> None:
    harness = """
const cutoff = new El("button", { id: "cutoff", "aria-pressed": "true" });
const bar = new El("div", { class: "toolbar", hidden: "" }, [cutoff]);
const jump = new El("button", { class: "jump", hidden: "" });
const body = new El("body", { "data-scope": "o/r", "data-page": "operations" }, [bar, jump]);
openPage(body, %s, { storage: { getItem: () => null, setItem: () => {} } });
assert.strictEqual(bar.hidden, false);
assert.strictEqual(jump.hidden, false);
"""
    run_node(DOM + harness % json.dumps(ADDRESS_SCRIPT + KANBAN_SCRIPT))


# ---------------------------------------- the sections in one line each (R14, R15)


def _fold(page: str, id_: str) -> tuple[str, str]:
    """The opening tag of fold *id_* and its summary."""
    m = re.search(rf'(<details id="{id_}" class="fold"[^>]*>)<summary>(.*?)</summary>', page, re.S)
    assert m, id_
    return m.group(1), m.group(2)


def _queued_board(halted: str = "", hold: str = "") -> Board:
    from fr.triage.wave_queue import QueueView

    view = QueueView(
        "example-org/widgets", "a" * 40,
        (("b", "waiting: behind a"), ("c", "gated: ops-pre"), ("d", "unapproved"),
         ("e", "waiting: CI running")),
        ("x", "y"), halted=halted, hold=hold,
    )  # fmt: skip
    return replace(
        _world(), queue_lines=("queue example-org/widgets: on aaaaaaaaaaaa · b waiting",),
        queue_views=(view,),
    )  # fmt: skip


def test_the_queue_is_one_closed_line_of_its_counts_by_state_and_the_landed() -> None:
    tag, summary = _fold(_page(_queued_board()), "queue")
    assert " open" not in tag
    assert "<h2>Merge queue</h2>" in summary
    assert '<span class="fold-line">2 waiting, 1 gated, 1 unapproved · 2 landed</span>' in summary


@pytest.mark.parametrize(
    ("halted", "hold", "said"),
    [
        ("held", "", "halted (held)"),
        ("", "the repo asks for review", "held: the repo asks for review"),
    ],
)
def test_a_halted_or_held_queue_says_so_and_starts_open(halted: str, hold: str, said: str) -> None:
    tag, summary = _fold(_page(_queued_board(halted, hold)), "queue")
    assert tag.endswith(" open>") and said in summary


def test_opened_the_queue_shows_what_the_page_showed_before() -> None:
    page = _page(_queued_board())
    body = page[page.index('<details id="queue"') :].split("</details>")[0]
    assert (
        '<li class="queue-line mono">queue example-org/widgets: on aaaaaaaaaaaa · b waiting</li>'
        in body
    )


def test_time_per_wave_held_issues_and_activity_are_closed_lines() -> None:
    from fr.triage.dwell import Ledger, observe

    board = _world()
    ledger = observe(Ledger(), board, AT)
    log = [
        "2026-10-05T21:00:00Z action collect: 1 issue viewed, 9 carried over",
        "2026-10-05T21:05:00Z refusal the driver refused: <b>why</b>",
        "2026-10-05T21:10:00Z action collect: 1 issue viewed, 9 carried over",
    ]
    page = _page(board, dwell=ledger, activity=log)
    tag, summary = _fold(page, "wave-time")
    assert " open" not in tag and "<h2>Time per wave</h2>" in summary
    assert re.search(r'<span class="fold-line">\d+ waves?</span>', summary)
    tag, summary = _fold(page, "activity")
    assert " open" not in tag and "<h2>Activity</h2>" in summary
    assert '<span class="fold-line">3 lines: 1 whole, 1 folded</span>' in summary
    body = page[page.index('<details id="activity"') :].split("</details>")[0]
    items = re.findall(r"<li[^>]*>(.*?)</li>", body)
    assert items == [
        "collect: 2 lines, 2026-10-05T21:00:00Z to 2026-10-05T21:10:00Z",
        "2026-10-05T21:05:00Z refusal the driver refused: &lt;b&gt;why&lt;/b&gt;",
    ]


def test_the_held_issues_are_a_closed_line_with_their_count() -> None:
    from tests.unit.test_triage_kanban_render import _claim_board

    page = _claim_board(held=True)
    tag, summary = _fold(page, "held")
    assert " open" not in tag and "<h2>Held elsewhere</h2>" in summary
    assert re.search(
        r'<span class="fold-line">\d+ (issue|issues) other scopes hold</span>', summary
    )


# ------------------------------------------------------- the published copy (R20)


def test_the_published_render_holds_flow_and_the_kanban_and_leaves_the_log_out() -> None:
    """p1-r1: the driver's log, with its sessions' tabs and the commands that reach them, is
    never handed out; the copy shows Flow and the Kanban, with no batch in the inspector
    (spec 2027-01-batch-wave-operations R20). `test_triage_operations_copy` plants a value in
    every source a session fills."""
    planted = (
        "2026-10-05T21:00:00Z wait wait: b (o/r#2) waits for your answer (question) 0m; "
        'tab "planted-tab"; reach it: hc attach t-planted'
    )
    page = _page(_world(), activity=[planted])
    assert "planted-tab" in page and 'id="activity"' in page
    copy = _page(_world(), activity=[planted], published=True)
    assert "planted-tab" not in copy and "t-planted" not in copy
    assert 'id="activity"' not in copy and 'id="wave-time"' not in copy
    assert '<section class="view" id="flow"><h2>Flow</h2>' in copy
    assert '<section class="view" id="kanban"><h2>Kanban</h2>' in copy
    assert 'data-inspect="batch:' not in copy and "<template" not in copy


def test_a_prs_own_red_head_is_never_worded_as_queue_ci() -> None:
    """p1-r6: `red at <head>` is a PR's own red unless the replay ejected the entry."""
    own = replace(_queued_card(), queue=QueueEntry("red at 2222: 1 failing check(s)"))
    assert '<li class="queue-ci">' not in _row(_page(_board_of(own)), "b")
    ejected = replace(own, queue=QueueEntry("red at 2222: 1 failing check(s)", ejected=True))
    assert '<li class="queue-ci">queue CI: red at 2222' in _row(_page(_board_of(ejected)), "b")


def test_a_malformed_hold_is_named_on_the_row_with_its_fix() -> None:
    """p1-r7."""
    card = replace(_queued_card(), queue=None, bad_holds=(("gate:tester@", "tester"),))
    now = _row(_page(_board_of(card)), "b")
    assert (
        '<li class="gate gate-malformed">label gate:tester@ · you · tester · malformed: '
        "relabel it gate:&lt;gate&gt; or gate:&lt;gate&gt;@&lt;env&gt;</li>"
    ) in now


def test_no_flow_cell_refuses_to_wrap() -> None:
    """p1-r9: a long value wraps inside its card at phone width; nothing in Flow's rows is
    kept on one line."""
    from fr.triage.operations_render import FLOW_CSS

    rules = re.findall(r"([^{}]+)\{([^}]*)\}", FLOW_CSS)
    held = [sel.strip() for sel, body in rules if "nowrap" in body and "flow" in sel]
    assert held == []
    assert re.search(r"table\.grid\.flow td \{[^}]*overflow-wrap: anywhere", FLOW_CSS)
    # the time wraps at its spaces, never inside `unknown` or `1h` (seen at 1440px)
    assert re.search(r"table\.grid\.flow td\.for \{[^}]*overflow-wrap: break-word", FLOW_CSS)


def test_a_release_on_hold_is_on_the_closed_queue_line_and_opens_it() -> None:
    """p1-r12."""
    from fr.triage.kanban_render import queue_summary
    from fr.triage.wave_queue import QueueView

    view = QueueView("o/r", "a" * 40, (("b", "ready"),), release_hold="release 1.2 held: retry")
    line, open_ = queue_summary([view])
    assert line == "1 ready · release 1.2 held: retry" and open_


@needs_node
def test_the_view_a_link_opened_survives_inspecting_and_a_reload() -> None:
    """p1-r4: the view a card's link opened is in the address, so inspecting an issue, the
    reader's reload and the page's own keep it; nothing is remembered."""
    _node("""
const store = memory();
for (const hash of ["#card-b1", "#card-b1&view=flow"]) {
  let p = load(store, { hash: hash });
  assert.strictEqual(p.shown(), "kanban", hash);
  p.context.frAddress.write({ inspect: ["widgets#1"] }, "push");
  assert.ok(/view=kanban/.test(p.location.hash), p.location.hash);
  p = load(store, { hash: p.location.hash, navigation: "reload" });
  assert.strictEqual(p.shown(), "kanban", "a reload keeps the view the link opened");
}
assert.ok(!(KEY in store.data), "nothing is remembered");
""")


@needs_node
def test_back_returns_to_the_view_of_the_entry_it_returns_to() -> None:
    """p1-r10: Flow chosen, a batch's name followed, Back: Flow again, and the address says so;
    Forward: the Kanban."""
    _node("""
const store = memory();
const p = load(store);
p.click(p.flowBtn);
p.go("#card-b1");
assert.strictEqual(p.shown(), "kanban");
p.back();
assert.strictEqual(p.shown(), "flow");
assert.ok(/view=flow/.test(p.location.hash), p.location.hash);
p.forward();
assert.strictEqual(p.shown(), "kanban");
assert.ok(/view=kanban/.test(p.location.hash), p.location.hash);
""")


CUTOFF = """
const SCRIPT = %s;
function memory(seed) {
  const data = Object.assign({}, seed || {});
  return { data: data, getItem: (k) => (k in data ? data[k] : null),
           setItem: (k, v) => { data[k] = String(v); } };
}
function load(storage, hash, opts) {
  opts = opts || {};
  // The cutoff has hidden the card, as its script does (the stub DOM reads no `:not`).
  const card = new El("details",
    { id: "card-old", class: "card", "data-cutoff-hidden": "", hidden: "" }, [new El("summary")]);
  const toggle = new El("button", { class: "coltoggle", "aria-expanded": "false" });
  const col = new El("section", { class: "col collapsed", "data-column": "done" },
    [new El("h2", {}, [toggle]), new El("div", { id: "col-done", class: "col-body" }, [card])]);
  const flowLink = new El("a", { href: "#card-old" });
  const flow = new El("section", { id: "flow" }, [flowLink]);
  const kanban = new El("section", { id: "kanban" }, [col]);
  const control = new El("div", { id: "views", hidden: "" },
    [new El("button", { "data-view": "flow" }), new El("button", { "data-view": "kanban" })]);
  const body = new El("body", { "data-scope": "o/r", "data-page": "operations" },
    [control, flow, kanban]);
  const p = openPage(body, SCRIPT, { hash: hash, storage: storage,
    navigation: opts.navigation, state: opts.state });
  p.card = card; p.col = col;
  return p;
}
"""


@needs_node
def test_a_card_an_address_or_a_flow_row_names_shows_though_the_cutoff_hides_its_wave() -> None:
    """p1-r3: for that visit the card and its column show; the cutoff and the column stay as
    remembered."""
    script = ADDRESS_SCRIPT + SCRIPT + FOLD_SCRIPT
    run_node(
        DOM
        + CUTOFF % json.dumps(script)
        + """
const seed = { "fr-triage:o/r:col:done": "1", "fr-triage:o/r:cutoff": "1" };
const store = memory(seed);
let p = load(store, "");
assert.strictEqual(p.card.hidden, true, "the cutoff hides an old wave's card");
p = load(store, "#card-old");
assert.strictEqual(p.card.hidden, false, "a link to it shows it");
assert.ok(!p.col.classList.contains("collapsed"), "and the column that holds it");
assert.ok(p.card.scrolled && p.card.open);
p = load(store, "");
assert.strictEqual(p.card.hidden, true);
p.go("#card-old");
assert.strictEqual(p.card.hidden, false, "a Flow row's link shows it too");
assert.strictEqual(store.data["fr-triage:o/r:cutoff"], "1");
assert.strictEqual(store.data["fr-triage:o/r:col:done"], "1");
"""
    )


@needs_node
def test_a_reload_keeps_showing_the_card_the_address_names() -> None:
    """p1-r16: the page reloads itself with its entry's sections kept, which announces no
    anchor; the card and the collapsed column the address names still show, nothing scrolls,
    and what is remembered does not change."""
    script = ADDRESS_SCRIPT + SCRIPT + FOLD_SCRIPT
    run_node(
        DOM
        + CUTOFF % json.dumps(script)
        + """
const seed = { "fr-triage:o/r:col:done": "1", "fr-triage:o/r:cutoff": "1" };
const store = memory(seed);
const first = load(store, "#card-old");
const state = Object.assign({}, first.context.history.state, { s: { o: [], c: [] }, y: 0 });
const p = load(store, first.location.hash, { navigation: "reload", state: state });
assert.strictEqual(p.card.hidden, false, "the named card shows after a reload");
assert.ok(!p.col.classList.contains("collapsed"), "and the column that holds it");
assert.ok(!p.card.scrolled, "nothing scrolls");
assert.strictEqual(store.data["fr-triage:o/r:cutoff"], "1");
assert.strictEqual(store.data["fr-triage:o/r:col:done"], "1");
"""
    )


# A page as Operations puts it together (the address, the view control and the Kanban, the
# fold script, the inspector): Flow with a link to an old wave's card, an issue and the names
# of two batches; the Kanban with the cutoff, a column holding a recent card and one holding
# the old card the cutoff hides, each card with its link to its batch and its issue; and the
# records of the issues and of the batches, each batch's with its four tabs.
MATRIX = """
const SCRIPT = %s;
const TABS = ["summary", "session", "ci", "timeline"];
function memory() {
  const data = {};
  return { data: data, getItem: (k) => (k in data ? data[k] : null),
           setItem: (k, v) => { data[k] = String(v); } };
}
function issue(k) { return new El("a", { href: "https://forge/" + k, "data-inspect": k }); }
function batch(id, cls) {
  return new El("a", { class: cls, href: "#card-" + id, "data-inspect": "batch:" + id });
}
function record(k) {
  const title = Object.assign(new El("h2", { class: "record-title" }), { textContent: k });
  const panels = k.indexOf("batch:") === 0 ? TABS.map((t) =>
    new El("section", { "data-tab": t, "data-label": t })) : [];
  return new El("template", { "data-record": k }, [new El("div", { class: "detail record" },
    [title].concat(panels))]);
}
function card(id, k, old) {
  const attrs = Object.assign({ id: id, class: "card" }, old ? { "data-cutoff-hidden": "" } : {});
  const link = batch(id.replace("card-", "b-"), "card-inspect");
  link.hidden = true;
  return new El("details", attrs, [new El("summary", {}, [link]), issue(k)]);
}
function column(key, kids) {
  const toggle = new El("button", { class: "coltoggle", "aria-expanded": "true" });
  return new El("section", { class: "col", "data-column": key },
    [new El("h2", {}, [toggle]), new El("div", { id: "col-" + key, class: "col-body" }, kids)]);
}
function load(storage, opts) {
  const flowBtn = new El("button", { "data-view": "flow" });
  const kanbanBtn = new El("button", { "data-view": "kanban" });
  const control = new El("div", { id: "views", hidden: "" }, [flowBtn, kanbanBtn]);
  const flow = new El("section", { id: "flow" }, [new El("a", { href: "#card-old" }),
    issue("k-flow"), batch("b-new", "name"), batch("b-old", "name")]);
  const cutoff = new El("button", { id: "cutoff", "aria-pressed": "true" });
  const kanban = new El("section", { id: "kanban" }, [new El("div", { hidden: "" }, [cutoff]),
    column("work", [card("card-new", "k-new", false)]),
    column("done", [card("card-old", "k-old", true)])]);
  const bar = new El("div", { class: "topbar" }, [new El("div", { class: "topbar-in" })]);
  const body = new El("body", { "data-scope": "o/r", "data-page": "operations" },
    [bar, new El("main", {}, [control, flow, kanban])].concat(
      ["k-flow", "k-new", "k-old", "batch:b-new", "batch:b-old"].map(record)));
  const p = openPage(body, SCRIPT, Object.assign({ storage: storage, height: 1600 }, opts));
  const cols = () => kanban.querySelectorAll("section.col");
  const view = () => (flow.hidden ? kanban : flow);
  const visible = (sel) => view().querySelectorAll(sel).filter((n) => n.checkVisibility());
  const panel = () => body.querySelector("aside.inspector");
  const selected = () => (panel() ? panel().querySelectorAll('[role="tab"]') : [])
    .filter((t) => t.getAttribute("aria-selected") === "true");
  p.act = {
    flow: () => p.click(flowBtn),
    kanban: () => p.click(kanbanBtn),
    collapse: () => p.click(cols()[1].querySelector("button.coltoggle")),
    cutoff: () => p.click(cutoff),
    open: () => p.click(visible("a[data-inspect]").filter((a) =>
      a.getAttribute("data-inspect").indexOf("batch:") !== 0)[0]),
    batch: () => p.click(visible("a[data-inspect]").filter((a) =>
      a.getAttribute("data-inspect").indexOf("batch:") === 0)[0]),
    tab: () => p.click(panel().querySelectorAll('[role="tab"]')[2]),
    arrow: () => p.key(selected()[0], "ArrowRight"),
    next: () => p.key(p.document.body, "j"),
    shut: () => p.click(body.querySelector("button.insp-close")),
    "view address": () => p.go(p.location.hash === "#view=kanban" ? "#view=flow" : "#view=kanban"),
    "tab typed": () => p.go(p.location.hash + (p.location.hash ? "&" : "#") + "tab=ci"),
    "missing batch": () => p.go("#inspect=batch%%3Agone&tab=ci"),
  };
  p.leave = {
    esc: () => p.key(p.document.body, "Escape"),
    close: () => p.click(body.querySelector("button.insp-close")),
    back: () => p.back(),
    "back and forward": () => { p.back(); p.forward(); },
  };
  p.seen = () => {
    const view = flow.hidden ? "kanban" : "flow";
    const shown = (c) => !c.hidden && !c.closest("section.col").classList.contains("collapsed");
    const m = /view=(\\w+)/.exec(p.location.hash);
    const t = /[#&]tab=(\\w+)/.exec(p.location.hash);
    const title = panel() && !panel().hidden ? panel().querySelector(".record-title") : null;
    const tab = selected()[0];
    return {
      view: view,
      cards: view === "kanban" ? kanban.querySelectorAll("details.card").filter(shown)
        .map((c) => c.id) : [],
      collapsed: cols().filter((c) => c.classList.contains("collapsed"))
        .map((c) => c.getAttribute("data-column")),
      agrees: !m || m[1] === view,
      shows: title ? title.textContent : "",
      tab: title && tab ? TABS[Number(tab.getAttribute("aria-controls").split("-").pop())] : "",
      addressed: t ? t[1] : "",
    };
  };
  p.reload = () => {
    p.settle();
    return load(storage, { hash: p.location.hash, state: p.context.history.state,
      navigation: "reload" });
  };
  return p;
}
const starts = {
  "a fresh address with a card link": (s) => load(s, { hash: "#card-old" }),
  "a link followed": (s) => { const p = load(s); p.go("#card-old"); return p; },
  "a plain page": (s) => load(s),
  "an address naming a batch and its tab": (s) => load(s,
    { hash: "#inspect=batch%%3Ab-new&tab=ci" }),
  "an address naming an issue and a tab": (s) => load(s, { hash: "#inspect=k-flow&tab=ci" }),
  "an address naming a missing batch and a tab": (s) => load(s,
    { hash: "#inspect=batch%%3Agone&tab=ci" }),
  "an address naming a tab and no item": (s) => load(s, { hash: "#view=kanban&tab=ci" }),
};
const acts = [[]].concat(["flow", "kanban", "collapse", "cutoff"].map((a) => [a]),
  [["open"]], ["flow", "kanban", "collapse", "cutoff"].map((a) => ["open", a]),
  [["batch"], ["batch", "tab"], ["batch", "arrow"], ["batch", "tab", "next"],
   ["batch", "tab", "open", "batch"], ["batch", "tab", "kanban"], ["batch", "tab", "collapse"],
   ["batch", "tab", "shut", "view address"], ["open", "tab typed"],
   ["batch", "tab", "missing batch"]]);
const failed = [];
let cells = 0;
// The address names a tab exactly while a batch the page holds is shown (R18).
function lawful(at, s) {
  if (s.addressed !== (s.shows.indexOf("batch:") === 0 ? s.tab : "")) {
    failed.push(at + ": the address names tab " + JSON.stringify(s.addressed) + " with " +
      JSON.stringify(s.shows) + " shown on " + JSON.stringify(s.tab));
  }
}
for (const start of Object.keys(starts)) {
  for (const did of acts) {
    for (const leave of ["", "esc", "close", "back", "back and forward"]) {
      cells += 1;
      const at = start + " / " + (did.join(" then ") || "nothing") + " / " + (leave || "stay");
      let p = starts[start](memory());
      lawful(at + " (loaded)", p.seen());
      // The tab the visit holds: the one shown, then each one the reader chose (R18).
      let chosen = p.seen().tab;
      did.forEach((a) => {
        p.act[a]();
        p.settle();
        if (a === "tab" || a === "arrow") { chosen = p.seen().tab; }
        lawful(at + " (after " + a + ")", p.seen());
      });
      // An address typed or followed names the item, its tab and the view, not the cards an
      // anchor showed before it: those cells compare what it names.
      const typed = did.some((a) => ["view address", "tab typed", "missing batch"].indexOf(a) >= 0);
      const seen = () => {
        const s = p.seen();
        if (typed) { delete s.cards; }
        return s;
      };
      const left = seen();
      if (leave) { p.leave[leave](); p.settle(); }
      const before = seen();
      if (!before.agrees) { failed.push(at + ": the address says another view"); }
      const batchShown = before.shows.indexOf("batch:") === 0;
      lawful(at, before);
      if (batchShown && before.tab !== (chosen || "summary")) {
        failed.push(at + ": shows tab " + before.tab + ", the visit chose " + chosen);
      }
      if (leave === "back and forward" && JSON.stringify(before) !== JSON.stringify(left)) {
        failed.push(at + ": Forward does not bring back " + JSON.stringify(left) + " but " +
          JSON.stringify(before));
      }
      for (const n of [1, 2]) {
        p = p.reload();
        const after = seen();
        lawful(at + ", reload " + n, after);
        if (JSON.stringify(after) !== JSON.stringify(before)) {
          failed.push(at + ", reload " + n + ": " + JSON.stringify(before) + " -> " +
            JSON.stringify(after));
        }
      }
      // The visit keeps the tab over a close and the reloads: the next batch opened shows it.
      p.act.batch();
      p.settle();
      if (p.seen().tab !== (chosen || "summary")) {
        failed.push(at + ", a batch opened after: tab " + p.seen().tab + ", chosen " + chosen);
      }
    }
  }
}
assert.deepStrictEqual(failed, []);
assert.strictEqual(cells, 7 * 20 * 5);
"""


@needs_node
def test_a_reload_shows_what_the_page_showed_whatever_the_reader_did() -> None:
    """p1-r18, p1-r19: from a card link, a link followed, a plain page or an address naming a
    batch's tab, whatever the reader did (a view chosen, the card's column collapsed, the
    cutoff toggled, an issue opened and then any of those, a batch opened, a tab chosen by
    mouse or arrow key, then the next item, an issue and a batch again, a view or a column)
    and however the inspector was left (Esc, Close, Back, Back then Forward), a reload and a
    second one show the same view, cards, collapsed columns, item and tab; the address agrees
    with the view shown and names the tab exactly while a batch is shown; the tab is the one
    the visit chose, also for the batch opened after (spec 2027-01-batch-wave-operations R16,
    R18, R21; spec 2026-12-batch-triage-interactions, The address: a change the reader makes
    drops the anchor)."""
    from fr.triage.inspector import INSPECT_SCRIPT

    run_node(DOM + MATRIX % json.dumps(ADDRESS_SCRIPT + SCRIPT + FOLD_SCRIPT + INSPECT_SCRIPT))


@needs_node
def test_the_address_an_issue_opened_from_a_linked_card_leaves_names_no_card() -> None:
    """Opening an issue drops the anchor (S2); the card a link showed stays shown while the
    issue is open, and a fresh visit to the copied address opens the issue in the view it
    names, and no card, since nothing there holds one (spec 2027-01-batch-wave-operations
    R3)."""
    from fr.triage.inspector import INSPECT_SCRIPT

    script = ADDRESS_SCRIPT + SCRIPT + FOLD_SCRIPT + INSPECT_SCRIPT
    run_node(
        DOM
        + MATRIX.split("const starts = {")[0] % json.dumps(script)
        + """
const p = load(memory(), { hash: "#card-old" });
p.click(p.get("card-old").querySelector('a[data-inspect="k-old"]'));
p.settle();
assert.strictEqual(p.location.hash, "#view=kanban&inspect=k-old");
assert.deepStrictEqual(p.seen().cards, ["card-new", "card-old"], "the card stays shown");
const fresh = load(memory(), { hash: p.location.hash });
assert.strictEqual(fresh.seen().view, "kanban");
const shows = fresh.document.body.querySelector("aside.inspector .record-title");
assert.strictEqual(shows.textContent, "k-old", "the issue is what it shows");
assert.deepStrictEqual(fresh.seen().cards, ["card-new"], "elsewhere it holds no card");
"""
    )
