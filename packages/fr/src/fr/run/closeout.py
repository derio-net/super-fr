"""The closeout brief `fr pickup --run` and `fr pickup --branch` print.

Spec `2026-09-25-fr-goal-closeout-defects-design.md` §3.D.1 built the run-mode
brief; `2026-09-28-closeout-always-design.md` §D split it in two:
`branch_closeout_brief` is the ONE builder (branch-mode brief, or run-mode's
core plus its `RunExtras`), and `closeout_brief` keeps the run-mode
done-`deliver` refusal and calls it. Built ONLY from `RunState`/`branch` and
the artifacts they name (spec, plan, both journals) — never from anything
else the delivering session remembers, because this is read by a brand-new
session that inherits none of it.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fr.acceptance.amend import feature_flag
from fr.artifacts.emitted import place_of
from fr.git import GitUnavailableError, git_answer, ref_exists, remote_name
from fr.journal.model import (
    effective_finding_states,
    journal_entries,
    spec_journal_slug,
    superseded,
)
from fr.run.debug_journal import debug_slug
from fr.run.model import RunState
from fr.services import ServicesError
from fr.settings import ForgeQuietError, require_forge

if TYPE_CHECKING:
    from fr.acceptance.model import Row

__all__ = [
    "CloseoutNotReadyError",
    "RunExtras",
    "awaiting_live_lines",
    "branch_closeout_brief",
    "closeout_brief",
    "devops_brief",
    "devops_gated",
    "primary_checkout",
]


class CloseoutNotReadyError(Exception):
    """Raised by `closeout_brief` when `state`'s `deliver` step is not `done`."""


def _first_worktree_list_entry(output: str) -> tuple[Path, bool] | None:
    """`(path, bare)` for the FIRST `worktree` entry of `git worktree list
    --porcelain` output — the main worktree, always listed first — or `None`
    when the output names no worktree at all."""
    path: Path | None = None
    bare = False
    for line in output.splitlines():
        if line.startswith("worktree "):
            if path is not None:
                break  # a second entry has started; the first is complete
            path = Path(line[len("worktree ") :])
        elif path is not None and line == "bare":
            bare = True
        elif path is not None and line == "":
            break
    return None if path is None else (path, bare)


def primary_checkout(repo_root: Path) -> Path:
    """The repo's PRIMARY working tree — the base clone — even when `repo_root`
    is a linked fr workspace. The closeout runs after merge, from the base clone;
    the feature worktree is what it reaps, so naming it would send a fresh session
    into a directory about to vanish (found dogfooding #610's own deliver).

    Resolved via `git worktree list --porcelain`'s first entry (pd-r1): the
    main worktree is always listed first. Falls back to `repo_root` when git
    cannot answer, this is not a git repo, or that first entry is `bare` (no
    checkout to name). For a primary whose `.git` was relocated with
    `--separate-git-dir`, git itself reports that entry's path as the
    relocated git-dir rather than the checkout (a real git limitation,
    verified live against git 2.53.0) — recovered here as the directory
    containing it, when that directory is itself a real checkout."""
    try:
        listed = git_answer(repo_root, "worktree", "list", "--porcelain")
    except GitUnavailableError:
        return repo_root
    if listed.returncode != 0:
        return repo_root
    entry = _first_worktree_list_entry(listed.stdout)
    if entry is None:
        return repo_root
    path, bare = entry
    if bare:
        return repo_root
    if (path / ".git").exists():
        return path
    parent = path.parent
    if (parent / ".git").exists():
        return parent
    return repo_root


class RunElsewhereError(Exception):
    """The run lives in another feature's root whose workspace is gone."""


def run_checkout(repo_root: Path, run_id: str) -> Path:
    """The checkout a close-out command reads run *run_id* through. Under quiet or
    stealth, the base clone's own feature is the default branch and holds no run: the
    run lives in the merged feature's root (debug journal
    2026-11-13-placement-plan-paths), and that feature's own checkout resolves every
    read as it did when the run was delivered. *repo_root* otherwise, unchanged.
    `RunElsewhereError` (naming how to bring the workspace back) when the feature's
    workspace is gone: its run is still on the placement branch."""
    from fr.artifacts.layout import feature_holding
    from fr.artifacts.paths import AmbiguousArtifactError, product_checkout_for
    from fr.settings import SettingsError

    try:
        found = feature_holding(repo_root, "run", run_id)
    except SettingsError:
        return repo_root
    except AmbiguousArtifactError as e:
        raise RunElsewhereError(
            f"run {run_id}: {e}. A run id names one run; fr will not pick one, so run this "
            "from the workspace of the feature you mean"
        ) from e
    if found is None:
        return repo_root
    feature, checkout = found, product_checkout_for(found.root, found.top)
    if checkout is None:
        owner = feature.branch or "<branch>"
        raise RunElsewhereError(
            f"run {run_id} belongs to feature {feature.id} ({feature.root}), whose workspace is "
            f"gone. Bring it back with `fr isolation up --branch {owner}` from this base "
            "clone, then run the command again."
        )
    return checkout


