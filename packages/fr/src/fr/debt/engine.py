"""Compute a `DebtReport` (spec 2026-10-11-debt-engine §A).

Pure core: the repo is read, the forge and the clock are passed in. Nothing
here writes, and nothing here shells out except read-only `git log`.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import yaml

from fr.acceptance.check import _age_key
from fr.acceptance.model import (
    DEBT_STATUSES,
    LISTED_STATUSES,
    AcceptanceError,
    Matrix,
    Row,
    is_debt,
    latest_passing_walk_at,
)
from fr.archive import MergeEvidence, merge_evidence
from fr.artifacts.emitted import emitted_in
from fr.artifacts.layout import Layout, first_name, layout_for, repo_rel
from fr.artifacts.paths import REPO
from fr.artifacts.view import FileProblem, ViewUnreachable, say_skipped
from fr.closeout import PlanSweep, plan_sweep
from fr.config.space import config_space, rel
from fr.debt.model import (
    AcceptanceDebt,
    ArchivablePlan,
    DebtReport,
    DebtRow,
    ManualOpenPlan,
    OwedItem,
    PlanDebt,
    SourceStatus,
    StalePlan,
)
from fr.utc_time import parse_as_utc

DEFAULT_STALE_DAYS = 14
CONFIG_REL = Path(rel("debt"))
OWED_MARKER = re.compile(r"<!--\s*fr-owed:(\S+?)\s*-->")
_CONFIG_KEYS = frozenset({"stale_days"})


class DebtConfigError(ValueError):
    """`.fr/debt.yaml` (or `--stale-days`) could not be honoured."""


class PartialIssuesError(Exception):
    """`owed_issues` raises this when its list may be incomplete (a cap was hit);
    `items` is what it did read, and the report says the source is partial."""

    def __init__(self, items: list[dict[str, Any]], why: str) -> None:
        super().__init__(why)
        self.items = items


class DebtForge(Protocol):
    """What the engine asks of a forge (adapters land in a later phase)."""

    def pr_for_branch(self, branch: str) -> dict[str, Any] | None:
        """`{"state", "url", "mergedAt", "updatedAt"}` or None."""
        ...

    def owed_issues(self) -> list[dict[str, Any]]:
        """Open `fr:owed` / `fr:awaiting-live` issues: `ref`, `title`, `body`, `labels`."""
        ...


def load_stale_days(repo_root: Path, override: int | None) -> int:
    """`--stale-days` over `.fr/debt.yaml` over 14; an unknown key is refused."""
    if override is not None:
        if override < 1:
            raise DebtConfigError("--stale-days must be a positive number of days")
        return override
    from fr.settings import SettingsError

    try:
        text = config_space(repo_root).text(CONFIG_REL.as_posix())
    except SettingsError as e:  # review p1-r4: the placement is unreadable, said as ours
        raise DebtConfigError(f"cannot read {CONFIG_REL}: {e}") from e
    if text is None:
        return DEFAULT_STALE_DAYS
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as e:
        raise DebtConfigError(f"{CONFIG_REL} is not valid YAML: {e}") from e
    if not isinstance(data, dict):
        raise DebtConfigError(f"{CONFIG_REL} must be a mapping")
    unknown = sorted(set(data) - _CONFIG_KEYS)
    if unknown:
        raise DebtConfigError(
            f"{CONFIG_REL}: unknown key(s) {', '.join(unknown)} (known: stale_days)"
        )
    days = data.get("stale_days", DEFAULT_STALE_DAYS)
    if isinstance(days, bool) or not isinstance(days, int) or days < 1:
        raise DebtConfigError(f"{CONFIG_REL}: stale_days must be a positive integer")
    return int(days)


# --- owed folding (R23) -------------------------------------------------------


@dataclass(frozen=True)
class OwedSources:
    """Owed items by source. `journal` is filled by the journal-entry source."""

    journal: Iterable[OwedItem] = field(default_factory=tuple)
    rows: Iterable[OwedItem] = field(default_factory=tuple)
    plans: Iterable[OwedItem] = field(default_factory=tuple)
    issues: Iterable[OwedItem] = field(default_factory=tuple)


OWED_PRECEDENCE: tuple[str, ...] = ("journal", "rows", "plans", "issues")
"""Which source wins a shared key, first first (spec §A: the journal entry or
the row). A new source is one field on `OwedSources` and one name here."""


def fold_owed(sources: OwedSources) -> tuple[OwedItem, ...]:
    """One item per key, the highest-precedence source's, sorted by key."""
    seen: dict[str, OwedItem] = {}
    for name in OWED_PRECEDENCE:
        for item in getattr(sources, name):
            seen.setdefault(item.key, item)
    return tuple(seen[k] for k in sorted(seen))


