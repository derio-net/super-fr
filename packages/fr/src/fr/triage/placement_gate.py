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


def placement_here(repo: str, cwd: Path | None = None) -> str:
    """The placement of *repo* read from the clone at *cwd* (default: the working directory),
    as `fr triage queue add` reads it: `unread: <why>` when *cwd* is in no clone of *repo*, so
    a command run elsewhere is refused as unread, never taken for `repo`."""
    from fr.triage import gitseam
    from fr.triage.placement_notice import origin_slug

    start = Path.cwd() if cwd is None else Path(cwd)
    try:
        root = gitseam.toplevel(start) if start.is_dir() else None
    except gitseam.GitError, OSError:
        root = None
    slug = origin_slug(root) if root is not None else None
    if root is None or slug is None or slug.lower() != repo.lower():
        return f"{UNREAD[0]}no clone of {repo} at {start}: run it from one"
    return read_placement(root)


_SETTLED: Final = frozenset({"cancelled", "abandoned", "obsolete", "left-scope"})


def refused_repos(snap: Snapshot) -> dict[str, str]:
    """Every repo of a driver pass the batch engine refuses, with its one line: the repos its
    batches, its queues and its queue requests name, each judged by `refusal` on the
    placement the pass read (absent: not read, so refused as unread). A snapshot that read
    no placement at all (the board's, built from the facts alone) refuses none: it acts on
    nothing, and the driver's own pass refuses."""
    if not snap.placements_read:
        return {}
    repos = {*snap.repos.values(), *snap.wave_queues, *snap.queue_pending, *snap.queue_operator}
    return {
        repo: why
        for repo in sorted(r for r in repos if r)
        if (why := refusal(repo, snap.placements.get(repo))) is not None
    }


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
