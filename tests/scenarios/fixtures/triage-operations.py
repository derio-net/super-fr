"""Write the fixture state of tests/scenarios/triage-operations.sh into the directory named by
argv[1] (spec 2027-01-batch-wave-operations, Verification): two repositories of the org scope
`example-org`, wave 7 live (a question open, CI running while the queue entry waits, a red PR,
an entry in a train, a gate before the merge, a batch with two issues a session works on, a
session gone, one that cannot be read), wave 6 with only gates left (a close-out started, a
closed-out batch whose gate is open, a pass label that was not counted), wave 5 finished, a
merged PR a gate holds that is no batch's, and a log of repeated lines. Written with the
candidate's own models, so the files are the ones fr reads; nothing reaches a forge.
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml
from fr.triage import activity
from fr.triage.model import Facts, Judgements
from fr.triage.scope_config import scope_id

STATE = Path(sys.argv[1])
ORG = "example-org"
W, G = f"{ORG}/widgets", f"{ORG}/gadgets"
AT = "2026-12-30T10:00:00Z"
MAIN = "9" * 40
DELIVERED = {
    "cursor": {"run": "r", "step": "deliver", "kind": "deliver-done", "unit": None,
               "pre_ops": False, "queue_evidence": False},
    "cursor_read": "read",
}  # fmt: skip
GREEN = {"pass": 5, "fail": 0, "pending": 0}


def pr(repo, n, bid, **kw):
    return {
        "repo": repo, "number": n, "title": f"pull {n}", "state": kw.pop("state", "OPEN"),
        "is_draft": kw.pop("is_draft", False), "url": f"https://github.com/{repo}/pull/{n}",
        "head_ref": f"feat/batch-{bid}", "head_oid": f"{n:x}" * 8,
        "created_at": "2026-12-30T10:30:00Z", "checks": kw.pop("checks", GREEN),
        "author": "operator", "cross_repo": False, **kw,
    }  # fmt: skip


def issue(repo, n, title, *, prs=(), state="open"):
    return {
        "repo": repo, "number": n, "title": title, "state": state,
        "url": f"https://github.com/{repo}/issues/{n}", "created_at": "2026-12-01T09:00:00Z",
        "author_association": "OWNER", "prs": list(prs),
    }  # fmt: skip


def dispatch(bid, runner="claude-cloud"):
    return {"kind": "dispatch", "at": AT, "runner": runner, "handle": "h",
            "branch": f"feat/batch-{bid}"}  # fmt: skip


CLOSEOUT = {"kind": "closeout", "at": "2026-12-30T12:00:00Z", "runner": "hand", "handle": "c"}
ARCHIVED = {**CLOSEOUT, "at": "2026-12-30T13:00:00Z", "archived": 900}

merged = {"state": "MERGED", "merged_at": "2026-12-30T11:00:00Z"}
loose = pr(G, 300, "elsewhere", labels=["gate:tester"], passes_counted=[], **merged)
issues = [
    issue(W, 1, "a question is open"),
    issue(W, 2, "CI runs while the queue waits", prs=[
        pr(W, 102, "w7-ci", labels=["approved-fr"], checks={"pass": 3, "fail": 0, "pending": 2},
           **DELIVERED)]),
    issue(W, 3, "a red PR", prs=[
        pr(W, 103, "w7-red", checks={"pass": 2, "fail": 1, "pending": 0}, **DELIVERED)]),
    issue(W, 4, "in the train", prs=[pr(W, 104, "w7-train", labels=["approved-fr"], **DELIVERED)]),
    issue(W, 5, "held before the merge", prs=[
        pr(W, 105, "w7-pre", labels=["gate:ops-pre"], **DELIVERED)]),
    issue(W, 6, "first of two"),
    issue(W, 7, "second of two"),
    issue(W, 8, "its session is gone"),
    issue(W, 9, "its session cannot be read"),
    issue(W, 10, "the queue holds it", prs=[pr(W, 110, "w7-queued", is_draft=True)]),
    issue(W, 15, "after another batch"),
    issue(W, 16, "its run is at a step", prs=[pr(W, 116, "w7-step", cursor={
        "run": "r7", "step": "implement-phase", "kind": "none", "unit": None, "pre_ops": False,
        "queue_evidence": False}, cursor_read="read")]),
    issue(G, 11, "tester after the merge", state="closed", prs=[
        pr(G, 201, "w6-tester", labels=["gate:tester"], passes_counted=[], **merged)]),
    issue(G, 12, "closed out, gate open", state="closed", prs=[
        pr(G, 202, "w6-closed", labels=["gate:ops-post@prod", "gate:tester@prod"],
           passes_counted=[], **merged)]),
    issue(G, 13, "a pass not counted", state="closed", prs=[
        pr(G, 203, "w6-uncounted", labels=["gate:tester", "gate:tester-passed"], **merged)]),
    issue(G, 14, "long done", state="closed", prs=[pr(G, 204, "w5-done", **merged)]),
]  # fmt: skip
facts = Facts.model_validate({
    "schema": 29, "scope": ORG, "kind": "org", "collected_at": "2026-12-30T14:00:00Z",
    "repos": [W, G], "issues": issues, "viewer": "operator", "gated_prs": [loose],
    "config": {W: {"queue": {"ci": "push"}}},
})  # fmt: skip
judged = {f"{r.split('/')[1]}#{i['number']}": {"tier": 1} for r in (W, G) for i in issues
          if i["repo"] == r}  # fmt: skip
batches = [
    {"id": "w7-question", "ids": ["widgets#1"], "events": [dispatch("w7-question", "nowhere")]},
    {"id": "w7-ci", "ids": ["widgets#2"], "events": [dispatch("w7-ci")]},
    {"id": "w7-red", "ids": ["widgets#3"], "events": [dispatch("w7-red")]},
    {"id": "w7-train", "ids": ["widgets#4"], "events": [dispatch("w7-train")]},
    {"id": "w7-pre", "ids": ["widgets#5"], "events": [dispatch("w7-pre")]},
    {"id": "w7-two", "ids": ["widgets#6", "widgets#7"], "events": [dispatch("w7-two")]},
    {"id": "w7-gone", "ids": ["widgets#8"], "events": [dispatch("w7-gone")]},
    {"id": "w7-unread", "ids": ["widgets#9"], "events": [dispatch("w7-unread", "nowhere")]},
    {"id": "w7-queued", "ids": ["widgets#10"], "events": [dispatch("w7-queued")]},
    {"id": "w7-after", "ids": ["widgets#15"], "after": ["w7-ci"]},
    {"id": "w7-step", "ids": ["widgets#16"], "events": [dispatch("w7-step")]},
    {"id": "w6-tester", "ids": ["gadgets#11"], "events": [dispatch("w6-tester"), CLOSEOUT]},
    {"id": "w6-closed", "ids": ["gadgets#12"], "events": [dispatch("w6-closed"), ARCHIVED]},
    {"id": "w6-uncounted", "ids": ["gadgets#13"], "events": [dispatch("w6-uncounted")]},
    {"id": "w5-done", "ids": ["gadgets#14"], "events": [dispatch("w5-done"), ARCHIVED]},
]
for b in batches:
    b["title"] = f"batch {b['id']}"
    b["wave"] = int(b["id"][1])
train = f"{104:x}" * 8
COMBO = "c0ffee" * 6 + "c0ff"
record = {
    "repo": W, "scope": scope_id(ORG), "base": MAIN, "events": [
        {"kind": "queue_open", "at": AT},
        {"kind": "queue_built", "at": "2026-12-30T13:30:00Z", "slot": 1, "sha": COMBO,
         "entry": {"batch": "w7-train"}, "head": train, "patch_id": "p", "base": MAIN,
         "parent": MAIN},
    ],
}  # fmt: skip
judgements = Judgements.model_validate({
    "schema": 21, "ranked_at": "2026-12-30", "tiers": [{"n": 1, "title": "Now"}],
    "issues": judged, "batches": batches, "queues": [record],
})  # fmt: skip

STATE.mkdir(parents=True, exist_ok=True)
(STATE / "facts.json").write_text(facts.model_dump_json(by_alias=True, indent=1))
(STATE / "judgements.yaml").write_text(
    yaml.safe_dump(
        judgements.model_dump(mode="json", by_alias=True, exclude_none=True), sort_keys=False
    )  # fmt: skip
)
(STATE / "sessions.yaml").write_text(yaml.safe_dump({"sessions": [
    {"item": f"{W}/run/batch-w7-two", "session": "s-two", "state": "working",
     "branch": "feat/batch-w7-two"},
    {"item": f"{W}/run/batch-w7-step", "session": "s-step", "state": "working",
     "branch": "feat/batch-w7-step"},
]}))  # fmt: skip

# A question open for 90 minutes on w7-question, whose runner cannot be read.
start = datetime(2026, 12, 30, 12, 30, tzinfo=UTC)
item = activity.Item(id=f"{W}/run/batch-w7-question")
flight = activity.Flight(
    batch="w7-question", repo=W, issues=(f"{W}#1",),
    forge=activity.Forge(read_at=start, step="implement-phase", step_read_at=start), items=(item,),
)  # fmt: skip
wait = activity.Wait(
    item=item.id, handle="t1", reason="question", changed_at=start, start=start, exact=True,
    confirmed_at=start,
)  # fmt: skip
seen = activity.Seen(status="blocked", reason="question", changed_at=start, handle="t1",
                     where="queue / w7-question", reach="hc attach t1")  # fmt: skip
entry = activity.Entry(
    flight=flight, waits=(wait,), forge_at=start,
    sessions={item.id: activity.Session(seen=seen, seen_at=start, since=start, exact=True,
                                         first_read_at=start)},
)  # fmt: skip
activity.save(STATE, activity.Record(observed_at=start, read_at=start,
                                     batches={"w7-question": entry}))  # fmt: skip

routine = [
    "action collect: 1 issue viewed, 11 carried over",
    f"action queue {W}: on 999999999999 · w7-train in train 999999999999 slot 1",
    "pass quiet: 3 probes unchanged",
]
log = []
for minute in range(0, 40, 4):
    log += [f"2026-12-30T13:{minute:02d}:{k:02d}Z {line}" for k, line in enumerate(routine)]
log += [
    "2026-12-30T13:41:00Z refusal the driver refused: <b>a reason</b>",
    "2026-12-30T13:42:00Z action warn w7-red: CI failing",
    "2026-12-30T13:43:00Z action dispatch w7-two: started",
]
(STATE / "drive.log").write_text("\n".join(log) + "\n")
print(json.dumps({"batches": len(batches), "log": len(log)}))
