"""What each fr command does to the placement branch, and the one refusal of a branch that is
not in the clean layout (spec 2026-12-12-fr-branch-layout R19, R20).

A command reads, writes, or is one of the few that handle either layout themselves. `READS`
and `EITHER` list them by name; every other command WRITES, so a command nobody listed refuses
an unconverted branch instead of writing the clean layout beside the old one
(`tests/unit/test_unconverted_refusal.py` makes each new command a decision).

- A writing command refuses before it does anything (`refuse_writing`, asked by `fr.cli`).
- A reading command runs in `reading()`: every layout it asks for reads the branch, through
  a local conversion when it is not converted (`fr.placement.unconverted`).
- Whoever writes without being a command (the wave driver's close-out, a ledger write, the
  commit seam) meets the same refusal in the layout it asks for (`unwritable`).

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.settings import SettingsError

CONVERT: Final = "fr placement convert"

READS: Final = frozenset(
    {
        "acceptance backfill", "acceptance check", "acceptance comment", "acceptance digest",
        "acceptance pages-check", "acceptance repin", "acceptance report", "acceptance status",
        "acceptance summary",
        "cloud doctor", "cloud setup-script",
        "debt", "debt issue",
        "docs check", "docs status",
        "epic check", "epic child", "epic links", "epic render", "epic status",
        "gate backfill",
        "harness parity", "hermes install", "hermes uninstall",
        "hosts capacity", "hosts release",  # The ledger is the host's, under ~/.cache/fr/host.
        "hosts check",
        "hosts run",  # Writes only the host's ledger, then becomes the caller's own command.
        "init agents", "init scaffold", "init validator-wrapper",
        "journal check", "journal handoff", "journal render",
        "lenses check", "lenses list", "lenses show", "lenses status",
        "lenses reset",  # Writes `.fr/lenses.yaml`: the checkout, or a configuration-branch PR.
        "models apply", "models check", "models get", "models resolve", "models set",
        "pickup",
        "plan proportionality", "plan rework-list", "plan self-review",
        "pr request-ci", "pr settle",
        "release fragments", "release protection", "release status",
        "repos sync",
        "run check", "run cost", "run dispatch-model", "run dod", "run gates", "run ready",
        "run status",
        "services",
        "settings check", "settings init", "settings show", "settings sync",
        "settings trust",  # Grants and revocations affect only the operator's home.
        "skills",
        "spec show", "spec status",
        "status",
        "usage collect", "usage compare", "usage report",
        "validate artifacts", "validate plans",
        "verification check", "verification exit", "verification list",
        "verification prerelease",
        "workflow check",
    }
)  # fmt: skip
"""The commands that change nothing on the placement branch."""

DRIVERS: Final = frozenset({"triage"})
"""The groups that read the placement branches of other repositories too: a command of theirs
reads, and a close-out it runs is refused where it writes (`fr.closeout.close_out`)."""

EITHER: Final = frozenset({"isolation", "placement", "ops"})
"""The groups that judge the layout themselves: `fr isolation` sets a workspace up before there
is anything to write, `fr placement` moves and converts, and `fr ops` records where the
branch's own layout has the plan's journal (`fr.ops.placement_writes`, R19's one exception).
On a branch in the clean layout each writes as any other command does; on any other, whatever
else it asks for is read."""

PATHS: Final = "settings paths"
"""The command that names the places of a checkout, for whoever writes there with other tools:
it makes the feature's directory and refuses as a writer does, but with `--no-create` (what the
hooks call) it only computes, whatever the branch holds."""

_READING: ContextVar[bool] = ContextVar("fr_reading_placement", default=False)


def is_reading() -> bool:
    """Whether this command only reads the placement branch."""
    return _READING.get()


@contextmanager
def reading(on: bool = True) -> Iterator[None]:
    """Every layout asked for inside is a reader's (or, with *on* false, a writer's again)."""
    token = _READING.set(on)
    try:
        yield
    finally:
        _READING.reset(token)


def writes(command: str) -> bool:
    """Whether *command* (`run start`) may write to the placement branch."""
    return command not in READS | {PATHS} and command.partition(" ")[0] not in EITHER | DRIVERS


@contextmanager
def running(
    command: str, checkout: Callable[[], Path | None], *, preview: bool = False
) -> Iterator[None]:
    """*command* (`run start`) in the checkout that *checkout* names: refused when it writes and
    the branch may not be written, and reading when that is all it does there. *checkout* is
    asked only for a command whose answer depends on the branch; None is a directory that is
    gone, which the command refuses in its own words."""
    if command == PATHS:
        yield
    elif preview or command in READS:
        from fr.artifacts.clean_index import one_reading

        with reading(), one_reading():
            yield
    elif command.partition(" ")[0] in DRIVERS:  # one may run for days: it reads again
        with reading():
            yield
    else:
        root = checkout()
        if root is not None and writes(command):
            refuse_writing(root)
        with reading(root is not None and not writes(command) and refused(root) is not None):
            yield


def unwritable(checkout: Path, base: str = "", tips: Sequence[str] = ("HEAD",)) -> str | None:
    """Why fr writes nothing in *checkout*, a checkout of a placement branch whose root is
    *base* there, or None when the branch is in the clean layout or holds no feature yet. Each
    of *tips* that names a commit is judged by its names alone (`fr.placement.forms`): what
    this clone holds, and what it knows to be pushed."""
    from fr.placement.forms import BOTH, OLD, few, mixed
    from fr.placement.unconverted import commit_of, forms_at

    for tip in tips:
        commit = commit_of(checkout, tip)
        if not commit:
            continue
        forms = forms_at(checkout, commit, base)
        if forms.form == OLD:
            return (
                f"the placement branch is in the old layout ({few(forms.old)}), and this fr "
                f"writes only the clean one: nothing was written. Convert it with `{CONVERT}` "
                "(without `--yes` it only says what it would do)"
            )
        if forms.form == BOTH:
            return (
                f"{mixed(forms, 'the placement branch')}. Nothing was written; `{CONVERT}` folds "
                "the old part in"
            )
    return None


def refused(repo_root: Path) -> str | None:
    """Why fr may not write the branch that the checkout at *repo_root* keeps its artifacts on.
    Under `repo`, and where no placement can be read, nothing is judged: the command's own
    refusal says more."""
    try:
        if paths.outside_repo(repo_root) is None:
            return None
        return paths.space_for(repo_root, create=False).refused
    except SettingsError:
        return None


def refuse_writing(repo_root: Path) -> None:
    """`SettingsError` when fr may not write the branch that the checkout at *repo_root* keeps
    its artifacts on. Once that branch is converted, this clone is brought up to it first, with
    what an older fr wrote in the old layout folded in (R21)."""
    why = refused(repo_root)
    if why is not None:
        from fr.placement.straggler import fold_in

        fold_in(repo_root)
        why = refused(repo_root)
    if why is not None:
        raise SettingsError(why)


__all__ = [
    "CONVERT",
    "DRIVERS",
    "EITHER",
    "READS",
    "is_reading",
    "reading",
    "refuse_writing",
    "refused",
    "running",
    "unwritable",
    "writes",
]
