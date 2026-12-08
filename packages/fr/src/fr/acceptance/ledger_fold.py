"""The ledger roots in the fold (spec 2026-12-03-metadata-off-product-branch R6, §B).

A merged feature's status changes recorded after its merge live in `ledger/<feature-id>/`
on the placement branch. The fold reads each merged feature's ledger fragments at the
placement branch's PUSHED tip (an unpushed ledger commit never counts) and applies their
amendments after the feature's frozen ones:

- **Order.** Each amendment is placed by the `fr` commit that added it: after every frozen
  amendment of a feature merged at or before that commit's time, before those of a feature
  merged later, and among ledger amendments in commit order. A ledger amendment's `base`
  was computed against exactly that state, so R17's base rule holds for it as on `repo`.
- **The gate condition.** The gate is judged from the row BEFORE the amendment. On a row
  whose strategy is gated by a post-merge gate, a ledger amendment that leaves a debt status
  (to `walked`, `manual`, `ci`, any status outside `DEBT_STATUSES`) or retires the row
  counts only when the merged PR that owns the row carries every passed label of that gate
  (`Admission`); one that changes the row's `verify` never counts; and a row whose strategy
  does not resolve is treated as gated. The forge label is the gate ledger, and the `fr`
  branch, which has no review, cannot pass a gate by itself. Otherwise the row keeps its
  status and the fold says which row and which label.
- **Rows.** A ledger root holds amendments only. A ledger fragment that defines rows is
  dropped whole with a notice, as an unreadable ledger root is reported: the `fr` branch is
  unreviewed, so its rows never enter the matrix, and a duplicate id cannot break the fold.

Pure of the CLI. A git failure reading a ledger is a `FoldError`, never an empty ledger.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fr.acceptance.fragment import FRAGMENTS_DIR, Amendment, Fragment, parse_fragment
from fr.acceptance.model import AcceptanceError, Row

if TYPE_CHECKING:
    from fr.artifacts.paths import ArtifactSpace
    from fr.placement.merged import MergedFeature, MergedPrs, MergedView

Position = tuple[int, int, int, int]
"""(product position, 0 for a frozen amendment or 1 for a ledger one, commit time, commit
index): the order the fold applies merged amendments in."""


class _Unset:
    pass


UNSET = _Unset()
"""No forge given: the fold builds one for the repo (`forge_for`) only when a gated
ledger walk needs a label."""


def _fold_error(msg: str) -> AcceptanceError:
    from fr.acceptance.fold import FoldError

    return FoldError(msg)


def _history(root: Path, ref: str) -> list[int]:
    """The committer times of *ref*'s first-parent line, oldest first."""
    from fr.placement.merged import _Git

    out = _Git(root).out("log", "--first-parent", "--reverse", "--format=%ct", ref)
    if out is None:
        raise _fold_error(f"cannot read the first-parent history of {ref}")
    return [int(t) for t in out.split()]


def _position(times: list[int], when: int, floor: int) -> int:
    """The index of the last commit of the line at or before *when*, never below *floor*
    (the feature's own merge position)."""
    import bisect

    return max(bisect.bisect_right(times, when) - 1, floor)


