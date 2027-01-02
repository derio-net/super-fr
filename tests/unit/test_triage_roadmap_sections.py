"""The stages on Roadmap: a card's main stage, breakdown and workstreams, and the Lifecycle view
beside Priority (spec 2027-01-batch-roadmap-lifecycle R4-R8, R15, R16)."""

from __future__ import annotations

import json
import re
from collections import Counter

import pytest
from fr.triage.model import Facts, Issue, PullRequest

from tests.unit.node_dom import DOM, needs_node, run_node
from tests.unit.test_triage_roadmap import REPO, _charts, _facts, _index, _issue, _native
from tests.unit.test_triage_roadmap_render import (
    FILTERED,
    HOSTILE,
    _card,
    _judged,
    _main,
    _page,
    _section,
    _text,
)


def _merged(n: int, labels: list[str], counted: list[str] | None = None) -> PullRequest:
    return PullRequest(
        repo=REPO, number=n, title=f"PR {n}", state="MERGED", is_draft=False,
        url=f"https://github.com/{REPO}/pull/{n}", labels=labels, passes_counted=counted,
    )  # fmt: skip


def _closed(n: int, *prs: PullRequest, title: str | None = None) -> Issue:
    return _issue(n, "closed", title=title).model_copy(update={"prs": list(prs)})


def _scope(title: str | None = None) -> tuple[Facts, list[dict[str, object]]]:
    """Alpha at Building (one of each of four stages, a parked issue), Beta parked at Planned,
    Held merged with a gate owed, Old completed with nothing asked for."""
    issues = [
        _issue(1, title=title).model_copy(update={"labels": ["fr:in-progress"]}),
        _issue(2),
        _closed(3, _merged(30, ["gate:tester-passed"], ["gate:tester-passed"])),
        _closed(4, _merged(40, ["gate:tester"])),
        _issue(5),
        _closed(6, _merged(60, ["ci:run"])),
        _closed(7, _merged(70, ["gate:ops-post"])),
        _closed(8, _merged(80, ["gate:tester-passed"])),
    ]
    features: list[dict[str, object]] = [
        {"ids": ["product#1", "product#2", "product#3", "product#4"], "title": "Alpha"},
        {"ids": ["product#5"], "title": "Beta", "rank": 2, "parked": "later"},
        {"ids": ["product#7"], "title": "Held", "rank": 3},
        {"ids": ["product#6", "product#8"], "title": "Old", "rank": 4},
    ]
    facts = _facts(*issues).model_copy(update={"passed_cut": {}})
    return facts, features


def _scope_page(title: str | None = None) -> str:
    facts, features = _scope(title)
    return _page(facts, _judged(*features, parked={2: "not now"}))


def _panel(page: str, id_: str) -> str:
    found = re.search(rf'<section role="tabpanel" id="{id_}".*?</section>', page, re.S)
    assert found, f"no panel {id_}"
    return found[0]


def _row(page: str, anchor: str) -> str:
    found = re.search(
        rf'<div class="lc-row" id="lc-{re.escape(anchor)}".*?</details></div>', page, re.S
    )
    assert found, f"no row {anchor}"
    return found[0]


def _attrs(tag: str) -> dict[str, str]:
    return dict(re.findall(r'(data-(?:item|search|f-[a-z]+))="([^"]*)"', tag))


# ---------------------------------------------------------------------- a card (R4, R7, R8)


def test_a_card_shows_its_main_stage_its_breakdown_and_its_workstreams_by_stage() -> None:
    card = _card(_scope_page(), "initiative-alpha")
    assert '<span class="pill stage-building">Building</span>' in card
    assert "1 planned · 1 building · 1 merged · 1 verified" in _text(card)
    ws = re.search(
        r'<details id="initiative-alpha-ws" class="ws show-all" data-remember>.*?</details>',
        card, re.S,
    )  # fmt: skip
    assert ws is not None
    groups = re.findall(r'<div class="ws-group" data-stage="([a-z-]+)">', ws[0])
    assert groups == ["planned", "building", "merged", "verified"]
    merged = ws[0].split('data-stage="merged"', 1)[1].split("</div>", 1)[0]
    assert "gate:tester is still owed (#40)" in _text(merged)
    planned = ws[0].split('data-stage="planned"', 1)[1].split("</div>", 1)[0]
    assert "product#2" in planned and '<span class="tag">parked</span>' in planned


def test_a_parked_initiative_keeps_its_stage_beside_the_parked_mark() -> None:
    page = _scope_page()
    card, row = _card(page, "initiative-beta"), _row(page, "initiative-beta")
    for html_ in (card, row):
        assert '<span class="pill stage-planned">Planned</span>' in html_
        assert '<span class="pill parked">parked</span>' in html_


def test_a_held_gate_is_named_and_verification_not_recorded_is_counted() -> None:
    page = _scope_page()
    held = _text(_card(page, "initiative-held"))
    assert "Not completed:" in held and "gate:ops-post" in held and "product#7" in held
    old = _text(_card(page, "initiative-old"))
    assert "Whether a post-merge check was asked for is not recorded for 1 of its workstreams" in (
        old
    )


# -------------------------------------------------------------------- Lifecycle (R5, R6)


