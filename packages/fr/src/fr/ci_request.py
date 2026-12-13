"""Requesting CI on a PR — spec 2026-11-29-run-state-ci-cost R7-R10, §B.

A same-repo draft without the repo's request label (`.fr/ci.yaml`'s `request_label`) takes
`ci.yml`'s `deferred` lane: its `ci-ok` is cancelled, not passed. `request_ci` is the one
operation that lifts that: it adds the label to the PR (creating it on the repository when
it has none), then re-runs the Actions run holding the head's cancelled gate check when no
other check of its workflow and name replaces it. It never removes the label, and it re-runs
only a `pull_request` run of `ci.yml` holding a gate the PR's base declares (review p3-r5).
When the branch's own `.fr/ci.yaml` defers on a label the default branch does not declare,
it refuses (`CiRequestMismatchError`): a re-run would only defer again (review p3-r1).

Under quiet the label is `fr-config`'s, read at its freshly fetched tip (the file `ci.yml`
defers on), and fr writes it only while the forge enforces the approved-pull-request rule on
that branch (`fr.config.protection`): otherwise anyone who can push there would choose a label
fr adds (gh#2016).

Where fr may not write (`forge.labels: off`, an unprotected `fr-config`, stealth, a forge
other than GitHub) it writes nothing and returns the two lines a person would run instead
(`manual`), with the reason. Without a request label fr never requests CI, and says so.

The callers: `fr push` and `fr pr create` (`request_at_call_site`, which warns and goes on),
the debt sweep's PR opener, `fr pr request-ci`, and the CI witness and `fr pr settle`
(R9), which wait only when the request started a re-run (a `labeled` event starts no run).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml

from fr.ghclient import HostRefusedError, UnsupportedForgeOperation
from fr.hostclient import FORGE_ERRORS
from fr.labels import LabelDef

if TYPE_CHECKING:
    from fr.run.model import RunState
    from fr.settings.model import Settings

REQUEST_LABEL_COLOR = "1d76db"
REQUEST_LABEL_DESCRIPTION = "Runs CI on this draft PR: fr adds it when it needs CI"

_FORGE_FAILURES: tuple[type[Exception], ...] = (*FORGE_ERRORS, HostRefusedError)
"""A forge read or write that failed (as `fr.verification.labels` names them)."""

DELIVER_STEP = "deliver"
"""The step from which a run's pushes and PR want CI (R8)."""


class CiRequestError(Exception):
    """The request could not be made: a forge refusal, or a configuration fr cannot read."""


class CiRequestMismatchError(CiRequestError):
    """The branch's `.fr/ci.yaml` defers on a label the default branch does not declare, and
    the PR does not carry it: the label fr may add would not lift deferral (review p3-r1)."""


RERUN_EVENT = "pull_request"
RERUN_WORKFLOW = ".github/workflows/ci.yml"
"""The only runs fr re-runs (review p3-r5): `ci.yml`'s pull-request runs, the runs that defer."""


@dataclass(frozen=True)
class RequestReport:
    """What `request_ci` did (R7). `label` is `added`, `present` (the PR carried it), or
    `manual` (fr wrote nothing: `manual_lines` say what a person would do, and are empty
    when the repo declares no request label). `rerun` is the Actions run re-run, if any."""

    label: Literal["added", "present", "manual"]
    rerun: int | None = None
    manual_lines: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    """What fr did not check (review l-security-r3), or that no label is declared."""
    why: str = ""
    """Why fr wrote nothing, when `manual_lines` say what a person does (gh#2016)."""

    @property
    def changed(self) -> bool:
        """A re-run started: a new CI run is on its way. A label alone starts none, because
        `ci.yml` does not run on `labeled` (review p3-r2)."""
        return self.rerun is not None

    @property
    def did_something(self) -> bool:
        """The label was added or a re-run started: worth a line at a call site."""
        return self.label == "added" or self.rerun is not None

    def lines(self) -> list[str]:
        """The report as `fr pr request-ci` prints it (R10)."""
        rerun = str(self.rerun) if self.rerun is not None else "none"
        return [f"label: {self.label}", f"rerun: {rerun}", *self.manual_lines, *self.notes]

    def summary(self) -> str:
        """One clause naming what changed, for a pending line."""
        did = []
        if self.label == "added":
            did.append("label added")
        if self.rerun is not None:
            did.append(f"re-run {self.rerun} started")
        if self.why:
            return f"fr writes nothing here: {self.why}"
        return ", ".join(did) or "nothing changed"