def _row_owed(matrix: Matrix | None) -> list[OwedItem]:
    if matrix is None:
        return []
    return [
        OwedItem(
            key=f"row:{r.id}",
            source="row",
            title=r.acceptance,
            how=f"walk row {r.id} (fr verification walk), then fr acceptance set-status",
        )
        for r in matrix.rows
        if r.status == "walk-owed"
    ]


def _plan_owed(manual_open: Iterable[ManualOpenPlan]) -> list[OwedItem]:
    return [
        OwedItem(
            key=f"plan:{m.name}#p{n}",
            source="plan",
            title=f"{m.name}: manual phase {n} is not ticked",
            how=f"do phase {n}, tick it, then fr archive {repo_rel('plan', m.name)}",
        )
        for m in manual_open
        for n in m.phases
    ]


def spec_heading_problems(repo_root: Path, *, layout: Layout | None = None) -> list[str]:
    """One line per live spec whose Test Plan heading is a near-miss of `## Test Plan`
    (super-fr#1315): its steps cannot be read, so what they owe is unknown — never
    zero. Archived specs are frozen and not read. Outside `repo`, every feature's live
    specs, read through the view (`ViewUnreachable` when the ref cannot be read)."""
    from fr.spec import find_test_plan_heading, near_miss_message

    out: list[str] = []
    layout = layout if layout is not None else layout_for(repo_root, read_only=True)
    if layout.placement != REPO:
        skipped: list[FileProblem] = []
        specs_read = layout.every("spec", problems=skipped)
        out.extend(p.line() for p in skipped)  # one line each, never dropped unreported
        for fid, texts in sorted(specs_read.items()):
            for name, text in texts.items():
                if not name.endswith(".md") or "/" in name:
                    continue
                heading = find_test_plan_heading(text)
                if heading is not None and not heading.exact:
                    shown = layout.name_of(
                        layout.path("spec", name.removesuffix(".md"), feature=fid)
                    )
                    out.append(near_miss_message(heading, shown))
        return out
    for slug, spec in layout.held("spec").items():
        try:
            heading = find_test_plan_heading(spec.read_text())
        except OSError, ValueError:
            continue
        if heading is not None and not heading.exact:
            out.append(near_miss_message(heading, layout.rel("spec", slug)))
    return out


if TYPE_CHECKING:
    from fr.journal.model import JournalEntry


@dataclass(frozen=True)
class JournalsRead:
    """Every journal of a checkout, parsed once: what a caller reading several things from them
    hands on, so no file is parsed twice in one run. Under `repo` a key is the journal's path;
    outside it, its name in the placement's layout, read from the pushed branch."""

    entries: dict[Path, list[JournalEntry]]
    unreadable: tuple[str, ...]
    ids: Mapping[Path, tuple[str, str]] = field(default_factory=dict)
    """Key -> (kind, slug): which journal it is, by the name fr's records call it
    (`first_name`)."""
    features: Mapping[Path, str] = field(default_factory=dict)
    """Key -> the feature that holds it; empty under `repo`."""

    def find(self, scope: str, slug: str, exact: Path) -> list[JournalEntry] | None:
        """The entries of journal *slug* of *scope*: the one at *exact* (where this
        checkout holds it), else, outside `repo`, the one of whichever feature holds it
        (a live journal before an archived one)."""
        from fr.journal.model import SCOPE_DIRS

        if exact in self.entries:
            return self.entries[exact]
        live: list[list[JournalEntry]] = []
        archived: list[list[JournalEntry]] = []
        sub = SCOPE_DIRS[scope]
        for path, entries in self.entries.items():
            if self.ids.get(path) == (f"journal-{sub}", slug):
                live.append(entries)
            elif self.ids.get(path) == (f"journal-archived-{sub}", slug):
                archived.append(entries)
        found = live or archived
        return found[0] if found else None


_JOURNAL_KINDS = tuple(
    k for d in ("specs", "plans", "debug") for k in (f"journal-{d}", f"journal-archived-{d}")
)  # an epic's is no feature's


