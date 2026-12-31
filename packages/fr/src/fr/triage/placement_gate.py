"""The batch engine serves only a repo whose artifacts are off its product branch (spec
2026-12-09-gates-and-queue R30).

`refusal(repo, placement)` is the one rule: a repo read as placement `repo` is refused, naming
`fr placement move --to quiet`; one whose placement was not read, or could not be (the
driver's `unread: <why>` and `unread clone: <why>`), is refused as unread with the reason,
never as `repo`. The pure pass (`fr.triage.batch_drive.drive_pass`), the dispatch and adopt
preflight, `fr triage batch replace` (`refuse_checkout`) and `fr triage queue add` all ask
it. `read_placement` reads a clone's placement
the way the driver's `_placement_of` does. The notice before this refusal is
`fr.triage.placement_notice` (spec 2026-12-09-quiet-cutover R30).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn

from fr.triage.errors import TriageError

if TYPE_CHECKING:
    from fr.triage.batch_drive import Snapshot
    from fr.triage.batch_drive_types import Action
    from fr.triage.model import Batch

MOVE: Final = "fr placement move --to quiet"
"""What takes a repo off the `repo` placement: the command every refusal names."""
UNREAD: Final = ("unread: ", "unread clone: ")
"""The prefixes of a placement the driver could not read (`fr.triage.batch_closeout`'s
`UNREAD_PLACEMENT` and `UNREAD_CLONE`), each followed by why."""
SERVED: Final = frozenset({"quiet", "stealth"})


def read_placement(root: Path) -> str:
    """The placement of the clone at *root*: `repo`, `quiet`, `stealth`, or `unread: <why>`
    when its settings cannot be read (an invalid file, a placement this fr cannot serve)."""
    from fr.settings import SettingsError, load_settings

    try:
        return str(load_settings(Path(root)).settings.placement)
    except SettingsError as exc:
        return UNREAD[0] + (" ".join(str(exc).split()) or "unreadable")


def refusal(repo: str, placement: str | None) -> str | None:
    """Why the batch engine refuses *repo* at *placement* (None: not read), or None when it
    serves it. One line, naming the move for `repo` and the reason for an unread one."""
    if placement in SERVED:
        return None
    if placement == "repo":
        return (
            f"{repo} keeps fr's artifacts on its product branch (placement `repo`), and the "
            f"batch engine serves only a repo off it: nothing is dispatched or merged there; "
            f"move it first with `{MOVE}`"
        )
    why = "its placement was not read this pass"
    if placement is not None:
        why = placement
        for prefix in UNREAD:
            if placement.startswith(prefix):
                why = placement.removeprefix(prefix) or "unreadable"
                break
    return (
        f"{repo}'s placement cannot be read ({why}): refused as unread, never taken for "
        "`repo`; nothing is dispatched or merged there until it can be"
    )


def refuse_checkout(repo: str, root: Path, fail: Callable[[str], NoReturn]) -> None:
    """Refuse through *fail* (`<why>; nothing written`) when the batch engine does not serve
    *repo* at the clone *root*: the gate of a verb that works on one batch's clone, such as
    `fr triage batch replace` (p4-r11), which would otherwise start a session there."""
    if (why := refusal(repo, read_placement(root))) is not None:
        fail(f"{why}; nothing written")


def placement_here(repo: str, cwd: Path | None = None, clone: Path | None = None) -> str:
    """The placement of *repo* read from its clone, found as `batch drive` finds it (p4-r9):
    *clone* when given (`--checkout REPO=PATH`), else the clone at *cwd* (default: the working
    directory) when its origin is *repo*. `unread: <why>` when that path is in no clone of
    *repo*, so a command is refused as unread, never taken for `repo`, and told to name the
    clone."""
    start = Path(clone) if clone is not None else Path.cwd() if cwd is None else Path(cwd)
    name = f"give --checkout {repo}=PATH"
    root, slug = clone_at(start)
    if root is None:
        return f"{UNREAD[0]}{start} is in no git clone: {name}"
    if slug is None or slug.lower() != repo.lower():
        return f"{UNREAD[0]}{root} is not a clone of {repo} (its origin: {slug or 'none'}): {name}"
    return read_placement(root)


def clone_at(start: Path) -> tuple[Path | None, str | None]:
    """The clone toplevel at *start* and its origin's `owner/repo`, read as `batch dispatch`
    and `batch merge` read a batch's clone (None, None outside any clone or when git cannot
    read it)."""
    from fr.triage import gitseam

    try:  # the identity `open_checkout` checks a batch's clone by (`Checkout.origin_repo`)
        checkout = gitseam.Checkout.at(start)
        return checkout.path, checkout.origin_repo()
    except gitseam.GitError, OSError, TriageError:
        return None, None


def clone_option(repo: str, values: Iterable[str] | None) -> Path | None:
    """The clone of *repo* that `--checkout REPO=PATH` names (repeatable, as `batch drive`
    takes it), or None when none names it; a malformed value raises `TriageError`."""
    found: Path | None = None
    for value in values or ():
        name, sep, where = value.partition("=")
        if not sep or name.count("/") != 1 or not where:
            raise TriageError(
                f"--checkout takes REPO=PATH (OWNER/REPO=/path/to/clone), got {value!r}"
            )
        if name.lower() == repo.lower():
            found = Path(where).expanduser()
    return found


_SETTLED: Final = frozenset({"cancelled", "abandoned", "obsolete", "left-scope"})


def refused_repos(snap: Snapshot) -> dict[str, str]:
    """Every repo of a driver pass the batch engine refuses, with its one line: the repos its
    batches, its queues and its queue requests name, each judged by `refusal` on the
    placement the pass read (absent: not read, so refused as unread) and D27's release
    mode. The board's offline snapshot judges the release mode but reads no placement."""
    from fr.triage.model import queue_release_refusal

    repos = {*snap.repos.values(), *snap.wave_queues, *snap.queue_pending, *snap.queue_operator}
    out = {}
    for repo in sorted(r for r in repos if r):
        config = snap.wave_queues.get(repo)
        if config is not None and (why := queue_release_refusal(config.release)) is not None:
            out[repo] = f"{repo}: {why}"
        elif snap.placements_read and (why := refusal(repo, snap.placements.get(repo))) is not None:
            out[repo] = why
    return out


