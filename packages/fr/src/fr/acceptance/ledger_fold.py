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
  A row the move to quiet filed under
  `moved/<slug>`, a branch that never existed, is owned by the PR of the one run the move
  carried whose cursor emitted that spec; with none, or several, it never counts.
- **Awaiting.** The label is what passing the gate adds, so a check that wanted it first
  could never pass. A row whose changes wait for one label alone is folded a second time as
  if the PR carried it, and that reading is kept beside the fold (`Effective.awaiting`),
  never in the matrix: only that gate's own check reads it (`fr.ops.holds.gated_rows`).
- **Rows.** A ledger root holds amendments only. A ledger fragment that defines rows is
  dropped whole with a notice, as an unreadable ledger root is reported: the `fr` branch is
  unreviewed, so its rows never enter the matrix, and a duplicate id cannot break the fold.

Pure of the CLI. A git failure reading a ledger is a `FoldError`, never an empty ledger.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from fr.acceptance.fragment import (
    FRAGMENTS_DIR,
    LEGACY_FEATURE,
    Amendment,
    Fragment,
    SetStatus,
    fragment_slug_for_spec,
    parse_fragment,
)
from fr.acceptance.model import AcceptanceError, Row

if TYPE_CHECKING:
    from fr.artifacts.paths import ArtifactSpace
    from fr.placement.merged import MergedFeature, MergedPrs, MergedView
    from fr.placement.refhistory import Commit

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


def _is_direct(name: str, base: str) -> bool:
    """Whether the path *name* is a fragment directly in the directory *base*."""
    return name.endswith(".yaml") and "/" not in name.removeprefix(base)


@dataclass(frozen=True)
class _Held:
    """One ledger root that holds files below the fragment directory."""

    feature: MergedFeature
    top: Path
    tip: str
    rel: str
    listed: list[str]
    shown: list[tuple[Commit, list[str]]]
    """The commits that changed that directory, oldest first, and the files each names."""
    plain: re.Pattern[str]
    """The names git prints as they are in this repository (`_plain`)."""

    def names(self, frag_rel: str) -> list[str]:
        return [n for n in self.listed if _is_direct(n, f"{self.rel}/{frag_rel}/")]

    def touched(self, frag_rel: str) -> dict[str, list[int]]:
        """Fragment -> the indexes in `shown` of the commits that changed it. A name git
        prints quoted is in none: its amendments count from the last commit."""
        names = {n for n in self.names(frag_rel) if self.plain.fullmatch(n)}
        out: dict[str, list[int]] = {}
        for i, (_, changed) in enumerate(self.shown):
            for name in changed:
                if name in names:
                    out.setdefault(name, []).append(i)
        return out

    def wants(self, frag_rel: str) -> list[tuple[str, str]]:
        """Every `(commit, path)` whose text the fold compares."""
        return [(self.tip, n) for n in self.names(frag_rel)] + [
            (self.shown[i][0].sha, name)
            for name, idxs in self.touched(frag_rel).items()
            for i in idxs
        ]


def _plain(top: Path) -> re.Pattern[str]:
    """A path that `git log` in *top* prints as it is, on one line: not one with a quote, a
    backslash or a control character, nor, unless `core.quotePath` is off, one outside ASCII."""
    from fr.placement.merged import _Git

    quoted = _Git(top).out("config", "--type=bool", "--get", "core.quotePath") != "false"
    return re.compile(r"[ !#-\[\]-~]+" if quoted else r"[^\x00-\x1f\x7f\"\\\x85\u2028\u2029]+")


