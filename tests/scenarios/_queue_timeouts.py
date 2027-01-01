"""The merge queue on confirmed CI timeouts, pass by pass, for `queue-ci-timeouts.sh` (spec
2026-12-batch-ci-reliability R10-R19).

A disposable world under <dir>: a bare origin (`origin.git`) whose `main` and PR branches
`feat/pr-<n>` are real, the driver's clone (`clone`), and a triage state directory (`state`)
whose `judgements.yaml` the queue's one writer (`queue_record.queue_writer`) appends to. The
forge is `Forge`: each combination's `ci.yml` push run answers the shape of a captured queue
run (`tests/fixtures/ci_timeout/`), one scripted outcome per attempt, and
`rerun_failed_jobs` starts its next attempt. Every command is a new process, so every pass is
a driver built afresh from the record, as one that runs one process per pass.

    python _queue_timeouts.py <dir> init [--release]       # --release: queue.release train
    python _queue_timeouts.py <dir> pr <n>                 # open PR n (one new file, f<n>.txt)
    python _queue_timeouts.py <dir> push <n>               # a new head on PR n
    python _queue_timeouts.py <dir> script <n> <o>[,<o>]   # PR n's (or `release`'s) CI
    python _queue_timeouts.py <dir> refuse <text>|-        # what the forge says to a re-run
    python _queue_timeouts.py <dir> pass [<min>] [--stop-after-record]
    python _queue_timeouts.py <dir> state                  # states, Needs, timeouts, re-runs
    python _queue_timeouts.py <dir> main                   # the PRs `main` holds

An outcome is `timeout` (run 52734142137's first attempt as captured: `test (3)` cut off),
`timeout3` (run 52742169137's: three shards cut off), `green`, `fail` (`test (3)` failed),
`mixed` (a timeout beside a failed shard), `cancel` (`test (3)` cancelled by hand: only "The
operation was canceled."), `replaced` (a newer run replaced the cancelled shard) or `running`.
A pass prints the executor's lines, then `main: <the PRs main holds>` (and `release` once the
release program's commit landed: a world made with `init --release` has `scripts/rel.py` on
`main`, which writes `VERSION`, and forms a release-only train while no PR is ready).
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import yaml
from fr.commands.triage_cmd import _scope
from fr.gh import GhError
from fr.triage import ci_rerun
from fr.triage.approval import First
from fr.triage.batch_drive_types import LivePr
from fr.triage.ci_timeout import judge
from fr.triage.gitseam import Checkout
from fr.triage.model import (
    CursorPosition,
    Facts,
    QueueBuiltEvent,
    QueueEjectEvent,
    QueueEntryRef,
    QueueRecord,
    QueueReleaseTrainEvent,
    QueueTimeoutEvent,
    load_judgements,
)
from fr.triage.queue_exec import EntryInput, QueueExecutor, QueuePorts, ReleaseRun, read_slots
from fr.triage.queue_facts import durable_conflicts, durable_trials
from fr.triage.queue_record import queue_writer
from fr.triage.queue_release import ReleaseInputs
from fr.triage.scope_config import scope_id
from fr.triage.wave_queue import QueueConfig, QueueSnapshot, plan_queue, states

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ci_timeout"
REPO = "example-org/demo"
GATES = ["ci-ok"]
CONFIG = QueueConfig(ci="push", depth=2, check_wait_minutes=30)
RELEASING = replace(CONFIG, release="train", release_program=("python3", "scripts/rel.py"))
"""A world made with `init --release`: with no PR ready, a release-only train."""
PROGRAM = """\
import argparse, json, pathlib, subprocess
p = argparse.ArgumentParser(); p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
tree = pathlib.Path(a.tree)
(tree / "VERSION").write_text("1.0.1\\n")
git = ["git", "-c", "user.name=bot", "-c", "user.email=bot@example.invalid"]
subprocess.run([*git, "add", "-A"], cwd=tree, check=True)
subprocess.run([*git, "commit", "-qm", "release: v1.0.1"], cwd=tree, check=True)
sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tree, capture_output=True, text=True,
                     check=True).stdout.strip()
print(json.dumps({"schema": 1, "release": "rc", "version": "1.0.1", "commit": sha,
                  "message": "release: v1.0.1"}))