def test_lifecycle_lists_each_initiative_that_is_not_completed_once_under_its_main_stage() -> None:
    page = _scope_page()
    panel = _panel(page, "lifecycle")
    groups = re.findall(r'<div class="stage-group" data-stage="([a-z-]+)">', panel)
    assert groups == ["planned", "building", "merged"]
    rows = re.findall(r'<div class="lc-row" id="lc-([a-z-]+)"', panel)
    assert Counter(rows) == Counter(
        ["initiative-alpha", "initiative-beta", "initiative-held", "initiative-old"]
    )
    building = panel.split('data-stage="building"', 1)[1].split('<div class="stage-group"')[0]
    assert 'id="lc-initiative-alpha"' in building
    assert '<a href="#initiative-alpha" aria-label=' in _row(page, "initiative-alpha")
    completed = re.search(r'<details id="lc-completed" class="fold"[^>]*>', panel)
    assert completed and " open" not in completed[0]
    assert panel.index('id="lc-completed"') < panel.index('id="lc-initiative-old"')
    assert "rank 1" in _text(_row(page, "initiative-alpha"))


def test_both_views_carry_the_same_item_attributes_and_the_stage_is_the_main_stage() -> None:
    page = _scope_page()
    for anchor, stage in [("initiative-alpha", "building"), ("initiative-beta", "planned"),
                          ("initiative-held", "merged"), ("initiative-old", "merged")]:  # fmt: skip
        card = _attrs(_card(page, anchor).split(">", 1)[0])
        assert card == _attrs(_row(page, anchor).split(">", 1)[0])
        assert card["data-f-stage"] == stage
    bar = re.search(r'<li data-dim="stage"[^>]*><ul>(.*?)</ul>', page, re.S)
    assert bar is not None
    held = re.findall(r'<li data-value="([a-z-]+)" data-held>', bar[1])
    assert held == ["planned", "building", "merged"]


def test_the_masthead_counts_initiatives_once_whatever_the_views_show() -> None:
    masthead = _text(re.search(r'<div class="counts">.*?</div>', _scope_page(), re.S)[0])  # type: ignore[index]
    assert masthead == (
        "4 initiatives 3 ranked 0 unranked 1 completed 1 parked 0 of unknown progress"
    )


def _nested_page(*extra: Issue, complete: bool = True) -> str:
    """Outer (#10) nests Inner (#11), whose one child is #12; every issue closed."""
    issues = {i.number: i for i in extra}
    for n in (10, 11, 12):
        issues.setdefault(n, _issue(n, "closed"))
    facts = _facts(*issues.values(),
                   parents={10: _native("closed", {11: "closed"}),
                            11: _native("closed", {12: "closed"}, complete=complete)},
                   epics={10: _index("outer"), 11: _index("inner")})  # fmt: skip
    return _page(facts, _judged(), _charts({}))


def test_the_outer_card_names_a_nested_card_that_is_not_completed() -> None:
    """p1-r2."""
    page = _nested_page(_closed(12, _merged(40, ["gate:tester"])))
    outer = _card(page, "initiative-product-outer")
    assert 'data-f-progress="open"' in outer.split(">", 1)[0]
    assert re.search(r'its nested card <a href="#initiative-product-inner">[^<]*</a> is not '
                     r"completed", outer)  # fmt: skip


def test_the_card_names_a_gate_its_own_epic_s_merged_work_owes() -> None:
    """p1-r8."""
    page = _nested_page(_closed(10, _merged(40, ["gate:tester"])))
    outer = _text(_card(page, "initiative-product-outer"))
    assert "the merged work of product#10 (#40) still owes gate:tester" in outer


@pytest.mark.parametrize("epic", ["closed", "open"])
def test_a_gate_the_epic_s_own_merged_work_holds_is_named_beside_an_open_child(epic: str) -> None:
    """p1-r17: named whether or not a child is open, and when the epic itself is open; naming
    it changes neither the progress, the stage nor the counts."""

    def page(*prs: PullRequest) -> str:
        own = _issue(10, epic).model_copy(update={"prs": list(prs)})
        facts = _facts(own, _issue(12), parents={10: _native(epic, {12: "open"})},
                       epics={10: _index("outer")})  # fmt: skip
        return _page(facts, _judged(), _charts({}))

    held, plain = page(_merged(40, ["gate:tester"])), page()
    card = _card(held, "initiative-product-outer")
    assert "the merged work of product#10 (#40) still owes gate:tester" in _text(card)
    assert "still owes" not in _text(_card(plain, "initiative-product-outer"))
    head = re.compile(r"<article [^>]*>")
    assert head.findall(held) == head.findall(plain), "progress and stage are unchanged"
    counts = re.compile(r'<(?:p|span|div) class="(?:counts|breakdown)">.*?</(?:p|span|div)>')
    assert counts.findall(held) == counts.findall(plain), "and so are the counts"


def test_the_not_completed_line_names_a_pull_request_of_another_repo_by_its_repo() -> None:
    """p1-r10: as the workstream's note does."""
    other = _merged(77, ["gate:tester"]).model_copy(update={"repo": "team/other"})
    page = _page(_facts(_closed(7, other)), _judged({"ids": ["product#7"], "title": "Held"}))
    card = _text(_card(page, "initiative-held"))
    assert "the merged work of product#7 (team/other#77) still owes gate:tester" in card
    assert "gate:tester is still owed (team/other#77)" in card


@pytest.mark.parametrize("case", ["gate", "unread", "loop", "plain"])
def test_completed_never_stands_beside_a_main_stage_under_way_or_unknown(case: str) -> None:
    extra = {"gate": (_closed(12, _merged(40, ["gate:tester"])),),
             "loop": (_issue(12, "closed").model_copy(
                 update={"native": _native("closed", {11: "closed"})}),)}.get(case, ())  # fmt: skip
    page = _nested_page(*extra, complete=case != "unread")
    for card in re.findall(r"<article [^>]*>", page):
        attrs = _attrs(card)
        if attrs.get("data-f-progress") == "completed":
            assert attrs["data-f-stage"] in ("merged", "verified", "closed"), (case, attrs)