def read_ledgers(
    root: Path,
    space: ArtifactSpace,
    view: MergedView,
    *,
    repo: str | None = None,
    slugs: Mapping[str, frozenset[str]] | None = None,
    holds_spec: Callable[[str, str], bool] = lambda _feature, _slug: False,
    ahead: Callable[[set[str]], None] = lambda _features: None,
) -> tuple[dict[str, Fragment], dict[tuple[str, int], Position], list[str]]:
    """(key -> ledger fragment, (key, index) -> position, notices) for every merged feature
    of *view*. Keys are `ledger/<feature-id>/<fragment path>`.

    The `fr` branch is unreviewed, so one bad ledger file never breaks the fold: a
    fragment that does not parse, defines rows, names another `repo:` than *repo* (the
    frozen fragments' identity, when known) or a feature its owner's frozen root does not
    hold (*slugs*: feature id -> the fragment slugs of its frozen root; a feature with none
    is not judged; *holds_spec*: whether that root holds the spec of a slug, whose rows may
    sit in another fragment such as `legacy.yaml`; *ahead*: told, before the first such
    question, the features with a ledger) is dropped whole with a notice, and so is
    any other file below the fragment directory (nested, or not `.yaml`)."""
    from fr.artifacts.paths import LEDGER_DIR, ledger_root
    from fr.artifacts.view import ViewUnreachable, _cat_each, _ls_each
    from fr.placement.merged import _Git, _rel, pushed_refs
    from fr.placement.refhistory import history as history_of

    fragments: dict[str, Fragment] = {}
    intro: dict[tuple[str, int], Position] = {}
    notices: list[str] = []

    def drop(key: str, why: str) -> None:
        notices.append(f"{key}: {why}")

    # Git is asked once for every ledger root, never once for each (gh#2024): where they are,
    # what each holds, the commits that changed it, then every text.
    frag_rel = FRAGMENTS_DIR.as_posix()
    pushed = pushed_refs([f.root for f in view.features], space.placement)
    tips_of = {at: _Git(at[0]).commit(at[1]) for at in set(pushed.values()) if at}
    roots: list[tuple[MergedFeature, Path, str, str]] = []  # feature, repository, tip, its root
    for feature in view.features:
        found = pushed[feature.root]
        if found is None:  # a failed read, never an empty ledger (l-errors-r10)
            raise _fold_error(
                f"{feature.feature}'s ledger root cannot be read: git names no pushed ref of "
                f"the {space.placement} placement branch for {feature.root}"
            )
        top, ref = found
        tip = tips_of[found]
        if tip is None:
            raise _fold_error(
                f"{feature.feature}'s ledger root cannot be read: {ref} names no commit in "
                f"{top} (fetch it: `git fetch origin`)"
            )
        roots.append((feature, top, tip, _rel(ledger_root(space, feature.feature), top)))
    held: list[_Held] = []
    plain = {top: _plain(top) for top in {top for _, top, _, _ in roots}}
    texts: dict[Path, dict[tuple[str, str], str]] = {}
    try:
        listings = {
            top: _ls_each(top, [(tip, rel, frag_rel) for _, at, tip, rel in roots if at == top])
            for top in {top for _, top, _, _ in roots}
        }
        for feature, top, tip, rel in roots:
            listed = listings[top][tip, rel, frag_rel]
            if isinstance(listed, ViewUnreachable):
                raise _fold_error(
                    f"{feature.feature}'s ledger root cannot be read: {listed}"
                ) from listed
            if listed:
                parent, _, entry = rel.rpartition("/")
                shown = list(history_of(top, tip).shown(parent, entry, frag_rel))
                held.append(_Held(feature, top, tip, rel, listed, shown[::-1], plain[top]))
        for top in {h.top for h in held}:
            here = [h for h in held if h.top == top]
            texts[top] = _cat_each(top, [want for h in here for want in h.wants(frag_rel)])
    except ViewUnreachable as e:
        raise _fold_error(f"the merged features' ledger roots cannot be read: {e}") from e

    ahead({h.feature.feature for h in held})
    times = _history(root, view.ref) if view.ref is not None and any(texts.values()) else []
    for h in held:
        feature, rel = h.feature, h.rel
        names = h.names(frag_rel)
        for other in sorted(set(h.listed) - set(names)):
            drop(
                f"{LEDGER_DIR}/{feature.feature}/{other.removeprefix(f'{rel}/')}",
                f"not read: a ledger root's fragments are {frag_rel}/*.yaml, directly",
            )
        commits = [(c.sha, c.when) for c, _ in h.shown]
        touched = h.touched(frag_rel)
        read = texts[h.top]
        versions = {
            (name, i): read[commits[i][0], name]
            for name, idxs in touched.items()
            for i in idxs
            if (commits[i][0], name) in read
        }
        tips = {name: read[h.tip, name] for name in names if (h.tip, name) in read}
        for name in sorted(tips):
            key = f"{LEDGER_DIR}/{feature.feature}/{name.removeprefix(f'{rel}/')}"
            try:
                frag = parse_fragment(tips[name], source=key)
            except AcceptanceError as e:
                drop(key, f"not read: {e}")
                continue
            own = (slugs or {}).get(feature.feature) or frozenset()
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
                pos = _position(times, ct, feature.position)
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
    """(feature id, directory below its root) -> its files there as it merged."""
    _defaults: dict[str, str | None] = field(default_factory=dict)
    """Workflow shape -> its default strategy, each resolved once."""
    _births: dict[str, list[str]] | None = None
    _roots: dict[str, list[str]] | None = None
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
                result = (pr.labels, f"PR #{pr.number}")
        self._labels[feature.feature] = result
        return result

    def holds_spec(self, fid: str, slug: str) -> bool:
        """Whether *fid*'s root held the spec *slug* as it merged: `fr.placement.ledger.target`
        writes a ledger fragment under a spec's slug too."""
        try:
            return self._spec(fid, slug) is not None
        except _GateUnknownError:
            return False

    def judges(self, path: str, is_merged: bool) -> bool:
        """Whether the amendment at *path* was recorded after its feature merged: every one in
        a ledger root, and one this branch still adds to its own merged (so frozen) root."""
        if path.startswith("ledger/"):
            return is_merged
        return not is_merged and self.view.get(path.split("/")[1]) is not None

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
        in_ledger = path.startswith("ledger/")
        if not (clears or moves_verify or (walk is not None and not in_ledger)):
            return None
        stays = f"{path}: row {before.id} stays as it was"
        try:
            instance = self._row_gate(before, owner, home)
        except _GateUnknownError as e:
            return f"{stays}: {e}, so the change does not count"
        if instance is None:
            return None
        if not in_ledger:
            return (
                f"{stays}: the {instance} gate holds it, and {path.split('/')[1]} has merged, so "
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
        fid = path.split("/")[1]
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
        if _synthetic(feature):
            slug = home if source == owner and home else (feature.branch or "").partition("/")[2]
            try:
                feature = self._moved_owner(slug)
            except _GateUnknownError as e:
                return (
                    f"{stays}: {feature.branch} is no branch of the product (the move to this "
                    f"placement made it), and the PR that would carry the {instance} label "
                    f"cannot be told: {e}"
                )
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
        if feature.branch:
            self.claims.setdefault(before.id, set()).add(needs)
            checks = frozenset(
                f for f in amenders - {owner} if self._gated_by(f, instance, before, owner, home)
            )
            voice = self.voices.setdefault((before.id, needs), (owner or fid, checks, {}))
            voice[2].setdefault(source, Path(path).stem)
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
        `_GateUnknownError` when the gate cannot be told, a spec no merged root holds
        included: unknown must never read as ungated."""
        found, missing = self._specs(row, owner, home)
        if missing:
            raise _GateUnknownError(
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
        except _GateUnknownError:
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

    def _spec_roots(self) -> dict[str, list[str]]:
        """Spec slug -> the feature ids whose roots hold it at the pushed placement tip: where
        to look, never what it says (`_spec` reads each as it merged)."""
        from fr.artifacts.view import ViewUnreachable, _ls, _prefixes
        from fr.placement.merged import _rel, pushed_ref

        if self._roots is None:
            self._roots = {}
            root = self.view.features[0].root
            pushed = pushed_ref(root, self.placement)
            if pushed is None:
                raise _GateUnknownError("the merged features' specs cannot be read")
            top, ref = pushed
            base = Path(_rel(root, top)).parent.as_posix()
            dirs = tuple(f"{d}/" for k in ("spec", "spec-archived") for d in _prefixes(k))
            try:
                names = _ls(top, ref, base)
            except ViewUnreachable as e:
                raise _GateUnknownError(f"the merged features' specs cannot be read ({e})") from e
            for name in names:
                fid, _, rel = name.removeprefix(f"{base}/").partition("/")
                if rel.startswith(dirs) and rel.endswith(".md"):
                    self._roots.setdefault(fragment_slug_for_spec(rel), []).append(fid)
        return self._roots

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
            raise _GateUnknownError(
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
                raise _GateUnknownError(f"which gate holds it cannot be told ({problem})")
            try:
                own = resolve_strategy(strategy, self.root).gate
            except StrategyError as e:
                raise _GateUnknownError(f"its strategy {strategy} cannot be resolved ({e})") from e
            default = strategy if named is None else None
            held = SpecVerification(self.root, section, default, remap).gate(row)
            for gate in (held, own):
                if is_instance(gate):
                    return gate
        return None

    def _shape_defaults(self, owner: str, home: str) -> list[str]:
        """The default strategies of the workflow shapes *owner*'s runs of spec *home* took:
        none when no run emitted it. A run or a shape that cannot be read is an unknown gate,
        and a default this checkout cannot install still counts: a run drops one it cannot
        carry out, and dropping it here would drop its gate."""
        from fr.verification.model import StrategyError
        from fr.verification.resolve import resolve_strategy
        from fr.workflow.model import WorkflowError
        from fr.workflow.resolve import resolve_workflow

        feature = self.view.get(owner)
        if feature is None:
            return []
        texts = (
            [text for cursors in self._moved().values() for text in cursors]
            if _synthetic(feature)
            else self._cursors(feature)
        )
        out: list[str] = []
        for text in texts:
            shape, slugs = _emitted_specs(text)
            if home not in slugs:
                continue
            try:
                if shape is None:
                    raise WorkflowError("its run names no workflow")
                if shape not in self._defaults:
                    default = resolve_workflow(shape, self.root).verification
                    if default is not None:
                        resolve_strategy(default, self.root)
                    self._defaults[shape] = default
            except (WorkflowError, StrategyError, OSError) as e:
                raise _GateUnknownError(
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
        from fr.artifacts.paths import LEDGER_DIR

        fids: set[str] = set()
        changed: set[str] = set()
        rows: dict[str, tuple[str, str, Row]] = {}
        for key, frag in fragments.items():
            space_dir, fid = key.split("/")[:2]
            if space_dir == LEDGER_DIR:
                fids.add(fid)
                changed |= {a.row for a in frag.amendments}
            else:
                rows |= {row.id: (fid, frag.feature, row) for row in frag.rows}
        for path, text in working.items():
            if self.judges(path, False):
                with suppress(AcceptanceError):  # refused where it is folded
                    fids.add(path.split("/")[1])
                    changed |= {a.row for a in parse_fragment(text, source=path).amendments}
        if not changed:
            return
        slugs: set[str] = set()
        for fid, home, row in (rows[rid] for rid in changed if rid in rows):
            fids.add(fid)
            slugs |= {home, *(s for o in row.origin if (s := cited_spec(o)))}
        try:
            fids |= {fid for slug in slugs for fid in self._spec_roots().get(slug, ())}
        except _GateUnknownError:
            self._roots = None  # asked again, and refused, by the row that needs it
        self.read_ahead(fids)

    def read_ahead(self, fids: set[str]) -> None:
        """Read together the specs and the run cursors of the features *fids* as they merged
        (gh#2024: one gated row must not cost a git call). Only saves calls: what cannot be
        read here is read again, and refused, where it is needed."""
        from fr.artifacts.view import _prefixes
        from fr.placement.merged import files_at_each

        wants = {
            (fid, prefix): (feature.root, commit, prefix)
            for feature in self.view.features
            if (fid := feature.feature) in fids and (commit := self.frozen.get(fid))
            for kind in ("spec", "spec-archived", "run", "run-archived")
            for prefix in _prefixes(kind)
            if (fid, prefix) not in self._read
        }
        got = files_at_each(wants.values(), self.placement)
        for at, want in wants.items():
            files = got[want]
            if isinstance(files, dict):
                self._read[at] = files

    def _at_merge(self, feature: MergedFeature, kind: str) -> dict[str, str]:
        """*feature*'s files of *kind* as the placement branch held them at its merge."""
        from fr.artifacts.view import ViewUnreachable, _prefixes
        from fr.placement.merged import files_at, frozen_commit

        if feature.feature not in self.frozen:
            self.frozen[feature.feature] = frozen_commit(feature, self.placement, self.root)[0]
        commit = self.frozen[feature.feature]
        if commit is None:
            raise _GateUnknownError(f"{feature.feature} cannot be read as it merged")
        found: dict[str, str] = {}
        try:
            for prefix in _prefixes(kind):
                at = (feature.feature, prefix)
                if at not in self._read:
                    self._read[at] = files_at(feature.root, self.placement, commit, prefix)
                for path, text in self._read[at].items():
                    found.setdefault(path, text)
            return found
        except ViewUnreachable as e:
            raise _fold_error(f"{feature.feature}'s merged {kind} cannot be read: {e}") from e

    def _spec(self, owner: str, home: str) -> str | None:
        feature = self.view.get(owner)
        if feature is None:
            return None
        for kind in ("spec", "spec-archived"):
            for path, text in sorted(self._at_merge(feature, kind).items()):
                if fragment_slug_for_spec(path) == home:
                    return text
        return None

    def _cursors(self, feature: MergedFeature) -> list[str]:
        """The texts of *feature*'s run cursors, live and archived, as they merged."""
        return [
            text
            for kind in ("run", "run-archived")
            for path, text in self._at_merge(feature, kind).items()
            if path.endswith(".yaml") and ".records/" not in path
        ]

    def _moved(self) -> dict[str, list[str]]:
        """Feature id -> its run cursors, for every root the move made, as it made them
        (`fr.placement.merged.moved_cursors`)."""
        from fr.artifacts.view import ViewUnreachable
        from fr.placement.merged import moved_cursors

        if self._births is None:
            try:
                found = moved_cursors(self.view.features[0].root, self.placement)
            except ViewUnreachable as e:
                raise _GateUnknownError(f"the runs the move carried cannot be read ({e})") from e
            self._births = {fid: list(texts.values()) for fid, texts in found.items()}
        return self._births

    def _moved_owner(self, slug: str) -> MergedFeature:
        """The one feature whose run, as the move carried it, emitted the spec *slug*: its PR
        carries the gate of a row the move filed under `moved/<slug>`. Judged by what the move
        wrote, never by merge order (a spec often merged before the run that built it) and
        never by a record written since. With none, or several, whose label counts cannot be
        told."""
        owners = sorted(
            fid
            for fid, texts in self._moved().items()
            if any(slug in _emitted_specs(text)[1] for text in texts)
        )
        if len(owners) != 1:
            raise _GateUnknownError(
                f"several runs emitted spec {slug} ({', '.join(owners)})"
                if owners
                else f"no run the move carried emitted spec {slug}"
            )
        feature = self.view.get(owners[0])
        if feature is None or not feature.branch or _synthetic(feature):
            raise _GateUnknownError(f"{owners[0]}, whose run emitted spec {slug}, is not merged")
        return feature


class _GateUnknownError(Exception):
    """Which gate holds a row cannot be told: its change does not count."""


def cited_spec(origin: str) -> str | None:
    """The fragment slug of the spec *origin* names, in its logical form or an old path one;
    None when it names something else."""
    from fr.acceptance.logical import is_logical, parse_logical, spec_slug

    if is_logical(origin):
        ref = parse_logical(origin)
        return spec_slug(ref.slug) if ref.kind == "spec" else None
    path = PurePosixPath(origin.partition(":")[2].partition("#")[0])
    return fragment_slug_for_spec(path.name) if path.parent.name == "specs" else None


def _synthetic(feature: MergedFeature) -> bool:
    """A feature the move made for artifacts no run names: its branch never existed."""
    from fr.placement.move import MOVED

    return (feature.branch or "").startswith(f"{MOVED}/")


def _emitted_specs(text: str) -> tuple[str | None, set[str]]:
    """(the workflow shape, the slugs of the specs its steps emitted) of a run cursor of any
    version. One that is no cursor raises `_GateUnknownError`: a possible owner that went
    unread would leave the others looking like the only one."""
    import yaml

    try:
        data = yaml.safe_load(text)
        steps = data["steps"]
        emitted = [record.get("emitted") for record in steps.values()]
        specs = [e.get("spec") for e in emitted if e is not None]
    except (
        yaml.YAMLError, ValueError, LookupError, AttributeError, TypeError, RecursionError,
    ) as e:  # fmt: skip
        raise _GateUnknownError(f"a run cursor cannot be read ({type(e).__name__}: {e})") from e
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


__all__ = ["UNSET", "Admission", "Position", "read_ledgers"]
