"""`fr plan proportionality` — compare a delivered diff with its plan
(2026-09-24 fr-goal-scope-proportion-cost spec §C, gh#597 §4).

**Report first, never a gate.** Nothing here blocks: the report is text, the
command always exits 0, and `fr run resolve --step deliver` stores only its
hash. Whether any section should become a gate is a later decision, made with
real runs' reports in hand — a heuristic promoted to a gate before anyone has
read its output is how false positives become policy.

The diff is taken from `git merge-base HEAD <base>` to `HEAD`: the merge-base,
not the base tip, because commits landing on the base after the branch forked
are not this branch's touches. Everything is read at committed `HEAD` — the
diff, the plan's phase headers and the plan journal — and the first line
names only the merge-base SHA, never the base's remote name, so the same
`HEAD` yields the same bytes in any clone: `deliver` hashes them.

Four sections, each naming candidates for a human to judge:

1. **Unreferenced new files** — an added file whose repo-relative path, stem
   (at least 4 characters) or branch-created parent directory appears, as a
   whole word, in no other tracked file. Modules a test runner discovers by
   name (`test_*.py`, `*_test.py`, `conftest.py`) are skipped.
   The observed failure (gh#597) was a scratch fixture nothing loaded.
2. **Out-of-plan touches** — a changed file matching no phase's `files` glob
   (`*` spans `/`, as in `.fr-isolation-allow`), "justified" when a journal
   finding or recorded deviation names its path.
3. **Size** — added plus deleted lines against the summed `estimate_lines`,
   flagged above 2x.
4. **Phases** (2026-09-28 phase-sizing spec §D) — how many agentic phases the
   plan has against the spec's requirements they serve, and every phase with
   no ask of its own (with its recorded split reason, if any). The asks come
   from `fr.phase_sizing`, the same module `fr plan self-review`'s gate reads,
   but every input — the plan's `_meta.yaml`, spec, matrix, spec journal —
   is read at HEAD here (review r2), and the spec ref is built from the
   matrix's own `repo` key only (never the origin-remote fallback, which
   would render one HEAD differently in two clones).

fr's own artifacts (`docs/fr/**`, `docs/acceptance/**`) are exempt
everywhere: as candidates, because a plan, journal or run is bookkeeping the
estimate never covered; and as *referencers*, because a journal that narrates
"added x.json" does not make anything load it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from fr.artifacts.layout import repo_rel
from fr.artifacts.paths import KIND_DIRS, outside_repo
from fr.git import GitRefusal, GitUnavailableError, git_answer, remote_default_ref
from fr.plan_validator_wrapper import WRAPPER_REL
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.journal.model import JournalEntry, JournalScope
    from fr.parser import Plan
    from fr.types import PhaseHeader

EXEMPT_PREFIXES = (
    f"{KIND_DIRS['superpowers']}/",
    f"{KIND_DIRS['acceptance']}/",
    WRAPPER_REL.as_posix(),
)
"""fr's own artifacts: spec, plan, journals, runs, acceptance matrix + reports,
and the validator wrapper `fr plan create` installs on a repo's first plan."""

MIN_STEM_CHARS = 4
"""Shorter stems (`app`, `cli`, `io`) match half a repo by accident."""

SIZE_FLAG_RATIO = 2


@dataclass(frozen=True)
class Report:
    """`merge_base` is None exactly when no base could be established — the
    text is then the single line naming `--base`."""

    merge_base: str | None
    text: str


@dataclass(frozen=True)
class _Change:
    path: str
    status: str  # git's name-status letter: A, M, D, T
    added: int
    deleted: int


def build_report(repo_root: Path, plan: Plan, base: str | None) -> str:
    """The report text for `plan`'s branch at `repo_root`'s HEAD."""
    return run_report(repo_root, plan, base).text


def run_report(repo_root: Path, plan: Plan, base: str | None) -> Report:
    """`build_report`, keeping the merge-base SHA for `deliver`'s evidence."""
    try:
        return _run(repo_root, plan, base)
    except GitUnavailableError as e:
        return Report(
            None, f"proportionality: git could not answer ({e}); retry, or pass --base <ref>.\n"
        )