def closeout_checkout(repo_root: Path) -> Path:
    """Where a run's close-out runs: the base clone (`primary_checkout`), except under
    stealth, where only the workspace's marker names the tracking repo that holds the
    run and its feature (R24), so the workspace itself (debug journal
    2026-11-13-placement-plan-paths). Quiet's base clone reads the `fr` branch."""
    from fr.artifacts.paths import STEALTH, outside_repo
    from fr.settings import SettingsError

    try:
        if outside_repo(repo_root) == STEALTH:
            return repo_root
    except SettingsError:
        pass
    return primary_checkout(repo_root)


def _emitted(state: RunState, name: str) -> str | None:
    """The value a step recorded under `name`, wherever the shape's steps put
    it — mirrors `run_cmd._emitted_plan`, generalised to any artifact name."""
    for record in state.steps.values():
        if record.emitted and name in record.emitted:
            return record.emitted[name]
    return None


def _out_of_scope_findings(repo_root: Path, scope: str, slug: str) -> list[tuple[str, str]]:
    """`(qualified id, title)` of every finding of `scope`/`slug`'s journal
    whose EFFECTIVE state (the fold over every record naming it) is
    `out-of-scope` — the same rule `journal render` groups its own
    "Out-of-scope findings" section by. The qualified id `<scope>/<slug>/<id>`
    is what `fr archive --issues` takes (spec 2026-10-06 §C, R13)."""
    entries = journal_entries(repo_root, scope, slug)  # type: ignore[arg-type]
    states = effective_finding_states(entries)
    titles = {e.id: e.title for e in entries if e.kind == "finding" and e.resolves is None}
    gone = superseded(entries)  # a finding that came back is filed as its newest
    return [
        (f"{scope}/{slug}/{fid}", titles.get(fid, fid))
        for fid, st in states.items()
        if st == "out-of-scope" and fid not in gone
    ]


def services_invalid_text(exc: Exception) -> str:
    """The one wording for an unreadable services declaration — the brief and
    `fr archive`'s open-ends step both print it."""
    return f"the services declaration in .fr/profiles.yaml is invalid ({exc})"


def _tracker_note(
    repo_root: Path, filer: str = "fr archive --issues"
) -> tuple[str | None, str | None]:
    """`(off, warning)`: *off* names the setting under which fr files no issue
    (`forge.issues: off`, or `tracking: {type: none}`); *warning* is a line when the
    services declaration cannot be read. Both None otherwise.

    Strict resolution, deliberately: the brief is read-only, but a malformed
    `tracking:` block must not silently read as "has a tracker" and hand the
    reader issue-filing commands. It cannot refuse either — the brief has to
    stay usable after a merge — so it warns loudly and keeps the default lines.
    An unreadable settings file is no such case: it refuses (`SettingsError`). *filer* is
    the command of the brief that files the findings."""
    try:
        require_forge(repo_root, "issues", "labels")  # filing, as `fr archive --issues`
    except ForgeQuietError as exc:
        return str(exc), None
    except ServicesError as exc:
        return None, (
            f"{services_invalid_text(exc)}; the `{filer}` line below assumes a tracker — fix "
            "it first"
        )
    return None, None


@dataclass(frozen=True)
class RunExtras:
    """Run-mode-only additions to the branch brief (spec
    2026-09-28-closeout-always §D): the PR/spec/plan lines, the spec's Test
    Plan line, the run's out-of-scope journal-resolve lines, and the run id
    that names the housekeeping branch when no plan was ever emitted."""

    run_id: str
    pr: str | None
    spec_path: str | None
    plan_path: str | None
    has_test_plan: bool
    out_of_scope: list[tuple[str, str]]
    awaiting_live: list[str] = field(default_factory=list)
    test_plan_steps: list[tuple[int, str]] = field(default_factory=list)
    """`(n, text)` of each spec Test Plan step with no recorded outcome yet —
    `fr archive` holds the plan until each has one (spec 2026-10-11 R19)."""
    test_plan_problem: str | None = None
    """The spec's Test Plan heading is a near-miss of `## Test Plan`: the line to
    fix before any step can be recorded (super-fr#1315)."""
    tester_gated: bool = False
    """The run holds a tester gate instance: `fr tester gate` walks its steps
    (tester-gate-walker R22)."""


def _housekeeping_branch(branch: str, run_extras: RunExtras | None) -> str:
    """`chore/archive-<plan-slug>` when a plan was named (run mode);
    `chore/closeout-<run-id>` for a run with no plan; `chore/closeout-<branch
    -slug>` (`/` -> `-`) for a plain branch brief with no run at all — the
    naming §D's table leaves unchanged for run mode and introduces for
    branch mode."""
    if run_extras is not None:
        if run_extras.plan_path:
            return f"chore/archive-{Path(run_extras.plan_path).name}"
        return f"chore/closeout-{run_extras.run_id}"
    return f"chore/closeout-{branch.replace('/', '-')}"


