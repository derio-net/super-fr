"""The prerequisite-landings scenario's driver (spec 2026-12-batch-prerequisite-ancestry, "The
scenarios"), run by the candidate's own interpreter.

Each pass is the wave driver's: the snapshot's proofs (`prerequisites.pass_proofs`, the same call
`WaveDriver._proofs` makes, over a freshly fetched clone), `batch_drive.drive_pass`, and for each
dispatch the real `batch_dispatch.dispatch_batch` with `--yes` and the driver's failed-read
boundary, a lost proof held as `WaveDriver._act` holds it. Over throwaway repositories: a bare
origin, a developer clone that lands PRs, and the driver's clone. The forge is
`tests.unit.fakes.FakeGhClient` and the runner a stub that enters isolation itself, the way a
worker does: `fr isolation up --branch <b> --requires <sha> ...` as its brief says, through the
installed `fr`, from the checkout it was given (its own clone for a remote runner), and then
checks that the start holds every landing. Nothing reaches a real forge, runner or triage state.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from fr.commands import triage_batch_cmd as cmd  # noqa: E402
from fr.triage.batch_dispatch import dispatch_batch  # noqa: E402
from fr.triage.batch_drive import drive_pass  # noqa: E402
from fr.triage.gitseam import Checkout, GitError  # noqa: E402
from fr.triage.model import Facts, Issue, PullRequest, load_judgements  # noqa: E402
from fr.triage.prerequisites import (  # noqa: E402
    PrerequisiteHoldError,
    pass_proofs,
    runs_here,
)
from fr.triage.views import drive_snapshot  # noqa: E402

from tests.unit.fakes import FakeGhClient  # noqa: E402

REPO = "example-org/demo"
ROOT = Path(os.environ["SCENARIO_WORK"])


def fail(message: str) -> None:
    print(f"SCENARIO FAIL: {message}", file=sys.stderr)
    sys.exit(1)


def git(cwd: Path, *args: str, check: bool = True) -> str:
    res = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and res.returncode != 0:
        fail(f"git {' '.join(args)} in {cwd}: {res.stderr.strip()}")
    return res.stdout.strip()


def contains(cwd: Path, sha: str, commit: str) -> bool:
    return subprocess.run(["git", "-C", str(cwd), "merge-base", "--is-ancestor", sha, commit],
                          capture_output=True).returncode == 0  # fmt: skip


class Clone(Checkout):
    """The driver's real clone, whose origin (a path) stands for REPO."""

    def origin_repo(self) -> str | None:
        return REPO


class Stub:
    """A runner that enters isolation itself, as a worker does, and records each launch."""

    name = "stub"
    capabilities = frozenset({"git"})
    units = frozenset({"run"})

    def __init__(self, world: World) -> None:
        self.world, self.live, self.launched = world, set[str](), list[tuple[str, str]]()

    def preflight(self, items: Any) -> None:
        return None

    def refresh(self) -> None:
        return None

    def slot_budget(self) -> int:
        return 9

    def existing_dispatches(self, items: Any) -> set[str]:
        return {i.id for i in items} & self.live

    def can_dispatch(self, item: Any) -> bool:
        return True

    def dispatch(self, item: Any) -> str:
        brief, branch = item.payload["brief"], item.payload["branch"]
        shas = sorted(set(re.findall(r"--requires ([0-9a-f]{40})", brief)))
        where = self.world.remote if self.world.remote_runner else Path(item.payload["checkout"])
        flags = [f for s in shas for f in ("--requires", s)]
        res = subprocess.run(["fr", "isolation", "up", "--branch", branch, *flags], cwd=where,
                             capture_output=True, text=True)  # fmt: skip
        if res.returncode != 0:
            fail(f"the worker's `fr isolation up` of {branch} refused: {res.stdout}{res.stderr}")
        listing = git(where, "worktree", "list", "--porcelain").split("\n\n")
        tree = next((b for b in listing if f"branch refs/heads/{branch}" in b), "")
        path = Path(tree.splitlines()[0].removeprefix("worktree ")) if tree else None
        if path is None:
            fail(f"no workspace of {branch} after `fr isolation up`")
        head = git(path, "rev-parse", "HEAD")
        for sha in self.world.expected.get(item.id.rpartition("batch-")[2], ()):
            if not contains(path, sha, head):
                fail(f"{branch} started at {head}, which lacks the landing {sha}")
        self.live.add(item.id)
        self.launched.append((item.id, head))
        self.world.briefs[item.id.rpartition("batch-")[2]] = brief
        return item.id


