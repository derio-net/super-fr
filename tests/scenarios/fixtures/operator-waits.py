"""SYNTHETIC hc state for the operator-waits scenario; every terminal answer replays
tests/fixtures/hc.

Run with hc's arguments by the stub `hc` on PATH, it answers `get`, `ls`, `read` and `send`
from the live captures (`omp-blocked-question.json`, `omp-working.json`, `omp-done.json`,
`shell.json`, and the screens `omp-done.txt` and `omp-draft-box.txt`) with only the address,
name, labels, parent and status put in. It fails every `get` while `fail` is set in the state
file, refuses a send to a terminal with a form open as hc does (`error-blocked.json`), kills
its caller on a send while `kill_on_send` is set, and logs each call's verb and terminal.

Run with `walk`, it drives the INSTALLED fr's session watch (spec
2026-12-batch-operator-wait-alerts R1-R7, R17) through its seam: a clock this file sets, no
thread, the `herdr-core` runner reading the stub. `notices` and `after-kill` do the same with
notices to the orchestrator (R9-R17); `notices` ends killed between a saved intent and its
send, and `after-kill` starts from what it left. `drive-world` writes what the installed `fr
triage batch drive` reads (the stub hc's terminals, the scope's files, the stub forge's world),
and `drive-check` reads what it did. No real hc, harness or forge runs.
"""

from __future__ import annotations

import json
import os
import signal
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

HC = Path(__file__).resolve().parents[2] / "fixtures/hc"
REPO = "example/alpha"
QUESTION_TEXT = json.loads((HC / "omp-blocked-question.json").read_text())["status"]["msg"]


def _state_file() -> Path:
    return Path(os.environ["HC_STUB_STATE"])


def _state() -> dict:
    return json.loads(_state_file().read_text())


def _save(data: dict) -> None:
    _state_file().write_text(json.dumps(data))


# ------------------------------------------------------------------ the stub hc

CAPTURES = {
    "question": "omp-blocked-question.json",
    "permission": "omp-blocked-question.json",
    "working": "omp-working.json",
    "done": "omp-done.json",
}


def _info(term: dict) -> dict:
    if "capture" in term:  # the orchestrator's side: a terminal as captured
        out = json.loads((HC / term["capture"]).read_text())
        out.update(address=term["address"], name=term["address"], state="live")
        out.update(labels=term.get("labels", {}), parent=term.get("parent"))
        return out
    out = json.loads((HC / CAPTURES[term["phase"]]).read_text())
    out.update(address=term["address"], name=term["name"], state="live", status_ms=term["ms"])
    out["labels"] = {"fr_item": term["item"], "where": term["where"]}
    if term["phase"] == "permission":
        out["status"] = {**out["status"], "kind": "permission"}
    return out


def _refuse(capture: str, code: int) -> None:
    print(json.dumps(json.loads((HC / capture).read_text())), file=sys.stderr)
    sys.exit(code)


def _all(data: dict) -> list[dict]:
    return [*data["terminals"], *data.get("others", [])]


def _find(data: dict, ref: str) -> dict | None:
    return next((t for t in _all(data) if ref in (t["address"], t.get("name"))), None)


def hc(args: list[str]) -> None:
    data = _state()
    verb = args[0]
    with Path(f"{_state_file()}.calls").open("a") as log:
        log.write(f"{verb} {args[1] if len(args) > 1 else ''}\n")
    if verb == "get":
        if data.get("fail"):
            print(
                json.dumps({"error": {"kind": "timeout", "message": "hc timed out"}}),
                file=sys.stderr,
            )
            sys.exit(1)
        term = _find(data, args[1])
        if term is None:
            _refuse("error-not-found.json", 3)
        print(json.dumps(_info(term)))
        return
    if verb == "ls":
        key, _, want = args[args.index("--label") + 1].partition("=")
        listed = [
            {"address": t["address"], "name": t.get("name", t["address"]), "state": "live"}
            for t in _all(data)
            if _info(t)["labels"].get(key) == want
        ]
        print(json.dumps({"terminals": listed}))
        return
    if verb == "read":
        term = _find(data, args[1])
        if term is None or "screen" not in term:
            _refuse("error-not-found.json", 3)
        print(json.dumps({"text": (HC / term["screen"]).read_text()}))
        return
    if verb == "send":
        assert "--force" not in args, args
        term = _find(data, args[1])
        if term is None:
            _refuse("error-not-found.json", 3)
        if (_info(term).get("status") or {}).get("state") == "blocked":
            _refuse("error-blocked.json", 9)
        if data.get("kill_on_send"):
            os.kill(os.getppid(), signal.SIGKILL)  # the driver dies before anything is typed
            sys.exit(1)
        data.setdefault("sent", []).append({"to": args[1], "text": args[2]})
        _save(data)
        print((HC / "send-started-omp.json").read_text())
        return
    raise SystemExit(f"the operator-waits stub hc takes no `{verb}`")