def test_each_row_s_card_link_names_its_initiative_and_the_breakdown_says_what_it_counts() -> None:
    """p1-r14."""
    page = _scope_page()
    links = re.findall(r'<a href="#(initiative-[a-z]+)" aria-label="([^"]*)">card</a>', page)
    assert sorted(links) == [(f"initiative-{t.lower()}", f"card of {t}")
                             for t in ("Alpha", "Beta", "Held", "Old")]  # fmt: skip
    heads = re.findall(r'<span class="breakdown">([^<]*)</span>', page)
    assert heads and all(h.startswith("workstreams: ") for h in heads), heads


def test_a_list_not_read_in_full_is_never_no_workstream() -> None:
    """Found in the browser walk: an epic whose child list was not read, with nothing listed,
    said "no workstream" beside "child list not collected"."""
    facts = _facts(_issue(10), parents={10: _native("open", {}, complete=False)},
                   epics={10: _index("demo")})  # fmt: skip
    page = _page(facts, _judged({"epic": "product#10", "title": "Partial"}))
    card = _text(_card(page, "initiative-product-demo"))
    assert "no workstream" not in card
    assert "its list was not read in full" in card


def test_every_initiative_completed_says_so_in_lifecycle() -> None:
    facts = _facts(_closed(6, _merged(60, ["ci:run"])))
    panel = _panel(_page(facts, _judged({"ids": ["product#6"], "title": "Old"})), "lifecycle")
    assert "Every initiative is completed" in _text(panel)
    assert 'id="lc-initiative-old"' in panel


def test_hostile_titles_stay_text_in_both_views() -> None:
    page = _scope_page(title=f"Work {HOSTILE}")
    body = _main(page)
    assert "<img" not in body
    assert body.count("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;") >= 2


def test_ids_are_unique_over_both_views_and_two_renders_give_the_same_bytes() -> None:
    page = _scope_page()
    ids = re.findall(r'\sid="([^"]+)"', page)
    assert [i for i, n in Counter(ids).items() if n > 1] == []
    assert page == _scope_page()


def test_the_expand_control_is_hidden_until_its_script_runs_and_priority_stays_the_default() -> (
    None
):
    page = _scope_page()
    assert re.search(r'<button type="button" class="lc-expand" hidden>', page)
    assert re.search(r'<button [^>]*id="tab-priority"[^>]*aria-selected="true"', page)
    assert 'role="tablist" aria-label="Roadmap views" hidden' in page
    assert _section(page, "completed")


# ------------------------------------------------------------------- under node (R15, R16)


def _run(scenario: str, page: str | None = None, *, inspect: bool = False) -> None:
    """*scenario* under node on *page* (the scope page): the address, the page's and the tab
    and fold scripts, in the page's order; with *inspect*, the inspector too."""
    from fr.triage.components import PAGE_SCRIPT
    from fr.triage.filters import FILTER_SCRIPT
    from fr.triage.inspector import ADDRESS_SCRIPT, INSPECT_SCRIPT
    from fr.triage.roadmap_render import SCRIPT

    script = ADDRESS_SCRIPT + SCRIPT + FILTER_SCRIPT + PAGE_SCRIPT
    script += (INSPECT_SCRIPT if inspect else "") + "frAddress.settle();"
    page = page or _scope_page()
    main = _main(page)
    if inspect:  # the records the inspector shows, which the page keeps after `main`
        main += "".join(re.findall(r"<template data-record.*?</template>", page, re.S))
    helpers = """
function with_(p) {
  p.panel = (id) => p.body.querySelector("section#" + id);
  p.row = (id) => p.body.querySelector("div#lc-" + id);
  p.group = (stage) => p.body.querySelector('div.stage-group[data-stage="' + stage + '"]');
  return p;
}
"""
    run_node(DOM + FILTERED % (json.dumps(main), json.dumps(script)) + helpers + scenario)


@needs_node
def test_the_address_lifecycle_opens_that_view() -> None:
    _run("""
const p = with_(load("#lifecycle"));
assert.ok(!p.panel("lifecycle").hidden && p.panel("priority").hidden, "Lifecycle is shown");
const q = with_(load(""));
assert.ok(!q.panel("priority").hidden && q.panel("lifecycle").hidden, "Priority by default");
""")


@needs_node
def test_an_address_naming_a_view_scrolls_to_the_view_switch() -> None:
    """p1-r12: the tab row sits above the panel, so the shown panel's scroll margin is the
    height of what is above it in its tab set, and a scroll to it (the browser's own fragment
    scroll, or the fold script's) shows the view switch below the sticky bar."""
    _run("""
const at = { tabs: 300, priority: 345, lifecycle: 352 };
const shift = (doc, el) => el.classList.contains("tabs") ? at.tabs : at[el.id] || 0;
const p = with_(load("#lifecycle", { shift: shift }));
assert.ok(p.panel("lifecycle").scrolled, "the panel is scrolled to");
assert.strictEqual(p.panel("lifecycle").style.scrollMarginTop, "52px", "past its tab row");
p.click(p.body.querySelector("#tab-priority"));
assert.strictEqual(p.panel("priority").style.scrollMarginTop, "45px", "each view when shown");
""")