def blocked_dependencies(
    snap: Snapshot, refused: Mapping[str, str], chosen: Iterable[Batch]
) -> list[Action]:
    """An unmet dependency on a refused repo blocks its proposed dependants transitively,
    each naming the batch it waits on and that repo's refusal. A landing that already
    satisfies `after` cuts the chain, even in a refused repo."""
    if not refused:
        return []
    from fr.triage.batch import dependency_state_at, last_moved
    from fr.triage.batch_drive_types import Action

    dependants: dict[str, list[str]] = {}
    pending: list[tuple[str, str]] = []
    by_id = {b.id: b for b in snap.batches}
    for batch in snap.batches:
        repo = snap.repos.get(batch.id, "")
        if repo in refused:
            pending.append((batch.id, refused[repo]))
        elif snap.stages.get(batch.id) == "proposed":
            for dep in batch.after:
                dependants.setdefault(dep, []).append(batch.id)
    blocked: dict[str, tuple[str, str]] = {}
    while pending:
        parent, why = pending.pop()
        for child in dependants.get(parent, ()):
            met = dependency_state_at(
                by_id[child], parent, snap.stages.get(parent),
                labels=snap.dep_labels.get(parent, ()), moved=last_moved(by_id.get(parent)),
            ) == "satisfied"  # fmt: skip
            if met and snap.repos.get(parent, "") in refused:
                continue
            if child not in blocked:
                blocked[child] = (parent, why)
                pending.append((child, why))
    return [
        Action("blocked", b.id, f"waits on {blocked[b.id][0]}: {blocked[b.id][1]}")
        for b in chosen
        if b.id in blocked
    ]


def placement_needs(
    snap: Snapshot, refused: Mapping[str, str], chosen: Iterable[Batch]
) -> list[Action]:
    """One Need (`blocked`) per refused repo that still has work: a driven batch that is not
    settled (cancelled, abandoned, obsolete, left-scope) nor finished, or an operator entry
    pending in its queue. A repo whose work is all settled says nothing."""
    from fr.triage.batch_drive import is_finished
    from fr.triage.batch_drive_types import Action

    out: list[Action] = []
    for repo, why in refused.items():
        live = [
            b.id for b in chosen
            if snap.repos.get(b.id) == repo
            and (stage := snap.stages.get(b.id, "proposed")) not in _SETTLED
            and not is_finished(b, stage, snap.archives.get(repo, ()))
        ]  # fmt: skip
        if live or snap.queue_pending.get(repo) or snap.queue_operator.get(repo):
            out.append(Action("blocked", live[0] if live else "", why, repo=repo))
    return out