@dataclass(frozen=True)
class SizeFigures:
    """The feature's size against its plan (spec 2026-12-01-run-leftovers-phase R11): the
    numbers the report's size section prints and the leftovers budget compares."""

    added: int
    deleted: int
    estimate: int | None
    """The plan's summed `estimate_lines` at HEAD; None when no phase declares one."""

    @property
    def changed(self) -> int:
        return self.added + self.deleted


@dataclass(frozen=True)
class SizeUnreadable:
    """No size could be read: no base, no merge-base, no plan at HEAD, or git failed."""

    reason: str


def size_figures(repo_root: Path, plan: Plan, base: str | None) -> SizeFigures | SizeUnreadable:
    """The diff from the merge-base with *base* (the remote-tracking default ref when
    None; never fetched) against the plan's summed estimate, fr's artifacts excluded:
    THE one size function the report's size section and the leftovers budget read."""
    try:
        found = _merge_base_or_why(repo_root, base)
        if not isinstance(found, str):
            return SizeUnreadable(found.text.removeprefix("proportionality: ").strip())
        phases = _phases_at_head(repo_root, plan)
        if phases is None:
            return SizeUnreadable("the plan is not committed at HEAD")
        return _figures(feature_diff(repo_root, found), phases)
    except GitUnavailableError as e:
        return SizeUnreadable(f"git could not answer ({e})")


def over_budget(figures: SizeFigures) -> bool:
    """Above `SIZE_FLAG_RATIO`× the estimate: THE one comparison the size section's FLAG
    and the leftovers budget (spec 2026-12-01-run-leftovers-phase R11) read. False with no
    estimate: there is nothing to compare, and each caller says what that means."""
    return figures.estimate is not None and figures.changed > SIZE_FLAG_RATIO * figures.estimate


def _figures(changes: list[_Change], phases: list[PhaseHeader]) -> SizeFigures:
    estimates = [ph.estimate_lines for ph in phases if ph.estimate_lines is not None]
    return SizeFigures(
        added=sum(c.added for c in changes),
        deleted=sum(c.deleted for c in changes),
        estimate=sum(estimates) if estimates else None,
    )


def _merge_base_or_why(repo_root: Path, base: str | None) -> str | Report:
    """The merge-base SHA, or the one-line report naming `--base`."""
    if base is None:
        found = remote_default_ref(repo_root)
        if found is None or isinstance(found, GitRefusal):
            why = found.reason if isinstance(found, GitRefusal) else "no remote default branch"
            return Report(
                None,
                f"proportionality: could not determine a base ({why}); pass --base <ref>.\n",
            )
        base = found
    merge_base = feature_merge_base(repo_root, base)
    if merge_base is None:
        return Report(
            None,
            f"proportionality: no merge-base between HEAD and {base!r}; pass --base <ref>.\n",
        )
    return merge_base


def _run(repo_root: Path, plan: Plan, base: str | None) -> Report:
    merge_base = _merge_base_or_why(repo_root, base)
    if isinstance(merge_base, Report):
        return merge_base

    phases = _phases_at_head(repo_root, plan)
    if phases is None:
        return Report(
            None,
            f"proportionality: the plan {_artifact_repo(repo_root, plan.dir)[1]} is not "
            "committed at HEAD; commit it, then rerun.\n",
        )
    changes = feature_diff(repo_root, merge_base)
    globs = [g for ph in phases for g in ph.files]

    # Only the SHA, never the base's name: `origin/main` in one clone is
    # `upstream/main` in another, and deliver hashes these bytes.
    lines = [f"proportionality: merge-base {merge_base}", ""]
    lines += ["## Unreferenced new files", ""]
    lines += _bullets(_unreferenced(repo_root, merge_base, changes))
    lines += ["", "## Out-of-plan touches", ""]
    if not globs:
        lines.append("no phase declares `files`; out-of-plan touches cannot be checked.")
    else:
        lines += _bullets(_out_of_plan(changes, globs, _justifiers(repo_root, plan)))
    lines += ["", "## Size", ""]
    lines += _size(_figures(changes, phases))
    lines += ["", "## Phases", ""]
    lines += _phases(repo_root, plan, phases)
    return Report(merge_base, "\n".join(lines) + "\n")


