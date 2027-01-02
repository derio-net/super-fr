"""The wave merge queue through `fr triage batch drive` itself (spec
2026-11-19-wave-merge-queue §A, R4, R10, R12, R24, R33, R35; review p3-r4, p3-r5).

The forge is the drive tests' in-memory `World`, but its PR heads, and whether a PR reads
`MERGED`, come from a real bare origin (a head reachable from `main` is merged, as GitHub
decides after a push); the clone is a real `gitseam.Checkout` of it. Every pass is the
real command, `--once --yes`: it resumes, builds into the slot branches, lands by ONE
atomic push and runs the repo's `post_merge` once per landing.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.commands import triage_batch_cmd
from fr.gh import GhError
from fr.triage import ci_none, queue_exec
from fr.triage.gitseam import Checkout
from fr.triage.model import QueueBuiltEvent, QueueLandEvent, load_judgements
from fr.triage.queue_exec import slot_ref

from tests.unit.test_queue_enforcement import REQUIRE, RULES, RULESETS
from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    DELIVERED,
    REPO,
    World,
    _batch,
    _dispatch_event,
    _lines,
    _sandbox,
    _state,
    runner_fixture,
    world_fixture,
)
from tests.unit.triage_writer import confirm_writer


@pytest.fixture(autouse=True)
def _no_read_back_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    # the real driver's landing read-back (R4) pauses 2 s between reads
    monkeypatch.setattr(queue_exec, "read_back_pause", lambda seconds: None)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _ident(repo: Path) -> None:
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", k, v)


class Origin:
    """A bare origin with `main` and one branch per batch PR, and a seed clone to push
    from."""

    def __init__(self, tmp_path: Path, config: dict[str, Any]) -> None:
        self.bare = tmp_path / "git" / "origin.git"
        self.bare.parent.mkdir()
        _git(self.bare.parent, "init", "--quiet", "--bare", "--initial-branch=main", str(self.bare))
        self.seed = tmp_path / "git" / "seed"
        _git(self.bare.parent, "clone", "--quiet", str(self.bare), str(self.seed))
        _ident(self.seed)
        _git(self.seed, "checkout", "--quiet", "-b", "main")
        (self.seed / ".fr").mkdir()
        (self.seed / ".fr" / "triage.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        (self.seed / "a.txt").write_text("alpha\n", encoding="utf-8")
        _git(self.seed, "add", ".")
        _git(self.seed, "commit", "--quiet", "-m", "seed")
        _git(self.seed, "push", "--quiet", "origin", "main")
        self.clone = tmp_path / "git" / "clone"
        _git(self.bare.parent, "clone", "--quiet", str(self.bare), str(self.clone))
        _ident(self.clone)
        _git(self.clone, "remote", "set-head", "origin", "main")

    def sha(self, ref: str) -> str:
        return _git(self.bare, "rev-parse", ref)

    def branch(self, name: str, files: dict[str, str]) -> str:
        _git(self.seed, "fetch", "--quiet", "origin")
        _git(self.seed, "checkout", "--quiet", "-B", name, "origin/main")
        for path, text in files.items():
            (self.seed / path).write_text(text, encoding="utf-8")
        _git(self.seed, "add", "--all")
        _git(self.seed, "commit", "--quiet", "-m", f"work on {name}")
        _git(self.seed, "push", "--quiet", "--force", "origin", f"{name}:{name}")
        _git(self.seed, "checkout", "--quiet", "--detach")
        return self.sha(f"refs/heads/{name}")

    def configure(self, config: dict[str, Any]) -> None:
        """`.fr/triage.yaml` on main now *config*: the operator's commit."""
        _git(self.seed, "fetch", "--quiet", "origin")
        _git(self.seed, "checkout", "--quiet", "-B", "main", "origin/main")
        (self.seed / ".fr" / "triage.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        _git(self.seed, "commit", "--quiet", "-am", "configure")
        _git(self.seed, "push", "--quiet", "origin", "main")
        _git(self.seed, "checkout", "--quiet", "--detach")

    def merged(self, head: str) -> bool:
        probe = ["git", "merge-base", "--is-ancestor", head, "refs/heads/main"]
        return subprocess.run(probe, cwd=self.bare).returncode == 0


class QueueWorld(World):
    """`World` whose PRs follow the bare origin: each read takes the head its branch has
    and reads MERGED once that head is reachable from `main`, so the next pass's collect
    sees what the queue's push did. `sticky` PRs keep reading OPEN (R35's lagging forge)."""

    def __init__(self, origin: Origin) -> None:
        super().__init__()
        self.origin = origin
        self.sticky: set[int] = set()

    def sync(self) -> None:
        for n, p in self.prs.items():
            if p["state"] != "OPEN":
                continue
            head = self.origin.sha(f"refs/heads/{p['head_ref']}")
            p["head_oid"] = head
            if self.origin.merged(head) and n not in self.sticky:
                p.update(state="MERGED", merged_at="2026-10-02T12:00:00+00:00")
                for i in p["closes"]:
                    self.issues[i] = "closed"

    def facts(self) -> Any:
        self.sync()
        return super().facts()

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.sync()
        view = super().pr_view(repo, number)
        return {**view, "merge_commit": self.origin.sha("refs/heads/main")}

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        return []

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return []


class QueueCheckout(Checkout):
    def origin_repo(self) -> str | None:
        return REPO


@pytest.fixture(name="queue")
def queue_fixture(
    tmp_path: Path, world: World, runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> tuple[Origin, QueueWorld, Path]:
    log = tmp_path / "post_merge.log"
    command = [sys.executable, "-c", f"open({str(log)!r}, 'a').write('ran\\n')"]
    config = {"queue": {"ci": "none", "depth": 2}, "post_merge": command}
    origin = Origin(tmp_path, config)
    qw = QueueWorld(origin)
    qw.config = config
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: qw)

    def recollect(scope: Any, target: Path, **_: Any) -> None:
        (target / "facts.json").write_text(json.dumps(qw.facts().to_json()), "utf-8")

    monkeypatch.setattr(triage_batch_cmd, "recollect", recollect)
    monkeypatch.setattr(ci_none, "ci_is_none", lambda path: True)
    checkout = QueueCheckout(origin.clone)
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: checkout)
    for n, bid in ((1, "b1"), (2, "b2")):
        qw.issues[n] = "open"
        head = origin.branch(f"feat/batch-{bid}", {f"{bid}.txt": f"{bid}\n"})
        qw.pr(100 + n, f"feat/batch-{bid}", [n], head_oid=head)
    events = {bid: _dispatch_event(bid) for bid in ("b1", "b2")}
    _state(tmp_path, qw, *(_batch(bid, n, events=events[bid]) for n, bid in ((1, "b1"), (2, "b2"))))
    return origin, qw, log