# ------------------------------------------------------------------ the walk

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
ALL = frozenset({"asks", "allow", "peer"})  # the batches the summary counts in flight


def _ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def walk() -> None:
    """The record and the output with no notice given: the waits, the ages, the breakdown."""
    from fr.triage import activity

    w = Notices(state_dir=Path(os.environ["SCENARIO_STATE"]), notices=False)
    hc_state = {
        "terminals": [
            _worker("asks", "question", T0 - timedelta(minutes=3), "t11"),
            _worker("allow", "permission", T0 - timedelta(minutes=1), "t12"),
            _worker("peer", "working", T0 - timedelta(minutes=9), "t13"),
        ]
    }
    _save(hc_state)

    # two forms and a working peer
    watch = w.watcher()
    watch.publish(_flights(w.now()))
    w.check(watch.tick(), "the first look")
    w.check(len(w.lines()) == 2, "one line for each form that opened")
    w.check(
        watch.breakdown(ALL) == "1 working, 2 wait for your answer, longest 3m",
        f"the breakdown: {watch.breakdown(ALL)}",
    )
    record, _ = activity.load(w.state_dir)
    starts = sorted(x.start for e in record.batches.values() for x in activity.open_waits(e))
    w.check(starts == [T0 - timedelta(minutes=3), T0 - timedelta(minutes=1)], "ages from hc")

    # a restart: the record carries the waits; nothing is said again and the ages go on
    w.at(2)
    before = len(w.said)
    watch = w.watcher()
    w.check(watch.tick() and len(w.said) == before, "a restart says no wait again")
    w.check("longest 5m" in watch.breakdown(ALL), "the age goes on over a restart")

    # a failed read ends nothing and shows when the wait was last confirmed; a reconnect
    hc_state["fail"] = True
    _save(hc_state)
    w.at(4)
    watch.tick()
    entry = activity.load(w.state_dir)[0].batches["asks"]
    line = activity.fact_line(activity.headline(entry, w.now()), w.now())
    w.check(line == "waits for your answer (question) 7m, last seen 10:02 UTC", line)
    w.check(len(w.lines()) == 2, "a failed read ends no wait")
    hc_state["fail"] = False
    _save(hc_state)
    w.at(5)
    watch.tick()
    w.check(len(w.lines()) == 2, "a reconnect finds the same waits")

    # a repo no pass could read keeps its batches and their waits
    watch.publish(activity.Published((), frozenset()))
    watch.tick()
    w.check(set(activity.load(w.state_dir)[0].batches) == {"asks", "allow", "peer"}, "unread repo")
    watch.publish(_flights(w.now()))

    # CI runs while the question waits, then the PR is in the queue: the wait stays first
    watch.publish(_flights(w.now(), asks={"head": "h1", "ci_running": True}))
    watch.tick()
    facts = [f.kind for f in activity.activities(watch.record.batches["asks"], w.now())]
    w.check(facts == ["wait", "ci"], f"a wait with CI: {facts}")
    watch.publish(_flights(w.now(), asks={"head": "h1", "queue": "ready"}))
    watch.tick()
    facts = [f.kind for f in activity.activities(watch.record.batches["asks"], w.now())]
    w.check(facts == ["wait", "queue"], f"a wait in the queue: {facts}")
    w.check(len(w.lines()) == 2, "the forge moving ends no wait")

    # a replaced session: another terminal for the same item is a new wait
    w.at(6)
    hc_state["terminals"][1] = _worker("allow", "permission", w.now(), "t22")
    _save(hc_state)
    watch.tick()
    w.check(any("allow" in x and "replaced" in x for x in w.lines()), "the replacement ends it")

    # an answer, then a second question in the same session: a new wait with its own age
    w.at(7)
    hc_state["terminals"][0] = _worker("asks", "working", w.now(), "t11")
    _save(hc_state)
    watch.tick()
    w.check(w.lines()[-1].startswith("wait wait ended: asks"), f"answered: {w.lines()[-1]}")
    w.at(8)
    hc_state["terminals"][0] = _worker("asks", "question", w.now(), "t11")
    _save(hc_state)
    watch.tick()
    w.check("asks" in w.lines()[-1] and "(question) 0m;" in w.lines()[-1], "a second question")

    # the same wait seen again after its session looked gone keeps its age
    w.at(9)
    kept = hc_state["terminals"][0]
    hc_state["terminals"] = hc_state["terminals"][1:]
    _save(hc_state)
    watch.tick()
    hc_state["terminals"].insert(0, kept)
    _save(hc_state)
    w.at(10)
    watch.tick()
    w.check(w.lines()[-1].startswith("wait wait again: asks"), "seen again")
    w.check("(question) 2m;" in w.lines()[-1], "seen again with its age")

    # the text of the question is nowhere: not in a file, not in what was said
    for path in w.state_dir.rglob("*"):
        if path.is_file():
            w.check(QUESTION_TEXT not in path.read_text(errors="replace"), f"text in {path}")
    w.check(all(QUESTION_TEXT not in x for x in w.said), "text in the output")
    print("\n".join(w.said))