def _phases(repo_root: Path, plan: Plan, phases: list[PhaseHeader]) -> list[str]:
    """The `## Phases` section (§D): agentic phases against the asks they
    serve, the plan, spec and journals read at HEAD of the repository holding them.
    The acceptance fold is HEAD's under `repo`; under quiet and stealth, where the
    product HEAD holds no fragment, it is the placement's fold of the working
    fragments (fr commits every fragment write itself). Report-only."""
    from fr._urls import is_cross_repo_spec
    from fr.acceptance.fold import effective, fold
    from fr.acceptance.model import AcceptanceError
    from fr.journal.model import (
        spec_journal_slug,
    )
    from fr.phase_sizing import phase_asks, split_decisions
    from fr.plan_review.journal import plan_names
    from fr.requirements import (
        RequirementsError,
        parse_requirements,
        requirement_order,
        spec_ref_of,
    )
    from fr.settings import disabled, disabled_because

    if disabled(repo_root, "acceptance"):
        return [disabled_because("acceptance", "asks cannot be derived from a matrix") + "."]

    meta = _meta_at_head(repo_root, plan)
    spec_ref_value = str(meta.get("spec") or "")
    plan_slug = str(meta.get("plan") or "")
    if spec_ref_value and is_cross_repo_spec(spec_ref_value):
        return ["spec lives in another repo; asks cannot be counted."]
    found = _spec_at_head(repo_root, spec_ref_value)
    try:
        if found is None:
            raise RequirementsError("no spec at HEAD")
        spec_rel, spec_text = found
        requirements = parse_requirements(spec_text)
    except RequirementsError as e:
        return [
            f"spec's Requirements do not parse ({e}); write an `| ID | Requirement |` table "
            "or an `R<n>.` list; asks cannot be counted."
        ]

    try:
        if outside_repo(repo_root) is not None:
            # Quiet or stealth: the product HEAD holds no fragment (R23, R24); fr commits
            # every fragment write on the artifact branch, so its fold is the committed one.
            matrix = effective(repo_root).matrix
        else:
            matrix = fold(repo_root, ref="HEAD", include_pending=False).matrix
    except AcceptanceError:
        return ["acceptance matrix unreadable at HEAD; asks cannot be derived."]
    if not matrix.rows and matrix.repo is None:
        return ["no acceptance matrix; asks cannot be derived."]
    if not matrix.repo:
        return ["matrix names no repo; asks cannot be derived."]
    try:
        spec_ref = spec_ref_of(repo_root, matrix.repo, spec_rel)
    except AcceptanceError as e:
        return [f"{e}; asks cannot be derived."]

    slug = spec_journal_slug(PurePosixPath(spec_rel).stem)
    entries = _journal_at_head(repo_root, "spec", slug)
    decisions = split_decisions(entries, plan_names(repo_root, plan_slug))
    asks = phase_asks(phases, matrix, spec_ref, decisions)

    served = set().union(*(pa.asks for pa in asks)) & {r.id for r in requirements.items}
    ordered = sorted(served, key=requirement_order)
    n = len(asks)
    count = (
        f"{n} agentic phase{'' if n == 1 else 's'} serve{'s' if n == 1 else ''} "
        f"{len(ordered)} of {len(requirements.items)} requirements"
    )
    out = [f"{count} ({', '.join(ordered)})." if ordered else f"{count}."]
    bullets: list[str] = []
    for pa in asks:
        if pa.own:
            continue
        d = decisions.get(pa.number)
        why = f"split reason: {d.title}" if d is not None else "no split reason"
        bullets.append(f"phase {pa.number} — no ask of its own; {why}")
    # Not `_bullets`: its `none.` answers a list heading, and here the count
    # line is the heading's whole answer when every phase has an ask (#815).
    return out + [f"- {b}" for b in bullets]