def _commit_message(branch: str, plan_path: str | None) -> str:
    """`chore: archive <plan-slug>` with a plan; else `chore: close out <b>`
    — always printed now (§D's table), never the bare `git push` the no-plan
    run-mode case used to fall back to."""
    if plan_path:
        return f"chore: archive {Path(plan_path).name}"
    return f"chore: close out {branch}"


def run_housekeeping_branch(root: Path, run_id: str) -> str:
    """The housekeeping branch the run's close-out brief names (R6): read from the
    run's cursor, live or archived, so `fr closeout outcome --run` refuses with the
    same name `fr pickup --run` prints."""
    from fr.archive import _read_any_version, emitted_plan
    from fr.run.model import run_paths

    places = run_paths(root, run_id)
    cursor = next((p for p in places if p.exists()), places[-1])
    state = _read_any_version(cursor.read_text())
    if state is None:
        raise ValueError(f"run {run_id}: the cursor cannot be read")
    plan = emitted_plan(cursor)
    extras = RunExtras(
        run_id=run_id, pr=None, spec_path=None, plan_path=plan, has_test_plan=False, out_of_scope=[]
    )
    return _housekeeping_branch(state.branch, extras)


def branch_closeout_brief(
    repo_root: Path, branch: str, *, run_extras: RunExtras | None = None
) -> str:
    """The close-out brief for `branch` (spec 2026-09-28-closeout-always §D).

    `fr pickup --branch <b>` calls this directly with `run_extras=None`.
    `closeout_brief` calls it for a finished run, passing `run_extras` for
    the run-only lines (PR/spec/plan, the Test Plan line, out-of-scope
    findings) — everything else (verify-merge/STOP, `fr status`, the
    housekeeping block, `fr archive --branch <b>`, the commit/push line, the
    housekeeping PR, `fr isolation down`) is common to both modes and always
    printed, because the branch always has at least its own artifacts (or,
    in run mode, its run cursor) to consider. Under quiet and stealth the
    housekeeping block is `fr closeout feature --feature <b>` alone, which files
    the feature's findings whether or not the brief lists them: with no
    `run_extras` the brief says so without a list. Under `repo` `fr archive` files only the
    ids it is given, so there the branch's runs are read for them.
    """
    lines = [f"branch: {branch}"]
    if run_extras is not None:
        lines.append(f"PR: {run_extras.pr}" if run_extras.pr else "PR: (none recorded)")
        if run_extras.spec_path:
            lines.append(f"spec: {place_of(repo_root, run_extras.spec_path)}")
        if run_extras.plan_path:
            lines.append(f"plan: {place_of(repo_root, run_extras.plan_path)}")
    lines.append("")
    from fr.artifacts.paths import outside_repo

    placement = outside_repo(repo_root)
    if placement == "stealth":
        lines.append(
            f"Run this from {closeout_checkout(repo_root)} — this stealth workspace, after "
            f"{branch}'s PR has merged (only its marker names the tracking repo that holds "
            "the run, R24)."
        )
    elif placement == "quiet" and run_extras is not None:
        lines.append(
            f"Run this from {closeout_checkout(repo_root)} — the base clone, after the PR "
            "above has merged (the run file lives on the `fr` branch, which the base clone "
            "reads)."
        )
    elif run_extras is not None:
        # p4-r3: name the checkout — the transient "start a NEW session in
        # <workspace>" line printed by the delivering session is gone by the
        # time a brand-new session reads this brief back, and the run file
        # itself now lives on the default branch (the feature workspace it
        # was written in may already be reaped).
        lines.append(
            f"Run this from {closeout_checkout(repo_root)} — the base clone, on the default "
            "branch, after the PR above has merged (the run file lives there; the feature "
            "workspace this run happened in may already be reaped)."
        )
    else:
        lines.append(
            f"Run this from {closeout_checkout(repo_root)} — the base clone, after {branch}'s "
            "PR has merged."
        )
    lines.append("")
    lines.append("Closeout, in order:")
    lines.append(
        f"  fr isolation verify-merge --branch {branch}   "
        "# works from the repo root above even once the feature workspace is gone"
    )
    lines.append("  STOP here if that refuses — the branch is not actually merged yet.")

    housekeeping_branch = _housekeeping_branch(branch, run_extras)
    in_workspace = f"inside the new {housekeeping_branch} workspace"
    if placement is None:
        # #1761: the outcome commands commit, and cannot commit on the default
        # branch, so the housekeeping workspace comes up before them.
        lines.append(
            f"  fr isolation up --branch {housekeeping_branch}   "
            f"# from the base clone above — do NOT run the steps below inside "
            f"{branch}, that workspace is the just-merged feature branch"
        )

    if run_extras is not None and run_extras.spec_path and run_extras.has_test_plan:
        lines.append(
            f"  run the spec's Test Plan: {place_of(repo_root, run_extras.spec_path)}"
            + (f"   # {in_workspace}" if placement is None else "")
        )
        if run_extras.test_plan_problem:
            lines.append(
                f"  FIX FIRST — fr cannot read this Test Plan: {run_extras.test_plan_problem}"
            )
        if run_extras.test_plan_steps:
            from fr.archive import outcome_command

            lines.append(
                "  record each step's outcome — `fr archive` holds the plan until every "
                "step has one:"
                if placement is None
                else "  record each step's outcome:"
            )
            for n, text in run_extras.test_plan_steps:
                lines.append(f"    step {n}: {text}")
                lines.extend(
                    f"      {cmd}" for cmd in outcome_command(f"--run {run_extras.run_id}", n)
                )
        if run_extras.tester_gated:
            lines.append(
                f"  fr tester gate --run {run_extras.run_id}   "
                "# walks the tester steps and rows at your terminal and passes the gate; the "
                "per-step lines above stay the manual way"
            )

    if run_extras is not None:
        lines.extend(run_extras.awaiting_live)

    plan_path = run_extras.plan_path if run_extras is not None else None
    if run_extras is not None:
        out_of_scope = run_extras.out_of_scope
    elif placement is None:
        out_of_scope, unread = _branch_out_of_scope(repo_root, branch)
        lines.extend(f"  WARNING: {why}" for why in unread)
    else:
        out_of_scope = []
    unlisted = placement is not None and run_extras is None
    if out_of_scope or unlisted:
        filer = "fr archive --issues" if placement is None else "fr closeout feature"
        off, warning = _tracker_note(repo_root, filer)
        if off is not None:
            # R6/R9: nowhere to file — the findings stay in the journal and PR body.
            out_of_scope, unlisted = [], False
            lines.append(
                "  out-of-scope findings stay recorded in the journal and PR body; "
                f"no tracker is configured ({off})"
            )
        elif warning:
            # only the `--issues` line below depends on the declaration
            lines.append(f"  WARNING: {warning}")
    lines.append("  fr status")

    if placement is not None:
        # Under quiet and stealth the close-out is one write to the placement's branch:
        # nothing moves, so there is no product commit and no housekeeping workspace or PR.
        if out_of_scope:
            lines.append("  out-of-scope findings — the next command files each one as an issue:")
            lines.extend(f"  - {qid}: {title}" for qid, title in out_of_scope)
        elif unlisted:
            lines.append(
                "  out-of-scope findings, if any — the next command files each one as an issue"
            )
        files = (
            ", files the findings above" if out_of_scope
            else ", files the out-of-scope findings" if unlisted
            else ""
        )  # fmt: skip
        lines.append(
            f"  fr closeout feature --feature {shlex.quote(branch)}   # from the checkout "
            f"above: checks every Test Plan step has an outcome{files}, records the merge on "
            f"the {placement} branch and pushes it; nothing moves"
        )
        lines.append(
            "  if it holds, it names what to record first (each command it prints); record "
            "that, then run the same command again"
        )
        lines.append(f"  fr isolation down --branch {branch}   # from the base clone")
        return "\n".join(lines)

    # p4-r2: exact commands, not a "# on a housekeeping branch" comment that
    # leaves it to the reader to invent one — a fresh session with no memory
    # of this run could otherwise `fr archive` right here, in the
    # just-merged feature workspace, and commit to a dead branch.
    if out_of_scope:
        lines.append(
            f"  out-of-scope findings — `fr archive --issues` files one issue each and defers "
            f"the finding to it, {in_workspace}:"
        )
        lines.extend(f"  - {qid}: {title}" for qid, title in out_of_scope)
        lines.append(
            f"  fr archive --branch {branch} --issues {','.join(q for q, _ in out_of_scope)}   "
            f"# keep the ids you want filed; --no-issues files none"
        )
    else:
        lines.append(f"  fr archive --branch {branch}   # {in_workspace}")
    lines.append(
        "  git add -A && git commit -m "
        f"'{_commit_message(branch, plan_path)}' && git push -u origin {housekeeping_branch}"
    )
    from fr.hostclient import pr_command  # the forge's own CLI, never `gh` (gh#742)
    from fr.settle.instructions import CLOSEOUT_LINE

    lines.append(f"  open the housekeeping PR (e.g. `{pr_command(repo_root, 'fill')}`)")
    if (
        run_extras is not None
        and run_extras.spec_path
        and run_extras.has_test_plan
        and run_extras.test_plan_steps
    ):
        lines.append(
            "    its body carries the `Closes` and `Refs` lines printed by `fr closeout outcome`; "
            "keep `Refs` non-closing until the children are resolved"
        )
    lines.append(CLOSEOUT_LINE)  # spec 2026-11-23-pr-readiness-wait R10
    lines.append(f"  fr isolation down --branch {branch}")
    # gh#825: the brief brought the housekeeping workspace up, so it takes it
    # down too — after that PR merges, since `down` refuses unlanded work.
    lines.append(
        f"  fr isolation down --branch {housekeeping_branch}   "
        "# once the housekeeping PR has merged"
    )

    return "\n".join(lines)