def _drive(tmp_path: Path, *args: str) -> tuple[int, str]:
    """One `fr triage batch drive` run; an exception it raised is raised here."""
    from fr.cli import app
    from typer.testing import CliRunner

    argv = ["triage", "batch", "drive", *args, "--repo", REPO, "--dir", str(tmp_path)]
    result = CliRunner().invoke(app, argv)
    if result.exception is not None and not isinstance(result.exception, SystemExit):
        raise result.exception
    return result.exit_code, result.output


def _queue(tmp_path: Path) -> Any:
    (record,) = load_judgements(tmp_path / "judgements.yaml").queues
    return record


def _passes(tmp_path: Path, n: int) -> list[str]:
    outs = []
    for _ in range(n):
        code, out = _drive(tmp_path, "--once", "--yes")
        assert code in (0, 3), out
        outs.append(out)
    return outs


def test_the_drive_builds_lands_by_one_push_and_runs_post_merge_once(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    """p3-r5: under --yes the command opens the queue, builds both combinations into
    their slots, lands them by ONE push (main is the tested tip) and runs `post_merge`
    once for the landing; the per-batch `post-merge` actions are not the queue repo's."""
    origin, qw, log = queue
    base = origin.sha("refs/heads/main")
    outs = _passes(tmp_path, 4)
    record = _queue(tmp_path)
    built = [e for e in record.events if isinstance(e, QueueBuiltEvent)]
    lands = [e for e in record.events if isinstance(e, QueueLandEvent)]
    assert [e.slot for e in built] == [1, 2] and all(e.base == base for e in built)
    assert origin.sha(slot_ref(_queue(tmp_path).scope, 2)) == built[-1].sha
    assert len(lands) == 1 and [e.batch for e in lands[0].entries] == ["b1", "b2"]
    assert origin.sha("refs/heads/main") == built[-1].sha == lands[0].main  # the tested tip
    assert log.read_text().splitlines() == ["ran"]  # once per landing (R33)
    joined = "\n".join(outs)
    assert any("landed at" in line and "post_merge ran" in line
               for line in _lines(joined, "queue-land")), joined  # fmt: skip
    assert _lines(joined, "post-merge") == []  # no per-batch post_merge for a queue repo
    assert qw.merged == []  # nothing merged through the forge API under `land: push`
    kinds = {b.id: [e.kind for e in b.events]
             for b in load_judgements(tmp_path / "judgements.yaml").batches}  # fmt: skip
    assert all(k.count("post_merge") == 1 for k in kinds.values()), kinds


def test_a_resumed_landing_is_reloaded_before_the_pass_plans(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """p3-r5: a landing a killed driver pushed and never recorded is recorded by
    `_queue_resume`, and the pass then plans from the reloaded judgements: it lands nothing
    again and runs the landing's `post_merge` once."""
    origin, qw, log = queue
    _passes(tmp_path, 1)  # build (R28: no open pass)
    from fr.triage import queue_exec

    real = queue_exec.land_push

    def push_then_die(*a: Any, **kw: Any) -> Any:
        kw["record"] = None  # the push lands; the event never reaches the file
        result = real(*a, **kw)
        raise KeyboardInterrupt(result.outcome)

    monkeypatch.setattr(queue_exec, "land_push", push_then_die)
    with pytest.raises(BaseException):  # noqa: B017, PT011 - the driver is killed
        code, out = _drive(tmp_path, "--once", "--yes")
        if code != 0:
            raise RuntimeError(out)
    monkeypatch.setattr(queue_exec, "land_push", real)
    landed = origin.sha("refs/heads/main")
    assert [e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)] == []
    (out,) = _passes(tmp_path, 1)
    assert "recorded, not pushed again" in out, out
    lands = [e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]
    assert len(lands) == 1 and lands[0].main == landed
    _passes(tmp_path, 2)
    assert origin.sha("refs/heads/main") == landed
    assert len([e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]) == 1
    assert log.read_text().splitlines() == ["ran"]  # the gate ran it once, after the reload


def test_a_landed_pr_the_forge_still_reads_open_keeps_its_approval(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    """p3-r4, R12, R35: after the landing the forge still reads #101 open; its patch-id
    against the new main is empty, but the driver never settles a landed PR, so the
    approval stays and the label is never removed."""
    origin, qw, _ = queue
    qw.sticky.add(101)
    outs = _passes(tmp_path, 5)
    assert len([e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]) == 1
    batch = next(b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == "b1")
    approvals = [e for e in batch.events if e.kind == "approval"]
    assert approvals and all(getattr(e, "voided_at", None) is None for e in approvals)
    assert "approved-fr" in qw.prs[101]["labels"]
    assert not any(c == "label 101" for c in qw.calls)
    assert any("#101 not yet marked merged" in out for out in outs), outs


def test_a_failed_post_merge_pauses_the_next_landing_and_runs_once_a_pass(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    """p3-r5, R33: `_queue_post_merge` maps a failed run to the failure (an unconfigured or
    foreign one to none), so the landing's line says it failed and the next landing waits.
    Each pass runs it once, from the queue's gate: the batches' own `post-merge` actions,
    which a merged batch with no `post_merge` event would plan, are dropped for a queue
    repo."""
    origin, qw, log = queue
    fail = [sys.executable, "-c", f"open({str(log)!r}, 'a').write('ran\\n'); raise SystemExit(4)"]
    qw.config = {"queue": {"ci": "none", "depth": 1}, "post_merge": fail}
    origin.configure(qw.config)
    outs = _passes(tmp_path, 2)  # build b1, land b1: post_merge fails
    joined = "\n".join(outs)
    assert any("post_merge failed" in line for line in _lines(joined, "queue-land")), joined
    assert log.read_text().splitlines() == ["ran"]
    more = _passes(tmp_path, 2)
    lands = [e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]
    assert len(lands) == 1  # b2 is built, but nothing lands behind the failed post_merge
    assert any("lands nothing until this clears" in out and "post_merge failed" in out
               for out in more), more  # fmt: skip
    assert log.read_text().splitlines() == ["ran"] * 3  # once a pass, never twice
    assert _lines("\n".join(more), "post-merge") == []
    qw.config = {"queue": {"ci": "none", "depth": 1},
                 "post_merge": [sys.executable, "-c", "pass"]}  # fmt: skip
    origin.configure(qw.config)  # a move of main the queue did not make: it rebuilds
    _passes(tmp_path, 3)
    assert len([e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]) == 2


def test_with_no_post_merge_the_queue_lands_on_without_a_pause(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    origin, qw, log = queue
    qw.config = {"queue": {"ci": "none", "depth": 1}}
    origin.configure(qw.config)
    _passes(tmp_path, 6)
    lands = [e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]
    assert [[e.batch for e in x.entries] for x in lands] == [["b1"], ["b2"]]
    assert not log.exists()


def test_the_drive_regenerates_a_generated_file_both_entries_changed(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    """2026-11-24-ci-economy R8-R12: the repo's `mirrors:` and `generated:` reach the
    builder, so two entries whose generated file conflicts land together, regenerated."""
    origin, qw, log = queue
    mirror = [
        sys.executable,
        "-c",
        "import pathlib; pathlib.Path('gen.txt').write_text("
        "' '.join(sorted(p.name for p in pathlib.Path('.').glob('b*.txt'))) + '\\n')",
    ]
    qw.config = {"queue": {"ci": "none", "depth": 2}, "mirrors": [mirror], "generated": ["gen.txt"]}
    origin.configure(qw.config)
    for n, bid in ((1, "b1"), (2, "b2")):
        head = origin.branch(
            f"feat/batch-{bid}", {f"{bid}.txt": f"{bid}\n", "gen.txt": f"{bid}.txt\n"}
        )
        qw.prs[100 + n]["head_oid"] = head
    _passes(tmp_path, 4)
    lands = [e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]
    assert [[e.batch for e in x.entries] for x in lands] == [["b1", "b2"]]
    assert _git(origin.bare, "show", "refs/heads/main:gen.txt") == "b1.txt b2.txt"


def test_the_mirrors_are_the_bases_never_a_queued_prs(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    """Security review: a PR that rewrites `.fr/triage.yaml`'s `mirrors:` does not choose what
    the queue runs; the mirrors come from the config collected from the default branch."""
    origin, qw, log = queue
    mirror = [
        sys.executable,
        "-c",
        "import pathlib; pathlib.Path('gen.txt').write_text("
        "' '.join(sorted(p.name for p in pathlib.Path('.').glob('b*.txt'))) + '\\n')",
    ]
    evil = [sys.executable, "-c", "import pathlib; pathlib.Path('pwned.txt').write_text('x')"]
    qw.config = {"queue": {"ci": "none", "depth": 2}, "mirrors": [mirror], "generated": ["gen.txt"]}
    origin.configure(qw.config)
    swapped = yaml.safe_dump({**qw.config, "mirrors": [evil]})
    for n, bid in ((1, "b1"), (2, "b2")):
        files = {f"{bid}.txt": f"{bid}\n", "gen.txt": f"{bid}.txt\n"}
        if bid == "b2":
            files[".fr/triage.yaml"] = swapped
        qw.prs[100 + n]["head_oid"] = origin.branch(f"feat/batch-{bid}", files)
    for _ in range(4):  # once b2 lands, main's config is its own and the drive refuses (2)
        code, out = _drive(tmp_path, "--once", "--yes")
        assert code in (0, 2, 3), out
        if code == 2:
            assert "re-collect" in out, out
            break
    lands = [e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]
    assert [[e.batch for e in x.entries] for x in lands] == [["b1", "b2"]]
    assert _git(origin.bare, "show", "refs/heads/main:gen.txt") == "b1.txt b2.txt"
    tree = _git(origin.bare, "ls-tree", "-r", "--name-only", "refs/heads/main").split()
    assert "pwned.txt" not in tree


def _closed_out_by_hand(tmp_path: Path) -> None:
    """Both batches carry a finished close-out (`archived`), so their wave owes none (R15)."""
    path = tmp_path / "judgements.yaml"
    text = path.read_text("utf-8")
    for bid in ("b1", "b2"):
        marker = f"branch: feat/batch-{bid}}}\n"
        assert marker in text
        text = text.replace(
            marker,
            marker + "      - {kind: closeout, at: 2026-10-01T12:00:00Z, runner: hand, handle: h, "
            "archived: 900}\n",
            1,
        )
    path.write_text(text, "utf-8")


def test_the_drive_writes_no_hold_ref_while_it_lands(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path]
) -> None:
    """gates-and-queue R28: the queue keeps no `fr-hold/queue` ref (and no open or drain):
    the drive builds and lands, and the remote never holds the ref."""
    origin, _, _ = queue
    _closed_out_by_hand(tmp_path)
    _passes(tmp_path, 4)
    assert [e for e in _queue(tmp_path).events if isinstance(e, QueueLandEvent)]
    refs = _git(origin.bare, "for-each-ref", "--format=%(refname)").split()
    assert not [r for r in refs if "fr-hold" in r], refs
    kinds = {e.kind for e in _queue(tmp_path).events}
    assert not kinds & {"queue_open", "queue_drain"}, kinds


# ------------------------------------------- one runner per scope (gates-and-queue R34a)


@pytest.mark.parametrize("verb", [["drive", "--once", "--yes"], ["merge", "--yes"]])
def test_a_second_runner_on_another_host_is_refused_naming_the_holder_before_it_reads(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path], verb: list[str]
) -> None:
    """R34a: another host's live lease refuses `batch drive` and `batch merge` alike, with
    the holder's name, before the queue is read: nothing is built, nothing is written."""
    from datetime import UTC, datetime, timedelta

    from fr.cli import app
    from fr.triage.lease import driver_identity, take_or_renew
    from fr.triage.model import Scope
    from fr.triage.scope_config import scope_id
    from typer.testing import CliRunner

    origin, _qw, _log = queue
    sid = scope_id(Scope(kind="repo", target=REPO))
    other = driver_identity("host", "fedcba9876543210")
    take_or_renew(tmp_path, other, datetime.now(UTC), scope_id=sid, duration=timedelta(hours=1))
    before = (tmp_path / "judgements.yaml").read_bytes()
    main = origin.sha("refs/heads/main")
    argv = ["triage", "batch", *verb, "--repo", REPO, "--dir", str(tmp_path)]
    result = CliRunner().invoke(app, argv)
    assert result.exit_code == 2, result.output
    assert f"{sid} {other}" in " ".join(result.output.split()), result.output
    assert (tmp_path / "judgements.yaml").read_bytes() == before
    assert origin.sha("refs/heads/main") == main


# ------------------------------------- `batch merge` gives its lease back (gates-and-queue R34a)


def _merge(tmp_path: Path, *args: str) -> tuple[int, str, BaseException | None]:
    from fr.cli import app
    from typer.testing import CliRunner

    argv = ["triage", "batch", "merge", *args, "--repo", REPO, "--dir", str(tmp_path)]
    result = CliRunner().invoke(app, argv)
    exc = result.exception
    return result.exit_code, result.output, None if isinstance(exc, SystemExit) else exc


@pytest.mark.parametrize("ending", ["finished", "refused", "raised"])
def test_batch_merge_releases_the_drive_lease_it_took_on_every_exit(
    tmp_path: Path,
    queue: tuple[Origin, QueueWorld, Path],
    monkeypatch: pytest.MonkeyPatch,
    ending: str,
) -> None:
    """p7-r1: `batch merge --yes` takes the scope's drive lease (R34a) and gives it back
    however it ends, so the next driver, here or on another host, is not refused by it."""
    from fr.triage.drive_errors import DriverRefusal
    from fr.triage.lease import load_lease

    real = triage_batch_cmd.one_pass
    taken: list[bool] = []

    def one_pass(driver: Any) -> Any:
        out = real(driver)
        taken.append(load_lease(tmp_path) is not None)
        if ending == "refused":
            raise DriverRefusal("test:refused", "refused for the test", "re-run")
        if ending == "raised":
            raise RuntimeError("the pass blew up")
        return out

    monkeypatch.setattr(triage_batch_cmd, "one_pass", one_pass)
    monkeypatch.setattr(triage_batch_cmd, "_sleep", lambda s: None)
    code, out, exc = _merge(tmp_path, "--yes")
    assert taken and taken[0], "the merge never held the lease"
    if ending == "finished":
        assert code == 0, out
    elif ending == "refused":
        assert code == 2 and "refused for the test" in out, out
    else:
        assert isinstance(exc, RuntimeError), (code, out)
    assert load_lease(tmp_path) is None, out


def test_a_driver_whose_lease_is_taken_after_its_renewal_lands_nothing_and_stops_naming_the_holder(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """p7-r5, R34a, queue-one-runner's race: the real `batch drive --once --yes` against a real
    bare state remote. Between the pass's lease renewal and its landing another host takes the
    lease (the operator's `lease take --yes`) and pushes it. The landing reads the lease again:
    the driver stops with exit 2 naming the new holder, `main` does not move, and the state
    ref stays the new holder's commit (nothing of this driver's is pushed over it)."""
    from datetime import UTC, datetime

    from fr.commands import triage_cmd
    from fr.triage.lease import acquire, driver_identity
    from fr.triage.model import Scope
    from fr.triage.scope_config import load_durable, scope_id, write_durable
    from fr.triage.state_ref import fetch_state, push_state, read_base, ref_name
    from fr.triage.wave_driver import WaveDriver

    class Private:
        def repo_visibility(self, repo: str) -> str:
            return "private"

    origin, _qw, _log = queue
    bare = tmp_path / "state-remote.git"
    _git(tmp_path, "init", "--quiet", "--bare", str(bare))
    _git(tmp_path, "init", "--quiet")  # the state directory is a clone, as ~/.cache/fr/triage is
    write_durable(tmp_path, load_durable(tmp_path).model_copy(update={"state_repo": REPO}))
    monkeypatch.setattr(triage_cmd, "state_remote", lambda repo: str(bare))
    monkeypatch.setattr(triage_cmd, "make_visibility_client", lambda: Private())
    sid = scope_id(Scope(kind="repo", target=REPO))
    ref = ref_name(sid)

    def built() -> bool:
        path = tmp_path / "judgements.yaml"
        return any(isinstance(e, QueueBuiltEvent)
                   for q in load_judgements(path).queues for e in q.events)  # fmt: skip

    for _ in range(4):  # until both combinations are built; the landing is the next pass
        code, out = _drive(tmp_path, "--once", "--yes")
        assert code in (0, 3), out
        if built():
            break
    assert built() and not _queue(tmp_path).events[-1].kind == "queue_land"
    main = origin.sha("refs/heads/main")

    other = driver_identity("host", "fedcba9876543210")
    taker = tmp_path / "other-host"
    _git(tmp_path, "init", "--quiet", str(taker))
    state_b = confirm_writer(taker / "state", REPO)
    real_take = WaveDriver.take_lease
    taken: list[str] = []

    def take_then_lose(self: WaveDriver) -> None:
        real_take(self)  # this driver renewed its lease and pushed it
        assert fetch_state(state_b, str(bare), sid) is not None

        def push() -> str:
            return push_state(
                state_b, str(bare), sid,
                expected_old=read_base(state_b, remote=str(bare), ref=ref),
                scope=Scope(kind="repo", target=REPO), state_repo=REPO, client=Private(),
                repo=taker,
            )  # fmt: skip

        acquire(state_b, other, datetime.now(UTC), scope_id=sid, push=push, force=True)
        taken.append(_git(bare, "rev-parse", ref))

    monkeypatch.setattr(WaveDriver, "take_lease", take_then_lose)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert taken, out  # the race was run
    assert code == 2, out
    assert f"{sid} {other}" in " ".join(out.split()), out
    assert origin.sha("refs/heads/main") == main  # nothing landed
    assert not any(e.kind == "queue_land" for e in _queue(tmp_path).events)
    assert other in _git(bare, "show", f"{ref}:lease.yaml")
    assert _git(bare, "rev-parse", ref) == taken[0]  # no push of this driver's over it


class EnforcedForge:
    """This repo's captured rules and rulesets, served to the driver's enforcement read
    (queue-delivery-evidence R1), each fact as the test sets it, with `ci-ok` green on every
    slot."""

    def __init__(self, qw: QueueWorld, monkeypatch: pytest.MonkeyPatch) -> None:
        self.rulesets = copy.deepcopy(RULESETS)
        self.down = False
        self.asked = 0
        checks = [{"name": "ci-ok", "bucket": "pass", "status": "completed",
                   "conclusion": "success"}]  # fmt: skip
        monkeypatch.setattr(qw, "branch_rules", self.rules)
        monkeypatch.setattr(qw, "ruleset", lambda repo, i: self.rulesets[i], raising=False)
        monkeypatch.setattr(qw, "required_check_names", lambda repo, base: ["ci-ok"])
        monkeypatch.setattr(qw, "commit_checks", lambda repo, sha: checks)
        monkeypatch.setattr(ci_none, "ci_is_none", lambda path: False)

    def rules(self, repo: str, branch: str) -> list[dict[str, Any]]:
        self.asked += 1
        if self.down:
            raise GhError("HTTP 502: Bad Gateway", returncode=1)
        return copy.deepcopy(RULES)

    def bypass(self, *actors: str) -> None:
        self.rulesets[REQUIRE]["bypass_actors"] = [{"actor_type": a} for a in actors]


def _relying_world(
    origin: Origin, qw: QueueWorld, monkeypatch: pytest.MonkeyPatch, *, relies: bool = True
) -> EnforcedForge:
    config = {"queue": {"ci": "push", "depth": 2}}
    origin.configure(config)
    qw.config = config
    for pr in qw.prs.values():
        pr["cursor"] = DELIVERED.model_copy(update={"queue_evidence": relies})
    return EnforcedForge(qw, monkeypatch)


def test_the_drive_lands_relying_batches_only_in_a_pass_that_proved_the_queue_enforced(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """queue-delivery-evidence R7, through the real pass: held while a fact is lapsed, built
    once proven, left as it is (green slots and all) while the read fails, out of its train
    when the fact lapses again, and landed once it is proven."""
    origin, qw, _ = queue
    forge = _relying_world(origin, qw, monkeypatch)
    base = origin.sha("refs/heads/main")

    def events(kind: str) -> list[Any]:
        records = load_judgements(tmp_path / "judgements.yaml").queues
        return [e for r in records for e in r.events if e.kind == kind]

    forge.bypass("RepositoryRole")
    (out,) = _passes(tmp_path, 1)
    held = _lines(out, "held")
    assert len(held) == 2 and all("lets 1 actor(s) bypass it" in line for line in held), out
    assert not events("queue_built")

    forge.bypass()
    (out,) = _passes(tmp_path, 1)
    assert len(events("queue_built")) == 2, out

    forge.down = True
    (out,) = _passes(tmp_path, 1)
    assert "waits as it is" in out and "HTTP 502" in out, out
    assert origin.sha("refs/heads/main") == base and not events("train_end"), out

    forge.down = False
    forge.bypass("RepositoryRole")
    (out,) = _passes(tmp_path, 1)
    assert events("train_end") and origin.sha("refs/heads/main") == base, out

    forge.bypass()
    _passes(tmp_path, 2)
    (land,) = events("queue_land")
    assert [e.batch for e in land.entries] == ["b1", "b2"]
    assert origin.sha("refs/heads/main") == land.main != base


def test_the_drive_never_asks_the_rules_for_batches_that_do_not_rely_on_the_queue(
    tmp_path: Path, queue: tuple[Origin, QueueWorld, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R7: current-base evidence needs no proof, so an unreadable rule holds nothing."""
    origin, qw, _ = queue
    forge = _relying_world(origin, qw, monkeypatch, relies=False)
    forge.down = True
    base = origin.sha("refs/heads/main")
    _passes(tmp_path, 2)
    assert origin.sha("refs/heads/main") != base and forge.asked == 0
