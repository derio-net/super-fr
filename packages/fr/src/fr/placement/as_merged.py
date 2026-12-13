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

from fr.artifacts.clean_index import REPO_DIR, read_text_checked
from fr.artifacts.feature_kind import FeatureFile, problems_of
from fr.artifacts.layout import FEATURE_FILE, RowUnknownError, emitted_by, spec_slug_of

if TYPE_CHECKING:
    from fr.artifacts.clean_layout import CleanLayout
    from fr.placement.merged import MergedView


@dataclass(frozen=True)
class _Run:
    shape: str | None
    specs: frozenset[str]
    """The slugs of the specs it emitted."""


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
        fids = [f.feature for f in self.view.features if f.sha and f.feature != REPO_DIR]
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
        """A feature file that cannot be read as it merged may have been one's, whatever it says
        now: the rule `CleanLayout.deliverers` has for one that is not valid at the tip."""
        now = set(self.layout.deliverers(feature))
        for fid, was in self._then.items():
            if fid == feature:
                continue
            if isinstance(was, str):
                raise RowUnknownError(
                    f"{_UNKNOWN}: {self._unread(fid, was)}, so whether it delivered the spec of "
                    f"{feature} is not known"
                )
            if (fid in now) != (was.spec == feature):
                raise RowUnknownError(
                    f"{_UNKNOWN}: whether {fid} delivered the spec of {feature} was changed after "
                    "its merge (`spec`)"
                )
        return tuple(sorted(now))

    def shapes_elsewhere(self, feature: str) -> list[str | None]:
        """Those of the runs of `deliverers`, and of every other run that emitted the spec under
        a name it has: a run whose feature does not say what it delivered is still one the gate
        is judged by. One that is in flight is none of them, since its spec may have rows whose
        own run merged long ago; but when no merged run of the spec is known, it is the spec's,
        and what it takes is not known."""
        names = {spec_slug_of(n) for n in self.names(feature, feature)}
        own = {feature, *self.deliverers(feature)}
        out: list[str | None] = []
        known = False
        for fid, runs in self._runs.items():
            if isinstance(runs, str):
                raise RowUnknownError(f"{_UNKNOWN}: a run of {fid} cannot be read ({runs})")
            mine = [r.shape for r in runs if r.specs & names or (fid in own and fid != feature)]
            known = known or bool(mine)
            out += mine if fid != feature else []
        late = sorted(own - {feature} - set(self._runs))
        if late:
            raise RowUnknownError(
                f"{_UNKNOWN}: {', '.join(late)} delivered the spec of {feature} and is not merged"
            )
        if not known:
            for fid, runs in self._in_flight.items():
                if isinstance(runs, str) or any(r.specs & names or fid == feature for r in runs):
                    why = f"cannot be read ({runs})" if isinstance(runs, str) else "is not merged"
                    raise RowUnknownError(
                        f"{_UNKNOWN}: no merged run of the spec of {feature} is there, and the "
                        f"run of {fid} {why}"
                    )
        return out

    @cached_property
    def _runs(self) -> dict[str, list[_Run] | str]:
        """The runs of each feature whose own merge is known, as it merged."""
        mine = {f.feature for f in self.view.features} - {REPO_DIR, *self.view.unmerged}
        return self._parsed(self._files(mine, "run"))

    @cached_property
    def _in_flight(self) -> dict[str, list[_Run] | str]:
        """The runs of each feature that has not merged, as the branch holds them."""
        from fr.artifacts.view import ViewUnreachable

        try:
            tip = self.layout._commit()[1]
            wants = {fid: (fid, tip, "run") for fid in self.view.unmerged}
            got = self.layout.files(wants.values())
        except ViewUnreachable as e:
            raise RowUnknownError(f"the runs in flight cannot be read ({e})") from e
        files = {fid: got[want] for fid, want in wants.items()}
        return self._parsed({
            fid: list(f.values()) if isinstance(f, dict) else str(f) for fid, f in files.items()
        })  # fmt: skip

    def _parsed(self, read: Mapping[str, list[str] | str]) -> dict[str, list[_Run] | str]:
        """Each run's shape and the specs it emitted, by slug: every cursor is parsed, once, so
        that one nobody can read is never taken for one that emitted nothing."""
        out: dict[str, list[_Run] | str] = {}
        for fid, texts in read.items():
            try:
                out[fid] = (
                    texts if isinstance(texts, str)
                    else [_Run(shape, frozenset(specs)) for text in texts
                          for shape, specs in (emitted_by(self.layout, text),)]
                )  # fmt: skip
            except RowUnknownError as e:
                out[fid] = str(e)
        return out

    @staticmethod
    def _unread(feature: str, why: str) -> str:
        return f"the {FEATURE_FILE} of {feature} cannot be read as it merged ({why})"


_UNKNOWN: Final = "which gate holds it cannot be told"


def _former(file: FeatureFile | None) -> str | None:
    return file.formerly.spec if file is not None and file.formerly is not None else None


__all__ = ["CleanAsMerged"]
