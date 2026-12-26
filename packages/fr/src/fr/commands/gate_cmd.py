"""`fr gate` — the post-merge gate ledger's explicit route (spec 2026-10-14-exit-gates R14,
§D).

A post-merge gate (`tester`, `ops-post`) passes in one of two ways, and both do the same
thing: comment what passed it on the PR, then swap its `gate:<g>` label for
`gate:<g>-passed`. The driver does it when every row the gate gates reads `walked` on
the default branch and nothing recorded still holds it; `fr gate pass` is the route for a
gate with no row (a run-level `gate: devops`) or a pass the operator records by hand. Both
routes share one blocker check, `fr.ops.holds.gate_blockers`: the driver plans the pass only
when it finds nothing holding the instance, and otherwise reports `gate-held` (spec
2026-12-01-gate-blockers-shared R2). The merged PR's labels are the ledger, so a pass needs
no commit: this group touches no registered artifact and is in
`fr.artifacts.trigger.READ_ONLY_COMMANDS`. Dry-run without `--yes`.

`--gate devops` also folds the run's recorded op evidence (spec 2026-10-22-fr-ops R14):
the run is `--run <id>`, else the one whose `branch` is the PR's head ref. It refuses
while any plan op, or Test Plan step whose effective gate is devops, is not closed by
what this checkout recorded. It never runs a probe. Both gates also refuse while a row
they gate is not walked (`fr.acceptance.walks.row_walked`) or a step they gate has no
`ran`/`n/a` outcome (spec 2026-11-27-ops-gate-truth R11); with no run resolving, `--gate
tester` passes as before.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal, NoReturn

import typer

from fr.gates import GATES, POST_MERGE_GATES, GateInstance
from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.ghclient import UnsupportedForgeOperation, require_supported
from fr.hostclient import FORGE_ERRORS, client_for_target
from fr.labels import held_gates, passed_gates
from fr.run.cursors import (  # re-exported: gate_cmd's callers and tests name them here
    RunLookupError as RunLookupError,
)
from fr.run.cursors import (
    RunNotFoundError as RunNotFoundError,
)
from fr.run.cursors import (
    every_cursor,
)
from fr.run.cursors import (
    find_run as find_run,
)
from fr.verification.labels import (
    WALKS,
    CloseReport,
    GateOrderRefused,
    close_gate_trackers,
    gate_pass_comment,
    order_refusal,
    pass_gate,
    walker_command,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from fr.gatebackfill.close import TrackerRead
    from fr.run.model import RunState

gate_app = typer.Typer(
    help="Post-merge gates: record that a gate passed on its PR (the gate ledger).",
    no_args_is_help=True,
)

DEFAULT_HOST = "github.com"
_FORGE_FAILURES: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)


NO_RUN_EVIDENCE = "--no-run-evidence"


def _cursor_label(feature: str, run_id: str) -> str:
    """How a message names the cursor of run *run_id*: its file under `repo`; in a feature, the
    run and the feature, for the clean layout files a run by its folder, which a converted run's
    id does not name (review t8-3)."""
    return f"the cursor of run {run_id} in feature {feature}" if feature else f"{run_id}.yaml"


def _run_for(root: Path, run: str | None, head_ref: str) -> RunState | None:
    """The run whose ops-post evidence the pass folds: `--run` (live or archived), else the
    one run whose `branch` is the PR's head ref; `None` when none is. Several matches, or
    a cursor that cannot be read, are refusals: an unreadable cursor may be the run.

    A cursor is matched on its raw `branch` key before the live model reads it (super-fr
    #1869): archived cursors are frozen in older shapes the live model refuses, so only one
    naming the head ref is parsed, and only one naming it, or one whose `branch` cannot be
    read at all, is refused."""
    import yaml

    from fr.run.model import RunStateError, parse_run_state

    if run is not None:
        try:
            return find_run(root, run)
        except RunNotFoundError as exc:
            # outside `repo` the run may be another feature's: its cursor is on the placement's
            # ref, which `find_run` (this checkout's own cursors) never reads; the backfill's
            # printed `--run <id>` names exactly such a run
            for feature, run_id, text in every_cursor(root):
                if run_id != run:
                    continue
                try:
                    if text is None:
                        raise OSError("the file cannot be read")
                    return parse_run_state(text)
                except (RunStateError, OSError) as bad:
                    _refuse(f"cannot read run {run!r} ({_cursor_label(feature, run_id)}): {bad}")
            _refuse(str(exc))
        except RunLookupError as exc:
            _refuse(str(exc))

    def unreadable(path: str, exc: object) -> NoReturn:
        _refuse(
            f"cannot read run cursor {path}: {exc}; it may be this PR's "
            "run, so no run is assumed: fix it, or pass --run <id>"
        )

    found = []
    for feature, run_id, text in every_cursor(root):
        label = _cursor_label(feature, run_id)
        try:
            if text is None:
                raise OSError("the file cannot be read")
            doc = yaml.safe_load(text)
        except (OSError, yaml.YAMLError) as exc:
            unreadable(label, exc)
        branch = doc.get("branch") if isinstance(doc, dict) else None
        if not isinstance(branch, str):
            unreadable(label, "no readable `branch`")
        if not head_ref or branch != head_ref:
            continue
        try:
            state = parse_run_state(text)
        except RunStateError as exc:
            unreadable(label, exc)
        found.append(state)
    if len(found) > 1:
        _refuse(f"runs {', '.join(s.run for s in found)} all name branch {head_ref!r}: pass --run")
    return found[0] if found else None


def _devops_evidence(
    run: str | None, head_ref: str, gate: str, *, no_run_evidence: bool, walks: str = "ran"
) -> tuple[bool, RunState | None]:
    """R14: refuse (exit 2, listing them) while recorded evidence leaves anything open for
    the ops-post instance *gate*, and whenever no run resolves unless `--no-run-evidence` says
    the gate is row-only. Returns whether the escape was used, for the pass comment, and the
    run."""
    if no_run_evidence and run is not None:
        _refuse(f"--run and {NO_RUN_EVIDENCE} contradict each other: give one")
    root = _repo_root()
    if root is None:
        _refuse(
            "not inside a checkout, so no run's op evidence can be folded: run this from the "
            f"repo with --run <id> (or {NO_RUN_EVIDENCE} for a row-only ops-post gate)"
        )
    state = _run_for(root, run, head_ref)
    if state is None:
        if no_run_evidence:
            typer.echo(f"{NO_RUN_EVIDENCE}: no run's op evidence folded (a row-only ops-post gate)")
            return True, None
        _refuse(
            f"no run here names the PR's head ref {head_ref or '(none)'!r}: pass --run <id> "
            f"(or {NO_RUN_EVIDENCE} for a row-only ops-post gate on a repo with no run)"
        )
    if no_run_evidence:
        _refuse(
            f"run {state.run} names this branch: its evidence is folded, drop {NO_RUN_EVIDENCE}"
        )
    _refuse_on_blockers(root, state, gate, walks)
    return False, state


def _refuse_on_blockers(
    root: Path, state: RunState, gate: str, walks: str = "ran", landing: str | None = None
) -> None:
    """R11 (spec 2026-11-27-ops-gate-truth): refuse, listing them, while `gate_blockers`
    for *state*'s *gate* (an instance: only its own items, tester-gate-walker R6) is not
    empty. A pass whose walks are owed (*walks*, spec 2026-12-03 R7) is held only by what is
    not a walk: an op; its rows and Test Plan steps stay owed, tracked by its tracker.
    *landing*: the PR's merged head, which a planless run's tester outcomes must name."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.holds import gate_items
    from fr.ops.load import OpsLoadError
    from fr.ops.testplan import TestPlanInstanceError
    from fr.settings import SettingsError
    from fr.spec import TestPlanHeadingError
    from fr.verification.spec_section import SectionError

    try:
        items = gate_items(root, state, gate, landing=landing)
        blockers = [i.line for i in items if not i.discharged
                    and (walks != "owed" or i.what.startswith("op "))]  # fmt: skip
    except OpsLoadError as exc:
        _refuse(f"run {state.run}: the plan's ops cannot be read: {exc}")
    # never a traceback, never "nothing held" (#1315; #1880: the driver's read catches both)
    except (TestPlanHeadingError, TestPlanInstanceError) as exc:
        _refuse(f"run {state.run}: {exc}")
    except (SectionError, AcceptanceError, SettingsError, OSError) as exc:  # l-errors-r6
        _refuse(f"run {state.run}: its exit cannot be read: {exc}")
    devops = GateInstance.parse(gate).gate == OPS
    if blockers:
        from fr.run.followup import is_planless

        planless = is_planless(state)
        if devops and planless:
            where = f"with `fr ops apply <op> --run {state.run} --yes` in an ops workspace"
        elif devops:
            where = f"through the DevOps stage (`fr ops gate --run {state.run}`)"
        elif planless:  # its steps are recorded by the walk alone, bound to the landing
            where = f"with `fr tester gate --run {state.run} --yes`, which records its steps"
        else:
            where = "(`fr closeout outcome`, `fr acceptance set-status --walk`)"
        lines = "\n".join(f"  {b}" for b in blockers)
        _refuse(
            f"run {state.run}'s {gate} gate is still held by its recorded evidence "
            f"(nothing was probed):\n{lines}\nclose them {where}, then pass again"
            + (" on the host, from that workspace's worktree" if devops and planless else "")
        )
    owns = (
        "every op, ops-post step and ops-post row"
        if devops
        else ("every tester step and tester row")
    )
    typer.echo(f"run {state.run}: {owns} is recorded closed")


def _tester_evidence(
    run: str | None, head_ref: str, gate: str, walks: str = "ran", landing: str | None = None
) -> RunState | None:
    """R11: the tester pass refuses on the run's `gate_blockers` for the instance *gate*;
    with no checkout or no run resolving, it behaves as it did before (a row-only pass by
    hand). Returns the run, when one resolves."""
    root = _repo_root()
    if root is None:
        if run is not None:
            _refuse(f"--run {run}: not inside a checkout, so its evidence cannot be read")
        return None
    state = _run_for(root, run, head_ref)
    if state is not None:
        _refuse_on_blockers(root, state, gate, walks, landing)
    return state


def _require_tester_receipts(repo: str, gate: str, state: RunState | None, landing: str) -> None:
    """A planless run's post-merge tester outcome discharges its step only with this host's
    private receipt of the human who confirmed it (`fr.tester.post.require_receipts`): a
    journal entry alone passes nothing. Refuses (exit 2) naming the steps and the walk."""
    from fr.run.followup import is_planless
    from fr.tester.post import PostWalkError, require_receipts

    root = _repo_root()
    if state is None or root is None or GateInstance.parse(gate).gate != "tester":
        return
    if not is_planless(state):
        return
    if not landing:
        _refuse("the PR's merged head was not read, so no tester outcome can be bound to it")
    try:
        require_receipts(root, state, gate, landing, repo)
    except PostWalkError as exc:
        _refuse(str(exc))


def _run_envs(state: RunState | None, scoped: list[str]) -> tuple[str, ...] | None:
    """The environment order of *state*'s spec at the default ref (spec
    2026-11-29-tester-gate-walker R6a); None when no run resolves and no label is scoped.
    With a scoped label (*scoped*) a missing run, or a spec or `## Verification` that cannot
    be read, refuses (exit 2) naming the label: its order cannot be checked."""
    from fr.acceptance.model import archive_twin
    from fr.requirements import run_spec
    from fr.run.followup import is_debug
    from fr.settings import SettingsError
    from fr.settings.load import read_at_default
    from fr.verification.spec_section import SectionError, parse_section

    label = f"gate:{scoped[0]}" if scoped else ""
    root = _repo_root()
    if state is None or root is None:
        if scoped:
            _refuse(
                f"the PR carries {label}, scoped to an environment, and no run resolves for it: "
                "run this from a checkout of the repo (with --run <id> if its branch is not "
                "the PR's head ref), so the gate order can be read from its spec"
            )
        return None
    spec = run_spec(state)
    if spec is None and is_debug(state):  # a planless fix: its reviewed declaration's
        from fr.verification.exit import run_exit

        try:
            return run_exit(root, state).envs
        except (SettingsError, SectionError, ValueError, OSError) as exc:
            if scoped:
                _refuse(f"the PR carries {label}, and run {state.run}'s declaration cannot be "
                        f"read: {exc}")  # fmt: skip
            return ()
    rels = [r for r in ((spec, archive_twin(spec)) if spec else ()) if r]
    try:
        text = next((t for rel in rels if (t := read_at_default(root, rel))), None)
        section = parse_section(text) if text is not None else None
    except (SettingsError, SectionError) as exc:
        if scoped:
            _refuse(f"the PR carries {label}, and run {state.run}'s spec cannot be read: {exc}")
        return ()
    if text is None and scoped:
        _refuse(
            f"the PR carries {label}, and run {state.run}'s spec is not on the default "
            "branch, so the gate order cannot be read"
        )
    return section.envs if section is not None else ()


def _refuse(message: str) -> NoReturn:
    typer.echo(f"fr gate pass: {message}", err=True)
    raise typer.Exit(code=2)


def _repo_root() -> Path | None:
    """The checkout's root, or `None` outside one (a refusal for a devops pass)."""
    from fr.git import repo_root

    try:
        return repo_root(Path.cwd())
    except Exception:  # noqa: BLE001 — any git failure means "no checkout here"
        return None


def _require_counted_pass(
    client: Any, repo: str, pr: int, gate: str, held: str, labels: Iterable[str]
) -> None:
    """Refuse (exit 2) a retry unless the pass of *gate* on PR *pr* counts by the rule every
    reader of the gates shares (`fr.triage.ops_pre_pass.vouched_passes`, spec
    2026-12-batch-only-operator-approves R7): who passed it does not matter. A pass that does
    not count is refused with the steps that redo it; one whose count cannot be read too."""
    from fr.gates import read_old_gate
    from fr.labels import post_merge_passes
    from fr.triage.ops_pre_pass import OpsPreUnreadError, vouched_passes

    try:
        counted = vouched_passes(client, repo, pr, sorted(labels))
    except OpsPreUnreadError as exc:
        _refuse(f"{exc}: whether {gate} passed is unknown, so nothing was done")
        return
    mine = [n for n in post_merge_passes(labels) if read_old_gate(n[5:-7]) == gate]
    if any(n in counted for n in mine):
        return
    shown = ", ".join(mine) or f"gate:{gate}-passed"
    _refuse(
        f"{shown} on #{pr} does not count, so {gate} still holds: a pass label counts only when "
        f"a login with write access added it and a `fr:gate-pass {gate}` comment by such a "
        f"login is on the PR. To pass it: remove {shown} from the PR, put {held} back, and "
        f"pass the gate again (`{walker_command(gate)}`, or `fr gate pass --pr {pr} --gate "
        f'{gate} --notes "<what passed it>" --yes`)'
    )


def _forge_policy(repo: str, client: Any) -> tuple[bool, str | None]:
    """`(comment, trackers_off)` for a pass on *repo* (R9). The policy is this checkout's
    when its origin IS *repo*; otherwise *repo*'s `.fr/settings.yaml` read at its default
    branch through *client* (absent: the defaults; a failed read refuses). A pass is the
    PR gate ledger, so `ledger_block` decides it: refused (exit 2) when fr may not write
    labels, no gate-pass comment under `forge.comments: off`, and `tracking: none` stops
    neither. *trackers_off* names the setting under which no tracker is closed (a tracker
    write: `tracking: none` counts, and a close carries a comment)."""
    from fr import _hosts
    from fr.services import ServicesError
    from fr.settings import SettingsError
    from fr.settings.remote import local_policy, remote_policy

    root = _repo_root()
    origin = _hosts.origin_slug(root) if root is not None else None
    try:
        if root is not None and origin is not None and origin.lower() == repo.lower():
            policy = local_policy(root, lenient=False)
        else:
            policy = remote_policy(client, repo)
    except ServicesError as exc:
        _refuse(f"the services declaration cannot be read, nothing was written: {exc}")
    except SettingsError as exc:
        _refuse(str(exc))
    off = policy.ledger_block("labels")
    if off is not None:
        _refuse(f"nothing to pass: a pass swaps the PR's gate label, and {off}")
    comment = policy.ledger_block("comments") is None
    trackers_off = policy.block("issues")
    if trackers_off is None and (why := policy.block("comments")) is not None:
        trackers_off = f"{why} (a tracker closes with a comment)"
    return comment, trackers_off


def _echo_close(report: CloseReport) -> None:
    """Print what a pass closed (or would), the discharge commands, and any tracker error."""
    for line in report.lines():
        typer.echo(line, err=line.startswith("tracker error"))


def _evidence_root(repo: str) -> Path | None:
    """This checkout, when it is a checkout of *repo*: another repo's matrix and journals say
    nothing about this PR's keys, so a checkout of it counts as none (R10, R12)."""
    from fr.archive_followups import owed_identity

    root = _repo_root()
    if root is None:
        return None
    # the configured origin, as every owed forge write reads it: `origin_slug` follows a local
    # `insteadOf` mirror, and that must not turn a checkout of this repo into none
    origin, _ = owed_identity(root, allow_nested=True)
    return root if origin is not None and origin.lower() == repo.lower() else None


def _pr_authors(client: Any, repo: str, root: Path | None) -> frozenset[str]:
    """*repo*'s `pr_authors`, read once per command (`trusted_accounts`): their trackers and
    comments are fr's own beside the viewer's (2026-12-batch-forge-writes R7). Configuration
    that cannot be read is said in one line, and then only the viewer counts."""
    from fr.triage.config_trust import trusted_accounts

    authors, unread = trusted_accounts(client, repo, root, None)
    if unread is not None:
        typer.echo(f"warning: {unread}", err=True)
    return authors


def _check_keep(
    client: Any, repo: str, pr: int, gate: str, keep: list[str], authors: frozenset[str]
) -> TrackerRead | None:
    """R11: refuse a `--keep` key no tracker of this PR and gate holds, before any write. A tracker
    already in the tracked-only form holds its key, so a retry passes this. Returns what it read,
    for the pass to reuse."""
    from fr.gatebackfill.close import held_keys, read_trackers

    if not keep:
        return None
    try:
        read = read_trackers(client, repo, authors)
        held = held_keys(read, pr, gate)
    except _FORGE_FAILURES as exc:
        _refuse(f"cannot read the trackers of PR #{pr} to check --keep: {exc}")
        return None
    missing = [k for k in keep if k not in held]
    if missing:
        _refuse(
            f"--keep {', '.join(missing)}: no tracker of PR #{pr} and gate {gate} holds it, so "
            "nothing was written"
        )
    return read


@dataclass(frozen=True)
class ModeUnknown:
    """`queue.release` could not be told, and *why* (lens l-errors-r6): never a guessed mode."""

    why: str


ReleaseMode = Literal["none", "train"] | ModeUnknown


def queue_release_mode(root: Path) -> ReleaseMode:
    """`queue.release` of the repo at *root* (spec 2026-12-09-gates-and-queue R35a), read from
    its configuration space's default ref, never a local edit or an unpushed branch."""
    import yaml

    from fr.config.space import config_space
    from fr.git import remote_name
    from fr.settings.load import default_commit, show_at_commit
    from fr.triage.model import parse_triage_config, queue_release_refusal

    try:
        space = config_space(root)
        if space.ref is None:
            # Settings also allow CI's HEAD and another default remote. Neither is
            # evidence about this PR's origin. Read the exact commit we checked.
            # A remote named origin/backup shares origin's ref prefix.
            source = default_commit(root) if remote_name(root) == "origin" else None
            if source is None or not source[0].startswith("refs/remotes/origin/"):
                return ModeUnknown("no fetched origin default ref for .fr/triage.yaml")
            text = show_at_commit(root, source[1], space.tree_path("triage"))
        else:
            text = space.at_default("triage")
        if text is None:
            return "none"  # the ref exists but has no triage config
        config, _ = parse_triage_config(yaml.safe_load(text))
    except Exception as exc:  # noqa: BLE001 - advice must not undo a successful pass
        # Parser excerpts can contain a truncated credential that redaction cannot recognise.
        return ModeUnknown(f"its .fr/triage.yaml could not be read: {type(exc).__name__}")
    queue = config.queue
    if queue is None or queue.release is None:
        return "none"
    if why := queue_release_refusal(queue.release):
        return ModeUnknown(why)
    if queue.release == "train":
        from fr.triage.queue_exec import queue_refusal

        # Validate the declaration only. The driver checks service availability at run time.
        why = queue_refusal(queue, ci_none=True, versioned=config.version is not None)
        if why:
            return ModeUnknown(why)
        return "train"
    return "none"


def target_release_mode(repo: str, root: Path | None, host: str) -> ReleaseMode:
    """Use local configuration only for the PR's forge and repository."""
    from fr import _hosts

    if root is None:
        return ModeUnknown(f"this is no checkout of {repo}")
    origin = _hosts.origin_slug(root)
    if origin is None or origin.lower() != repo.lower():
        return ModeUnknown(f"this checkout's origin is {origin or 'not set'}, not {repo}")
    origin_host = _hosts.origin_hostname(root)
    if origin_host is None or origin_host.lower() != host.lower():
        return ModeUnknown("this checkout's origin does not match the PR's forge host")
    return queue_release_mode(root)


def release_line(mode: ReleaseMode) -> str:
    """What `fr gate pass` says once it passed a PR's last gate: under `queue.release: train`
    the driver makes the final on its next pass (R36, R52), with no workflow to dispatch."""
    last = "release: this was the PR's last gate"
    if mode == "train":
        return f"{last}; the queue's driver makes the final on its next pass (queue.release: train)"
    if isinstance(mode, ModeUnknown):
        return f"{last}; queue.release cannot be told or used ({mode.why})"
    return f"{last}; the queue does not make releases (queue.release: none)"


def resolve_target(repo: str | None, host: str | None, root: Path) -> tuple[str, str]:
    """`(OWNER/REPO, host)` of the PR (p4-r6), read from evidence before falling back to
    github.com, as the triage driver's `_host_of` does: *host* when named; else the
    checkout's origin host when its origin is *repo* (or *repo* is not named); else
    `github.com`. A repo that cannot be named at all is refused."""
    from fr import _hosts

    origin = _hosts.origin_slug(root)
    repo = repo or origin
    if repo is None:
        _refuse("no `origin` remote here to name the repo: pass --repo OWNER/REPO")
    assert repo is not None
    if host:
        return repo, host
    if origin is not None and origin.lower() == repo.lower():
        return repo, _hosts.origin_hostname(root) or DEFAULT_HOST
    return repo, DEFAULT_HOST


def _refuse_under_stealth(command: str) -> None:
    """R24, review p4-r5: a stealth target's forge takes no label and no comment."""
    from fr.placement.stealth import refuse_forge_writes
    from fr.settings import SettingsError

    try:
        refuse_forge_writes(Path.cwd(), command)
    except SettingsError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e


@gate_app.command("pass")
def pass_command(
    pr: Annotated[int, typer.Option("--pr", help="The merged PR whose gate passed.")],
    gate: Annotated[
        str,
        typer.Option(
            "--gate", help="The post-merge gate instance: tester | ops-post, or <gate>@<env>."
        ),
    ],
    notes: Annotated[str, typer.Option("--notes", help="What passed it (the PR comment).")],
    repo: Annotated[
        str | None,
        typer.Option("--repo", help="OWNER/REPO; default: this checkout's origin."),
    ] = None,
    host: Annotated[
        str | None,
        typer.Option("--host", help="The forge host; default: the origin's, else github.com."),
    ] = None,
    run: Annotated[
        str | None,
        typer.Option(
            "--run",
            help="The run whose recorded evidence must be closed: ops-post ops, steps and "
            "rows; tester steps and rows (default: the run whose branch is the PR's head ref).",
        ),
    ] = None,
    no_run_evidence: Annotated[
        bool,
        typer.Option(
            NO_RUN_EVIDENCE,
            help="ops-post: pass a row-only gate on a repo with no run (recorded in the comment).",
        ),
    ] = False,
    keep: Annotated[
        list[str] | None,
        typer.Option(
            "--keep",
            help="An owed key this pass does not finish (repeatable): its tracker stays open in "
            "the tracked-only form, closed by a later gate backfill once the key is discharged.",
        ),
    ] = None,
    walks: Annotated[
        str | None,
        typer.Option(
            "--walks",
            help="ran (default; refused while a row or step of the gate is not walked) | "
            "owed (the walks are still owed: name --tracker).",
        ),
    ] = None,
    tracker: Annotated[
        str | None,
        typer.Option("--tracker", help="--walks owed: the issue (OWNER/REPO#N) tracking them."),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Write to the forge.")] = False,
) -> None:
    """Comment why PR <n>'s gate <g> passed, then swap gate:<g> for gate:<g>-passed (R14)."""
    walks = _checked_walks(walks, tracker)
    if yes:
        _refuse_under_stealth("`fr gate pass --yes`")
    kept = list(dict.fromkeys(keep or []))
    from fr.gates import gate_of, read_old_gate
    from fr.labels import pass_spelling

    gate = read_old_gate(gate)  # R29b: the old name passes the instance it now names
    base = gate_of(gate)  # an instance, `tester@staging` (tester-gate-walker R6)
    if base not in GATES:
        _refuse(f"unknown gate {gate!r}: one of {', '.join(sorted(GATES))}")
    if base not in POST_MERGE_GATES:
        _refuse(
            f"{gate!r} is not a post-merge gate: only {', '.join(sorted(POST_MERGE_GATES))} "
            "hold a merge, so only they pass"
        )
    try:
        gate = str(GateInstance.parse(gate))
    except ValueError as exc:
        _refuse(str(exc))
    # p1-r5, l-errors-r2: a long environment passes only an old hold, by `pass_spelling`
    repo, forge_host = resolve_target(repo, host, Path.cwd())
    root = _evidence_root(repo)
    if kept and root is None:
        _refuse(
            f"--keep needs a checkout of {repo}: the tracked-only form names the key's discharge "
            "command"
        )

    def close(dry_run: bool, read: TrackerRead | None) -> CloseReport:
        if trackers_off is not None:
            typer.echo(f"trackers not closed: {trackers_off}")
            return CloseReport(dry_run=dry_run)
        return close_gate_trackers(
            client, repo, pr, gate, notes,
            root=root, dry_run=dry_run, keep=frozenset(kept), read=read, authors=authors,
        )  # fmt: skip

    try:
        client = client_for_target(repo, forge_host, _repo_root())
        require_supported(client, "edit_pr_labels")  # before any write: the ledger's comes first
        view = client.pr_view(repo, pr)
    except _FORGE_FAILURES as exc:
        _refuse(f"cannot read PR #{pr} of {repo} on {forge_host}: {exc}")
        return
    comment, trackers_off = _forge_policy(repo, client)
    authors = _pr_authors(client, repo, root) if trackers_off is None else frozenset[str]()
    state = str(view.get("state") or "UNKNOWN")
    if state != "MERGED":
        _refuse(f"PR #{pr} of {repo} is {state}, not merged: a post-merge gate passes on a merge")
    labels = {str(n) for n in view.get("labels") or []}
    try:  # p1-r5: an old long-env hold passes in its own spelling; a longer new one never
        held, passed = pass_spelling(gate, labels)
    except ValueError as exc:
        _refuse(str(exc))
        return
    # R29b: an old hold and a new pass cancel; an old label is the instance it now names
    is_held, is_passed = gate in held_gates(labels), gate in passed_gates(labels)
    # §D (review p5-r3): a schema-2 run that still owes this instance by its published
    # obligations passes it whatever the labels say; a removed or hand-moved label erases no
    # obligation, so it must not block the one pass that discharges it
    owes = not is_held and _typed_owes(client, repo, pr, gate, run, view, walks)
    if not owes and not is_held and is_passed:
        # R12's retry: the gate already passed, so only the tracker close is owed. But only
        # when the pass counts (p3-r3, R7): a label set by hand proves nothing was recorded.
        _require_counted_pass(client, repo, pr, gate, held, labels)
        read = _check_keep(client, repo, pr, gate, kept, authors)
        typer.echo(f"gate {gate} already passed on #{pr}; closing its trackers")
        report = close(not yes, read)
        _echo_close(report)
        if not yes:
            typer.echo("nothing done; re-run with --yes to act")
        elif report.errors:
            raise typer.Exit(code=1)
        return
    if not owes and not is_held:
        have = ", ".join(sorted(n for n in labels if n.startswith("gate:"))) or "no gate label"
        _refuse(f"PR #{pr} of {repo} does not carry {held} ({have}): nothing to pass")
    head_ref = str(view.get("head_ref") or "")
    home = _ledger_home(repo, pr, run, view, yes=yes)
    if walks == "owed" and not comment and home is None:
        _refuse(
            "--walks owed under forge.comments: off leaves no gate-pass comment, and only the "
            "quiet placement records the pass otherwise (`after-merge/gate-passes.yaml`): here "
            "nothing would say the walks are owed, so close-out would record them as run"
        )
    if base == OPS:
        escaped, pr_run = _devops_evidence(
            run, head_ref, gate, no_run_evidence=no_run_evidence, walks=walks
        )
        if escaped:
            notes = f"{notes} (passed with {NO_RUN_EVIDENCE}: no run's op evidence was folded)"
    else:
        pr_run = _tester_evidence(run, head_ref, gate, walks, str(view.get("head_oid") or ""))
        _require_tester_receipts(repo, gate, pr_run, str(view.get("head_oid") or ""))
    # R6, R6a: the order check, here before any write and again in `pass_gate`
    scoped = sorted(g for g in held_gates(labels) | {gate} if GateInstance.parse(g).env)
    envs = _run_envs(pr_run, scoped)
    run_id = pr_run.run if pr_run is not None else None
    from fr.run.followup import is_planless

    planless = pr_run is not None and is_planless(pr_run)
    out_of_order = order_refusal(labels, envs, gate, run=run_id, planless=planless, pr=pr)
    if out_of_order is not None:
        _refuse(out_of_order)
    read = _check_keep(client, repo, pr, gate, kept, authors)
    life, qualifier = _typed_pass(client, repo, pr, gate, pr_run, view, walks=walks)
    left = sorted(held_gates((labels - {held}) | {passed}))
    typer.echo(f"PR #{pr} ({repo}): {held} -> {passed}")
    if comment:
        shown = gate_pass_comment(gate, notes, walks=walks, tracker=tracker, qualifier=qualifier)
        typer.echo(f"comment: {shown}")
    else:
        typer.echo("comment: none (forge.comments: off)")
    if yes:
        if walks == "owed" and not comment:  # p4-r9: the record first, or no pass at all
            if not _record_in_ledger(home, pr, gate, walks, tracker):
                raise typer.Exit(code=1)
        try:
            owing = pass_gate(client, repo, pr, gate, why=notes, comment=comment, labels=labels,
                              envs=envs, run=run_id, planless=planless, walks=walks,
                              tracker=tracker, qualifier=qualifier, life=life)  # fmt: skip
        except GateOrderRefused as exc:
            _refuse(str(exc))
        except _FORGE_FAILURES as exc:
            typer.echo(f"fr gate pass: the forge refused: {exc}", err=True)
            raise typer.Exit(code=1) from exc
        if owing:
            typer.echo(
                f"recorded: run {run_id}'s pass of {gate}; {held} stays until run(s) "
                f"{', '.join(owing)} pass it too"
            )
            return
        typer.echo(f"passed: PR #{pr} now carries {passed}")
        recorded = walks == "owed" and not comment
        ledger_failed = not recorded and not _record_in_ledger(home, pr, gate, walks, tracker)
    else:
        ledger_failed = False
    report = close(not yes, read)
    _echo_close(report)
    if yes and report.errors:
        again = f"fr gate pass --pr {pr} --gate {gate} --notes {shlex.quote(notes)}"
        again += f" --repo {shlex.quote(repo)}"
        if forge_host != "github.com":
            again += f" --host {shlex.quote(forge_host)}"
        again += "".join(f" --keep {shlex.quote(k)}" for k in kept)
        typer.echo(f"re-run `{again} --yes` to retry the close")
    if left:  # p4-r9: no final while a post-merge gate still holds this PR
        typer.echo(f"{', '.join(f'gate:{g}' for g in left)} still holds PR #{pr}: no release yet")
    else:
        mode = target_release_mode(repo, _repo_root(), forge_host)
        typer.echo(release_line(mode))
    if not yes:
        typer.echo("nothing done; re-run with --yes to act")
    elif report.errors or ledger_failed:  # gh#1389: the pass stands, the rest is still owed
        raise typer.Exit(code=1)


def _typed_owes(
    client: Any, repo: str, pr: int, gate: str, run: str | None, view: dict[str, Any], walks: str
) -> bool:
    """Whether the schema-2 run resolving here (`--run`, else the PR's head ref) still owes
    *gate* at the PR's landing by the obligations it published: its pass is then bound to it
    (`_typed_pass`, which refuses an instance the run does not owe). False for any other run,
    or none."""
    from fr.run.model import workflow_schema
    from fr.verification.lifecycle import instance_owers

    root = _repo_root()
    state = _run_for(root, run, str(view.get("head_ref") or "")) if root is not None else None
    if state is None or workflow_schema(state) != 2:
        return False
    life, qualifier = _typed_pass(client, repo, pr, gate, state, view, walks=walks)
    return qualifier is not None and qualifier.run in instance_owers(life, gate, qualifier.landing)


def _typed_pass(
    client: Any,
    repo: str,
    pr: int,
    gate: str,
    run: RunState | None,
    view: dict[str, Any],
    *,
    walks: str,
) -> tuple[Any, Any]:
    """`(lifecycle, qualifier)` for this pass (spec 2026-12-batch-workflow-solo §D): what the
    PR's trusted comments publish, and for a schema-2 run the qualifier binding the pass to the
    run, its landing (the merged head) and the digest of its reviewed obligations, which must
    be the one its delivery published. Refuses (exit 2) a schema-2 run whose obligations are
    unpublished or changed, an instance it does not owe, and owed walks for a typed one.
    Only a forge that declares it has no comments reads as nothing typed for an untyped
    pass; any other failed read, or obligations that cannot be read, refuses."""
    from fr.run.model import workflow_schema
    from fr.settings import SettingsError
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader
    from fr.verification.exit import run_exit
    from fr.verification.labels import Qualifier
    from fr.verification.lifecycle import ObligationsUnknownError, run_owed

    typed = run is not None and workflow_schema(run) == 2
    try:
        comments = client.list_issue_comments(repo, pr)
    except UnsupportedForgeOperation as exc:
        if not typed:  # nothing typed could have been published where comments cannot exist
            return None, None
        _refuse(f"cannot read the comments of PR #{pr} to read its typed obligations: {exc}")
    except _FORGE_FAILURES as exc:
        _refuse(
            f"cannot read the comments of PR #{pr}, so whether a run's typed obligations still "
            f"owe {gate} is unknown: {exc}"
        )
    root = _repo_root()
    want = None
    if run is not None and root is not None and typed:
        try:
            want = run_owed(root, run, run_exit(root, run).gates)
        except (ValueError, OSError, SettingsError) as exc:
            _refuse(f"run {run.run}'s typed obligations cannot be read: {exc}")
    try:
        life = read_lifecycle_markers(
            comments,
            marker_writer(TrustReader(client, repo)),
            lambda name: want if run is not None and name == run.run else None,
        )
    except ObligationsUnknownError as exc:
        _refuse(f"PR #{pr}: {exc}; nothing passes while they are")
    if run is None or root is None or not typed:
        return life, None  # a legacy pass: `pass_gate` refuses it for a typed instance
    published = life.owed.get(run.run)
    if want is None or published is None or published != want:
        from fr.placement.forge_guard import in_stealth
        from fr.verification.lifecycle import stealth_unpublished

        if published is None and in_stealth(root):
            _refuse(stealth_unpublished(run.run, pr))
        _refuse(
            f"run {run.run}'s reviewed obligations are not the ones published on PR #{pr} "
            "(deliver it again so its obligations marker names them): nothing passes them"
        )
    if gate not in published.post:
        _refuse(f"run {run.run} owes no {gate}: an unbound pass discharges nothing")
    if walks != "ran":
        _refuse(f"{gate} is a typed obligation of run {run.run}: its walks must have run")
    landing = str(view.get("head_oid") or "")
    if not landing:
        _refuse(f"PR #{pr}'s merged head was not read, so the landing cannot be named")
    return life, Qualifier(run.run, landing, published.digest)


def _checked_walks(walks: str | None, tracker: str | None) -> str:
    """`--walks` (default `ran`) once checked with `--tracker` (spec 2026-12-03 R7): an owed
    pass names the issue tracking its walks, a ran one names none."""
    from fr.acceptance.model import ISSUE_REF_RE

    chosen = walks or "ran"
    if chosen not in WALKS:
        _refuse(f"--walks {walks!r}: one of {' | '.join(WALKS)}")
    if chosen == "owed" and not tracker:
        _refuse("--walks owed needs --tracker OWNER/REPO#N, the issue that tracks the walks")
    if chosen == "ran" and tracker:
        _refuse("--tracker goes with --walks owed: a pass whose walks ran tracks none")
    if tracker and not ISSUE_REF_RE.match(tracker):
        _refuse(f"--tracker {tracker!r} is not OWNER/REPO#N")
    return chosen


def _ledger_home(
    repo: str, pr: int, run: str | None, view: dict[str, Any], *, yes: bool
) -> tuple[Path, str] | None:
    """`(checkout, feature id)` a pass of *repo*'s PR is recorded in: under quiet, the feature
    that the PR merged, or the one that holds `--run` when the operator names it. None where
    nothing is recorded: another placement, no checkout of *repo*, or, said aloud, a PR that is
    no feature's. Asked of the fetched branch before any write, and refused (exit 2) when the
    feature cannot be told (gh#2214) and a run can name it: with no run of any candidate the
    gate could never pass, so the PR alone records it then. A preview (not *yes*) leaves this
    checkout's own commits where they are: where it also lacks pushed ones, it reads the pushed
    branch alone, and says so."""
    from fr.artifacts import paths
    from fr.placement.claim import take_up
    from fr.placement.ledger import FeatureUntold, feature_of_pr
    from fr.placement.own import fetched, layout_at_root
    from fr.placement.quiet import behind, fetch_switch
    from fr.settings import SettingsError

    root = _evidence_root(repo)
    if root is None or paths.outside_repo(root) != paths.QUIET:
        return None
    try:
        if fetch_switch(root, command="fr gate pass") != paths.QUIET:
            return None  # the repo left quiet since this clone last fetched
        top = paths.space_for(root).usable().root
        if yes:
            take_up(root)
        layout = fetched(root, paths.QUIET, top) if behind(top) else None
        if layout is not None:  # a preview only: `take_up` leaves none behind
            typer.echo(
                f"{top} lacks commits that were pushed: this preview reads the pushed branch "
                "alone, without what only that checkout has; --yes takes them up first"
            )
        layout = layout or layout_at_root(paths.QUIET, top, root)
        if run is not None:
            holders = {fid for fid, run_id, _ in every_cursor(root) if run_id == run}
            if len(holders) == 1:
                return root, holders.pop()
        shas = (str(view.get(k) or "") for k in ("merge_commit", "head_oid"))
        source = str(view.get("head_repo", repo))  # "" for a fork that is gone: nobody's feature
        fork = None if source.lower() == repo.lower() else source.partition("/")[0]
        feature = feature_of_pr(layout, pr, str(view.get("head_ref") or ""), shas, fork=fork)
    except FeatureUntold as exc:
        runs = [run_id for fid, run_id, _ in every_cursor(root) if fid in exc.features]
        if runs:
            _refuse(
                f"{exc}. Nothing was written: name the run whose feature it is with --run <id> "
                f"(theirs: {', '.join(runs)})"
            )
        typer.echo(f"{exc}, and none has a run to name, so the pass is recorded on the PR alone")
        return None
    except SettingsError as exc:
        _refuse(f"{exc}. Nothing was written")
    if feature is None:
        typer.echo(f"PR #{pr} is no feature's, so the pass is recorded on the PR alone")
        return None
    return root, feature


def _record_in_ledger(
    home: tuple[Path, str] | None, pr: int, gate: str, walks: str, tracker: str | None
) -> bool:
    """Append the pass to the `after-merge/` directory of the merged feature *home* names (spec
    2026-12-03 R7, `gate-pass` kind) and push it; nothing without one. False when the record did
    not land: the pass stands (the label is the ledger) and the record is reported as owed."""
    from datetime import UTC, datetime

    from fr.artifacts.layout import GATE_PASSES, layout_for
    from fr.placement import ledger
    from fr.settings import SettingsError
    from fr.verification.gate_passes import GatePassEntry, appended

    if home is None:
        return True
    root, feature = home
    try:
        layout = layout_for(root)
        target = layout.after_merge(feature, GATE_PASSES)
        at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        entry = GatePassEntry(gate=gate, walks=walks, tracker=tracker, at=at, pr=pr)  # type: ignore[arg-type]
        text = target.read_text(encoding="utf-8") if target.is_file() else None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(appended(text, entry), encoding="utf-8")
        ledger.commit(root, [target], f"chore(fr): gate pass — {gate} of PR #{pr} ({walks})")
    except (SettingsError, ValueError, OSError) as exc:
        typer.echo(f"fr gate pass: the pass stands, but its ledger record did not land: {exc}",
                   err=True)  # fmt: skip
        return False
    typer.echo(f"recorded: {layout.name_of(target)} ({walks})")
    return True


@gate_app.command("backfill")
def backfill_command(
    from_: Annotated[
        Path | None,
        typer.Option("--from", help="An operator manifest (YAML) of items fr cannot infer."),
    ] = None,
    plan: Annotated[
        Path | None,
        typer.Option(
            "--plan",
            help="The plan file; default $HOME/.cache/fr/gate-backfill/<owner--repo>/plan.yaml.",
        ),
    ] = None,
    stale_days: Annotated[
        int | None,
        typer.Option("--stale-days", help="A manual phase idle longer defaults to review."),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", help="OWNER/REPO; must agree with this checkout's origin."),
    ] = None,
    host: Annotated[
        str | None,
        typer.Option("--host", help="The forge host; default: the origin's, else github.com."),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Apply the plan file to the forge.")] = False,
) -> None:
    """Bring pre-v6 owed work into the gate lanes. Without --yes: read the forge, write the
    plan file outside the repo, print every candidate and the repo-file commands (R1)."""
    from datetime import UTC, datetime

    from fr.archive import merge_evidence
    from fr.archive_followups import owed_identity
    from fr.debt.engine import DebtConfigError
    from fr.gatebackfill import delivery, render
    from fr.gatebackfill.candidates import collect_candidates
    from fr.gatebackfill.close import list_closes
    from fr.gatebackfill.forge import ClientBackfillForge, Git
    from fr.gatebackfill.model import (
        BackfillError,
        PlanFile,
        dropped_decisions,
        load_plan,
        merge_plan,
        parse_manifest,
        plan_path,
        without_claimed_closes,
        write_plan,
    )

    def refuse(message: str) -> NoReturn:
        typer.echo(f"fr gate backfill: {message}", err=True)
        raise typer.Exit(code=2)

    if yes:
        _refuse_under_stealth("`fr gate backfill --yes`")
    root = _repo_root()
    if root is None:
        refuse("run this from the repo's checkout")
    identity, why = owed_identity(root)
    if identity is None:
        refuse(f"cannot name this repo: {why}")
    if repo is not None and repo.lower() != identity.lower():
        refuse(f"--repo {repo} disagrees with this checkout's origin {identity}")
    issues = comments = False
    if yes:
        from fr.services import ServicesError
        from fr.settings import forge_allows, ledger_block

        try:
            # The PR's gate label is what a backfill writes, and it is the gate ledger:
            # only `forge.labels` decides it (R9). Its trackers are tracker writes.
            off = ledger_block(root, "labels")
            if off is not None:
                refuse(f"nothing was written: a backfill labels PRs, and {off}")
            issues = forge_allows(root, "issues")
            comments = issues and forge_allows(root, "comments")
        except ServicesError as exc:
            refuse(f"the services declaration cannot be read, nothing was written: {exc}")
    _, forge_host = resolve_target(identity, host, root)
    path = plan_path(identity, plan)
    try:
        manifest = parse_manifest(from_.read_text()) if from_ is not None else None
        previous = load_plan(path)
        if yes and previous is None:
            refuse(f"no plan file at {path}: run the dry run first and review it")
        if previous is not None and previous.repo.lower() != identity.lower():
            refuse(f"plan file {path} names {previous.repo}, not {identity}")
        client = client_for_target(identity, forge_host, root)
        forge = ClientBackfillForge(client, cwd=root, repo=identity)
        authors = _pr_authors(client, identity, root)
        now = datetime.now(UTC)
        evidence = merge_evidence(root, fetch=False)
        cands, notes = collect_candidates(
            root, forge=forge, now=now, manifest=manifest, previous=previous,
            stale_days=stale_days, evidence=evidence, authors=authors,
        )  # fmt: skip
    except (BackfillError, DebtConfigError, OSError, *_FORGE_FAILURES) as exc:  # type: ignore[misc]
        refuse(str(exc))
    listing = list_closes(root, forge, evidence=evidence, manifest=manifest, authors=authors)
    trackers_here = {c.key for c in cands if c.key.removeprefix("issue:") in listing.adopted_refs}
    cands = [c for c in cands if c.key not in trackers_here]
    notes += [f"{key}: a tracker, not a candidate" for key in sorted(trackers_here)]
    ref = evidence.ref.ref if evidence.ref else None
    git = Git(root)
    fresh = []
    cache = delivery.DeliveryCache()
    for c in cands:
        got = delivery.delivering_pr(c, root=root, forge=forge, git=git, ref=ref, cache=cache)
        fresh.append(
            c.to_entry(got.pr, ambiguous=got.ambiguous, why=got.why if got.pr is None else "")
        )
    if yes:
        from fr.gatebackfill.apply import ApplyRefusedError, apply_plan

        previous, claimed_notes = without_claimed_closes(previous, manifest)
        for note in claimed_notes:
            typer.echo(note)
        try:
            report = apply_plan(
                root, previous, fresh, client, repo=identity, issues=issues, comments=comments,
                authors=authors,
            )  # fmt: skip
        except ApplyRefusedError as exc:
            refuse(str(exc))
        trackers = "trackers" if issues else "no trackers (forge.issues off)"
        typer.echo(f"Applied {path} to {identity} ({trackers})")
        for line in report.lines():
            typer.echo(line)
        typer.echo(f"{report.writes} change(s), {report.failed} failed")
        if report.failed:
            raise typer.Exit(code=1)
        return
    closing = frozenset(c.key for c in listing.closes)
    notes += [*listing.notes, *dropped_decisions(previous, closing)]
    entries = delivery.mark_gate_passed(merge_plan(previous, fresh, closing=closing), cache)
    try:
        write_plan(
            path,
            PlanFile(
                repo=identity,
                generated_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                entries=entries,
                closes=listing.closes,
            ),
        )
    except OSError as exc:
        refuse(f"plan file {path} cannot be written: {exc}")
    text, refusals = render.summary(
        entries, plan_file=path, notes=notes, root=root, closes=listing.closes
    )
    refusals += render.open_issue_refusals(entries, cands)
    typer.echo(text)
    if refusals:
        for r in refusals:
            typer.echo(f"fr gate backfill: {r}", err=True)
        raise typer.Exit(code=2)
    typer.echo("nothing written to the forge; edit the plan file's decisions, then re-run")