def checkout_label(repo_root: Path) -> str | None:
    """The request label the checkout's own `.fr/ci.yaml` names, the file `ci.yml` reads
    (`scripts/ci_lane.py`); shown to a person under stealth, never trusted."""
    from fr.run.ci_evidence import CI_CONFIG

    try:
        data = yaml.safe_load((repo_root / CI_CONFIG).read_text("utf-8"))
    except OSError, UnicodeDecodeError, yaml.YAMLError:
        return None
    value = data.get("request_label") if isinstance(data, dict) else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def manual_lines(label: str, pr: int | None, why: str, run_ids: Sequence[int]) -> tuple[str, ...]:
    """The two lines a person runs where fr writes nothing (R7); *pr* None when fr could not
    tell the PR (review l-errors-r6)."""
    run = str(run_ids[0]) if run_ids else "<the cancelled run's id>"
    where = f"PR #{pr}" if pr is not None else "this branch's PR"
    return (
        f"fr writes nothing here ({why}): add the label {label} to {where}",
        f"then re-run its cancelled CI run: gh run rerun {run}",
    )


def _manual(label: str, pr: int, why: str, run_ids: Sequence[int]) -> RequestReport:
    lines = manual_lines(label, pr, why, run_ids)
    return RequestReport(label="manual", manual_lines=lines, why=why)


def _finished(check: dict[str, Any]) -> bool:
    return check.get("status") == "completed"


def _folded(names: Iterable[object]) -> set[str]:
    """Label names as GitHub compares them: case-insensitively (review p3-r4)."""
    return {str(n).strip().casefold() for n in names}


def deferral_mismatch(
    repo_root: Path,
    label: str | None,
    pr_labels: Iterable[object] | None = None,
    rev: str = "HEAD",
) -> str | None:
    """Why the default branch's *label* cannot lift this PR's deferral, or None (review
    p3-r1). `ci.yml` defers by the `request_label` of the PR's merge result, fr writes the
    default branch's (freshly fetched, l-errors-r4). The merge keeps the default's label
    unless the branch changed it since their merge base (`branch_changed_request_label`),
    so a mismatch is a branch at *rev* that changed it to one *label* is not, and
    *pr_labels* (when given) do not hold: a re-run would only defer again."""
    from fr.run.ci_evidence import (
        CI_CONFIG,
        CiEvidenceRefused,
        branch_changed_request_label,
        branch_request_label,
    )

    try:
        branch = branch_request_label(repo_root, rev)
    except CiEvidenceRefused:
        return None
    if branch is None or (label is not None and _folded([branch]) == _folded([label])):
        return None
    if pr_labels is not None and branch.casefold() in _folded(pr_labels):
        return None
    if not branch_changed_request_label(repo_root, rev, branch):
        return None  # the merge result takes the default branch's label: no mismatch
    return (
        f"this branch's {CI_CONFIG} defers on `{branch}`, which the default branch does not "
        f"declare: add `{branch}` to the PR by hand and run `fr pr request-ci`, mark the PR "
        "ready, or merge the default branch if it renamed the label"
    )


def _rerunnable(check: dict[str, Any]) -> bool:
    path = str(check.get("run_path") or "").split("@", 1)[0]
    return check.get("run_event") == RERUN_EVENT and path == RERUN_WORKFLOW


def deferred_runs(checks: Iterable[dict[str, Any]], gates: Sequence[str]) -> list[int]:
    """The `ci.yml` pull-request runs cancelled before their gate ran (journal finding
    p3-absent-ci-ok-not-requested): a deferred run force-cancels itself before `ci-ok`
    starts, so the sha holds NO gate check, only the run's other checks (`defer` cancelled,
    the rest skipped). Empty while any gate check is on the sha, and for a run that did not
    end cancelled (its conclusion, or a cancelled check of it) or that still runs."""
    every = list(checks)
    if not gates or any(c.get("name") in gates for c in every):
        return []  # no gate to answer: nothing is re-run (l-errors-r7)
    busy = {int(c.get("run_id") or 0) for c in every if not _finished(c)}
    found = {
        int(c.get("run_id") or 0)
        for c in every
        if _rerunnable(c) and (c.get("run_conclusion") == "cancelled" or _cancelled(c))
    }
    return sorted(r for r in found if r > 0 and r not in busy)