def _meta_at_head(repo_root: Path, plan: Plan) -> dict[str, object]:
    """The plan's `_meta.yaml` as committed at HEAD (empty when absent or
    unreadable) — never the parsed working-tree `plan.meta`, so an uncommitted
    `spec:` edit cannot change the bytes `deliver` hashes (review r2)."""
    import yaml

    text = _show_artifact_at_head(repo_root, plan.dir / "_meta.yaml")
    if text is None:
        return {}
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _spec_at_head(repo_root: Path, ref: str) -> tuple[str, str] | None:
    """`(repo-relative path, text)` of the spec `ref` names, probed at HEAD
    over the spec lifecycle roots in order (active, then archived) and then
    the literal path — the same order `fr.refs.resolve_spec_ref` walks, but
    against HEAD's tree instead of the working tree (review r2)."""
    from fr.refs import SPEC_KINDS, plan_slug

    if not ref:
        return None
    slug = plan_slug(ref)
    candidates: list[str] = []
    if slug:
        name = slug if slug.endswith(".md") else f"{slug}.md"
        candidates += [repo_rel(kind, name.removesuffix(".md")) for kind in SPEC_KINDS]
    candidates.append(ref.strip())
    from fr.artifacts.layout import layout_for

    # Where the layout has each (the run cursor's convention), read at the HEAD of the
    # repository holding it: under quiet or stealth that is the `fr` worktree or tracking
    # clone, never the product branch.
    layout = layout_for(repo_root, read_only=True)
    for rel in candidates:
        try:
            text = _show_artifact_at_head(repo_root, layout.emitted(rel))
        except SettingsError:  # no name of anything there
            continue
        if text is not None:
            return rel, text
    return None


def feature_merge_base(repo_root: Path, base: str) -> str | None:
    """`git merge-base HEAD <base>`, or None when there is none. Raises
    `GitUnavailableError` when git could not be run."""
    mb = git_answer(repo_root, "merge-base", "HEAD", base)
    if mb.returncode != 0 or not mb.stdout.strip():
        return None
    return mb.stdout.strip()


def feature_diff(repo_root: Path, merge_base: str, head: str = "HEAD") -> list[_Change]:
    """The feature's diff: every path `merge_base..head` changed, minus fr's own
    artifacts (`EXEMPT_PREFIXES`). The one definition the proportionality report
    and the lens set (`fr.lenses.accumulate`) read."""
    return [c for c in _changes(repo_root, merge_base, head) if not _exempt(c.path)]


def _changes(repo_root: Path, merge_base: str, head: str = "HEAD") -> list[_Change]:
    """name-status and numstat of `merge_base..head`, joined on path.

    `-z` so a path with spaces or non-ASCII survives unquoted; `--no-renames`
    so a rename is its honest delete + add (the add is a new file to check).
    """
    status_raw = _git_out(
        repo_root, "diff", "-z", "--no-renames", "--name-status", merge_base, head
    )
    tokens = status_raw.split("\0")
    status = {tokens[i + 1]: tokens[i] for i in range(0, len(tokens) - 1, 2) if tokens[i]}
    counts: dict[str, tuple[int, int]] = {}
    numstat_raw = _git_out(repo_root, "diff", "-z", "--no-renames", "--numstat", merge_base, head)
    for record in numstat_raw.split("\0"):
        if not record:
            continue
        added, deleted, path = record.split("\t", 2)
        # A binary file reports `-` for both; it has no lines to count.
        counts[path] = (int(added) if added != "-" else 0, int(deleted) if deleted != "-" else 0)
    return [_Change(path, status[path], *counts.get(path, (0, 0))) for path in sorted(status)]


