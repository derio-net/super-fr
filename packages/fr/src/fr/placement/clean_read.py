"""What a commit of the placement branch holds in the clean layout: the files of a kind, and
what was recorded for a feature after its merge (spec 2026-12-12-fr-branch-layout R13, R20).

`fr.artifacts.clean_layout.CleanLayout` is its one caller. Git is asked for many
features at once, never once for each (gh#2024).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

import yaml

from fr.artifacts.clean_index import LEGACY_FILE, REPO_DIR
from fr.artifacts.layout import Recorded, Version, is_one_file

if TYPE_CHECKING:
    from fr.artifacts.clean_layout import CleanLayout
    from fr.artifacts.view import FileProblem
    from fr.placement.merged import MergedFeature
    from fr.placement.refhistory import Commit, RefHistory


@dataclass(frozen=True)
class At:
    """A file of a feature in the tree of a commit."""

    feature: str
    artifact: str
    """The name of the artifact it is, or lies in."""
    inside: str
    """Its path inside an artifact that is a folder, else empty."""
    path: str
    after: bool
    """Whether it was recorded after the feature's merge."""


def recorded(
    layout: CleanLayout,
    repo: Path,
    tip: str,
    base: str,
    features: Sequence[MergedFeature],
    kind: str,
) -> dict[str, Recorded]:
    """Feature id -> what was recorded for it after its merge, of *kind*, at the commit *tip*,
    for each of *features* that has any, or had: a file that is gone is in the versions alone.
    The legacy rows (`REPO_DIR`) go on in their own file: what was recorded for them is what it
    gained since they stood (`added`)."""
    from fr.artifacts.view import ViewUnreachable, _cat_each, _ls_each
    from fr.placement.refhistory import history

    prefix = f"{base}/" if base else ""
    rels = {f.feature: prefix + layout.name_of(layout.place(f.feature)) for f in features}
    listed = _ls_each(repo, [(tip, rel, "") for rel in rels.values()])
    past = history(repo, tip)
    newest = {sha: n for n, sha in enumerate(past.commits)}
    held: dict[str, list[tuple[str, list[Commit]]]] = {}
    for fid, rel in rels.items():
        names = listed[tip, rel, ""]
        if isinstance(names, ViewUnreachable):
            raise ViewUnreachable(f"what was recorded for {fid} cannot be read: {names}")
        top, _, entry = rel.rpartition("/")
        for name in dict.fromkeys((*names, *sorted(_named(past, fid, rel)))):
            below = name.removeprefix(prefix)
            home = layout.home_of(below)
            if home is None or (layout.id_of(below) or ("",))[0] != kind:
                continue
            if fid == REPO_DIR:
                changed = past.written(rel, name.removeprefix(f"{rel}/"), name)
            elif home.after_merge:
                changed = past.written(top, entry, name)
            else:
                continue
            changed.sort(key=lambda c: newest[c.sha], reverse=True)  # the first first
            held.setdefault(fid, []).append((name, changed))
    stood = _stood(layout, [f for f in features if f.feature == REPO_DIR and REPO_DIR in held])
    wants = [(c.sha, n) for files in held.values() for n, commits in files for c in commits]
    there = {n for names in listed.values() if not isinstance(names, Exception) for n in names}
    wants += [(tip, n) for files in held.values() for n, _ in files if n in there]
    wants += [(commit, n) for commit in stood for n, _ in held[REPO_DIR]]
    texts = _cat_each(repo, wants)
    out: dict[str, Recorded] = {}
    for fid, files in held.items():
        at_tip: dict[str, str] = {}
        versions: dict[str, tuple[int, dict[str, str]]] = {}
        for name, commits in files:
            key, legacy = name.removeprefix(prefix), ""
            if fid == REPO_DIR:
                from fr.artifacts.clean_layout import LEGACY_SINCE

                key = f"{REPO_DIR}/{LEGACY_SINCE}"
                legacy = next((texts.get((c, name), "") for c in stood), "")
            if name in there:
                if (tip, name) not in texts:
                    raise ViewUnreachable(f"{name!r} at {tip[:12]} cannot be read in {repo}")
                now = added(texts[tip, name], legacy) if fid == REPO_DIR else texts[tip, name]
                if now is not None:
                    at_tip[key] = now
            for c in commits:
                if (c.sha, name) not in texts:
                    continue
                then = texts[c.sha, name]
                gained = added(then, legacy) if fid == REPO_DIR else then
                if gained is not None:
                    versions.setdefault(c.sha, (c.when, {}))[1][key] = gained
        if at_tip or versions:
            each = (Version(when, its) for when, its in versions.values())
            out[fid] = Recorded(at_tip, tuple(sorted(each, key=lambda v: v.when)))
    return out


def _named(past: RefHistory, fid: str, rel: str) -> set[str]:
    """Every file that the directory *rel* of *fid* holds or ever held."""
    top, _, entry = rel.rpartition("/")
    if fid != REPO_DIR:
        return past.named(top, entry)
    return past.named(rel, LEGACY_FILE)