def _cancelled(check: dict[str, Any]) -> bool:
    from fr.run.ci_evidence import _superseded

    return _superseded(check)


def stranded_runs(checks: Iterable[dict[str, Any]], gates: Sequence[str]) -> list[int]:
    """The Actions runs to re-run (R7): each one a `pull_request` run of `ci.yml` (review
    p3-r5) holding a gate check that is cancelled, that no check of its workflow and name
    replaces, and whose run has nothing unfinished (a run still going cannot be re-run, and
    may yet replace it). With no gate check on the sha at all, the cancelled deferred runs
    (`deferred_runs`)."""
    from fr.run.ci_evidence import _superseded, _unreplaced

    every = list(checks)
    if not gates:
        return []  # no gate to answer: nothing is re-run (l-errors-r7)
    if not any(c.get("name") in gates for c in every):
        return deferred_runs(every, gates)
    busy = {int(c.get("run_id") or 0) for c in every if not _finished(c)}
    found = {
        int(c.get("run_id") or 0)
        for c in _unreplaced(every)
        if c.get("name") in gates and _superseded(c) and _rerunnable(c)
    }
    return sorted(r for r in found if r > 0 and r not in busy)


DEFER_JOB = "defer"
"""`ci.yml`'s deferral job (R4): a run whose `defer` check ran deferred, and one whose
`defer` check failed could not cancel itself, so its `ci-ok` fails (review l-errors-r5)."""


def _attempt(check: dict[str, Any]) -> int:
    value = check.get("run_attempt")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def deferred_again(checks: Iterable[dict[str, Any]], runs: Sequence[int]) -> list[int]:
    """The runs among *runs* that fr (or anyone) re-ran already and that deferred again: the
    latest attempt is above 1 and its `defer` job ran (review l-errors-r4). Re-running one of
    them once more would defer once more, without end, so `request_ci` refuses instead."""
    wanted = set(runs)
    return sorted(
        {
            int(c.get("run_id") or 0)
            for c in checks
            if int(c.get("run_id") or 0) in wanted
            and c.get("name") == DEFER_JOB
            and _finished(c)
            and str(c.get("conclusion") or "") not in {"", "skipped"}
            and _attempt(c) > 1
        }
    )


def failed_deferral(checks: Iterable[dict[str, Any]]) -> int | None:
    """The `ci.yml` pull-request run whose `defer` job failed (its force-cancel failed, so its
    `ci-ok` fails), or None (review l-errors-r5). fr never re-runs it: a failed gate is red
    CI, and fr re-runs only what was cancelled, so a person adds the label and re-runs it."""
    found = sorted(
        int(c.get("run_id") or 0)
        for c in checks
        if c.get("name") == DEFER_JOB
        and _rerunnable(c)
        and _finished(c)
        and c.get("conclusion") == "failure"
    )
    return found[0] if found else None


def deferral_failed_line(label: str | None, run_id: int | None) -> str:
    """The one wording for a deferred run whose cancel failed (review l-errors-r5); *run_id*
    None where the checks read name no run (`fr pr settle`)."""
    named = f"`{label}`" if label else "the request label (`request_label` in .fr/ci.yaml)"
    which = f" (run {run_id})" if run_id is not None else ""
    rerun = f"`gh run rerun {run_id}`" if run_id is not None else "the PR's checks page"
    return (
        f"a deferred run whose cancel failed{which}: add {named} with `fr pr request-ci`, "
        f"then re-run it ({rerun})"
    )


def _same_repo(view: dict[str, Any], repo: str) -> str | None:
    """Why PR *view*'s head is not in *repo*, or None when it is (review l-security-r2): fr
    labels and re-runs only a PR whose head lives in the base repository. An unknown head
    repository (a deleted fork, a client that does not say) is not this one."""
    head_repo = str(view.get("head_repo") or "")
    if head_repo and head_repo.casefold() == repo.casefold():
        return None
    return f"the PR's head is not in this repository ({head_repo or 'unknown head repository'})"


