"""The DevOps stage: `fr ops gate --run <id>` (spec 2026-10-22-fr-ops R15, §I).

A sequencer: it decides the next stage and runs nothing itself. Its ports run everything:

- `GateHost` runs THIS `fr` on the harness host, in the base checkout (`fr isolation
  up/exec/verify-merge`), and fetches;
- `OpsTree` is the ops workspace `chore/ops-<slug>` (`fr.triage.gitseam.Worktree`): git
  there, and this `fr` with the workspace as its checkout (`fr ops trust`, `fr closeout
  outcome`, `fr gate pass`, `fr archive`);
- `GateForge` is the `GhClient` adapter (another forge's label write raises
  `UnsupportedForgeOperation`, which names the manual label);
- `GatePrompt` is the operator's terminal; `GateState` the operator's host-side record of
  the stages done and the head stage 1 verified (`HostGateState`).

The eight stages (`STAGES`) run in order. Each one's completion is recorded host-side,
per operator, outside every checkout (`gate_state_path`), so a rerun resumes at the
first stage that state does not record; stage 2 is done only when the forge reads the PR
MERGED, which the wave merge queue brings about (stage 2 adds `gate:ops-pre-passed` and the
run stops until then, gates-and-queue R29c; no stage tells the queue anything after the merge,
R29g). Stages 1-2 are the pre-merge unit and 3-8 the post-merge unit (`PRE_UNIT`, `POST_UNIT`;
`fr.ops.units` runs one unit alone). The
`gate-stage-<n>` decisions in the plan journal are an audit trail and are NEVER read:
the ops workspace is cut from the PR, so whatever it carries is PR-controlled. The
first failure stops the run, naming the stage. Pre-merge evidence is committed on the ops
branch and never pushed to the PR head, so the reviewed head and its checks stay valid.
"""

from __future__ import annotations

import json
import os
import re
import shlex
from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

from fr.artifacts.layout import repo_rel
from fr.artifacts.view import unsafe_path
from fr.config.space import LEGACY_PROFILES, PROFILES, SPACE_DIR, rel
from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.ghclient import UnsupportedForgeOperation
from fr.git_policy.writer import RemoteWrite, RemoteWriteGate, RemoteWriteRefused
from fr.hostclient import FORGE_ERRORS
from fr.journal.model import (
    JournalEntry,
    JournalScope,
    append_journal_entry,
    journal_now,
)
from fr.labels import OPS_PRE_PASSED, LabelDef, passed_gates
from fr.ops import placement as ops_placement
from fr.ops import placement_writes
from fr.ops.answers import TooManyMisses, ask_answer

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.acceptance.model import Row, Walk
    from fr.ops.holds import GateItem
    from fr.ops.load import LoadedOp
    from fr.run.model import RunState
    from fr.spec import Step as TestPlanStep
    from fr.spec import StepGate
    from fr.verification.exit import Exit

STAGE_PREFIX = "gate-stage-"
PROFILES_FILES = (LEGACY_PROFILES, rel(PROFILES))
"""The profile declarations at both their paths (S1 R9, R13): a PR rewriting either never
brings a privileged profile up."""
ARCHIVED_JOURNALS = repo_rel("journal-archived")
INSTANCE_STAGES = frozenset({4, 5, 6, 7})  # recorded per gate instance (R7)
FIRST_PUSHED_STAGE = 3  # the ops branch holds only default-branch code from the rebase on
GATE_DIR_ENV = "FR_OPS_GATE_DIR"
SHA_RE = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
CLOSED_STATES = frozenset({"DONE", "N/A"})
STATUS_OK_CODES = (0, 1, 3)  # every op reported; 2 is a refusal (`fr ops status`, R3)


class StageFailed(Exception):  # noqa: N818 — a stage's stop, not a fault
    """A stage could not complete; `why` is what the operator reads."""

    def __init__(self, why: str, *, code: int = 1) -> None:
        super().__init__(why)
        self.why = why
        self.code = code  # 2: a refusal (the merge head moved), 1: any other stop


# --------------------------------------------------------------------------- ports


class Restart(Exception):  # noqa: N818 — a signal to `run`, not a fault
    """A stage forgot later stages (a refresh reopened ops): `run` goes back to the first
    stage the host state does not record (spec 2026-11-27-ops-gate-truth R6)."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


class MergeConflict(Exception):  # noqa: N818 — git's verdict, carried to the stage
    """A merge into the ops branch conflicted and was aborted: the conflicted paths."""

    def __init__(self, paths: Sequence[str]) -> None:
        super().__init__(", ".join(paths))
        self.paths = tuple(paths)


class GateHost(Protocol):
    def materialise(self, ref: str, paths: Sequence[str]) -> Path:
        """A fresh temporary directory holding *paths* as *ref* carries them (`git archive
        <ref> -- <paths>`), paths absent at *ref* skipped. The caller removes it."""
        ...

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        """This `fr` in the base checkout: (exit, stdout). *terminal*: the operator's
        terminal attached and nothing captured (an `interactive: true` op)."""
        ...

    def fetch(self, ref: str, *, strict: bool = False) -> None:
        """`git fetch origin <ref>` in the base checkout. A failure warns and continues
        (the PR's own branch may be deleted while its head is still here), or, with
        *strict*, raises: the refresh must never diff a stale default branch (l-errors-r1)."""
        ...

    def changed_paths(self, base: str, head: str, paths: Sequence[str]) -> list[str]:
        """The *paths* (pathspecs) *head* changed since it forked from *base*, in the base
        checkout (`git diff --name-only --merge-base --end-of-options <base> <head> --
        <paths>`). The merge base, never *base*'s tip: what the default branch gained
        after the PR forked is not the PR's change (gh#1266)."""
        ...

    def differing_paths(self, base: str, head: str, paths: Sequence[str]) -> list[str]:
        """The *paths* whose content differs between *base*'s tip and *head* (`git diff
        --name-only --end-of-options <base> <head> -- <paths>`): whether the profile a
        workspace cut from *head* would run is the default branch's own (gh#1266)."""
        ...

    def rev_parse(self, ref: str) -> str | None:
        """The commit *ref* names in the base checkout, or None."""
        ...

    def origin_head(self) -> str | None:
        """The default branch the base checkout's `origin/HEAD` names, or None."""
        ...

    def workspace(self, branch: str) -> OpsTree | None:
        """The ops workspace of *branch*, or None while it is not up."""
        ...

    def patch_id(self, head: str, default: str) -> str | None:
        """*head*'s patch-id against `origin/<default>` in the base checkout (the one the
        merge queue pins a release to), or None when git cannot say."""
        ...

    def clean_succession(self, verified: str, head: str) -> bool:
        """Whether *head* follows *verified* only by moves that cannot change the PR's diff
        (`fr.triage.gitseam.Checkout.landed_succession`: a merge brings in only main as it
        stood before the PR landed), in the base checkout; False when git cannot say."""
        ...

    def proof_covers(self, proved: str, head: str, at: Path) -> bool:
        """Whether an open PR's *head* still is the build proven at *proved*
        (`fr.triage.gitseam.Checkout.proof_covers`, read in the checkout *at*, whose placement
        says which files are fr's own); `StageFailed` when git cannot say."""
        ...

    def review_covers(self, reviewed: str, tree: str, head: str) -> bool:
        """Whether an open PR's *head* is what a review at *reviewed* (code tree *tree*) read:
        the same code with no merge since, or a clean merge of the default branch (gh#2174).
        `StageFailed` when git cannot say."""
        ...

    def queue_configured(self, default: str) -> bool:
        """Whether `.fr/triage.yaml` at the freshly fetched `origin/<default>` declares a
        `queue:` block, so the wave merge queue serves this repo. A read that fails raises
        `StageFailed` with the error: unreadable is not "not configured"."""
        ...


class OpsTree(Protocol):
    path: Path

    def head(self) -> str: ...

    def show(self, ref: str, path: str) -> str | None:
        """*path*'s text at *ref*, or None when it does not exist there."""
        ...

    def list_files(self, ref: str, folder: str) -> list[str]:
        """The repo-relative paths of the files directly in *folder* at *ref*, sorted; `[]`
        when *ref* has no such folder."""
        ...

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        """This `fr` on the host with the ops workspace as its checkout."""
        ...

    def commit_paths(self, paths: list[str], message: str) -> str | None: ...

    def rebase_onto(self, new_base: str, upstream: str) -> None: ...

    def reset_to(self, ref: str) -> None:
        """Move the checked-out branch to *ref* (stage 3 under quiet and stealth, R14: the
        ops branch holds no evidence there, so nothing is replayed)."""
        ...

    def take_files_of(self, ref: str, message: str) -> None:
        """A merge commit of *ref* whose files are exactly *ref*'s (gh#2003): the branch moves
        forward, so one pushed before still pushes. An uncommitted change, or a file on disk
        that git would write over, is refused, never lost."""
        ...

    def is_ancestor(self, sha: str) -> bool:
        """Whether the commit *sha* is already in the ops branch (`git merge-base
        --is-ancestor`): merging it again would change nothing (review p1-r5)."""
        ...

    def here(self, shas: Sequence[str]) -> bool:
        """Whether each of *shas* is a commit this repository still has."""
        ...

    def show_bytes(self, ref: str, path: str) -> bytes | None:
        """*path*'s exact content at *ref*, or None when it does not exist there."""
        ...

    def made_on(self, branch: str) -> Container[str]:
        """The digests of the op records and walks `fr ops` wrote on *branch* in this clone
        (`fr.ops.own_records`); `OSError` when that cannot be read."""
        ...

    def follows(self, head: str, earlier: Sequence[str]) -> bool:
        """Whether PR head *head* only added to its *earlier* heads (each is its ancestor): false
        once the PR's branch was rewritten."""
        ...

    def replay_bound(self, head: str, earlier: Sequence[str]) -> str:
        """The commit to give `rebase_onto` as the upstream of a replay onto *head* that leaves
        out the commits of every one of the *earlier* heads."""
        ...

    def holds(self, head: str, earlier: Sequence[str]) -> bool:
        """Whether the ops branch is PR head *head* and nothing else but its own commits: none of
        the PR's *earlier* heads' commits, nor a copy of one, that *head* no longer has. With no
        earlier head, or one that is not here, only *head* itself is that. False while a merge or
        a rebase is unfinished."""
        ...

    def in_default(self, sha: str, default: str) -> bool:
        """Whether *sha* is in the history of `origin/<default>`: a commit the default branch
        already holds, which no push of this run added."""
        ...

    def merge_commit(self, sha: str, message: str) -> str:
        """Merge exactly the commit *sha* (a full object id, the one the refresh diffed and
        the operator confirmed; never a ref a later fetch could move, review p1-sec-r1) into
        the ops branch with a merge commit; the new head. Never a rebase: the pushed ops
        branch moves forward only, so its lease holds (spec 2026-11-27-ops-gate-truth R3).
        A conflict is aborted, leaving HEAD and the working tree as they were, and raised
        as `MergeConflict`."""
        ...

    def remote_head(self, branch: str) -> str | None:
        """The sha origin holds for *branch*, or None when it holds none."""
        ...

    def push(self, branch: str, lease: str | None = None) -> None:
        """Push HEAD to *branch*: with *lease*, only while the remote is still at that sha
        (`--force-with-lease`); without, only as a new branch (refusing an existing one)."""
        ...

    def product_changes(
        self, default: str, since: str | None = None
    ) -> tuple[list[str], list[str]]:
        """What the ops changed in the product (spec 2026-12-03-metadata-off-product-branch
        R8a), after a fetch: the paths the ops branch's own commits changed since *since*
        (the head an earlier code PR carried), else since it forked from `origin/<default>`,
        that still differ from that tip, and the paths uncommitted in the workspace
        (untracked ones included), each sorted."""
        ...


class GateForge(Protocol):
    def default_branch(self, *, cwd: Path, run: Any = None) -> str | None: ...

    def pr_view(self, repo: str, number: int) -> dict[str, Any]: ...

    def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]: ...

    def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]: ...

    def ensure_labels(self, repo: str, labels: list[Any]) -> None: ...

    def edit_pr_labels(
        self, repo: str, pr: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None: ...

    def open_pr_for_head(self, repo: str, branch: str) -> dict[str, Any] | None: ...

    def pr_create(self, repo: str, *, head: str, base: str, title: str, body: str) -> int: ...

    def create_pr(
        self, repo: str, *, head: str, base: str, title: str, body: str, draft: bool
    ) -> dict[str, Any]: ...

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]: ...

    def comment_pr(self, repo: str, pr: int, body: str) -> None: ...

    def edit_issue_comment(self, repo: str, comment_id: int, body: str) -> None: ...

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]: ...

    def repo_permission(self, repo: str, login: str) -> str: ...

    def viewer_login(self) -> str: ...

    # the repo's settings: whether a pass label needs a comment (`fr.triage.ops_pre_pass`)
    def read_file(self, repo: str, path: str) -> str: ...

    # the landing order's reads (`fr.ops.order.OrderForge`)
    def list_label_names(self, repo: str, prefix: str) -> list[str]: ...

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]: ...


def unsupported_refusal(forge: Any, needs: type = GateForge) -> str | None:
    """Why no stage may act through *forge*, or None (gh#2094): the operations of *needs* (a
    protocol, so the list cannot fall behind the stages) that its adapter declares
    unsupported. Asked before the first stage, never found out half way through one."""
    from typing import get_protocol_members

    from fr.ghclient import FORGE_PARITY_ISSUE, declares_unsupported

    lacks = sorted(op for op in get_protocol_members(needs) if declares_unsupported(forge, op))
    if not lacks:
        return None
    return (
        f"fr's {getattr(forge, 'backend', 'unknown')} support lacks operations this gate needs: "
        f"{', '.join(lacks)} (tracked in {FORGE_PARITY_ISSUE}); nothing was done. `fr ops trust` "
        "and `fr ops status` still work"
    )


class GatePrompt(Protocol):
    def confirm(self, text: str) -> bool: ...

    def ask(self, text: str) -> str: ...


class AuditLog(Protocol):
    def record(self, n: int, title: str, body: str) -> None: ...


class JournalLedger:
    """The `gate-stage-<n>` decisions written to the ops workspace's plan journal (live, or
    archived once stage 8 moved it), or for a planless run (*scope* `debug`) to its debug
    journal. AUDIT ONLY: the workspace is cut from the PR, so anything it carries is
    PR-controlled and is never read back (p4-gate-state-host-side). The stage state is
    `HostGateState`."""

    def __init__(self, root: Path, slug: str, scope: JournalScope = "plan") -> None:
        self.root = root
        self.slug = slug
        self.scope: JournalScope = scope

    def record(self, n: int, title: str, body: str) -> None:
        path = (
            placement_writes.ops_journal(self.root, self.slug)
            if self.scope == "plan"
            else placement_writes.debug_ops_journal(self.root, self.slug)
        )
        text = path.read_text() if path.is_file() else ""
        sid, k = f"{STAGE_PREFIX}{n}", 1
        while f"id={sid} " in text:  # a retried stage writes a second audit line
            k += 1
            sid = f"{STAGE_PREFIX}{n}-{k}"
        entry = JournalEntry(
            kind="decision",
            scope=self.scope,
            id=sid,
            created=journal_now(),
            title=title,
            body=body,
        )
        append_journal_entry(path, self.slug, entry)


def gate_state_dir() -> Path:
    """`$FR_OPS_GATE_DIR`, else `$XDG_STATE_HOME/fr/ops-gate`, else
    `~/.local/state/fr/ops-gate`: beside the trust store, outside every checkout."""
    override = os.environ.get(GATE_DIR_ENV)
    if override:
        return Path(override)
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "fr" / "ops-gate"


def gate_state_path(repo_root: Path, run_id: str) -> Path:
    from fr.ops import trust

    return gate_state_dir() / trust.repo_key(repo_root) / f"{run_id}.json"


class GateState(Protocol):
    def stages(self, instance: str | None = None) -> set[int]: ...

    def head(self) -> str | None: ...

    def cut(self) -> str | None: ...

    def set_cut(self, sha: str) -> None: ...

    def asked(self) -> list[str]: ...

    def add_asked(self, sha: str) -> None: ...

    def heads(self) -> list[str]: ...

    def gone(self) -> tuple[frozenset[str], frozenset[str]]: ...

    def set_gone(self, heads: Iterable[str], held: Iterable[str]) -> None: ...

    def pushed(self) -> str | None: ...

    def set_pushed(self, sha: str) -> None: ...

    def carried(self) -> str | None: ...

    def set_carried(self, sha: str) -> None: ...

    def mark(self, n: int, *, head: str | None = None, instance: str | None = None) -> None: ...

    def set_passed(self, head: str) -> None: ...

    def finished(self) -> str | None: ...

    def reopened(self) -> tuple[frozenset[str], frozenset[str]]: ...

    def set_reopened(self, ops: Iterable[str], before: Iterable[str]) -> None: ...

    def clear_reopened(self, ops: Iterable[str] | None = None) -> None: ...

    def pending_merge(self) -> str | None: ...

    def set_pending_merge(self, sha: str | None) -> None: ...

    def forget(self, from_stage: int) -> None: ...

    def forgotten(self, instance: str | None = None) -> set[int]: ...

    def artifact_pin(self) -> str | None: ...

    def set_artifact_pin(self, sha: str) -> None: ...

    def artifact_seen(self) -> str | None: ...

    def set_artifact_seen(self, sha: str) -> None: ...

    def drop_artifact_pin(self) -> None: ...