def read_journals(repo_root: Path, *, layout: Layout | None = None) -> JournalsRead:
    """Every journal, live and archived (`implemented/`); one that cannot be parsed is named.
    Outside `repo` the journals of every feature, read from the view; a ref it cannot read
    raises `ViewUnreachable`, never an empty read."""
    from fr.journal.model import JournalParseError, parse_journal

    layout = layout if layout is not None else layout_for(repo_root, read_only=True)
    entries: dict[Path, list[JournalEntry]] = {}
    ids: dict[Path, tuple[str, str]] = {}
    features: dict[Path, str] = {}
    unreadable: list[str] = []
    if layout.placement != REPO:
        for kind in _JOURNAL_KINDS:
            skipped: list[FileProblem] = []
            read = layout.every(kind, problems=skipped)
            unreadable.extend(f"{layout.shown(p.feature, p.key)} ({p.why})" for p in skipped)
            for fid, texts in read.items():
                for name, text in texts.items():
                    if not name.endswith(".md"):
                        continue
                    slug = name.removesuffix(".md")
                    path = Path(layout.name_of(layout.path(kind, slug, feature=fid)))
                    features[path] = fid
                    ids[path] = (kind, first_name(layout, kind, slug))
                    try:
                        entries[path] = parse_journal(text)
                    except JournalParseError:
                        unreadable.append(path.as_posix())
        return JournalsRead(entries, tuple(unreadable), ids, features)
    for kind in ("journal", "journal-archived"):
        for path in layout.held(kind).values():
            if (found := layout.id_of(path)) is not None:
                ids[path] = found
            try:
                entries[path] = parse_journal(path.read_text())
            except JournalParseError, OSError, UnicodeDecodeError:
                unreadable.append(path.relative_to(repo_root).as_posix())
    return JournalsRead(entries, tuple(unreadable), ids)


def journal_owed(
    repo_root: Path, *, journals: JournalsRead | None = None
) -> tuple[list[OwedItem], set[str], list[str]]:
    """The journal-entry owed source (R23): every unresolved `owed` entry of
    every journal, live and archived (`implemented/`), one item per key.

    Returns `(items, discharged keys, unreadable journals)`. A discharged key
    is one whose entry was resolved `fixed` and that no journal still owes —
    the fold drops a still-open issue carrying it, so a discharge whose issue
    could not be closed does not linger as debt.
    """
    from fr.journal.model import open_owed_ids, owed_fields, owed_filed_as, owed_key

    read = journals if journals is not None else read_journals(repo_root)
    items: dict[str, OwedItem] = {}
    discharged: set[str] = set()
    for entries in read.entries.values():
        still = set(open_owed_ids(entries))
        filed = owed_filed_as(entries)
        for e in entries:
            key = owed_key(e) if e.kind == "owed" else None
            if key is None:
                continue
            if e.id not in still:
                discharged.add(key)
                continue
            items.setdefault(
                key,
                OwedItem(
                    key=key,
                    source="journal",
                    title=e.title,
                    how=owed_fields(e).get("how", ""),
                    ref=filed.get(e.id, ""),
                ),
            )
    return list(items.values()), discharged - set(items), list(read.unreadable)


def _issue_owed(issues: Iterable[dict[str, Any]]) -> list[OwedItem]:
    out = []
    for i in issues:
        ref = str(i.get("ref", ""))
        m = OWED_MARKER.search(str(i.get("body") or ""))
        out.append(
            OwedItem(
                key=m.group(1) if m else f"issue:{ref}",
                source="issue",
                title=str(i.get("title", "")),
                how=f"complete it, then close {ref}",
                ref=ref,
            )
        )
    return out


# --- git ----------------------------------------------------------------------


def _plan_rel(name: str) -> str:
    """Where the product's own git history holds plan *name* (`repo` placement: the plan
    folder's path at the default ref and on the branch); outside `repo` the product's
    history holds none (R23), so it is only asked of the product's own refs."""
    return repo_rel("plan", name)


def _last_commit(
    repo_root: Path, ref: str, rel: str | None, *, exclude: str | None = None
) -> datetime | None:
    """Committer time of the newest commit on *ref* touching *rel* (any path
    when None), leaving out what *exclude* already holds; None when there is none."""
    argv = ["git", "-C", str(repo_root), "log", "-1", "--format=%cI", "--end-of-options", ref]
    if exclude:
        argv.append(f"^{exclude}")
    if rel:
        argv += ["--", rel]
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    return parse_as_utc(done.stdout.strip()) if done.returncode == 0 else None