def _unreferenced(repo_root: Path, merge_base: str, changes: list[_Change]) -> list[str]:
    """Needles, matched as whole words (`data` is not in `metadata`): the
    path, the stem when long enough, and every parent directory the BRANCH
    created — fixtures are loaded by globbing their directory, and a reference
    to a new directory is a reference to what is in it. A pre-existing parent
    (`src`, `tests/unit`) is named all over any repo for unrelated reasons, so
    counting it would pass every new file beneath it."""
    out: list[str] = []
    new_dirs: dict[str, bool] = {}
    for c in changes:
        if c.status != "A" or _runner_discovered(c.path):
            continue
        needles = [c.path]
        pure = PurePosixPath(c.path)
        if len(pure.stem) >= MIN_STEM_CHARS:
            needles.append(pure.stem)
        for parent in pure.parents:
            d = str(parent)
            if d == ".":
                break
            if d not in new_dirs:
                existed = git_answer(repo_root, "cat-file", "-e", f"{merge_base}:{d}")
                new_dirs[d] = existed.returncode != 0
            if new_dirs[d]:
                needles.append(d)
        if not _referenced_elsewhere(repo_root, c.path, needles):
            out.append(c.path)
    return out


RUNNER_DISCOVERED = ("test_*.py", "*_test.py", "conftest.py")
"""Basenames a test runner loads by convention (pytest's defaults): nothing
names them, so "unreferenced" is their normal state, not a signal (review
p3-f1 — on this feature's own branch they were every line of the section)."""


def _runner_discovered(path: str) -> bool:
    name = PurePosixPath(path).name
    return any(fnmatchcase(name, pattern) for pattern in RUNNER_DISCOVERED)


def _referenced_elsewhere(repo_root: Path, path: str, needles: list[str]) -> bool:
    args = ["grep", "-l", "-z", "-F", "-w"]
    for n in needles:
        args += ["-e", n]
    args += ["HEAD", "--", "."] + [f":(exclude){p}" for p in EXEMPT_PREFIXES]
    res = git_answer(repo_root, *args)
    # `git grep` exits 1 for "no match" — an answer. Anything above 1 is git
    # failing, and reading it as "no match" would list the file on no evidence.
    if res.returncode > 1:
        raise GitUnavailableError(f"`git grep` failed: {res.stderr.strip()}")
    hits = [h.removeprefix("HEAD:") for h in res.stdout.split("\0") if h]
    return any(h != path for h in hits)


def _out_of_plan(
    changes: list[_Change], globs: list[str], justifiers: list[JournalEntry]
) -> list[str]:
    out: list[str] = []
    for c in changes:
        if any(fnmatchcase(c.path, g) for g in globs):
            continue
        ids = [e.id for e in justifiers if c.path in e.title or c.path in e.body]
        out.append(f"{c.path} — justified by {', '.join(ids)}" if ids else c.path)
    return out


def _journal_at_head(repo_root: Path, scope: JournalScope, slug: str) -> list[JournalEntry]:
    """The entries of a journal as committed; none for one that is absent or cannot be read
    (`fr journal check` reports that)."""
    from fr.journal.model import (
        JournalParseError,
        archived_journal_path,
        journal_files,
        journal_path,
        parse_journal,
    )

    if outside_repo(repo_root) is None:  # HEAD may hold the one that is not on disk
        places = [f(repo_root, scope, slug) for f in (journal_path, archived_journal_path)]
        texts = [t for p in places if (t := _show_artifact_at_head(repo_root, p)) is not None][:1]
    else:
        files = journal_files(repo_root, scope, slug)
        texts = [t for p in files if (t := _show_artifact_at_head(repo_root, p)) is not None]
    try:
        return [e for text in texts for e in parse_journal(text)]
    except JournalParseError, ValueError:
        return []


def _justifiers(repo_root: Path, plan: Plan) -> list[JournalEntry]:
    """Plan-journal entries that can justify an out-of-plan touch: findings
    (a reviewer asked for the change) and decisions recorded as deviations
    (the fr-execute convention: a `DEVIATION` title). A missing journal
    justifies nothing; an unreadable one is left to `fr journal check`."""
    return [
        e
        for e in _journal_at_head(repo_root, "plan", plan.meta.plan)
        if e.kind == "finding" or (e.kind == "decision" and "deviation" in e.title.casefold())
    ]


