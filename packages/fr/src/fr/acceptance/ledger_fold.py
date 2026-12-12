"""The ledger roots in the fold (spec 2026-12-03-metadata-off-product-branch R6, §B).

A merged feature's status changes recorded after its merge live in `ledger/<feature-id>/`
on the placement branch. The fold reads each merged feature's ledger fragments at the
placement branch's PUSHED tip (an unpushed ledger commit never counts) and applies their
amendments after the feature's frozen ones:

- **Order.** Each amendment is placed by the `fr` commit that added it: after every frozen
  amendment of a feature merged at or before that commit's time, before those of a feature
  merged later, and among ledger amendments in commit order. A ledger amendment's `base`
  was computed against exactly that state, so R17's base rule holds for it as on `repo`.
- **The gate condition.** The gate is judged from the row BEFORE the amendment, as the
  spec the row's fragment belongs to declares it (`fr.verification`'s order: its `gate:`
  lines, the repo's remap, the strategy's own), read FROZEN at the merge; the strategy's
  own gate when that spec is not found, or names no post-merge gate. On a row a post-merge
  gate holds, a ledger amendment that leaves a debt status (to `walked`, `manual`, `ci`, any
  status outside `DEBT_STATUSES`) or retires the row
  counts only when the merged PR that owns the row carries every passed label of that gate
  (`Admission`); one that changes the row's `verify` never counts; and a row whose strategy
  does not resolve is treated as gated. The forge label is the gate ledger, and the `fr`
  branch, which has no review, cannot pass a gate by itself. Otherwise the row keeps its
  status and the fold says which row and which label. A row the move to quiet filed under
  `moved/<slug>`, a branch that never existed, is owned by the PR of the one run whose
  cursor, among the features merged no later, emitted that spec; with none, or several, it
  never counts.
- **Awaiting.** An amendment withheld ONLY for its gate's label is kept beside the fold
  (`Effective.awaiting`), never in the matrix. That gate's own check reads it there
  (`fr.ops.holds.gated_rows`): the label is what passing the gate adds, so a check that
  wanted it first could never pass.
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

from fr.acceptance.fragment import (
    FRAGMENTS_DIR,
    Amendment,
    Fragment,
    fragment_slug_for_spec,
    parse_fragment,
)
from fr.acceptance.model import AcceptanceError, Row
from fr.artifacts.paths import KIND_DIRS

if TYPE_CHECKING:
    from fr.artifacts.paths import ArtifactSpace
    from fr.placement.merged import MergedFeature, MergedPrs, MergedView

Position = tuple[int, int, int, int]
"""(product position, 0 for a frozen amendment or 1 for a ledger one, commit time, commit
index): the order the fold applies merged amendments in."""


class _Unset:
    pass


@dataclass(frozen=True)
class Withheld:
    """Why a ledger amendment does not count. *needs* `(gate instance, branch)` when the one
    thing missing is that gate's passed label on that branch's merged PR; None when anything
    else stands against it, which no gate pass cures."""

    reason: str
    needs: tuple[str, str] | None = None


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
) -> tuple[dict[str, Fragment], dict[tuple[str, int], Position], list[str]]:
    """(key -> ledger fragment, (key, index) -> position, notices) for every merged feature
    of *view*. Keys are `ledger/<feature-id>/<fragment path>`.

    The `fr` branch is unreviewed, so one bad ledger file never breaks the fold: a
    fragment that does not parse, defines rows, names another `repo:` than *repo* (the
    frozen fragments' identity, when known) or a feature its owner's frozen root does not
    hold (*slugs*: feature id -> the fragment slugs of its frozen root; a feature with none
    is not judged) is dropped whole with a notice, and so is any other file below the
    fragment directory (nested, or not `.yaml`)."""
    from fr.artifacts.paths import LEDGER_DIR, ledger_root
    from fr.artifacts.view import ViewUnreachable, _cat, _ls
    from fr.placement.merged import _Git, _rel, pushed_ref

    fragments: dict[str, Fragment] = {}
    intro: dict[tuple[str, int], Position] = {}
    notices: list[str] = []

    def drop(key: str, why: str) -> None:
        notices.append(f"{key}: {why}")

    times: list[int] | None = None
    frag_rel = FRAGMENTS_DIR.as_posix()
    for feature in view.features:
        found = pushed_ref(feature.root, space.placement)
        if found is None:  # a failed read, never an empty ledger (l-errors-r10)
            raise _fold_error(
                f"{feature.feature}'s ledger root cannot be read: git names no pushed ref of "
                f"the {space.placement} placement branch for {feature.root}"
            )
        top, ref = found
        git = _Git(top)
        tip = git.commit(ref)
        if tip is None:
            raise _fold_error(
                f"{feature.feature}'s ledger root cannot be read: {ref} names no commit in "
                f"{top} (fetch it: `git fetch origin`)"
            )
        rel = _rel(ledger_root(space, feature.feature), top)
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
    return fragments, intro, notices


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
    placement: str = ""
    _labels: dict[str, tuple[tuple[str, ...] | None, str]] = field(default_factory=dict)
    frozen: dict[str, str | None] = field(default_factory=dict)
    """Feature id -> the commit its merge froze it at, for each already looked up."""
    _runs: dict[str, dict[str, set[str]]] = field(default_factory=dict)
    _remap: tuple[dict[str, str], str | None] | None = None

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
        home: str | None = None,
        amenders: frozenset[str] = frozenset(),
    ) -> Withheld | None:
        """Why the ledger amendment at *path*, taking the row from *before* to *after*, does
        not count, or None when it does. *owner* is the feature id whose fragment defines the
        row and *home* that fragment's slug; *amenders* the feature ids whose frozen fragments
        amend it."""
        from fr.acceptance.model import DEBT_STATUSES
        from fr.gates import gate_of
        from fr.labels import passed_gates

        clears = amendment.op == "retire" or (
            after.status != before.status and after.status not in DEBT_STATUSES
        )
        moves_verify = after.verify != before.verify
        if not (clears or moves_verify):
            return None
        stays = f"{path}: row {before.id} stays as it was"
        try:
            instance = self._row_gate(before, owner, home)
        except _GateUnknownError as e:
            return Withheld(f"{stays}: {e}, so the change does not count")
        if instance is None:
            return None
        if moves_verify:
            return Withheld(
                f"{stays}: the {instance} gate holds it, and a ledger amendment may not change "
                "its strategy"
            )
        fid = path.split("/")[1]
        # the labels of the PR that owns the row: the ledger's own feature only when that
        # feature created the row or its frozen fragments amend it
        source = owner if owner is not None and owner != fid and fid not in amenders else fid
        feature = self.view.get(source)
        if feature is None:
            return Withheld(
                f"{stays}: {source}, whose PR would carry the {instance} label, is not merged"
            )
        if _synthetic(feature):
            slug = home if source == owner and home else (feature.branch or "").partition("/")[2]
            runs = self._runs_of(slug, feature)
            if len(runs) != 1:
                named = ", ".join(sorted(r.branch or r.feature for r in runs))
                return Withheld(
                    f"{stays}: {feature.branch} is no branch of the product (the move to this "
                    f"placement made it), and the PR that would carry the {instance} label "
                    "cannot be told: "
                    + (f"several runs emitted spec {slug} ({named})" if runs else
                       f"no run merged by then emitted spec {slug}")
                )  # fmt: skip
            feature = runs[0]
        gate = gate_of(instance)
        label = f"gate:{instance}-passed"
        branch = feature.branch or feature.feature
        needs = (instance, branch) if feature.branch else None
        labels, what = self._labels_of(feature)
        if labels is None:
            return Withheld(
                f"{stays}: the change claims the {instance} gate, and the label {label} of "
                f"{branch}'s merged PR could not be read ({what})",
                needs,
            )
        missing = _missing(labels, gate)
        if missing is None and instance != gate and instance not in passed_gates(labels):
            missing = label  # an environment's row: another environment's pass is not its own
        if missing is not None:
            return Withheld(
                f"{stays}: the change claims the {instance} gate, and {branch}'s merged {what} "
                f"does not carry {missing}",
                needs,
            )
        return None

    def _row_gate(self, row: Row, owner: str | None, home: str | None) -> str | None:
        """The post-merge gate instance that holds *row*, or None. Judged as the run's own
        exit judges it (`SpecVerification.gate`), from the spec *home* names as *owner*'s
        root held it at the merge, so no later edit on the placement branch moves a gate.
        A spec that names no post-merge gate never frees a row its strategy's manifest
        gates: the row keeps that gate, as it does when the root held no such spec. Raises
        `_GateUnknownError` when the gate cannot be told, which must never read as ungated."""
        from fr.gates import is_instance
        from fr.verification.model import RESERVED, StrategyError
        from fr.verification.resolve import resolve_strategy
        from fr.verification.rows import SpecVerification, load_remap
        from fr.verification.spec_section import SectionError, parse_section

        if self._remap is None:
            self._remap = load_remap(self.root)
        remap, problem = self._remap
        if problem is not None:
            raise _GateUnknownError(f"which gate holds it cannot be told ({problem})")
        text = self._spec(owner, home) if owner and home else None
        try:
            section = parse_section(text) if text is not None else None
        except SectionError as e:
            raise _GateUnknownError(
                "which gate holds it cannot be told, its spec's `## Verification` cannot be "
                f"read ({e})"
            ) from e
        found = SpecVerification(self.root, section, remap=remap)
        if section is not None and found.strategy(row) is None:
            # the run then takes its shape's default: the gate line holds the row whatever
            # that is, and a default a post-merge gate holds gates it by itself
            assert owner is not None and home is not None
            if section.gate is not None and is_instance(section.gate):
                return section.gate
            for default in self._shape_defaults(owner, home):
                held = SpecVerification(self.root, section, default, remap).gate(row)
                if is_instance(held):
                    return held
            return None
        strategy = found.strategy(row)
        own = "none"
        if strategy is not None and strategy != RESERVED:
            try:
                own = resolve_strategy(strategy, self.root).gate
            except StrategyError as e:
                raise _GateUnknownError(f"its strategy {strategy} cannot be resolved ({e})") from e
        return next((g for g in (found.gate(row), own) if is_instance(g)), None)

    def _shape_defaults(self, owner: str, home: str) -> list[str]:
        """The default strategies of the workflow shapes *owner*'s runs of spec *home* took."""
        from fr.workflow.model import WorkflowError
        from fr.workflow.resolve import resolve_workflow

        feature = self.view.get(owner)
        if feature is None:
            return []
        runs = self._runs_of(home, feature) if _synthetic(feature) else (feature,)
        out: list[str] = []
        for run in runs:
            for shape in sorted(self._cursors(run).get(home, ())):
                try:
                    default = resolve_workflow(shape, self.root).verification
                except (WorkflowError, OSError) as e:
                    raise _GateUnknownError(
                        f"which gate holds it cannot be told, its run's shape {shape} cannot "
                        f"be read ({e})"
                    ) from e
                if default is not None and default not in out:
                    out.append(default)
        return out

    def _at_merge(self, feature: MergedFeature, sub: str) -> dict[str, str]:
        """*feature*'s files below *sub* as the placement branch held them at its merge."""
        from fr.artifacts.view import ViewUnreachable
        from fr.placement.merged import files_at, frozen_commit

        if feature.feature not in self.frozen:
            self.frozen[feature.feature] = frozen_commit(feature, self.placement, self.root)[0]
        commit = self.frozen[feature.feature]
        if commit is None:
            return {}
        try:
            return files_at(feature.root, self.placement, commit, sub)
        except ViewUnreachable as e:
            raise _fold_error(f"{feature.feature}'s merged {sub} cannot be read: {e}") from e

    def _spec(self, owner: str, home: str) -> str | None:
        feature = self.view.get(owner)
        if feature is None:
            return None
        for kind in ("spec", "spec-archived"):
            for path, text in sorted(self._at_merge(feature, KIND_DIRS[kind]).items()):
                if fragment_slug_for_spec(path) == home:
                    return text
        return None

    def _runs_of(self, slug: str, moved: MergedFeature) -> tuple[MergedFeature, ...]:
        """The features whose run cursor, as it merged, emitted the spec *slug*, among those
        merged no later than *moved*, the feature the move made of that spec. Judged by
        merge order, never by a `merged.yaml` record: a close-out appends one, and anyone
        who can push the placement branch can write one. A feature merged later is none of
        them: its run could name any spec, and would vouch for rows it does not own."""
        return tuple(
            f
            for f in self.view.features
            if f.branch
            and not _synthetic(f)
            and f.position <= moved.position
            and slug in self._cursors(f)
        )

    def _cursors(self, feature: MergedFeature) -> dict[str, set[str]]:
        """Spec slug -> the workflow shapes of *feature*'s runs that emitted it, at its merge."""
        if feature.feature not in self._runs:
            found: dict[str, set[str]] = {}
            for kind in ("run", "run-archived"):
                for path, text in self._at_merge(feature, KIND_DIRS[kind]).items():
                    if path.endswith(".yaml") and ".records/" not in path:
                        shape, slugs = _emitted_specs(text)
                        for s in slugs:
                            found.setdefault(s, set()).update({shape} if shape else ())
            self._runs[feature.feature] = found
        return self._runs[feature.feature]


class _GateUnknownError(Exception):
    """Which gate holds a row cannot be told: its change does not count."""


def _synthetic(feature: MergedFeature) -> bool:
    """A feature the move made for artifacts no run names: its branch never existed."""
    from fr.placement.move import MOVED

    return (feature.branch or "").startswith(f"{MOVED}/")


def _emitted_specs(text: str) -> tuple[str | None, set[str]]:
    """(the workflow shape, the slugs of the specs its steps emitted) of a run cursor of any
    version. From one that does not parse, every spec its text names: a possible owner that
    went unread would leave the others looking like the only one."""
    import re

    import yaml

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError, ValueError, RecursionError:
        return None, set(re.findall(r"([\w.-]+)-design\.md", text))
    if not isinstance(data, dict):
        return None, set()
    steps = data.get("steps")
    records = steps.values() if isinstance(steps, dict) else ()
    emitted = [r.get("emitted") for r in records if isinstance(r, dict)]
    specs = [e.get("spec") for e in emitted if isinstance(e, dict)]
    shape = data.get("workflow")
    return (
        shape.partition("@")[0] if isinstance(shape, str) else None,
        {fragment_slug_for_spec(s) for s in specs if isinstance(s, str)},
    )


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


__all__ = ["UNSET", "Admission", "Position", "Withheld", "read_ledgers"]