# ------------------------------------------------------------------ the notices (R9-R17)

ALERT_CODE = (
    "import sys; names = [x.split()[1] for x in sys.argv[4].splitlines() if x.startswith('- ')]; "
    "open(sys.argv[1], 'a').write(' '.join([sys.argv[2], sys.argv[3], *names]) + '\\n')"
)


class Notices:
    """The walks' world, shared by every scenario: the clock (`now`; here *minutes* after T0),
    the output, the stub's state, and the session watch built as the driver builds it, with
    the scope's `alert` command when *alerts* names a log. Without *notices* it gives none.
    Each `watcher()` is the driver started again on the same record."""

    def __init__(
        self, minutes: float = 0, state_dir: Path | None = None, notices: bool = True
    ) -> None:
        from fr.triage import scope_config
        from fr.triage.model import Scope

        self.state_dir = state_dir or Path(os.environ["SCENARIO_STATE"]) / "notices"
        self.out_log = Path(os.environ["SCENARIO_OUT"])
        self.clock = [T0 + timedelta(minutes=minutes)]
        self.said: list[str] = []
        scope = Scope(kind="repo", target=REPO)
        self.scope_id = scope_config.scope_id(scope)
        self.notices = notices
        self.alert = None
        alerts = os.environ.get("SCENARIO_ALERTS")
        if alerts:
            argv = [sys.executable, "-c", ALERT_CODE, alerts, "{level}", "{count}", "{text}"]
            config = scope_config.ScopeConfig(alert=argv)

            def alert(level: str, count: int, text: str) -> str | None:
                return scope_config.run_alert(
                    scope, config, self.state_dir, level=level, count=count, text=text
                )

            self.alert = alert

    def now(self) -> datetime:
        return self.clock[0]

    def say(self, kind: str, line: str) -> None:
        self.said.append(f"{kind} {line}")
        with self.out_log.open("a") as f:
            f.write(f"{kind} {line}\n")

    def at(self, minutes: float) -> None:
        self.clock[0] = T0 + timedelta(minutes=minutes)

    def watcher(self, **kw: object):  # noqa: ANN201 - the installed fr's SessionWatch
        from fr.commands import triage_kanban_cmd
        from fr.triage.session_watch import SessionWatch

        return SessionWatch(
            self.state_dir, self.now, None, triage_kanban_cmd.runner_access, self.say,
            scope_id=self.scope_id if self.notices else None,
            alert_command=lambda: self.alert, **kw,
        )  # fmt: skip

    def restart(self) -> object:
        watch = self.watcher()
        self.check(watch.tick(), "a tick after a restart")
        return watch

    def sent(self) -> list[dict]:
        return _state().get("sent", [])

    def lines(self) -> list[str]:
        return [x for x in self.said if x.startswith("wait ")]

    def check(self, ok: bool, what: str) -> None:
        if not ok:
            raise SystemExit(f"FAIL: {what}\nsaid: {self.said}\nsent: {self.sent()}")


def _orchestrator(scope_id: str, capture: str = "omp-done.json", **kw: object) -> dict:
    return {
        "address": "t5", "capture": capture, "screen": "omp-done.txt",
        "labels": {"fr_orchestrator": scope_id}, **kw,
    }  # fmt: skip