def _pr_rev(repo_root: Path, pr: int, head_oid: str) -> tuple[str | None, tuple[str, ...]]:
    """The commit whose `.fr/ci.yaml` the mismatch check reads (review l-security-r3): PR
    *pr*'s head, fetched when this clone lacks it, never the local HEAD for another PR. None,
    with a note saying so, when the head cannot be read. A view with no head reads HEAD."""
    from fr.git import GitUnavailableError, git_answer
    from fr.settle.target import _fetch

    if not head_oid:
        return "HEAD", ()

    def have() -> bool:
        try:
            return git_answer(repo_root, "cat-file", "-e", f"{head_oid}^{{commit}}").returncode == 0
        except GitUnavailableError:
            return False

    if have() or (_fetch(repo_root, head_oid) and have()):
        return head_oid, ()
    return None, (
        f"note: fr did not check PR #{pr}'s own .fr/ci.yaml for a request label of its own: "
        f"its head {head_oid[:12]} is not in this clone",
    )


def gate_names(repo_root: Path, client: Any, repo: str, base: str) -> list[str]:
    """The gates a re-run may answer: `.fr/ci.yaml` at the PR's base (`origin/<base>`, the
    default branch when *base* is empty) only, never HEAD's, so a branch never chooses what
    fr re-runs (review p3-r5); else the names *base* requires. Empty when neither names one
    (nothing is re-run then)."""
    from fr.run.ci_evidence import load_gate_checks

    declared = load_gate_checks(repo_root, f"origin/{base}" if base else "origin/HEAD")
    if declared is not None:
        return declared
    return list(client.required_check_names(repo, base)) if base else []


def _settings(repo_root: Path, settings: Settings | None) -> Settings:
    from fr.settings import SettingsError, load_settings

    if settings is not None:
        return settings
    try:
        return load_settings(repo_root).settings
    except SettingsError as e:
        raise CiRequestError(f"the settings cannot be read: {e}") from e


def _why_not(repo_root: Path, settings: Settings, client: Any) -> str | None:
    """Why fr may not write the request here, or None when it may (R7). Under quiet it may
    only while `fr-config`, which names the label, is protected (gh#2016); rules the forge
    does not answer for raise `CiRequestError`, as any failed read of the label does."""
    from fr.services.resolve import resolve_services
    from fr.settings import setting_block

    if settings.placement not in ("repo", "quiet"):
        return f"placement {settings.placement}"
    off = setting_block(settings.forge, "labels")
    if off is not None:
        return off
    forge = resolve_services(repo_root, lenient=True).forge.type
    if forge != "github":
        return f"the forge is {forge}"
    return _unprotected(repo_root, client) if settings.placement == "quiet" else None


def _unprotected(repo_root: Path, client: Any) -> str | None:
    """Why the quiet configuration branch's label is not trusted enough for fr to write it,
    or None when the forge enforces the approved-pull-request rule on that branch."""
    from fr.config.protection import Enforced, ProtectionReadError, protection_of
    from fr.config.space import config_space
    from fr.settings import SettingsError

    try:
        answer = protection_of(config_space(repo_root), client)
    except ProtectionReadError as e:
        raise CiRequestError(f"fr will not add the request label: {e}") from e
    except SettingsError as e:
        raise CiRequestError(f"cannot tell where the request label is declared: {e}") from e
    if isinstance(answer, Enforced):
        return None
    if answer is None:
        return "the configuration is not on a configuration branch"
    return (
        f"{answer.branch} on {answer.repo} is not protected ({answer.reason}), so fr does not "
        "trust the label it names; docs/merge-protection.md says how to protect it"
    )


def _none_declared(settings: Settings) -> str:
    """Why nothing was requested when no label is declared (gh#2016)."""
    from fr.config.space import CONFIG_BRANCH
    from fr.run.ci_evidence import CI_CONFIG

    where = {"repo": "on the default branch", "quiet": f"on origin/{CONFIG_BRANCH}"}.get(
        settings.placement, "in this checkout"
    )
    return (
        f"fr requests nothing: {CI_CONFIG} {where} declares no request_label, so fr knows of "
        "no label that starts CI on a draft"
    )