class HostGateState:
    """The operator's own record of a run's DevOps stage (R15): the stages done and the PR
    head stage 1 verified, as JSON written atomically 0600 (`fr.ops.trust`'s writer)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _data(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text())
        except OSError, ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def stages(self, instance: str | None = None) -> set[int]:
        """The stages done: the flat record (stages 1-3, 7, 8 and every stage of an unscoped
        instance), or a scoped *instance*'s own (`stages_by_instance`, spec
        2026-11-29-tester-gate-walker R7). A file written before instances has only the
        flat record, which reads as the unscoped instance's."""
        data = self._data()
        if _scoped(instance):
            by = data.get("stages_by_instance")
            raw = _by_new_name(by).get(str(instance)) if isinstance(by, dict) else None
        else:
            raw = data.get("stages")
        raw = raw if isinstance(raw, list) else []
        return {n for n in raw if isinstance(n, int) and not isinstance(n, bool)}

    def head(self) -> str | None:
        head = self._data().get("head")
        return str(head) if head is not None else None

    def cut(self) -> str | None:
        """The PR head the ops workspace was cut from (p4-r5)."""
        cut = self._data().get("cut")
        return str(cut) if cut is not None else None

    def set_cut(self, sha: str) -> None:
        """Record the cut; the heads asked for until now are settled by it (`asked`)."""
        kept = {k: v for k, v in self._data().items() if k != "asked"}
        self._write({**kept, "cut": sha, "heads": list(dict.fromkeys([*self.heads(), sha]))})

    def asked(self) -> list[str]:
        """The PR heads stage 1 asked the ops workspace to be brought to since the cut, oldest
        first: any of them may have been merged there by hand (review p2-r18)."""
        raw = self._data().get("asked")
        return [str(s) for s in raw] if isinstance(raw, list) else []

    def add_asked(self, sha: str) -> None:
        if sha not in (asked := self.asked()):
            self._write({**self._data(), "asked": [*asked, sha]})

    def heads(self) -> list[str]:
        """Every head this host ever cut the ops workspace from or asked it to be brought to,
        oldest first. Unlike `asked`, no later cut settles one: what the PR carried there is
        never the stage's own evidence, wherever a merge left it. A file written before fr kept
        them tells its cut, its verified head and the ones still asked for."""
        data = self._data()
        raw = data.get("heads")
        kept = [str(s) for s in raw] if isinstance(raw, list) else []
        named = [str(s) for s in (data.get("cut"), data.get("head")) if s is not None]
        return list(dict.fromkeys([*kept, *named, *self.asked()]))

    def gone(self) -> tuple[frozenset[str], frozenset[str]]:
        """The earlier heads git could not give when they were read, and what evidence the ops
        workspace held when each was first missed (`fr.ops.earlier_heads`)."""
        raw = self._data().get("gone")
        raw = raw if isinstance(raw, dict) else {}

        def names(key: str) -> frozenset[str]:
            value = raw.get(key)
            return frozenset(str(i) for i in value) if isinstance(value, list) else frozenset()

        return names("heads"), names("held")

    def set_gone(self, heads: Iterable[str], held: Iterable[str]) -> None:
        self._write({**self._data(), "gone": {"heads": sorted(heads), "held": sorted(held)}})

    def pushed(self) -> str | None:
        """The ops branch's sha fr last pushed: the lease of the next push."""
        pushed = self._data().get("pushed")
        return str(pushed) if pushed is not None else None

    def set_pushed(self, sha: str) -> None:
        self._write({**self._data(), "pushed": sha})

    def carried(self) -> str | None:
        """The ops branch's head the last code PR carried under quiet and stealth (spec
        2026-12-03-metadata-off-product-branch R8a, p9-r4): what came before it is never
        carried again."""
        carried = self._data().get("carried")
        return str(carried) if carried is not None else None

    def set_carried(self, sha: str) -> None:
        self._write({**self._data(), "carried": sha})

    def mark(self, n: int, *, head: str | None = None, instance: str | None = None) -> None:
        data = self._data()
        # the scoped record first: an older file's flat list is every instance's until now,
        # so editing it for the unscoped instance must not edit theirs (p3-r3)
        _put_forgotten_by(data, _forgotten_by(data))
        if _scoped(instance):
            by = data.get("stages_by_instance")
            by = _by_new_name(by) if isinstance(by, dict) else {}
            by[str(instance)] = sorted(self.stages(instance) | {n})
            data["stages_by_instance"] = by
            # done again for THIS instance only: another instance stays forgotten (R7)
            forgot = _forgotten_by(data)
            forgot[str(instance)] = forgot.get(str(instance), forgot[ANY_INSTANCE]) - {n}
            _put_forgotten_by(data, forgot)
        else:
            data["stages"] = sorted(self.stages() | {n})
            data["forgotten"] = sorted(self.forgotten() - {n})
        if head is not None:
            data["head"] = head
        self._write(data)

    def set_passed(self, head: str) -> None:
        """Record that stage 2 passed `ops-pre` here at PR head *head*, or found that pass on the
        PR. No stage is marked: stage 2 is done only once the PR merged."""
        self._write({**self._data(), "passed": head})

    def finished(self) -> str | None:
        """The PR head this host finished the ops-pre unit for, with the ops it last saw
        (`artifact_seen`), or None: while the unit is only begun, stopped before its pass, was sent
        back to stage 1 (`forget`) or has done stage 1 again for another head."""
        head, passed = self.head(), self._data().get("passed")
        return head if head is not None and 1 in self.stages() and passed == head else None

    def reopened(self) -> tuple[frozenset[str], frozenset[str]]:
        """The ops a refresh reopened, and the plan-journal entry ids present at that
        refresh: none of those closes a reopened op (spec 2026-11-27-ops-gate-truth R6)."""
        raw = self._data().get("reopened")
        raw = raw if isinstance(raw, dict) else {}

        def ids(key: str) -> frozenset[str]:
            value = raw.get(key)
            return frozenset(str(i) for i in value) if isinstance(value, list) else frozenset()

        return ids("ops"), ids("before")

    def set_reopened(self, ops: Iterable[str], before: Iterable[str]) -> None:
        self._write({**self._data(), "reopened": {"ops": sorted(ops), "before": sorted(before)}})

    def clear_reopened(self, ops: Iterable[str] | None = None) -> None:
        """Clear the reopened ops: all of them, or only *ops* (the ones a ops-post instance's
        stage 4 applied again, spec 2026-11-29-tester-gate-walker R7), so another
        instance's reopened op stays reopened."""
        data = self._data()
        left = set() if ops is None else set(self.reopened()[0]) - set(ops)
        if left:
            before = sorted(self.reopened()[1])
            data["reopened"] = {"ops": sorted(left), "before": before}
        else:
            data.pop("reopened", None)
        self._write(data)

    def pending_merge(self) -> str | None:
        """The default-branch commit a refresh could not merge (a conflict, a failed merge
        commit), which the operator is told to merge by hand (l-errors-r3): the next
        refresh adds the plan-journal entries it carries to the reopened ops' `before`."""
        sha = self._data().get("pending_merge")
        return str(sha) if sha is not None else None

    def set_pending_merge(self, sha: str | None) -> None:
        data = self._data()
        if sha is None:
            data.pop("pending_merge", None)
        else:
            data["pending_merge"] = sha
        self._write(data)

    def forget(self, from_stage: int) -> None:
        """Drop stages *from_stage* and later; the heads, the lease and the reopened ops
        stay, so the same run goes back to *from_stage* (R6)."""
        data = self._data()
        data["stages"] = sorted(n for n in self.stages() if n < from_stage)
        if from_stage <= 2:
            data.pop("passed", None)
        by = data.get("stages_by_instance")
        if isinstance(by, dict):  # every instance goes back too: one refresh, one workspace
            data["stages_by_instance"] = {
                i: sorted(n for n in self.stages(i) if n < from_stage) for i in by
            }
        dropped = set(range(from_stage, max(STAGE_BY_NUMBER) + 1))
        _put_forgotten_by(data, {i: f | dropped for i, f in _forgotten_by(data).items()})
        data["forgotten"] = sorted(self.forgotten() | dropped)
        self._write(data)

    def forgotten(self, instance: str | None = None) -> set[int]:
        """The stages a refresh forgot that have not been done again since (review p1-r1):
        while stage 6 is one, a `gate:<instance>-passed` label on the PR predates the
        refresh. Per instance (R7): a scoped instance's own record, else the `*` record of
        the instances not done again since; the unscoped one's are the flat record."""
        data = self._data()
        if not _scoped(instance):
            return _ints(data.get("forgotten"))
        forgot = _forgotten_by(data)
        return forgot.get(str(instance), forgot[ANY_INSTANCE])

    def artifact_pin(self) -> str | None:
        """Under quiet and stealth, the artifact branch's commit stage 1 started from: the
        evidence it carries counts for nothing inside the stages (spec
        2026-12-01-gate-blockers-shared R7). None under repo, and in a file written before."""
        pin = self._data().get("artifact_pin")
        return str(pin) if pin is not None else None

    def set_artifact_pin(self, sha: str) -> None:
        self._write({**self._data(), "artifact_pin": sha})

    def artifact_seen(self) -> str | None:
        """The artifact branch's commit the stage last brought its checkout to (R15's
        comparison point); the pin until a refresh moves it."""
        seen = self._data().get("artifact_seen")
        return str(seen) if seen is not None else None

    def set_artifact_seen(self, sha: str) -> None:
        self._write({**self._data(), "artifact_seen": sha})

    def drop_artifact_pin(self) -> None:
        """Forget the pin and the comparison point: only for a pin stage 1 took in the same
        run it then refused in, before any evidence was read under it (review p5b-r3)."""
        data = self._data()
        data.pop("artifact_pin", None)
        data.pop("artifact_seen", None)
        self._write(data)

    def _write(self, data: dict[str, Any]) -> None:
        from fr.ops.trust import _write_private

        _write_private(self.path, json.dumps(data, indent=2, sort_keys=True) + "\n")


ANY_INSTANCE = "*"
"""The `forgotten_by_instance` key of every scoped instance with no record of its own."""


def _forgotten_by(data: Mapping[str, Any]) -> dict[str, set[int]]:
    """Each scoped instance's forgotten stages, `ANY_INSTANCE` for the rest. Fails closed:
    a file written before instances (only the flat `forgotten`, or the branch-only
    `forgotten_scoped`) reads as forgotten for every instance, and a record of the wrong
    shape forgets every stage."""
    raw = data.get("forgotten_by_instance")
    if raw is None:
        legacy = data.get("forgotten_scoped", data.get("forgotten"))
        return {ANY_INSTANCE: _ints(legacy)}
    if not isinstance(raw, dict) or not isinstance(raw.get(ANY_INSTANCE), list):
        return {ANY_INSTANCE: set(STAGE_BY_NUMBER)}
    return {i: _ints(v) for i, v in _by_new_name(raw).items()}


def _by_new_name(raw: Mapping[Any, Any]) -> dict[str, Any]:
    """A state file's per-instance record keyed by the instances' new names (spec
    2026-12-09-gates-and-queue R29b): a stage in flight at the upgrade wrote the old ones.
    A key written under the new name wins over the old spelling of the same instance."""
    from fr.gates import read_old_gate

    keys = sorted(raw, key=lambda k: read_old_gate(str(k)) == str(k))  # old names first
    return {read_old_gate(str(k)): raw[k] for k in keys}


def _put_forgotten_by(data: dict[str, Any], forgot: Mapping[str, set[int]]) -> None:
    data["forgotten_by_instance"] = {i: sorted(f) for i, f in sorted(forgot.items())}
    data.pop("forgotten_scoped", None)  # the branch-only records it replaces
    data.pop("remarked_by_instance", None)


def _ints(raw: Any) -> set[int]:
    """The stage numbers of a state-file list; anything else reads as none."""
    if not isinstance(raw, list):
        return set()
    return {n for n in raw if isinstance(n, int) and not isinstance(n, bool)}


def _scoped(instance: str | None) -> bool:
    """Whether *instance* names an environment: only those are recorded apart."""
    from fr.gates import env_of

    return env_of(instance) is not None


def valid_sha(sha: str, what: str) -> str:
    """*sha* when it is a full hex object id; a refusal (exit 2) otherwise, so nothing a
    forge or a file says reaches git as an option."""
    if not SHA_RE.match(sha or ""):
        raise StageFailed(f"{what} {sha!r} is not a full commit sha; nothing done", code=2)
    return sha


# ------------------------------------------------------------------------- context


def own_remote(gate: Gate, tree: OpsTree, remote: str) -> bool:
    """Whether the remote ops branch at *remote* is a push of fr's own: a commit the ops
    branch holds that is not a default-branch commit (a branch someone else made at a
    default-branch commit is not fr's to move; review p7-r5, p9-r2)."""
    return tree.is_ancestor(remote) and not tree.in_default(remote, gate.default)


@dataclass(frozen=True)
class GateTarget:
    """What the command resolved: the run, its PR, its plan and the ops profile. A planless
    debug run (spec 2026-12-batch-workflow-solo §D) has no plan (*plan_rel* None): its ops
    are the declaration it pinned, read through `fr.ops.source`, and its evidence is in its
    debug journal (*debug_journal*, the journal's layout name). Only its `ops-pre` unit runs
    here; every stage that reads a plan asks `plan` and refuses one."""

    run: RunState
    repo: str  # OWNER/REPO
    pr: int
    plan_rel: str | None  # docs/fr/plans/<slug>; None for a planless run
    profile: str
    primary: Path  # the base checkout `fr isolation …` is told about (`--repo`)
    # Under quiet and stealth (spec 2026-12-01-gate-blockers-shared R11-R13): where the run
    # was found, the branch its feature names (the stage's workspace acts for it),
    # and the stealth tracking ref (`fr.placement.stealth.StealthRef`).
    placement: str = "repo"
    owner_branch: str | None = None
    stealth_ref: Any = None
    # the feature's directory in the artifact space; None under repo
    feature_root: Path | None = None
    debug_journal: str | None = None  # a planless run's debug journal (its layout name)

    def __post_init__(self) -> None:
        if self.plan_rel is None and not self.debug_journal:
            raise ValueError(f"run {self.run.run} has no plan and names no debug journal")

    @property
    def feature_branch(self) -> str:
        """The branch the stage acts for: the feature's own, else the run's branch."""
        return self.owner_branch or self.run.branch

    @property
    def planless(self) -> bool:
        return self.plan_rel is None

    @property
    def plan(self) -> str:
        """The run's plan directory; a stage that needs one refuses a planless run (exit 2)."""
        if self.plan_rel is None:
            raise StageFailed(
                f"run {self.run.run} has no plan: only its ops-pre unit runs in the DevOps "
                f"stage (`fr ops gate --run {self.run.run} --gate ops-pre`); nothing done",
                code=2,
            )
        if unsafe_path(self.plan_rel.rstrip("/")):  # a cursor is input (gh#1829)
            raise StageFailed(
                f"run {self.run.run} names the plan {self.plan_rel!r}, which is not a path inside "
                "the checkout; nothing done",
                code=2,
            )
        return self.plan_rel

    @property
    def slug(self) -> str:
        """The plan's name, or a planless run's id: what names the ops branch and commits."""
        return Path(self.plan_rel).name if self.plan_rel is not None else self.run.run

    @property
    def rerun(self) -> str:
        """The options that run stage 1 again: a planless run is served its ops-pre unit only."""
        return f"--run {self.run.run} --yes" + (" --gate ops-pre" if self.planless else "")

    @property
    def evidence(self) -> tuple[JournalScope, str]:
        """The journal the run's op evidence and the stage's audit go to: `(scope, name)`."""
        if self.plan_rel is not None:
            return "plan", self.slug
        assert self.debug_journal is not None  # __post_init__
        return "debug", self.debug_journal

    def source_args(self) -> list[str]:
        """What names the op source to an `fr ops` call besides a plan directory: the run."""
        return ["--run", self.run.run]

    @property
    def feature(self) -> str:
        return self.run.branch

    @property
    def ops_branch(self) -> str:
        return f"chore/ops-{self.slug}"


@dataclass
class Gate:
    """One `fr ops gate` invocation: the target, its ports and what it said."""

    COMMAND: ClassVar[str] = "fr ops gate"  # what a refusal tells the operator to run

    target: GateTarget
    host: GateHost
    forge: GateForge
    prompt: GatePrompt
    say: Callable[[str], None]
    state: GateState
    # The invocation's git.push/git.pr gate, asking through `prompt` (spec
    # 2026-11-30-push-settings-gate R7). Required: a default would push without asking.
    remote: RemoteWriteGate
    audit_factory: Callable[[Path, str, JournalScope], AuditLog] = JournalLedger
    # The gate instance the stage being run walks (stages 4-6 a devops one, stage 7 a tester
    # one; spec 2026-11-29-tester-gate-walker R7); None outside the walk: the unscoped one.
    instance: str | None = None
    walk: tuple[str, ...] = ()  # the instances `run` walks, in R3's order
    passed_here: set[str] = field(default_factory=set)  # instances this run passed
    # the files and heads `fr.ops.earlier_heads` already said it cannot read, each said once
    said_unread: set[str] = field(default_factory=set, repr=False)
    # The last walker's close-out under quiet and stealth (spec 2026-12-03 R8, R9; review
    # p8-r1): `fr.closeout.close_out` in this process, so its holds arrive structured.
    close_out: Callable[[Path, str], Any] = field(
        default_factory=lambda: placement_writes.close_out_in_process, repr=False
    )
    # The landing order (gates-and-queue R29d): the earlier PRs whose held instances order
    # against the given one (`fr.ops.order.earlier_open`), read before an ops-post instance's
    # stage 4 by the post-merge unit and the whole-stage run alike (review p3-r1); None reads
    # no order (a test that is not about it).
    order: Callable[[str], Sequence[tuple[int, tuple[str, ...]]]] | None = field(
        default=None, repr=False
    )
    # `--before <n> --why <reason>`: go ahead of PR <n>'s open post-merge ops, recorded by
    # `record_skip(instance, n, why)` in this feature's `after-merge/` first.
    skip: tuple[int, str] | None = None
    record_skip: Callable[[str, int, str], None] | None = field(default=None, repr=False)
    # The PRs an instance was already recorded going ahead of (review p3-r7); None reads the
    # feature's `after-merge/gate-passes.yaml` (`placement_writes.recorded_order_skips`).
    skipped: Callable[[str], set[int]] | None = field(default=None, repr=False)
    # Why the ops profile may not run a unit (R29f, `fr.ops.profile.unserved`), asked by the
    # whole-stage run before each unit's first stage (review p3-r1): `(gate, any_env)`; None
    # asks nothing (the one-unit runs refuse before the engine starts).
    serves: Callable[[str, bool], str | None] | None = field(default=None, repr=False)
    _view: dict[str, Any] | None = field(default=None, repr=False)
    _counted: tuple[dict[str, Any], list[str]] | None = field(default=None, repr=False)
    _default: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        """What the gate says quotes the PR (row ids, commands, git's words): *say* is its one
        way to the operator's screen, and no control character passes it."""
        from fr.ops.mask import strip_control

        out = self.say
        self.say = lambda line: out(strip_control(line))

    # -- reads ----------------------------------------------------------------

    def view(self, *, fresh: bool = False) -> dict[str, Any]:
        if self._view is None or fresh:
            self._view = self.forge.pr_view(self.target.repo, self.target.pr)
        return self._view

    def labels(self, *, fresh: bool = False) -> list[str]:
        """The PR's label names as every reader of its gates sees them: a pass label that does
        not count read as its hold (`fr.triage.ops_pre_pass.counted_labels`, spec
        2026-12-batch-only-operator-approves R8), so the walker walks that gate again. A label
        set the forge did not return, or a pass label whose count cannot be read, is unread,
        never "no labels": a refusal (exit 2), so no held instance reads as passed or released
        (l-errors-r1)."""
        from fr.triage.ops_pre_pass import OpsPreUnreadError, counted_labels

        view = self.view(fresh=fresh)
        raw = view.get("labels")
        if raw is None:
            raise StageFailed(
                f"PR #{self.target.pr}'s labels could not be read; nothing done", code=2
            )
        if self._counted is None or self._counted[0] is not view:
            try:
                counted = counted_labels(
                    self.forge, self.target.repo, self.target.pr, [str(n) for n in raw]
                )
            except OpsPreUnreadError as exc:
                raise StageFailed(f"{exc}; nothing done", code=2) from exc
            self._counted = (view, counted)
        return list(self._counted[1])

    def refreshed(self) -> Gate:
        """This gate with the PR re-read from the forge on its next `view`."""
        self.view(fresh=True)
        return self

    @property
    def default(self) -> str:
        """The repo's default branch from TRUSTED sources only (p4-r1 addendum): the
        forge's repo metadata, cross-checked with the base checkout's `origin/HEAD`;
        never the PR's own base ref, which its author chooses."""
        if self._default is None:
            # A forge error (a login page the adapter re-raises, gh#1554; a refused
            # host) is the gate's refusal, naming it — never a traceback (R7).
            try:
                forge = self.forge.default_branch(cwd=self.target.primary)
            except FORGE_ERRORS as exc:
                raise StageFailed(
                    f"cannot read the default branch from the forge: {exc}", code=2
                ) from exc
            origin = self.host.origin_head()
            if not forge or not origin:
                raise StageFailed(
                    "cannot establish the default branch (forge: "
                    f"{forge or 'unknown'}, origin/HEAD: {origin or 'unset'}); run "
                    "`git remote set-head origin --auto` in the base clone",
                    code=2,
                )
            if forge != origin:
                raise StageFailed(
                    f"the forge's default branch {forge} is not origin/HEAD's {origin}; "
                    "nothing done",
                    code=2,
                )
            self._default = forge
        return self._default

    def require_default_base(self) -> None:
        """Refuse a PR whose base is not the trusted default branch: a side branch could
        carry the very profile the stage compares against."""
        base = str(self.view().get("base_ref") or "")
        if base != self.default:
            raise StageFailed(
                f"PR #{self.target.pr} is based on {base or 'unknown'}, not the default "
                f"branch {self.default}; the DevOps stage merges only into it",
                code=2,
            )

    @property
    def branch(self) -> str:
        """The branch this walker records on and pushes: the ops branch."""
        return self.target.ops_branch

    @property
    def evidence_where(self) -> str:
        """Where the walker's evidence is recorded, for operator text (lens
        l-docs-accuracy-r3): `branch` under repo, the artifact branch under quiet and stealth
        (R14)."""
        return self.branch if self.target.placement == "repo" else "the artifact branch"

    def publish(self, tree: OpsTree) -> None:
        """Push `branch` (the ops branch only once stage 3 rebased it onto the default
        branch, so it never carries unmerged PR code), leased on the sha fr last pushed by
        either walker; the sha pushed becomes the next push's lease (spec
        2026-11-29-tester-gate-walker R8a). Under quiet and stealth the artifact branch is
        pushed instead, and the product branch never (spec 2026-12-01-gate-blockers-shared
        R14): that push is never forced, so it takes no lease."""
        if (co := ops_placement.artifact_checkout(self)) is not None:
            placement_writes.push_placement(self, tree, co)
            return
        lease = self.state.pushed()
        remote = tree.remote_head(self.branch)
        if remote is not None and remote == tree.head():
            # a stage that died after its push, before it recorded it (R14): record, push nothing
            self.state.set_pushed(remote)
            return
        if remote is not None and remote != lease and own_remote(self, tree, remote):
            # a push this run made earlier and never recorded: the head holds commits of
            # this run's own. A default-branch commit is in the history too, but a branch
            # someone else made there is not fr's to replace (review p7-r5)
            lease = remote
        self.approve_remote(RemoteWrite("push", self.branch))
        tree.push(self.branch, lease=lease)
        self.state.set_pushed(tree.head())

    def approve_remote(self, write: RemoteWrite) -> None:
        """R7 (push-settings-gate): the first asking write of the invocation asks once,
        naming the ops-branch push and the housekeeping PR; a refusal is the stage's
        (exit 2), before the write."""
        try:
            self.remote.approve(
                [write], may=[RemoteWrite("push", self.branch), RemoteWrite("pr", self.branch)]
            )
        except RemoteWriteRefused as exc:
            # The PR is the last write: under `git.push: auto` the ops branch may already
            # be pushed when a `git.pr: ask` refusal comes (review p2-r1).
            done = (
                "the ops branch pushes stand; no PR was opened"
                if write.kind == "pr"
                else "the ops branch was not pushed and no PR was opened"
            )
            raise StageFailed(f"{exc}; {done}", code=2) from exc

    def tree(self) -> OpsTree:
        tree = self.host.workspace(self.branch)
        if tree is None:
            raise StageFailed(f"the ops workspace {self.branch} is not up")
        if (why := ops_placement.reuse_problem(self.target, self.branch)) is not None:
            raise StageFailed(why, code=2)  # R13: never write a feature it does not act for
        return tree

    def recorded(self) -> set[int]:
        """The stages done, by the HOST state only: never by the ops workspace."""
        return self.state.stages()

    def instance_of(self, base: str) -> str:
        """The instance the current stage walks; *base* (the unscoped one) outside the walk."""
        return self.instance if self.instance is not None else base

    def tester_held(self, instance: str) -> bool:
        """Whether the tester *instance* is still held: never once this run passed it;
        always while it owes work or a refresh forgot its stage 7; otherwise while the PR,
        read afresh, has no `gate:<i>-passed` label and either labels `gate:<i>` or names
        it as the run's gate."""
        if instance in self.passed_here:
            return False
        tree = self.tree()
        # owed work or a stage 7 a refresh forgot holds it whatever its labels say (p3-r4):
        # a `-passed` label from before the refresh never covers a step added since
        if _owed_items(self, tree, instance) or 7 in self.state.forgotten(instance):
            return True
        labels = set(self.labels(fresh=True))
        if f"gate:{instance}-passed" in labels:
            return False
        return f"gate:{instance}" in labels or bool(_tester_owes(self, tree, instance))

    # -- helpers the stages share ---------------------------------------------

    def plan_arg(self, tree: OpsTree | None = None) -> str:
        """The `--plan` every `fr ops` call of the stage names: the run's plan directory as
        the stage itself reads it (`ops_placement.plan_dir`), absolute under quiet and
        stealth, so trust, status and apply load one directory; `plan_rel` under repo."""
        t = self.target
        if t.placement == "repo":
            if tree is not None:  # a rebase may have made it a link since the last stage
                ops_placement.plan_dir(t, tree.path)
            return t.plan
        workspace = (tree if tree is not None else self.tree()).path
        return str(ops_placement.plan_dir(t, workspace))

    def source_args(self, tree: OpsTree | None = None) -> list[str]:
        """The op source every `fr ops` call of the stage names: `--plan <dir>` (`plan_arg`),
        or a planless run's `--run <id>`, whose call checks the run's pin itself."""
        if self.target.planless:
            return self.target.source_args()
        return ["--plan", self.plan_arg(tree)]

    def exec_args(self, *argv: str) -> list[str]:
        t = self.target
        return ["isolation", "exec", "--repo", str(t.primary), "--branch", t.ops_branch,
                "--", "fr", *argv]  # fmt: skip

    def trust(self, tree: OpsTree) -> None:
        """R19: the grant is made on the HOST, at the operator's terminal (`fr ops trust`
        says "already trusted" and writes nothing when it holds), never in the container,
        which sees the store read-only."""
        source = self.source_args(tree)
        code, _ = tree.fr(["ops", "trust", *source], terminal=True)
        if code != 0:
            raise StageFailed(
                f"the op set is not trusted (`fr ops trust {shlex.join(source)}` "
                f"exited {code}); no probe ran"
            )

    def verified_head(self, tree: OpsTree) -> str:
        """The PR head stage 1 cut the ops workspace from and verified the pre-merge ops
        on (p4-merge-head-pinned): the only head stage 2 merges and stage 3 rebases from."""
        head = self.state.head()
        if not head:
            raise StageFailed(f"stage 1 recorded no PR head; {self.redo_stage_1()}", code=2)
        return valid_sha(head, "the recorded PR head")

    def pinned_head(self) -> str:
        """The PR head this run of the stage is pinned to: stage 1's recorded head, else
        the head the ops workspace was cut from."""
        head = self.state.cut() or self.state.head()
        if not head:
            raise StageFailed(f"no PR head is recorded; {self.redo_stage_1()}", code=2)
        return valid_sha(head, "the recorded PR head")

    def redo_stage_1(self) -> str:
        t = self.target
        return (
            f"re-run stage 1 against the PR's head: `fr isolation down --repo {t.primary} "
            f"--branch {t.ops_branch}`, then `fr ops gate {t.rerun}` (it "
            "re-cuts the ops workspace and re-checks trust)"
        )

    def finish(
        self, tree: OpsTree, n: int, body: str, *, head: str | None = None, done: bool = True
    ) -> None:
        """Write stage *n*'s audit line and commit the workspace's evidence on the ops
        branch; from stage 3 on, push it too (p4-r11 correction: before the stage-3 rebase
        the branch holds the UNMERGED PR head, which must never reach a base-repo branch).
        Only then mark the stage done, so a failed commit or push leaves it to retry. With
        *done* False the stage is published but left unrecorded: a rerun acts again. Under
        quiet and stealth the record goes through the placement's commit, pushed from stage
        3 on as the ops branch was, and the ops branch is never committed or pushed (R14)."""
        name = STAGE_BY_NUMBER[n].name
        what = "done" if done else "pushed, not done"
        scope, journal = self.target.evidence
        self.audit_factory(tree.path, journal, scope).record(
            n, f"DevOps stage {n} {what}: {name}", body
        )
        message = f"chore(ops): {self.target.slug} DevOps stage {n} — {name}"
        co = ops_placement.artifact_checkout(self)
        where = self.target.ops_branch if co is None else "the artifact branch"
        try:
            if co is not None:
                placement_writes.commit_evidence(self, tree, co, message)
                if n >= FIRST_PUSHED_STAGE:
                    placement_writes.push_placement(self, tree, co)
            else:
                tree.commit_paths(["docs"], message)
                if n >= FIRST_PUSHED_STAGE:
                    self.publish(tree)
        except Exception as exc:  # noqa: BLE001 — git's own words
            why = exc.why if isinstance(exc, StageFailed) else exc
            code = exc.code if isinstance(exc, StageFailed) else 1  # l-errors-r1: a refusal
            raise StageFailed(
                f"cannot commit and push stage {n}'s record to {where}: {why}", code=code
            ) from exc
        if not done:
            self.say(f"stage {n} ({name}): pushed; not done yet")
            return
        self.state.mark(n, head=head, instance=self.instance if n in INSTANCE_STAGES else None)
        self.say(f"stage {n} ({name}): done")