def versions(
    layout: CleanLayout,
    repo: Path,
    tip: str,
    base: str,
    fids: Sequence[str],
    is_kind: Callable[[str, str], bool],
) -> dict[str, dict[str, list[str]]]:
    """`Layout.versions`: what the files of *fids* that *is_kind* takes (feature id, name below
    its directory) ever held up to the commit *tip*."""
    from fr.artifacts.view import ViewUnreachable, _cat_each
    from fr.placement.refhistory import history

    past = history(repo, tip)
    newest = {sha: n for n, sha in enumerate(past.commits)}
    prefix = f"{base}/" if base else ""
    asked: dict[str, dict[str, list[tuple[str, str]]]] = {}
    for fid in fids:
        rel = prefix + layout.name_of(layout.place(fid))
        top, _, entry = rel.rpartition("/")
        for name in sorted(_named(past, fid, rel)):
            if is_kind(fid, name.removeprefix(f"{rel}/")):
                at = (rel, LEGACY_FILE) if fid == REPO_DIR else (top, entry)
                commits = sorted(past.written(*at, name), key=lambda c: newest[c.sha])
                asked.setdefault(fid, {})[name] = [(c.sha, name) for c in commits]
    every_one = [w for files in asked.values() for wants in files.values() for w in wants]
    texts = _cat_each(repo, every_one)
    out: dict[str, dict[str, list[str]]] = {}
    for fid, files in asked.items():
        for name, wants in files.items():
            found = [texts[w] for w in wants if w in texts]  # a commit that deleted it has none
            if not found:
                raise ViewUnreachable(f"no version of {name} can be read in {repo}")
            out.setdefault(fid, {})[name.removeprefix(prefix)] = found
    return out


def _stood(layout: CleanLayout, legacy: Sequence[MergedFeature]) -> list[str]:
    """The commit the legacy rows stood at; nothing when there is none."""
    found = layout.frozen_commits(legacy, "acceptance-fragment").values() if legacy else ()
    return [commit for commit, _ in found if commit is not None]


def added(text: str, stood: str) -> str | None:
    """The amendments that the fragment *text* has and the fragment *stood* had not, as the
    fragment of a record: no row of its own. None when there is none. A *text* that cannot be
    read comes back as it is, for the reader of fragments to refuse by name."""
    from fr.placement.join import read_old

    try:
        data, before = read_old(text), read_old(stood)
        if not isinstance(data, dict):
            return text
        old: list[Any] = list((before or {}).get("amendments") or [])
        later = []
        for amendment in data.get("amendments") or []:
            if amendment in old:
                old.remove(amendment)
            else:
                later.append(amendment)
    except ValueError, AttributeError, TypeError:
        return text
    if not later:
        return None
    return yaml.safe_dump({**data, "rows": [], "amendments": later}, sort_keys=False)


def every(
    repo: Path,
    tip: str,
    listed: Sequence[At],
    kind: str,
    problems: list[FileProblem] | None,
) -> dict[str, dict[str, str]]:
    """`Layout.every` over the files *listed*. A journal in two files is one text: what it held
    at the merge, then what was added. A usage file priced again is the later one."""
    from fr.artifacts.view import (
        FileProblem,
        NewerStamp,
        ViewFileError,
        ViewUnreachable,
        _as_current,
        _cat,
    )
    from fr.placement.convert import joined_journal

    texts = _cat(repo, tip, [at.path for at in listed])
    out: dict[str, dict[str, str]] = {}
    read: dict[tuple[str, str], At] = {}
    for at in listed:
        if at.path not in texts:
            raise ViewUnreachable(f"{at.path!r} at {tip[:12]} cannot be read in {repo}")
        key = f"{at.artifact}/{at.inside}"
        if is_one_file(kind):
            key = f"{at.artifact}{PurePosixPath(at.path).suffix}"
        records = kind == "records"  # the view calls them files of the run
        try:
            text = _as_current(
                "run" if records else kind,
                f"{at.artifact}.records/{at.inside}" if records else key,
                texts[at.path],
            )
        except Exception as e:  # a migration or a parser of any kind refused this file
            shown = str(e) if isinstance(e, NewerStamp) else f"{type(e).__name__}: {e}"
            why = " ".join(shown.split())[:300]
            if problems is None:
                raise ViewFileError(
                    f"cannot read {at.path} of feature {at.feature} as this fr's {kind} shape: "
                    f"{why}"
                ) from e
            problems.append(FileProblem(at.feature, key, why))
            continue
        files = out.setdefault(at.feature, {})
        before = read.get((at.feature, key))
        if before is not None and (before.after or not at.after):  # no later part of it
            raise ViewUnreachable(
                f"{before.path} and {at.path} at {tip[:12]} in {repo} are both the {kind} {key} "
                f"of {at.feature}: which one it is cannot be told"
            )
        read[(at.feature, key)] = at
        if key in files and kind != "usage":
            text = joined_journal([files[key], text])
        files[key] = text
    return {fid: dict(sorted(files.items())) for fid, files in sorted(out.items())}


__all__ = ["At", "added", "every", "recorded", "versions"]