RESERVED_PREFIXES: tuple[str, ...] = ("fr-",)
"""Label prefixes fr owns beyond the managed ones (`fr-queue:*` and any later `fr-*`)."""


def reserved_label(name: str) -> str | None:
    """Why *name* is one of fr's own labels and may never be the request label, or None.

    fr writes the request label onto the PR itself, so a declared `approved-fr`, `gate:*`
    or queue label would be fr approving or releasing a PR (security review of phase 3).
    The vocabulary is read from where it is defined, never restated: every label
    `fr.labels` defines (`approved-fr`, `ready-fr`, the `fr:*` lifecycle, `manual`, the
    queue's words), the managed prefixes and bare names of `fr.diff` (`fr:`, `runner:`,
    `spec:`, `plan:`, `phase:`, `manual`), the exit labels' prefixes (`gate:`,
    `verification:`) and `fr-`. GitHub compares label names case-insensitively, so does this."""
    from fr import labels as fr_labels
    from fr.diff import MANAGED_BARE_LABELS, MANAGED_LABEL_PREFIXES

    folded = name.strip().casefold()
    own = {v.name.casefold() for v in vars(fr_labels).values() if isinstance(v, LabelDef)}
    own |= {n.casefold() for n in MANAGED_BARE_LABELS}
    if folded in own:
        return f"{name!r} is one of fr's own labels"
    prefixes = (
        *MANAGED_LABEL_PREFIXES,
        fr_labels.GATE_PREFIX,
        fr_labels.VERIFICATION_PREFIX,
        *RESERVED_PREFIXES,
    )
    hit = next((p for p in prefixes if folded.startswith(p.casefold())), None)
    if hit is not None:
        return f"{name!r} starts with {hit!r}, a prefix of fr's own labels"
    return None


def request_label_for(repo_root: Path, settings: Settings) -> str | None:
    """The request label the request adds (R6): `.fr/ci.yaml` on the default branch under
    `repo`, on `fr-config` under quiet (`declared_request_label`); under stealth the
    checkout's own file, shown to a person and never written. A label that is one of fr's own
    (`reserved_label`) is refused, before any write: `CiRequestError`, which every call site
    turns into a warning or a refusal."""
    from fr.run.ci_evidence import CI_CONFIG, CiEvidenceRefused, declared_request_label

    if settings.placement not in ("repo", "quiet"):
        label = checkout_label(repo_root)
    else:
        try:
            label = declared_request_label(repo_root)
        except CiEvidenceRefused as e:
            raise CiRequestError(str(e)) from e
    why = None if label is None else reserved_label(label)
    if why is not None:
        raise CiRequestError(
            f"{CI_CONFIG} declares request_label {label!r}, and fr will not add it: {why}. "
            "Declare a label of its own (for example `ci:run`)"
        )
    return label


