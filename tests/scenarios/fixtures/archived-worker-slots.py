"""SYNTHETIC worlds for tests/scenarios/archived-worker-slots.sh (super-fr#2383, candidate
scenario).

`world <state dir>` writes what the INSTALLED `fr triage batch drive` reads: the scope's
`judgements.yaml`, the stub hc's terminals (tests/scenarios/fixtures/herdr-core.py keeps them)
and the stub forge's world (merge-train-label-gate's fake gh, `$FAKE_FORGE`): its merged pull
requests and its member issues. `live <state dir>` adds a batch in flight on the old `herdr`
runner. `events <state dir> <batch>` prints a batch's events, one kind and time a line. No real
hc, herdr, harness or forge runs.

Wave 40 as the driver met it: `a1` (wave 20) and `a2` (wave 28) were dispatched on the old
`herdr` runner weeks ago and merged; their collected close-out's pull request was closed
unmerged, and their archive reached the placement branch another way, so the driver before
this change adopted them on every pass: each holds 40 `closeout` events recorded as archived,
the last a minute ago, and as many claim releases. `late` and `owed` (wave 30) ran on herdr-core;
each has one close-out event of that closed pull request, not archived. The scenario puts the
archive of `late` on the placement branch and not that of `owed`. `work` works on herdr-core;
`new` waits to start.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO = "derio-net/super-fr"
LAUNCH = "{runner: %s, harness: claude, model: claude-opus-5-5}"
OLD = "2026-10-07T05:00:00Z"  # a dispatch long ago: no 5-minute case
COLLECTED = "chore/closeout-2026-12-02-1"
RECORDS = 40
# batch -> (wave, member issue, runner, its PR when merged, hc terminal and phase)
WORLD: dict[str, tuple[int, int, str, int | None, tuple[str, str] | None]] = {
    "a1": (20, 1201, "herdr", 1101, None),
    "a2": (28, 1202, "herdr", 1102, None),
    "late": (30, 1204, "herdr-core", 1104, None),
    "owed": (30, 1205, "herdr-core", 1105, None),
    "work": (40, 1075, "herdr-core", None, ("t12", "working")),
    "new": (40, 1079, "herdr-core", None, None),
}


def _stamp(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def _events(bid: str, runner: str, n: int, now: datetime) -> str:
    """The dispatch, and for an archived batch its repeated archive records."""
    if bid == "new":
        return ""
    dispatched = _stamp(now - timedelta(days=30)) if runner == "herdr" else OLD
    out = (
        f"    events:\n      - {{kind: dispatch, at: '{dispatched}', runner: {runner}, "
        f"handle: {bid}, branch: feat/batch-{bid}}}\n"
    )
    if bid in ("late", "owed"):
        at = _stamp(now - timedelta(days=29))
        return out + (
            f"      - {{kind: closeout, at: '{at}', runner: herdr-core, handle: c-{bid}, "
            f"archive: {COLLECTED}}}\n"
        )
    if runner != "herdr":
        return out
    for i in range(RECORDS, 0, -1):
        at = _stamp(now - timedelta(minutes=i))
        out += (
            f"      - {{kind: closeout, at: '{at}', runner: herdr, handle: c-{bid}, "
            f"archive: {COLLECTED}, archived: 0}}\n"
            f"      - {{kind: claims_released, at: '{at}', keys: ['super-fr#{n}']}}\n"
        )
    return out


def _batch(bid: str, wave: int, issue: int, runner: str, now: datetime) -> str:
    return (
        f'  - id: {bid}\n    title: {bid}\n    ids: ["super-fr#{issue}"]\n    wave: {wave}\n'
        f"    launch: {LAUNCH % runner}\n" + _events(bid, runner, issue, now)
    )


def world(state_dir: str) -> None:
    now = datetime.now(UTC)
    keys = "".join(f"  super-fr#{issue}: {{tier: 1}}\n" for _, issue, *_ in WORLD.values())
    batches = "".join(_batch(b, w, i, r, now) for b, (w, i, r, _, _) in WORLD.items())
    marker = (
        f"  - {{repo: {REPO}, item: {REPO}/run/{COLLECTED.removeprefix('chore/')}, "
        f"branch: {COLLECTED}, at: '{_stamp(now - timedelta(days=29))}', runner: herdr, "
        "pr: 1203, closed: true}\n"
    )
    text = (
        "schema: 10\ntiers: [{n: 1, title: Now}]\nissues:\n" + keys + "batches:\n" + batches
        + "closeouts:\n" + marker
    )  # fmt: skip
    (Path(state_dir) / "judgements.yaml").write_text(text)
    terminals = [
        {"address": term[0], "name": f"w-{bid}", "phase": term[1],
         "labels": {"fr_item": f"{REPO}/run/batch-{bid}"}, "argv": [], "harness": "claude"}
        for bid, (_, _, _, _, term) in WORLD.items()
        if term is not None
    ]  # fmt: skip
    Path(os.environ["HC_STUB_STATE"]).write_text(
        json.dumps({"terminals": terminals, "next": 0, "window": {"open": False}})
    )
    forge_path = Path(os.environ["FAKE_FORGE"])
    forge = json.loads(forge_path.read_text())
    forge["members"] = {
        str(issue): {"labels": [], "comments": [], **({"state": "closed"} if pr else {})}
        for _, issue, _, pr, _ in WORLD.values()
    }
    forge["merged_prs"] = [
        {"number": pr, "branch": f"feat/batch-{bid}", "issue": issue,
         "created_at": _stamp(now - timedelta(days=29)),
         "merged_at": _stamp(now - timedelta(days=20)), "merge_commit": f"{pr:040d}"}
        for bid, (_, issue, _, pr, _) in WORLD.items()
        if pr is not None
    ]  # fmt: skip
    forge["red"] = []
    forge_path.write_text(json.dumps(forge))


def live(state_dir: str) -> None:
    """`live`: in flight on the old `herdr` runner since long ago, its session unread."""
    import yaml

    path = Path(state_dir) / "judgements.yaml"
    data = yaml.safe_load(path.read_text())
    data["issues"]["super-fr#1076"] = {"tier": 1}
    data["batches"].append({
        "id": "live", "title": "live", "ids": ["super-fr#1076"], "wave": 40,
        "launch": {"runner": "herdr", "harness": "claude", "model": "claude-opus-5-5"},
        "events": [{"kind": "dispatch", "at": OLD, "runner": "herdr", "handle": "live",
                    "branch": "feat/batch-live"}],
    })  # fmt: skip
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    forge_path = Path(os.environ["FAKE_FORGE"])
    forge = json.loads(forge_path.read_text())
    forge["members"]["1076"] = {"labels": [], "comments": []}
    forge_path.write_text(json.dumps(forge))


def events(state_dir: str, bid: str) -> None:
    import yaml

    data = yaml.safe_load((Path(state_dir) / "judgements.yaml").read_text())
    batch = next(b for b in data["batches"] if b["id"] == bid)
    for e in batch.get("events", []):
        print(e["kind"], e["at"])


if __name__ == "__main__":
    commands = {"world": world, "live": live, "events": events}
    commands[sys.argv[1]](*sys.argv[2:])
