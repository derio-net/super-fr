"""The driver's reads for merged gated PRs outside every batch (spec
2026-11-28-tester-gate-auto-pass R1, R6, R7): `loose_ledgers` fills in the rows each such PR's
held gates hold, as the PR landed them (spec 2026-12-batch-landing-evidence R8), and reports
through the driver's once-only report.
"""

from __future__ import annotations

from collections.abc import Container
from dataclasses import replace
from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.triage import pr_gates
from fr.triage.baseline import LandingReadError, Unknown
from fr.triage.batch_drive_types import Action, LooseLedger
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.ledger import (
    Cursors,
    LedgerRead,
    gated_rows_at,
    read_cursors,
    read_into,
    unread_landing,
)
from fr.triage.model import Facts, Judgements
from fr.triage.runview import view_of

if TYPE_CHECKING:
    from fr.triage.wave_driver import WaveDriver

RepoRead = tuple[Checkout, str, Cursors | None] | TriageError
"""One repo's clone, its default branch's tip and, under `repo`, every cursor there (under quiet
and stealth each PR's cursor is read at its own landing); or why not."""


def _repo_read(driver: WaveDriver, repo: str) -> RepoRead:
    """*repo*'s fetched clone, `origin/<default>` and, under `repo`, its cursors there, once
    per pass for all its loose PRs. A
    repo with no clone of its own (no `--checkout` for it, or one whose origin is another
    repo) is a reason, never a read of another clone and never the pass's end."""
    from fr.commands.triage_batch_cmd import _checkout_refusal

    reason = _checkout_refusal(driver.path_of(repo), repo)
    if reason is not None:
        return TriageError(f"no clone of {repo} to read: {reason}")
    try:
        checkout = driver._fetched_reader(repo)
        tip = f"origin/{checkout.default_branch()}"
        shared = view_of(checkout).placement == paths.REPO
        return checkout, tip, read_cursors(checkout, tip) if shared else None
    except TriageError as exc:
        return exc


def _read(
    driver: WaveDriver,
    loose: LooseLedger,
    reads: dict[str, RepoRead],
    facts: Facts,
    judgements: Judgements,
) -> LedgerRead | Unknown | None:
    """*loose*'s gated rows through the one cursor that delivered it (R5), read as the PR
    landed them; why that commit cannot be told; None when they cannot be read (R6). A
    repo-level failure (no clone, a failed fetch) is reported once per repo and cause; a PR's
    own (two runs on its branch, a cursor recording another PR, an unreadable exit) once per
    PR, named `<repo>#<n>`, and cause."""
    repo = loose.repo
    if repo not in reads:
        reads[repo] = _repo_read(driver, repo)
    got = reads[repo]
    if isinstance(got, TriageError):
        driver._report_once(
            f"ledger\0{repo}\0{got}",
            f"cannot read the rows the gates of {repo}'s merged PRs outside a batch hold on "
            f"its default branch ({got}); no fr:awaiting-live label and no gate pass is "
            "planned for them",
        )
        return None
    checkout, tip, texts = got
    pr = facts.find_pr(repo, loose.number)
    assert pr is not None  # `loose_prs` took it from the collected gated PRs
    try:
        landing = driver._landing(facts, judgements, checkout, pr)
        if isinstance(landing, Unknown):
            return landing
        try:
            return gated_rows_at(  # the branch `pr_view` names: the gated copy may name none
                checkout, tip, landing.branch, texts=texts, blockers=True, baseline=landing,
            )  # fmt: skip
        except LandingReadError as exc:
            return unread_landing(landing, exc)
    except TriageError as exc:
        label = f"{repo}#{loose.number}"
        driver._report_once(
            f"ledger\0{label}\0{exc}",
            f"cannot read the rows {label}'s gates hold on its default branch ({exc}); "
            "no fr:awaiting-live label and no gate pass is planned for it",
        )
        return None


def loose_ledgers(
    driver: WaveDriver, facts: Facts, judgements: Judgements, unread: Container[str]
) -> tuple[LooseLedger, ...]:
    """Each loose gated PR of a repo the pass read, with its rows when the default branch can
    say (None otherwise: nothing is planned from an unknown). A drive narrowed with `--batch`
    reads none (R7)."""
    if driver.named:
        return ()
    out: list[LooseLedger] = []
    reads: dict[str, RepoRead] = {}
    for loose in pr_gates.loose_prs(facts, judgements.batches):
        if loose.repo in unread:
            continue
        read = _read(driver, loose, reads, facts, judgements)
        if read is None:
            out.append(loose)
            continue
        out.append(replace(loose, ledger=read_into(loose.ledger, read)))
    return tuple(out)


def act_loose(
    driver: WaveDriver, action: Action, facts: Facts, in_flight: int
) -> tuple[str, bool, int]:
    """R4: a loose PR's `awaiting-live` or `gate-pass` (`batch == ""`, `repo` set) runs the
    writer a batch's does. No claim holds it: `_held_now` holds only batch ids."""
    if action.kind == "awaiting-live":
        line, did = driver._label_awaiting(action, facts)
    else:
        line, did = driver._pass_gate(action, facts, action.repo)
    return line, did, in_flight
