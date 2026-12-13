"""What was recorded for merged features after their merge, read at the PUSHED placement
branch (spec 2026-12-03-metadata-off-product-branch R6): an unpushed commit never counts.

`fr.artifacts.layout.TodayLayout.recorded` is its one caller. Git is asked once for every
ledger root, never once for each (gh#2024): where they are, what each holds, the commits that
changed it, then every text.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.artifacts.layout import Recorded, Version, layout_of, shown_name

if TYPE_CHECKING:
    from fr.placement.merged import MergedFeature
    from fr.placement.refhistory import Commit


@dataclass(frozen=True)
class _Held:
    """One ledger root that holds files below the folder read."""

    feature: str
    top: Path
    tip: str
    rel: str
    base: str
    """The folder read, below the repository's top."""
    suffix: str
    listed: list[str]
    shown: list[tuple[Commit, list[str]]]
    """The commits that changed that folder, oldest first, and the files each names."""
    plain: re.Pattern[str]
    """The names git prints as they are in this repository (`_plain`)."""

    def names(self) -> list[str]:
        """The files of the kind: those directly in the folder."""
        return [
            n
            for n in self.listed
            if n.endswith(self.suffix) and "/" not in n.removeprefix(f"{self.base}/")
        ]

    def touched(self) -> list[list[str]]:
        """For each commit of `shown`, the files of the kind it changed. A name git prints
        quoted is in none: its entries count from the last commit."""
        names = {n for n in self.names() if self.plain.fullmatch(n)}
        return [[n for n in changed if n in names] for _, changed in self.shown]

    def wants(self) -> list[tuple[str, str]]:
        """Every `(commit, path)` whose text a reader compares."""
        return [(self.tip, n) for n in self.names()] + [
            (commit.sha, name)
            for (commit, _), changed in zip(self.shown, self.touched(), strict=True)
            for name in changed
        ]

    def recorded(self, texts: dict[tuple[str, str], str]) -> Recorded:
        def shown(name: str) -> str:
            return shown_name(self.feature, name.removeprefix(f"{self.rel}/"), recorded=True)

        names = self.names()
        return Recorded(
            {shown(n): texts[self.tip, n] for n in sorted(names) if (self.tip, n) in texts},
            tuple(
                Version(
                    commit.when,
                    {shown(n): texts[commit.sha, n] for n in changed if (commit.sha, n) in texts},
                )
                for (commit, _), changed in zip(self.shown, self.touched(), strict=True)
            ),
            tuple(shown(n) for n in sorted(set(self.listed) - set(names))),
        )


def _plain(top: Path) -> re.Pattern[str]:
    """A path that `git log` in *top* prints as it is, on one line: not one with a quote, a
    backslash or a control character, nor, unless `core.quotePath` is off, one outside ASCII."""
    from fr.placement.merged import _Git

    quoted = _Git(top).out("config", "--type=bool", "--get", "core.quotePath") != "false"
    return re.compile(r"[ !#-\[\]-~]+" if quoted else r"[^\x00-\x1f\x7f\"\\\x85\u2028\u2029]+")


def read_recorded(
    space: paths.ArtifactSpace, features: Iterable[MergedFeature], folder: str, suffix: str
) -> dict[str, Recorded]:
    """Feature id -> what its ledger root holds in *folder*, for each of *features* that has
    any file there. A root that cannot be read raises `ViewUnreachable` naming the feature: a
    failed read is never an empty ledger (l-errors-r10)."""
    from fr.artifacts.view import ViewUnreachable, _cat_each, _ls_each
    from fr.placement.merged import _Git, _rel, pushed_refs
    from fr.placement.refhistory import history

    asked = list(features)
    pushed = pushed_refs([f.root for f in asked], space.placement)
    tips_of = {at: _Git(at[0]).commit(at[1]) for at in set(pushed.values()) if at}
    roots: list[tuple[str, Path, str, str]] = []  # feature, repository, tip, its root
    for feature in asked:
        found = pushed[feature.root]
        if found is None:
            raise ViewUnreachable(
                f"{feature.feature}'s ledger root cannot be read: git names no pushed ref of "
                f"the {space.placement} placement branch for {feature.root}"
            )
        top, ref = found
        tip = tips_of[found]
        if tip is None:
            raise ViewUnreachable(
                f"{feature.feature}'s ledger root cannot be read: {ref} names no commit in "
                f"{top} (fetch it: `git fetch origin`)"
            )
        rel = _rel(layout_of(space).record_dir(feature.feature), top)
        roots.append((feature.feature, top, tip, rel))
    tops = {top for _, top, _, _ in roots}
    plain = {top: _plain(top) for top in tops}

    def whole(e: ViewUnreachable) -> ViewUnreachable:
        return ViewUnreachable(f"the merged features' ledger roots cannot be read: {e}")

    try:
        listings = {
            top: _ls_each(top, [(tip, rel, folder) for _, at, tip, rel in roots if at == top])
            for top in tops
        }
    except ViewUnreachable as e:
        raise whole(e) from e
    held: list[_Held] = []
    for fid, top, tip, rel in roots:
        listed = listings[top][tip, rel, folder]
        if isinstance(listed, ViewUnreachable):
            raise ViewUnreachable(f"{fid}'s ledger root cannot be read: {listed}") from listed
        if listed:
            parent, _, entry = rel.rpartition("/")
            try:
                shown = list(history(top, tip).shown(parent, entry, folder))
            except ViewUnreachable as e:
                raise whole(e) from e
            base = f"{rel}/{folder}"
            held.append(
                _Held(fid, top, tip, rel, base, suffix, listed, shown[::-1], plain[top])
            )  # fmt: skip
    texts: dict[Path, dict[tuple[str, str], str]] = {}
    for top in {h.top for h in held}:
        wants = [want for h in held if h.top == top for want in h.wants()]
        try:
            texts[top] = _cat_each(top, wants)
        except ViewUnreachable as e:
            raise whole(e) from e
    return {h.feature: h.recorded(texts[h.top]) for h in held}


__all__ = ["read_recorded"]
