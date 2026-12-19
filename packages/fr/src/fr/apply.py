"""Apply a Diff to GitHub. The only mutation path in v2.

`apply()` is the single point through which any GH-side change flows.
It consumes a `Diff` (produced by `fr.diff.diff`), executes each
mutation through the `GhClient`, and accumulates failures rather than
short-circuiting — so one bad mutation doesn't strand the rest.

Properties enforced here:
  - **Idempotent.** Re-running with the same inputs is a no-op
    because diff() emits no mutations when state is already in sync.
  - **Managed-labels-only.** Operator labels are never touched;
    diff() filters by `MANAGED_LABEL_PREFIXES` and apply() trusts
    that filter.
  - **Dry-run is read-only.** `dry_run=True` returns the result
    without calling any mutation method.
  - **Confirmation is a CLI concern.** This library function executes
    every mutation it receives; the CLI wraps with prompt-before-
    destructive behavior. Don't add a `yes` flag here.
  - **Programmer errors propagate.** A novel `Mutation` subclass
    that we forgot to handle raises `_UnhandledMutationError` (subclass
    of `AssertionError`) and is NOT caught — those should crash the
    test suite rather than masquerade as a GH failure.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace

from fr.diff import (
    Diff,
    IssueBodyChange,
    IssueCreate,
    IssueLabelChange,
    IssueStateChange,
    Mutation,
    RepoLabelEnsure,
)
from fr.ghclient import GhClient, require_closable
from fr.parser import Plan
from fr.render import build_phase_to_issue, render_body

logger = logging.getLogger(__name__)


class _UnhandledMutationError(AssertionError):
    """Raised when apply() encounters a Mutation subclass it doesn't handle.

    Programmer error. Not caught by the failure-accumulation except clause.
    """


@dataclass(frozen=True)
class ApplyFailure:
    mutation: Mutation
    error: str


@dataclass(frozen=True)
class ApplyResult:
    applied: tuple[Mutation, ...]
    failures: tuple[ApplyFailure, ...]
    created_issues: dict[int, str]  # phase_number -> issue URL
    dry_run: bool
    not_attempted: tuple[Mutation, ...] = ()
    """The mutations never tried after a failed snapshot create stopped the run."""


def _execute_one(m: Mutation, gh: GhClient, created: dict[int, str]) -> None:
    """Dispatch a single mutation to the correct GhClient method.

    Side-effects only — appends to `created` for IssueCreate; raises
    `_UnhandledMutationError` if the type isn't handled (programmer error).
    """
    if isinstance(m, RepoLabelEnsure):
        gh.ensure_labels(m.repo, sorted(m.labels, key=lambda ld: ld.name))
    elif isinstance(m, IssueCreate):
        url = gh.create_issue(m.repo, title=m.title, body=m.body, labels=m.labels)
        created[m.phase_number] = url
    elif isinstance(m, IssueLabelChange):
        gh.edit_issue_labels(m.repo, m.issue_number, add=m.add, remove=m.remove)
    elif isinstance(m, IssueStateChange):
        gh.edit_issue_state(
            m.repo,
            m.issue_number,
            state=m.new_state,
            reason=m.close_reason,
        )
    elif isinstance(m, IssueBodyChange):
        gh.edit_issue_body(m.repo, m.issue_number, m.new_body)
    else:
        raise _UnhandledMutationError(f"unknown mutation type: {type(m).__name__}")


def apply(
    d: Diff,
    gh: GhClient,
    *,
    dry_run: bool = False,
    plan: Plan | None = None,
    skip_issue_create: bool = False,
) -> ApplyResult:
    """Execute the diff. On dry_run, return mutations without calling gh.

    When `plan` is supplied, in-flight predecessor Issue numbers are
    propagated forward: after an `IssueCreate` for phase N succeeds, any
    later pending `IssueCreate` whose phase depends on N has its body
    re-rendered with the now-known Issue number — fixing the
    `- Blocked by #<phase-number>` mis-gating in single-apply, multi-create
    runs. Callers that don't pass `plan` get the legacy behaviour (the
    phase-number fallback persists, which the operator sees as a broken
    ref and can re-dispatch).

    `skip_issue_create=True` strips `IssueCreate` mutations from the diff
    before applying and emits a WARNING for each one. The bridge tick
    uses this so the cron daemon never creates GitHub Issues — Issue
    creation is operator-only, via `fr apply --yes`. The default
    `False` keeps the operator path unchanged. See incident on
    2026-05-18 (sfv#196-#214 and sfv#216-#234).
    """
    if skip_issue_create:
        d = _filter_issue_creates(d)

    if dry_run:
        return ApplyResult(
            applied=d.mutations,
            failures=(),
            created_issues={},
            dry_run=True,
        )

    applied: list[Mutation] = []
    failures: list[ApplyFailure] = []
    created: dict[int, str] = {}

    # Diff can put labels, body and repo-wide label ensures before the close.
    # A refused preflight must leave the entire projection untouched.
    for change in d.mutations:
        if isinstance(change, IssueStateChange) and change.new_state == "CLOSED":
            try:
                require_closable(gh, change.repo, change.issue_number)
            except Exception as exc:  # noqa: BLE001 — same failure channel as writes
                failures.append(ApplyFailure(change, str(exc)))
    if failures:
        return ApplyResult((), tuple(failures), {}, False)

    pending: list[Mutation] = list(d.mutations)
    untried: tuple[Mutation, ...] = ()
    i = 0
    while i < len(pending):
        m = pending[i]
        try:
            _execute_one(m, gh, created)
            applied.append(m)
            if plan is not None and isinstance(m, IssueCreate):
                _rerender_dependent_creates(
                    plan, created, pending, i + 1, just_created_phase=m.phase_number
                )
        except _UnhandledMutationError:
            # Programmer error — don't mask it as a GH failure.
            raise
        except Exception as e:  # noqa: BLE001 — accumulate gh-side failures
            failures.append(ApplyFailure(mutation=m, error=str(e)))
            if plan is not None and plan.snapshot is not None and isinstance(m, IssueCreate):
                # The issue might exist. Do not send dependent bodies with guessed numbers.
                untried = tuple(pending[i + 1 :])
                break
        i += 1

    return ApplyResult(
        applied=tuple(applied),
        failures=tuple(failures),
        created_issues=created,
        dry_run=False,
        not_attempted=untried,
    )


def _filter_issue_creates(d: Diff) -> Diff:
    """Strip `IssueCreate` mutations from a diff; log a WARNING per skip.

    Used by the bridge tick — Issue creation is operator-only. The
    warning carries the rendered Issue title so the operator can spot
    which dispatch work is pending (run `fr apply --yes <plan>` to
    materialise it).
    """
    kept: list[Mutation] = []
    for m in d.mutations:
        if isinstance(m, IssueCreate):
            logger.warning(
                "phase %d: would have created Issue; skipping "
                "(operator-only via `fr apply --yes`) — title=%r",
                m.phase_number,
                m.title,
            )
            continue
        kept.append(m)
    return Diff(mutations=tuple(kept), suppressed=d.suppressed)


def _rerender_dependent_creates(
    plan: Plan,
    created: dict[int, str],
    pending: list[Mutation],
    start: int,
    *,
    just_created_phase: int,
) -> None:
    """After an IssueCreate lands, re-render the body of any later pending
    IssueCreate whose phase depends on `just_created_phase` so the
    `- Blocked by #N` line uses the freshly-known Issue number instead of
    the phase-number fallback.

    Bodies of phases that don't depend on the just-created one are
    left alone — they couldn't have changed.
    """
    phase_to_issue = build_phase_to_issue(plan, created)
    phase_by_number = {p.phase.number: p for p in plan.phases}
    for j in range(start, len(pending)):
        mut = pending[j]
        if not isinstance(mut, IssueCreate):
            continue
        phase = phase_by_number.get(mut.phase_number)
        if phase is None or just_created_phase not in phase.phase.depends_on:
            continue
        new_body = render_body(phase, plan, phase_to_issue=phase_to_issue)
        if new_body != mut.body:
            pending[j] = replace(mut, body=new_body)