def _flights(published_at: datetime, **forge: dict):  # noqa: ANN202 - the installed fr's Published
    """The three batches as a pass publishes them, with the *forge* side given by batch."""
    from fr.triage import activity

    def flight(bid: str) -> activity.Flight:
        return activity.Flight(
            batch=bid, repo=REPO, issues=(f"{REPO}#{len(bid)}",),
            forge=activity.Forge(read_at=published_at, **forge.get(bid, {})),
            items=(activity.Item(id=f"{REPO}/run/batch-{bid}", runner="herdr-core", repo=REPO),),
        )  # fmt: skip

    return activity.Published(
        tuple(flight(b) for b in ("asks", "allow", "peer")), frozenset({REPO})
    )


def _worker(bid: str, phase: str, at: datetime, address: str, repo: str = REPO) -> dict:
    from fr_herdr.runner import agent_name

    item = f"{repo}/run/batch-{bid}"
    return {
        "address": address, "name": agent_name(item), "item": item,
        "where": f"drive-wave-1 / batch-{bid}", "phase": phase, "ms": _ms(at),
    }  # fmt: skip


def notices() -> None:
    """Notices at 0, 5 and 15 minutes over restarts just before and after each deadline, a draft
    and a form in the orchestrator's box, an answer; ends killed between an intent and its
    send."""
    w = Notices(0)
    data = {
        "terminals": [
            _worker("asks", "question", T0 - timedelta(minutes=1), "t11"),
            _worker("allow", "permission", T0, "t12"),
            _worker("peer", "working", T0 - timedelta(minutes=9), "t13"),
        ],
        "others": [_orchestrator(w.scope_id), {"address": "t0", "capture": "shell.json"}],
    }
    _save(data)
    watch = w.watcher()
    watch.publish(_flights(w.now()))
    w.check(watch.tick(), "the first look")
    (first,) = (s["text"] for s in w.sent())
    w.check("- asks (" in first and "- allow (" in first, "one message names both waits")
    w.check("- peer (" not in first and "2 workers wait" in first, "and not the working peer")
    w.check(
        len(w.lines()) == 2 and all("new notice delivered to t5" in x for x in w.lines()),
        "each new wait's line is its notice's",
    )
    for minutes, count, what in [
        (3.98, 1, "just before the reminder"),
        (4.02, 2, "just after the reminder"),
        (4.98, 2, "just before the second reminder"),
        (5.02, 3, "just after the second reminder"),
    ]:
        w.at(minutes)
        w.restart()
        w.check(len(w.sent()) == count, f"a restart {what}")
    w.check("- asks (" in w.sent()[1]["text"] and "- allow (" not in w.sent()[1]["text"], "own")
    w.check("escalation at 15m" in w.sent()[1]["text"], "the reminder says when it escalates")

    # a draft in the orchestrator's box: nothing typed, said once, sent once it is gone
    data = _state()
    data["others"][0]["screen"] = "omp-draft-box.txt"
    _save(data)
    w.at(13.98)
    watch = w.restart()
    said = len(w.lines())
    w.at(14.02)
    watch.tick()  # type: ignore[attr-defined]
    w.check(len(w.sent()) == 3, "a draft gets nothing typed")
    w.check(
        "escalation notice undelivered: the input box of terminal t5 holds text" in w.lines()[-1],
        "a draft is said",
    )
    w.at(14.3)
    watch.tick()  # type: ignore[attr-defined]
    w.check(len(w.lines()) == said + 1, "the same reason is said once")
    data = _state()
    data["others"][0]["screen"] = "omp-done.txt"
    _save(data)
    w.at(14.6)  # a notice that did not arrive is tried again 15 s after its last try
    watch.tick()  # type: ignore[attr-defined]
    w.check(len(w.sent()) == 4 and "escalation notice delivered" in w.lines()[-1], "then sent")

    # the orchestrator's own form open: nothing typed, its screen not even read
    data = _state()
    data["others"][0]["capture"] = "omp-blocked-question.json"
    _save(data)
    reads = _calls().count("read t5")
    w.at(15.02)
    watch = w.restart()
    w.check(len(w.sent()) == 4 and "is blocked (question)" in w.lines()[-1], "its own form")
    w.check(_calls().count("read t5") == reads, "a blocked orchestrator's screen is not read")
    data = _state()
    data["others"][0]["capture"] = "omp-done.json"
    _save(data)
    w.at(15.3)
    watch.tick()  # type: ignore[attr-defined]
    w.check(len(w.sent()) == 5 and "- allow (" in w.sent()[4]["text"], "sent once it is answered")

    # an answer ends that wait's reminders
    data = _state()  # the sends so far are in it
    data["terminals"][0] = _worker("asks", "working", T0 + timedelta(minutes=16), "t11")
    _save(data)
    w.at(16)
    watch.tick()  # type: ignore[attr-defined]
    w.check(w.lines()[-1].startswith("wait wait ended: asks"), "the answer ends the wait")

    # a second question, and the driver killed between its saved intent and the send
    data = _state()
    data["terminals"][0] = _worker("asks", "question", T0 + timedelta(minutes=17), "t11")
    data["kill_on_send"] = True
    _save(data)
    w.at(17)
    watch.tick()  # type: ignore[attr-defined]
    raise SystemExit("FAIL: the send was to kill this process")


