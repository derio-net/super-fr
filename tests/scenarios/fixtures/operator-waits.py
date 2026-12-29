"""SYNTHETIC hc state for the operator-waits scenario; every terminal answer replays
tests/fixtures/hc.

Run with hc's arguments by the stub `hc` on PATH, it answers `get` and `ls` from the live
captures (`omp-blocked-question.json`, `omp-working.json`, `omp-done.json`) with only the
address, name, labels and status put in, and fails every `get` while `fail` is set in the state
file. Run with `walk`, it drives the INSTALLED fr's session watch (spec
2026-12-batch-operator-wait-alerts R1-R7, R17) through its seam: a clock this file sets, no
thread, the `herdr-core` runner reading the stub. No real hc, harness or forge runs.
"""

from __future__ import annotations

import json
import os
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
    out = json.loads((HC / CAPTURES[term["phase"]]).read_text())
    out.update(address=term["address"], name=term["name"], state="live", status_ms=term["ms"])
    out["labels"] = {"fr_item": term["item"], "where": term["where"]}
    if term["phase"] == "permission":
        out["status"] = {**out["status"], "kind": "permission"}
    return out


def hc(args: list[str]) -> None:
    data = _state()
    verb = args[0]
    if verb == "get":
        if data.get("fail"):
            print(
                json.dumps({"error": {"kind": "timeout", "message": "hc timed out"}}),
                file=sys.stderr,
            )
            sys.exit(1)
        ref = args[1]
        for term in data["terminals"]:
            if ref in (term["address"], term["name"]):
                print(json.dumps(_info(term)))
                return
        envelope = json.loads((HC / "error-not-found.json").read_text())
        print(json.dumps(envelope), file=sys.stderr)
        sys.exit(3)
    if verb == "ls":
        want = next(a.split("=", 1)[1] for a in args if a.startswith("fr_item="))
        listed = [
            {"address": t["address"], "name": t["name"], "state": "live"}
            for t in data["terminals"]
            if t["item"] == want
        ]
        print(json.dumps({"terminals": listed}))
        return
    raise SystemExit(f"the operator-waits stub hc takes no `{verb}`")


# ------------------------------------------------------------------ the walk

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
ALL = frozenset({"asks", "allow", "peer"})  # the batches the summary counts in flight