def _effective_strategy_of(repo_root: Path, state: RunState) -> Callable[[Row], str]:
    """`row -> the strategy that holds it open`: its own `verify`, else what the
    run's spec section and shape default give it (the same resolution
    `holds_open_for_run` uses), else the placeholder `<strategy>` (p1-r1)."""
    from fr.requirements import run_spec
    from fr.verification.rows import shape_default, spec_verification
    from fr.verification.spec_section import SectionError

    verification = None
    spec_rel = run_spec(state)
    if spec_rel is not None:
        try:
            verification = spec_verification(repo_root, spec_rel, shape_default(repo_root, state))
        except SectionError, OSError:
            verification = None

    def strategy_of(row: Row) -> str:
        found = row.verify
        if found is None and verification is not None:
            found = verification.strategy(row)
        return found or "<strategy>"

    return strategy_of


def awaiting_live_lines(repo_root: Path, state: RunState, pr: str | None) -> list[str]:
    """One label-add command per issue the run's PR `Refs` that a post-merge,
    not-walk-verified row cites (spec 2026-10-06-verification-strategies §F,
    R17): that issue stays open until the walk, so it carries `fr:awaiting-live`
    and triage keeps it out of the ranked backlog. Each repo's add commands follow
    one command creating the label there, which may not exist yet (p4-r4). The PR
    body is read through the forge adapter, as `deliver` does (gh#742). Nothing when
    forge labels are off (`forge.labels: off` or `tracking: none`); an unreadable PR
    or matrix is said, never read as "nothing owed"."""
    from fr.acceptance.check import resolve_identity
    from fr.acceptance.fold import has_fragments, load_effective
    from fr.acceptance.model import AcceptanceError
    from fr.hostclient import FORGE_ERRORS, client_for, issue_command, label_command
    from fr.labels import FR_AWAITING_LIVE
    from fr.record.pr_body import holds_open_for_run, normalize_issue_ref, referenced_refs
    from fr.requirements import load_spec_matrix, run_spec
    from fr.settings import forge_allows

    header = "  issues the PR Refs whose post-merge row still awaits its walk:"
    if (
        pr is None
        or not has_fragments(repo_root)
        or not forge_allows(repo_root, "labels", lenient=True)
    ):
        return []
    try:
        matrix = load_effective(repo_root)
        if not any(row.issues for row in matrix.rows):
            return []
        identity = resolve_identity(matrix, repo_root)
        spec_rel = run_spec(state)
        spec_ref = load_spec_matrix(repo_root, spec_rel)[1] if spec_rel is not None else None
    except AcceptanceError as exc:
        return [f"  WARNING: awaiting-live labels not computed — the matrix is unreadable ({exc})"]
    holds = holds_open_for_run(repo_root, state, matrix, spec_ref)
    waiting = {
        normalize_issue_ref(issue, identity) or issue.lower()
        for row in matrix.rows
        if holds(row)
        for issue in row.issues
    }
    if not waiting:
        return []
    try:
        body = client_for(repo_root).pr_body(pr, cwd=repo_root)
    except FORGE_ERRORS as exc:
        return [
            f"  WARNING: could not read PR {pr} ({exc}), so the awaiting-live labels are not "
            "computed — add fr:awaiting-live by hand to each issue it Refs that a post-merge "
            "row still holds open"
        ]
    refd = sorted(
        {
            ref
            for written in referenced_refs(body)
            if (ref := normalize_issue_ref(written, identity))
        }
        & waiting
    )
    if not refd:
        return []
    # The label may not exist yet on the repo, and adding a missing label fails, so
    # each repo's add lines follow one create line (p4-r4).
    lines = [header]
    for repo in sorted({ref.split("#", 1)[0] for ref in refd}):
        lines.append("    " + label_command(repo_root, FR_AWAITING_LIVE, repo=repo))
        lines.extend(
            "    " + issue_command(repo_root, "issue-label", ref=ref, label=FR_AWAITING_LIVE.name)
            for ref in refd
            if ref.split("#", 1)[0] == repo
        )
    # The explicit move once a row is walked (spec 2026-10-11-debt-engine §D).
    walked = [
        row
        for row in matrix.rows
        if holds(row)
        and any((normalize_issue_ref(i, identity) or i.lower()) in refd for i in row.issues)
    ]
    if walked:
        strategy_of = _effective_strategy_of(repo_root, state)
        lines.append("  after each row's walk, record it (the row moves to `walked`):")
        feature = feature_flag(repo_root, spec=spec_rel)
        lines.extend(
            f"    fr acceptance set-status --id {row.id} --status walked --walk <log> "
            f"--harness <harness> --model <model> --strategy {strategy_of(row)} "
            f'--walk-outcome pass --notes "<what the walk proved>" {feature}'
            for row in walked
        )
    return lines


