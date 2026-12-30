"""SYNTHETIC worlds for tests/scenarios/drive-limits.sh (spec 2026-12-batch-worker-capacity,
candidate scenario).

`world <state dir> <case>` writes what the INSTALLED `fr triage batch drive` reads: the scope's
`judgements.yaml`, the stub hc's terminals (tests/scenarios/fixtures/herdr-core.py keeps them,
replaying the captures of tests/fixtures/hc) and the member issues of the stub forge's world
(merge-train-label-gate's fake gh, `$FAKE_FORGE`). `phase <batch> <phase>` moves one worker's
terminal, as a session that goes idle or starts working; `unreadable` makes every hc read fail;
`launch <state dir> <batch> <harness>` is the operator's edit of a batch's launch; `red <sha>`
makes b1's pull request red at that head. No real hc, harness or forge runs.

Wave 40 (super-fr#2352): `b1` has the stub forge's one pull request (#1080) and is in the
train; `work` works; `done1` and `done2` delivered and their workers are done or idle; `idle`
is a batch the operator took out of the drive; `new` waits to start, and `dep` waits on `b1`.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO = "derio-net/super-fr"
LAUNCH = "{runner: herdr-core, harness: %s, model: claude-opus-5-5}"
OLD = "2026-10-07T05:00:00Z"  # a dispatch long ago: no 5-minute case
# batch -> (member issue, its worker's terminal and phase; None: not dispatched)
WAVE40: dict[str, tuple[int, tuple[str, str] | None]] = {
    "b1": (1074, ("t11", "done")),
    "work": (1075, ("t12", "working")),
    "done1": (1076, ("t13", "done")),
    "done2": (1077, ("t14", "idle")),
    "idle": (1078, ("t15", "idle")),
    "new": (1079, None),
    "dep": (1081, None),
}
CASES: dict[str, dict[str, object]] = {
    "wave40": {},
    # herdr-core refuses to start OpenCode on a model with no provider: p1's start fails
    "refused": {"only": ["p1", "p2"], "harness": {"p1": "opencode"}},
    "restart": {"only": ["work", "new"], "just": "work"},
    "red": {"only": ["b1", "new"]},
}


def _hc_file() -> Path:
    return Path(os.environ["HC_STUB_STATE"])


def _batch(bid: str, issue: int, dispatched: str | None, harness: str) -> str:
    out = (
        f'  - id: {bid}\n    title: {bid}\n    ids: ["super-fr#{issue}"]\n    wave: 40\n'
        f"    launch: {LAUNCH % harness}\n"
    )
    if bid == "dep":
        out += "    after: [b1]\n"
    if dispatched is not None:
        out += (
            f"    events:\n      - {{kind: dispatch, at: '{dispatched}', runner: herdr-core, "
            f"handle: {bid}, branch: feat/batch-{bid}}}\n"
        )
    return out


def world(state_dir: str, case: str) -> None:
    spec = CASES[case]
    batches = dict(WAVE40)
    if case == "refused":
        batches = {"p1": (1082, None), "p2": (1083, None)}
    only = spec.get("only")
    if isinstance(only, list):
        batches = {b: v for b, v in {**WAVE40, **batches}.items() if b in only}
    harness = spec.get("harness") or {}
    assert isinstance(harness, dict)
    now = datetime.now(UTC)
    terminals, keys, lines = [], [], []
    for bid, (issue, term) in batches.items():
        keys.append(f"  super-fr#{issue}: {{tier: 1}}\n")
        at = None
        if term is not None:
            at = OLD
            if spec.get("just") == bid:  # dispatched a minute ago; the runner lists nothing yet
                at = (now - timedelta(minutes=1)).isoformat()
            else:
                address, phase = term
                item = f"{REPO}/run/batch-{bid}"
                terminals.append({"address": address, "name": f"w-{bid}", "phase": phase,
                                  "labels": {"fr_item": item}, "argv": [],
                                  "harness": "claude"})  # fmt: skip
        lines.append(_batch(bid, issue, at, str(harness.get(bid, "claude"))))
    text = (
        "schema: 9\ntiers: [{n: 1, title: Now}]\nissues:\n" + "".join(keys)
        + "batches:\n" + "".join(lines)
    )  # fmt: skip
    (Path(state_dir) / "judgements.yaml").write_text(text)
    _hc_file().write_text(
        json.dumps({"terminals": terminals, "next": 0, "window": {"open": False}})
    )
    forge_path = Path(os.environ["FAKE_FORGE"])
    forge = json.loads(forge_path.read_text())
    members = {str(i): {"labels": [], "comments": []} for i, _ in batches.values() if i != 1074}
    forge["members"] = members
    forge["red"] = []
    forge_path.write_text(json.dumps(forge))


def phase(bid: str, value: str) -> None:
    data = json.loads(_hc_file().read_text())
    term = next(t for t in data["terminals"] if t["labels"].get("fr_item", "").endswith(f"-{bid}"))
    term["phase"] = value
    _hc_file().write_text(json.dumps(data))


def unreadable() -> None:
    """Every hc read fails: the state file is no JSON the stub can read."""
    _hc_file().write_text("{")


def launch(state_dir: str, bid: str, harness: str) -> None:
    import yaml

    path = Path(state_dir) / "judgements.yaml"
    data = yaml.safe_load(path.read_text())
    batch = next(b for b in data["batches"] if b["id"] == bid)
    batch["launch"]["harness"] = harness
    path.write_text(yaml.safe_dump(data, sort_keys=False))


def red(head_of: str) -> None:
    """b1's pull request is red at its head (`$FAKE_FORGE`'s `red`)."""
    forge_path = Path(os.environ["FAKE_FORGE"])
    forge = json.loads(forge_path.read_text())
    forge["red"] = [head_of]
    forge_path.write_text(json.dumps(forge))


if __name__ == "__main__":
    commands = {"world": world, "phase": phase, "unreadable": unreadable, "launch": launch,
                "red": red}  # fmt: skip
    commands[sys.argv[1]](*sys.argv[2:])
