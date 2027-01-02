"""SYNTHETIC herdr server and batch state; every omp answer replays tests/fixtures/herdr/omp.

The stub `herdr` on PATH runs this file with herdr's arguments. It keeps panes in a state
file and answers `integration status`, `agent list`, `pane process-info` and `agent
send-keys ... C-c C-c` from the captures (agent entry, process info, integration text),
with only the pane, names and session uuid put in. The scenario then drives the INSTALLED
fr: the herdr runner dispatches an omp batch, `fr triage batch replace` relaunches it on
`--restore` with a new model once the operator acknowledges that a draft would be discarded,
`--recover` does the same in a new pane and sends the recovery HOLD, and a batch whose pane
has no recorded session id is refused. A synthetic forge and the recovery cursor read
are stubbed; no real herdr, omp or forge runs.
"""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/herdr"
OMP = FIXTURES / "omp"
REPO = "example/alpha"


def _load(name: str) -> dict:
    return json.loads((OMP / name).read_text())


def _state() -> dict:
    return json.loads(Path(os.environ["HERDR_OMP_STATE"]).read_text())


def _save(data: dict) -> None:
    Path(os.environ["HERDR_OMP_STATE"]).write_text(json.dumps(data))


def _session(argv: list[str]) -> str | None:
    for flag in ("--session-id", "--restore"):
        if flag in argv:
            return argv[argv.index(flag) + 1]
    return None


def herdr(args: list[str]) -> str:
    data = _state()
    with Path(os.environ["HERDR_OMP_LOG"]).open("a") as log:
        log.write(json.dumps(args) + "\n")
    cwd = str(Path(data["cwd"]))
    panes = data["panes"]
    out: dict = {}
    if args == ["integration", "status"]:
        return (OMP / f"integration-status-{data['integration']}.txt").read_text().strip()
    if args[:2] == ["tab", "create"]:
        data["next"] += 1
        n = data["next"]
        pane = {
            "pane": f"w2:p{n}",
            "tab": f"w2:t{n}",
            "label": args[args.index("--label") + 1],
            "shell": True,
            "argv": [],
            "name": None,
        }
        panes.append(pane)
        out = {
            "result": {
                "root_pane": {"pane_id": pane["pane"], "tab_id": pane["tab"]},
                "tab": {"tab_id": pane["tab"], "workspace_id": "w2"},
            }
        }
    elif args[:2] == ["tab", "list"]:
        tabs = [
            {
                **_load("tab-list-idle.json")["result"]["tabs"][0],
                "tab_id": p["tab"],
                "workspace_id": "w2",
                "label": p["label"],
            }
            for p in panes
        ]
        out = {"result": {"tabs": tabs}}
    elif args[:2] == ["pane", "list"]:
        out = {
            "result": {
                "panes": [
                    {"pane_id": p["pane"], "tab_id": p["tab"], "workspace_id": "w2"} for p in panes
                ]
            }
        }
    elif args[:2] == ["workspace", "list"]:
        out = {"result": {"workspaces": []}}
    elif args[:2] == ["agent", "list"]:
        agents = []
        for p in panes:
            if p["shell"]:
                continue
            entry = copy.deepcopy(_load("agent-list-idle.json")["result"]["agents"][0])
            entry.update(pane_id=p["pane"], tab_id=p["tab"], workspace_id="w2", name=p["name"])
            entry["cwd"] = entry["foreground_cwd"] = cwd
            value = entry["agent_session"]["value"]
            entry["agent_session"]["value"] = re.sub(
                r"_[0-9a-f-]{36}\.jsonl$", f"_{_session(p['argv'])}.jsonl", value
            )
            agents.append(entry)
        out = {"result": {"agents": agents, "type": "agent_list"}}
    elif args[:2] == ["agent", "start"]:
        assert args[args.index("--kind") + 1] == "omp", args
        pane = next(p for p in panes if p["pane"] == args[args.index("--pane") + 1])
        pane.update(shell=False, name=args[2], argv=["omp", *args[args.index("--") + 1 :]])
    elif args[:2] == ["agent", "send-keys"]:
        if args[3:] == ["C-c", "C-c"]:
            for p in panes:
                if p["name"] == args[2]:
                    p["shell"] = True
        out = _load("send-keys-exit.json")
    elif args[:2] == ["pane", "process-info"]:
        pane = next(p for p in panes if p["pane"] == args[args.index("--pane") + 1])
        if pane["shell"]:
            out = _load("process-info-exited.json")
            out["result"]["process_info"]["foreground_processes"][0]["cwd"] = cwd
        else:
            out = _load("process-info-restore.json")
            proc = out["result"]["process_info"]["foreground_processes"][0]
            proc.update(argv=pane["argv"], cwd=cwd, cmdline=" ".join(pane["argv"]))
    _save(data)
    return json.dumps(out)


def _starts() -> list[list[str]]:
    lines = Path(os.environ["HERDR_OMP_LOG"]).read_text().splitlines()
    return [a for a in map(json.loads, lines) if a[:2] == ["agent", "start"]]


