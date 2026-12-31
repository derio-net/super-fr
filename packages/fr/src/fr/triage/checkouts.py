"""The `--checkout REPO=PATH` map `fr triage batch drive` reads (moved out of
`commands/triage_batch_cmd.py`, which is at its module line budget)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from fr.triage.errors import TriageError
from fr.triage.model import Scope


def checkout_map(values: list[str] | None, scope: Scope, repos: set[str]) -> dict[str, Path]:
    """`--checkout REPO=PATH`, repeatable, keyed by lower-cased OWNER/REPO.

    A single-repo scope's own repo may stay absent: `build_driver` resolves the default
    (the working directory's clone, when its origin is the scope repo). Any other scope
    needs a mapping for every repo with a batch to drive, refused before anything runs."""
    out: dict[str, Path] = {}
    for value in values or []:
        name, sep, where = value.partition("=")
        if not sep or name.count("/") != 1 or not where:
            raise TriageError(
                f"--checkout takes REPO=PATH (OWNER/REPO=/path/to/clone), got {value!r}"
            )
        out[name.lower()] = Path(where).expanduser()
    if scope.kind == "repo":
        stray = sorted(set(out) - {scope.target.lower()})
        if stray:
            raise TriageError(
                f"--checkout names {', '.join(stray)}, which is not this scope's repo "
                f"{scope.target}"
            )
        return out
    if scope.kind == "group":
        stray = sorted(set(out) - {r.lower() for r in scope.repos})
        if stray:
            raise TriageError(
                f"--checkout names {', '.join(stray)}, which is not in this scope's group"
            )
        repos = set(
            scope.repos
        )  # a group needs a clone for EVERY repo, not only those with batches
    missing = sorted(r for r in repos if r.lower() not in out)
    if missing:
        raise TriageError(
            f"give --checkout REPO=PATH for {', '.join(missing)}: no clone is known for it"
        )
    return out


def unclone_reasons(repos: Iterable[str], known: Mapping[str, Path]) -> dict[str, str]:
    """Why each of *repos* with no entry in *known* cannot be driven: a repo that left the
    scope at startup (no clone was asked for) and is back now. Drive never guesses its
    clone (the current directory's may be another repo's), so its batches sit out."""
    return {
        r: f"back in the scope but drive has no clone of it: restart drive with --checkout {r}=PATH"
        for r in set(repos)
        if r.lower() not in known
    }


def default_clone(
    scope: Scope,
    checkouts: dict[str, Path],
    names: set[str],
    *,
    yes: bool,
    toplevel: Callable[[], Path | None],
    origin_of: Callable[[Path], str | None],
) -> str | None:
    """Resolve a single-repo scope's unmapped clone to the working directory's toplevel
    (`toplevel()`, read only for such a scope) when its origin is the scope repo (spec
    2026-11-30-queue-followups-2 R1, R2); the repo otherwise stays absent. Returns the
    refusal under `--yes` when a batch of the repo is to be driven and no clone was found,
    else None. `toplevel()` returns None outside any clone and raises `TriageError` with
    git's reason for a clone git could not read: the refusal then says that reason."""
    key = scope.target.lower()
    if scope.kind != "repo" or key in checkouts:
        return None
    why, failed = "the working directory is in no git clone", False
    try:
        top = toplevel()
    except TriageError as exc:  # a clone git refused to read: its reason (l-errors-r5)
        top, why, failed = None, f"git could not read the working directory's clone: {exc}", True
    if top is not None:
        try:
            origin = origin_of(top)
        except TriageError as exc:
            origin, failed = None, True
            why = f"could not read the working directory's clone's origin: {exc}"
        else:
            why = (
                f"the working directory's clone has origin {origin}"
                if origin
                else "the working directory's clone has no forge origin"
            )
        if origin is not None and origin.lower() == key:
            checkouts[key] = top
            return None
    if yes and any(n.lower() == key for n in names):
        if failed:
            return f"{why}; give --checkout {scope.target}=PATH"
        return f"{why}, not {scope.target}: give --checkout {scope.target}=PATH"
    return None


def cwd_toplevel(make: Callable[[Path | None], Any]) -> Path | None:
    """The working directory's clone toplevel through *make(None)* (a `Checkout.at`), None
    when it is in no git clone; any other refusal git made raises, carrying git's reason."""
    from fr.triage.gitseam import NotAClone

    try:
        path: Path = make(None).path
    except NotAClone:
        return None
    return path


def cwd_origin(make: Callable[[Path | None], Any]) -> str | None:
    """The `origin` repository of the working directory's clone through *make(None)* (a
    `Checkout.at`): None when it is in no git clone or has no `origin` remote (git's own words,
    untranslated), either way no clone of any repository; any other git failure raises."""
    from fr.triage.gitseam import GitError, NotAClone

    try:
        origin: str | None = make(None).origin_repo()
    except NotAClone:
        return None
    except GitError as exc:
        if "no such remote" in str(exc).lower():
            return None
        raise
    return origin