def _ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def walk() -> None:
    from fr.commands import triage_kanban_cmd
    from fr.triage import activity
    from fr.triage.session_watch import SessionWatch
    from fr_herdr.runner import agent_name

    state_dir = Path(os.environ["SCENARIO_STATE"])
    out_log = Path(os.environ["SCENARIO_OUT"])
    clock = [T0]
    said: list[str] = []

    def say(kind: str, line: str) -> None:
        said.append(f"{kind} {line}")
        with out_log.open("a") as f:
            f.write(f"{kind} {line}\n")

    def item(bid: str) -> str:
        return f"{REPO}/run/batch-{bid}"

    def term(bid: str, phase: str, at: datetime, address: str) -> dict:
        return {
            "address": address, "name": agent_name(item(bid)), "item": item(bid),
            "where": f"drive-wave-1 / batch-{bid}", "phase": phase, "ms": _ms(at),
        }  # fmt: skip

    hc_state = {
        "terminals": [
            term("asks", "question", T0 - timedelta(minutes=3), "t11"),
            term("allow", "permission", T0 - timedelta(minutes=1), "t12"),
            term("peer", "working", T0 - timedelta(minutes=9), "t13"),
        ]
    }
    _save(hc_state)

    def flight(bid: str, **forge: object) -> activity.Flight:
        return activity.Flight(
            batch=bid, repo=REPO, issues=(f"{REPO}#{len(bid)}",),
            forge=activity.Forge(read_at=clock[0], **forge),  # type: ignore[arg-type]
            items=(activity.Item(id=item(bid), runner="herdr-core", repo=REPO),),
        )  # fmt: skip

    def published(**forge: dict) -> activity.Published:
        flights = tuple(flight(b, **forge.get(b, {})) for b in ("asks", "allow", "peer"))
        return activity.Published(flights, frozenset({REPO}))

    def watcher() -> SessionWatch:
        return SessionWatch(
            state_dir, lambda: clock[0], None,
            lambda name: triage_kanban_cmd.session_reader(name), say,
        )  # fmt: skip

    def waits(lines: list[str]) -> list[str]:
        return [x for x in lines if x.startswith("wait ")]

    def check(ok: bool, what: str) -> None:
        if not ok:
            raise SystemExit(f"FAIL: {what}\nsaid: {said}")

    # two forms and a working peer
    watch = watcher()
    watch.publish(published())
    check(watch.tick(), "the first look")
    check(len(waits(said)) == 2, "one line for each form that opened")
    check(
        watch.breakdown(ALL) == "1 working, 2 wait for your answer, longest 3m",
        f"the breakdown: {watch.breakdown(ALL)}",
    )
    record, _ = activity.load(state_dir)
    starts = sorted(w.start for e in record.batches.values() for w in activity.open_waits(e))
    check(starts == [T0 - timedelta(minutes=3), T0 - timedelta(minutes=1)], "ages from hc")

    # a restart: the record carries the waits; nothing is said again and the ages go on
    clock[0] = T0 + timedelta(minutes=2)
    before = len(said)
    watch = watcher()
    check(watch.tick() and len(said) == before, "a restart says no wait again")
    check("longest 5m" in watch.breakdown(ALL), "the age goes on over a restart")

    # a failed read ends nothing and shows when the wait was last confirmed; a reconnect
    hc_state["fail"] = True
    _save(hc_state)
    clock[0] = T0 + timedelta(minutes=4)
    watch.tick()
    entry = activity.load(state_dir)[0].batches["asks"]
    line = activity.fact_line(activity.headline(entry, clock[0]), clock[0])
    check(line == "waits for your answer (question) 7m, last seen 10:02 UTC", line)
    check(len(said) == before, "a failed read ends no wait")
    hc_state["fail"] = False
    _save(hc_state)
    clock[0] = T0 + timedelta(minutes=5)
    watch.tick()
    check(len(waits(said)) == 2, "a reconnect finds the same waits")

    # a repo no pass could read keeps its batches and their waits
    watch.publish(activity.Published((), frozenset()))
    watch.tick()
    check(set(activity.load(state_dir)[0].batches) == {"asks", "allow", "peer"}, "unread repo")
    watch.publish(published())

    # CI runs while the question waits, then the PR is in the queue: the wait stays first
    watch.publish(published(asks={"head": "h1", "ci_running": True}))
    watch.tick()
    facts = [f.kind for f in activity.activities(watch.record.batches["asks"], clock[0])]
    check(facts == ["wait", "ci"], f"a wait with CI: {facts}")
    watch.publish(published(asks={"head": "h1", "queue": "ready"}))
    watch.tick()
    facts = [f.kind for f in activity.activities(watch.record.batches["asks"], clock[0])]
    check(facts == ["wait", "queue"], f"a wait in the queue: {facts}")
    check(len(waits(said)) == 2, "the forge moving ends no wait")

    # a replaced session: another terminal for the same item is a new wait
    clock[0] = T0 + timedelta(minutes=6)
    hc_state["terminals"][1] = term("allow", "permission", clock[0], "t22")
    _save(hc_state)
    watch.tick()
    check(any("allow" in x and "replaced" in x for x in waits(said)), "the replacement ends it")

    # an answer, then a second question in the same session: a new wait with its own age
    clock[0] = T0 + timedelta(minutes=7)
    hc_state["terminals"][0] = term("asks", "working", clock[0], "t11")
    _save(hc_state)
    watch.tick()
    check(waits(said)[-1].startswith("wait wait ended: asks"), f"answered: {waits(said)[-1]}")
    clock[0] = T0 + timedelta(minutes=8)
    hc_state["terminals"][0] = term("asks", "question", clock[0], "t11")
    _save(hc_state)
    watch.tick()
    check("asks" in waits(said)[-1] and "(question) 0m;" in waits(said)[-1], "a second question")

    # the same wait seen again after its session looked gone keeps its age
    clock[0] = T0 + timedelta(minutes=9)
    kept = hc_state["terminals"][0]
    hc_state["terminals"] = hc_state["terminals"][1:]
    _save(hc_state)
    watch.tick()
    hc_state["terminals"].insert(0, kept)
    _save(hc_state)
    clock[0] = T0 + timedelta(minutes=10)
    watch.tick()
    check(waits(said)[-1].startswith("wait wait again: asks"), "seen again")
    check("(question) 2m;" in waits(said)[-1], "seen again with its age")

    # the text of the question is nowhere: not in a file, not in what was said
    for path in state_dir.rglob("*"):
        if path.is_file():
            check(QUESTION_TEXT not in path.read_text(errors="replace"), f"text in {path}")
    check(all(QUESTION_TEXT not in x for x in said), "text in the output")
    print("\n".join(said))


if __name__ == "__main__":
    if sys.argv[1:] == ["walk"]:
        walk()
    else:
        hc(sys.argv[1:])