def closeout_brief(repo_root: Path, state: RunState) -> str:
    """A self-contained closeout brief for a run whose `deliver` step is done.

    Raises `CloseoutNotReadyError` otherwise, naming the cursor the run is
    actually on — `fr pickup --run` maps that to exit 2.
    """
    deliver = state.steps.get("deliver")
    if deliver is None or deliver.state != "done":
        raise CloseoutNotReadyError(
            f"run {state.run!r} is not ready for closeout — its cursor is "
            f"{state.cursor!r}, not a done `deliver`"
        )

    pr = _emitted(state, "pr")
    spec_path = _emitted(state, "spec")
    plan_path = _emitted(state, "plan")

    has_test_plan = False
    problem: str | None = None
    missing: list[tuple[int, str]] = []
    if spec_path:
        from fr.artifacts.paths import emitted_path
        from fr.spec import TestPlanHeadingError, find_test_plan_heading

        spec_file = emitted_path(repo_root, spec_path)  # below the artifact root (R1)
        try:
            has_test_plan = find_test_plan_heading(spec_file.read_text()) is not None
        except OSError:
            has_test_plan = False
        from fr.settings import disabled as _disabled

        if has_test_plan and _disabled(repo_root, "test_plan"):
            has_test_plan = False  # R7: the repo owes no Test Plan outcomes
        if has_test_plan:
            from fr.archive import missing_outcomes

            try:
                missing = [(s.n, s.text) for s in missing_outcomes(repo_root, spec_file)]
            except TestPlanHeadingError as e:
                problem = str(e)

    out_of_scope = run_out_of_scope(repo_root, state)

    run_extras = RunExtras(
        run_id=state.run,
        pr=pr,
        spec_path=spec_path,
        plan_path=plan_path,
        has_test_plan=has_test_plan,
        out_of_scope=out_of_scope,
        awaiting_live=awaiting_live_lines(repo_root, state, pr),
        test_plan_steps=missing,
        test_plan_problem=problem,
        tester_gated=has_test_plan and tester_gated(repo_root, state),
    )
    from fr.run.dod import dod_section

    brief = branch_closeout_brief(repo_root, state.branch, run_extras=run_extras)
    return "\n".join([brief, "", *dod_section(repo_root, state)[0]])