def _phases_at_head(repo_root: Path, plan: Plan) -> list[PhaseHeader] | None:
    """The plan's phase headers as committed at HEAD — None when HEAD has no
    phase file for it. Read from HEAD, not the parsed working-tree `plan`, so
    the report is a pure function of HEAD (review p3-f4): an uncommitted edit
    must not change the bytes `deliver` hashes."""
    import yaml

    from fr.types import PhaseHeader

    git_root, rel = _artifact_repo(repo_root, plan.dir)
    listing = git_answer(git_root, "ls-tree", "-z", "--name-only", "HEAD", "--", f"{rel}/")
    names = sorted(
        n for n in listing.stdout.split("\0") if re.fullmatch(r"\d{2}\.yaml", PurePosixPath(n).name)
    )
    headers: list[PhaseHeader] = []
    for name in names:
        text = _show_head(git_root, name)
        if text is None:
            continue
        headers.append(PhaseHeader.model_validate(yaml.safe_load(text)["phase"]))
    return headers or None


def _show_head(repo_root: Path, rel: str) -> str | None:
    res = git_answer(repo_root, "show", f"HEAD:{rel}")
    return res.stdout if res.returncode == 0 else None


def _artifact_repo(repo_root: Path, path: Path) -> tuple[Path, str]:
    """The repository that holds the artifact at *path*, and *path* relative to it: the
    product checkout under `repo`; the `fr` worktree or stealth tracking clone, which
    carry their own HEAD, when the artifact lives there (quiet, stealth; debug journal
    2026-11-13-placement-plan-paths). "As committed at HEAD" is that repository's
    HEAD: an fr artifact is never committed on the product branch under those
    placements (R23)."""
    resolved = path.resolve()
    root = repo_root.resolve()
    if resolved.is_relative_to(root):
        return root, resolved.relative_to(root).as_posix()
    cur = resolved
    while cur.parent != cur:
        if (cur / ".git").exists():
            return cur, resolved.relative_to(cur).as_posix()
        cur = cur.parent
    raise ValueError(f"{path} is in no git checkout")


def _show_artifact_at_head(repo_root: Path, path: Path) -> str | None:
    """The artifact at *path* as committed at its own repository's HEAD, or None."""
    try:
        git_root, rel = _artifact_repo(repo_root, path)
    except ValueError:
        return None
    return _show_head(git_root, rel)


def _size(figures: SizeFigures) -> list[str]:
    added, deleted, estimate = figures.added, figures.deleted, figures.estimate
    total = figures.changed
    counted = f"{total} lines changed (+{added} -{deleted}; fr artifacts excluded)"
    if estimate is None:
        return [f"{counted}; no phase declares `estimate_lines`."]
    if estimate == 0:
        ratio = "" if total == 0 else " — no ratio against a zero estimate"
        head = f"{counted} against an estimate of 0{ratio}."
    else:
        head = f"{counted} against an estimate of {estimate} ({total / estimate:.1f}×)."
    out = [head]
    if over_budget(figures):
        out.append(
            f"FLAG: above {SIZE_FLAG_RATIO}× the estimate — add a justification line "
            f"to the PR body."
        )
    return out


def _exempt(path: str) -> bool:
    return path.startswith(EXEMPT_PREFIXES)


def _bullets(items: list[str]) -> list[str]:
    return [f"- {i}" for i in items] if items else ["none."]


def _git_out(repo_root: Path, *args: str) -> str:
    """stdout of a git call whose failure leaves no report to give — raised
    as `GitUnavailableError` so `run_report` turns it into its one line."""
    res = git_answer(repo_root, *args)
    if res.returncode != 0:
        raise GitUnavailableError(f"`git {' '.join(args)}` failed: {res.stderr.strip()}")
    return res.stdout