def request_ci(
    repo_root: Path,
    pr: int,
    client: Any = None,
    *,
    settings: Settings | None = None,
    sha: str | None = None,
    rerun: bool = True,
) -> RequestReport:
    """Request CI on PR *pr* (R7): add the request label, then, with *rerun*, re-run the run
    holding the head's (or *sha*'s) unreplaced cancelled gate check. *client* is the repo's
    `GhClient` (`fr.hostclient.client_for` when None). A forge refusal raises
    `CiRequestError`; a branch label the default branch lacks, `CiRequestMismatchError`."""
    from fr._hosts import origin_slug
    from fr.run.ci_evidence import CiEvidenceRefused

    chosen = _settings(repo_root, settings)
    label = request_label_for(repo_root, chosen)
    if label is None:
        mismatch = deferral_mismatch(repo_root, None) if chosen.placement == "repo" else None
        if mismatch is not None:
            raise CiRequestMismatchError(mismatch)
        return RequestReport(label="manual", notes=(_none_declared(chosen),))
    why = _why_not(repo_root, chosen, client)
    repo = origin_slug(repo_root)
    if why is not None:
        return _manual(label, pr, why, _runs_to_name(repo_root, client, repo, pr, sha, why))
    if not repo:
        raise CiRequestError("cannot tell the GitHub repo (no `origin` remote)")
    try:
        if client is None:
            from fr.hostclient import client_for

            client = client_for(repo_root)
        view = client.pr_view(repo, pr)
        foreign = _same_repo(view, repo)
        if foreign is not None:
            return _manual(label, pr, foreign, [])
        have = view.get("labels")
        # Under quiet no feature branch declares a label of its own: nothing to compare.
        rev: str | None = None
        notes: tuple[str, ...] = ()
        if chosen.placement == "repo":
            rev, notes = _pr_rev(repo_root, pr, str(view.get("head_oid") or ""))
        mismatch = None if rev is None else deferral_mismatch(repo_root, label, have or (), rev)
        if mismatch is not None:
            raise CiRequestMismatchError(mismatch)
        if have is not None and label.casefold() in _folded(have):
            state: Literal["added", "present"] = "present"
        else:
            client.ensure_labels(
                repo, [LabelDef(label, REQUEST_LABEL_COLOR, REQUEST_LABEL_DESCRIPTION)]
            )
            client.edit_pr_labels(repo, pr, add=frozenset({label}), remove=frozenset())
            state = "added"
        head = sha or str(view.get("head_oid") or "")
        runs: list[int] = []
        if head and rerun:
            gates = gate_names(repo_root, client, repo, str(view.get("base_ref") or ""))
            checks = client.commit_checks(repo, head)
            runs = stranded_runs(checks, gates)
            again = deferred_again(checks, runs)
            if again:
                raise CiRequestError(
                    f"run {again[0]} was re-run and deferred again: ci.yml did not see "
                    f"`{label}` on PR #{pr}. fr does not re-run it once more; check the label "
                    f"on the PR, then re-run it by hand (`gh run rerun {again[0]}`)"
                )
        for run in runs:
            client.rerun_workflow_run(repo, run)
    except UnsupportedForgeOperation as e:
        return _manual(label, pr, f"the forge cannot: {e}", [])
    except _FORGE_FAILURES as e:
        raise CiRequestError(f"the forge refused the request: {e}") from e
    except CiEvidenceRefused as e:
        raise CiRequestError(str(e)) from e
    return RequestReport(label=state, rerun=runs[0] if runs else None, notes=notes)


def _runs_to_name(
    repo_root: Path, client: Any, repo: str | None, pr: int, sha: str | None, why: str
) -> list[int]:
    """The run ids a manual line can name: read (never written) from a GitHub forge when
    it answers; empty on any failure, or on another forge."""
    from fr.run.ci_evidence import CiEvidenceRefused

    if not repo or why.startswith("the forge is"):
        return []
    try:
        if client is None:
            from fr.hostclient import client_for

            client = client_for(repo_root)
        view = client.pr_view(repo, pr)
        head = sha or str(view.get("head_oid") or "")
        if not head:
            return []
        gates = gate_names(repo_root, client, repo, str(view.get("base_ref") or ""))
        return stranded_runs(client.commit_checks(repo, head), gates)
    except _FORGE_FAILURES:
        return []
    except UnsupportedForgeOperation, CiEvidenceRefused:
        return []


def reached_deliver(repo_root: Path, state: RunState) -> bool:
    """Whether *state*'s cursor is at `deliver` or a later step of its shape (R8). A shape
    without a `deliver` step, or one fr cannot read, has not reached it."""
    from fr.run.model import RunStateError
    from fr.run.steps import resolve_manifest_for_read
    from fr.workflow.model import WorkflowError

    try:
        manifest = resolve_manifest_for_read(repo_root, state, lambda _say: None)
    except RunStateError, WorkflowError, OSError:
        return False
    ids = [s.id for s in manifest.steps]
    cursor = next(
        (s.id for s in manifest.steps if state.cursor in {s.id, *(m.id for m in s.steps)}),
        None,
    )
    if DELIVER_STEP not in ids or cursor is None:
        return False
    return ids.index(cursor) >= ids.index(DELIVER_STEP)


def wants_ci(repo_root: Path, runs: Sequence[RunState], *, no_run: bool) -> bool:
    """Whether a command on this branch requests CI (R8): a run at `deliver` or later, or,
    when *no_run* is True, a branch with no run at all (a PR fr opens outside a run)."""
    if not runs:
        return no_run
    return any(reached_deliver(repo_root, s) for s in runs)