def _branch_out_of_scope(repo_root: Path, branch: str) -> tuple[list[tuple[str, str]], list[str]]:
    """`(findings, warnings)`: the out-of-scope findings of every run of `branch` in this
    checkout (`repo` placement), and each run of it whose findings are not listed."""
    from fr.artifacts.layout import layout_for
    from fr.journal.model import JournalParseError
    from fr.run.cursors import all_cursors
    from fr.run.model import RunStateError, parse_run_state

    layout = layout_for(repo_root, read_only=True)
    found: dict[str, str] = {}
    unread: list[str] = []
    named = re.compile(rf"^branch: ['\"]?{re.escape(branch)}['\"]?$", re.MULTILINE)
    theirs = [p for p in all_cursors(repo_root) if named.search(p.read_text(errors="replace"))]
    for path in theirs:
        try:
            found.update(run_out_of_scope(repo_root, parse_run_state(path.read_text())))
        except (RunStateError, JournalParseError, OSError, UnicodeDecodeError) as e:
            why = " ".join(str(e).split())
            unread.append(f"run {path.stem}: its out-of-scope findings are not listed ({why})")
    if not theirs and _holds_run(repo_root, branch, layout.path("run", "x").parent):
        unread.append(
            f"{branch} holds a run that this checkout does not have: pull the default branch once "
            "the PR has merged and print this brief again, or its out-of-scope findings are not "
            "listed"
        )
    return list(found.items()), unread


def _holds_run(repo_root: Path, branch: str, runs: Path) -> bool:
    """Whether the tip of `branch`, local or remote-tracking, holds a run cursor of its own."""
    remote = remote_name(repo_root)
    refs = [branch, *([f"{remote}/{branch}"] if isinstance(remote, str) else [])]
    where = runs.relative_to(repo_root).as_posix()
    line = "^branch: " + re.sub(r"([.$*\[\]^\\])", r"\\\1", branch) + "$"
    return any(
        ref_exists(repo_root, ref)
        and git_answer(repo_root, "grep", "-qG", "-e", line, ref, "--", where).returncode == 0
        for ref in refs
    )


def run_out_of_scope(repo_root: Path, state: RunState) -> list[tuple[str, str]]:
    """`(qualified id, title)` of the run's out-of-scope findings, spec journal, plan journal,
    then the debug journal of a run with no plan: the ids the close-out brief's `fr archive
    --issues` line names."""
    spec_path = _emitted(state, "spec")
    plan_path = _emitted(state, "plan")
    out: list[tuple[str, str]] = []
    if spec_path:
        out += _out_of_scope_findings(repo_root, "spec", spec_journal_slug(Path(spec_path).stem))
    if plan_path:
        out += _out_of_scope_findings(repo_root, "plan", Path(plan_path).name)
    if slug := debug_slug(state):
        out += _out_of_scope_findings(repo_root, "debug", slug)
    return out