def after_kill() -> None:
    """The start after the kill: the cut notice is unsure and never sent again at its level;
    then two labels, a lost orchestrator and a repo no pass could read."""
    from fr.triage import activity

    w = Notices(17.5)
    data = _state()
    data["kill_on_send"] = False
    _save(data)
    watch = w.watcher()
    w.check(
        len(w.lines()) == 1
        and "new notice unsure" in w.lines()[0]
        and "not sent again" in w.lines()[0],
        "the notice the kill cut is unsure",
    )
    watch.tick()
    w.check(len(w.sent()) == 5, "and not sent again at its level")
    w.at(22.1)
    watch.tick()
    w.check(len(w.sent()) == 6 and "- asks (" in w.sent()[5]["text"], "the next level is sent")

    # two labelled orchestrators: the label does not decide; the driver's parent does
    data = _state()
    data["others"] = [
        _orchestrator(w.scope_id),
        {**_orchestrator(w.scope_id), "address": "t6"},
        {"address": "t0", "capture": "shell.json", "parent": "t5"},
    ]
    data["terminals"][2] = _worker("peer", "question", T0 + timedelta(minutes=23), "t13")
    _save(data)
    w.at(23)
    watch.tick()
    w.check(len(w.sent()) == 7 and w.sent()[6]["to"] == "t5", "sent to the driver's parent")
    w.check("the label does not decide" in w.lines()[-1], "two labels are said with the notice")

    # a lost orchestrator, then a repo no pass could read: the deadlines go on
    data = _state()
    data["others"] = []
    _save(data)
    w.at(28.1)
    watch.tick()
    w.check(len(w.sent()) == 7 and "hc has no terminal t0" in w.lines()[-1], "no orchestrator")
    watch.publish(activity.Published((), frozenset()))
    w.at(32.2)
    watch.tick()
    w.at(38.1)
    watch.tick()
    record, _ = activity.load(w.state_dir)
    w.check(set(record.batches) == {"asks", "allow", "peer"}, "an unread repo keeps its batches")
    w.check(len(w.sent()) == 7, "nothing is typed with no orchestrator")
    data = _state()
    data["others"] = [_orchestrator(w.scope_id), {"address": "t0", "capture": "shell.json"}]
    _save(data)
    w.at(38.5)
    watch.tick()
    last = w.sent()[-1]["text"]
    w.check(len(w.sent()) == 8 and last.count("escalation.") == 2, "both escalations, at once")
    w.check("- asks (" in last and "- peer (" in last, "the message names both")

    # a worker's terminal gets no call but `get`; the alert command ran once per wait and level
    workers = {ref for t in data["terminals"] for ref in (t["address"], t["name"])}
    for line in _calls():
        verb, _, ref = line.partition(" ")
        w.check(ref not in workers or verb == "get", f"a worker got `{line}`")
    runs = Path(os.environ["SCENARIO_ALERTS"]).read_text().splitlines()
    w.check(
        runs
        == [
            "escalation 1 asks",  # undelivered for a draft, then delivered: once
            "escalation 1 allow",  # undelivered for the orchestrator's own form
            "new 1 asks",  # the unsure notice the kill cut
            "reminder 1 peer",  # undelivered with no orchestrator, tried each tick
            "escalation 1 asks",  # the second question's own
            "escalation 1 peer",
        ],
        f"the alert command runs once per wait and level: {runs}",
    )
    print("\n".join(w.said))


def _calls() -> list[str]:
    path = Path(f"{_state_file()}.calls")
    return path.read_text().splitlines() if path.exists() else []


# ------------------------------------------------------------------ the installed drive