def request_at_call_site(
    repo_root: Path,
    say: Callable[[str], None],
    *,
    pr: int | None = None,
    branch: str | None = None,
    client: Any = None,
    request: Callable[..., RequestReport] | None = None,
    witness: bool = True,
    rerun: bool = True,
) -> RequestReport | None:
    """R8's call sites (`fr push`, `fr pr create`, the debt sweep's opener): request CI on
    PR *pr*, or on *branch*'s open PR, and say what happened. A failed request is a warning
    and never stops the command. *witness* says whether a CI witness follows (a run at
    `deliver`), which asks again; where none does the warning names `fr pr request-ci`
    (review p3-r6). *rerun* False adds only the label: `fr push` about to move the head,
    whose own run would cancel a re-run (review p3-r3). None when nothing was requested (no
    PR open yet, or the request failed)."""
    from fr._hosts import origin_slug

    def again() -> str:
        if witness:
            return "the CI witness asks again"
        where = f"--pr {pr}" if pr is not None else "on the branch"
        return f"run `fr pr request-ci {where}` to ask again"

    try:
        label = request_label_for(repo_root, _settings(repo_root, None))
        if label is None and deferral_mismatch(repo_root, None) is None:
            return None  # without a request label fr never requests CI, and reads nothing
        if pr is None:
            repo = origin_slug(repo_root)
            if not repo or branch is None:
                return None
            if client is None:
                from fr.hostclient import client_for

                client = client_for(repo_root)
            found = client.open_pr_in_repo(repo, branch)  # never a fork's (l-security-r2)
            if not found:
                return None
            pr = int(found["number"])
        report = (request or request_ci)(repo_root, pr, client, rerun=rerun)
    except CiRequestMismatchError as e:
        say(f"warning: fr did not request CI on PR #{pr}: {e}")
        return None
    except _FORGE_FAILURES as e:
        say(f"warning: fr could not request CI on the PR ({e}); {again()}")
        return None
    except (CiRequestError, UnsupportedForgeOperation) as e:
        say(f"warning: fr could not request CI on the PR ({e}); {again()}")
        return None
    if report.did_something:
        say(f"requested CI on PR #{pr}: {report.summary()}")
    for line in report.manual_lines:
        say(line)
    return report


FRAGMENT_JOB = "change-fragment"
"""`ci.yml`'s change-fragment gate (spec 2026-12-09-quiet-cutover R54)."""


def rerun_failed_gate(
    repo_root: Path, branch: str, *, job: str = FRAGMENT_JOB, client: Any = None
) -> str | None:
    """Re-run the failed *job* of *branch*'s open PR at its head (p5-r9): under quiet `fr
    change add` pushes `fr` alone, which starts no run on the PR, so a gate that already failed
    for want of the fragment would stay red. Best effort: a line saying what happened, or None
    when there is nothing to re-run (no PR in this repository, no failed *job*). Never raises
    for the forge: a refusal is a line naming `gh run rerun <id> --failed`."""
    from fr import _hosts
    from fr.run.ci_evidence import CiEvidenceRefused

    repo = _hosts.origin_slug(repo_root)
    if not repo:
        return None
    manual = f"re-run the PR's failed `{job}` job by hand (`gh run rerun <id> --failed`)"
    try:
        if client is None:
            from fr.hostclient import client_for

            client = client_for(repo_root)
        found = client.open_pr_in_repo(repo, branch)  # never a fork's (l-security-r2)
        if not found:
            return None
        pr = int(found["number"])
        head = str(client.pr_view(repo, pr).get("head_oid") or "")
        if not head:
            return None
        runs = sorted(
            {
                int(c.get("run_id") or 0)
                for c in client.commit_checks(repo, head)
                if c.get("name") == job
                and _rerunnable(c)
                and _finished(c)
                and c.get("conclusion") == "failure"
            }
            - {0}
        )
        for run in runs:
            client.rerun_failed_jobs(repo, run)
    except _FORGE_FAILURES as e:
        return f"warning: fr could not re-run `{job}` ({e}); {manual}"
    except (UnsupportedForgeOperation, CiEvidenceRefused) as e:
        return f"warning: fr could not re-run `{job}` ({e}); {manual}"
    if not runs:
        return None
    return f"re-ran the failed `{job}` job of PR #{pr} (run {', '.join(map(str, runs))})"