def archive_issue_args(repo_root: Path, state: RunState) -> list[str]:
    """The `fr archive` filing flags the DevOps stage's stage 8 passes (spec
    2026-10-22-fr-ops R15, p4-r4): `--issues <qids>` for the run's out-of-scope findings,
    exactly as the close-out brief names them, or `--no-issues` when there are none or no
    tracker is configured (`tracking: none`), so the archive never stops to ask."""
    qids = [q for q, _ in run_out_of_scope(repo_root, state)]
    if not qids or _tracker_note(repo_root)[0] is not None:
        return ["--no-issues"]
    return ["--issues", ",".join(qids)]


def tester_gated(repo_root: Path, state: RunState) -> bool:
    """Whether the run holds a tester gate instance (spec 2026-11-29-tester-gate-walker
    R22): its exit names one, or a Test Plan step's effective gate is one. A spec or exit
    that cannot be read names none: the brief then keeps only the manual lines."""
    from fr.acceptance.model import AcceptanceError
    from fr.gates import GateInstance, is_instance
    from fr.ops.testplan import effective_step_gate
    from fr.requirements import run_spec
    from fr.settings import SettingsError
    from fr.spec import TestPlanHeadingError, test_plan_steps
    from fr.verification.exit import run_exit
    from fr.verification.spec_section import SectionError

    def is_tester(gate: str | None) -> bool:
        return gate is not None and is_instance(gate) and GateInstance.parse(gate).gate == "tester"

    gates: set[str] = set()
    try:
        gates = set(run_exit(repo_root, state).gates)
    except AcceptanceError, SectionError, SettingsError, OSError:
        pass  # the tags of the Test Plan still name an instance
    if any(is_tester(g) for g in gates):
        return True
    spec_rel = run_spec(state)
    if spec_rel is None:
        return False
    try:
        steps = test_plan_steps((repo_root / spec_rel).read_text(), source=spec_rel)
    except TestPlanHeadingError, OSError, ValueError:
        return False
    return any(is_tester(effective_step_gate(step, gates)) for step in steps)


def devops_gated(repo_root: Path, state: RunState) -> bool:
    """Whether the run's effective gates include an ops gate, `ops-pre` or an ops-post
    instance (spec 2026-10-22-fr-ops R13; tester-gate-walker R5; gates-and-queue R29a): its
    spec declares it, or its plan carries ops. An exit that cannot be read is not known to
    be ops-gated by its spec, but a plan with ops still is (the promotion needs no
    matrix), so a broken matrix never hides the stage."""
    from fr.acceptance.model import AcceptanceError
    from fr.gates import POST_MERGE_OPS_GATE, PRE_MERGE_GATE, gate_of
    from fr.ops.load import OpsLoadError, plan_has_ops
    from fr.verification.exit import run_exit, run_plan_dir
    from fr.verification.spec_section import SectionError

    try:
        ops_gates = {PRE_MERGE_GATE, POST_MERGE_OPS_GATE}
        return any(gate_of(g) in ops_gates for g in run_exit(repo_root, state).gates)
    except AcceptanceError, OpsLoadError, SectionError, OSError:
        try:
            plan_dir = run_plan_dir(repo_root, state)
        except AcceptanceError:
            return True  # which plan is the run's cannot be told: it may carry ops
        return plan_dir is not None and plan_has_ops(repo_root, plan_dir)


def _devops_stage_finished(repo_root: Path, run_id: str) -> bool:
    """Whether the DevOps stage's own host-side record (`fr ops gate`'s, outside every
    checkout) holds its last stage. The record is the operator's: an unreadable one is not
    finished, so the brief is printed as before."""
    from fr.ops.gate import STAGES, HostGateState, gate_state_path

    last = max(s.number for s in STAGES)
    return last in HostGateState(gate_state_path(repo_root, run_id)).stages()


def ops_gate_command(repo_root: Path, state: RunState) -> str | None:
    """The `fr ops gate` command an ops-gated run is served (gh#2195), for a hand-off or a
    brief: the whole stage for a planned run, only the `ops-pre` unit for a planless one. None
    when that unit holds nothing, and under stealth, where no obligation is published and so
    nothing can pass it."""
    from fr.gates import PRE_MERGE_GATE
    from fr.run.followup import is_planless

    command = f"fr ops gate --run {state.run}"
    if not is_planless(state):
        return command
    gates = _exit_gates(repo_root, state)
    if _stealth(repo_root) or (gates is not None and PRE_MERGE_GATE not in gates):
        return None
    return f"{command} --gate {PRE_MERGE_GATE}"  # unread gates: the command names the cause