@needs_node
def test_back_and_forward_select_the_view_the_address_names_and_move_nothing_else() -> None:
    """p1-r13: a step through the history selects the view the address names; as for the
    inspector, it scrolls to nothing and opens nothing."""
    _run("""
const p = with_(load("#lifecycle"));
p.go("#initiative-old");
p.settle();
const shown = () => p.panel("priority").hidden ? "lifecycle" : "priority";
assert.strictEqual(shown(), "priority");
const done = p.body.querySelector("details#completed");
assert.ok(done.open, "the link opened the card's section");
p.body.querySelector("div.tabs").scrolled = false;
p.card("initiative-old").scrolled = false;
p.window.scrollY = 500;
p.back();
p.settle();
assert.strictEqual(p.location.hash, "#lifecycle");
assert.strictEqual(shown(), "lifecycle", "Back selects the view the address names");
assert.ok(!p.body.querySelector("div.tabs").scrolled, "and scrolls to nothing");
assert.strictEqual(p.window.scrollY, 500, "the page stays where it was");
p.forward();
p.settle();
assert.strictEqual(shown(), "priority", "Forward selects the card's view");
assert.ok(!p.card("initiative-old").scrolled, "and scrolls to nothing");
""")


_SHOWN = 'const shown = (p) => p.panel("priority").hidden ? "lifecycle" : "priority";\n'


@pytest.mark.parametrize(
    ("address", "tab", "view"),
    [("#lifecycle", "priority", "priority"), ("#initiative-alpha", "lifecycle", "lifecycle")],
)
@needs_node
def test_closing_the_inspector_keeps_the_view_the_reader_chose_after_the_address(
    address: str, tab: str, view: str
) -> None:
    """p1-r16: the inspector opens by a pushed entry and closes by going back; the entry it
    returns to keeps the view the reader's tab click showed, whatever its anchor names."""
    _run(
        _SHOWN
        + f"""
const p = with_(load({json.dumps(address)}));
p.click(p.body.querySelector("#tab-{tab}"));
assert.strictEqual(p.entries().length, 1, "selecting a tab adds no entry to the history");
p.context.frAddress.write({{ inspect: ["product#1"] }}, "push");
p.settle();
p.context.frAddress.write({{ inspect: null }}, "close");
p.settle();
assert.strictEqual(p.entries().length, 2);
assert.strictEqual(p.at(), 0, "closing went back");
assert.strictEqual(shown(p), {json.dumps(view)}, "the view stays the reader's");
p.forward();
assert.strictEqual(shown(p), {json.dumps(view)}, "and Forward to the issue keeps it too");
"""
    )


# One case of the inspector matrix (p1-r16): a start address, a tab clicked (never, before
# opening an issue, while it is open, both), a way out (Esc, the Close button, Back), then what
# follows the close. Everywhere: the view is the one last on screen, focus is on the link that
# opened the issue when it shows (Back moves it only from the inspector), the filters are the
# current ones, and only the opening added an entry to the history.
MATRIX = """
const view = (p) => p.panel("priority").hidden ? "lifecycle" : "priority";
const insp = (p) => !p.body.querySelector("aside.inspector").hidden;
function shows(n) {
  for (let c = n, a = n.parentElement; a; c = a, a = a.parentElement) {
    if (a.hidden || c.hidden) { return false; }
    if (a.tagName === "DETAILS" && !a.open && c.tagName !== "SUMMARY") { return false; }
  }
  return true;
}
function links(p, not) {
  const panel = p.panel(view(p));
  let found = panel.querySelectorAll("a[data-inspect]").filter(shows);
  if (!found.length) {
    p.press(panel.querySelector("details.ws").firstElementChild);
    found = panel.querySelectorAll("a[data-inspect]").filter(shows);
  }
  return found.filter((a) => a.getAttribute("data-inspect") !== not);
}
function flip(p) {
  p.press(p.body.querySelector("#tab-" + (view(p) === "priority" ? "lifecycle" : "priority")));
  p.settle();
}
function run(start, tab, out, then) {
  const tag = [start || "plain", tab, out, then].join(" / ");
  let p = with_(load(start));
  if (tab === "before" || tab === "both") { flip(p); }
  const length = p.history.length;
  let opener = links(p)[0];
  p.press(opener);
  p.settle();
  assert.ok(insp(p), tag + ": the issue opens");
  if (tab === "while" || tab === "both") { flip(p); }
  if (then === "second") {
    const second = links(p, opener.getAttribute("data-inspect"))[0];
    if (second) { opener = second; p.press(second); p.settle(); }
  }
  if (then === "filter") {
    const q = p.body.querySelector("input.fbar-q");
    q.value = "work";
    q.fire("input", { target: q });
    p.settle();
  }
  const last = view(p), filters = p.context.frAddress.values("q");
  const focus = p.document.activeElement;
  if (out === "esc") { p.key(p.document.body, "Escape"); }
  else if (out === "button") { p.click(p.body.querySelector("button.insp-close")); }
  else { p.back(); }
  p.settle();
  assert.ok(!insp(p), tag + ": it closes");
  assert.strictEqual(view(p), last, tag + ": the view last on screen stays");
  assert.deepStrictEqual(p.context.frAddress.values("q"), filters, tag + ": the filters stay");
  assert.strictEqual(p.history.length, length + 1, tag + ": only the opening added an entry");
  if (out !== "back" && shows(opener)) {
    assert.strictEqual(p.document.activeElement, opener, tag + ": focus on the opening link");
  }
  if (out === "back") {
    assert.strictEqual(p.document.activeElement, focus, tag + ": Back leaves the focus");
  }
  if (then === "forward" || then === "forward-back") {
    p.forward();
    assert.ok(insp(p), tag + ": Forward opens the issue again");
    assert.strictEqual(view(p), last, tag + ": in the same view");
  }
  if (then === "forward-back") {
    p.back();
    assert.ok(!insp(p));
    assert.strictEqual(view(p), last, tag + ": and Back again keeps it");
  }
  if (then === "reload") {
    p = with_(p.reload());
    assert.strictEqual(view(p), last, tag + ": a reload keeps the view");
  }
}
"""