def read_ledgers(
    root: Path,
    space: ArtifactSpace,
    view: MergedView,
    *,
    repo: str | None = None,
    slugs: Mapping[str, frozenset[str]] | None = None,
) -> tuple[dict[str, Fragment], dict[tuple[str, int], Position], list[str], list[tuple[str, str]]]:
    """(key -> ledger fragment, (key, index) -> position, notices) for every merged feature
    of *view*. Keys are `ledger/<feature-id>/<fragment path>`.

    The `fr` branch is unreviewed, so one bad ledger file never breaks the fold: a
    fragment that does not parse, defines rows, names another `repo:` than *repo* (the
    frozen fragments' identity, when known) or a feature its owner's frozen root does not
    hold (*slugs*: feature id -> the fragment slugs of its frozen root; a feature with none
    is not judged) is dropped whole with a notice, and so is any other file below the
    fragment directory (nested, or not `.yaml`). The fourth value lists each dropped file
    as (key, why): a placement move refuses exactly these (review p4-r7), so the move and
    the fold cannot disagree on what a ledger root holds."""
    from fr.artifacts.paths import LEDGER_DIR, ledger_root
    from fr.artifacts.view import ViewUnreachable, _cat, _ls
    from fr.placement.merged import _Git, pushed_ref

    fragments: dict[str, Fragment] = {}
    intro: dict[tuple[str, int], Position] = {}
    notices: list[str] = []
    dropped: list[tuple[str, str]] = []

    def drop(key: str, why: str) -> None:
        notices.append(f"{key}: {why}")
        dropped.append((key, why))

    times: list[int] | None = None
    frag_rel = FRAGMENTS_DIR.as_posix()
    for feature in view.features:
        found = pushed_ref(feature.root, space.placement)
        if found is None:
            notices.append(f"{feature.feature}: cannot read its ledger root (no fr history)")
            continue
        top, ref = found
        git = _Git(top)
        tip = git.commit(ref)
        if tip is None:
            notices.append(f"{feature.feature}: {ref} names no commit; its ledger is not read")
            continue
        rel = ledger_root(space, feature.feature).resolve().relative_to(top.resolve()).as_posix()
        base = f"{rel}/{frag_rel}/"
        try:
            listed = _ls(top, tip, base)
            names = [n for n in listed if n.endswith(".yaml") and "/" not in
                     n.removeprefix(base)]  # fmt: skip
            for other in sorted(set(listed) - set(names)):
                drop(
                    f"{LEDGER_DIR}/{feature.feature}/{other.removeprefix(f'{rel}/')}",
                    f"not read: a ledger root's fragments are {frag_rel}/*.yaml, directly",
                )
            if not names:
                continue
            log = git.out(
                "log", "--reverse", "--no-renames", "--format=commit %H %ct", "--name-only",
                tip, "--", base,
            )  # fmt: skip
            if log is None:
                raise ViewUnreachable(f"cannot read the history of {base} at {ref}")
            commits: list[tuple[str, int]] = []
            touched: dict[str, list[int]] = {}
            for line in log.splitlines():
                if line.startswith("commit "):
                    sha, when = line.removeprefix("commit ").split()
                    commits.append((sha, int(when)))
                elif line in names:
                    touched.setdefault(line, []).append(len(commits) - 1)
            versions: dict[tuple[str, int], str] = {}
            for name, idxs in touched.items():
                for i in idxs:
                    got = _cat(top, commits[i][0], [name])
                    if name in got:
                        versions[(name, i)] = got[name]
            tips = _cat(top, tip, names)
        except ViewUnreachable as e:
            raise _fold_error(f"{feature.feature}'s ledger root cannot be read: {e}") from e
        if times is None and view.ref is not None:
            times = _history(root, view.ref)
        for name in sorted(tips):
            key = f"{LEDGER_DIR}/{feature.feature}/{name.removeprefix(f'{rel}/')}"
            try:
                frag = parse_fragment(tips[name], source=key)
            except AcceptanceError as e:
                drop(key, f"not read: {e}")
                continue
            held = (slugs or {}).get(feature.feature) or frozenset()
            if (repo is not None and frag.repo != repo) or (held and frag.feature not in held):
                drop(
                    key,
                    f"not read: it names feature {frag.feature} of {frag.repo}, and "
                    f"{feature.feature} holds {', '.join(sorted(held)) or 'no fragment'} of "
                    f"{repo or frag.repo}",
                )
                continue
            if frag.rows:
                drop(
                    key,
                    "a ledger root holds amendments only, and this fragment defines "
                    f"rows ({', '.join(r.id for r in frag.rows)}); none of it is read",
                )
                continue
            fragments[key] = frag
            history = [
                (i, _amendments_of(versions[(name, i)], key))
                for i in touched.get(name, [])
                if (name, i) in versions
            ]
            for k, amendment in enumerate(frag.amendments):
                nth = frag.amendments[:k].count(amendment)
                at = next((i for i, got in history if got.count(amendment) > nth), None)
                sha_i = at if at is not None else len(commits) - 1
                ct = commits[sha_i][1] if commits else 0
                pos = _position(times or [], ct, feature.position)
                intro[(key, k)] = (pos, 1, ct, sha_i)
    return fragments, intro, notices, dropped


def _amendments_of(text: str, source: str) -> list[Amendment]:
    try:
        return list(parse_fragment(text, source=source).amendments)
    except AcceptanceError:
        return []