# --------------------------------------------------------------------- op stages


def _ops(gate: Gate, tree: OpsTree, phase: str, instance: str | None = None) -> list[LoadedOp]:
    """The plan's *phase* ops in order; for a devops *instance*, only the ops whose `env`
    is its environment (none for the unscoped instance; spec 2026-11-29-tester-gate-walker
    R7)."""
    from fr.gates import GateInstance
    from fr.ops.engine import OrderError, order
    from fr.ops.load import OpsLoadError, load_ops

    env = GateInstance.parse(instance).env if instance is not None else None
    try:
        if gate.target.planless:
            every = _run_source(gate, tree).load().ops
        else:
            every = load_ops(ops_placement.plan_dir(gate.target, tree.path), tree.path).ops
        chosen = [
            lo for lo in every if lo.op.phase == phase and (instance is None or lo.op.env == env)
        ]
        return order(chosen, known={lo.op.id for lo in every})
    except (OpsLoadError, OrderError) as exc:
        raise StageFailed(f"the plan's ops cannot be read: {exc}") from exc


def _run_source(gate: Gate, tree: OpsTree) -> Any:
    """A planless run's op source in the ops workspace (`fr.ops.source.run_source`), held to
    the run the command located on the host: the declaration it reads must be the one THAT
    run pinned, whatever cursor the PR-controlled workspace carries (exit 2 otherwise)."""
    from fr.ops.source import SourceError, run_source

    t = gate.target
    try:
        return run_source(tree.path, t.run.run, state=t.run)
    except SourceError as exc:
        raise StageFailed(f"run {t.run.run}'s ops cannot be read: {exc}", code=2) from exc


def _evidence(gate: Gate, tree: OpsTree) -> Any:
    """The op evidence port of the run's evidence journal in the ops workspace: the plan's,
    or a planless run's debug journal (its `after-merge/` part included)."""
    from fr.ops.evidence import JournalEvidence

    if gate.target.planless:
        source = _run_source(gate, tree)
        return JournalEvidence(tree.path, source.key, source.journals())
    return JournalEvidence(tree.path, gate.target.slug)


REPAIR = "While the PR is open, repair it there, push, and run this again"
"""What clears a refusal over an unreadable file of the PR's current head."""


def head_entry_ids(tree: OpsTree, head: str, scope: str, slug: str, *, pr: bool = True) -> set[str]:
    """The ids of the journal entries the PR head itself carries: PR-controlled, so none
    of them closes anything inside the stage (p4-r2). Without *pr*, *head* is the default
    branch's commit that a refresh brings in."""
    from fr.journal.model import JournalParseError, journal_read_rels, parse_journal

    ids: set[str] = set()
    # every location the evidence readers resolve, never only the live one (p4-r2 addendum)
    for path in journal_read_rels(scope, slug):  # type: ignore[arg-type]
        rel = path.as_posix()
        text = tree.show(head, rel)
        if not text:
            continue
        try:
            ids |= {e.id for e in parse_journal(text)}
        except JournalParseError as exc:  # never an empty exclusion: a refusal
            whose, fix = ("the PR's head", f". {REPAIR}") if pr else ("the default branch's", "")
            raise StageFailed(
                f"the journal {rel} at {whose} {head[:12]} cannot be read ({exc}); nothing "
                f"it carries can be told apart from the ops branch's own evidence{fix}",
                code=2,
            ) from exc
    return ids


def _closed(
    lo: LoadedOp,
    row: Mapping[str, Any] | None,
    gate: Gate,
    tree: OpsTree,
    at_head: set[str],
) -> str | None:
    """The op's closing label, or None (R15, p4-r2): its LIVE status row must read DONE or
    N/A; a closure that comes from the journal (an attestation, a proof, a recorded n/a)
    counts only when its entry was added on the ops branch, never one the PR carries."""
    if row is None or str(row.get("state")) not in CLOSED_STATES:
        return None
    label = str(row.get("label") or row.get("state"))
    how = str(row.get("how") or "")
    from_journal = how in ("attested", "proof") or "recorded" in label
    if from_journal:
        ev = _evidence(gate, tree).latest(lo.op.id, runbook=False)
        if ev is None or ev.entry_id in at_head:
            return None
    return label


def _why_not_counted(gate: Gate, tree: OpsTree, lo: LoadedOp) -> str:
    """Why the record that closes *lo* does not count inside the stage (R16): the build moved
    since its proof, no `fr ops` here made the record, or it is from before an update."""
    if (off := _off_build(gate, tree)(lo.op.id)) is not None:
        return f"{_build_moved_why(off)}: record it again on this build; "
    ev = _evidence(gate, tree).latest(lo.op.id, runbook=False)
    ex = ops_placement.exclusions(gate, tree)
    if ev is not None and ev.entry_id in ex.entries_plan | ex.entries_not_made_here:
        if ex.shares_its_id(ev.entry_id):
            return (
                f"its record {ev.entry_id} does not count here: the PR carries a record with the "
                "same id beside the one made here, so which of them is meant cannot be told; "
                "record it again (it gets an id of its own); "
            )
        if ev.entry_id not in ex.entries_plan:
            return (
                f"its record {ev.entry_id} does not count here: nothing shows that `fr ops` made "
                f"it on {gate.branch} (an earlier head of the PR may have carried it), and this "
                "stage did not do it; make sure it is done; "
            )
    return (
        "its record does not count here (it came with the PR, or is from before an update), "
        "and this stage did not do it; make sure it is done; "
    )


def _build_moved_why(off: tuple[str, str, str]) -> str:
    """What `_off_build` found of a record, in words."""
    entry, made_on, why = off
    return f"its record {entry} was made on {made_on[:12]}, and {why}"


def _op_moved(gate: Gate, tree: OpsTree, lo: LoadedOp) -> str | None:
    """The lead that says the op moved since its proof or attestation (R16), or None."""
    from fr.ops.evidence import unbound

    if not lo.op.rows:
        return None
    ev = _evidence(gate, tree).latest(lo.op.id, runbook=False)
    if ev is None or (why := unbound(lo, ev)) is None:
        return None
    if not ev.head or not ev.text:  # nothing is known to have moved (p2-r12)
        return (
            f"its {ev.result} was recorded before fr bound it to a PR head and the op's text, "
            "so it does not count: record it again; "
        )
    return f"its {ev.result} does not count ({why}: the op moved, not the build); "


def _recorded_here(lo: LoadedOp, gate: Gate, tree: OpsTree, at_head: set[str]) -> bool:
    """Whether the op's closure is already recorded on the ops branch. A closure the live
    status observed but nobody recorded (a check that passes on its own) still goes through
    `fr ops apply --yes`, which records it once (R7) and runs nothing: otherwise the gate
    pass reads the op as 'never checked' and refuses (gh#1293)."""
    from fr.ops.evidence import recorded_close

    ev = _evidence(gate, tree).latest(lo.op.id, runbook=False)
    return ev is not None and ev.entry_id not in at_head and recorded_close(lo, ev) is not None


def _excluded(gate: Gate, tree: OpsTree, head: str | None = None) -> Callable[[str], set[str]]:
    """The plan-journal entry ids that close nothing, per op: the PR head's own and those no
    `fr ops` here made (`Exclusions.entries_not_made_here`), for an op a refresh reopened every
    entry from before that refresh (R6), and for an op that names rows a proof or an attestation
    made on a build the PR's product code has left (spec 2026-12-batch-premerge-ops-coverage
    R15; *head*: see `build_moved`). The one place that decides which records count inside the
    stage."""
    from fr.ops.refresh import closure_exclusions

    ex = ops_placement.exclusions(gate, tree)
    reopened = closure_exclusions(gate.state, ex.entries_plan | ex.entries_not_made_here)
    moved = _off_build(gate, tree, head)

    def excluded(op_id: str) -> set[str]:
        off = moved(op_id)
        return reopened(op_id) | ({off[0]} if off is not None else set())

    return excluded


def _off_build(
    gate: Gate, tree: OpsTree, head: str | None = None
) -> Callable[[str], tuple[str, str, str] | None]:
    """Per op id, `(entry id, head, why)` of its latest proof or attestation when that record is
    bound to a head (only an op that names rows records one) that is not the PR's build any more
    (R15, `build_moved`); else None. Read per op when first asked, and only while the PR is open:
    the ops-pre pass binds the PR's own build, and after the merge it stands."""
    from fr.ops.evidence import BOUND_RESULTS

    found: dict[str, tuple[str, str, str] | None] = {}
    evidence: list[Any] = []

    def off(op_id: str) -> tuple[str, str, str] | None:
        if op_id not in found:
            if not evidence:
                evidence.append(_evidence(gate, tree))
            ev = evidence[0].latest(op_id, runbook=False)
            found[op_id] = None
            if (
                ev is not None
                and ev.result in BOUND_RESULTS
                and ev.head
                and str(gate.view().get("state") or "") != "MERGED"
                and (why := build_moved(gate, tree, ev.head, head)) is not None
            ):
                found[op_id] = (str(ev.entry_id), ev.head, why)
        return found[op_id]

    return off


def build_moved(gate: Gate, tree: OpsTree, recorded: str, head: str | None = None) -> str | None:
    """Why the PR is not the build at *recorded*, the head a proof was made on, any more (R15),
    or None: it is the PR head judged, or only commits of fr's own files and clean merges of the
    default branch follow it, in any order (`GateHost.proof_covers`). The stages judge the
    pinned head, where a read that failed counts as moved and is said as what it is. A caller
    that names *head* (`fr ops publish`, the PR's live one) is refused instead (`StageFailed`):
    it would take a pass off for that failure. *recorded* comes from a journal the PR may have
    written, so only a full sha reaches git."""
    judged = gate.pinned_head() if head is None else head
    if recorded == judged:
        return None
    if not SHA_RE.fullmatch(recorded):
        return "that is no full commit sha, so which build it proves cannot be told"
    try:
        if gate.host.proof_covers(recorded, judged, tree.path):
            return None
    except StageFailed as exc:
        if head is not None:
            raise
        return (
            f"whether the build moved since cannot be told ({exc.why}): run this again, and only "
            "if it still cannot"
        )
    return (
        f"the head of PR #{gate.target.pr} is no longer that build: its product code changed, or "
        "a rewrite, or a merge that is not a clean one of the default branch, came between (the "
        "build moved, the op did not)"
    )


