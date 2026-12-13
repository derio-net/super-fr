"""What each feature of a clean placement branch said of itself when it merged: the names its
spec had and the feature whose spec it delivered (spec 2026-12-12-fr-branch-layout R24).

Which gate holds a row is judged by what stood at the merge, and the branch has no review. So
a `feature.yaml` is read here where it froze, beside the one at the tip: where the two differ,
or two features claim one name, the answer is `RowUnknownError`, and no change that needs the
answer counts. `fr.artifacts.clean_layout.CleanLayout` is its one caller. Git is asked for all
the features at once, never once for each (gh#2024).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Final

from fr.artifacts.clean_index import REPO_DIR, Entry, read_text_checked
from fr.artifacts.feature_kind import FeatureFile, problems_of
from fr.artifacts.layout import FEATURE_FILE, RowUnknownError, emitted_by, spec_slug_of

if TYPE_CHECKING:
    from fr.artifacts.clean_layout import CleanLayout
    from fr.placement.merged import MergedView


@dataclass
class CleanAsMerged:
    """`fr.artifacts.layout.AsMerged` over a clean branch."""

    layout: CleanLayout
    view: MergedView

    # --- what a feature file said, then and now

    def _files(self, fids: Iterable[str], kind: str) -> dict[str, list[str] | str]:
        """Feature id -> its files of *kind* as it merged, or why they cannot be read."""
        from fr.artifacts.view import ViewUnreachable

        asked = set(fids)
        merged = [f for f in self.view.features if f.feature in asked]
        try:
            found = self.layout.frozen_commits(merged, kind)
            wants = {fid: (fid, commit, kind) for fid, (commit, _) in found.items() if commit}
            got = self.layout.files(wants.values())
        except ViewUnreachable as e:
            raise RowUnknownError(f"the merged features cannot be read ({e})") from e
        out: dict[str, list[str] | str] = {}
        for fid, (_, why) in found.items():
            files = got[wants[fid]] if fid in wants else None
            if isinstance(files, dict):
                out[fid] = list(files.values())
            else:
                out[fid] = str(files or why)
        return out

    @cached_property
    def _then(self) -> dict[str, FeatureFile | str]:
        """Each merged feature's `feature.yaml` as it merged, or why it cannot be read."""
        out: dict[str, FeatureFile | str] = {}
        entries = self.layout.index.entries
        fids = [f.feature for f in self.view.features if f.feature != REPO_DIR]
        for fid, files in self._files(fids, "feature").items():
            entry = entries.get(fid)
            if isinstance(files, str) or not files:
                out[fid] = files if isinstance(files, str) and files else "it was not there"
                continue
            if entry is not None and entry.file is not None:
                top = self.layout.root
                now, _ = read_text_checked(top, top / entry.rel / FEATURE_FILE)
                if now is not None and now.strip() == files[0].strip():
                    out[fid] = entry.file  # the same text, read before
                    continue
            parsed, problems = problems_of(files[0])
            out[fid] = parsed if parsed is not None else "; ".join(problems)
        return out

    def _now(self, fid: str) -> FeatureFile | None:
        entry = self.layout.index.entries.get(fid)
        return entry.file if entry is not None else None

    # --- the names of a spec

    @cached_property
    def _claims(self) -> dict[str, list[str]]:
        """Spec slug -> the features that have it as a name, as they merged or at the tip."""
        out: dict[str, list[str]] = {}
        for fid in self.layout.index.entries:
            then = self._then.get(fid)
            files = (then if isinstance(then, FeatureFile) else None, self._now(fid))
            for name in dict.fromkeys((fid, *(n for f in files if (n := _former(f))))):
                out.setdefault(spec_slug_of(name), []).append(fid)
        return out

    def roots(self) -> Mapping[str, Sequence[str]]:
        return self._claims

    def names(self, feature: str, spec: str) -> frozenset[str]:
        then, now = self._then.get(feature, "it is not merged"), _former(self._now(feature))
        was = _former(then) if isinstance(then, FeatureFile) else None
        names = {feature, *(n for n in (was, now) if n)}
        for name in sorted(names):
            holders = self._claims.get(spec_slug_of(name), [])
            if len(holders) > 1:
                raise RowUnknownError(
                    f"{_UNKNOWN}: {name!r} names the spec of more than one feature "
                    f"({', '.join(sorted(holders))})"
                )
        if isinstance(then, str):
            raise RowUnknownError(f"{_UNKNOWN}: {self._unread(feature, then)}")
        if was != now:
            raise RowUnknownError(
                f"{_UNKNOWN}: `formerly.spec` of {feature} was changed after its merge, from "
                f"{was or 'none'} to {now or 'none'}"
            )
        return frozenset(names)

    # --- the runs that delivered a spec

    def deliverers(self, feature: str) -> tuple[str, ...]:
        now = set(self.layout.deliverers(feature))
        then = {
            fid for fid, file in self._then.items()
            if isinstance(file, FeatureFile) and file.spec == feature
        }  # fmt: skip
        for fid in sorted(now | then):
            was = self._then.get(fid)
            if was is None:
                continue  # not merged: nothing stood yet that could have been changed
            if isinstance(was, str):
                raise RowUnknownError(f"{_UNKNOWN}: {self._unread(fid, was)}")
            if (fid in now) != (fid in then):
                raise RowUnknownError(
                    f"{_UNKNOWN}: whether {fid} delivered the spec of {feature} was changed after "
                    "its merge (`spec`)"
                )
        return tuple(sorted(now))

    def runs_elsewhere(self, feature: str) -> list[str]:
        """Those of `deliverers`, and every one that emitted the spec under a name it has: a
        run whose feature does not say what it delivered is still one the gate is judged by."""
        entry = self.layout.index.entries.get(feature)
        unmerged = set(self.view.unmerged)
        if feature in unmerged and entry is not None and self._holds_a_run(entry):
            raise RowUnknownError(f"{_UNKNOWN}: the run of {feature} is not merged")
        names = {spec_slug_of(n) for n in self.names(feature, feature)}
        at = self.layout.rel("spec", feature)
        out: list[str] = []
        for fid in self.deliverers(feature):
            runs = self._runs.get(fid, "it is not merged")
            if isinstance(runs, str):
                raise RowUnknownError(
                    f"{_UNKNOWN}: {fid} delivered the spec of {feature}, and its run cannot be "
                    f"read as it merged ({runs})"
                )
            out += runs
        for fid, runs in self._runs.items():
            for text in runs if fid != feature and not isinstance(runs, str) else ():
                named = text not in out and any(n in text for n in (*names, at))
                if named and names & emitted_by(self.layout, text)[1]:
                    out.append(text)
        return out

    def _holds_a_run(self, entry: Entry) -> bool:
        from fr.artifacts.clean_layout import role_of

        roles = (role_of(entry.id, entry.month, f.split("/"))
                 for f in self.layout.index.files_of(entry))  # fmt: skip
        return any(role is not None and role[0] == "run" for role in roles)

    @cached_property
    def _runs(self) -> dict[str, list[str] | str]:
        """The run cursors of each feature whose own merge is known, as it merged."""
        return self._files({f.feature for f in self.view.features}
                           - {REPO_DIR, *self.view.unmerged}, "run")  # fmt: skip

    @staticmethod
    def _unread(feature: str, why: str) -> str:
        return f"the {FEATURE_FILE} of {feature} cannot be read as it merged ({why})"


_UNKNOWN: Final = "which gate holds it cannot be told"


def _former(file: FeatureFile | None) -> str | None:
    return file.formerly.spec if file is not None and file.formerly is not None else None


__all__ = ["CleanAsMerged"]