"""
DELIVERED = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
CANCELED = {"annotation_level": "failure", "message": "The operation was canceled."}
FAILED = {"annotation_level": "failure", "message": "Process completed with exit code 1."}
PRS = range(1, 10)


def _captured(run: int) -> dict[str, Any]:
    doc = json.loads((FIXTURES / f"run-{run}.json").read_text())
    return next(a for a in doc["attempts"] if a["attempt"] == 1)


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()  # fmt: skip


class World:
    def __init__(self, root: Path) -> None:
        self.root, self.origin = root, root / "origin.git"
        self.seed, self.clone, self.state = root / "seed", root / "clone", root / "state"
        self.forge_file = self.state / "forge.json"
        self.scope = scope_id(_scope(REPO, None))

    # ------------------------------------------------------------ the world

    def init(self, release: bool = False) -> None:
        git(self.root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(self.root, "clone", "-q", str(self.origin), str(self.seed))
        git(self.seed, "checkout", "-qb", "main")
        (self.seed / "README.md").write_text("seed\n")
        if release:
            (self.seed / "scripts").mkdir()
            (self.seed / "scripts" / "rel.py").write_text(PROGRAM)
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-qm", "seed")
        git(self.seed, "push", "-q", "origin", "main")
        git(self.root, "clone", "-q", str(self.origin), str(self.clone))
        self.state.mkdir()
        doc = {"schema": 22, "tiers": [{"n": 1, "title": "Now"}],
               "issues": {f"demo#{n}": {"tier": 1} for n in PRS},
               "batches": [{"id": f"b{n}", "title": f"b{n}", "ids": [f"demo#{n}"],
                            "events": [{"kind": "dispatch", "at": "2026-12-31T09:00:00Z",
                                        "runner": "fake", "handle": "h",
                                        "branch": f"feat/pr-{n}"}]} for n in PRS]}  # fmt: skip
        (self.state / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
        facts = Facts(viewer="operator", schema=3, scope=REPO.replace("/", "--"), kind="repo",
                      collected_at="2026-12-31T09:00:00+00:00", repos=[REPO], issues=[], prs=[],
                      config={})  # fmt: skip
        (self.state / "facts.json").write_text(json.dumps(facts.to_json()), "utf-8")
        self.save({"clock": "2026-12-31T10:00:00+00:00", "script": {}, "attempt": {},
                   "reruns": [], "refuse": None, "release": release})  # fmt: skip

    def config(self) -> QueueConfig:
        return RELEASING if self.load().get("release") else CONFIG

    def load(self) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads(self.forge_file.read_text())
        return doc

    def save(self, doc: dict[str, Any]) -> None:
        self.forge_file.write_text(json.dumps(doc, indent=1))

    def branch(self, n: int) -> str:
        return f"feat/pr-{n}"

    def head(self, n: int) -> str | None:
        ref = f"refs/heads/{self.branch(n)}"
        found = subprocess.run(["git", "rev-parse", "-q", "--verify", ref], cwd=self.origin,
                               capture_output=True, text=True)  # fmt: skip
        return found.stdout.strip() or None

    def main(self) -> str:
        return git(self.origin, "rev-parse", "refs/heads/main")

    def pr(self, n: int, *, again: bool = False) -> None:
        git(self.seed, "fetch", "-q", "origin")
        start = f"origin/{self.branch(n)}" if again else "origin/main"
        git(self.seed, "checkout", "-qB", self.branch(n), start)
        path = self.seed / f"f{n}.txt"
        path.write_text(path.read_text() + "again\n" if again else f"{n}\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-qm", f"pr {n}" + (" again" if again else ""))
        git(self.seed, "push", "-qf", "origin", f"{self.branch(n)}:{self.branch(n)}")
        git(self.seed, "checkout", "-q", "--detach")

    def holds(self) -> list[str]:
        """What `main` holds: each PR's file in its tree, and `release` once a release landed."""
        names = git(self.origin, "ls-tree", "--name-only", "refs/heads/main").split()
        return [*(str(n) for n in PRS if f"f{n}.txt" in names),
                *(["release"] if "VERSION" in names else [])]  # fmt: skip

    # ------------------------------------------------------------ the queue

    def records(self) -> list[QueueRecord]:
        judgements = load_judgements(self.state / "judgements.yaml")
        return [q for q in judgements.queues if q.repo == REPO and q.scope == self.scope]

    def batches(self) -> Any:
        return load_judgements(self.state / "judgements.yaml").batches

    def live(self) -> dict[str, LivePr]:
        out = {}
        for n in PRS:
            head = self.head(n)
            if head is None:
                continue
            merged = subprocess.run(["git", "merge-base", "--is-ancestor", head, "refs/heads/main"],
                                    cwd=self.origin).returncode == 0  # fmt: skip
            out[f"b{n}"] = LivePr(number=n, state="MERGED" if merged else "OPEN", draft=False,
                                  head=head, head_ref=self.branch(n), labels=())  # fmt: skip
        return out