def _fr_plan_times(placement: str, plan_dir: Path) -> list[datetime | None]:
    """Under quiet and stealth (review p5-r8): a plan's activity is the history of ITS
    path in the fr (or tracking) worktree, local and pushed; the product's history holds
    no fr file."""
    from fr.artifacts.paths import snapshot_source
    from fr.placement.merged import _rel, pushed_ref

    found = pushed_ref(plan_dir, placement)
    if found is None:
        return []
    top, pushed = found
    rel = _rel(plan_dir, top)
    source = snapshot_source(plan_dir)
    if source is not None:  # a copy: there is no local HEAD, only the commit it was made of
        refs = dict.fromkeys(r for r in (source.files, pushed) if r)
        return [_last_commit(top, r, rel) for r in refs]
    return [_last_commit(top, "HEAD", rel), _last_commit(top, pushed, rel)]


def _safe_branch(repo_root: Path, branch: str) -> bool:
    """A branch name from a run cursor is untrusted input: it reaches `git log`
    and the forge CLI, so one that is an option or not a valid ref name is dropped."""
    if not branch or branch.startswith("-"):
        return False
    try:
        done = subprocess.run(
            ["git", "-C", str(repo_root), "check-ref-format", "--branch", branch],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except OSError, subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def _safe_branches(repo_root: Path) -> Callable[[str], bool]:
    """`_safe_branch`, asking git once per name: many cursors and plans name one branch."""
    known: dict[str, bool] = {}

    def safe(branch: str) -> bool:
        if branch not in known:
            known[branch] = _safe_branch(repo_root, branch)
        return known[branch]

    return safe


def open_plan_branches(
    repo_root: Path, sweep: PlanSweep, *, layout: Layout
) -> tuple[dict[str, str], SourceStatus]:
    """The run branch of each open plan of *sweep* (in progress, or complete and not merged),
    whose activity the debt report dates, and whether the run cursors could be read. A plan
    with no branch is not in it. The conversion check compares the two sides by this."""
    safe = _safe_branches(repo_root)
    owned = {n: b for n, b in sweep.branches.items() if safe(b)}
    try:
        runs = _run_branches(repo_root, layout=layout, safe=safe)
        status = SourceStatus(state="read")
    except ViewUnreachable as e:  # the cursors are unread, never absent
        runs, status = {}, SourceStatus(state="unavailable", why=" ".join(str(e).split()))
    branches = {**owned, **runs}  # quiet/stealth: the feature names it
    open_plans = [*sweep.in_progress, *sweep.complete_unmerged]
    return {n: branches[n] for n in open_plans if n in branches}, status


def _run_branches(
    repo_root: Path, *, layout: Layout | None = None, safe: Callable[[str], bool] | None = None
) -> dict[str, str]:
    """plan name -> run branch, from every run cursor that emitted the plan; outside `repo`
    the cursors of every feature, read from the view."""
    safe = safe if safe is not None else _safe_branches(repo_root)
    out: dict[str, str] = {}
    cursors: list[str] = []
    layout = layout if layout is not None else layout_for(repo_root, read_only=True)
    if layout.placement != REPO:
        skipped: list[FileProblem] = []
        read = layout.every("run", problems=skipped)
        say_skipped(skipped)
        for texts in read.values():
            cursors += [
                t for name, t in texts.items() if name.endswith(".yaml") and "/" not in name
            ]
    else:
        for path in layout.held("run").values():
            try:
                cursors.append(path.read_text())
            except OSError:
                continue
    for text in cursors:
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError:
            continue
        if not isinstance(data, dict) or not isinstance(data.get("branch"), str):
            continue
        for plan in emitted_in(data, "plan"):
            if safe(data["branch"]):
                out[Path(plan).name] = data["branch"]
    return out


# --- sections -----------------------------------------------------------------


def acceptance_from_matrix(
    matrix: Matrix,
    contested: frozenset[str] = frozenset(),
    retired: Sequence[Row] = (),
    local: Mapping[str, str] | None = None,
) -> AcceptanceDebt:
    """The Acceptance section of a matrix already in hand (the digest's seam);
    *contested* is the fold's contested rows (spec 2026-11-04 R17), debt whatever
    their status, and a *retired* row among them is debt too, listed as retired
    (`open_rows` is the same definition). *local* is
    `fr.acceptance.local.local_reasons`: a `local` row with a reason is debt too."""
    reasons = local or {}
    by_status: dict[str, int] = {}
    for r in matrix.rows:
        by_status[r.status] = by_status.get(r.status, 0) + 1

    def debt(r: Row) -> bool:
        return is_debt(r.status, contested=r.id in contested, local=reasons.get(r.id))

    gone = [r for r in retired if r.id in contested]
    gone_ids = {r.id for r in gone}
    listed = [r for r in matrix.rows if r.status in LISTED_STATUSES or r.id in contested]
    listed += gone
    # Debt rows oldest origin first, as `open_rows` orders the nag; the rest keep matrix order.
    ordered = sorted((r for r in listed if debt(r)), key=_age_key) + [
        r for r in listed if not debt(r)
    ]
    rows = tuple(
        DebtRow(
            id=r.id,
            status=r.status,
            acceptance=r.acceptance,
            notes=r.notes,
            walked_at=latest_passing_walk_at(r) if r.status == "walked" else None,
            contested=r.id in contested,
            retired=r.id in gone_ids,
            local_at=r.local.at if r.status == "local" and r.local is not None else None,
            local_debt=reasons.get(r.id),
        )
        for r in ordered
    )
    extra = len(gone)
    extra += sum(1 for r in matrix.rows if r.id in contested and r.status not in DEBT_STATUSES)
    local_debt = sum(1 for r in matrix.rows if r.id in reasons and r.id not in contested)
    return AcceptanceDebt(
        by_status=by_status, rows=rows, available=True, contested=extra, local_debt=local_debt
    )


def acceptance_debt(
    repo_root: Path, *, layout: Layout | None = None
) -> tuple[AcceptanceDebt, Matrix | None, SourceStatus]:
    """The Acceptance section; an unreadable matrix is unavailable, never zero."""
    from fr.settings import DISABLED, disabled

    if disabled(repo_root, "acceptance"):
        return AcceptanceDebt(available=False), None, SourceStatus(state="read", why=DISABLED)
    from fr.acceptance.fold import effective, has_fragments

    kind = "acceptance-fragment"
    try:
        layout = layout if layout is not None else layout_for(repo_root, read_only=True)
        if not has_fragments(repo_root, layout=layout) and not (
            layout.archives and layout.path(kind).is_dir()
        ):
            where = f"under {layout.rel(kind)}/" if layout.archives else "on the placement branch"
            raise AcceptanceError(f"no acceptance fragments {where}")
        folded = effective(repo_root, layout=layout)
    except (AcceptanceError, OSError) as e:
        why = " ".join(str(e).split())
        return AcceptanceDebt(available=False), None, SourceStatus(state="unavailable", why=why)
    matrix = folded.matrix
    from fr.acceptance.local import local_reasons

    local = local_reasons(matrix.rows, repo_root)
    debt = acceptance_from_matrix(matrix, folded.contested, folded.retired, local)
    return debt, matrix, SourceStatus(state="read")


def compute(
    repo_root: Path,
    *,
    forge: DebtForge | None,
    now: datetime,
    stale_days: int | None = None,
    evidence: MergeEvidence | None = None,
    fetch: bool = False,
    forge_why: str = "",
    journals: JournalsRead | None = None,
    layout: Layout | None = None,
) -> DebtReport:
    """The repo's debt as one report. *forge* None means no forge was used (R4);
    *forge_why* says why (offline, tracking none, no remote), else "offline".
    *journals*: already read, so a caller reading them too parses each once. *layout*: where
    the artifacts are (default: the checkout's own)."""
    layout = layout if layout is not None else layout_for(repo_root, read_only=True)
    days = load_stale_days(repo_root, stale_days)
    ev = evidence if evidence is not None else merge_evidence(repo_root, fetch=fetch)
    sources: dict[str, SourceStatus] = {}

    acc, matrix, sources["matrix"] = acceptance_debt(repo_root, layout=layout)

    sweep = plan_sweep(repo_root, ev, layout=layout)
    if ev.ref is None:
        sources["git"] = SourceStatus(
            state="unavailable", why=ev.ref_error or "default branch unknown"
        )
    elif ev.fetch_error:
        sources["git"] = SourceStatus(
            state="read", why=f"local ref; fetch failed: {ev.fetch_error}"
        )
    else:
        sources["git"] = SourceStatus(state="read")
    ref = ev.ref.ref if ev.ref else None

    archivable = []
    for name in sweep.archivable:
        merged_sha = sweep.merged_commits.get(name)
        if merged_sha is not None:  # quiet and stealth: the commit that merged its feature
            merged = _last_commit(repo_root, merged_sha, None)
        else:
            merged = _last_commit(repo_root, ref, _plan_rel(name)) if ref else None
        archivable.append(
            ArchivablePlan(
                name=name,
                command=sweep.commands.get(name, f"fr archive {layout.rel('plan', name)}"),
                merged_at=merged.isoformat() if merged else None,
                age_days=(now - merged).days if merged else None,
            )
        )

    forge_ok = forge is not None
    forge_why = f"{forge_why or 'offline'}: staleness comes from git alone" if forge is None else ""
    forge_note = ""
    branches, sources["runs"] = open_plan_branches(repo_root, sweep, layout=layout)
    stale = []
    for name in [*sweep.in_progress, *sweep.complete_unmerged]:
        rel = _plan_rel(name)
        times: list[datetime | None] = []
        plan_dir = sweep.plan_dirs.get(name)
        if plan_dir is not None:
            times += _fr_plan_times(layout.placement, plan_dir)  # quiet/stealth: where it lives
        elif ref:
            times.append(_last_commit(repo_root, ref, rel))
        else:
            times.append(_last_commit(repo_root, "HEAD", rel))
        branch = branches.get(name)
        if branch:
            for b in (f"origin/{branch}", branch):
                times.append(_last_commit(repo_root, b, rel))
                times.append(_last_commit(repo_root, b, None, exclude=ref))
        basis = "git"
        if forge is not None and forge_ok and branch:
            try:
                pr = forge.pr_for_branch(branch)
            except Exception as e:  # a forge failure degrades the report, never fails it
                forge_ok, forge_why = False, f"{type(e).__name__}: {e}"
            else:
                basis = "git+forge"
                if pr:
                    times.append(parse_as_utc(pr.get("updatedAt")))
        seen = [t for t in times if t is not None]
        if not seen:
            # No readable activity is not "active": list it, with the age unknown.
            stale.append(StalePlan(name=name, last_activity=None, idle_days=None, basis=basis))
            continue
        last = max(seen)
        if now - last > timedelta(days=days):
            stale.append(
                StalePlan(
                    name=name,
                    last_activity=last.isoformat(),
                    idle_days=(now - last).days,
                    basis=basis,
                )
            )

    manual_open = tuple(
        ManualOpenPlan(name=n, phases=tuple(ph)) for n, ph in sweep.merged_manual_open
    )

    issues: list[dict[str, Any]] = []
    if forge is not None and forge_ok:
        try:
            issues = forge.owed_issues()
        except PartialIssuesError as e:
            issues, forge_note = e.items, str(e)
        except Exception as e:
            forge_ok, forge_why = False, f"{type(e).__name__}: {e}"
    sources["forge"] = (
        SourceStatus(state="read", why=forge_note)
        if forge_ok and forge is not None
        else SourceStatus(state="unavailable", why=forge_why)
    )

    try:
        near_misses = spec_heading_problems(repo_root, layout=layout)
    except ViewUnreachable as e:
        near_misses = [" ".join(str(e).split())]
    sources["specs"] = (
        SourceStatus(
            state="unavailable",
            why="Test Plan steps unreadable, what they owe is unknown: " + "; ".join(near_misses),
        )
        if near_misses
        else SourceStatus(state="read")
    )

    try:
        read = journals if journals is not None else read_journals(repo_root, layout=layout)
        journal_items, discharged, unreadable = journal_owed(repo_root, journals=read)
        sources["journals"] = SourceStatus(
            state="read",
            why=f"unreadable, skipped: {', '.join(unreadable)}" if unreadable else "",
        )
    except ViewUnreachable as e:  # unread is not "owes nothing"
        journal_items, discharged = [], set()
        sources["journals"] = SourceStatus(state="unavailable", why=" ".join(str(e).split()))
    owed = fold_owed(
        OwedSources(
            journal=journal_items,
            rows=_row_owed(matrix),
            plans=_plan_owed(manual_open),
            issues=[i for i in _issue_owed(issues) if i.key not in discharged],
        )
    )
    return DebtReport(
        acceptance=acc,
        plans=PlanDebt(archivable=tuple(archivable), stale=tuple(stale), manual_open=manual_open),
        owed=owed,
        stale_days=days,
        sources=sources,
        generated_at=now.isoformat(),
    )