@pytest.mark.parametrize("out", ["esc", "button", "back"])
@pytest.mark.parametrize("start", ["", "#lifecycle", "#priority", "#initiative-held"])
@needs_node
def test_closing_the_inspector_never_changes_the_view(start: str, out: str) -> None:
    """p1-r16: the whole matrix of tab clicks and what follows the close."""
    _run(
        MATRIX
        + f"""
const failed = [];
for (const tab of ["none", "before", "while", "both"]) {{
  for (const then of ["nothing", "forward", "forward-back", "reload", "second", "filter"]) {{
    try {{ run({json.dumps(start)}, tab, {json.dumps(out)}, then); }}
    catch (e) {{ failed.push(e.message); }}
  }}
}}
assert.deepStrictEqual(failed, []);
""",
        inspect=True,
    )


# Following a link as a browser does: the click, then the navigation unless the address is the
# one shown; opening an issue from the list shown; a row's card link.
STEPS = """
function follow(p, a) {
  const to = a.getAttribute("href"), moves = to !== p.location.hash;
  Object.assign(a, { hash: to, pathname: p.location.pathname });  // a link's own address
  p.click(a);
  if (moves) { p.go(to); }
  p.settle();
  return moves;
}
function inspect(p, key) {
  const a = links(p).find((n) => !key || n.getAttribute("data-inspect") === key);
  p.press(a);
  p.settle();
  return a.getAttribute("data-inspect");
}
const cardOf = (p, id) => p.row(id).querySelector('a[href="#' + id + '"]');
const close = (p, how) => {
  if (how === "esc") { p.key(p.document.body, "Escape"); }
  else if (how === "button") { p.click(p.body.querySelector("button.insp-close")); }
  else { p.history.back(); }
  p.settle();
};
"""


@pytest.mark.parametrize("out", ["esc", "button", "back"])
@pytest.mark.parametrize("keys", [False, True])
@needs_node
def test_the_same_issue_opened_again_on_its_card_then_back_and_close_keeps_the_view(
    keys: bool, out: str
) -> None:
    """p1-r16 case 1: the card's entry comes to hold the same address as the one that opened
    the issue; Back between them is a step with the issue open on both sides, so it restores
    the view that entry was left in (Lifecycle), and the close keeps it."""
    _run(
        MATRIX
        + STEPS
        + f"""
const p = with_(load("#lifecycle"));
const key = inspect(p);
const row = p.panel("lifecycle").querySelectorAll("div.lc-row")
  .find((r) => r.querySelector('a[data-inspect="' + key + '"]'));
follow(p, cardOf(p, row.getAttribute("data-item")));
assert.strictEqual(view(p), "priority", "the card's view, the issue still open");
if ({json.dumps(keys)}) {{
  p.key(p.document.body, "j"); p.settle();
  p.key(p.document.body, "k"); p.settle();
}} else {{
  inspect(p, key);
}}
p.back();
assert.ok(insp(p), "the issue is open on both sides");
assert.strictEqual(view(p), "lifecycle", "Back restores the view the entry was left in");
close(p, {json.dumps(out)});
assert.ok(!insp(p));
assert.strictEqual(view(p), "lifecycle", "closing keeps the view on screen");
""",
        inspect=True,
    )


@needs_node
def test_closing_an_issue_opened_by_its_address_by_going_back_keeps_the_view() -> None:
    """p1-r16 case 2: the entry that shows the issue was not pushed by the inspector."""
    _run(
        MATRIX
        + """
const p = with_(load(""));
p.go("#inspect=product%231");
p.settle();
assert.ok(insp(p));
p.press(p.body.querySelector("#tab-lifecycle"));
p.back();
assert.ok(!insp(p), "Back closes the issue");
assert.strictEqual(view(p), "lifecycle", "and keeps the view on screen");
p.forward();
assert.ok(insp(p));
assert.strictEqual(view(p), "lifecycle", "so does Forward, which opens it again");
""",
        inspect=True,
    )


@pytest.mark.parametrize("tab", [False, True])
@needs_node
def test_back_and_forward_across_a_card_link_with_an_issue_open_restore_the_view(
    tab: bool,
) -> None:
    """p1-r20: with the issue open on both sides, a step neither opens nor closes it."""
    _run(
        MATRIX
        + STEPS
        + f"""
const p = with_(load("#lifecycle"));
inspect(p);
follow(p, cardOf(p, "initiative-alpha"));
assert.strictEqual(view(p), "priority");
if ({json.dumps(tab)}) {{ p.press(p.body.querySelector("#tab-lifecycle")); }}
const left = view(p);
p.back();
assert.ok(insp(p));
assert.strictEqual(view(p), "lifecycle", "Back restores the view the entry was left in");
p.forward();
assert.ok(insp(p));
assert.strictEqual(view(p), left, "Forward restores the card's entry as it was left");
close(p, "esc");
assert.ok(!insp(p));
assert.strictEqual(view(p), left, "closing there keeps the view on screen");
p.back();
assert.ok(insp(p));
assert.strictEqual(view(p), left, "and so does Back, which opens the issue again");
""",
        inspect=True,
    )