def scenario() -> None:
    from fr.artifacts.paths import ARTIFACT_ROOT
    from fr.cli import app
    from fr.commands import triage_batch_cmd as cmd
    from fr.triage.batch import batch_item_id, save_batches
    from fr.triage.model import Batch, DispatchEvent, Facts, Issue, Scope, load_judgements
    from fr.triage.scope_config import scope_id
    from fr.triage.state_writer import confirm
    from fr_dispatch.registry import load_runner
    from fr_dispatch.testing import run_item
    from fr_herdr import managed
    from typer.testing import CliRunner

    def git(*args: str) -> None:
        subprocess.run(["git", *args], check=True, capture_output=True)

    git("commit", "--allow-empty", "-m", "fixture")
    git("checkout", "-b", "feat/scenario")
    cwd = str(Path.cwd().resolve())
    _save({"integration": "current", "panes": [], "next": 0, "cwd": cwd})
    runs = Path(f"{ARTIFACT_ROOT}/runs")
    runs.mkdir(parents=True)
    (runs / "scenario.yaml").write_text("run: scenario\nbranch: feat/scenario\n")
    # SYNTHETIC: recovery's cursor read is the run kind's own parser; not under test here.
    managed.recovery_cursor = lambda d: (
        Path(cwd),
        {"run": "scenario", "cursor": "implement", "steps": {"implement": "running"}},
    )

    state = Path("state")
    state.mkdir()
    confirm(state, scope_id(Scope(kind="repo", target=REPO)))  # gh#2417
    path = state / "judgements.yaml"
    path.write_text("schema: 2\ntiers: [{n: 1, title: Now}]\nissues:\n  alpha#1: {tier: 1}\n")
    facts = Facts(
        scope="example--alpha",
        kind="repo",
        collected_at="2026-12-15T00:00:00Z",
        repos=[REPO],
        issues=[
            Issue(
                repo=REPO,
                number=1,
                title="fixture",
                state="open",
                url="https://github.com/example/alpha/issues/1",
            )
        ],
    )
    (state / "facts.json").write_text(json.dumps(facts.to_json()))

    def batch(handle: str) -> None:
        dispatch = DispatchEvent(
            kind="dispatch",
            at=datetime(2026, 12, 15, tzinfo=UTC),
            runner="herdr",
            handle=handle,
            branch="feat/scenario",
            reserved_version="6.0.0",
        )
        b = Batch(
            id="scenario",
            title="scenario",
            ids=["alpha#1"],
            launch={"runner": "herdr", "harness": "omp", "model": "anthropic/old"},
            events=[dispatch],
        )
        save_batches(path, [b], read=load_judgements(path).batches)

    class Forge:
        def list_prs_by_head(self, repo, branch):
            return []

    class Checkout:
        path = Path(cwd)

        def origin_repo(self):
            return REPO

        def main_worktree(self):
            return self.path

    cmd.make_client = lambda url: Forge()
    cmd.make_checkout = lambda path: Checkout()
    # The faked clone stands for a quiet one: `batch replace` serves only a repo off the `repo`
    # placement (gates-and-queue R30), and its placement is the one thing this fixture does
    # not build. The refusal itself is walked by queue-trains.sh and the unit tests.
    from fr.triage import placement_gate

    placement_gate.read_placement = lambda root: "quiet"
    base = ["triage", "batch", "replace", "scenario", "--repo", REPO, "--dir",
            str(state.resolve()), "--checkout", cwd, "--reason", "omp scenario"]  # fmt: skip

    def invoke(*args: str, code: int = 0) -> str:
        result = CliRunner().invoke(app, [*base, *args])
        assert result.exit_code == code, (result.exit_code, result.output)
        return result.output

    # 1. A batch whose pane has no recorded session id is refused by name, before any input.
    batch("w9:p9")
    ack = "--discard-omp-draft"
    refused = invoke("--model", "anthropic/new", ack, code=2) + invoke(
        "--model", "anthropic/new", ack, "--yes", code=2
    )
    assert "no recorded session id" in refused and "w9:p9" in refused, refused
    assert not Path(os.environ["HERDR_OMP_LOG"]).exists()  # not one herdr call

    # 2. The herdr runner dispatches the omp batch on a session id fr chose.
    item = run_item(
        REPO,
        "batch-scenario",
        harness="omp",
        model="anthropic/old",
        brief="/fr-goal omp scenario",
        branch="feat/scenario",
        checkout=cwd,
    )
    assert item.id == batch_item_id(REPO, "scenario")
    pane = load_runner("herdr").dispatch(item)
    (start,) = _starts()
    session = start[start.index("--session-id") + 1]
    assert re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", session
    )
    assert start[start.index("--") + 1 :] == ["--session-id", session, "--model", "anthropic/old"]
    assert managed.load(pane).session == session

    # 3. Replacement is refused until the operator acknowledges discarding an unseen draft,
    #    then relaunches the same session on --restore with the new model.
    batch(pane)
    starts = len(_starts())
    refused = invoke("--model", "anthropic/new", "--yes", code=2)
    assert "--discard-omp-draft" in refused, refused
    assert len(_starts()) == starts
    invoke("--model", "anthropic/new", "--discard-omp-draft", "--yes")
    assert _starts()[-1] == ["agent", "start", start[2], "--kind", "omp", "--pane", pane,
                             "--", "--restore", session, "--model", "anthropic/new"]  # fmt: skip

    # 4. The pane is lost: --recover restores the same session in a new pane, then HOLDs it.
    data = _state()
    data["panes"] = []
    _save(data)
    invoke("--recover", "--harness", "omp", "--model", "anthropic/newer", "--yes")
    last = _starts()[-1]
    assert last[last.index("--pane") + 1] != pane
    assert last[last.index("--") + 1 :] == ["--restore", session, "--model", "anthropic/newer"]
    lines = Path(os.environ["HERDR_OMP_LOG"]).read_text().splitlines()
    prompts = [a for a in map(json.loads, lines) if a[:2] == ["agent", "prompt"]]
    assert [p[3].split(None, 1)[0] for p in prompts] == ["/fr-goal", "HOLD"], prompts


if __name__ == "__main__":
    if sys.argv[1] == "scenario-run":
        scenario()
    else:
        print(herdr(sys.argv[1:]))