DRIVE_REPO = "derio-net/super-fr"  # the one repo of the stub forge's captures
DRIVE_JUDGEMENTS = """\
schema: 9
tiers: [{n: 1, title: Now}]
issues:
  super-fr#1074: {tier: 1}
batches:
  - id: asks
    title: asks
    ids: ["super-fr#1074"]
    wave: 1
    events:
      - {kind: dispatch, at: 2026-10-07T05:00:00Z, runner: herdr-core, handle: t11,
         branch: feat/batch-asks}
"""


def drive_world(state_dir: str, bare: str, config: str) -> None:
    """One batch with an open pull request, whose session has waited for 16 minutes; the
    orchestrator labelled for the scope; and `scope.yaml` with the `alert` command."""
    from fr.triage import scope_config
    from fr.triage.model import Scope

    sid = scope_config.scope_id(Scope(kind="repo", target=DRIVE_REPO))
    asked = datetime.now(UTC) - timedelta(minutes=16)
    worker = _worker("asks", "question", asked, "t11", DRIVE_REPO)
    shell = {"address": "t0", "capture": "shell.json"}
    _save({"terminals": [worker], "others": [_orchestrator(sid), shell]})
    state = Path(state_dir)
    alerts = str(state / "alert.log")
    argv = [sys.executable, "-c", ALERT_CODE, alerts, "{level}", "{count}", "{text}"]
    (state / "scope.yaml").write_text(json.dumps({"alert": argv}))
    (state / "judgements.yaml").write_text(DRIVE_JUDGEMENTS)
    pr = {"branch": "feat/batch-asks", "draft": False, "labels": [], "merged": False}
    world = {"bare": bare, "config": config, "label_defined": True, "pr": pr,
             "labels_made": ["ready-fr"], "issue_labels": [], "comments": [],
             "pending": []}  # fmt: skip
    Path(os.environ["FAKE_FORGE"]).write_text(json.dumps(world))


def drive_check(state_dir: str) -> None:
    """One escalation to the orchestrator and one run of the alert command, over every pass;
    the worker's terminal got no call but `get`."""
    texts = [s["text"] for s in _state().get("sent", []) if s["to"] == "t5"]
    if len(texts) != 1 or "- asks (" not in texts[0] or "escalation." not in texts[0]:
        raise SystemExit(f"FAIL: not one escalation: {_state().get('sent')}")
    runs = (Path(state_dir) / "alert.log").read_text()
    if runs != "escalation 1 asks\n":
        raise SystemExit(f"FAIL: the alert command of scope.yaml: {runs!r}")
    worker = _state()["terminals"][0]
    for line in _calls():
        verb, _, ref = line.partition(" ")
        if ref in (worker["address"], worker["name"]) and verb != "get":
            raise SystemExit(f"FAIL: the worker got `{line}`")


# ------------------------------------------------------------------ the live walk's driver


class LiveNotices(Notices):
    """The live walk's world: the real clock moved on by the seconds in `$SCENARIO_OFFSET`
    (the walk's own seam, so the 5 and 15 minute deadlines come in seconds), real hc."""

    def now(self) -> datetime:
        offset = float(Path(os.environ["SCENARIO_OFFSET"]).read_text() or 0)
        return datetime.now(UTC) + timedelta(seconds=offset)


def live_watch() -> None:
    """The candidate's driver watch over the live walk's sessions, in its thread, until a
    SIGTERM (a clean stop) or a SIGKILL (the walk's kill)."""
    w = LiveNotices(state_dir=Path(os.environ["SCENARIO_STATE"]))
    watch = w.watcher(interval=2.0)
    watch.publish(_flights(w.now()))
    stopped: list[int] = []
    signal.signal(signal.SIGTERM, lambda *_: stopped.append(1))
    watch.start()
    while not stopped:
        signal.pause()
    watch.stop()


def names() -> None:
    """Each live session's item id and terminal name, as the runner finds them."""
    from fr_herdr.runner import agent_name

    for bid in ("asks", "allow", "peer"):
        item = f"{REPO}/run/batch-{bid}"
        print(bid, item, agent_name(item))


if __name__ == "__main__":
    modes = {"walk": walk, "notices": notices, "after-kill": after_kill}
    modes |= {"live-watch": live_watch, "names": names}
    drives = {"drive-world": drive_world, "drive-check": drive_check}
    if sys.argv[1:2] and sys.argv[1] in modes and len(sys.argv) == 2:
        modes[sys.argv[1]]()
    elif sys.argv[1:2] and sys.argv[1] in drives:
        drives[sys.argv[1]](*sys.argv[2:])
    else:
        hc(sys.argv[1:])