def _exit_gates(repo_root: Path, state: RunState) -> tuple[str, ...] | None:
    """The gates the run's exit names, or None when it cannot be read."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.load import OpsLoadError
    from fr.verification.exit import run_exit
    from fr.verification.spec_section import SectionError

    try:
        return tuple(run_exit(repo_root, state).gates)
    except AcceptanceError, OpsLoadError, SectionError, OSError:
        return None


def _stealth(repo_root: Path) -> bool:
    from fr.artifacts.paths import STEALTH, outside_repo
    from fr.settings import SettingsError

    try:
        return outside_repo(repo_root) == STEALTH
    except SettingsError:
        return False


def _planless_ops_lines(repo_root: Path, state: RunState) -> list[str]:
    """The DevOps brief's instructions for a fix with no plan."""
    from fr.gates import is_instance
    from fr.ops.gate import pr_number
    from fr.run.followup import after_merge_route
    from fr.verification.lifecycle import stealth_unpublished

    pr = pr_number(_emitted(state, "pr"))
    if _stealth(repo_root):
        return ["", stealth_unpublished(state.run, pr or 0) + "."]
    lines = [
        "",
        "This run is a fix with no plan, so the DevOps stage runs only its pre-merge unit.",
    ]
    command = ops_gate_command(repo_root, state)
    if command is not None:
        lines += [
            "",
            "Before the merge, at a terminal on the harness host (it previews without --yes and",
            "acts with it):",
            "",
            f"    {command}",
        ]
    gates = _exit_gates(repo_root, state)
    if gates is None or any(is_instance(g) for g in gates):
        lines += [
            "",
            f"After the PR merges, do its post-merge work {after_merge_route(state.run, pr)}.",
        ]
    return lines


def devops_brief(repo_root: Path, state: RunState) -> str:
    """The DevOps brief `fr pickup --run` prints instead of the close-out brief for a run
    whose effective gates include `ops-post` (R16). The stage owns the merge check and the
    archive, so this brief has no verify-merge, STOP or archive line: one command."""
    deliver = state.steps.get("deliver")
    if deliver is None or deliver.state != "done":
        raise CloseoutNotReadyError(
            f"run {state.run!r} is not ready for its DevOps stage — its cursor is "
            f"{state.cursor!r}, not a done `deliver`"
        )
    from fr.run.dod import dod_section
    from fr.run.followup import is_planless

    pr = _emitted(state, "pr") or "(no PR recorded)"
    dod_text, dod = dod_section(repo_root, state)
    finished = _devops_stage_finished(repo_root, state.run)
    if finished and (dod is None or not dod.discharged):  # R19: never "complete" while owed
        owed = dod.owed() if dod is not None else ["the Definition of Done cannot be read"]
        return "\n".join([
            f"# DevOps stage: every stage ran, work still owed — run {state.run}",
            "",
            f"branch: {state.branch}",
            f"PR: {pr}",
            "",
            "The operator's DevOps stage record says every stage (1-8) ran, but the run's",
            "Definition of Done still owes:",
            "",
            *(f"  - {line}" for line in owed),
            "",
            "Each is discharged by its own evidence (a walk, an outcome, a ticked phase, a",
            "resolved owed entry); `fr run dod " + state.run + "` re-reads it.",
            "",
            *dod_text,
        ])  # fmt: skip
    if finished:  # gh#1275
        return "\n".join([
            f"# DevOps stage complete — run {state.run}",
            "",
            f"branch: {state.branch}",
            f"PR: {pr}",
            "",
            "The operator's DevOps stage record holds every stage (1-8): the ops ran, the",
            "PR merged, the gates were passed or handed off, and stage 8 opened the",
            "housekeeping PR that archives the run. A gate label still on the PR belongs to",
            "the Tester gate, whose walks are not this stage's. Nothing is left to run here.",
            "",
            "Reap the feature workspace:",
            "",
            f"    fr isolation down --branch {state.branch}",
            "",
            *dod_text,
        ])  # fmt: skip
    lines = [
        f"# DevOps stage — run {state.run}",
        "",
        f"branch: {state.branch}",
        f"PR: {pr}",
    ]
    for name in ("spec", "plan"):
        value = _emitted(state, name)
        if value:
            lines.append(f"{name}: {value}")
    if is_planless(state):
        return "\n".join([*lines, *_planless_ops_lines(repo_root, state), "", *dod_text])
    lines += [
        "",
        "This run's effective gates include an ops gate (`ops-pre`, `ops-post`), so its",
        "DevOps stage replaces the close-out: the stage owns the pre-merge ops, the merge,",
        "the post-merge ops, the ops-post Test Plan steps, the gate pass, the tester",
        "hand-off and the archive. It",
        "runs before or after the PR merges and resumes where it stopped. While a tester",
        "gate instance is still held, stage 8 only pushes the ops branch: once the last",
        "one has passed (`fr tester gate`, or by hand), run it again and it archives.",
        "",
        "Run, at a terminal on the harness host (it refuses a non-interactive shell; it",
        "previews without --yes and acts with it):",
        "",
        f"    {ops_gate_command(repo_root, state)}",
        "",
        "Judgement (reading OPEN reasons, attesting vs writing a check, confirming the",
        "merge): the fr-devops-gate skill.",
        "",
        *dod_text,
    ]
    return "\n".join(lines)