@dataclass
class Admission:
    """Whether a ledger amendment counts (R6's gate condition), with the labels read once
    per feature."""

    root: Path
    view: MergedView
    forge: MergedPrs | None | _Unset = UNSET
    _labels: dict[str, tuple[tuple[str, ...] | None, str]] = field(default_factory=dict)

    def _forge(self) -> tuple[MergedPrs | None, str]:
        if isinstance(self.forge, _Unset):
            from fr.placement.merged import forge_for

            built, why = forge_for(self.root)
            self.forge = built
            self._why = why
        return self.forge, getattr(self, "_why", "") or "no forge was given"

    def _labels_of(self, feature: MergedFeature) -> tuple[tuple[str, ...] | None, str]:
        if feature.feature in self._labels:
            return self._labels[feature.feature]
        forge, why = self._forge()
        result: tuple[tuple[str, ...] | None, str]
        if forge is None or not feature.branch:
            result = (None, why if forge is None else "the feature names no branch")
        else:
            try:
                prs = forge.merged_prs(feature.branch)
            except Exception as e:  # a forge failure is "unread", never a crash
                prs, why = [], f"{type(e).__name__}: {e}"
            pr = next(
                (
                    p for p in prs
                    if p.merge_commit == feature.sha or p.number == feature.pr
                    or (p.head is not None and p.head in feature.heads)
                ),
                None,
            )  # fmt: skip
            if pr is None:
                result = (None, why if not prs and why else "the forge shows no merged PR of it")
            elif pr.labels is None:
                result = (None, f"PR #{pr.number}'s labels were not read")
            else:
                result = (pr.labels, f"PR #{pr.number}")
        self._labels[feature.feature] = result
        return result

    def __call__(
        self,
        path: str,
        amendment: Amendment,
        before: Row,
        after: Row,
        *,
        owner: str | None = None,
        amenders: frozenset[str] = frozenset(),
    ) -> str | None:
        """Why the ledger amendment at *path*, taking the row from *before* to *after*, does
        not count, or None when it does. *owner* is the feature id whose fragment defines the
        row; *amenders* the feature ids whose frozen fragments amend it."""
        from fr.acceptance.model import DEBT_STATUSES
        from fr.verification.model import StrategyError

        clears = amendment.op == "retire" or (
            after.status != before.status and after.status not in DEBT_STATUSES
        )
        moves_verify = after.verify != before.verify
        if not (clears or moves_verify):
            return None
        stays = f"{path}: row {before.id} stays as it was"
        try:
            gate = _row_gate(self.root, before)
        except StrategyError as e:
            return (
                f"{stays}: its strategy {before.verify} cannot be resolved ({e}), so the "
                "change does not count"
            )
        if gate is None:
            return None
        if moves_verify:
            return (
                f"{stays}: the {gate} gate holds it, and a ledger amendment may not change "
                "its strategy"
            )
        fid = path.split("/")[1]
        # the labels of the PR that owns the row: the ledger's own feature only when that
        # feature created the row or its frozen fragments amend it
        source = owner if owner is not None and owner != fid and fid not in amenders else fid
        feature = self.view.get(source)
        if feature is None:
            return f"{stays}: {source}, whose PR would carry the {gate} label, is not merged"
        label = f"gate:{gate}-passed"
        labels, what = self._labels_of(feature)
        branch = feature.branch or source
        if labels is None:
            return (
                f"{stays}: the change claims the {gate} gate, and the label {label} of "
                f"{branch}'s merged PR could not be read ({what})"
            )
        missing = _missing(labels, gate)
        if missing is not None:
            return (
                f"{stays}: the change claims the {gate} gate, and {branch}'s merged {what} "
                f"does not carry {missing}"
            )
        return None


def _row_gate(root: Path, row: Row) -> str | None:
    """The post-merge gate *row*'s strategy names, or None (no strategy, `none`, or a
    pre-merge one). A strategy that does not resolve raises `StrategyError`: the caller
    must not read it as ungated (it fails closed)."""
    from fr.gates import POST_MERGE_GATES
    from fr.verification.model import RESERVED
    from fr.verification.resolve import resolve_strategy

    if row.verify is None or row.verify == RESERVED:
        return None
    gate = resolve_strategy(row.verify, root).gate
    return gate if gate in POST_MERGE_GATES else None


def _missing(labels: tuple[str, ...], gate: str) -> str | None:
    """The passed label of *gate* that *labels* lack, or None: every instance of *gate* the
    PR holds must be passed, and with none held, the unscoped one."""
    from fr.gates import gate_of
    from fr.labels import held_gates, passed_gates

    held = sorted(i for i in held_gates(labels) if gate_of(i) == gate)
    if held:
        return f"gate:{held[0]}-passed"
    if any(gate_of(i) == gate for i in passed_gates(labels)):
        return None
    return f"gate:{gate}-passed"


__all__ = ["UNSET", "Admission", "Position", "read_ledgers"]