class Forge:
    """The forge's API over the world: PRs read from the bare origin, each combination's CI
    from its PR's script and the captured shapes."""

    def __init__(self, w: World, doc: dict[str, Any], records: list[QueueRecord]) -> None:
        self.w, self.doc = w, doc
        self.pr_of_sha: dict[str, str] = {
            e.sha: e.entry.batch[1:] for r in records for e in r.events
            if isinstance(e, QueueBuiltEvent) and e.entry.batch}  # fmt: skip
        self.pr_of_sha |= {e.release.sha: "release" for r in records for e in r.events
                           if isinstance(e, QueueReleaseTrainEvent)}  # fmt: skip
        self.notes: dict[int, list[dict[str, Any]]] = {}

    def run_of(self, sha: str) -> int:
        return int(sha[:7], 16) + 1

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        pr = self.pr_of_sha.get(sha)
        if pr is None:
            return []
        n = self.doc["attempt"].setdefault(sha, 1)
        script = self.doc["script"].get(pr, ["green"])
        outcome = script[min(n, len(script)) - 1]
        shape = _captured(52742169137 if outcome == "timeout3" else 52734142137)
        out = []
        for i, c in enumerate(shape["checks"]):
            ident = n * 100000 + i
            notes = list(shape["annotations"].get(str(c["check_run_id"]), []))
            c = {**c, "run_id": self.run_of(sha), "run_attempt": n, "check_run_id": ident}
            if outcome == "green" and (c["conclusion"] in ("cancelled", "failure")
                                       or c["name"] in ("split-check", "coverage")):  # fmt: skip
                c["conclusion"], notes = "success", []
            elif outcome in ("fail", "mixed") and c["name"] == ("test (3)" if outcome == "fail"
                                                                else "test (5)"):  # fmt: skip
                c["conclusion"], notes = "failure", [FAILED]
            elif outcome == "cancel" and c["conclusion"] == "cancelled":
                notes = [CANCELED]
            elif outcome == "replaced" and c["conclusion"] == "cancelled":
                c.update(conclusion="success", run_id=c["run_id"] + 1)  # a newer run's
                notes = []
            elif outcome == "running" and c["conclusion"] in ("cancelled", "failure", "skipped"):
                c.update(status="in_progress", conclusion="")
            if outcome == "running":
                c["run_status"] = "in_progress"
            self.notes[ident] = notes
            out.append(c)
        return out

    def check_annotations(self, repo: str, check_run_id: int) -> list[dict[str, Any]]:
        return list(self.notes.get(check_run_id, []))

    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        sha = next(s for s in self.pr_of_sha if self.run_of(s) == run_id)
        n = self.doc["attempt"].setdefault(sha, 1)
        self.doc["reruns"].append([self.pr_of_sha[sha], n])
        if self.doc["refuse"]:
            raise GhError(self.doc["refuse"])
        self.doc["attempt"][sha] = n + 1

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return list(GATES)

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        pr = self.w.live().get(f"b{number}")
        assert pr is not None
        return {"state": pr.state, "head_oid": pr.head, "head_ref": pr.head_ref}


def _say(line: str) -> None:
    print(f"said: {line}")


def one_pass(w: World, minutes: int, stop_after_record: bool) -> None:
    doc = w.load()
    clock = datetime.fromisoformat(doc["clock"]) + timedelta(minutes=minutes)
    doc["clock"] = clock.isoformat()
    tick = [clock]

    def now() -> datetime:
        tick[0] += timedelta(seconds=1)
        return tick[0]

    write = queue_writer(w.state, REPO, w.scope)

    def record(event: Any, *, base: str = "") -> None:
        write(event, base=base)
        if stop_after_record and isinstance(event, QueueTimeoutEvent) and not (
                event.held or event.asked):  # fmt: skip
            w.save(doc)
            print("stopped after the record")
            sys.exit(3)  # the driver dies between the record and the forge's request

    git(w.clone, "fetch", "-q", "--prune", "origin")
    records = w.records()
    forge = Forge(w, doc, records)
    memo = ci_rerun.RerunMemo()

    def entry_of(key: str) -> EntryInput | None:
        n = int(key[1:])
        head = w.head(n)
        return None if head is None else EntryInput(
            key=key, ref=QueueEntryRef(batch=key), pr=n, title=f"pr {n}", head=head,
            head_ref=w.branch(n))  # fmt: skip

    config = w.config()
    release = ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=lambda entries: (
        ReleaseInputs(tags={}, last_final=None, since=None, merged=[], fr_sha=None,
                      slot_prs={}))) if config.release == "train" else None  # fmt: skip
    ports = QueuePorts(
        checkout=Checkout(w.clone), client=forge, repo=REPO, scope=w.scope, default="main",
        method="merge", version=None, config=config, scratch=w.state / "queue", record=record,
        release=release,
        entry_of=entry_of, pr_of=lambda key: (int(key[1:]), w.branch(int(key[1:]))), now=now,
        sleep=lambda _s: None,
        rerun=lambda a: ci_rerun.rerun(forge, REPO, a.sha, a.runs, REPO, _say, memo),
    )  # fmt: skip
    executor = QueueExecutor(ports)
    lines = executor.resume(records[-1] if records else None, records)
    records = w.records()
    forge.pr_of_sha = Forge(w, doc, records).pr_of_sha
    snap = snapshot(w, forge, memo, records, clock)
    record_now = records[-1] if records else None
    plan = executor.gate(plan_queue(snap), record_now, w.batches())
    lines += executor.execute(plan, record_now, records)
    w.save(doc)
    for line in lines:
        print(line)
    print("main:", " ".join(map(str, w.holds())) or "none")