# A seeded random walk (p1-r16, p1-r20) checked after every step against a model of the rule,
# kept apart from the page's script: a step that opens or closes the inspector keeps the view
# on screen and writes it into the entry arrived at; every other step restores the view the
# entry was left in; a tab writes the view into the current entry; a link or an address moves
# to the view its target lies in. The filters stay the reader's, but an anchor whose target
# they hide clears them; only opening an issue, a link followed or an address typed adds an
# entry, and an address naming an issue not open reveals its first item. The node page forgets
# its history on a reload, so the model does too.
WALK = """
function rng(seed) {
  return () => {
    seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const KINDS = ["tab", "open", "same", "card", "j", "k", "back", "forward", "esc", "button",
               "filter", "address", "reload"];
const ADDRESSES = ["#lifecycle", "#priority", "#initiative-alpha", "#initiative-old",
                   "#lc-initiative-beta", "#inspect=product%231"];
const STARTS = ["", "#lifecycle", "#priority", "#initiative-held"];
const WORDS = ["work", "", "product", "alpha"];
const other = (v) => (v === "priority" ? "lifecycle" : "priority");
const where = (anchor) => (/^(lifecycle|lc-)/.test(anchor) ? "lifecycle" : "priority");
function hidden(p, id) {
  for (let n = p.get(id); n; n = n.parentElement) {
    if (n.hidden && n.hasAttribute("data-item")) { return true; }
  }
  return false;
}
// The panel an issue named by an address is revealed in: that of its first item on the page.
function revealed(p, key) {
  const n = p.body.querySelectorAll("[data-inspect]").find((e) =>
    e.getAttribute("data-inspect") === key && (e.tagName === "A" || e.tagName === "DETAILS")
    && !e.closest("aside") && !e.closest(".record"));
  const panel = n && n.closest('section[role="tabpanel"]');
  return panel ? panel.id : null;
}
function walk(seed, length) {
  const r = rng(seed), pick = (list) => list[Math.floor(r() * list.length)];
  const start = pick(STARTS);
  let p = with_(load(start));
  const m = { e: [{ insp: false, opened: false, v: view(p) }], i: 0, view: view(p), q: [] };
  const cur = () => m.e[m.i];
  const push = (entry) => { m.e.splice(m.i + 1); m.e.push(entry); m.i += 1; };
  const done = ["load " + (start || "plain")];
  const fail = (what, got, want) => {
    throw new Error("seed " + seed + ": " + what + " is " + JSON.stringify(got) + ", the rule says "
      + JSON.stringify(want) + "\\n  steps: " + done.join(", "));
  };
  for (let s = 0; s < length; s += 1) {
    const kind = pick(KINDS);
    let note = kind;
    if (kind === "tab") {
      flip(p);
      m.view = other(m.view);
      cur().v = m.view;
    } else if (kind === "open") {
      if (!links(p).length) { continue; }
      note += " " + inspect(p, pick(links(p)).getAttribute("data-inspect"));
      if (!cur().insp) { push({ insp: true, opened: true, v: m.view }); }
    } else if (kind === "same") {
      const key = p.context.frAddress.value("inspect");
      if (!key || !links(p).some((a) => a.getAttribute("data-inspect") === key)) { continue; }
      inspect(p, key);
    } else if (kind === "card") {
      if (m.view !== "lifecycle") { continue; }
      const rows = p.panel("lifecycle").querySelectorAll("div.lc-row").filter(shows);
      if (!rows.length) { continue; }
      const id = pick(rows).getAttribute("data-item");
      note += " " + id;
      if (hidden(p, id)) { m.q = []; }
      const moved = follow(p, cardOf(p, id));
      m.view = "priority";
      if (moved) { push({ insp: cur().insp, opened: false, v: m.view }); }
      else { cur().v = m.view; }
    } else if (kind === "j" || kind === "k") {
      p.key(p.document.body, kind);
      p.settle();
    } else if (kind === "back" || kind === "forward") {
      const to = m.i + (kind === "back" ? -1 : 1);
      if (to < 0 || to >= m.e.length) { continue; }
      const from = cur();
      if (kind === "back") { p.back(); } else { p.forward(); }
      m.i = to;
      if (from.insp !== cur().insp) { cur().v = m.view; } else { m.view = cur().v; }
    } else if (kind === "esc" || kind === "button") {
      if (!cur().insp) { continue; }
      close(p, kind);
      if (cur().opened) { m.i -= 1; cur().v = m.view; }
      else { cur().insp = false; }
    } else if (kind === "filter") {
      const word = pick(WORDS);
      note += " " + JSON.stringify(word);
      const q = p.body.querySelector("input.fbar-q");
      q.value = word;
      q.fire("input", { target: q });
      p.settle();
      m.q = word ? [word] : [];
    } else if (kind === "address") {
      const to = pick(ADDRESSES);
      if (to === p.location.hash) { continue; }
      note += " " + to;
      const anchor = to.startsWith("#inspect=") ? "" : to.slice(1);
      const key = anchor ? "" : decodeURIComponent(to.slice(9));
      const shown = key && key !== p.context.frAddress.value("inspect") && revealed(p, key);
      if (anchor && hidden(p, anchor)) { m.q = []; }
      p.go(to);
      p.settle();
      if (anchor) { m.view = where(anchor); } else if (shown) { m.view = shown; }
      push({ insp: !anchor || cur().insp, opened: false, v: m.view });
    } else if (kind === "reload") {
      // The node page keeps no history over a reload: an issue its entry opened could not
      // be closed by going back, as a browser does.
      if (cur().opened && cur().insp) { continue; }
      p = with_(p.reload());
      m.e = [cur()];
      m.i = 0;
    }
    done.push(note);
    if (view(p) !== m.view) { fail("the view", view(p), m.view); }
    if (insp(p) !== cur().insp) { fail("the inspector open", insp(p), cur().insp); }
    const q = p.context.frAddress.values("q") || [];
    if (JSON.stringify(q) !== JSON.stringify(m.q)) { fail("the search", q, m.q); }
    if (p.history.length !== m.e.length) { fail("history.length", p.history.length, m.e.length); }
    if (p.at() !== m.i) { fail("the entry", p.at(), m.i); }
  }
}
"""