def _unclosed(
    gate: Gate, tree: OpsTree, ops: Sequence[LoadedOp], rows: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    """Each op the live status and the ops branch's own evidence do not close."""
    excluded = _excluded(gate, tree)
    out = []
    for lo in ops:
        row = rows.get(lo.op.id)
        if _closed(lo, row, gate, tree, excluded(lo.op.id)) is None:
            live = str(row.get("label") or row.get("state")) if row else "not reported"
            out.append(f"{lo.op.id}: {live}")
    return out


def _status_rows(gate: Gate, phase: str) -> dict[str, Mapping[str, Any]]:
    code, out = gate.host.fr(
        gate.exec_args("ops", "status", *gate.source_args(), "--phase", phase, "--json")
    )
    if code not in STATUS_OK_CODES:
        raise StageFailed(f"`fr ops status --phase {phase}` in the ops workspace exited {code}")
    try:
        rows = json.loads(out or "[]")
    except json.JSONDecodeError as exc:
        raise StageFailed(f"`fr ops status --phase {phase}` printed no readable report") from exc
    for r in rows:
        who = f" (as {r['identity']})" if r.get("identity") else ""
        gate.say(f"  {r['label']}  {r['op']}  {r.get('reason') or r.get('summary') or ''}{who}")
    return {str(r["op"]): r for r in rows}


def apply_phase(gate: Gate, phase: str, instance: str | None = None) -> None:
    """Status, then each op not closed by recorded evidence: confirmed on the host,
    applied through `fr isolation exec … fr ops apply <id> --yes [--yes-mutating]`. With a
    devops *instance*, only the ops of its environment (R7). An op with nothing to run goes
    through `fr ops apply` too, which checks it again and records it when an op before it
    made its check pass (gh#1293); still open, it is left to the operator. The ops that need
    it are not run, the others are, then the stage stops naming what closes each (gh#1983)."""
    from fr.ops.apply import by_hand, confirmation_text

    t = gate.target
    tree = gate.tree()
    gate.trust(tree)
    ops = _ops(gate, tree, phase, instance)
    of = f" for {instance}" if _scoped(instance) else ""
    gate.say(f"{phase} ops of {t.slug}{of}: {len(ops)}")
    rows = _status_rows(gate, phase)
    excluded = _excluded(gate, tree)

    def fr_apply(lo: LoadedOp, flags: list[str]) -> int:
        # an op may refuse a dirty workspace (a placement move does, gh#1990), and the
        # gate's own records must not be what makes it dirty; nor does it, or a conversion of
        # the branch, run over commits that the remote lacks, and those would be the gate's
        message = f"chore(ops): {t.slug} records before op {lo.op.id}"
        placement_writes.keep_partial(gate, message, push=True)
        argv = gate.exec_args("ops", "apply", lo.op.id, *_op_source(gate, tree, lo), *flags)
        code, out = gate.host.fr(argv, terminal=lo.op.interactive)
        if out.strip():
            gate.say(out.rstrip())
        return code

    left_open: set[str] = set()  # the operator closes it
    not_run: dict[str, list[str]] = {}  # op -> the open ops it needs
    for lo in ops:
        op = lo.op
        skip = excluded(op.id)
        closed = _closed(lo, rows.get(op.id), gate, tree, skip) is not None
        # an op that names rows goes through `fr ops apply` once more, which runs nothing
        # for a closed op and writes the walk its closure still owes (spec
        # 2026-12-batch-premerge-ops-coverage R13)
        if closed and _recorded_here(lo, gate, tree, skip) and not op.rows:
            continue
        # a closed one too: `fr ops apply` refuses an op while one it needs is open
        if needs := [n for n in op.needs if n in left_open or n in not_run]:
            not_run[op.id] = needs
            continue
        hand = by_hand(lo) is not None
        state = str(rows.get(op.id, {}).get("state") or "")
        if hand and state == "ESCALATE":  # dealt with before any other op runs
            raise StageFailed(f"op {op.id}: {_closes(gate, tree, lo, rows.get(op.id), not_run)}")
        flags = ["--yes"]
        how = str(rows.get(op.id, {}).get("how") or "")
        if op.rows and closed and how == "checked" and not _recorded_here(lo, gate, tree, skip):
            # its record is carried by the PR head or the pin: the check is recorded again,
            # as a new entry with a new walk (R14)
            flags.append("--again")
        if state not in CLOSED_STATES and not hand:  # it will run: the operator confirms it here
            if not gate.prompt.confirm(confirmation_text(lo)):
                raise StageFailed(f"op {op.id} declined; nothing applied")
            flags += ["--yes-mutating"] if op.mutating else []
        code = fr_apply(lo, flags)
        if code != 0 and not (hand and code == 1):  # 1: open, and nothing ran; 2: a refusal
            raise StageFailed(f"op {op.id}: `fr ops apply {op.id}` exited {code}")
        if code != 0 or (not closed and (op.is_proof or op.check is None)):
            left_open.add(op.id)
    rows = _status_rows(gate, phase)
    still_open = {
        lo.op.id
        for lo in ops
        if _closed(lo, rows.get(lo.op.id), gate, tree, excluded(lo.op.id)) is None
    }
    for lo in ops:  # closed by what ran after it was looked at: recorded, or stage 6 holds it
        if lo.op.id in still_open or lo.op.id not in {*left_open, *not_run}:
            continue
        if still_open.intersection(lo.op.needs):  # recorded by the run that closes its need
            continue
        if _recorded_here(lo, gate, tree, excluded(lo.op.id)):
            continue
        if (code := fr_apply(lo, ["--yes"])) != 0:
            raise StageFailed(f"op {lo.op.id}: `fr ops apply {lo.op.id}` exited {code}")
    left = [(lo, why) for lo in ops for why in _unclosed(gate, tree, [lo], rows)]
    if left:
        raise StageFailed(
            f"{phase} ops not closed: {'; '.join(why for _, why in left)}\n"
            + "\n".join(
                f"  {lo.op.id}: {_closes(gate, tree, lo, rows.get(lo.op.id), not_run)}"
                for lo, _ in left
            )
            + f"\nthen run `{gate.COMMAND} {t.rerun}` again"
        )


def _closes(
    gate: Gate,
    tree: OpsTree,
    lo: LoadedOp,
    row: Mapping[str, Any] | None,
    not_run: Mapping[str, list[str]],
) -> str:
    """What closes the open op *lo* (gh#1983): its check, or the exact command that records
    the operator's word in the ops workspace. The op's own text is never repeated here, beside
    fr's instructions: `fr ops apply` printed it. An op that did not run is never offered a
    command that would close it unrun."""
    from fr.ops.apply import by_hand

    op = lo.op
    state = str((row or {}).get("state") or "")
    if state == "ESCALATE":
        return (
            "ESCALATE: what it guards against is already happening; deal with that before "
            "anything else. No record closes it while it reads so"
        )
    if state == "CANNOT-VERIFY":
        return "a probe of it could not run; fix the ops profile or the identity"
    if needs := not_run.get(op.id):
        return f"not run: it needs {', '.join(needs)}; the next run applies it"
    lead = "" if by_hand(lo) is None else "do the steps printed for it above; "
    if state in CLOSED_STATES:  # only its record closed it, and that record does not count
        lead = _why_not_counted(gate, tree, lo)
    elif (moved := _op_moved(gate, tree, lo)) is not None:
        lead = moved

    def record(verb: str, note: str) -> str:
        return word_commands(gate, tree, lo, verb, note)

    if op.is_proof:
        return f"{lead}it closes by a recorded proof: {record('prove', '<what proved it>')}"
    if op.check is None:
        return f"{lead}it has no check and closes by attestation: " + record(
            "attest", "<what you did>"
        )
    return f"{lead}it closes when its check passes"


# ------------------------------------------------------------------------ stages


def _head_paths(t: GateTarget, spec_rel: str) -> list[str]:
    """What the ops-gap check reads at the PR head (spec 2026-11-01-ops-gate-probes §A),
    plus the run's own spec by the name its cursor records. Under quiet and stealth a branch
    converted to the clean layout keeps that name in the cursor while the spec's directory
    lists it under its new one (spec 2026-12-12-fr-branch-layout), so the spec is asked for by
    name, and the copy holds it where the check reads it."""
    paths = [repo_rel("spec"), t.plan, repo_rel("acceptance-fragment"), SPACE_DIR]
    return paths if spec_rel.rstrip("/") == repo_rel("spec") else [*paths, spec_rel]


def _pinned_matrix(
    t: GateTarget, co: ops_placement.ArtifactCheckout, scratch: Path, pin: str
) -> Effective:
    """Under quiet and stealth, the fold the ops-gap check reads, all of it at artifact pin
    *pin*: the run's own fragments as *scratch* (its artifacts at the pin) holds them, over
    every merged feature's, with the feature roots, the commits each merged feature is frozen
    at and every after-merge amendment read from the pin too (the clean-layout copy of the
    pin, through the conversion when the pin is in the old layout), so what the artifact
    branch gains later changes nothing (a recorded pin never moves). The scratch tree alone
    holds one feature's rows, so a pending amendment of a row another feature defines would
    name an unknown row there. The run's feature is the one its checkout's directory is
    (`features/<yyyy-mm>/<name>` is feature `<yyyy-mm>-<name>`); a directory that names none
    refuses, never the newest feature of the run's branch, which a reused branch makes another
    feature's (R29h)."""
    from fr.acceptance.fold import fold_feature_tree
    from fr.artifacts import clean_layout
    from fr.settings import SettingsError

    found = clean_layout.feature_at(co.toplevel / co.feature_rel)
    if found is None:
        raise SettingsError(f"the run's feature directory {co.feature_rel} names no feature")
    layout = co.view(pin).on_disk(co.branch or None, feature=found[1])
    if layout.own is None:
        raise SettingsError(
            f"the artifact branch at {pin[:12]} holds no feature of {co.branch or co.feature_rel}"
        )
    return fold_feature_tree(t.primary, layout, scratch)


def _refuse_an_ops_gap(gate: Gate, ref: str, *, merged: bool) -> None:
    """R5: refuse, before any workspace exists, a run with an ops gap. It is decided on a
    scratch tree materialised from *ref*, removed afterwards: the PR head while the PR is
    open, the default branch's tip once it merged (review p1-r1, the gh#1266 family): a
    merged PR gains no commits, so only a fix landed on the default branch can clear it. A head
    whose Verification section, matrix or ops carriers cannot be read is not decided here:
    the stages that read them report it."""
    import shutil

    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.paths import AmbiguousArtifactError
    from fr.ops.gap import gap_message, ops_gap
    from fr.ops.load import OpsLoadError
    from fr.requirements import run_spec
    from fr.settings import SettingsError
    from fr.spec import TestPlanHeadingError
    from fr.triage.gitseam import GitError
    from fr.verification.exit import exit_for_spec

    t = gate.target
    spec_rel = run_spec(t.run)
    if spec_rel is None or t.planless:  # a planless run's declaration was reviewed with the fix
        return
    where = f"{gate.default} at {ref[:12]} (PR #{t.pr} merged)" if merged else f"PR #{t.pr}'s head"
    co = ops_placement.artifact_checkout(gate)
    scratch: Path | None = None
    try:
        matrix = None
        if co is not None:  # review p5-r2: the run's spec and plan are on the artifact branch
            pin = gate.state.artifact_pin()
            if pin is None:
                raise ops_placement.missing_pin(gate)
            where = f"the artifact branch at {pin[:12]} (the artifact pin)"
            scratch = co.materialise(pin, _head_paths(t, spec_rel))
            if not (scratch / spec_rel).is_file():
                raise StageFailed(
                    f"the run's spec {spec_rel} is not on {where}, so its ops gap cannot be "
                    "checked; nothing was brought up",
                    code=2,
                )
            folded = _pinned_matrix(t, co, scratch, pin)
            for notice in folded.notices:  # ind-2: a feature the fold skipped is said
                gate.say(f"the ops-gap check at the artifact pin: {notice}")
            if folded.dropped:  # R29h: rows nobody could read may make the run gated
                why = [n for n in folded.notices if n.startswith(folded.dropped)]
                raise StageFailed(
                    f"the ops-gap check could not read {where}: the fold left out "
                    f"{', '.join(folded.dropped)}, whose rows cannot be known "
                    f"({'; '.join(why) or 'unread'}); fix the artifact branch, then re-run "
                    "`fr ops gate`. Nothing was brought up",
                    code=2,
                )
            matrix = folded.matrix
        else:
            scratch = gate.host.materialise(ref, _head_paths(t, spec_rel))
        repo = t.repo.rsplit("/", 1)[-1]
        gates = exit_for_spec(scratch, spec_rel, repo=repo, matrix=matrix).gates
        gap = ops_gap(scratch, spec_rel, scratch / t.plan, gates)
    except TestPlanHeadingError as e:
        # A near-miss heading hides every ops-post step: refuse, never "not checked" (#1315).
        raise StageFailed(f"{where}: {e}", code=2) from e
    except AmbiguousArtifactError as e:
        # review p3-r5: an id or artifact two features hold is never guessed (the clean
        # layout's `AmbiguousIdError` is one), wherever the fold or the exit read meets it
        raise StageFailed(
            f"the ops-gap check could not read {where}: {e}; nothing was brought up", code=2
        ) from e
    except (ValueError, OSError, AcceptanceError, OpsLoadError, GitError, SettingsError) as e:
        if co is not None:  # l-errors-r5: the pin's own read never fails open
            raise StageFailed(
                f"the ops-gap check could not read {where} ({e}); nothing was brought up",
                code=2,
            ) from e
        gate.say(f"the ops-gap check could not read {where} ({e}); not checked")
        gap = []
    finally:
        if scratch is not None:
            shutil.rmtree(scratch, ignore_errors=True)
    if gap:
        fix = (
            "Fix the run's plan or spec on the artifact branch: the next run pins its new tip "
            "(a pin an earlier run recorded never moves)"
            if co is not None
            else f"The PR has merged, so land the fix on {gate.default} (a follow-up PR)"
            if merged
            else "Fix it on the PR branch"
        )
        raise StageFailed(
            f"{where} has an ops gap. {gap_message(gap, has_plan=True)} "
            f"{fix}, then re-run `fr ops gate`. Nothing was brought up",
            code=2,
        )


def _require_reviewed(gate: Gate, head: str) -> None:
    """A planless fix's pass releases only code its independent review read (gh#2174): a commit
    or a hand-resolved merge pushed after it is reviewed again first."""
    from fr.run.followup import reviewed_product

    t = gate.target
    try:
        covered = gate.host.review_covers(*reviewed_product(t.run), head)
    except ValueError as exc:
        raise StageFailed(str(exc), code=2) from exc
    if not covered:
        raise StageFailed(
            f"PR #{t.pr}'s head {head[:12]} holds a change that the review of run {t.run.run} "
            f"did not read. In the fix's workspace run `fr run reshape {t.run.run} "
            "--reopen-debug --yes`, then review and deliver it again; nothing was brought up",
            code=2,
        )


def stage_1(gate: Gate) -> None:
    """Bring up (or reuse) the ops workspace, cut from the PR head (from the default
    branch once the PR merged); pre-merge ops. Under quiet and stealth the artifact pin is
    recorded first, before anything reads evidence (R7)."""
    t = gate.target
    if (why := ops_placement.stealth_devcontainer_refusal(t, t.ops_branch)) is not None:
        raise StageFailed(why, code=2)  # R13a, review p5b-r2: before anything is fetched
    pinned_before = gate.state.artifact_pin()
    ops_placement.ensure_pin(gate, fresh=1 not in gate.state.stages())
    view = gate.view(fresh=True)
    head = valid_sha(str(view.get("head_oid") or ""), f"PR #{t.pr}'s head")
    merged = str(view.get("state") or "") == "MERGED"
    gate.require_default_base()
    gate.host.fetch(t.feature)
    gate.host.fetch(gate.default)
    default_ref = f"origin/{gate.default}"
    archived = gate.host.changed_paths(default_ref, head, [ARCHIVED_JOURNALS])
    if archived:  # p4-r2 addendum: a feature PR has no business in the archive
        raise StageFailed(
            f"PR #{t.pr} adds or changes archived journals ({', '.join(archived)}); "
            "nothing was brought up",
            code=2,
        )
    pinned = [f".devcontainer/{t.profile}", *PROFILES_FILES]
    changed = gate.host.changed_paths(default_ref, head, pinned)  # the PR's own diff
    if changed:  # p4-r1: never bring up a privileged profile the PR itself rewrote
        raise StageFailed(
            f"PR #{t.pr} changes the ops profile ({', '.join(changed)}); its devcontainer "
            "runs with the ops credentials, so a profile change must merge in its own PR "
            "first. Nothing was brought up",
            code=2,
        )
    # The workspace runs the profile it was cut with. An open PR is cut from its head
    # (p4-r5); a merged one cannot be rebased, so it is cut from the default branch,
    # which already holds it (gh#1266).
    if merged:
        tip = gate.host.rev_parse(default_ref)
        base = valid_sha(tip or "", f"{default_ref}'s tip")
    else:
        base = head
    reused = gate.host.workspace(t.ops_branch)
    cut = gate.state.cut()
    # The cut is trusted only while nothing else was asked for since (p2-r18): a head merged by
    # hand is still in the workspace when the PR is put back to the cut.
    if not merged and (cut != head or gate.state.asked()):
        gate.state.add_asked(head)  # before it is acted on or named in a refusal
        if reused is not None:
            if not reused.holds(head, _earlier(gate)):  # p4-r5: exactly the PR head
                what = (
                    f"not PR #{t.pr}'s head {head}"
                    if cut != head
                    else f"PR #{t.pr}'s head, and may hold commits of a head asked for since"
                )
                raise StageFailed(
                    f"the ops workspace {t.ops_branch} was cut from {cut or 'unknown'}, "
                    f"{what}; " + gate.redo_stage_1()
                )
            gate.state.set_cut(head)  # brought to it by hand, as `_hold_head` asked
            cut = head
    if reused is not None and merged and not cut:
        raise StageFailed(
            f"the ops workspace {t.ops_branch} was cut from unknown; " + gate.redo_stage_1()
        )
    run_from = valid_sha(cut or "", "the recorded cut") if reused is not None else base
    stale = gate.host.differing_paths(default_ref, run_from, pinned)
    if stale:  # never run a profile other than the default branch's own (gh#1266)
        fix = (
            gate.redo_stage_1()
            if merged
            else f"rebase PR #{t.pr} onto {gate.default} (or merge {gate.default} into it), "
            "then re-run `fr ops gate`"
        )
        raise StageFailed(
            f"the ops profile on {gate.default} changed since {run_from[:12]} "
            f"({', '.join(stale)}); an ops workspace from there would run an older profile "
            f"with the ops credentials. Nothing was brought up: {fix}",
            code=2,
        )
    try:
        if t.planless and not merged:
            _require_reviewed(gate, head)
        _refuse_an_ops_gap(gate, base, merged=merged)
    except StageFailed:
        if pinned_before is None and gate.state.artifact_pin() is not None:
            # p5b-r3: a pin THIS run took is dropped, so a fix on the artifact branch lands
            gate.state.drop_artifact_pin()
        raise
    if reused is None:
        code, _ = gate.host.fr(["isolation", "up", "--repo", str(t.primary), "--profile",
                                t.profile, "--branch", t.ops_branch, "--base", base,
                                *ops_placement.isolation_up_args(t.placement, t.feature_branch,
                                                   t.stealth_ref)])  # fmt: skip
        if code != 0 or gate.host.workspace(t.ops_branch) is None:
            raise StageFailed(f"`fr isolation up --branch {t.ops_branch}` exited {code}")
        if not merged:  # `up` reuses a branch an earlier cut left (p2-r5)
            _hold_head(gate, gate.tree(), base)
        gate.state.set_cut(base)
        origin = f"{gate.default} at {base[:12]} (PR #{t.pr} merged)" if merged else base[:12]
        gate.say(f"ops workspace {t.ops_branch} up on profile {t.profile}, from {origin}")
    apply_phase(gate, "pre-merge")
    # closed again: a later refresh decides afresh, so a proof made after its op was reopened
    # counts (spec 2026-12-batch-premerge-ops-coverage R21)
    gate.state.clear_reopened([lo.op.id for lo in _ops(gate, gate.tree(), "pre-merge")])
    gate.finish(gate.tree(), 1, f"head: {head}\npre-merge ops closed on {t.ops_branch}", head=head)


def _earlier(gate: Gate) -> list[str]:
    """The heads the PR is known to have had: the one the ops workspace was cut from and each
    one asked for since. Every commit of theirs is the PR's, never evidence. None when the cut is
    not recorded: what else the workspace may hold is then unknown."""
    cut = gate.state.cut() or gate.state.head()
    return list(dict.fromkeys([cut, *gate.state.asked()])) if cut else []


def _hold_head(gate: Gate, tree: OpsTree, head: str) -> None:
    """Make sure the ops workspace is PR head *head* and its own evidence commits, before it is
    recorded as cut from it: a proof made there is bound to the merge base with the feature's
    branch. A workspace left on an earlier head is brought to it: by a merge commit when the PR
    only added commits, by a replay of the ops branch's own commits when the PR was rewritten, so
    no code the PR dropped stays. What does not go through is undone and refused, naming the
    commands to run by hand. Nothing is pushed, and no evidence commit is lost."""
    from fr.triage.gitseam import HandMergeError

    earlier = _earlier(gate)
    if tree.holds(head, earlier):
        return
    t = gate.target
    at = f"git -C {shlex.quote(str(tree.path))}"
    if gone := [e for e in earlier if not tree.here([e])]:
        named = ", ".join(e[:12] for e in gone)
        raise _set_aside(gate, tree, head, f"the PR's earlier head {named} is no longer here")
    if not earlier:
        earlier = [tree.head()]  # no commit of its own, if the PR's head follows it
        if not tree.follows(head, earlier):
            raise _set_aside(gate, tree, head, "which head it was cut from is not recorded")
    adds = tree.follows(head, earlier)
    bound = "" if adds else tree.replay_bound(head, earlier)
    try:
        if adds:
            tree.merge_commit(head, f"chore(ops): bring {t.ops_branch} to PR #{t.pr}'s head")
        else:
            tree.rebase_onto(head, bound)
    except HandMergeError as exc:
        raise StageFailed(
            f"PR #{t.pr} was rewritten and the evidence commits of {t.ops_branch} cannot be "
            f"replayed onto its head {head[:12]}: {exc}\nThen `fr ops gate {t.rerun}`",
            code=2,
        ) from exc
    except Exception as exc:  # noqa: BLE001 — git's own words
        by_hand = (
            f"`{at} merge --no-edit {head}`, resolve and commit any conflict"
            if adds
            else f"`{at} rebase --reapply-cherry-picks --no-rebase-merges --onto={head} {bound}`, "
            "resolve any conflict and continue the rebase to its end"
        )
        raise StageFailed(
            f"the ops workspace {t.ops_branch} was left on an earlier head and does not hold PR "
            f"#{t.pr}'s head {head[:12]} ({exc}); its evidence commits are kept and nothing "
            f"was pushed. Bring it to the head by hand: commit or stash what is uncommitted "
            f"there, {by_hand}, then `fr ops gate {t.rerun}`",
            code=2,
        ) from exc
    if not tree.holds(head, earlier):
        raise _set_aside(gate, tree, head, "it still has commits of the PR that the head dropped")


def _set_aside(gate: Gate, tree: OpsTree, head: str, why: str) -> StageFailed:
    """The refusal of a workspace whose own commits cannot be told from the PR's: they are kept
    on a branch of their own, and the workspace starts again from *head*."""
    t = gate.target
    at = f"git -C {shlex.quote(str(tree.path))}"
    kept = f"{t.ops_branch}-kept-{tree.head()[:12]}"
    return StageFailed(
        f"the ops workspace {t.ops_branch} does not hold just PR #{t.pr}'s head {head[:12]} and "
        f"its own evidence ({why}). Keep its commits on a branch of their own, `{at} branch "
        f"{kept}`, start again from the head, `{at} reset --keep {head}`, then "
        f"`fr ops gate {t.rerun}`. What was proven is then recorded again",
        code=2,
    )


def _checks_green(gate: Gate) -> None:
    from fr.checkstate import bucket_verdict
    from fr.triage.batch_drive import checks_verdict

    t = gate.target
    every = gate.forge.pr_checks(t.repo, t.pr)
    counts = {"pass": 0, "fail": 0, "pending": 0}
    for c in every:  # a cancelled check is pending (spec 2026-11-24-ci-economy R3)
        counts[bucket_verdict(str(c.get("bucket") or ""))] += 1
    required = gate.forge.pr_required_checks(t.repo, t.pr)
    verdict, names = checks_verdict(required, counts, ci_none=False)
    if verdict == "pending":
        # Counted apart: a cancelled check no newer run replaced, with nothing still
        # running, is owed a re-run, not a wait (review #1647).
        read = required or every
        waiting = [c for c in read if bucket_verdict(str(c.get("bucket") or "")) == "pending"]
        if waiting and all(c.get("bucket") == "cancel" for c in waiting):
            cancelled = sorted({str(c.get("name")) for c in waiting})
            raise StageFailed(
                f"PR #{t.pr}'s checks were cancelled with no newer run: "
                f"{', '.join(cancelled)}; re-run the workflow"
            )
    if verdict != "green":
        raise StageFailed(f"PR #{t.pr}'s checks are {verdict}: {', '.join(names)}")


def queue_label_untrusted(gate: Gate, label: LabelDef) -> str | None:
    """Why *label*, already on the PR, does not count as fr's word (release-app-hardening-2
    R1, review p1-r2): its latest adder holds less than write, is a bot, or cannot be read.
    None when the adder holds write permission."""
    from fr.triage.approval import untrusted_label
    from fr.triage.label_trust import TrustReader

    t = gate.target
    return untrusted_label(TrustReader(gate.forge, t.repo), t.pr, label.name)


def add_queue_label(gate: Gate, label: LabelDef, *, readd: str | None = None) -> None:
    """Say a word to the wave merge queue (R26): create *label* on the repo when it is
    missing, then add it to the PR. The DevOps stage reads no triage state and calls no
    merge; the driver settles the label into a queue event on its next pass. *readd* is why
    the label already on the PR does not count (`queue_label_untrusted`): the stage removes
    it first and adds it as fr, so the newest `labeled` event is fr's own."""
    from fr.settings import SettingsError, ledger_block

    t = gate.target
    try:
        off = ledger_block(t.primary, "labels")  # R9: only `forge.labels` decides the ledger
    except SettingsError as exc:
        off = str(exc)
    if off is not None:
        raise StageFailed(
            f"the queue is told by the label {label.name} on PR #{t.pr}, and {off}: the "
            "operator adds it by hand if the queue is to act on this PR"
        )
    try:
        gate.forge.ensure_labels(t.repo, [label])
        if readd is not None:
            gate.say(f"PR #{t.pr}: {readd}; the stage removes it and adds it again")
            gate.forge.edit_pr_labels(t.repo, t.pr, add=frozenset(), remove=frozenset({label.name}))
            try:
                gate.forge.edit_pr_labels(
                    t.repo, t.pr, add=frozenset({label.name}), remove=frozenset()
                )
            except Exception as exc:  # noqa: BLE001 — l-errors-r2a: the removal stood
                raise StageFailed(
                    f"the stage removed the label {label.name} from PR #{t.pr} and the forge "
                    f"refused to add it again ({exc}): run the stage again, or the operator "
                    f"adds {label.name} to the PR"
                ) from exc
            return
        gate.forge.edit_pr_labels(t.repo, t.pr, add=frozenset({label.name}), remove=frozenset())
    except StageFailed:
        raise
    except UnsupportedForgeOperation as exc:
        raise StageFailed(
            f"{exc}: the operator adds the label {label.name} to PR #{t.pr} by hand in the forge"
        ) from exc
    except Exception as exc:  # noqa: BLE001 — the forge's refusal is the operator's to read
        raise StageFailed(f"the forge refused the label {label.name} on PR #{t.pr}: {exc}") from exc


def write_release_marker(
    gate: Gate, head: str, patch_id: str, binding: tuple[str, str] | None = None
) -> None:
    """Write (or update in place) the marker comment on the PR naming what stage 2 verified
    (R26): the head and patch-id the driver records the release at, and for a schema-2 run
    the run and reviewed obligations digest (*binding*) it verified them for. A bound marker
    replaces only its own run's, an unbound one only an unbound one (another run on the PR
    keeps its release)."""
    from fr.triage.approval import RELEASE_MARKER_PREFIX, release_marker
    from fr.verification.lifecycle import parse_release

    run, digest = binding if binding is not None else (None, None)

    def same(body: str) -> bool:
        found = parse_release(body)
        if run is None:  # unbound: any marker of its form no run is bound to, as before
            return found is None or found.run is None
        return found is not None and found.run == run

    _write_marker(gate, RELEASE_MARKER_PREFIX, release_marker(head, patch_id, run, digest), same)


def run_binding(gate: Gate, tree: OpsTree) -> tuple[str, str] | None:
    """`(run, digest)` a schema-2 run's `ops-pre` pass is bound to (spec
    2026-12-batch-workflow-solo §D): the reviewed obligations as the run reads them now,
    which must be the ones its delivery published on the PR. None for a schema-1 run.
    `StageFailed` (exit 2) when they cannot be read or differ: a changed declaration at an
    unchanged head is reviewed and delivered again before anything passes."""
    from fr.run.model import workflow_schema
    from fr.settings import SettingsError
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader
    from fr.verification.exit import run_exit
    from fr.verification.lifecycle import run_owed

    t = gate.target
    if workflow_schema(t.run) != 2:
        return None
    try:
        owed = run_owed(tree.path, t.run, run_exit(tree.path, t.run).gates)
        comments = gate.forge.list_issue_comments(t.repo, t.pr)
    except (ValueError, OSError, SettingsError) as exc:
        raise StageFailed(
            f"run {t.run.run}'s typed obligations cannot be read: {exc}", code=2
        ) from exc
    except Exception as exc:  # noqa: BLE001 — the forge's refusal is the operator's to read
        raise StageFailed(f"cannot read the comments of PR #{t.pr}: {exc}") from exc
    try:
        life = read_lifecycle_markers(
            comments,
            marker_writer(TrustReader(gate.forge, t.repo)),
            lambda name: owed if name == t.run.run else None,
        )
    except ValueError as exc:  # ObligationsUnknownError: unknown holds
        raise StageFailed(f"PR #{t.pr}: {exc}; nothing passed", code=2) from exc
    published = life.owed.get(t.run.run)
    if published is None and t.placement == "stealth":
        from fr.verification.lifecycle import stealth_unpublished

        raise StageFailed(stealth_unpublished(t.run.run, t.pr), code=2)
    if owed is None:
        raise StageFailed(f"run {t.run.run} reads no typed obligations; nothing passed", code=2)
    if published is None:
        raise StageFailed(
            f"PR #{t.pr} carries no obligations marker for run {t.run.run} from an account "
            "with write access: its delivery never published one, or the account that posted "
            "it is not trusted. A missing marker is no changed declaration, so it owes no second "
            "review: deliver the run as an account with write access (its deliver step "
            "publishes the marker); nothing passed",
            code=2,
        )
    if published != owed:
        same = published.digest == owed.digest
        raise StageFailed(
            f"run {t.run.run}'s reviewed obligations (digest {owed.digest}) are not the ones "
            f"published on PR #{t.pr} (digest {published.digest}"
            + (", naming other obligations)" if same else ")")
            + f": {_binding_fix(gate, tree)}; nothing passed",
            code=2,
        )
    return t.run.run, owed.digest


def _binding_fix(gate: Gate, tree: OpsTree) -> str:
    """What clears a pass refused for obligations that differ from the published ones (spec
    2026-12-batch-premerge-ops-coverage R22): for a debug run, the review of its changed
    declaration; when the ops workspace does not hold the PR's head, cutting it again; else
    publishing the run's ops on the PR. Whether it holds the head unread names both."""
    from fr.run.followup import is_debug

    t = gate.target
    if is_debug(t.run):
        return (
            "a debug run's changed declaration is reviewed again: run `fr run reshape "
            f"{t.run.run} --reopen-debug --yes` in the fix's workspace, then review and deliver "
            "it again"
        )
    publish = (
        f"publish the run's ops on the PR: `fr ops publish --run {t.run.run}` in the feature's "
        f"workspace, then `fr ops gate {t.rerun}` again"
    )
    live = str(gate.view().get("head_oid") or "")
    try:
        held = bool(live) and tree.is_ancestor(live)
    except Exception:  # noqa: BLE001 — unread: both fixes are named, never a guess
        return (
            f"if the ops workspace holds PR #{t.pr}'s head, {publish}; else {gate.redo_stage_1()}"
        )
    if not held:
        return (
            f"the ops workspace does not hold PR #{t.pr}'s head {live[:12]}: {gate.redo_stage_1()}"
        )
    return publish


def _write_marker(
    gate: Gate, prefix: str, body: str, same: Callable[[str], bool] | None = None
) -> None:
    """Post *body*, or edit in place the last comment that is its own form (it starts with
    *prefix*), from a trusted author (l-security-r3: never overwrite a stranger's comment)
    AND written by fr itself: its own `viewer_login`, or, when that cannot be read, an author
    holding write permission (release-app-hardening-2 lens l-security-r1: a marker a
    read-level member planted is never rewritten, since the readers would still ignore it).
    The ledger's `comments` setting decides, as it does for the label."""
    from fr.settings import SettingsError, ledger_block
    from fr.triage.claims import trusted_author
    from fr.triage.label_trust import Trusted, TrustReader, author_trusted

    t = gate.target
    try:
        off = ledger_block(t.primary, "comments")
    except SettingsError as exc:
        off = str(exc)
    if off is not None:
        raise StageFailed(
            f"the queue reads what the stage verified from a comment on PR #{t.pr}, and {off}: "
            f"post `{body}` on it by hand if the queue is to act"
        )
    try:
        own: str | None = str(gate.forge.viewer_login())
    except Exception:  # noqa: BLE001 — unreadable: fall back to the write-permission rule
        own = None
    reader = TrustReader(gate.forge, t.repo)

    def written_by_fr(c: dict[str, Any]) -> bool:
        author = str(c.get("author") or "")
        if own is not None:
            return author == own
        return isinstance(author_trusted(reader, author), Trusted)

    try:
        mine = [
            c for c in gate.forge.list_issue_comments(t.repo, t.pr)
            if str(c.get("body") or "").lstrip().startswith(prefix) and c.get("id")
            and trusted_author(c, frozenset()) and written_by_fr(c)
            and (same is None or same(str(c.get("body") or "")))
        ]  # fmt: skip
        if mine:
            try:
                gate.forge.edit_issue_comment(t.repo, int(mine[-1]["id"]), body)
                return
            except Exception:  # noqa: BLE001 — not ours to edit: post a new, later one
                pass
        gate.forge.comment_pr(t.repo, t.pr, body)
    except UnsupportedForgeOperation as exc:
        raise StageFailed(f"{exc}: post `{body}` on PR #{t.pr} by hand") from exc
    except Exception as exc:  # noqa: BLE001 — the forge's refusal is the operator's to read
        raise StageFailed(f"the forge refused the marker on PR #{t.pr}: {exc}") from exc


def _release_marker_now(
    gate: Gate, binding: tuple[str, str] | None = None
) -> tuple[str, str] | None:
    """The release marker on the PR now, counted only from a write-permission author
    (release-app-hardening-2 R2), read through `GateForge`; for a schema-2 run (*binding*)
    the latest one bound to that run and digest, else none."""
    from fr.triage.approval import marker_writer, read_lifecycle_markers, read_release_marker
    from fr.triage.label_trust import TrustReader

    t = gate.target
    try:
        comments = gate.forge.list_issue_comments(t.repo, t.pr)
        writer = marker_writer(TrustReader(gate.forge, t.repo))
        if binding is not None:
            mine = [r for r in read_lifecycle_markers(comments, writer).releases
                    if r.run == binding[0]]  # fmt: skip
            if not mine or mine[-1].digest != binding[1]:
                return None
            return mine[-1].head, mine[-1].patch
        return read_release_marker(
            comments, writer,
            lambda line: gate.say(f"PR #{t.pr} not released by its marker: {line}"),
        )  # fmt: skip
    except Exception:  # noqa: BLE001 — unreadable: not marked
        return None


NO_QUEUE = (
    "the wave merge queue does not serve {repo} (no `queue:` in .fr/triage.yaml on "
    "{default}): the operator merges PR #{pr} by hand; stage 2 is done once the forge reads it "
    "merged"
)


def stage_2(gate: Gate) -> None:
    """The pass of `ops-pre` (gates-and-queue R29c): no open pre-merge op, every row they name
    walked outside what the PR head and the pin carry (spec 2026-12-batch-premerge-ops-coverage
    R14), green required checks, an explicit confirmation, then the marker comment naming the
    verified head and patch-id and the label `gate:ops-pre-passed`, which the merge queue counts
    only from a write-access adder with that marker. It never merges and records nothing: the
    stage is done when the forge reads the PR MERGED, which the queue brings about (a repo with
    no queue merges by hand, and `run` stops here until then). First, a pre-merge op that moved
    since stage 1 sends the run back there (R21)."""
    from fr.ops.refresh import refresh_pre

    t = gate.target
    tree = gate.tree()
    refresh_pre(gate, tree)
    view = gate.view(fresh=True)
    state = str(view.get("state") or "")
    if state != "OPEN":
        raise StageFailed(f"PR #{t.pr} is {state or 'UNKNOWN'}, not open: nothing to release")
    gate.require_default_base()  # a base retargeted since stage 1
    head = gate.verified_head(tree)
    live = str(view.get("head_oid") or "")
    if live != head:
        raise StageFailed(
            f"PR #{t.pr}'s head moved from {head} (verified in stage 1) to {live or 'unknown'}; "
            f"nothing released: {gate.redo_stage_1()}",
            code=2,
        )
    pre = _ops(gate, tree, "pre-merge")
    gate.trust(tree)
    _warn_uncovered(gate, tree)
    rows = _status_rows(gate, "pre-merge")  # live, never the PR-controlled journal (p4-r2)
    left = [(lo, why) for lo in pre for why in _unclosed(gate, tree, [lo], rows)]
    walks = row_holds(gate, tree, pre)
    if left or walks:
        raise StageFailed(
            "pre-merge ops are still open: "
            + "; ".join([*(why for _, why in left), *walks])
            + "".join(
                f"\n  {lo.op.id}: {_closes(gate, tree, lo, rows.get(lo.op.id), {})}"
                for lo, _ in left
            )
        )
    _checks_green(gate)
    # a repo with no queue merges by hand, after the same pass: the post-merge unit reads
    # it whoever merged (review of R29f), so it is written either way
    queued = gate.host.queue_configured(gate.default)
    patch_id = gate.host.patch_id(head, gate.default)
    if patch_id is None:
        raise StageFailed(
            f"cannot read the patch-id of PR #{t.pr}'s head {head[:12]} in the base checkout; "
            "nothing released"
        )
    names = {str(n) for n in view.get("labels") or ()}
    has_label = OPS_PRE_PASSED.name in names
    binding = run_binding(gate, tree)  # §D: a schema-2 pass names its reviewed obligations
    # p1-r2: a label someone without write permission added is no pass, whatever marker
    untrusted = queue_label_untrusted(gate, OPS_PRE_PASSED) if has_label else None
    if has_label and untrusted is None and _release_marker_now(gate, binding) == (head, patch_id):
        gate.state.set_passed(head)
        if not queued:
            gate.say(NO_QUEUE.format(repo=t.repo, default=gate.default, pr=t.pr))
        return  # already passed: the queue has it, or has not read the label yet
    lines = [f"  {lo.op.id}: {rows[lo.op.id].get('label')}" for lo in pre] or [
        "  (no pre-merge op)"
    ]
    text = (
        f"PASS ops-pre for PR #{t.pr} of {t.repo} at head {head}: the merge queue may then "
        "land it\npre-merge state:\n" + "\n".join(lines)
    )
    if not gate.prompt.confirm(text):  # its own confirmation, --yes or not
        raise StageFailed(f"the ops-pre pass of PR #{t.pr} was not confirmed; nothing passed")
    write_release_marker(gate, head, patch_id, binding)  # first: the label implies a marker
    if not has_label or untrusted is not None:
        add_queue_label(gate, OPS_PRE_PASSED, readd=untrusted)
    gate.state.set_passed(head)
    if not queued:
        gate.say(NO_QUEUE.format(repo=t.repo, default=gate.default, pr=t.pr))
        return
    gate.say(
        f"PR #{t.pr} passed ops-pre ({OPS_PRE_PASSED.name} at {head[:12]}): the merge queue "
        f"lands it, then its post-merge ops run: {after_merge(t)}"
    )


def _row_items(gate: Gate, tree: OpsTree, head: str | None = None) -> list[GateItem]:
    """The rows the pre-merge ops name, as the ops-pre unit judges them: by the walks outside
    what the PR head and the artifact pin carry, whose records still count (R14; *head*: see
    `build_moved`)."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.holds import pre_merge_row_items
    from fr.ops.load import OpsLoadError
    from fr.settings import SettingsError

    open_pr = str(gate.view().get("state") or "") != "MERGED"
    try:  # the one rule `fr run dod` reads too (p2-r13)
        return pre_merge_row_items(
            tree.path, gate.target.run,
            exclude_walks=ops_placement.exclusions(gate, tree).pre_merge_walks,
            exclude_op_entries=_excluded(gate, tree, head),
            moved=(lambda h: bool(build_moved(gate, tree, h, head))) if open_pr else None,
        )  # fmt: skip
    except (AcceptanceError, OpsLoadError, SettingsError, OSError) as exc:
        raise StageFailed(f"the rows the pre-merge ops name cannot be read: {exc}", code=2) from exc


def recorded_open(gate: Gate, tree: OpsTree, head: str) -> list[str]:
    """One line per pre-merge op, and per row one names, that the evidence recorded in *tree*
    leaves open on the build of PR head *head*, counted as the ops-pre unit counts it
    (`_excluded`, `_row_items`); no probe runs. A journal or a commit that cannot be read
    refuses: it is unknown, never open."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.holds import _journal_problem, pre_merge_op_items, run_ops
    from fr.ops.load import OpsLoadError

    run = gate.target.run
    try:
        loaded = run_ops(tree.path, run, None)
        if loaded is not None and (why := _journal_problem(tree.path, loaded[2])) is not None:
            raise StageFailed(f"the op evidence cannot be read: {why}", code=2)
        ops = pre_merge_op_items(tree.path, run, exclude_op_entries=_excluded(gate, tree, head))
    except (AcceptanceError, OpsLoadError, OSError) as exc:
        raise StageFailed(f"the op evidence cannot be read: {exc}", code=2) from exc
    off = _off_build(gate, tree, head)
    lines = []
    for item in ops:
        if item.discharged:
            continue
        moved = off(item.what.split()[1])
        lines.append(f"{item.what}: {_build_moved_why(moved)}" if moved else item.line)
    return lines + [i.line for i in _row_items(gate, tree, head) if not i.discharged]


def row_holds(gate: Gate, tree: OpsTree, pre: Sequence[LoadedOp]) -> list[str]:
    """R14: one line per row the pre-merge ops name that has no passing walk (one per harness
    it names) outside what the PR head and the artifact pin carry, worked out from the ops and
    the walks, never from the row's status. None under `artifacts.acceptance: off`."""
    from fr.ops.holds import ALL_NA

    if not any(lo.op.rows for lo in pre):
        return []
    out: list[str] = []
    for item in _row_items(gate, tree):
        if item.discharged:
            continue
        rid = item.what.split()[1]
        namers = [lo for lo in pre if rid in lo.op.rows]
        if item.why == ALL_NA:
            names = ", ".join(lo.op.id for lo in namers)
            fix = (
                f"if nobody walks it before this merge, take `{rid}` out of the `rows:` of "
                f"{names} and leave it out with `rows_without_op: {{{rid}: <reason>}}` beside "
                "the ops"
            )
        else:
            fix = "record it: " + "; ".join(_walk_fix(gate, tree, lo) for lo in namers)
        out.append(
            f"row {rid} (named by {', '.join(lo.op.id for lo in namers)}): {item.why}; {fix}"
        )
    return out


def _op_source(gate: Gate, tree: OpsTree, lo: LoadedOp) -> list[str]:
    """What names the op source to an `fr ops` call about *lo*: the stage's own, and for a plan
    op that names rows also the run, which several runs of one plan cannot tell (p2-r10)."""
    src = gate.source_args(tree)
    if lo.op.rows and not gate.target.planless:
        return [*src, *gate.target.source_args()]
    return src


def _owed_on(gate: Gate, tree: OpsTree, lo: LoadedOp) -> list[str]:
    """The harnesses the rows *lo* names still owe, outside the walks the PR head and the
    artifact pin carry: each needs its own record (R11)."""
    from fr.acceptance.fold import effective
    from fr.acceptance.model import AcceptanceError
    from fr.acceptance.walks import owed_harnesses
    from fr.ops.holds import run_ops, stale_walks
    from fr.ops.load import OpsLoadError
    from fr.settings import SettingsError

    if not lo.op.rows:
        return []
    try:
        rows = {r.id: r for r in effective(tree.path).matrix.rows}
        loaded = run_ops(tree.path, gate.target.run, None)
        carried = ops_placement.exclusions(gate, tree).pre_merge_walks
    except (AcceptanceError, OpsLoadError, SettingsError, OSError) as exc:
        raise StageFailed(f"the acceptance rows cannot be read: {exc}", code=2) from exc
    pre = [x for x in (loaded[0] if loaded else ()) if x.op.phase == "pre-merge"]
    excluded = _excluded(gate, tree)
    out: list[str] = []
    for rid in lo.op.rows:
        row = rows.get(rid)
        if row is None or not row.harnesses or loaded is None:
            continue
        skip = set(carried.get(rid, ())) | stale_walks(
            row, pre, loaded[1], excluded, lambda h: bool(build_moved(gate, tree, h))
        )  # the walks the gate does not count (`fr.ops.holds.pre_merge_row_items`)
        walks = [w for w in row.walks if w not in skip]
        out += [h for h in owed_harnesses(row, walks) if h not in out]
    return out


def word_commands(gate: Gate, tree: OpsTree, lo: LoadedOp, verb: str, note: str) -> str:
    """The full `fr ops prove|attest` commands that record *lo* (R16): one per harness its
    rows still owe, each with `--harness` and `--model` (R11), else one."""
    base = ["ops", verb, lo.op.id, *_op_source(gate, tree, lo), "--note", note]
    owed = _owed_on(gate, tree, lo)
    argvs = [[*base, "--harness", h, "--model", "<model>"] for h in owed] or [base]
    return "; ".join(f"`fr {shlex.join(gate.exec_args(*argv))}`" for argv in argvs)


def _walk_fix(gate: Gate, tree: OpsTree, lo: LoadedOp) -> str:
    """What records a walk of a row *lo* names: its proof or attestation, or its check."""
    if lo.op.is_proof:
        return word_commands(gate, tree, lo, "prove", "<what proved it>")
    if lo.op.check is None:
        return word_commands(gate, tree, lo, "attest", "<what you did>")
    argv = gate.exec_args("ops", "apply", lo.op.id, *_op_source(gate, tree, lo), "--yes",
                          "--again")  # fmt: skip
    return f"its check, recorded again: `fr {shlex.join(argv)}`"


def _warn_uncovered(gate: Gate, tree: OpsTree) -> None:
    """R14: a delivered run whose pre-merge rows an op should name and none does is warned
    about and goes on: it delivered before fr asked for the op."""
    from fr.ops.coverage import CoverageError, run_coverage

    try:
        found = run_coverage(tree.path, gate.target.run)
    except CoverageError as exc:
        gate.say(f"warning: whether each pre-merge row has an op cannot be told: {exc}")
        return
    for r in found.unresolved if found is not None else ():
        gate.say(
            f"warning: row {r.id} ({r.strategy}): its strategy does not resolve ({r.error}), so "
            "whether a person walks it before the merge cannot be told; this pass does not walk "
            "it (correct its `verify:`, or the strategy manifest)"
        )
    if found is not None and found.missing:
        rows = ", ".join(f"{r.id} ({r.strategy})" for r in found.missing)
        gate.say(
            f"warning: run {gate.target.run.run} delivered with pre-merge rows no op names: "
            f"{rows}; this pass does not walk them (add an op that names each, or "
            "`rows_without_op:` with a reason)"
        )


def _has_pre_merge_op_at_pin(gate: Gate, tree: OpsTree) -> bool:
    """Whether the run's plan has a pre-merge op (R29f, review p3-r10): under quiet and
    stealth read at the artifact pin, never the live feature root, so a plan changed on the
    artifact branch after the pin changes nothing; under `repo` from the ops workspace, as
    stage 1 reads it. A pin that is missing, or a plan the pin cannot give, refuses."""
    import shutil

    from fr.ops.engine import OrderError
    from fr.ops.load import OpsLoadError, load_ops

    co = ops_placement.artifact_checkout(gate)
    if co is None:
        return bool(_ops(gate, tree, "pre-merge"))
    pin = gate.state.artifact_pin()
    if pin is None:
        raise ops_placement.missing_pin(gate)
    t = gate.target
    plan_rel = t.plan
    scratch = co.materialise(pin, [plan_rel])
    try:
        plan = scratch / plan_rel
        if not plan.is_dir():
            raise StageFailed(
                f"the run's plan {plan_rel} is not on the artifact branch at {pin[:12]} (the "
                "artifact pin), so whether it has a pre-merge op cannot be told; nothing rebased",
                code=2,
            )
        every = load_ops(plan, tree.path).ops
        return any(lo.op.phase == "pre-merge" for lo in every)
    except (OpsLoadError, OrderError) as exc:
        raise StageFailed(
            f"the plan's ops at the artifact pin cannot be read: {exc}", code=2
        ) from exc
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def merged_head(gate: Gate, tree: OpsTree) -> str:
    """The merged PR's head the post-merge unit trusts (gates-and-queue R29f): read from the
    forge, never taken from another host. Labels never waive a check, since anyone with
    triage can change them (review of R29f):

    - when THIS host recorded stage 1's verified head, the merged head is it, or follows it
      by a clean succession (no change of the diff), whatever the labels say;
    - when the plan, read from the ops workspace under `repo` and from the artifact pin under
      quiet and stealth (`_has_pre_merge_op_at_pin`, never the live feature root), has a
      pre-merge op, `gate:ops-pre` counts as held whether or not
      the label is there (a held label counts too, R29b): the PR needs the pre-merge unit's
      pass, its label from a write-access adder and its marker, whose head is the merged head
      or one it follows by a clean succession.

    Any other case refuses with code 2, nothing rebased."""
    from fr.labels import PRE_PASS_LABELS, LabelDef, pre_merge_held

    t = gate.target
    view = gate.view(fresh=True)
    if str(view.get("state") or "") != "MERGED":
        raise StageFailed(f"PR #{t.pr} is not merged; nothing rebased", code=2)
    merged = valid_sha(str(view.get("head_oid") or ""), f"the merged PR #{t.pr}'s head")
    if (own := gate.state.head()) is not None and own:
        own = valid_sha(own, "the recorded PR head")
        if own != merged and not gate.host.clean_succession(own, merged):
            raise StageFailed(
                f"the merged PR #{t.pr}'s head {merged} is not the head stage 1 verified on "
                f"this host ({own}), and does not follow it by a clean succession; nothing "
                "rebased",
                code=2,
            )
    names = [str(n) for n in view.get("labels") or ()]
    has_pre = _has_pre_merge_op_at_pin(gate, tree)
    # l-errors-r4 (R29b): the plan was read, so an old `gate:devops` holds ops-pre only when
    # it has a pre-merge op, as `fr release status` reads it
    held = has_pre or bool(
        pre_merge_held([n for n in names if n not in PRE_PASS_LABELS], old_pre=has_pre)
    )
    if not held:
        return merged
    label = next((n for n in PRE_PASS_LABELS if n in names), None)
    if label is None:
        raise StageFailed(
            f"PR #{t.pr} merged while gate:ops-pre was held and not passed (its plan has a "
            "pre-merge op, or the label holds it): its post-merge ops do not run; nothing "
            "rebased",
            code=2,
        )
    if (why := queue_label_untrusted(gate, LabelDef(label, "ededed", ""))) is not None:
        raise StageFailed(
            f"PR #{t.pr}'s ops-pre pass does not count: {why}; nothing rebased", code=2
        )
    marker = _release_marker_now(gate)
    if marker is None:
        raise StageFailed(
            f"PR #{t.pr} carries {label} but no marker of the pre-merge unit from a write-access "
            "author; nothing rebased",
            code=2,
        )
    verified = marker[0]
    if verified != merged and not gate.host.clean_succession(verified, merged):
        raise StageFailed(
            f"the merged PR #{t.pr}'s head {merged} is not the head the pre-merge unit verified "
            f"({verified}), and does not follow it by a clean succession; nothing rebased",
            code=2,
        )
    return merged


def _rebase_unless_pushed(gate: Gate, tree: OpsTree, upstream: str, merged: str) -> bool:
    """R9: the stage-3 rebase is the one rewrite of the ops branch, made before its first
    push. A recorded push the tree still holds, with the verified merged PR head *merged*
    (the window between stage 3's push and its mark; the default branch may have moved
    since, and a record been committed on top), needs none: False. No push: rebase, True.
    Any other recorded push is refused, never rewritten."""
    t = gate.target
    pushed = gate.state.pushed()
    if pushed is None:
        # git rebases no dirty tree: a record an earlier run or a hand left (gh#1978)
        placement_writes.keep_partial(gate, f"chore(ops): {t.slug} records before the rebase")
        try:
            tree.rebase_onto(f"origin/{gate.default}", upstream)
        except Exception as exc:  # noqa: BLE001 — git's own words
            raise StageFailed(f"cannot rebase {t.ops_branch} onto {gate.default}: {exc}") from exc
        return True
    try:
        kept = pushed == tree.head() or tree.is_ancestor(pushed)
        settled = kept and tree.is_ancestor(merged)
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(
            f"cannot read whether {t.ops_branch} holds the merged PR head {merged}: {exc}", code=2
        ) from exc
    if not settled:
        raise StageFailed(
            f"{t.ops_branch} was pushed at {pushed}, which it no longer holds beside the merged "
            f"PR head {merged}, and stage 3 never rewrites a pushed branch; nothing rebased. "
            f"Inspect the pushed branch, and if it holds nothing to keep, remove the workspace "
            f"(`fr isolation down --repo {t.primary} --branch {t.ops_branch}`) and re-run "
            f"`fr ops gate --run {t.run.run}`",
            code=2,
        )
    return False


def _reset_to_default(gate: Gate, tree: OpsTree) -> str:
    """Stage 3 under quiet and stealth (R14): the ops branch holds no evidence and is never
    pushed, so it is reset to the default branch, never rebased."""
    t = gate.target
    try:
        tree.reset_to(f"origin/{gate.default}")
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(f"cannot reset {t.ops_branch} to {gate.default}: {exc}") from exc
    return f"reset to {gate.default}"


def stage_3(gate: Gate) -> None:
    """verify-merge, rebase the ops workspace onto the default branch, every `ready:`."""
    t = gate.target
    code, _ = gate.host.fr(["isolation", "verify-merge", "--repo", str(t.primary), "--branch",
                            t.feature, "--default-branch", gate.default])  # fmt: skip
    if code != 0:
        raise StageFailed(f"`fr isolation verify-merge --branch {t.feature}` exited {code}")
    tree = gate.tree()
    head = merged_head(gate, tree)
    # Replay only the ops branch's own commits: they sit on the cut, which is the PR
    # head, or the default branch's tip when stage 1 ran after the merge (gh#1266).
    if ops_placement.artifact_checkout(gate) is not None:
        how = _reset_to_default(gate, tree)  # R14: no evidence on it, never pushed
    else:
        upstream = gate.pinned_head()
        rebased = _rebase_unless_pushed(gate, tree, upstream, head)
        how = f"rebased onto {gate.default}" if rebased else f"already on {gate.default}"
    gate.trust(tree)  # the tree moved: the grant must cover the merged revision
    code, out = gate.host.fr(
        gate.exec_args(
            "ops", "status", *gate.source_args(tree), "--phase", "post-merge", "--ready"
        )  # fmt: skip
    )
    if out.strip():
        gate.say(out.rstrip())
    if code == 2:  # p4-r10: a refusal (an untrusted set, a bad carrier), not "not ready"
        raise StageFailed(
            "`fr ops status --ready` refused (exit 2; its reason is printed above); "
            "no ready probe ran",
            code=2,
        )
    if code != 0:
        raise StageFailed("a post-merge op's `ready:` does not pass yet; re-run once it does")
    gate.finish(tree, 3, f"merge verified; {t.ops_branch} {how}; ready")


def _refresh(gate: Gate, n: int) -> None:
    """Stages 4–7 first bring the ops workspace up to date with the default branch
    (spec 2026-11-27-ops-gate-truth R1, `fr.ops.refresh`)."""
    from fr.ops.refresh import refresh

    refresh(gate, gate.tree(), n)


def stage_4(gate: Gate) -> None:
    """Post-merge ops. They hold no queue (gates-and-queue R29g): nothing is said to it."""
    _refresh(gate, 4)
    instance = gate.instance_of(OPS)
    apply_phase(gate, "post-merge", instance)
    gate.finish(gate.tree(), 4, f"post-merge ops of {instance} closed")
    # applied again: a later refresh decides afresh (R6); only this instance's ops, so
    # another instance's reopened op still distrusts its pass label (R7)
    gate.state.clear_reopened(_instance_op_ids(gate, instance))


def _ask_outcome(gate: Gate, text: str, allowed: Sequence[str]) -> tuple[str, str]:
    """Ask until the answer is `<keyword>[:|-] <argument>` for an allowed keyword (R10;
    the grammar is `fr.ops.answers`', shared with the tester walker): `retry` takes no
    argument and the others need one. A miss is echoed with the grammar and re-asked; the
    third in a row fails the stage with that same echo."""
    try:
        return ask_answer(gate.prompt.ask, text, allowed)
    except TooManyMisses as exc:
        raise StageFailed(str(exc)) from exc


def _record_outcome(
    gate: Gate,
    tree: OpsTree,
    step: Any,
    kind: str | None,
    how: str,
    text: str,
    *,
    walker: tuple[str, str] | None = None,
) -> None:
    """Record *step*'s outcome with `fr closeout outcome`. *walker* `(harness, model)`
    names who walked the rows a `ran` step names (ops-gate-truth R9: a passing probe is
    `fr-ops-probe` / `op:<id>`, since nobody walked it); otherwise the operator did."""
    flag = {"ran": ("--ran", "--evidence"), "owed": ("--owed", "--why")}.get(
        how, ("--na", "--reason")
    )
    argv = ["closeout", "outcome", "--run", gate.target.run.run, "--step", str(step.n),
            flag[0], flag[1], text]  # fmt: skip
    if walker is not None:
        argv += ["--harness", walker[0], "--model", walker[1]]
    if how == "ran":  # R12: a walk it writes counts owed harnesses over head-free walks
        argv += ["--pr-head", gate.pinned_head(), *ops_placement.outcome_pin_args(gate)]
    if kind is not None:  # an outcome the PR carries, or an owed one: record over it
        argv.append("--supersede")
    # The stage's outcome never discharges an owed entry, ran or n/a alike, so the
    # DevOps stage behaves as it did before `fr closeout outcome` learned to discharge
    # (closeout-across-release R7: the stage is unchanged; review p2-r1).
    argv.append("--no-discharge")
    code, out = tree.fr(argv)
    if code != 0:
        raise StageFailed(f"`fr closeout outcome --step {step.n}` exited {code}: {out}")


def _ask_step(gate: Gate, tree: OpsTree, step: Any, kind: str | None, instance: str = OPS) -> None:
    """A step with no pointer: walk it, then answer."""
    how, text = _ask_outcome(
        gate,
        f"Test Plan step {step.n} ({instance}): {step.text}\n"
        "Walk it, then answer `ran <evidence>`, `na <reason>` or `owed <why>`:",
        ("ran", "na", "owed"),
    )
    _record_outcome(gate, tree, step, kind, how, text)


def _step_row(gate: Gate, op_id: str) -> Mapping[str, Any]:
    code, out = gate.host.fr(gate.exec_args("ops", "status", op_id, *gate.source_args(), "--json"))
    if code not in STATUS_OK_CODES:
        raise StageFailed(f"`fr ops status {op_id}` in the ops workspace exited {code}: {out}")
    try:
        rows = json.loads(out or "[]")
    except json.JSONDecodeError as exc:
        raise StageFailed(f"`fr ops status {op_id}` printed no readable report: {out}") from exc
    for r in rows:
        if str(r.get("op")) == op_id:
            return r  # type: ignore[no-any-return]
    raise StageFailed(f"`fr ops status {op_id}` did not report the op the step points at")


def _probe_step(
    gate: Gate, tree: OpsTree, step: Any, kind: str | None, instance: str = OPS
) -> None:
    """A step that points at an op (R8): run its probe; a pass is recorded as `ran` with
    no question, anything else asks what to do about it."""
    op_id = step.op
    while True:
        row = _step_row(gate, op_id)
        state, how = str(row.get("state")), row.get("how")
        gate.say(
            f"  step {step.n}: {row.get('label') or state}  {op_id}  {row.get('reason') or ''}"
        )
        if row.get("output"):
            gate.say(str(row["output"]))
        if state == "DONE" and how == "checked":
            evidence = row.get("evidence") or "no output"
            _record_outcome(gate, tree, step, kind, "ran", f"{op_id}: check passed — {evidence}",
                            walker=("fr-ops-probe", f"op:{op_id}"))  # fmt: skip
            return
        head = f"Test Plan step {step.n} ({instance}): {step.text}\n"
        if state in ("OPEN", "UNVERIFIABLE", "CANNOT-VERIFY", "ESCALATE"):
            what, allowed = "`retry`, `na <reason>` or `owed <why>`", ("retry", "na", "owed")
        else:  # N/A, or a DONE that ran no check: no probe ran, so fr records no `ran`
            what, allowed = "`ran <evidence>`, `na <reason>` or `owed <why>`", ("ran", "na", "owed")
        answer, text = _ask_outcome(
            gate, f"{head}{op_id} is {row.get('label') or state}. Answer {what}:", allowed
        )
        if answer == "retry":
            continue
        _record_outcome(gate, tree, step, kind, answer, text)
        return


def _instance_op_ids(gate: Gate, instance: str) -> set[str]:
    """The reopened op ids *instance*'s stage 4 settles: the ops whose `env` is its
    environment; for the unscoped instance every reopened op no environment owns."""
    from fr.gates import GateInstance
    from fr.ops.load import OpsLoadError, load_ops

    reopened = set(gate.state.reopened()[0])
    env = GateInstance.parse(instance).env
    try:
        path = gate.tree().path
        ops = load_ops(ops_placement.plan_dir(gate.target, path), path).ops
    except OpsLoadError as exc:
        raise StageFailed(f"the plan's ops cannot be read: {exc}") from exc
    if env is None:
        return reopened - {lo.op.id for lo in ops if lo.op.env is not None}
    return {lo.op.id for lo in ops if lo.op.env == env}


def stage_5(gate: Gate) -> None:
    """Each Test Plan step whose effective gate is devops: a pointed step is probed (R8),
    any other asked (R10); recorded with `fr closeout outcome` (ran, n/a, or owed — which
    stage 6 then refuses)."""
    from fr.ops.holds import gated_steps

    _refresh(gate, 5)
    t = gate.target
    tree = gate.tree()
    at_head = ops_placement.exclusions(gate, tree).entries_spec
    instance = gate.instance_of(OPS)
    every = gated_steps(tree.path, t.run, instance)
    trusted = gated_steps(tree.path, t.run, instance, exclude=at_head)
    probed = False
    for (step, kind), (_, mine) in zip(every, trusted, strict=True):
        if mine is not None:
            continue
        if step.op is None:
            _ask_step(gate, tree, step, kind, instance)
            continue
        if not probed:
            gate.trust(tree)
            probed = True
        _probe_step(gate, tree, step, kind, instance)
    asked = _ask_rows(gate, tree, instance)
    body = f"{instance} Test Plan steps recorded"
    gate.finish(tree, 5, body + (f"; rows {', '.join(asked)} answered" if asked else ""))


def _feature(run: RunState) -> str | None:
    """The fragment slug of the run's spec: the feature its row amendments go to."""
    from fr.acceptance.fragment import fragment_slug_for_spec
    from fr.requirements import run_spec

    spec = run_spec(run)
    return fragment_slug_for_spec(spec) if spec else None


def head_walks(tree: OpsTree, head: str) -> dict[str, set[Walk]]:
    """Row id -> the walks the PR head carries, read from every acceptance fragment there,
    since a row citing the spec may live in another feature's fragment: PR-controlled, so
    none of them walks a row inside the stage (ops-gate-truth R12). An unreadable fragment
    is a refusal, never an empty exclusion. The head is a product commit, so its fragments
    are read where the product keeps them; under quiet and stealth the artifact branch's
    own are the pin's (`fr.ops.placement.exclusions`, spec 2026-12-01-gate-blockers-shared
    R7)."""
    from fr.acceptance.model import AcceptanceError
    from fr.acceptance.walks import fragment_walks

    texts: list[tuple[str, str]] = []
    # the fragments the HEAD's tree holds, never the workspace's listing (l-security-r4): a
    # fragment only the head carries still names walks the head wrote
    for path in tree.list_files(head, repo_rel("acceptance-fragment")):
        if not path.endswith(".yaml"):
            continue
        text = tree.show(head, path)
        if text:
            texts.append((path, text))
    try:
        return fragment_walks(texts)
    except AcceptanceError as exc:
        raise StageFailed(
            f"the acceptance fragments at the PR's head {head[:12]} cannot be read ({exc}); their "
            f"walks cannot be told apart from the ops branch's own. {REPAIR}",
            code=2,
        ) from exc


def _gate_exit(tree: OpsTree, run: RunState) -> Exit:
    from fr.acceptance.model import AcceptanceError
    from fr.settings import SettingsError
    from fr.verification.exit import run_exit
    from fr.verification.spec_section import SectionError

    try:
        return run_exit(tree.path, run)
    except (AcceptanceError, SectionError, SettingsError, OSError) as exc:
        raise StageFailed(f"the run's exit cannot be read: {exc}") from exc


def row_walk_argv(
    run: RunState,
    row: Row,
    strategy: str,
    evidence: str,
    *,
    walks: Sequence[Walk] | None = None,
    harness: str = "operator",
    model: str = "human",
    by: str = "the DevOps stage",
) -> list[str]:
    """`fr acceptance set-status --walk` recording a walk of *row* on *harness* in the
    DevOps stage, or in *by* (ops-gate-truth R13): `walked` when no other harness is still owed over
    *walks* (the head-free walks, R12), else its current status."""
    from fr.acceptance.walks import owed_harnesses

    status = row.status if set(owed_harnesses(row, walks)) - {harness} else "walked"
    return ["acceptance", "set-status", "--id", row.id, "--status", status, "--walk", evidence,
            "--harness", harness, "--model", model, "--strategy", strategy,
            "--notes", f"walked in {by} of run {run.run}",
            "--feature", _feature(run) or ""]  # fmt: skip


def recovery_argvs(
    run: RunState, row: Row, strategy: str, walks: Sequence[Walk]
) -> list[list[str]]:
    """R14: the walk commands that discharge *row*, one per harness it still owes over
    the head-free *walks*; the last one moves it to `walked`."""
    from fr.acceptance.walks import owed_harnesses

    owed = owed_harnesses(row, walks) if row.harnesses else ["operator"]
    out: list[list[str]] = []
    for i, h in enumerate(owed):
        later = owed[i + 1 :]
        argv = row_walk_argv(run, row, strategy, "<what it showed>", walks=walks, harness=h,
                             model="human" if h == "operator" else "<model>")  # fmt: skip
        if later:  # an earlier command keeps the status: the later harnesses still owe it
            argv[argv.index("--status") + 1] = row.status
        out.append(argv)
    return out


def _ask_rows(
    gate: Gate, tree: OpsTree, instance: str = OPS, by: str = "the DevOps stage"
) -> list[str]:
    """R13: each ops-post row that is not walked, judged head-free (R12), is asked about
    after the steps; a walk this stage's own `fr closeout outcome` wrote has already
    discharged it when it is walked. `ran <evidence>` walks it, `owed <why>` sets
    `walk-owed`. Returns the rows asked about."""
    from fr.acceptance.walks import head_free_walks, row_walked
    from fr.ops.holds import gated_rows

    t = gate.target
    rows = gated_rows(tree.path, _gate_exit(tree, t.run), instance)
    if not rows:
        return []
    head = ops_placement.exclusions(gate, tree).walks
    asked: list[str] = []
    for r, strategy in rows:
        skip = head.get(r.id, set())
        if row_walked(r, skip):
            continue
        how, text = _ask_outcome(
            gate,
            f"Acceptance row {r.id} ({instance}): {r.acceptance}\n"
            "No walk recorded here discharges it. Walk it, then answer "
            "`ran <evidence>` or `owed <why>`:",
            ("ran", "owed"),
        )
        if how == "ran":
            argv = row_walk_argv(t.run, r, strategy, text, walks=head_free_walks(r, skip), by=by)
        else:
            argv = ["acceptance", "set-status", "--id", r.id, "--status", "walk-owed",
                    "--notes", text, "--feature", _feature(t.run) or ""]  # fmt: skip
        code, out = tree.fr(argv)
        if code != 0:
            raise StageFailed(f"`fr acceptance set-status --id {r.id}` exited {code}: {out}")
        asked.append(r.id)
    return asked


def _spec_slug(run: RunState) -> str | None:
    from fr.archive import spec_slug_of
    from fr.requirements import run_spec

    spec = run_spec(run)
    return spec_slug_of(Path(spec)) if spec else None


def tester_steps(gate: Gate, tree: OpsTree, instance: str = "tester") -> list[TestPlanStep]:
    from fr.ops.holds import gated_steps

    return [s for s, kind in gated_steps(tree.path, gate.target.run, instance) if kind is None]


def _paired_tester(devops: str) -> str:
    """The tester instance of *devops*'s environment (`ops-post@prod` -> `tester@prod`)."""
    from fr.gates import GateInstance, env_of

    return str(GateInstance("tester", env_of(devops)))


def stage_6(gate: Gate) -> None:
    """`fr gate pass --gate <ops-post instance> --run <id>` from the ops workspace; the
    comment lists the steps the Tester gate still owns in that environment."""
    _refresh(gate, 6)
    t = gate.target
    tree = gate.tree()
    instance = gate.instance_of(OPS)
    if _pass_labelled(gate.refreshed()):
        _existing_pass(gate, tree)
        return
    if owed_now := _say_owed(gate, tree, instance):  # R14: never a pass on head-only evidence
        raise StageFailed(
            f"the {instance} gate of run {t.run.run} still owes, with the PR head's own walks "
            f"and outcomes excluded ({'; '.join(i.line for i in owed_now)}); `fr gate pass` "
            "was not run" + _recovery(gate, tree)
        )
    notes = (
        f"DevOps stage of run {t.run.run}: ops and ops-post steps recorded on {gate.evidence_where}"
    )
    owed = tester_steps(gate, tree, _paired_tester(instance))
    if owed:
        notes += "; the Tester gate owns: " + "; ".join(f"step {s.n}: {s.text}" for s in owed)
    code, out = tree.fr(["gate", "pass", "--repo", t.repo, "--pr", str(t.pr), "--gate",
                         instance, "--run", t.run.run, "--notes", notes, "--yes"])  # fmt: skip
    if out.strip():
        gate.say(out.rstrip())
    if code != 0:
        raise StageFailed(
            f"`fr gate pass --gate {instance} --run {t.run.run}` exited {code}"
            + _recovery(gate, tree)
        )
    gate.passed_here.add(instance)
    gate.finish(tree, 6, f"gate:{instance} passed")


def _owed_items(gate: Gate, tree: OpsTree, gate_name: StepGate | str) -> list[GateItem]:
    """What *gate_name* still owes in the ops workspace (`gate_items`), the PR head's own
    outcomes and walks excluded (R12)."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.holds import gate_items
    from fr.ops.load import OpsLoadError
    from fr.settings import SettingsError
    from fr.spec import TestPlanHeadingError
    from fr.verification.spec_section import SectionError

    t = gate.target
    at_head, excluded = _head_exclusions(gate, tree)
    try:
        items = gate_items(tree.path, t.run, gate_name, exclude_walks=excluded,
                           exclude_outcomes=at_head,
                           exclude_op_entries=_excluded(gate, tree))  # fmt: skip
    except OpsLoadError as exc:
        raise StageFailed(f"the plan's ops cannot be read: {exc}") from exc
    except TestPlanHeadingError as exc:
        raise StageFailed(str(exc)) from exc
    except (AcceptanceError, SectionError, SettingsError, OSError) as exc:  # p2-r4
        raise StageFailed(f"the run's exit cannot be read: {exc}") from exc
    return [i for i in items if not i.discharged]


def _head_exclusions(gate: Gate, tree: OpsTree) -> tuple[set[str], dict[str, set[Walk]]]:
    """The spec-journal entry ids and the walks the pinned PR head carries (and, under
    quiet and stealth, the artifact pin): none of them counts inside the stage (R12)."""
    ex = ops_placement.exclusions(gate, tree)
    return ex.entries_spec, ex.walks


def head_manual_ticks(
    tree: Any, head: str, run: RunState, plan_rel: str, *, where: str | None = None
) -> set[int]:
    """The `[manual]` phases whose tick the pinned PR head itself carries (R20): complete in
    a copy of the phase file the head holds, at ANY location `run_plan_dir` can resolve
    (the live plan and the archived one, security review), with the same step and
    completion state there as in the ops workspace. PR-controlled, so such a tick counts
    as not there inside the stage; one the ops branch makes (or re-records) after the head
    changes the state and counts. *where*: whose files those are, for a refusal (default: the PR
    head's)."""
    import yaml

    homes = (plan_rel, repo_rel("plan-archived", Path(plan_rel).name))
    out: set[int] = set()
    for local, here in local_phases(tree.path, run):
        for home in homes:
            rel = f"{home}/{local.name}"
            text = tree.show(head, rel)
            if not text:
                continue
            try:
                number = carried_tick(text, here.get("state"))
            except (yaml.YAMLError, ValueError) as exc:  # never an empty exclusion: a refusal
                whose = where or f"the PR's head {head[:12]}:"
                fix = "" if where else f". {REPAIR}"
                raise StageFailed(f"{whose} {rel} cannot be read ({exc}){fix}", code=2) from exc
            if number is not None:
                out.add(number)
    return out


def local_phases(root: Path, run: RunState) -> list[tuple[Path, dict[str, Any]]]:
    """The run's phase files in the ops workspace at *root*, live or archived by stage 8, and
    what each holds; one that cannot be read refuses."""
    import yaml

    from fr.verification.exit import run_plan_dir

    plan_dir = run_plan_dir(root, run)
    out: list[tuple[Path, dict[str, Any]]] = []
    for local in sorted(plan_dir.glob("[0-9][0-9].yaml")) if plan_dir is not None else ():
        try:
            here = yaml.safe_load(local.read_text()) or {}
            if not isinstance(here, dict):
                raise yaml.YAMLError("not a mapping")
        except (OSError, yaml.YAMLError) as exc:
            raise StageFailed(f"{local} cannot be read ({exc})", code=2) from exc
        out.append((local, here))
    return out


def carried_tick(text: str, state: Any) -> int | None:
    """The number of the `[manual]` phase that the phase file *text* ticks with the same *state*;
    None when it ticks none so. A `yaml.YAMLError` or a `ValueError` for a file that is no plan
    phase file (l-errors-r9): a malformed copy is never "not ticked"."""
    import yaml

    carried = yaml.safe_load(text) or {}
    phase = carried.get("phase") if isinstance(carried, dict) else None
    number = phase.get("number") if isinstance(phase, dict) else None
    if not isinstance(phase, dict) or not isinstance(number, int) or number is True:
        raise ValueError("it is not a plan phase file")
    theirs = carried.get("state")
    same = phase.get("tag") == "manual" and _ticked(theirs) and theirs == state
    return number if same else None


def _ticked(state: Any) -> bool:
    """`plan_locally_complete` over a raw phase file's `state` block."""
    if not isinstance(state, dict):
        return False
    if (state.get("completion") or {}).get("at"):
        return True
    steps = state.get("steps") or {}
    return bool(steps) and all(
        isinstance(v, dict) and v.get("state") in ("x", "-") for v in steps.values()
    )


def _say_done(gate: Gate) -> str | None:
    """R20: the stage is complete only while the run's Definition of Done, read on the ops
    workspace with the PR head's own evidence excluded, is discharged; otherwise every item
    still owed, from every group. Returns the refusal when the DoD cannot be read (the
    command then exits 2, l-errors-r4); owed items are no failure: post-merge items such as
    tester walks are owed by design after the stage completes."""
    from fr.run.dod import DodError, definition_of_done

    t = gate.target
    try:
        tree = gate.tree()
        ex = ops_placement.exclusions(gate, tree)
        dod = definition_of_done(
            tree.path,
            t.run,
            exclude_walks=ex.walks,
            exclude_outcomes=ex.entries_spec,
            exclude_entries={"spec": ex.entries_spec, "plan": ex.entries_plan},
            exclude_manual_ticks=ex.manual_ticks,
            exclude_op_entries=_excluded(gate, tree),
        )
    except Exception as exc:  # noqa: BLE001 — R10: an unexpected read error is exit 2
        if isinstance(exc, StageFailed):
            why = exc.why
        elif isinstance(exc, DodError):
            why = str(exc)
        else:
            why = f"{type(exc).__name__}: {exc}"
        why = " ".join(f"every stage ran; the Definition of Done cannot be read: {why}".split())
        gate.say(why)
        return why
    if dod.discharged:
        gate.say("the DevOps stage is complete")
        return None
    gate.say("every stage ran; still owed:")
    for line in dod.owed():
        gate.say(f"  {line}")
    return None


def _say_owed(gate: Gate, tree: OpsTree, gate_name: StepGate | str) -> list[GateItem]:
    """R14: before the pass, what the gate still owes by `gate_blockers`, judged
    head-free (R12); the owed items."""
    owed = _owed_items(gate, tree, gate_name)
    if owed:
        gate.say(f"stage 6: the {gate_name} gate still owes:")
        for item in owed:
            gate.say(f"  {item.line}")
    return owed


def _label_age(reopened: bool) -> str:
    return (
        "predates the refresh"
        if reopened
        else "is on the PR but this host has not recorded stage 6"
    )


def _existing_pass(gate: Gate, tree: OpsTree) -> None:
    """The PR already carries `gate:<ops-post instance>-passed` from before a refresh (review
    p1-r1): `fr gate pass` would only re-close trackers, so the blockers are read here, on
    the refreshed workspace. The label is never removed by fr."""
    reopened = bool(gate.state.reopened()[0] or 6 in gate.state.forgotten(gate.instance))
    # judged head-free, as stage 6's own pass is (R12, l-security-r1); `_owed_items` refuses
    # an unreadable plan, exit or Test Plan as stage 6 does (l-errors-r5)
    instance = gate.instance_of(OPS)
    blockers = [i.line for i in _owed_items(gate, tree, instance)]
    if blockers:
        raise StageFailed(
            f"PR #{gate.target.pr}'s gate:{instance}-passed {_label_age(reopened)}, and the "
            f"refreshed workspace is still held: {'; '.join(blockers)}" + _recovery(gate, tree)
        )
    after = " after the refresh" if reopened else ""
    gate.say(f"stage 6: the existing pass still holds{after}")
    gate.finish(tree, 6, f"gate:{instance}-passed still holds{after}")


def _recovery(gate: Gate, tree: OpsTree) -> str:
    """p4-r3: for each ops-post step that is not closed, the command that records it in the
    ops workspace; a rerun then retries the gate pass."""
    from fr.acceptance.walks import head_free_walks, row_walked
    from fr.ops.holds import gated_rows, gated_steps

    t = gate.target
    instance = gate.instance_of(OPS)
    at_head, head = _head_exclusions(gate, tree)  # head-free, as the refusal it explains
    open_steps = [
        s
        for s, kind in gated_steps(tree.path, t.run, instance, exclude=at_head)
        if kind != "discovery"
    ]
    rows = [(r, k, head_free_walks(r, head.get(r.id, set())))
            for r, k in gated_rows(tree.path, _gate_exit(tree, t.run), instance)
            if not row_walked(r, head.get(r.id, set()))]  # fmt: skip
    if not open_steps and not rows:
        return ""
    exec_ = f"  fr isolation exec --repo {t.primary} --branch {t.ops_branch} -- fr "
    # A step already recorded is recorded over only with --supersede: an owed outcome may
    # already be filed as an fr:owed issue, so it is never overwritten silently, and one that
    # does not count (its id is one a PR head carried) is still in the way (l-errors-r6).
    recorded = {s.n for s, kind in gated_steps(tree.path, t.run, instance) if kind is not None}
    lines = [
        f"{exec_}closeout outcome --run {t.run.run} --step {s.n} --ran --evidence "
        "'<what it showed>'" + (" --supersede" if s.n in recorded else "") + " --no-discharge"
        for s in open_steps
    ]
    # R14: each unwalked ops-post row, one command per harness it still owes (head-free)
    lines += [exec_ + shlex.join(a) for r, k, w in rows for a in recovery_argvs(t.run, r, k, w)]
    return (
        "; record each ops-post step that is not closed (or `--na --reason …`) and walk each "
        "ops-post row that is not walked, then re-run `fr ops gate`:\n" + "\n".join(lines)
    )


def _tester_owes(gate: Gate, tree: OpsTree, instance: str) -> list[str]:
    """What the tester *instance* still owns: its owed items' lines, and the run itself when
    the spec declares it as the run gate (a run gate passes explicitly)."""
    owed = [i.line for i in _owed_items(gate, tree, instance)]
    if _gate_exit(tree, gate.target.run).run_gate == instance:
        owed.append(f"the run itself: its spec declares `gate: {instance}`")
    return owed


def handoff_command(gate: Gate) -> str:
    """The command that walks the run's tester steps (spec 2026-11-29-tester-gate-walker R22)."""
    from fr.verification.labels import walker_command

    return walker_command("tester", gate.target.run.run)


def stage_7(gate: Gate) -> None:
    """The tester hand-off, per tester instance: gate:<instance> is kept while the Tester
    gate owns something there (a tester step with no outcome, an unwalked tester row, a
    declared run gate), and `fr tester gate` is named as the way to walk it (R22). One
    that owns nothing is passed with a generated note (gh#1275), as stage 6 passes devops,
    so the PR does not wait on a gate nobody owes."""
    from fr.labels import held_gates

    _refresh(gate, 7)
    t = gate.target
    tree = gate.tree()
    instance = gate.instance_of("tester")
    owed = _tester_owes(gate, tree, instance)
    if owed:
        gate.say(f"gate:{instance} stays on PR #{t.pr}; the Tester gate owns:")
        for line in owed:
            gate.say(f"  {line}")
        gate.say(f"  walk them with `{handoff_command(gate)}`")
        body = f"{instance} work handed off to `{handoff_command(gate)}`: " + "; ".join(owed)
    elif instance in held_gates(gate.labels(fresh=True)):
        notes = (
            f"DevOps stage of run {t.run.run}: no Test Plan step or unwalked row belongs to "
            f"the Tester gate's {instance}"
        )
        code, out = tree.fr(["gate", "pass", "--repo", t.repo, "--pr", str(t.pr), "--gate",
                             instance, "--run", t.run.run, "--notes", notes,
                             "--yes"])  # fmt: skip
        if out.strip():
            gate.say(out.rstrip())
        if code != 0:
            raise StageFailed(f"`fr gate pass --gate {instance}` exited {code}")
        gate.passed_here.add(instance)
        body = f"gate:{instance} passed: the Tester gate owns nothing"
    else:
        body = f"no {instance} step remains"
    gate.finish(tree, 7, body)


def held_after_last_devops(gate: Gate) -> list[str]:
    """The tester instances of the walk, after its last ops-post instance, that the PR still
    holds: while any is, the tester walker passes the run's last instance and archives
    (spec 2026-11-29-tester-gate-walker R8)."""
    walk = gate.walk or walk_instances(gate)
    from fr.gates import gate_of

    last = max((k for k, i in enumerate(walk) if gate_of(i) == OPS), default=-1)
    return [i for i in walk[last + 1 :] if gate.tester_held(i)]


def push_branch(gate: Gate, tree: OpsTree) -> None:
    """`gate.publish`, a refused push (a moved lease, a rejected ref) being the walker's
    refusal (exit 2) that names the branch."""
    try:
        gate.publish(tree)
    except StageFailed:  # the remote-write gate's refusal, already worded
        raise
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(
            f"the push of {gate.branch} was refused ({exc}); nothing more was done", code=2
        ) from exc


@dataclass(frozen=True)
class Housekeeping:
    """How a walker names itself on the housekeeping PR it opens from `gate.branch`."""

    scope: str  # the commit scope: `chore(<scope>): archive <slug>`
    title: str
    who: str  # "The DevOps stage"
    what: str  # the evidence the branch carries
    rerun: str  # the command that archives again once a hold clears


def archive_and_publish(
    gate: Gate, tree: OpsTree, hk: Housekeeping, *, open_when_held: bool
) -> list[str]:
    """The run's archive and its housekeeping PR, shared by both walkers (R8, R16):
    `fr archive --branch <feature>` with the close-out's filing flags (p4-r4), committed on
    `gate.branch`, then the push, then the PR from that branch unless one is open. The
    archive is skipped when the plan directory is already gone (the other walker ran it).
    `fr archive` exits 0 on a hold (R15), so the plan directory is checked: returns its
    `held:` lines, [] when it archived or found nothing to archive. On a hold the PR is
    opened only with *open_when_held*, and its body never claims the archive."""
    from fr.run.closeout import archive_issue_args

    t = gate.target
    if (co := ops_placement.artifact_checkout(gate)) is not None:
        return placement_writes.archive_record(gate, tree, co, hk.scope)  # R14: no PR
    held: list[str] = []
    if (tree.path / t.plan).is_dir():
        argv = ["archive", "--branch", t.feature, *archive_issue_args(tree.path, t.run)]
        code, out = tree.fr(argv)
        if out.strip():
            gate.say(out.rstrip())
        if code != 0:
            raise StageFailed(f"`fr {shlex.join(argv)}` exited {code}")
        tree.commit_paths(["docs"], f"chore({hk.scope}): archive {t.slug}")
        lines = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("held:")]
        # "nothing to archive": the branch carries no artifact to move, which is no hold (a
        # rerun would change nothing)
        nothing = not lines and "nothing to archive" in out
        if (tree.path / t.plan).is_dir() and not nothing:
            held = lines or ["held: the plan directory is still in place"]
            gate.say("archive held:")
            for line in held:
                gate.say(f"  {line}")
    push_branch(gate, tree)
    if held and not open_when_held:
        return held
    try:
        if gate.forge.open_pr_for_head(t.repo, gate.branch) is None:
            if held:
                body = (
                    f"{hk.who}'s evidence for PR #{t.pr} (run {t.run.run}): {hk.what}. The "
                    f"archive is held ({'; '.join(held)}); `{hk.rerun}` archives once it clears."
                )
            else:
                body = (
                    f"{hk.who}'s evidence and archive for PR #{t.pr} (run {t.run.run}): "
                    f"{hk.what} and `fr archive --branch {t.feature}`."
                )
            gate.approve_remote(RemoteWrite("pr", gate.branch))
            number = gate.forge.pr_create(t.repo, head=gate.branch, base=gate.default,
                                          title=hk.title, body=body)  # fmt: skip
            gate.say(f"housekeeping PR #{number} opened from {gate.branch}")
    except StageFailed:  # the remote-write gate's refusal, already worded
        raise
    except Exception as exc:  # noqa: BLE001 — the forge's own words
        raise StageFailed(f"cannot publish {gate.branch}: {exc}") from exc
    return held


def stage_8(gate: Gate) -> None:
    """`fr archive --branch <feature>` filing the run's out-of-scope findings as the
    close-out brief would (p4-r4), then the ops branch as the housekeeping PR. While a
    tester instance is still held after the last ops-post instance, only the push: the tester
    walker that passes the last one archives on this branch and opens the PR (R8). Under
    quiet and stealth, first the ops' product changes, if any, go out as the ops branch's
    code PR (spec 2026-12-03-metadata-off-product-branch R8a), so no close-out runs before
    it exists."""
    t = gate.target
    tree = gate.tree()
    carried = ""
    if ops_placement.artifact_checkout(gate) is not None:
        from fr.ops import product_pr
        from fr.ops.refresh import leave_removed_artifacts

        leave_removed_artifacts(gate, tree, t.ops_branch)  # it may land after stage 7
        if (code_pr := product_pr.carry(gate, tree)) is not None:
            carried = f"; code PR #{code_pr} from {t.ops_branch}"
    if waiting := held_after_last_devops(gate):
        gate.say(
            f"stage 8: {', '.join(waiting)} still held; {t.ops_branch} is pushed and "
            f"`{handoff_command(gate)}` archives once it passes the last one"
        )
        # left unrecorded (p3-r1): whoever passes the last instance (the tester walker, or
        # `fr gate pass` by hand), a rerun of this stage archives once nothing is held; an
        # archive the tester walker already ran is skipped by the plan-directory check
        waits = f"pushed{carried}; the archive waits for {', '.join(waiting)}"
        gate.finish(tree, 8, waits, done=False)
        return
    hk = Housekeeping(
        scope="ops",
        title=f"chore: DevOps stage of {t.slug} (run {t.run.run})",
        who="The DevOps stage",
        what="the op evidence and the gate-stage audit decisions",
        rerun=f"fr ops gate --run {t.run.run} --yes",
    )
    # R15: a held archive still opens the housekeeping PR, and stage 8 records the hold
    held = archive_and_publish(gate, tree, hk, open_when_held=True)
    if ops_placement.artifact_checkout(gate) is not None:  # R8, R9: the close-out on fr
        if held:  # nothing recorded: a rerun of this stage closes out once the hold clears
            gate.finish(tree, 8, f"close-out held ({'; '.join(held)}){carried}", done=False)
            raise StageFailed(  # R9: exits non-zero, each held step and its command named
                "the close-out is held, nothing recorded on the artifact branch; record what "
                f"it names, then run `fr ops gate --run {t.run.run} --yes` again:\n"
                + "\n".join(f"  {line}" for line in held)
            )
        gate.finish(tree, 8, f"the feature's close-out recorded on the artifact branch{carried}")
        return
    if held:
        archived = "archive held (" + "; ".join(held) + ")"
    else:
        archived = "nothing to archive" if (tree.path / t.plan).is_dir() else "archived"
    gate.finish(tree, 8, f"{archived}; housekeeping PR from {t.ops_branch}")


# ------------------------------------------------------------------- the table


@dataclass(frozen=True)
class Stage:
    number: int
    name: str
    what: str
    done: Callable[[Gate, set[int]], bool]
    act: Callable[[Gate], None]


def _recorded(n: int) -> Callable[[Gate, set[int]], bool]:
    return lambda gate, recorded: n in recorded


def _cut(gate: Gate, recorded: set[int]) -> bool:
    """Stage 1 is done while its record stands AND its workspace does: an operator who
    took the workspace down to re-cut it from a moved head (`redo_stage_1`) gets stage 1
    again, as long as nothing was merged yet. So does one whose workspace was asked to be brought
    to another head: only stage 1 can tell what it holds now (p2-r18). And so does one whose
    workspace was cut again from another head than the one stage 1 recorded: a stage 1 that
    stopped there (for a proof on the new build) is taken up on that cut by the next run, and
    stage 2 judges the head it finished on."""
    if 1 not in recorded:
        return False
    if _merged(gate, recorded):
        return True
    if gate.state.asked():
        return False
    cut, head = gate.state.cut(), gate.state.head()
    if cut is not None and head is not None and cut != head:
        return False
    return gate.host.workspace(gate.target.ops_branch) is not None


def _merged(gate: Gate, recorded: set[int]) -> bool:
    """Stage 2 is done only when the forge reads the PR MERGED (R26): the queue owns every
    merge of the repo, so stage 3 never runs on an unmerged PR. Nothing records stage 2."""
    return str(gate.view().get("state") or "") == "MERGED"


def _passed(gate: Gate, recorded: set[int]) -> bool:
    """Stage 6 is done by the host state alone (spec 2026-12-01-gate-blockers-shared R6):
    the PR's `gate:<instance>-passed` label is read by stage 6 itself, which re-checks the
    blockers before recording it."""
    return 6 in recorded


def _pass_labelled(gate: Gate) -> bool:
    return gate.instance_of(OPS) in passed_gates(gate.labels())  # an old label too (R29b)


PRE_UNIT: tuple[Stage, ...] = (
    Stage(1, "pre-merge ops", "bring up or reuse the ops workspace from the PR head; "
          "trust; pre-merge status and apply", _cut, stage_1),
    Stage(2, "pass ops-pre", "after a terminal confirmation naming the PR, its head and the "
          "pre-merge state (no open pre-merge op, required checks green), the stage writes the "
          "marker and adds gate:ops-pre-passed; the queue lands the PR (in a repo with no queue "
          "the operator merges it by hand) and the stage is done when the forge reads the PR "
          "merged", _merged,
          stage_2),
)  # fmt: skip
"""The pre-merge unit (gates-and-queue R29c, R29f): `fr ops gate --gate ops-pre`."""
POST_UNIT: tuple[Stage, ...] = (
    Stage(3, "verify-merge, rebase, ready", "fr isolation verify-merge; rebase the ops "
          "workspace onto the default branch; every `ready:`", _recorded(3), stage_3),
    Stage(4, "post-merge ops", "post-merge status and apply", _recorded(4), stage_4),
    Stage(5, "ops-post steps", "record each ops-post Test Plan step with fr closeout outcome",
          _recorded(5), stage_5),
    Stage(6, "gate pass", "fr gate pass --gate <ops-post instance> --run <id>", _passed,
          stage_6),
    Stage(7, "tester hand-off", "keep gate:<tester instance> for the steps the Tester gate "
          "owns, naming fr tester gate", _recorded(7), stage_7),
    Stage(8, "archive and housekeeping PR", "fr archive --branch <feature>; open the ops "
          "branch as the housekeeping PR (only the push while a tester instance is still "
          "held)", _recorded(8), stage_8),
)  # fmt: skip
"""The post-merge unit (R29f): `fr ops gate --gate ops-post[@<env>]` runs stage 3 and its
instance's stages 4 to 6, from the forge alone."""
STAGES: tuple[Stage, ...] = (*PRE_UNIT, *POST_UNIT)
STAGE_BY_NUMBER = {s.number: s for s in STAGES}


@dataclass(frozen=True)
class GateResult:
    ok: bool
    ran: tuple[int, ...] = ()
    failed: int | None = None
    why: str = ""
    code: int = 0  # the command's exit: 0, 1 (a stage stopped) or 2 (a refusal)
    waiting: bool = False  # stage 2 released the PR to the merge queue, which has not landed it
    handoff: str | None = None  # the command that walks the held tester instance next (R7)


def preview(gate: Gate) -> list[str]:
    """The stages and which are done, stages 4-7 per gate instance once the ops workspace
    is up to read them from (R7); changes nothing."""
    from fr.spec import TestPlanHeadingError

    t = gate.target
    lines = [f"DevOps stage of run {t.run.run}: PR #{t.pr} of {t.repo}, ops workspace "
             f"{t.ops_branch} on profile {t.profile}"]  # fmt: skip
    walk: tuple[str, ...] = (OPS, "tester")
    unreadable: str | None = None
    if gate.host.workspace(t.ops_branch) is not None:
        try:
            walk = walk_instances(gate)
        except (StageFailed, TestPlanHeadingError) as exc:  # the preview reads on, and says so
            why = exc.why if isinstance(exc, StageFailed) else str(exc)
            unreadable = f"gate instances unreadable: {why}; --yes refuses"
    if unreadable:
        lines.append(f"  {unreadable} (the stages below are the default walk)")
    nxt = True
    for s, inst in (*_once(), *_units(walk)):
        gate.instance = inst
        done = s.done(gate, gate.state.stages(inst))
        mark = "done" if done else ("next" if nxt else "    ")
        nxt = nxt and done
        of = f" ({inst})" if _scoped(inst) else ""
        lines.append(f"  [{mark}] {s.number}. {s.name}{of}: {s.what}")
    gate.instance = None
    if t.placement != "repo":  # R14: where a quiet or stealth run's writes go
        lines.append(
            f"  under placement {t.placement}: evidence is committed on the artifact branch, "
            f"never on {t.ops_branch}; stage 3 resets {t.ops_branch} to the default branch; "
            "stage 8 records the merge with `fr archive --branch` and opens no housekeeping PR"
        )
    lines.append("nothing done; re-run with --yes to act")
    return lines


def walk_instances(gate: Gate) -> tuple[str, ...]:
    """The post-merge gate instances the stage walks, in R3's order (spec
    2026-11-29-tester-gate-walker R7): each instance the run's exit names, the PR's gate
    labels name, or a Test Plan step is gated by; plus the unscoped devops and tester
    instances when no instance of their kind is named, so a run with no environment walks
    exactly as before (stages 4-6, then 7)."""
    from fr.acceptance.model import AcceptanceError
    from fr.gates import gate_of, instance_order, ordered_instances
    from fr.labels import held_gates, passed_gates
    from fr.ops.holds import gated_steps
    from fr.ops.testplan import TestPlanInstanceError

    tree = gate.tree()
    t = gate.target
    exit_ = _gate_exit(tree, t.run)
    labels = gate.labels()
    named = set(exit_.gates) | held_gates(labels) | passed_gates(labels)
    walk: list[str] = []
    try:
        for inst in map(str, instance_order(exit_.envs)):
            if inst in named or gated_steps(tree.path, t.run, inst):
                walk.append(inst)
    except (TestPlanInstanceError, AcceptanceError) as exc:
        raise StageFailed(str(exc), code=2) from exc
    for base in (OPS, "tester"):
        if not any(gate_of(i) == base for i in walk):
            walk.append(base)
    return ordered_instances(walk, exit_.envs)


def _units(walk: Sequence[str]) -> list[tuple[Stage, str | None]]:
    """Stages 4-6 per ops-post instance and stage 7 per tester instance, in *walk*'s order,
    then stage 8 once."""
    from fr.gates import gate_of

    by_number = {s.number: s for s in STAGES}
    out: list[tuple[Stage, str | None]] = []
    for inst in walk:
        numbers = (4, 5, 6) if gate_of(inst) == OPS else (7,)
        out += [(by_number[n], inst) for n in numbers]
    return [*out, (by_number[8], None)]


def _devops_follows(units: Sequence[tuple[Stage, str | None]], i: int) -> bool:
    return any(s.number in (4, 5, 6) for s, _ in units[i:])


def _handed_off(gate: Gate, ran: list[int]) -> GateResult:
    """R7: the stage stops, exit 0, naming the tester walker as its last line."""
    command = handoff_command(gate)
    gate.say(f"next: {command}")
    return GateResult(True, tuple(ran), handoff=command)


MAX_RESTARTS = 2  # a refresh merges the default branch, so a second one is a moving target


def _once() -> list[tuple[Stage, str | None]]:
    """Stages 1-3: once per run, for no instance."""
    return [(s, None) for s in STAGES if s.number <= 3]


def _act(gate: Gate, s: Stage) -> None:
    """Run stage *s*: a near-miss Test Plan heading (its steps cannot be read, so no stage may
    decide them, super-fr#1315), a spec or matrix that cannot be read and git's own failure
    (l-errors-r2) are refusals, never a traceback."""
    from fr.acceptance.model import AcceptanceError
    from fr.spec import TestPlanHeadingError
    from fr.triage.gitseam import GitError

    try:
        if (co := ops_placement.artifact_checkout(gate)) is not None:
            placement_writes.require_clean(co)  # R14: commit nothing the stage did not write
        try:
            s.act(gate)
        except BaseException:
            # what the stage wrote before it stopped stays committed
            placement_writes.keep_partial(
                gate, f"chore(ops): {gate.target.slug} DevOps stage {s.number} — before it stopped"
            )
            raise
    except (TestPlanHeadingError, AcceptanceError) as exc:
        raise StageFailed(str(exc), code=2) from exc
    except GitError as exc:
        raise StageFailed(f"git failed: {exc}", code=2) from exc


@dataclass
class _Progress:
    """What one `run` did so far, across restarts: the stages run and the restarts taken."""

    ran: list[int] = field(default_factory=list)
    restarts: int = 0


def _unit_unserved(gate: Gate, s: Stage, inst: str | None) -> str | None:
    """Why the profile may not run stage *s* of *inst* (R29f, review p3-r1), or None: stage 2
    is `ops-pre`'s, stages 4-6 their instance's, stages 3 and 8 every ops-post instance's.
    Stage 1 (the workspace) and stage 7 (the tester walk) belong to no ops gate."""
    from fr.gates import PRE_MERGE_GATE

    if gate.serves is None:
        return None
    if s.number == 2:
        return gate.serves(PRE_MERGE_GATE, False)
    if s.number in (4, 5, 6) and inst:
        return gate.serves(inst, False)
    if s.number in (3, 8):
        return gate.serves(OPS, True)
    return None


def _run_units(
    gate: Gate,
    units: Sequence[tuple[Stage, str | None]],
    progress: _Progress,
    *,
    order: bool = False,
) -> GateResult | None:
    """Each of *units* not yet done, in order. The result that stops the run (a failure,
    stage 2's wait for the merge, the hand-off to the tester walker), or None when every unit
    is done. A stage that forgot later stages raises `Restart` after saying so, while the
    restart budget lasts; past it, that stage fails."""
    for i, (s, inst) in enumerate(units, 1):
        gate.instance = inst
        try:
            if not s.done(gate, gate.state.stages(inst)):
                if (why := _unit_unserved(gate, s, inst)) is not None:
                    why = f"stage {s.number} ({s.name}) refused: {why}; nothing ran"
                    gate.say(why)
                    return GateResult(False, tuple(progress.ran), s.number, why, 2)
                if order and s.number == 4 and inst:  # R29d for the whole-stage run (p3-r1)
                    if (waits := _landing_order(gate, inst)) is not None:
                        gate.say(waits)
                        return GateResult(False, tuple(progress.ran), 4, waits, 2)
                of = f", {inst}" if _scoped(inst) else ""
                gate.say(f"stage {s.number} ({s.name}{of}) …")
                try:
                    _act(gate, s)
                except Restart as exc:
                    progress.restarts += 1
                    if progress.restarts > MAX_RESTARTS:
                        raise StageFailed(
                            f"{exc.why}, again: the default branch keeps moving; re-run later"
                        ) from exc
                    gate.say(f"stage {s.number} ({s.name}): {exc.why}")
                    raise
                progress.ran.append(s.number)
                # the queue merges it (R26): read the forge afresh, a quick queue may have
                # landed it
                if s.number == 2 and not s.done(gate.refreshed(), gate.recorded()):
                    gate.say(
                        "stage 2 waits for the PR to be merged (by the merge queue, or by the "
                        "operator where no queue serves the repo); re-run once it has"
                    )
                    return GateResult(False, tuple(progress.ran), waiting=True)
            # R7: a held tester instance before the next ops-post instance is the tester
            # walker's; the stage resumes at that ops-post instance once it passed
            if s.number == 7 and inst and _devops_follows(units, i) and gate.tester_held(inst):
                gate.instance = None
                return _handed_off(gate, progress.ran)
        except StageFailed as exc:
            why = f"stage {s.number} ({s.name}) failed: {exc.why}"
            gate.say(why)
            return GateResult(False, tuple(progress.ran), s.number, why, exc.code)
    return None


def run_pre_unit(gate: Gate) -> GateResult:
    """The pre-merge unit, `--gate ops-pre` (gates-and-queue R29c): stage 1, then, when the
    plan has a pre-merge op, stage 2's pass. It never waits for the merge: the queue lands the
    PR, and the post-merge unit runs after it. A plan with no pre-merge op passes nothing,
    unless the PR carries `gate:ops-pre` anyway: that hold is passed by stage 2 like any other,
    with nothing to run (review p3-r8). A pre-merge op that moved since stage 1 sends the unit
    back to stage 1 (spec 2026-12-batch-premerge-ops-coverage R21, `fr.ops.refresh.refresh_pre`,
    which stage 2 runs first)."""
    progress = _Progress()
    while True:
        try:
            return _pre_unit_once(gate, progress)
        except Restart as exc:
            progress.restarts += 1
            if progress.restarts > MAX_RESTARTS:
                why = f"stage 2 ({PRE_UNIT[1].name}) failed: {exc.why}, again; re-run later"
                gate.say(why)
                return GateResult(False, tuple(progress.ran), 2, why, 1)
            gate.say(f"stage 2 ({PRE_UNIT[1].name}): {exc.why}")


def _pre_unit_once(gate: Gate, progress: _Progress) -> GateResult:
    """One pass of `run_pre_unit`; `Restart` when stage 2's refresh sent it back to stage 1."""
    gate.instance = None
    try:
        if (stopped := _run_units(gate, [(PRE_UNIT[0], None)], progress)) is not None:
            return stopped
    except Restart:
        return GateResult(False, tuple(progress.ran), 1, "stage 1 restarted; re-run", 1)
    try:
        pre = _ops(gate, gate.tree(), "pre-merge")
    except StageFailed as exc:
        gate.say(exc.why)
        return GateResult(False, tuple(progress.ran), 2, exc.why, exc.code)
    if not pre:
        from fr.labels import PRE_PASS_LABELS, pre_merge_held

        try:
            names = gate.labels(fresh=True)  # unread is a refusal, never "no hold"
        except StageFailed as exc:
            gate.say(exc.why)
            return GateResult(False, tuple(progress.ran), 2, exc.why, 2)
        if not pre_merge_held([n for n in names if n not in PRE_PASS_LABELS]):
            gate.say("no pre-merge op: gate:ops-pre holds nothing, so nothing is passed")
            return GateResult(True, tuple(progress.ran))
        # review p3-r8: the label holds the PR though the plan has no pre-merge op; R29c's
        # pass (none open, the operator confirms, the marker, a write-access label) is given
        # with nothing to run, or the PR could never be admitted
        gate.say(
            "no pre-merge op, but gate:ops-pre is on the PR: the pass has nothing to run, and "
            "is given as any pass is"
        )
    s = PRE_UNIT[1]
    if s.done(gate, gate.recorded()):
        gate.say("the PR is merged; the pre-merge unit has nothing left to do")
        return GateResult(True, tuple(progress.ran))
    gate.say(f"stage {s.number} ({s.name}) …")
    try:
        _act(gate, s)
    except StageFailed as exc:
        why = f"stage {s.number} ({s.name}) failed: {exc.why}"
        gate.say(why)
        return GateResult(False, tuple(progress.ran), s.number, why, exc.code)
    progress.ran.append(s.number)
    t = gate.target
    gate.say(f"ops-pre passed; the merge queue lands PR #{t.pr}. After the merge: {after_merge(t)}")
    return GateResult(True, tuple(progress.ran))


def after_merge(t: GateTarget) -> str:
    """What runs a run's post-merge ops once its PR merged: the DevOps stage's ops-post unit,
    or for a planless run (no plan for stages 3-8 to read) its pinned ops in an ops
    workspace, then the gate pass that folds their evidence."""
    if not t.planless:
        return f"fr ops gate --run {t.run.run} --gate {OPS}"
    from fr.run.followup import after_merge_route

    return after_merge_route(t.run.run, t.pr)


def run_post_unit(gate: Gate, instance: str) -> GateResult:
    """The post-merge unit, `--gate ops-post[@<env>]` (R29f): stage 1 (the workspace, cut from
    the default branch once merged), stage 3 at the head the forge says merged, then
    *instance*'s stages 4 to 6. No tester walk and no close-out: those are their own units."""
    from fr.gates import gate_of

    progress = _Progress()
    while True:
        try:
            once = [(s, None) for s in STAGES if s.number in (1, 3)]
            if (stopped := _run_units(gate, once, progress)) is not None:
                return stopped
            try:
                walk = walk_instances(gate)
            except StageFailed as exc:
                why = f"the gate instances to walk cannot be read: {exc.why}"
                gate.say(why)
                return GateResult(False, tuple(progress.ran), 4, why, 2)
            if instance not in walk or gate_of(instance) != OPS:
                named = ", ".join(i for i in walk if gate_of(i) == OPS) or "none"
                why = f"{instance} is no ops-post instance of this run (its instances: {named})"
                gate.say(why)
                return GateResult(False, tuple(progress.ran), 4, why, 2)
            if (waits := _landing_order(gate, instance)) is not None:
                gate.say(waits)
                return GateResult(False, tuple(progress.ran), 4, waits, 2)
            units = [(STAGE_BY_NUMBER[n], instance) for n in (4, 5, 6)]
            if (stopped := _run_units(gate, units, progress)) is not None:
                return stopped
            break
        except Restart:
            continue
    gate.instance = None
    if not progress.ran:
        gate.say(f"{instance}: every stage is already done; nothing ran")
    return GateResult(True, tuple(progress.ran))


def _landing_order(gate: Gate, instance: str) -> str | None:
    """Why *instance* may not start yet (R29d), or None: an earlier landed PR still holds an
    instance that orders against it. `--before <n> --why` lets it go ahead of PR <n> alone,
    after recording the skip; it closes nothing of PR <n>. An order that cannot be read
    refuses."""
    if gate.order is None or 4 in gate.state.stages(instance):
        return None
    try:
        earlier = list(gate.order(instance))
    except Exception as exc:  # noqa: BLE001 — unreadable is never "nothing earlier"
        return f"the landing order of {instance} cannot be read ({exc}); nothing ran"
    try:  # review p3-r7: a skip recorded before is read back, never recorded twice
        done = set(
            gate.skipped(instance)
            if gate.skipped is not None
            else placement_writes.recorded_order_skips(gate, instance)
        )
    except StageFailed as exc:
        return exc.why
    earlier = [(n, i) for n, i in earlier if n not in done]
    if gate.skip is not None and gate.skip[0] in done:
        gate.say(f"{instance} going ahead of PR #{gate.skip[0]} is already recorded")
    elif gate.skip is not None:
        before, why = gate.skip
        if before not in [n for n, _ in earlier]:
            return (
                f"--before {before}: PR #{before} holds no open post-merge op that orders "
                f"against {instance}; nothing recorded"
            )
        try:
            if gate.record_skip is not None:
                gate.record_skip(instance, before, why)
            else:
                placement_writes.record_order_skip(gate, instance, before, why)
        except StageFailed as exc:
            return exc.why
        gate.say(f"recorded: {instance} goes ahead of PR #{before} ({why})")
        earlier = [(n, i) for n, i in earlier if n != before]
    if not earlier:
        return None
    named = "; ".join(f"PR #{n} ({', '.join(i)})" for n, i in earlier)
    first = earlier[0][0]
    return (
        f"{instance} waits for the post-merge ops of PRs that landed earlier: {named}. Run "
        f"theirs first, or `fr ops gate --run {gate.target.run.run} --gate {instance} "
        f'--before {first} --why "<reason>"` to go ahead of one, recorded'
    )


def run(gate: Gate, unit: str | None = None) -> GateResult:
    """Every stage not yet done, in order: stages 1-3, then the walk's instances (stages 4-6
    per ops-post instance, 7 per tester instance, then 8, R7). Stop at the first failure,
    naming it, or hand off when a held tester instance comes before the next devops
    instance. A restart (R6) re-enters from the top, the walk read again. *unit* runs one
    unit alone (gates-and-queue R29c, R29f): `ops-pre`, or an `ops-post[@<env>]` instance."""
    from fr.gates import PRE_MERGE_GATE
    from fr.spec import TestPlanHeadingError

    if unit == PRE_MERGE_GATE:
        return run_pre_unit(gate)
    if unit is not None:
        return run_post_unit(gate, unit)
    progress = _Progress()
    while True:
        try:
            if (stopped := _run_units(gate, _once(), progress)) is not None:
                return stopped
            try:  # stages 1-3 done: the ops workspace is up and rebased
                gate.walk = walk_instances(gate)
            except (StageFailed, TestPlanHeadingError) as exc:
                why = exc.why if isinstance(exc, StageFailed) else str(exc)
                why = f"the gate instances to walk cannot be read: {why}"
                gate.say(why)
                return GateResult(False, tuple(progress.ran), 4, why, 2)
            units = _units(gate.walk)
            if (stopped := _run_units(gate, units, progress, order=True)) is not None:
                return stopped
            break
        except Restart:
            continue  # the first stage the host state does not record (R6)
    gate.instance = None
    ran = progress.ran
    if not ran:
        gate.say("every stage is already done; nothing ran")
    if unreadable := _say_done(gate):
        return GateResult(False, tuple(ran), None, unreadable, 2)
    try:
        waiting = held_after_last_devops(gate)
    except Exception as exc:  # noqa: BLE001 — R10: never a traceback after the last stage
        what = exc.why if isinstance(exc, StageFailed) else f"{type(exc).__name__}: {exc}"
        why = " ".join(
            "every stage ran; whether a tester instance is still held after the last ops-post "
            f"instance cannot be read: {what}".split()
        )
        gate.say(why)
        return GateResult(False, tuple(ran), None, why, 2)
    return _handed_off(gate, ran) if waiting else GateResult(True, tuple(ran))


def pr_number(ref: str | None) -> int | None:
    """The PR number a run's emitted `pr` names (a URL or a bare number)."""
    m = re.search(r"(\d+)/?$", ref or "")
    return int(m.group(1)) if m else None
