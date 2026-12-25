"""`fr closeout outcome` — one recorded outcome per Test Plan step (spec
2026-10-11-debt-engine §E, R17, R18) — and `fr closeout feature`, the quiet and stealth
close-out (spec 2026-12-03-metadata-off-product-branch R8, R9).

A close-out that skips a Test Plan step must say so: every step gets exactly
one outcome — ran (with its evidence), owed (with why), or n/a (with the
reason) — written to the spec journal as `test-plan-step-<n>`. Ran and n/a are
`discovery` entries, so they never read as operator decisions; owed is an
`owed` entry, which `fr archive` files as an `fr:owed` issue. `fr archive`
holds a plan whose spec has a step with no outcome (R19).
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape

from fr.commands.common import resolve_repo_root

err_console = Console(stderr=True, highlight=False)

closeout_app = typer.Typer(
    help="Close-out: one outcome per spec Test Plan step, and a feature's close-out.",
    no_args_is_help=True,
)

_RANGE_RE = re.compile(r"^(\d+)(?:-(\d+))?$")
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


def _refuse(message: str) -> typer.Exit:
    err_console.print(f"[red]{escape(message)}[/red] — nothing written", soft_wrap=True)
    return typer.Exit(2)


def _spec_of_run(root: Path, run_id: str) -> Path:
    from fr.archive import run_spec_path

    if not _RUN_ID_RE.match(run_id):
        raise _refuse(f"--run {run_id!r} is not a run id")
    spec = run_spec_path(root, run_id)
    if spec is None:
        raise _refuse(f"run {run_id!r}: no run cursor names a spec this repo holds")
    return spec


def _spec_arg(root: Path, value: str) -> Path:
    from fr.archive import resolve_local_spec

    spec = resolve_local_spec(root, value)
    if spec is None:
        raise _refuse(f"--spec {value!r} does not resolve to a spec in this repo")
    return spec


def _parse_range(value: str, count: int) -> list[int]:
    m = _RANGE_RE.match(value.strip())
    if m is None:
        raise _refuse(f"--step {value!r} is not N or N-M")
    lo = int(m.group(1))
    hi = int(m.group(2)) if m.group(2) else lo
    if lo < 1 or hi < lo or hi > count:
        raise _refuse(f"--step {value} is out of range — the Test Plan has steps 1-{count}")
    return list(range(lo, hi + 1))


@closeout_app.command("outcome")
def outcome(
    run: str | None = typer.Option(None, "--run", help="The run whose spec's Test Plan this is."),
    spec: str | None = typer.Option(
        None, "--spec", help="The spec instead of a run (a plan with no run cursor)."
    ),
    step: str = typer.Option(..., "--step", help="The step number, or a range N-M."),
    ran: bool = typer.Option(False, "--ran", help="The step ran; --evidence says what it showed."),
    owed: bool = typer.Option(False, "--owed", help="The step is owed; --why says why."),
    na: bool = typer.Option(False, "--na", help="The step does not apply; --reason says why."),
    evidence: str | None = typer.Option(None, "--evidence", help="--ran: what it showed."),
    why: str | None = typer.Option(None, "--why", help="--owed: why it is not done now."),
    reason: str | None = typer.Option(None, "--reason", help="--na: why it does not apply."),
    supersede: bool = typer.Option(
        False,
        "--supersede",
        help="Record over a step's existing outcome, owed included: a new entry the fold "
        "reads as latest (an owed one may already be filed as an fr:owed issue, so it is "
        "never overwritten silently).",
    ),
    harness: str = typer.Option(
        "operator", "--harness", help="--ran: the harness a named row's walk ran on."
    ),
    model: str = typer.Option("human", "--model", help="--ran: the model that walked it."),
    no_discharge: bool = typer.Option(
        False,
        "--no-discharge",
        hidden=True,
        help="Record over an owed step without resolving it (the DevOps stage).",
    ),
    pr_head: str | None = typer.Option(
        None,
        "--pr-head",
        hidden=True,
        help="--ran: the PR head whose own walks count toward no harness (the DevOps stage).",
    ),
    artifact_pin: str | None = typer.Option(
        None,
        "--artifact-pin",
        hidden=True,
        help="--ran with --pr-head, under quiet or stealth: the artifact pin whose walks "
        "count toward no harness either.",
    ),
) -> None:
    """Record one outcome for each Test Plan step in --step (R18).

    Exactly one of `--ran --evidence <text>`, `--owed --why <text>` or
    `--na --reason <text>`. A step that already has an outcome is refused, and
    nothing is written for any step of the range, unless `--supersede` is given; then a
    new entry is appended and the old one stays, as a journal is a log.

    `--ran` on a step whose `(rows: …)` pointer names acceptance rows also records a
    passing walk on each, in the same commit (spec 2026-11-27-ops-gate-truth R9):
    harness `--harness` (default `operator`), model `--model` (default `human`).
    """
    from fr.archive import OUTCOME_PREFIX, display_path, outcome_id, spec_slug_of
    from fr.journal.model import (
        journal_entries,
        owed_body,
    )
    from fr.ops.holds import fold_step_outcomes
    from fr.record import apply as engine
    from fr.record.model import JournalItem, Resolution, StepRecord
    from fr.spec import TestPlanHeadingError, test_plan_steps

    chosen = [name for name, on in (("ran", ran), ("owed", owed), ("na", na)) if on]
    if len(chosen) != 1:
        raise _refuse("give exactly one of --ran, --owed or --na")
    texts = {"ran": evidence, "owed": why, "na": reason}
    flags = {"ran": "--evidence", "owed": "--why", "na": "--reason"}
    kind = chosen[0]
    for other, text in texts.items():
        if other != kind and text is not None:
            raise _refuse(f"{flags[other]} goes with --{other}, not --{kind}")
    text = (texts[kind] or "").strip()
    if not text:
        raise _refuse(f"--{kind} needs {flags[kind]} <text>")
    if (run is None) == (spec is None):
        raise _refuse("give exactly one of --run or --spec")
    if artifact_pin is not None and pr_head is None:
        raise _refuse("--artifact-pin goes with --pr-head: both name evidence the stage excludes")

    root = resolve_repo_root()
    if run is not None:
        from fr.run.closeout import RunElsewhereError, run_checkout

        try:
            root = run_checkout(root, run)  # a quiet feature's run, from the base clone
        except RunElsewhereError as e:
            raise _refuse(str(e)) from e
    spec_path = _spec_of_run(root, run) if run is not None else _spec_arg(root, spec or "")
    _require_housekeeping_workspace(root, run, spec_path)
    try:
        steps = test_plan_steps(spec_path.read_text(), source=display_path(root, spec_path))
    except TestPlanHeadingError as e:
        raise _refuse(str(e)) from e
    if not steps:
        raise _refuse(f"{spec_path.name} has no `## Test Plan` section — nothing to record")
    numbers = _parse_range(step, len(steps))
    slug = spec_slug_of(spec_path)
    ledger = _merged_ledger(root)  # R8a: after the merge the outcome is recorded apart
    journal = _outcome_journal(root, slug, after=ledger is not None)
    folded = journal_entries(root, "spec", slug)  # the one before the merge, then the one after
    done = {e.id for e in folded if e.resolves is None and e.id.startswith(OUTCOME_PREFIX)}
    effective = fold_step_outcomes(folded)
    already = [outcome_id(n) for n in numbers if effective.get(n) is not None and not supersede]
    if already:
        raise _refuse(f"already recorded: {', '.join(already)} (--supersede records over it)")
    ids: dict[int, str] = {}
    for n in numbers:
        sid, k = outcome_id(n), 1
        while sid in done:  # an owed, or superseded, outcome keeps its entry
            k += 1
            sid = f"{outcome_id(n)}-{k}"
        ids[n] = sid

    selector = f"--run {run}" if run is not None else f"--spec {shlex.quote(spec or '')}"
    discharged, entries_before = (
        _owed_to_discharge(root, slug, journal, numbers)
        if kind in ("ran", "na") and pr_head is None and not no_discharge and ledger is None
        else ({}, [])
    )
    if ledger is not None and kind in ("ran", "na") and not no_discharge:
        # its owed entry is in the frozen root, which no write after the merge touches
        owed_steps = [n for n in numbers if effective.get(n) == "owed"]
        if owed_steps:
            typer.echo(
                f"note: step(s) {', '.join(map(str, owed_steps))} were owed at the merge; "
                "that owed "
                "entry stays as it was at the merge, and the outcome recorded now in its "
                "`after-merge/` supersedes it"
            )
    items = []
    for n in numbers:
        what = steps[n - 1].text
        sid = ids[n]
        if kind == "owed":
            how = (
                f"fr closeout outcome {selector} --step {n} --ran "
                "--evidence '<what it showed>' --supersede"
            )
            body = owed_body(what=what, why=text, how=how, key=f"spec:{slug}#step{n}")
            items.append(
                JournalItem.model_validate(
                    {"kind": "owed", "id": sid, "title": f"Test Plan step {n} owed", "body": body}
                )
            )
        else:
            label = "ran" if kind == "ran" else "n/a"
            field = "Evidence" if kind == "ran" else "Reason"
            items.append(
                JournalItem.model_validate(
                    {
                        "kind": "discovery",
                        "id": sid,
                        "title": f"Test Plan step {n}: {label}",
                        "body": f"Step: {what}\n\n{field}: {text}",
                    }
                )
            )
    walks = (
        _row_walks(
            root, run, spec_path, steps, numbers, text, harness, model, pr_head, artifact_pin
        )
        if kind == "ran"
        else None
    )
    try:
        applied = engine.apply_record(
            root,
            None,
            StepRecord(
                journal=tuple(items),
                resolves=tuple(
                    Resolution(id=owed_entry.id, state="fixed", body=text)
                    for owed_entry in discharged.values()
                ),
                acceptance=walks.items if walks else (),
            ),
            target=engine.RecordTarget(
                journal_scope="spec",
                journal_slug=slug,
                journal_file=journal,
                message=f"chore(fr): closeout {slug} — Test Plan step(s) {step} {kind}",
                feature=walks.feature if walks else None,
                discharges_owed=bool(discharged),
                ledger=ledger,
            ),
        )
    except engine.RecordRefusedError as e:
        raise _refuse(str(e)) from e
    for n in numbers:
        typer.echo(f"{ids[n]}: {'n/a' if kind == 'na' else kind}")
    for notice in applied.notices:  # a ledger push still pending among them (l-errors-r1)
        typer.echo(f"note: {notice}")
    if ledger is not None and kind in ("ran", "na") and not no_discharge:
        _frozen_guidance(root, folded, owed_steps)
    if discharged:
        from fr.commands.journal_cmd import discharge_filed

        for owed_entry in discharged.values():
            discharge_filed(root, entries_before, owed_entry, text)
    if not applied.committed:
        # Review p3-r3(b): the outcome is written but git does not hold it, and
        # `fr archive` refuses to move a spec journal with uncommitted outcomes. Said
        # before the close commands, so a failure there never hides it (l-errors-r10).
        rel = journal.relative_to(root).as_posix() if journal.is_relative_to(root) else journal
        typer.echo(
            f"warning: {rel} is uncommitted — fr archive will hold the plan until it is "
            "committed (commit it on a branch, not the default branch)"
        )
    if kind == "ran" and walks is None:
        for line in _walk_hints(root, run, spec_path, text, harness, model):
            typer.echo(line)
    if walks:
        from fr.acceptance.model import AcceptanceError
        from fr.acceptance.walks import close_commands

        for line in walks.lines:
            typer.echo(line)
        try:
            for before in walks.before:
                for line in close_commands(root, before):
                    typer.echo(line)
        except AcceptanceError as e:  # the outcome is recorded; only the commands are not
            err_console.print(
                "[red]the outcome is recorded, but its close commands cannot be read: "
                f"{escape(str(e))}[/red]",
                soft_wrap=True,
            )
            raise typer.Exit(2) from e


@closeout_app.command("feature")
def feature(
    feature: str = typer.Option(
        ..., "--feature", help="The feature to close out: its id (2026-12-widget) or its branch."
    ),
) -> None:
    """Close a merged feature out under quiet or stealth: one write to the placement branch.

    Checks that every Test Plan step has an outcome, files the run's out-of-scope findings
    as issues, appends the `merged:` record and pushes the placement branch once. No branch
    and no pull request on the product remote. A second run prints `already closed out`.
    A step with no outcome holds it: each reason and the command that records it are
    printed, and it exits 1 with nothing recorded on the placement branch. Exit 2: refused
    (the repo placement, an unmerged feature, a write that did not land). An issue filed
    before a hold or a refusal is listed: the next run reuses it.
    """
    from fr.closeout import CloseOutRefused, close_out, close_out_forge

    root = resolve_repo_root()
    forge, why = close_out_forge(root)
    try:
        result = close_out(root, feature=feature, forge=forge)
    except CloseOutRefused as e:
        if not e.filed:
            raise _refuse(str(e)) from e
        err_console.print(
            f"[red]{escape(str(e))}[/red] — nothing recorded on the placement branch",
            soft_wrap=True,
        )
        _print_filed(e.filed, err=True)
        raise typer.Exit(2) from e
    for note in result.notices:
        err_console.print(f"note: {escape(note)}", soft_wrap=True)
    short = (result.merged or "")[:12]
    if result.state == "already":
        typer.echo(f"already closed out: {result.feature} (merged at {short}); nothing written")
        return
    if result.state == "held":
        err_console.print(
            f"[red]held: the close-out of {escape(result.feature)} cannot finish; nothing "
            "recorded on the placement branch[/red]",
            soft_wrap=True,
        )
        _print_filed(result.filed, err=True)
        if forge is None and any("forge" in h.reason for h in result.holds):
            err_console.print(f"  (no forge: {escape(why)})", soft_wrap=True)
        for hold in result.holds:
            err_console.print(f"  - {escape(hold.reason)}", soft_wrap=True)
            for command in hold.commands:
                err_console.print(f"      {escape(command)}", soft_wrap=True)
        raise typer.Exit(1)
    _print_filed(result.filed, err=False)
    typer.echo(
        f"closed out: {result.feature} (merged at {short}) in one commit "
        f"{(result.commit or '')[:12]} on the placement branch, pushed; no product branch, "
        "no pull request"
    )


def _print_filed(filed: tuple[tuple[str, str], ...], *, err: bool) -> None:
    """One line per issue a close-out filed (or reused); on stderr beside a hold or a
    refusal, where the issues exist although nothing was recorded (review p5-r4)."""
    for qid, url in filed:
        line = f"  filed: {qid} -> {url}"
        if err:
            err_console.print(escape(line), soft_wrap=True)
        else:
            typer.echo(line)


def _merged_ledger(root: Path) -> Any:
    """The merged feature's `after-merge/` directory this checkout's outcomes go to (spec 2026-12-03
    R6, R8a, review p8-r3), or None: under `repo`, and while the feature has not merged."""
    from fr.placement import ledger
    from fr.settings import SettingsError

    try:
        return ledger.own_merged(root)
    except SettingsError as e:
        raise _refuse(f"cannot tell whether this feature has merged: {e}") from e


def _require_housekeeping_workspace(root: Path, run: str | None, spec_path: Path) -> None:
    """R6: under placement `repo` the outcome is committed with the close-out, and the
    default branch takes no such commit, so refuse there (or where fr cannot tell, as
    `fr archive` does, #1486) before anything is written."""
    from fr.archive import spec_slug_of
    from fr.artifacts.paths import outside_repo
    from fr.git import default_branch_answer

    if outside_repo(root) is not None:
        return
    on_default = default_branch_answer(root)
    if on_default is False:
        return
    if run is not None:
        from fr.run.closeout import run_housekeeping_branch

        try:
            housekeeping = run_housekeeping_branch(root, run)
        except (ValueError, OSError) as e:
            raise _refuse(f"the cursor of run {run} cannot be read: {e}") from e
    else:
        housekeeping = f"chore/closeout-{spec_slug_of(spec_path)}"
    isolation = (
        f"  fr isolation up --branch {escape(housekeeping)}   "
        "# then run this command again inside it"
    )
    if on_default is None:  # l-errors-r1: an unreadable default ref, not the default branch
        err_console.print(
            "[red]refusing to record: fr cannot tell whether HEAD is the default branch (its "
            "default ref or git cannot be read), and the outcome must be committed with the "
            "close-out.[/red]\n"
            "  git remote set-head origin -a   # or set checkout.defaultRemote\n" + isolation,
            soft_wrap=True,
        )
        raise typer.Exit(2)
    err_console.print(
        "[red]refusing to record on the default branch: the outcome must be committed "
        "with the close-out.[/red]\n" + isolation,
        soft_wrap=True,
    )
    raise typer.Exit(2)


@dataclass(frozen=True)
class _RowWalks:
    """What `--ran` adds for the rows its steps name (R9): one acceptance item per row,
    the fragment its amendments go to, the rows as they stood, and one line per row."""

    items: tuple[Any, ...]
    feature: str
    before: tuple[Any, ...]
    lines: tuple[str, ...]


def _row_walks(
    root: Path,
    run: str | None,
    spec_path: Path,
    steps: list[Any],
    numbers: list[int],
    evidence: str,
    harness: str,
    model: str,
    pr_head: str | None = None,
    artifact_pin: str | None = None,
) -> _RowWalks | None:
    """A passing walk on each row the steps in *numbers* name (R9), or `None` when they
    name none or acceptance is off (R8). Refuses, before anything is written, a named id
    that is not a row citing the spec, and a row whose effective strategy is `none`."""
    import datetime as _dt

    from fr.acceptance.fragment import fragment_slug_for_spec
    from fr.acceptance.model import Walk
    from fr.acceptance.walks import owed_harnesses, walk_verified
    from fr.record.model import AcceptanceItem
    from fr.verification.model import RESERVED

    named = {rid: n for n in reversed(numbers) for rid in steps[n - 1].rows}
    if not named:
        return None
    loaded = _spec_rows(root, run, spec_path)
    if loaded is None:
        return None
    spec_rel, citing, verification = loaded
    head = _head_walks(root, pr_head) if pr_head else {}
    for rid, walks in _pin_walks(root, artifact_pin).items():  # review p4-r4
        head.setdefault(rid, set()).update(walks)
    at = _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    items, before, lines = [], [], []
    for rid, n in sorted(named.items(), key=lambda kv: (kv[1], kv[0])):
        row = citing.get(rid)
        if row is None:
            raise _refuse(f"step {n} names row {rid!r}, which is not a row citing {spec_rel}")
        strategy = verification.strategy(row)
        if strategy is None or strategy == RESERVED:
            raise _refuse(f"row {rid!r} has strategy none: there is no walk to record")
        walk = Walk(strategy=strategy, harness=harness, model=model, outcome="pass", at=at,
                    evidence=f"Test Plan step {n}: {evidence}")  # fmt: skip
        after = row.model_copy(update={"walks": (*row.walks, walk)})
        mine = [w for w in after.walks if w not in head.get(rid, set())]  # R12: head-free
        owed = owed_harnesses(after, mine)
        if walk_verified(after.model_copy(update={"walks": tuple(mine)})):
            status, notes = "walked", f"walked by Test Plan step {n}: {evidence}"
            lines.append(f"{rid}: walked")
        else:
            status = row.status
            notes = "; ".join(x for x in (row.notes, f"walked on {harness}") if x)
            lines.append(f"{rid}: walk recorded on {harness}; still owed: {', '.join(owed)}")
        items.append(AcceptanceItem(id=rid, status=status, notes=notes, walk=walk))
        before.append(row)
    return _RowWalks(tuple(items), fragment_slug_for_spec(spec_rel), tuple(before), tuple(lines))


def _spec_rows(
    root: Path, run: str | None, spec_path: Path, *, strict: bool = True
) -> tuple[str, dict[str, Any], Any] | None:
    """`(spec path, the rows citing the spec by id, its verification)`, or `None` when
    acceptance is off (R8). Refuses on an unreadable settings, matrix or Verification
    section; with `strict=False` (the walk hints, printed after the outcome is recorded)
    that is `None` after one warning line (l-errors-r3)."""
    from fr.acceptance.model import AcceptanceError
    from fr.archive import display_path
    from fr.artifacts.layout import layout_for, repo_rel
    from fr.requirements import load_spec_matrix, rows_citing
    from fr.settings import SettingsError, disabled
    from fr.verification.rows import spec_verification
    from fr.verification.spec_section import SectionError

    spec_rel = display_path(root, spec_path)  # what a message shows until the layout is read

    def unreadable(e: Exception) -> None:
        if strict:
            raise _refuse(str(e)) from e
        # l-errors-r3: the outcome is recorded; say the hints could not be read
        typer.echo(
            f"warning: fr could not read the rows citing {spec_rel} ({e}); check walk-owed "
            "rows with fr acceptance status"
        )

    try:
        # Rows cite a spec by its id, which its path under `repo` says by itself.
        layout = layout_for(root, read_only=True)
        found = None if layout.archives else layout.id_of(spec_path)
        spec_rel = spec_rel if found is None else repo_rel(*found)
        if disabled(root, "acceptance"):
            return None
    except SettingsError as e:
        unreadable(e)
        return None
    try:
        matrix, spec_ref = load_spec_matrix(root, spec_rel)
        verification = spec_verification(root, spec_rel, _shape_default(root, run))
    except (AcceptanceError, SectionError, SettingsError) as e:
        unreadable(e)
        return None
    return spec_rel, {r.id: r for r in rows_citing(matrix, spec_ref)}, verification


def _walk_hints(
    root: Path, run: str | None, spec_path: Path, evidence: str, harness: str, model: str
) -> list[str]:
    """R9: for a `--ran` whose steps name no rows, one `fr acceptance set-status` line per
    row citing the spec that is `walk-owed`, to run if the step did walk it. Moves no row;
    prints nothing under `acceptance: off` or for a row on strategy `none`."""
    from fr.acceptance.amend import feature_flag
    from fr.acceptance.walks import owed_harnesses
    from fr.verification.model import RESERVED

    loaded = _spec_rows(root, run, spec_path, strict=False)
    if loaded is None:
        return []
    spec_rel, citing, verification = loaded
    feature = feature_flag(root, spec=spec_rel)
    lines: list[str] = []
    for rid, row in sorted(citing.items()):
        if row.status != "walk-owed":
            continue
        strategy = verification.strategy(row)
        if strategy is None or strategy == RESERVED:
            continue
        others = [h for h in owed_harnesses(row) if h != harness]
        status = row.status if others else "walked"
        lines.append(f"row {rid} is walk-owed; if this step walked it, record it:")
        if others:  # review p2-r3: a walk here leaves the row owed elsewhere
            lines.append(f"  (it stays {row.status}: still owed on {', '.join(others)})")
        lines.append(
            f"  fr acceptance set-status --id {rid} --status {status} "
            f"--walk {shlex.quote(evidence)} --harness {shlex.quote(harness)} "
            f"--model {shlex.quote(model)} --strategy {strategy} --walk-outcome pass "
            f"--notes '<what the walk proved>' {feature}"
        )
    return lines


def _pin_walks(root: Path, sha: str | None) -> dict[str, set[Any]]:
    """Row id -> the walks artifact pin *sha* carries (`fr.ops.placement.pin_walks`), none
    without one; an unreadable pin refuses."""
    if sha is None:
        return {}
    from fr.ops import placement
    from fr.ops.gate import StageFailed

    try:
        return placement.pin_walks(root, sha)
    except StageFailed as exc:
        raise _refuse(exc.why) from exc


def _head_walks(root: Path, sha: str) -> dict[str, set[Any]]:
    """Row id -> the walks *sha*'s acceptance fragments carry (R12), read with `git show`;
    an unreadable head or fragment refuses, never an empty exclusion."""
    import subprocess

    from fr.acceptance.model import AcceptanceError
    from fr.acceptance.walks import fragment_walks
    from fr.artifacts.layout import layout_for

    if not re.fullmatch(r"[0-9a-f]{7,64}", sha):
        raise _refuse(f"--pr-head {sha!r} is not a commit sha")

    def git(*args: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)

    # an unknown or unreachable head is a refusal, never "the head carries nothing"
    if git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:  # l-errors-r7
        raise _refuse(f"--pr-head {sha} is not a commit in this checkout; fetch it first")
    top = git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise _refuse(f"cannot read the PR head {sha}: {top.stderr.decode(errors='replace')}")
    toplevel = Path(top.stdout.decode().strip()).resolve()
    layout = layout_for(root, read_only=True)
    if not layout.archives:  # not in the product: the head cannot carry it
        return {}
    folder = layout.path("acceptance-fragment").resolve()
    rel = folder.relative_to(toplevel).as_posix()
    # the fragments the HEAD's tree holds, not the working tree's (l-security-r4)
    listed = git("-C", str(toplevel), "ls-tree", "-z", "--name-only", sha, "--", f"{rel}/")
    if listed.returncode != 0:
        raise _refuse(f"cannot list {rel} at the PR head {sha}")
    texts = []
    for name in sorted(p.decode() for p in listed.stdout.split(b"\0") if p):
        if not name.endswith(".yaml"):
            continue
        shown = git("-C", str(toplevel), "show", f"{sha}:{name}")
        try:
            if shown.returncode != 0:  # it was listed, so it is there: any failure refuses
                raise ValueError(shown.stderr.decode(errors="replace").strip())
            texts.append((name, shown.stdout.decode("utf-8")))
        except (ValueError, UnicodeDecodeError) as e:
            raise _refuse(f"the PR head's {name} cannot be read: {e}") from e
    try:
        return fragment_walks(texts)
    except AcceptanceError as e:
        raise _refuse(f"the PR head's fragments cannot be read: {e}") from e


def _shape_default(root: Path, run: str | None) -> str | None:
    """The run's shape default strategy, or `None` without a run. A run named with --run
    whose cursor cannot be read refuses (l-errors-r8): the strategy decides which walk is
    recorded, so it is never silently dropped."""
    if run is None:
        return None
    from fr.run.model import RunStateError, parse_run_state, run_path
    from fr.verification.rows import shape_default

    try:
        return shape_default(root, parse_run_state(run_path(root, run).read_text()))
    except (RunStateError, OSError) as e:
        raise _refuse(f"the cursor of run {run} cannot be read: {e}") from e


def _frozen_guidance(root: Path, entries: list[Any], steps: list[int]) -> None:
    """A frozen journal is not discharged here; print only safe manual instructions."""
    from fr.commands.journal_cmd import close_guidance
    from fr.journal.model import owed_filed_as
    from fr.ops.holds import effective_step_entries

    if steps:
        latest, filed = effective_step_entries(entries), owed_filed_as(entries)
        for n in steps:
            if ref := filed.get(latest[n].id):
                close_guidance(root, ref, at_merge=False)


def _owed_to_discharge(
    root: Path, slug: str, journal: Path, numbers: list[int]
) -> tuple[dict[int, Any], list[Any]]:
    """Step -> its latest owed entry that is still open (R7), for each step of *numbers* that
    has one: the entry a `--ran`/`--na` resolves `fixed`; with the journal's entries as read
    here, before the write (`discharge_filed`'s input). The entry is the step's by its key,
    under any name the spec has or had: its id is free. A journal that cannot be read refuses,
    before anything is written (l-errors-r4): read as empty, an owed step would be recorded
    over and never discharged."""
    from fr.artifacts.layout import layout_for
    from fr.journal.model import JournalParseError, open_owed_ids, owed_key, parse_journal

    try:
        entries = parse_journal(journal.read_text()) if journal.is_file() else []
    except (JournalParseError, OSError) as e:
        raise _refuse(f"the spec journal {journal.name} cannot be read: {e}") from e
    names = layout_for(root).known_as("spec", slug)
    steps = {f"spec:{name}#step{n}": n for name in names for n in numbers}
    still = set(open_owed_ids(entries))
    found = {}
    for entry in entries:
        if entry.id in still and (n := steps.get(owed_key(entry) or "")) is not None:
            found[n] = entry
    return found, entries


def _outcome_journal(root: Path, slug: str, *, after: bool) -> Path:
    """The spec journal an outcome goes in: the feature's own, or with *after* (it merged)
    the part recorded after the merge."""
    from fr.artifacts.layout import layout_for
    from fr.journal.model import journal_kinds

    parts = layout_for(root).journal_parts(journal_kinds("spec")[0], slug)
    return parts[-1] if after else parts[0]