@pytest.mark.parametrize("first", [1, 51, 101, 151])
@needs_node
def test_a_random_walk_keeps_the_view_as_the_rule_says(first: int) -> None:
    """p1-r16, p1-r20: 200 seeded walks of 12 steps, in four runs of 50."""
    _run(
        MATRIX
        + STEPS
        + WALK
        + f"for (let s = {first}; s < {first + 50}; s += 1) {{ walk(s, 12); }}",
        inspect=True,
    )


@needs_node
def test_back_and_forward_between_two_cards_restore_the_view_each_was_left_in() -> None:
    """p1-r16: a step between entries neither of which opened the inspector restores the
    view stored in the one arrived at."""
    _run(
        _SHOWN
        + """
const p = with_(load(""));
const n = p.history.length;
p.go("#initiative-alpha");
p.settle();
p.click(p.body.querySelector("#tab-lifecycle"));
p.go("#initiative-beta");
p.settle();
assert.strictEqual(p.history.length, n + 2, "each link followed adds one entry, a tab none");
assert.strictEqual(shown(p), "priority");
p.back();
assert.strictEqual(shown(p), "lifecycle", "the first card's entry was left in Lifecycle");
p.back();
assert.strictEqual(shown(p), "priority");
p.forward();
assert.strictEqual(shown(p), "lifecycle");
p.forward();
assert.strictEqual(shown(p), "priority");
"""
    )


def _nested() -> str:
    """Two tab sets, one nested in the outer one's second panel; an issue link in the first."""
    from fr.triage.components import tab_set

    link = '<a href="https://github.com/team/product/issues/1" data-inspect="product#1">#1</a>'
    inner = tab_set("Inner", [("in-a", "In A", "<p>a</p>"), ("in-b", "In B", "<p>b</p>")])
    outer = tab_set("Outer", [("out-a", "Out A", link), ("out-b", "Out B", inner)])
    return f'<main><p id="x">x</p>{outer}</main>'


@needs_node
def test_a_history_step_selects_in_each_tab_set_only_its_own_panel_stored() -> None:
    """p1-r19: a set nested in a hidden panel keeps its own selection, and the outer set is
    not switched to the panel holding it."""
    _run(
        """
const shown = (p, a, b) => (p.get(a).hidden ? b : a);
const p = load("");
const sets = () => [shown(p, "out-a", "out-b"), shown(p, "in-a", "in-b")];
const A = p.context.frAddress;
A.write({ inspect: ["product#1"] }, "push");
p.settle();
A.write({ inspect: null }, "close");
p.settle();
assert.deepStrictEqual(sets(), ["out-a", "in-a"], "closing switches no set");
p.click(p.get("tab-out-b"));
p.click(p.get("tab-in-b"));
p.go("#x");
p.settle();
p.click(p.get("tab-out-a"));
p.back();
assert.deepStrictEqual(sets(), ["out-b", "in-b"], "Back restores each set's own panel");
p.forward();
assert.deepStrictEqual(sets(), ["out-a", "in-b"]);
p.go("#in-b");
p.settle();
assert.deepStrictEqual(sets(), ["out-b", "in-b"], "an anchor still selects what holds it");
""",
        _nested(),
    )


@needs_node
def test_back_returns_to_the_view_a_tab_opened() -> None:
    """p1-r16: Lifecycle opened by its tab, a card followed, Back: Lifecycle again."""
    _run(
        _SHOWN
        + """
const p = with_(load(""));
p.click(p.body.querySelector("#tab-lifecycle"));
p.go("#initiative-alpha");
p.settle();
assert.strictEqual(shown(p), "priority", "the card's view");
p.back();
assert.strictEqual(shown(p), "lifecycle", "Back returns to the view the tab showed");
p.forward();
assert.strictEqual(shown(p), "priority", "Forward to the card's view");
"""
    )


@needs_node
def test_a_filter_hides_the_row_and_the_card_together_and_counts_the_initiative_once() -> None:
    _run("""
const p = with_(load("#parking=parked"));
assert.ok(p.card("initiative-alpha").hidden && p.row("initiative-alpha").hidden);
assert.ok(!p.card("initiative-beta").hidden && !p.row("initiative-beta").hidden);
assert.strictEqual(p.body.querySelector("span.fbar-count").textContent, "1 of 4 initiatives");
""")


@needs_node
def test_an_empty_stage_group_is_hidden_and_comes_back() -> None:
    _run("""
const p = with_(load("#parking=parked"));
assert.ok(p.group("building").hidden && !p.group("planned").hidden);
p.clear();
assert.ok(!p.group("building").hidden, "back once cleared");
""")


@needs_node
def test_an_open_fold_of_the_view_not_shown_is_read_when_its_view_shows() -> None:
    """A fold is read only while nothing around it is hidden (spec 2027-01-batch-issue-
    filters): one open in the view not shown keeps its `changed` mark until that view shows,
    and is read then, as a fold open on a page shown at load is."""
    _run("""
const key = "fr-triage:team-product:roadmap:fold:lc-completed";
const store = { data: {}, getItem(k) { return k in this.data ? this.data[k] : null; },
                setItem(k, v) { this.data[k] = String(v); } };
store.data[key] = JSON.stringify({ open: true, seen: "before" });
const p = with_(load("", { store: store }));
const done = p.body.querySelector("details#lc-completed");
assert.ok(done.open && done.querySelector("span.changed"), "changed while its view is hidden");
p.click(p.body.querySelector("#tab-lifecycle"));
assert.ok(!done.querySelector("span.changed"), "read once its view shows");
assert.strictEqual(JSON.parse(store.data[key]).seen, done.getAttribute("data-rev"));
""")


