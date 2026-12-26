"""The ledgers in the fold (spec 2026-12-03-metadata-off-product-branch R6, §B).

A merged feature's status changes recorded after its merge live in its `after-merge/`
directory on the placement branch. The fold reads each merged feature's ledger fragments at the
placement branch's PUSHED tip (an unpushed ledger commit never counts) and applies their
amendments after the feature's frozen ones:

- **Order.** Each amendment is placed by the `fr` commit that added it: after every frozen
  amendment of a feature merged at or before that commit's time, before those of a feature
  merged later, and among ledger amendments in commit order. A ledger amendment's `base`
  was computed against exactly that state, so R17's base rule holds for it as on `repo`.
- **The gate condition.** The gate is judged from the row BEFORE the amendment, as the
  specs the row cites declare it (`fr.verification`'s order: its `gate:`
  lines, the repo's remap, the strategy's own), read FROZEN at the merge; the strategy's
  own gate when none of them names a post-merge gate. On a row a post-merge
  gate holds, a ledger amendment that leaves a debt status (to `walked`, `manual`, `ci`, any
  status outside `DEBT_STATUSES`) or retires the row
  counts only when the merged PR that owns the row carries every passed label of that gate
  (`Admission`); one that changes the row's `verify` never counts, nor one that says
  `walked` where no passing walk counts; and a row whose strategy
  does not resolve is treated as gated. The forge label is the gate ledger, and the `fr`
  branch, which has no review, cannot pass a gate by itself. Otherwise the row keeps its
  status and the fold says which row and which label; the amendment still takes its revision
  number, so no `base` depends on a label, and an issue it links is linked.
  A row is owned by the PR of its
  feature's branch; in a feature that names none, or whose spec another feature delivered, it
  never counts (`Layout.owner_of_row`).
- **Awaiting.** The label is what passing the gate adds, so a check that wanted it first
  could never pass. A row whose changes wait for one label alone is folded a second time as
  if the PR carried it, and that reading is kept beside the fold (`Effective.awaiting`),
  never in the matrix: only that gate's own check reads it (`fr.ops.holds.gated_rows`).
- **Rows.** An `after-merge/` directory holds amendments only. A ledger fragment that defines rows
  is dropped whole with a notice, as an unreadable `after-merge/` directory is reported: the `fr`
  branch is unreviewed, so its rows never enter the matrix, and a duplicate id cannot break the
  fold.

Pure of the CLI. A git failure reading a ledger is a `FoldError`, never an empty ledger.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from fr.acceptance.fragment import (
    LEGACY_FEATURE,
    Amendment,
    Fragment,
    SetStatus,
    fragment_slug_for_spec,
    parse_fragment,
)
from fr.acceptance.model import AcceptanceError, Row
from fr.artifacts.layout import (
    AsMerged,
    Layout,
    RowUnknownError,
    Version,
    Want,
    emitted_by,
    layout_of,
    spec_slug_of,
)
from fr.artifacts.paths import ArtifactSpace

if TYPE_CHECKING:
    from fr.placement.merged import LabelledPrs, MergedFeature, MergedPr, MergedView

KIND = "acceptance-fragment"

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
    where: ArtifactSpace | Layout,
    view: MergedView,
    *,
    repo: str | None = None,
    slugs: Mapping[str, frozenset[str]] | None = None,
    holds_spec: Callable[[str, str], bool] = lambda _feature, _slug: False,
    ahead: Callable[[set[str]], None] = lambda _features: None,
    dropped: list[str] | None = None,
) -> tuple[dict[str, Fragment], dict[tuple[str, int], Position], list[str], set[str]]:
    """(key -> ledger fragment, (key, index) -> position, notices, the rows that an amendment
    taken out again was about) for every merged feature of *view*. A key is the fragment's name
    in the layout *where* (or the layout of that space).

    The `fr` branch is unreviewed, so one bad ledger file never breaks the fold: a
    fragment that does not parse, defines rows, names another `repo:` than *repo* (the
    frozen fragments' identity, when known) or a feature its owner's frozen root does not
    hold (*slugs*: feature id -> the fragment slugs of its frozen root; a feature with none
    is not judged; *holds_spec*: whether that root holds the spec of a slug, whose rows may
    sit in another fragment such as `legacy.yaml`; *ahead*: told, before the first such
    question, the features with a ledger) is dropped whole with a notice, and so is
    any other file below the fragment directory (nested, or not `.yaml`).

    A ledger only grows, and what was recorded may have put a row back in debt: so an
    amendment that a pushed version held and the fragment read does not is a notice, and its
    row is returned for the fold to count as owed. One whose `base` alone changed is there.
    Each fragment dropped unread is also appended to *dropped*, by its key (R29h)."""
    from fr.artifacts.view import ViewUnreachable

    layout = layout_of(where, root) if isinstance(where, ArtifactSpace) else where
    fragments: dict[str, Fragment] = {}
    intro: dict[tuple[str, int], Position] = {}
    notices: list[str] = []
    lost: set[str] = set()

    def drop(key: str, why: str, *, unread: bool = True) -> None:
        notices.append(f"{key}: {why}")
        if unread and dropped is not None:
            dropped.append(key)

    try:
        recorded = layout.recorded(view.features, KIND)
    except ViewUnreachable as e:
        raise _fold_error(str(e)) from e
    ahead(set(recorded))
    read = view.ref is not None and any(r.texts for r in recorded.values())
    times = _history(root, view.ref) if view.ref is not None and read else []
    for feature in (f for f in view.features if f.feature in recorded):
        held = recorded[feature.feature]
        own = (slugs or {}).get(feature.feature) or frozenset()
        for key, text in held.texts.items():
            try:
                frag = parse_fragment(text, source=key)
            except AcceptanceError as e:
                drop(key, f"not read: {e}")
                continue
            if (repo is not None and frag.repo != repo) or (
                own and frag.feature not in own and not holds_spec(feature.feature, frag.feature)
            ):
                drop(
                    key,
                    f"not read: it names feature {frag.feature} of {frag.repo}, and "
                    f"{feature.feature} holds {', '.join(sorted(own)) or 'no fragment'} of "
                    f"{repo or frag.repo}",
                )
                continue
            if frag.rows:
                drop(
                    key,
                    "an `after-merge/` directory holds amendments only, and this fragment defines "
                    f"rows ({', '.join(r.id for r in frag.rows)}); none of it is read",
                )
                continue
            fragments[key] = frag
            history = [
                (i, _amendments_of(version.texts[key], key))
                for i, version in enumerate(held.versions)
                if key in version.texts
            ]
            for k, amendment in enumerate(frag.amendments):
                nth = frag.amendments[:k].count(amendment)
                at = next((i for i, got in history if got.count(amendment) > nth), None)
                nth_commit = at if at is not None else len(held.versions) - 1
                ct = held.versions[nth_commit].when if held.versions else 0
                pos = _position(times, ct, feature.position)
                intro[(key, k)] = (pos, 1, ct, nth_commit)
        for key in dict.fromkeys(k for version in held.versions for k in version.texts):
            gone = _taken_out(key, held.versions, fragments.get(key), repo)
            if gone:
                drop(
                    key,
                    "an amendment recorded here was changed or taken out later, so each of "
                    f"these rows counts as contested: {', '.join(sorted(gone))}",
                    unread=False,
                )
            lost |= gone
    return fragments, intro, notices, lost


def _taken_out(
    key: str, versions: Sequence[Version], now: Fragment | None, repo: str | None
) -> set[str]:
    """The rows of the amendments that a version of the ledger fragment *key* held and *now*
    does not. A version that was no such fragment never counted."""
    has = Counter(_unbased(a) for a in (now.amendments if now is not None else ()))
    out: set[str] = set()
    for text in dict.fromkeys(v.texts[key] for v in versions if key in v.texts):
        try:
            then = parse_fragment(text, source=key)
        except AcceptanceError:
            continue
        if not then.rows and (repo is None or then.repo == repo):
            had = Counter(_unbased(a) for a in then.amendments)
            out |= {a.row for a, n in had.items() if n > has[a]}
    return out


def _unbased(amendment: Amendment) -> Amendment:
    return amendment.model_copy(update={"base": 0})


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
    layout: Layout
    forge: LabelledPrs | None | _Unset = UNSET
    _labels: dict[str, tuple[tuple[str, ...] | None, str]] = field(default_factory=dict)
    _uncounted: dict[str, tuple[str, ...]] = field(default_factory=dict)
    claims: dict[str, set[tuple[str, str]]] = field(default_factory=dict)
    """Row id -> each `(gate instance, branch)` whose passed label alone withheld a change."""
    voices: dict[tuple[str, tuple[str, str]], tuple[str, frozenset[str], dict[str, str]]] = field(
        default_factory=dict
    )
    """For each row and claim: `Awaiting`'s `owner`, `checked` and `claimants`."""
    assumed: tuple[str, str] | None = None
    """The one such pair to read as passed: what the fold will say once that gate has."""
    taken_back: set[str] = field(default_factory=set)
    """Rows a refused change would have put back in debt: whoever wrote it no longer stands by
    the walk before it, so that walk passes no gate."""
    _read: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    """(feature id, kind) -> its files of that kind as it merged, by name."""
    _defaults: dict[str, str | None] = field(default_factory=dict)
    """Workflow shape -> its default strategy, each resolved once."""
    _roots: Mapping[str, Sequence[str]] | None = None
    _said: AsMerged | None = None
    _remap: tuple[dict[str, str], str | None] | None = None

    def _forge(self) -> tuple[LabelledPrs | None, str]:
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
            # the PR that merged this feature, whatever order the forge lists a reused
            # branch's PRs in; a head two of them share says least
            pr = next(
                (
                    p
                    for same in (
                        lambda p: p.merge_commit == feature.sha,
                        lambda p: p.number == feature.pr,
                        lambda p: p.head is not None and p.head in feature.heads,
                    )
                    for p in prs
                    if same(p)
                ),
                None,
            )
            if pr is None:
                result = (None, why if not prs and why else "the forge shows no merged PR of it")
            elif pr.labels is None:
                result = (None, f"PR #{pr.number}'s labels were not read")
            else:
                result = self._counted(feature.feature, forge, pr, pr.labels)
        self._labels[feature.feature] = result
        return result

    def _counted(
        self, fid: str, forge: LabelledPrs, pr: MergedPr, on: tuple[str, ...]
    ) -> tuple[tuple[str, ...] | None, str]:
        """The labels *on* the merged *pr*, each pass label that does not count as its hold
        (only-operator-approves R8) and kept in `_uncounted`; None, with why, when the count
        cannot be read."""
        from fr.labels import post_merge_passes, without_unvouched_passes

        passes = post_merge_passes(on)
        if not passes:
            return on, f"PR #{pr.number}"
        try:
            counted = forge.vouched_passes(pr)
        except Exception as e:  # a forge failure is "unread", never a crash
            return None, f"whether PR #{pr.number}'s pass labels count was not read: {e}"
        self._uncounted[fid] = tuple(n for n in passes if n not in counted)
        return tuple(without_unvouched_passes(on, counted)), f"PR #{pr.number}"

    def holds_spec(self, fid: str, slug: str) -> bool:
        """Whether *fid*'s root held the spec *slug* as it merged: `fr.placement.ledger.target`
        writes a ledger fragment under a spec's slug too."""
        try:
            return self._spec(fid, slug) is not None
        except RowUnknownError:
            return False

    def defines(self, path: str) -> str | None:
        """The feature whose own fragment, not one recorded after its merge, *path* is."""
        home = self.layout.home_of(path)
        return home.feature if home is not None and not home.after_merge else None

    def judges(self, path: str, is_merged: bool) -> bool:
        """Whether the amendment at *path* was recorded after its feature merged: every one in
        an `after-merge/` directory, and one this branch still adds to its own merged (so frozen)
        root."""
        home = self.layout.home_of(path)
        if home is None or home.after_merge:
            return is_merged
        fid = home.feature
        return not is_merged and self.view.get(fid) is not None and fid not in self.view.unmerged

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
    ) -> str | None:
        """Why the ledger amendment at *path*, taking the row from *before* to *after*, does
        not count, or None when it does. *owner* is the feature id whose fragment defines the
        row and *home* that fragment's slug; *amenders* the feature ids whose frozen fragments
        amend it."""
        from fr.acceptance.model import DEBT_STATUSES

        why = self._why_not(path, amendment, before, after, owner, home, amenders)
        again = isinstance(amendment, SetStatus) and amendment.walk is not None
        if why is None and again and after.status not in DEBT_STATUSES:
            self.taken_back.discard(before.id)  # a walk that counts, since the one taken back
        return why

    def _why_not(
        self,
        path: str,
        amendment: Amendment,
        before: Row,
        after: Row,
        owner: str | None,
        home: str | None,
        amenders: frozenset[str],
    ) -> str | None:
        from fr.acceptance.model import DEBT_STATUSES
        from fr.acceptance.walks import row_walked
        from fr.gates import gate_of
        from fr.labels import passed_gates

        clears = amendment.op == "retire" or (
            after.status != before.status and after.status not in DEBT_STATUSES
        )
        moves_verify = after.verify != before.verify
        walk = amendment.walk if isinstance(amendment, SetStatus) else None
        at = self.layout.home_of(path)
        in_ledger = at is None or at.after_merge
        if not (clears or moves_verify or (walk is not None and not in_ledger)):
            return None
        stays = f"{path}: row {before.id} stays as it was"
        if at is None:  # never read as a change that counts
            return f"{stays}: which feature the change speaks for cannot be told"
        fid = at.feature
        try:
            instance = self._row_gate(before, owner, home)
        except RowUnknownError as e:
            return f"{stays}: {e}, so the change does not count"
        if instance is None:
            return None
        if not in_ledger:
            return (
                f"{stays}: the {instance} gate holds it, and {fid} has merged, so "
                "its root is frozen and no other view reads the change; record it with `fr "
                "acceptance set-status --feature`, which writes the ledger"
            )
        if moves_verify:
            if after.status in DEBT_STATUSES:
                self.taken_back.add(before.id)
            return (
                f"{stays}: the {instance} gate holds it, and a ledger amendment may not change "
                "its strategy"
            )
        if after.status == "walked" and not row_walked(after):
            return (
                f"{stays}: the {instance} gate holds it, and the change says walked with no "
                "passing walk that counts (a link restates a walk that still waits)"
            )
        # the labels of the PR that owns the row: the ledger's own feature only when that
        # feature created the row, or amended it in its frozen fragments and its own spec
        # gates it there (else that feature's gate never checked the row)
        source = fid
        if owner is not None and owner != fid:
            checked = fid in amenders and self._gated_by(fid, instance, before, owner, home)
            source = fid if checked else owner
        feature = self.view.get(source)
        if feature is None:
            return f"{stays}: {source}, whose PR would carry the {instance} label, is not merged"
        spec = home if source == owner and home else None
        try:
            if elsewhere := self._merged.deliverers(source):
                raise RowUnknownError(
                    f"{', '.join(elsewhere)} delivered the spec of {source} (R24)"
                )
            named = self.layout.owner_of_row(source, spec)
            carrier = feature if named == source else self.view.get(named)
            for one in (feature, carrier):
                if one is not None and one.rows_untold:  # and so which pull request is its own
                    raise RowUnknownError(one.rows_untold)
            if carrier is None or (named != source and not carrier.branch):
                raise RowUnknownError(
                    f"{named}, whose run emitted spec {spec or f'of {source}'}, is not merged"
                )
        except RowUnknownError as e:
            return (
                f"{stays}: {feature.branch} is no branch of the product (the move to this "
                f"placement made it), and the PR that would carry the {instance} label "
                f"cannot be told: {e}"
            )
        feature = carrier
        gate = gate_of(instance)
        label = f"gate:{instance}-passed"
        branch = feature.branch or feature.feature
        needs = (instance, branch)
        if needs == self.assumed:
            return None
        labels, what = self._labels_of(feature)
        if labels is None:
            why = f"the label {label} of {branch}'s merged PR could not be read ({what})"
        else:
            missing = _missing(labels, gate)
            if missing is None and instance != gate and instance not in passed_gates(labels):
                missing = label  # an environment's row: another environment's pass is not its own
            if missing is None:
                return None
            why = f"{branch}'s merged {what} does not carry {missing}"
            swapped = _uncounted_pass(missing, self._uncounted.get(feature.feature, ()))
            if swapped is not None:
                label, owed = swapped
                why = (
                    f"{branch}'s merged {what} carries {label}, but it does not count: a login "
                    "with write access must have added it, and one must have written a "
                    f"`fr:gate-pass {owed}` comment there. Pass the gate with its walker or "
                    f"`fr gate pass --gate {owed}`"
                )
        if feature.branch:
            self.claims.setdefault(before.id, set()).add(needs)
            checks = frozenset(
                f for f in amenders - {owner} if self._gated_by(f, instance, before, owner, home)
            )
            voice = self.voices.setdefault((before.id, needs), (owner or fid, checks, {}))
            voice[2].setdefault(source, (self.layout.id_of(path) or ("", ""))[1])
        return f"{stays}: the change claims the {instance} gate, and {why}"

    def _row_gate(self, row: Row, owner: str | None, home: str | None) -> str | None:
        """The post-merge gate instance that holds *row*, or None. Judged as a run's own exit
        judges it (`SpecVerification.gate`), under every spec that gates it: the one *home*
        names, as *owner*'s root held it at the merge, then each other spec the row cites, as
        the root holding it merged, so no later edit on the placement branch moves a gate. A
        spec that names no post-merge gate never frees a row its strategy's manifest gates:
        the row keeps that gate. One gate answers, the first found, and the row's own PR
        carries its label whichever spec declares it: that spec's gate may have passed before
        the row existed, so its label vouches for no check of the row. Raises
        `RowUnknownError` when the gate cannot be told, a spec no merged root holds
        included: unknown must never read as ungated."""
        found, missing = self._specs(row, owner, home)
        if missing:
            raise RowUnknownError(
                "which gate holds it cannot be told, no merged feature's root holds its spec "
                + " or spec ".join(missing)
            )
        unread: list[tuple[str, str, str | None]] = [(owner or "", home or "", None)]
        for held_by, slug, text in found or unread:
            gate = self._gate_under(row, held_by, slug, text)
            if gate is not None:
                return gate
        return None

    def _gated_by(
        self, fid: str, instance: str, row: Row, owner: str | None, home: str | None
    ) -> bool:
        """Whether a spec *row* cites and *fid*'s root holds gates the row with *instance*; one
        whose gate cannot be told does not."""
        try:
            return any(
                held_by == fid and self._gate_under(row, held_by, slug, text) == instance
                for held_by, slug, text in self._specs(row, owner, home)[0]
            )
        except RowUnknownError:
            return False

    def _specs(
        self, row: Row, owner: str | None, home: str | None
    ) -> tuple[list[tuple[str, str, str]], list[str]]:
        """(`(feature id, spec slug, the spec's text as that feature merged)` for the spec
        *home* names and each other this repo's *row* cites, the cited slugs no merged root
        holds)."""
        slugs = [home] if home else []
        slugs += [s for o in row.origin if (s := cited_spec(o)) and s != home]
        found: list[tuple[str, str, str]] = []
        missing: list[str] = []
        for slug in dict.fromkeys(slugs):
            at = len(found)
            text = self._spec(owner, slug) if owner else None
            if owner and text is not None:
                found.append((owner, slug, text))
                continue
            for fid in self._spec_roots().get(slug, ()):
                text = self._spec(fid, slug)
                if text is not None:
                    found.append((fid, slug, text))
            if len(found) == at and slug != LEGACY_FEATURE:
                missing.append(slug)
        return found, missing

    @property
    def _merged(self) -> AsMerged:
        if self._said is None:
            self._said = self.layout.as_merged(self.view)
        return self._said

    def _spec_roots(self) -> Mapping[str, Sequence[str]]:
        """Spec slug -> the feature ids whose roots hold it: where to look, never what it says
        (`_spec` reads each as it merged)."""
        from fr.artifacts.view import ViewUnreachable

        if self._roots is None:
            try:
                self._roots = self._merged.roots()
            except ViewUnreachable as e:
                raise RowUnknownError(f"the merged features' specs cannot be read ({e})") from e
        return self._roots

    def _slugs(self, owner: str, name: str) -> set[str]:
        """Every slug that names the spec *name* of *owner*, by its name or one it had at the
        merge."""
        return {spec_slug_of(n) for n in self._merged.names(owner, name)}

    def _gate_under(self, row: Row, owner: str, home: str, text: str | None) -> str | None:
        """The post-merge gate instance the spec *home* (*text*, held by *owner*'s root) holds
        *row* with, or None."""
        from fr.gates import is_instance
        from fr.verification.model import RESERVED, StrategyError
        from fr.verification.resolve import resolve_strategy
        from fr.verification.rows import SpecVerification, load_remap
        from fr.verification.spec_section import SectionError, parse_section

        try:
            section = parse_section(text) if text is not None else None
        except SectionError as e:
            raise RowUnknownError(
                "which gate holds it cannot be told, its spec's `## Verification` cannot be "
                f"read ({e})"
            ) from e
        line = section.row_gates.get(row.id) if section is not None else None
        if line is not None and is_instance(line):
            return line
        named = SpecVerification(self.root, section).strategy(row)
        strategies: list[str | None] = [named]
        if section is not None and named is None:
            # the run then takes its shape's default: the section's `gate:` holds the row
            # whatever that is, and a default that a post-merge gate holds gates it by itself
            if section.gate is not None and is_instance(section.gate):
                return section.gate
            strategies = [*self._shape_defaults(owner, home)]
        for strategy in strategies:
            if strategy is None or strategy == RESERVED:
                continue
            if self._remap is None:
                self._remap = load_remap(self.root)
            remap, problem = self._remap
            if problem is not None:  # it may name this strategy's gate
                raise RowUnknownError(f"which gate holds it cannot be told ({problem})")
            try:
                own = resolve_strategy(strategy, self.root).gate
            except StrategyError as e:
                raise RowUnknownError(f"its strategy {strategy} cannot be resolved ({e})") from e
            default = strategy if named is None else None
            held = SpecVerification(self.root, section, default, remap).gate(row)
            for gate in (held, own):
                if is_instance(gate):
                    return gate
        return None

    def _shape_defaults(self, owner: str, home: str) -> list[str]:
        """The default strategies of the workflow shapes that the runs of spec *home*, held by
        *owner*, took, wherever those runs are: none when no run emitted it. A run or a shape
        that cannot be read is an unknown gate, and a default this checkout cannot install
        still counts: a run drops one it cannot carry out, and dropping it here would drop its
        gate."""
        from fr.verification.model import StrategyError
        from fr.verification.resolve import resolve_strategy
        from fr.workflow.model import WorkflowError
        from fr.workflow.resolve import recorded_workflow

        feature = self.view.get(owner)
        if feature is None:
            return []
        texts = self._cursors(feature)
        names = {home, *self._slugs(owner, home)}
        read = [emitted_by(self.layout, text) for text in texts]
        shapes = [shape for shape, slugs in read if names & slugs]
        shapes += self._merged.shapes_elsewhere(owner)
        out: list[str] = []
        for shape in shapes:
            try:
                if shape is None:
                    raise WorkflowError("its run names no workflow")
                if shape not in self._defaults:
                    default = recorded_workflow(shape, self.root).verification
                    if default is not None:
                        resolve_strategy(default, self.root)
                    self._defaults[shape] = default
            except (WorkflowError, StrategyError, OSError) as e:
                raise RowUnknownError(
                    f"which gate holds it cannot be told, its run's shape {shape} cannot be "
                    f"read ({e})"
                ) from e
            named = self._defaults[shape]
            if named is not None and named not in out:
                out.append(named)
        return out

    def prefetch(self, fragments: Mapping[str, Fragment], working: Mapping[str, str]) -> None:
        """`read_ahead` of what judging the amendments of *fragments* and of the branch's
        *working* fragments may ask for: the features of each root that holds one it judges,
        of the owner of each row that one changes and of the roots holding a spec that row
        cites."""
        fids: set[str] = set()
        changed: set[str] = set()
        rows: dict[str, tuple[str, str, Row]] = {}
        for key, frag in fragments.items():
            home = self.layout.home_of(key)
            if home is not None and home.after_merge:
                fids.add(home.feature)
                changed |= {a.row for a in frag.amendments}
            elif home is not None:
                rows |= {row.id: (home.feature, frag.feature, row) for row in frag.rows}
        for path, text in working.items():
            fid = self.defines(path)
            if fid is not None and self.judges(path, False):
                with suppress(AcceptanceError):  # refused where it is folded
                    fids.add(fid)
                    changed |= {a.row for a in parse_fragment(text, source=path).amendments}
        if not changed:
            return
        slugs: set[str] = set()
        for holder, slug, row in (rows[rid] for rid in changed if rid in rows):
            fids.add(holder)
            slugs |= {slug, *(s for o in row.origin if (s := cited_spec(o)))}
        try:
            fids |= {f for slug in slugs for f in self._spec_roots().get(slug, ())}
        except RowUnknownError:
            self._roots = None  # asked again, and refused, by the row that needs it
        self.read_ahead(fids)

    def read_ahead(self, fids: set[str]) -> None:
        """Read together the specs and the run cursors of the features *fids* as they merged
        (gh#2024: one gated row must not cost a git call). Only saves calls: what cannot be
        read here is read again, and refused, where it is needed."""
        from fr.artifacts.view import ViewUnreachable

        asked = [f for f in self.view.features if f.feature in fids]
        wants: dict[tuple[str, str], Want] = {}
        for kind in ("spec", "spec-archived", "run", "run-archived"):
            with suppress(ViewUnreachable):
                for fid, (commit, _) in self.layout.frozen_commits(asked, kind).items():
                    if commit and (fid, kind) not in self._read:
                        wants[fid, kind] = (fid, commit, kind)
        got = self.layout.files(wants.values())
        for at, want in wants.items():
            files = got[want]
            if isinstance(files, dict):
                self._read[at] = files

    def _at_merge(self, feature: MergedFeature, kind: str) -> dict[str, str]:
        """*feature*'s files of *kind* as the placement branch held them at its merge."""
        at = (feature.feature, kind)
        if at not in self._read:
            commit = self.layout.frozen_commit(feature, kind)[0]
            if commit is None:
                raise RowUnknownError(f"{feature.feature} cannot be read as it merged")
            want = (feature.feature, commit, kind)
            files = self.layout.files([want])[want]
            if not isinstance(files, dict):
                raise _fold_error(
                    f"{feature.feature}'s merged {kind} cannot be read: {files}"
                ) from files
            self._read[at] = files
        return self._read[at]

    def _spec(self, owner: str, home: str) -> str | None:
        feature = self.view.get(owner)
        if feature is None:
            return None
        for kind in ("spec", "spec-archived"):
            for path, text in sorted(self._at_merge(feature, kind).items()):
                found = self.layout.id_of(path)
                if found is not None and home in self._slugs(owner, found[1]):
                    return text
        return None

    def _cursors(self, feature: MergedFeature) -> list[str]:
        """The texts of *feature*'s run cursors, live and archived, as they merged."""
        return [
            text
            for kind in ("run", "run-archived")
            for text in self._at_merge(feature, kind).values()
        ]


def cited_spec(origin: str) -> str | None:
    """The fragment slug of the spec *origin* names, in its logical form or an old path one;
    None when it names something else."""
    from fr.acceptance.logical import is_logical, parse_logical, spec_slug

    if is_logical(origin):
        ref = parse_logical(origin)
        return spec_slug(ref.slug) if ref.kind == "spec" else None
    path = PurePosixPath(origin.partition(":")[2].partition("#")[0])
    return fragment_slug_for_spec(path.name) if path.parent.name == "specs" else None


def _uncounted_pass(missing: str, uncounted: tuple[str, ...]) -> tuple[str, str] | None:
    """The label among *uncounted* that stands for the *missing* passed label, as it is on the
    PR (an old gate name is its new one), and the gate instance it names; None when none does."""
    from fr.gates import read_old_gate

    def instance(label: str) -> str:
        return read_old_gate(label.removeprefix("gate:").removesuffix("-passed"))

    owed = instance(missing)
    return next(((label, owed) for label in uncounted if instance(label) == owed), None)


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