def snapshot(w: World, forge: Forge, memo: Any, records: list[QueueRecord],
             clock: datetime) -> QueueSnapshot:  # fmt: skip
    live = w.live()
    slots: dict[str, Any] = {}
    if records:
        rerun = partial(ci_rerun.read_verdict, forge, REPO, gates=lambda: GATES, memo=memo,
                        say=_say, event="push")  # fmt: skip
        notes = partial(forge.check_annotations, REPO)
        slots, _, _ = read_slots(
            forge, REPO, records[-1], GATES, now=clock,
            wait_minutes=w.config().check_wait_minutes,
            rerun=rerun, timeout=lambda tip, checks, retried: judge(checks, GATES, notes,
                                                                    retried=retried),
        )  # fmt: skip
    stages = {k: "merged" if pr.state == "MERGED" else "pr-open" for k, pr in live.items()}
    return QueueSnapshot(
        repo=REPO, scope=w.scope, config=w.config(), now=clock, batches=tuple(w.batches()),
        stages=stages, live=live, approvals={k: First(pr.head) for k, pr in live.items()},  # type: ignore[arg-type]
        records=tuple(records), base=w.main(), slots=slots, method="merge",
        conflicts=durable_conflicts(records), trials=durable_trials(records),
        cursors={k: (pr.head, DELIVERED, "read") for k, pr in live.items()},
    )  # fmt: skip


def show_state(w: World) -> None:
    doc = w.load()
    records = w.records()
    forge = Forge(w, doc, records)
    snap = snapshot(w, forge, ci_rerun.RerunMemo(), [], datetime.fromisoformat(doc["clock"]))
    snap = replace(snap, records=tuple(records))  # the board: no slot read
    for key, state in states(snap).items():
        print(f"state {key}: {state}")
    for action in plan_queue(snap).actions:
        if action.kind == "queue-need":
            print(f"need: {action.detail}")
    for event in (e for r in records for e in r.events):
        if isinstance(event, QueueTimeoutEvent):
            who = event.entry.batch if event.entry else f"release {event.version}"
            runs = ",".join(f"{r.attempt}" for r in event.runs)
            what = "held" if event.held else "asked" if event.asked else "retry"
            print(f"timeout {who} attempt {runs} {what}")
        elif isinstance(event, QueueEjectEvent):
            print(f"eject {event.entry.batch} {event.reason}")
    for pr, attempt in doc["reruns"]:
        print(f"rerun pr {pr} attempt {attempt}")


def main(argv: list[str]) -> None:
    w = World(Path(argv[0]))
    cmd, rest = argv[1], argv[2:]
    if cmd == "init":
        w.init(release="--release" in rest)
    elif cmd == "pr":
        w.pr(int(rest[0]))
    elif cmd == "push":
        w.pr(int(rest[0]), again=True)
    elif cmd == "script":
        doc = w.load()
        doc["script"][rest[0]] = rest[1].split(",")
        w.save(doc)
    elif cmd == "refuse":
        doc = w.load()
        doc["refuse"] = None if rest[0] == "-" else rest[0]
        w.save(doc)
    elif cmd == "pass":
        minutes = int(rest[0]) if rest and rest[0].isdigit() else 1
        one_pass(w, minutes, "--stop-after-record" in rest)
    elif cmd == "state":
        show_state(w)
    elif cmd == "main":
        print("main:", " ".join(map(str, w.holds())) or "none")
    else:
        raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
