"""Showing hc batch workers in Herdr tabs (spec 2026-12-batch-herdr-visible-workers R1-R6a,
R10, R12-R14).

hc is faked at `fr_herdr._hc._run_hc` and the window at `fr_herdr._app._run_app`; the window
starts from the live capture `tests/fixtures/herdr-app/ls.json` and the terminals from the
`hc-get-*.json` captures beside it (see the README there). The fake window does what the
measured one did: a terminal labelled `herdr.space=<id>` gets a new tab, named by its position,
in that space (a new space for an unknown id) and Herdr turns its `keep` on. No real hc or
`herdr-app` runs, except the stub programs the seam's own tests start.
"""

from __future__ import annotations

import copy
import json
import stat
from pathlib import Path
from typing import Any

import pytest
from fr_herdr import _app, _hc, hc_visible

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "herdr-app"
CTL = "sp54403d2b20cba308ae000c07205e6467"  # the capture's space `ctl`
OTHER = "spac502238cadc7e80d1d28030bd4409e1"  # the capture's space `other`


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class World:
    """One hc core and the window that shows it."""

    def __init__(self) -> None:
        self.spaces: list[dict[str, Any]] = _fixture("ls.json")["spaces"]
        shown, child = _fixture("hc-get-shown.json"), _fixture("hc-get-child.json")
        self.terms: dict[str, dict[str, Any]] = {"t13": shown, "t14": child}
        self.window = "open"  # | "closed" | "silent" (the app runs, its window does not answer)
        self.silent_after: int | None = None  # ls reads before the window stops answering
        self.show_after = 1  # ls reads after a label before Herdr lists the new tab
        self.pending: dict[str, int] = {}
        self.hc_calls: list[list[str]] = []
        self.app_calls: list[list[str]] = []
        self.rename_fails = False
        self.rename_ignored = False
        self.keep_fails = False
        self.on_ls: dict[int, Any] = {}  # nth `ls` -> what a person does just before it
        self.ls_extra: list[dict[str, Any]] = []  # more `hc ls` entries (`_item`: whose)
        self.get_empty: set[str] = set()  # addresses whose `hc get` answers nothing
        self.label_fails: set[str] = set()  # addresses whose `hc label` fails
        self.ls_reads = 0
        self.now_ms = shown["created_ms"] + 10 * 60_000  # both captures are minutes old

    # ---- hc
    def add(self, address: str, name: str | None, labels: dict[str, str], **kw: Any) -> None:
        info = copy.deepcopy(self.terms["t14"])
        info.update(address=address, name=name, labels=labels, parent=None, keep=False)
        info.update(kw)
        self.terms[address] = info

    def hc(self, args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        self.hc_calls.append(list(args))
        verb = args[0]
        if verb == "ls":
            key, _, value = args[2].partition("=")
            return {
                "terminals": [
                    {"address": a, "name": i["name"], "state": i["state"]}
                    for a, i in self.terms.items()
                    if i["labels"].get(key) == value
                ]
                + [e for e in self.ls_extra if e.pop("_item", None) in (value, None)]
            }
        if verb == "get":
            if args[1] in self.get_empty:
                return {}  # hc exited 0 with no output: `_run_hc` answers {}
            if args[1] not in self.terms:
                raise _hc.HcError(f'no terminal "{args[1]}"', "not_found")
            return copy.deepcopy(self.terms[args[1]])
        if verb == "label" and args[1] in self.label_fails:
            raise _hc.HcError(f"hc label {args[1]} failed", "boom")
        if verb == "label":
            labels = self.terms[args[1]]["labels"]
            for pair in args[2:]:
                key, _, value = pair.partition("=")
                if value:
                    labels[key] = value
                else:
                    labels.pop(key, None)  # `key=` removes it (measured, hc 0.1.23)
                if key == "herdr.space":
                    self.pending[args[1]] = self.show_after
            return copy.deepcopy(self.terms[args[1]])
        if verb == "keep":
            if self.keep_fails:
                raise _hc.HcError("hc keep failed", "boom")
            self.terms[args[1]]["keep"] = False
            return copy.deepcopy(self.terms[args[1]])
        raise AssertionError(f"unexpected hc call {args}")

    # ---- the window
    def _tabs(self, space: str) -> list[dict[str, Any]]:
        found = next((s for s in self.spaces if s["id"] == space), None)
        if found is None:
            found = {"id": space, "name": "tmp", "tabs": []}
            self.spaces.append(found)
        return found["tabs"]

    def _listed(self, address: str) -> bool:
        return any(
            t["terminal"] == address for s in self.spaces for tab in s["tabs"]
            for t in tab["terminals"]
        )  # fmt: skip

    def _herdr(self) -> None:
        for address, left in list(self.pending.items()):
            if left > 0:
                self.pending[address] = left - 1
                continue
            del self.pending[address]
            info = self.terms[address]
            if self._listed(address) or info["state"] != "live":
                continue
            tabs = self._tabs(info["labels"]["herdr.space"])
            tabs.append(
                {
                    "id": f"adopt:tb:{address}",
                    "name": str(len(tabs) + 1),
                    "terminals": [
                        {"terminal": address, "pane": f"adopt:p:{address}", "name": info["name"]}
                    ],
                }
            )
            info["keep"] = True  # Herdr turns keep on for a terminal it shows

    def app(self, args: list[str]) -> dict[str, Any]:
        self.app_calls.append(list(args))
        if self.window == "closed":
            raise _app.WindowError("no Herdr window is open", "no-window")
        if self.silent_after is not None:
            if self.silent_after == 0:
                self.window = "silent"
            self.silent_after -= 1
        if self.window == "silent":
            raise _app.WindowError("herdr-app ls: the Herdr window did not answer", "no-answer")
        if args == ["ls"]:
            self.ls_reads += 1
            if self.ls_reads in self.on_ls:
                self.on_ls.pop(self.ls_reads)()
            self._herdr()
            return {"spaces": copy.deepcopy(self.spaces)}
        if args[:2] == ["do", "tab.rename"]:
            if self.rename_fails:
                raise _app.WindowError('herdr-app do tab.rename refused: no tab "x"', "refused")
            if not self.rename_ignored:
                tab_id, name = args[args.index("--id") + 1], args[args.index("--name") + 1]
                for s in self.spaces:
                    for tab in s["tabs"]:
                        if tab["id"] == tab_id:
                            tab["name"] = name
            return {"ok": True}
        raise AssertionError(f"fr ran an app command it must not: {args}")

    def tab_of(self, address: str) -> dict[str, Any]:
        return next(
            tab for s in self.spaces for tab in s["tabs"]
            if any(t["terminal"] == address for t in tab["terminals"])
        )  # fmt: skip

    def writes(self) -> list[list[str]]:
        return [c for c in self.hc_calls if c[0] in ("label", "keep")]


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    w = World()
    monkeypatch.setattr(_hc, "_run_hc", w.hc)
    monkeypatch.setattr(_app, "_run_app", w.app)
    clock = [0.0]
    monkeypatch.setattr(hc_visible, "_clock", lambda: clock[0])
    monkeypatch.setattr(hc_visible, "_sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(hc_visible, "_now_ms", lambda: w.now_ms)
    w.clock = clock  # type: ignore[attr-defined]
    monkeypatch.setenv("HC_TERMINAL_ID", "t13")
    return w


def _spaces(w: World) -> tuple[_app.Space, ...]:
    return _app.window()


# --- the driver's space (R1) -----------------------------------------------------------


def test_the_driver_space_is_the_space_of_its_own_pane(world: World) -> None:
    assert hc_visible.driver_space(_spaces(world)) == (CTL, "")


def test_a_hidden_driver_takes_the_space_of_its_parents_pane(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HC_TERMINAL_ID", "t14")  # the capture's hidden helper of t13
    assert hc_visible.driver_space(_spaces(world)) == (CTL, "")


def test_an_ancestor_with_a_label_and_no_pane_is_passed_over(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.terms["t14"]["labels"]["herdr.space"] = OTHER  # labelled, but no pane lists it
    world.add("t15", "driver", {}, parent="t14")
    monkeypatch.setenv("HC_TERMINAL_ID", "t15")
    assert hc_visible.driver_space(_spaces(world)) == (CTL, "")


def test_a_missing_parent_gives_no_space_and_names_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.add("t15", "driver", {}, parent="t99")
    monkeypatch.setenv("HC_TERMINAL_ID", "t15")
    space, why = hc_visible.driver_space(_spaces(world))
    assert space is None and "t99" in why


def test_a_parent_loop_gives_no_space(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    world.add("t15", "a", {}, parent="t16")
    world.add("t16", "b", {}, parent="t15")
    monkeypatch.setenv("HC_TERMINAL_ID", "t15")
    space, why = hc_visible.driver_space(_spaces(world))
    assert space is None and "loop" in why


def test_the_space_that_lists_the_pane_wins_over_the_label(world: World) -> None:
    world.terms["t13"]["labels"]["herdr.space"] = OTHER  # the tab was moved; its label did not
    assert hc_visible.driver_space(_spaces(world)) == (CTL, "")


def test_a_label_naming_a_space_the_window_lacks_is_another_cores_window(world: World) -> None:
    world.terms["t13"]["labels"]["herdr.space"] = "sp-of-another-window"
    space, why = hc_visible.driver_space(_spaces(world))
    assert space is None and "t13" in why


def test_the_same_address_with_another_hc_name_is_not_in_a_pane(world: World) -> None:
    world.terms["t13"]["name"] = "another-cores-t13"
    assert hc_visible.driver_space(_spaces(world))[0] is None


def test_the_same_address_under_another_name_elsewhere_does_not_hide_a_pane(world: World) -> None:
    """p1-r8: R1 counts a pane by address AND hc name; another space listing the same address
    under another name (another machine's t13) is not this terminal and hides nothing."""
    world.spaces.append(
        {"id": "sp-remote", "name": "vps", "tabs": [{"id": "tb-r", "name": "1", "terminals": [
            {"terminal": "t13", "pane": "p-r", "name": "someone-else"}]}]}
    )  # fmt: skip
    assert hc_visible.driver_space(_spaces(world)) == (CTL, "")
    view = hc_visible.show([("x/run/batch-a", "batch-a #1")])["x/run/batch-a"]
    assert view.visible and view.space == "ctl"


def test_no_hc_terminal_gives_no_space(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HC_TERMINAL_ID")
    assert hc_visible.driver_space(_spaces(world))[0] is None
    world.app_calls.clear()
    assert hc_visible.dispatch_space() is None
    assert world.app_calls == []  # nothing to find: the window is not read


def test_dispatch_space_never_raises(world: World) -> None:
    assert hc_visible.dispatch_space() == CTL
    world.window = "closed"
    assert hc_visible.dispatch_space() is None
    world.window = "open"

    def broken(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        raise _hc.HcError("hc get timed out", None)

    _hc._run_hc = broken  # type: ignore[assignment]  # restored by the fixture's monkeypatch
    assert hc_visible.dispatch_space() is None


# --- showing a worker (R2, R3, R5, R6a, R10, R13, R14) ---------------------------------


def _worker(w: World, address: str = "t20", item: str = "acme/app/run/batch-b1", **kw: Any) -> str:
    w.add(address, f"fr-{address}", {"fr_item": item, **kw.pop("labels", {})}, **kw)
    return item


def test_a_hidden_worker_is_labelled_then_seen_then_named(world: World) -> None:
    item = _worker(world)
    views = hc_visible.show([(item, "b1 #7")])
    view = views[item]
    assert view.visible and view.handle == "t20" and view.reason == ""
    assert view.tab == "b1 #7" and view.space == "ctl"
    assert ["label", "t20", f"herdr.space={CTL}", "fr_tab="] in world.hc_calls
    assert world.tab_of("t20")["name"] == "b1 #7"
    assert world.terms["t20"]["labels"]["fr_tab"] == "b1 #7"
    assert world.terms["t20"]["keep"] is False  # Herdr turned it on; fr turned it off (R6a)
    assert all(c[0] in ("ls", "do") for c in world.app_calls)
    assert {c[1] for c in world.app_calls if c[0] == "do"} == {"tab.rename"}  # R5


def test_a_label_is_never_reported_as_visible(world: World) -> None:
    item = _worker(world)
    world.show_after = 10**6  # Herdr never lists it
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and "within 10 seconds" in view.reason
    assert world.clock[0] == pytest.approx(10.0, abs=0.5)  # type: ignore[attr-defined]


def test_a_labelled_worker_without_a_pane_is_not_labelled_again(world: World) -> None:
    item = _worker(world, labels={"herdr.space": CTL})
    world.show_after = 10**6
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and "herdr.space" in view.reason
    assert world.writes() == []
    assert world.clock[0] == 0.0  # type: ignore[attr-defined]  # older than a minute: no wait


def test_a_young_labelled_worker_is_waited_for(world: World) -> None:
    item = _worker(world, labels={"herdr.space": CTL}, created_ms=world.now_ms - 2_000)
    world.pending["t20"] = 2  # the tab of its `hc run` label is on its way
    view = hc_visible.show([(item, "b1")])[item]
    assert view.visible
    assert ["label", "t20", f"herdr.space={CTL}", "fr_tab="] not in world.hc_calls
    assert ["keep", "t20", "--off"] in world.hc_calls


def test_one_deadline_for_every_worker_of_a_call(world: World) -> None:
    items = [_worker(world, f"t2{n}", f"acme/app/run/batch-b{n}") for n in range(3)]
    world.show_after = 10**6
    views = hc_visible.show([(i, i) for i in items])
    assert not any(v.visible for v in views.values())
    assert world.clock[0] == pytest.approx(10.0, abs=0.5)  # type: ignore[attr-defined]


def test_a_shown_worker_is_left_where_it_is(world: World) -> None:
    item = "x/run/batch-a"  # t13's own label in the capture: shown in tab `6`
    view = hc_visible.show([(item, "batch-a #1")])[item]
    assert view.visible and view.tab == "batch-a #1"
    assert not [c for c in world.hc_calls if c[:2] == ["label", "t13"] and "herdr" in c[2]]
    assert ["keep", "t13", "--off"] in world.hc_calls  # the capture reads keep on


def test_two_live_terminals_for_one_item_are_left_alone(world: World) -> None:
    item = _worker(world, "t20")
    _worker(world, "t21", item)
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and view.handle is None
    assert "t20" in view.reason and "t21" in view.reason
    assert world.writes() == [] and not [c for c in world.app_calls if c[0] == "do"]


def test_an_item_with_no_live_terminal_is_left_out(world: World) -> None:
    assert hc_visible.show([("acme/app/run/batch-none", "x")]) == {}


def test_only_the_items_own_terminal_is_touched(world: World) -> None:
    item = _worker(world)
    world.add("t30", "helper", {})  # an agent's helper: no fr_item
    hc_visible.show([(item, "b1")])
    assert {c[1] for c in world.writes()} == {"t20"}


def test_no_window_writes_no_label_and_says_why(world: World) -> None:
    item = _worker(world)
    world.window = "closed"
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and view.handle == "t20"
    assert "no Herdr window" in view.reason and "`hc attach t20`" in view.reason  # R7
    assert world.writes() == []


def test_no_driver_space_writes_no_label(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HC_TERMINAL_ID")
    item = _worker(world)
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and "HC_TERMINAL_ID" in view.reason
    assert world.writes() == []


def test_a_window_that_stops_answering_while_fr_waits(world: World) -> None:
    item = _worker(world)
    world.show_after = 3
    world.silent_after = 1
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and "did not answer" in view.reason


def test_a_person_named_tab_is_not_renamed(world: World) -> None:
    item = "x/run/batch-a"
    world.tab_of("t13")["name"] = "mine"
    view = hc_visible.show([(item, "batch-a #1")])[item]
    assert view.visible and view.tab == "mine"
    assert not [c for c in world.app_calls if c[0] == "do"]


def test_a_name_the_operator_gives_while_fr_waits_is_kept(world: World) -> None:
    """p1-r3: fr decides on a tab's name from the window as it is just before the rename,
    not from the listing read before it waited for another worker."""
    other = _worker(world)
    world.show_after = 10**6  # fr waits the whole 10 seconds for t20
    world.on_ls[3] = lambda: world.tab_of("t13").__setitem__("name", "mine")
    views = hc_visible.show([("x/run/batch-a", "batch-a #1"), (other, "b1")])
    assert world.tab_of("t13")["name"] == "mine"
    assert not [c for c in world.app_calls if c[:2] == ["do", "tab.rename"]]
    assert views["x/run/batch-a"].visible and views["x/run/batch-a"].tab == "mine"


def test_no_rename_when_the_window_cannot_be_read_again(world: World) -> None:
    item = "x/run/batch-a"
    world.silent_after = 1  # the first read answers, the one before the rename does not
    view = hc_visible.show([(item, "batch-a #1")])[item]
    assert view.visible and any("did not answer" in w for w in view.warnings)
    assert not [c for c in world.app_calls if c[:2] == ["do", "tab.rename"]]
    assert "fr_tab" not in world.terms["t13"]["labels"]


def test_a_tab_fr_named_before_is_not_named_again(world: World) -> None:
    item = "x/run/batch-a"
    world.terms["t13"]["labels"]["fr_tab"] = "batch-a #1"  # a person reset its name since
    hc_visible.show([(item, "batch-a #1")])
    assert not [c for c in world.app_calls if c[0] == "do"]


def test_a_tab_with_another_terminal_is_not_named(world: World) -> None:
    item = "x/run/batch-a"
    world.tab_of("t13")["terminals"].append({"terminal": "t1", "pane": "p2", "name": None})
    hc_visible.show([(item, "batch-a #1")])
    assert not [c for c in world.app_calls if c[0] == "do"]


def _parked(world: World, monkeypatch: pytest.MonkeyPatch) -> str:
    """t13 parked by the operator after fr named its tab: no pane, no `herdr.space`, its
    `fr_tab` kept (the park drops only Herdr's label)."""
    world.add("t1", None, {"herdr.space": CTL})  # the capture's tab `1` of ctl drives
    monkeypatch.setenv("HC_TERMINAL_ID", "t1")
    world.spaces = _fixture("ls-parked.json")["spaces"]
    world.terms["t13"] = _fixture("hc-get-parked.json")  # park dropped herdr.space
    world.terms["t13"]["labels"]["fr_tab"] = "batch-a #1"
    return "x/run/batch-a"


def test_a_parked_worker_comes_back_to_a_named_tab(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = _parked(world, monkeypatch)
    view = hc_visible.show([(item, "batch-a #1")])[item]
    assert view.visible and view.tab == "batch-a #1"
    assert ["label", "t13", f"herdr.space={CTL}", "fr_tab="] in world.hc_calls


def test_a_parked_worker_whose_pane_comes_late_is_named_by_the_next_pass(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r4: fr clears the old `fr_tab` when it puts the worker back, so a pane listed only
    after the call's deadline is still named by the next call."""
    item = _parked(world, monkeypatch)
    world.show_after = 60  # past the 10 seconds of the first call
    first = hc_visible.show([(item, "batch-a #1")])[item]
    assert not first.visible and "fr_tab" not in world.terms["t13"]["labels"]
    world.pending["t13"] = 0  # the late tab: listed by the next read
    view = hc_visible.show([(item, "batch-a #1")])[item]
    assert view.visible and view.tab == "batch-a #1"
    assert world.terms["t13"]["labels"]["fr_tab"] == "batch-a #1"


def test_a_parked_worker_whose_rename_failed_is_named_by_the_next_pass(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = _parked(world, monkeypatch)
    world.rename_fails = True
    first = hc_visible.show([(item, "batch-a #1")])[item]
    assert first.visible and first.warnings and "fr_tab" not in world.terms["t13"]["labels"]
    world.rename_fails = False
    view = hc_visible.show([(item, "batch-a #1")])[item]
    assert view.tab == "batch-a #1" and world.terms["t13"]["labels"]["fr_tab"] == "batch-a #1"


def test_an_empty_fr_tab_reads_as_never_named(world: World) -> None:
    item = "x/run/batch-a"
    world.terms["t13"]["labels"]["fr_tab"] = ""
    assert hc_visible.show([(item, "batch-a #1")])[item].tab == "batch-a #1"


def test_a_failed_rename_is_a_warning_and_the_worker_is_visible(world: World) -> None:
    item = _worker(world)
    world.rename_fails = True
    view = hc_visible.show([(item, "b1")])[item]
    assert view.visible and view.warnings and "name" in view.warnings[0]
    assert "fr_tab" not in world.terms["t20"]["labels"]


def test_an_unconfirmed_rename_is_a_warning(world: World) -> None:
    item = _worker(world)
    world.rename_ignored = True
    view = hc_visible.show([(item, "b1")])[item]
    assert view.visible and "confirm" in view.warnings[0]
    assert "fr_tab" not in world.terms["t20"]["labels"]


def test_keep_that_cannot_be_turned_off_is_said(world: World) -> None:
    item = _worker(world)
    world.keep_fails = True
    view = hc_visible.show([(item, "b1")])[item]
    assert view.visible and any("keep" in w for w in view.warnings)


def test_an_hc_error_for_one_item_is_its_reason(world: World) -> None:
    item = _worker(world)
    real = world.hc

    def failing(args: list[str], *, timeout: float = 60) -> dict[str, Any]:
        if args[0] == "label":
            raise _hc.HcError("hc label failed", "boom")
        return real(args, timeout=timeout)

    _hc._run_hc = failing  # type: ignore[assignment]
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and view.handle == "t20" and "hc label failed" in view.reason


def test_a_finished_terminal_with_the_label_is_no_worker(world: World) -> None:
    """l-tests-r1: a recovered batch has a finished old terminal and a live new one with one
    `fr_item`; only the live one counts, and the finished one is never touched (R10)."""
    item = _worker(world, "t20", state="finished")
    assert hc_visible.show([(item, "b1")]) == {}
    _worker(world, "t21", item)
    view = hc_visible.show([(item, "b1")])[item]
    assert view.visible and view.handle == "t21"
    assert not [c for c in world.writes() if c[1] == "t20"]


def test_one_workers_hc_failure_leaves_the_others_shown(world: World) -> None:
    """l-tests-r7: one worker's failed `hc label` is its reason only."""
    first, second = (
        _worker(world, "t20", "acme/app/run/batch-b1"),
        _worker(world, "t21", "acme/app/run/batch-b2"),
    )
    world.label_fails.add("t20")
    views = hc_visible.show([(first, "b1"), (second, "b2")])
    assert not views[first].visible and "hc label t20 failed" in views[first].reason
    assert views[second].visible and views[second].tab == "b2"


def test_an_hc_get_with_no_address_is_that_workers_reason_only(world: World) -> None:
    """l-errors-r2: hc answering nothing for one terminal makes that item unreadable, with the
    address `hc ls` gave and `hc attach`; the other worker is still shown."""
    first, second = (
        _worker(world, "t20", "acme/app/run/batch-b1"),
        _worker(world, "t21", "acme/app/run/batch-b2"),
    )
    world.get_empty.add("t20")
    views = hc_visible.show([(first, "b1"), (second, "b2")])
    assert not views[first].visible and views[first].handle == "t20"
    assert "unreadable" in views[first].reason or "no address" in views[first].reason
    assert "`hc attach t20`" in views[first].reason
    assert views[second].visible


def test_a_live_ls_entry_with_no_address_is_unreadable_not_absent(world: World) -> None:
    """l-errors-r3: as `find_terminal` reads it, never as "no session"."""
    item = "acme/app/run/batch-b1"
    world.ls_extra.append({"_item": item, "name": "w", "state": "live"})
    view = hc_visible.show([(item, "b1")])[item]
    assert not view.visible and "no address" in view.reason


def test_the_no_space_reason_names_a_missing_or_stale_label(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r4: the driver IS in a pane; the reason says its label is the problem."""
    del world.terms["t13"]["labels"]["herdr.space"]
    space, why = hc_visible.driver_space(_spaces(world))
    assert space is None and "t13" in why and "no herdr.space label" in why
    world.terms["t13"]["labels"]["herdr.space"] = "sp-closed"
    space, why = hc_visible.driver_space(_spaces(world))
    assert space is None and "herdr.space=sp-closed" in why


@pytest.mark.parametrize("gone_at", [2, 3])  # the read before the rename, or the confirming one
def test_a_worker_whose_pane_goes_while_fr_names_it_is_not_visible(
    world: World, gone_at: int
) -> None:
    """l-errors-r5: R3 believes the newest listing; a pane gone by then is no pane."""
    item = "x/run/batch-a"

    def park() -> None:
        for space in world.spaces:
            space["tabs"] = [
                t for t in space["tabs"] if all(p["terminal"] != "t13" for p in t["terminals"])
            ]
        world.terms["t13"]["labels"].pop("herdr.space", None)

    world.on_ls[gone_at] = park
    view = hc_visible.show([(item, "batch-a #1")])[item]
    assert not view.visible and view.tab is None
    assert "went away" in view.reason and "`hc attach t13`" in view.reason


def test_no_window_keeps_herdr_apps_own_words(stub: Path) -> None:
    """l-errors-r6: the socket and the OS error show a HERDR_APP_HOME mismatch."""
    _answer(stub, "", (FIXTURES / "error-no-window.txt").read_text(), 2)
    with pytest.raises(_app.WindowError) as caught:
        _app.window()
    assert caught.value.kind == "no-window"
    assert "herdr-app.sock" in str(caught.value) and "Connection refused" in str(caught.value)


def test_hidden_notes(world: World) -> None:
    _worker(world)
    notes = hc_visible.hidden_notes([world.terms["t20"], world.terms["t13"]])
    assert notes == {"t20": "hidden, in no Herdr tab; reach it with `hc attach t20`"}
    world.window = "closed"
    notes = hc_visible.hidden_notes([world.terms["t13"]])
    assert "cannot tell" in notes["t13"] and "hc attach t13" in notes["t13"]
    assert hc_visible.hidden_notes([]) == {}


# --- the seam (R12) --------------------------------------------------------------------


@pytest.fixture
def stub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stub `herdr-app` that prints *out* and *err* and exits *rc* (files beside it)."""
    script = tmp_path / "herdr-app"
    script.write_text(
        '#!/bin/sh\nd="$(dirname "$0")"\necho "$@" >> "$d/args"\n'
        '[ -f "$d/sleep" ] && sleep "$(cat "$d/sleep")"\n'
        'cat "$d/out" 2>/dev/null; cat "$d/err" >&2 2>/dev/null; exit "$(cat "$d/rc")"\n'
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(_app, "PROGRAM", str(script))
    return tmp_path


def _answer(stub: Path, out: str = "", err: str = "", rc: int = 0) -> None:
    (stub / "out").write_text(out)
    (stub / "err").write_text(err)
    (stub / "rc").write_text(str(rc))


def test_the_window_listing_is_read(stub: Path) -> None:
    _answer(stub, (FIXTURES / "ls.json").read_text())
    spaces = _app.window()
    ctl = next(s for s in spaces if s.id == CTL)
    tab = ctl.tabs[-1]
    assert (tab.name, tab.position) == ("6", 6)
    assert tab.panes == (_app.Pane("t13", "frhv-shown", "adopt:p:t13"),)
    assert ctl.tabs[0].panes[0].name is None  # an unnamed hc terminal
    assert (stub / "args").read_text() == "ls\n"


@pytest.mark.parametrize(
    ("out", "err", "rc", "kind"),
    [
        ("", (FIXTURES / "error-no-window.txt").read_text(), 2, "no-window"),
        ((FIXTURES / "error-no-answer.json").read_text(), "", 1, "no-answer"),
        ("not json", "", 0, "unreadable"),
        ('{"spaces": [{"id": "s"}]}', "", 0, "unreadable"),
        ('{"spaces": [{"id": "s", "tabs": [{"id": "t", "terminals": [{}]}]}]}', "", 0,
         "unreadable"),
    ],
)  # fmt: skip
def test_each_failure_is_a_window_error(stub: Path, out: str, err: str, rc: int, kind: str) -> None:
    _answer(stub, out, err, rc)
    with pytest.raises(_app.WindowError) as caught:
        _app.window()
    assert caught.value.kind == kind


def test_no_herdr_app_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(_app.WindowError) as caught:
        _app.window()  # the suite's own PROGRAM is on no PATH
    assert caught.value.kind == "missing"


@pytest.mark.parametrize("broken", ["not-executable", "exec-format", "not-utf8"])
def test_a_broken_herdr_app_is_a_window_error_and_never_fails_a_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str
) -> None:
    """p1-r1: any OS error running herdr-app, and output that is not UTF-8, is a WindowError,
    so `dispatch_space` (R6) and the board's notes (R11) never raise on it."""
    program = tmp_path / "herdr-app"
    if broken == "not-executable":
        program.write_text("#!/bin/sh\necho '{}'\n")
        program.chmod(0o644)
    elif broken == "exec-format":
        program.write_bytes(b"\x00\x01garbage, no interpreter\n")
        program.chmod(0o755)
    else:
        program.write_text("#!/bin/sh\nprintf '\\377\\376{}'\n")
        program.chmod(0o755)
    monkeypatch.setattr(_app, "PROGRAM", str(program))
    with pytest.raises(_app.WindowError):
        _app.window()
    monkeypatch.setenv("HC_TERMINAL_ID", "t13")
    assert hc_visible.dispatch_space() is None
    notes = hc_visible.hidden_notes([{"address": "t20", "name": "w"}])
    assert "cannot tell" in notes["t20"] and "`hc attach t20`" in notes["t20"]


def test_every_call_ends_within_its_timeout(stub: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _app.TIMEOUT == 5  # R12
    _answer(stub, "{}")
    (stub / "sleep").write_text("5")
    monkeypatch.setattr(_app, "TIMEOUT", 0.2)
    with pytest.raises(_app.WindowError) as caught:
        _app.window()
    assert caught.value.kind == "timeout"


def test_a_tab_is_named_and_a_refusal_is_an_error(stub: Path) -> None:
    _answer(stub, (FIXTURES / "rename.json").read_text())
    _app.name_tab("adopt:tb:t13", "batch-a #1")
    assert (stub / "args").read_text() == "do tab.rename --id adopt:tb:t13 --name batch-a #1\n"
    _answer(stub, (FIXTURES / "error-no-tab.json").read_text(), rc=1)
    with pytest.raises(_app.WindowError) as caught:
        _app.name_tab("nosuchtab", "x")
    assert caught.value.kind == "refused"