@needs_node
def test_a_view_with_nothing_left_says_so() -> None:
    _run("""
const p = with_(load("#lifecycle&stage=in-review"));
const none = p.body.querySelector("div.lc-open p[data-f-empty]");
assert.ok(!none.hidden, "Lifecycle says nothing here matches");
p.clear();
assert.ok(none.hidden);
""")


@needs_node
def test_the_expand_control_opens_every_initiative_s_workstreams_and_stores_nothing() -> None:
    _run("""
const p = with_(load("#lifecycle"));
const button = p.body.querySelector("button.lc-expand");
assert.ok(!button.hidden, "the script shows it");
const done = p.body.querySelector("details#lc-completed");
const all = p.panel("lifecycle").querySelectorAll("details.ws")
  .filter((d) => !done.contains(d));
assert.ok(all.length === 3 && all.every((d) => !d.open));
const before = JSON.stringify(p.store.data);
p.click(button);
assert.ok(all.every((d) => d.open), "every initiative's workstreams open");
assert.ok(!done.open, "a closed section's lists are left as they are");
assert.strictEqual(JSON.stringify(p.store.data), before, "and nothing is stored");
p.click(button);
assert.ok(all.every((d) => !d.open), "and close again");
""")


EXPAND_STATE = """
const label = (p) => p.body.querySelector("button.lc-expand").textContent;
const lists = (p) => p.panel("lifecycle").querySelectorAll("details.ws")
  .filter((d) => !p.body.querySelector("details#lc-completed").contains(d));
const by_hand = (p, d) => {  // a click on its summary, and the toggle the browser fires
  p.click(d.firstElementChild);
  p.document.dispatchEvent({ type: "toggle", target: d });
};
"""


@needs_node
def test_the_expand_control_says_and_does_what_the_lists_need_from_a_mixed_start() -> None:
    """p1-r11: the label follows the lists' real state, and a click does what it says."""
    _run(
        EXPAND_STATE
        + """
const p = with_(load("#lifecycle"));
assert.strictEqual(label(p), "Expand all workstreams");
by_hand(p, lists(p)[0]);
assert.strictEqual(label(p), "Expand all workstreams", "one open of three");
p.click(p.body.querySelector("button.lc-expand"));
assert.ok(lists(p).every((d) => d.open), "the click expands");
assert.strictEqual(label(p), "Collapse all workstreams");
by_hand(p, lists(p)[1]);
assert.strictEqual(label(p), "Expand all workstreams", "one closed by hand");
p.click(p.body.querySelector("button.lc-expand"));
assert.ok(lists(p).every((d) => d.open), "the click still expands");
"""
    )


@needs_node
def test_under_a_filter_the_expand_control_reads_and_sets_the_lists_shown() -> None:
    """p1-r18: a list whose row the filter bar hides is left out of the label and the click,
    and the label is read again when the filters change."""
    _run(
        EXPAND_STATE
        + """
const p = with_(load("#lifecycle&parking=parked"));
const list = (id) => p.row(id).querySelector("details.ws");
assert.ok(p.row("initiative-alpha").hidden && !p.row("initiative-beta").hidden);
by_hand(p, list("initiative-alpha"));  // left open before the filter hid it
by_hand(p, list("initiative-beta"));
assert.strictEqual(label(p), "Collapse all workstreams", "the one list shown is open");
p.click(p.body.querySelector("button.lc-expand"));
assert.ok(!list("initiative-beta").open, "the click collapses it");
assert.ok(list("initiative-alpha").open, "and leaves a hidden one as it was");
by_hand(p, list("initiative-beta"));
assert.strictEqual(label(p), "Collapse all workstreams");
p.clear();
assert.strictEqual(label(p), "Expand all workstreams", "read again when the filters change");
"""
    )


@needs_node
def test_the_expand_control_reads_the_lists_a_reload_remembered_open() -> None:
    _run(
        EXPAND_STATE
        + """
const store = { data: {}, getItem(k) { return k in this.data ? this.data[k] : null; },
                setItem(k, v) { this.data[k] = String(v); } };
const first = with_(load("#lifecycle", { store: store }));
lists(first).forEach((d) => first.click(d.firstElementChild));
const p = with_(load("#lifecycle", { store: store, navigation: "reload" }));
assert.ok(lists(p).every((d) => d.open), "the reload keeps them open");
assert.strictEqual(label(p), "Collapse all workstreams");
p.click(p.body.querySelector("button.lc-expand"));
assert.ok(lists(p).every((d) => !d.open), "and the click collapses them");
"""
    )


@needs_node
def test_with_every_initiative_completed_the_expand_control_opens_their_section() -> None:
    facts = _facts(_closed(6, _merged(60, ["ci:run"])))
    page = _page(facts, _judged({"ids": ["product#6"], "title": "Old"}))
    _run(
        EXPAND_STATE
        + """
const p = with_(load("#lifecycle"));
const done = p.body.querySelector("details#lc-completed");
assert.strictEqual(label(p), "Expand all workstreams");
p.click(p.body.querySelector("button.lc-expand"));
assert.ok(done.open, "the click opens the completed section");
assert.ok(done.querySelectorAll("details.ws").every((d) => d.open), "and its lists");
assert.strictEqual(label(p), "Collapse all workstreams");
""",
        page,
    )


@needs_node
def test_a_link_to_a_card_from_lifecycle_switches_the_view_and_shows_the_card() -> None:
    _run("""
const p = with_(load("#lifecycle"));
p.go("#initiative-alpha");
p.settle();
assert.ok(!p.panel("priority").hidden && p.panel("lifecycle").hidden, "Priority is shown");
assert.ok(p.card("initiative-alpha").scrolled, "and the card scrolled to");
""")