class World:
    """An origin, a developer clone, the driver's clone and a scope's state, by *name*."""

    def __init__(self, name: str, batches: str, *, remote_runner: bool = False) -> None:
        self.root = ROOT / name
        self.bare, self.dev, self.clone = self.root / "o.git", self.root / "dev", self.root / name
        self.remote, self.state = self.root / "worker-host", self.root / "state"
        self.state.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.bare)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.bare), str(self.dev)], check=True,
                       capture_output=True)  # fmt: skip
        git(self.dev, "switch", "-q", "-c", "main")
        self.commit("README.md")
        git(self.dev, "push", "-q", "-u", "origin", "main")
        subprocess.run(["git", "clone", "-q", str(self.bare), str(self.clone)], check=True,
                       capture_output=True)  # fmt: skip
        # gates-and-queue R30: the batch engine serves a repo off the `repo` placement only
        quiet = subprocess.run(["fr", "settings", "init", "--quiet"], cwd=self.clone,
                               capture_output=True, text=True)  # fmt: skip
        if quiet.returncode != 0:
            fail(f"the quiet switch: {quiet.stdout}{quiet.stderr}")
        subprocess.run(["git", "clone", "-q", str(self.bare), str(self.remote)], check=True,
                       capture_output=True)  # fmt: skip
        self.remote_runner = remote_runner
        self.forge, self.runner = FakeGhClient(), Stub(self)
        self.issues: dict[int, str] = {}
        self.prs: list[PullRequest] = []
        self.expected: dict[str, list[str]] = {}
        self.briefs: dict[str, str] = {}
        self.fetch_fails = False
        (self.state / "judgements.yaml").write_text(batches, encoding="utf-8")
        for b in load_judgements(self.state / "judgements.yaml").batches:
            for key in b.ids:
                n = int(key.rpartition("#")[2])
                self.issues[n] = "open"
                self.forge.add_issue(REPO, n)
        self.save()

    def commit(self, name: str) -> str:
        (self.dev / name).write_text(f"{name}\n")
        git(self.dev, "add", "-A")
        git(self.dev, "commit", "-qm", name)
        return git(self.dev, "rev-parse", "HEAD")

    def save(self) -> None:
        issues = [Issue(repo=REPO, number=n, title=f"i{n}", state=s, author_association="OWNER",  # type: ignore[arg-type]
                        url=f"https://github.com/{REPO}/issues/{n}")
                  for n, s in sorted(self.issues.items())]  # fmt: skip
        facts = Facts(viewer="operator", schema=22, scope="example-org--demo", kind="repo",
                      collected_at="2026-12-30T09:00:00+00:00", repos=[REPO], issues=issues,
                      prs=self.prs, config={})  # fmt: skip
        (self.state / "facts.json").write_text(json.dumps(facts.to_json()), encoding="utf-8")

    def land(self, bid: str, n: int, *, squash: bool = False, push: bool = True,
             labels: tuple[str, ...] = ()) -> str:  # fmt: skip
        """Merge batch *bid*'s PR #n (member #n): its landing. *push* False leaves origin's main
        without it, though the forge names it."""
        branch = f"feat/batch-{bid}"
        git(self.dev, "switch", "-q", "-c", branch, "main")
        head = self.commit(f"{bid}.txt")
        git(self.dev, "switch", "-q", "main")
        if squash:
            git(self.dev, "merge", "-q", "--squash", branch)
            git(self.dev, "commit", "-qm", f"squash {bid}")
            if contains(self.dev, head, "main"):
                fail("a squash landing carries the PR head")
        else:
            git(self.dev, "merge", "-q", "--no-ff", "-m", f"merge {bid}", branch)
        landing = git(self.dev, "rev-parse", "HEAD")
        if push:
            git(self.dev, "push", "-q", "origin", "main")
        else:  # the forge names a landing origin's main does not hold yet
            git(self.dev, "push", "-q", "origin", f"HEAD:refs/heads/pending-{bid}")
            git(self.dev, "reset", "-q", "--hard", "HEAD~1")
        self.issues[n] = "closed"
        # after its batch's dispatch, which a pass of this scenario stamps with the clock
        opened = max("2026-12-29T11:00:00Z", datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.prs.append(PullRequest(repo=REPO, number=n, title=bid, state="MERGED",
                                    is_draft=False, url=f"https://github.com/{REPO}/pull/{n}",
                                    head_ref=branch, head_oid=head, author="operator",
                                    cross_repo=False, labels=list(labels),
                                    created_at=opened))  # fmt: skip
        self.forge.add_pr(REPO, n, state="MERGED", merge_commit=landing, head_ref=branch,
                          labels=list(labels))  # fmt: skip
        self.save()
        return landing

    def fetched(self, repo: str) -> Checkout:
        if self.fetch_fails:
            raise GitError("`git fetch` failed: fatal: unable to access the origin")
        checkout = Clone(self.clone)
        checkout.fetch()
        return checkout

    def drive(self) -> dict[str, tuple[str, str]]:
        """One pass, as the driver makes it with --yes: what each batch did and why."""
        cmd.make_client = lambda url: self.forge  # type: ignore[assignment]
        cmd.load_runner = lambda name: self.runner  # type: ignore[assignment]
        cmd.make_checkout = lambda path: Clone(self.clone)  # type: ignore[assignment]
        judgements = load_judgements(self.state / "judgements.yaml")
        facts = Facts.model_validate(json.loads((self.state / "facts.json").read_text()))
        snap = drive_snapshot(facts, judgements)
        proofs = pass_proofs(
            judgements.batches, judgements.batches, facts, stages=snap.stages,
            labels=snap.dep_labels, lifecycle={}, view=self.forge.pr_view, clone=self.fetched,
            local=lambda b: runs_here(b, facts),
        )  # fmt: skip
        plan = drive_pass(replace(snap, proofs=proofs, proofs_read=True))
        out: dict[str, tuple[str, str]] = {}
        for action in plan.actions:
            if action.kind in ("held", "blocked"):
                out[action.batch] = (action.kind, action.detail)
            if action.kind != "dispatch":
                continue
            batch = next(b for b in judgements.batches if b.id == action.batch)
            try:
                dispatch_batch(self.state, facts, judgements, batch, checkout_path=self.clone,
                               yes=True, read_errors=True, ports=cmd.command_ports(),
                               views=self.forge.pr_view, clones=self.fetched)  # fmt: skip
            except PrerequisiteHoldError as exc:  # `WaveDriver._act`: no claim, launch or slot
                out[action.batch] = ("held", exc.reason)
                continue
            judgements = load_judgements(self.state / "judgements.yaml")
            out[action.batch] = ("dispatched", "")
        return out

    def launches(self, bid: str) -> int:
        return sum(1 for item, _ in self.runner.launched if item.endswith(f"/batch-{bid}"))


def batches(*specs: tuple[str, int, list[str], dict[str, Any]]) -> str:
    """judgements.yaml with one batch per (id, member, after, extra); a prerequisite with
    `dispatched` was dispatched already."""
    lines = ["schema: 21", "tiers: [{n: 1, title: Now}]", "issues:"]
    lines += [f"  demo#{n}: {{tier: 1}}" for _, n, _, _ in specs]
    lines.append("batches:")
    for bid, n, after, extra in specs:
        runner = extra.get("runner", "stub")
        lines += [f"  - id: {bid}", f"    title: {bid}", f'    ids: ["demo#{n}"]', "    wave: 1",
                  f"    launch: {{runner: {runner}, harness: claude, model: m}}"]  # fmt: skip
        if after:
            lines.append(f"    after: [{', '.join(after)}]")
        if extra.get("dispatched"):
            lines += ["    events:", f"      - {{kind: dispatch, at: 2026-12-29T10:00:00Z, "
                      f"runner: stub, handle: h{n}, branch: feat/batch-{bid}}}"]  # fmt: skip
    return "\n".join(lines) + "\n"


def expect(got: dict[str, tuple[str, str]], bid: str, kind: str, *words: str) -> None:
    kind_, detail = got.get(bid, ("nothing", ""))
    if kind_ != kind or any(w not in detail for w in words):
        fail(f"{bid}: expected {kind} with {words}, got {kind_}: {detail} (pass: {got})")


def follow(recovery: str) -> None:
    """Do what a hold's recovery says, one printed command at a time, as someone who knows only
    the text: the conflict step is skipped when the merge did not stop."""
    for command in re.findall(r"`([^`]+)`", recovery):
        if command.startswith("fr triage") or command.endswith("commit --no-edit"):
            continue
        subprocess.run(shlex.split(command), check=True, capture_output=True)


DONE = {"dispatched": True}


def chain_and_fan_in(order: tuple[str, str]) -> None:
    w = World(f"fan-in-{order[0]}{order[1]}", batches(
        ("a", 1, [], DONE), ("b", 2, [], DONE), ("c", 3, ["a"], {}), ("e", 5, ["c"], {}),
        ("d", 4, ["a", "b"], {}), ("u", 6, [], {})))  # fmt: skip
    first = w.drive()
    expect(first, "u", "dispatched")
    if "c" in first or "d" in first or w.launches("c") or w.launches("d"):
        fail(f"a dependent started before its prerequisites landed: {first}")
    member = {"a": 1, "b": 2}
    landed = {order[0]: w.land(order[0], member[order[0]])}
    w.expected["c"] = [landed["a"]] if "a" in landed else []
    got = w.drive()
    if w.launches("d"):
        fail(f"the fan-in started with one of two landed: {got}")
    landed[order[1]] = w.land(order[1], member[order[1]])
    w.expected.update(c=[landed["a"]], d=[landed["a"], landed["b"]])
    got = w.drive()
    expect(got, "d", "dispatched")
    counts = {bid: w.launches(bid) for bid in "cdeu"}
    if counts != {"c": 1, "d": 1, "e": 0, "u": 1}:
        fail(f"launches {counts} after both landed: {got}")
    w.land("u", 6)  # a slot frees, so the in-flight cap does not hold e
    w.expected["e"] = [w.land("c", 3)]  # the chain's second link: c lands, e starts from it
    got = w.drive()
    expect(got, "e", "dispatched")
    if w.launches("e") != 1:
        fail(f"e launched {w.launches('e')} times once c landed: {got}")


def squash() -> None:
    w = World("squash", batches(("a", 1, [], DONE), ("c", 3, ["a"], {})))
    w.expected["c"] = [w.land("a", 1, squash=True)]
    expect(w.drive(), "c", "dispatched")


def ops_post_and_a_later_move() -> None:
    w = World("ops-post", batches(("a", 1, [], DONE), ("c", 3, ["a"], {})))
    w.expected["c"] = [w.land("a", 1, labels=("gate:ops-post",))]
    got = w.drive()
    if w.launches("c") or "c" in got:
        fail(f"an outstanding ops-post gate did not keep c waiting: {got}")
    w.prs = [replace_labels(p, []) for p in w.prs]  # its ops-post instance settled
    w.save()
    w.commit("unrelated.txt")
    git(w.dev, "push", "-q", "origin", "main")  # a later, unrelated move of the default branch
    expect(w.drive(), "c", "dispatched")


def replace_labels(pr: PullRequest, labels: list[str]) -> PullRequest:
    return pr.model_copy(update={"labels": labels})


def failed_fetch_and_stale_starts() -> None:
    w = World("stale", batches(("a", 1, [], DONE), ("c", 3, ["a"], {}), ("f", 7, ["a"], {}),
                                ("g", 8, ["a"], {})))  # fmt: skip
    local_head = git(w.clone, "rev-parse", "HEAD")
    git(w.clone, "branch", "feat/batch-f")  # a branch made before the landing
    res = subprocess.run(["fr", "isolation", "up", "--branch", "feat/batch-g"], cwd=w.clone,
                         capture_output=True, text=True)  # a workspace made before it  # fmt: skip
    if res.returncode != 0:
        fail(f"the stale workspace could not be made: {res.stdout}{res.stderr}")
    landing = w.land("a", 1)
    w.expected.update(c=[landing], f=[landing], g=[landing])
    w.fetch_fails = True
    got = w.drive()
    for bid in "cfg":
        expect(got, bid, "held", "(fetch-failed)", "unable to access the origin")
    if git(w.clone, "branch", "--list", "feat/batch-c") or w.runner.launched:
        fail("a failed fetch made a branch or launched")
    w.fetch_fails = False
    got = w.drive()
    expect(got, "c", "dispatched")
    if git(w.clone, "rev-parse", "feat/batch-c") == local_head:
        fail("c started from the stale local HEAD")
    for bid in "fg":
        expect(got, bid, "held", "(stale-start)", landing, "To recover: 1.")
        follow(got[bid][1])
    got = w.drive()
    expect(got, "f", "dispatched")
    expect(got, "g", "dispatched")


def obsolete_then_waived() -> None:
    w = World("obsolete", batches(("a", 1, [], {}), ("c", 3, ["a"], {})))
    w.issues[1] = "closed"  # never dispatched, every member closed: obsolete
    w.save()
    got = w.drive()
    expect(got, "c", "blocked", "a is obsolete", "fr triage batch waive c --after a")
    res = subprocess.run(["fr", "triage", "batch", "waive", "c", "--after", "a", "--reason",
                          "fixed upstream", "--repo", REPO, "--dir", str(w.state)],
                         capture_output=True, text=True)  # fmt: skip
    if res.returncode != 0:
        fail(f"batch waive refused: {res.stdout}{res.stderr}")
    expect(w.drive(), "c", "dispatched")
    if "Waived prerequisites, whose landings it starts without: `a`" not in w.briefs["c"]:
        fail("the brief does not name the waived prerequisite")


def stops() -> None:
    """A driver stopped before the proof, after the record, after the branch and after the
    launch launches each batch exactly once."""
    w = World("stops", batches(("a", 1, [], DONE), ("p", 11, ["a"], {}), ("r", 12, ["a"], {}),
                                ("q", 13, ["a"], {})))  # fmt: skip
    landing = w.land("a", 1)
    w.expected.update(p=[landing], r=[landing], q=[landing])
    git(w.clone, "fetch", "-q", "origin")
    # after the record: the record is there, the branch is not
    git(w.clone, "config", "--add", "branch.feat/batch-r.fr-requires", f"{landing} a")
    # after the branch: both are there
    git(w.clone, "config", "--add", "branch.feat/batch-q.fr-requires", f"{landing} a")
    git(w.clone, "branch", "--no-track", "feat/batch-q", "origin/main")
    w.drive()  # p: stopped before the proof is a pass that never ran
    w.drive()  # after the launch: the next pass finds it dispatched
    for bid in "prq":
        if w.launches(bid) != 1:
            fail(f"{bid} was launched {w.launches(bid)} times")


def remote_runner() -> None:
    w = World("cloud", batches(("a", 1, [], DONE), ("c", 3, ["a"], {"runner": "claude-cloud"})),
              remote_runner=True)  # fmt: skip
    git(w.clone, "branch", "feat/batch-c")  # a stale local branch a local start would be
    landing = w.land("a", 1, push=False)
    w.expected["c"] = [landing]
    expect(w.drive(), "c", "held", "(not-landed)", landing)
    git(w.bare, "update-ref", "refs/heads/main", landing)  # origin's main gets it
    expect(w.drive(), "c", "dispatched")
    if f"fr isolation up --branch feat/batch-c --requires {landing}" not in w.briefs["c"]:
        fail("the remote brief's way in carries no --requires")
    if git(w.clone, "config", "--get-all", "branch.feat/batch-c.fr-requires", check=False):
        fail("a remote runner's dispatch wrote a record in the driver's clone")


CASES: list[Callable[[], None]] = [
    lambda: chain_and_fan_in(("a", "b")), lambda: chain_and_fan_in(("b", "a")), squash,
    ops_post_and_a_later_move, failed_fetch_and_stale_starts, obsolete_then_waived, stops,
    remote_runner,
]  # fmt: skip

if __name__ == "__main__":
    for i, case in enumerate(CASES):
        print(f"case {i}", file=sys.stderr)
        case()
