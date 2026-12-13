"""One settle read of a branch's PR, shared by `fr pr settle` and the `deliver` witness
(spec 2026-11-23-pr-readiness-wait R2-R4, R8, R11).

PR discovery, the first `pr_view`, the gate set and the bounded poll, with the forge-error
rule stated once: only a `warn` or `rate_limit` forge error is transient (`SettlePending`,
exit 75); a host refusal, a 404 or an auth failure refuses (`SettleRefused`, exit 2). A
read the forge cannot make (`UnsupportedForgeOperation`) is the `unsupported` verdict, and
it takes effect before the no-open-PR refusal.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

from fr.settle.model import CiRequestNote, Modes, SettlePending, SettleRefused, Verdict

TRANSIENT_FORGE_KINDS: Final = frozenset({"warn", "rate_limit"})
"""`forge_error_kind`s a retry may answer: exit 75 on them, 2 on the rest."""


def origin_url(repo_root: Path) -> str | None:
    """`origin`'s URL as git reports it, or None when there is none or git cannot say."""
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(repo_root, "remote", "get-url", "origin")
    except GitUnavailableError:
        return None
    url = done.stdout.strip()
    return url if done.returncode == 0 and url else None


def names_no_forge(url: str | None) -> bool:
    """Whether *url* is a local path or a `file://` URL, which no forge serves. A URL with
    a scheme, or git's `host:path` form, names a host (spec R11, amended)."""
    if not url:
        return False
    if url.startswith("file://"):
        return True
    return "://" not in url and (":" not in url or url.startswith(("/", ".")))


def no_forge_verdict(repo_root: Path, modes: Modes) -> Verdict | None:
    """R11 (amended): `unsupported` for an origin that names no forge — recorded, never
    refused — decided before any forge client is built; None otherwise."""
    from fr.settle.evaluate import NO_FORGE_LINE, unsupported_verdict
    from fr.settle.target import local_head

    if not names_no_forge(origin_url(repo_root)):
        return None
    verdict = unsupported_verdict(modes, backend="", op="", head=local_head(repo_root))
    return verdict.model_copy(update={"lines": (NO_FORGE_LINE,)})


def forge_repo(slug: str | None, client: Any) -> str:
    """The forge repo to read: *slug* (the origin's `owner/repo`). With none, a backend
    that cannot read PRs (glab, tea: `UnsupportedBatchOps`) gets `""` and answers with
    R11's `unsupported` when asked; any other refuses (review p2-r3)."""
    from fr.ghclient import UnsupportedBatchOps

    if slug is not None:
        return slug
    if isinstance(client, UnsupportedBatchOps):
        return ""
    raise SettleRefused("cannot read the forge repository from the origin remote")


def ci_requester(
    repo_root: Path, client: Any, pr: int, request: Callable[..., Any] | None = None
) -> Callable[[], CiRequestNote | None]:
    """The poll's CI request (spec 2026-11-29-run-state-ci-cost R9): None (today's advice)
    when the repo declares no request label; else what `fr.ci_request.request_ci` (or
    *request*) did, a failure read as a request that started no run. A label fr cannot read
    is a note naming why, never "no label" (review l-errors-r2)."""

    def ask() -> CiRequestNote | None:
        from fr.ci_request import (
            CiRequestError,
            CiRequestMismatchError,
            deferral_mismatch,
            request_ci,
        )
        from fr.run.ci_evidence import CiEvidenceRefused, declared_request_label

        try:
            label = declared_request_label(repo_root)
        except CiEvidenceRefused as e:
            return CiRequestNote(
                label="",
                changed=False,
                did=f"fr cannot read the request label ({e}): fix that, then run "
                "`fr pr request-ci`",
                unreadable=True,
            )
        if label is None:
            why = deferral_mismatch(repo_root, None)  # review p3-r1: the branch's label
            if why is None:
                return None
            return CiRequestNote(label="", changed=False, did=why, mismatch=True)
        try:
            report = (request or request_ci)(repo_root, pr, client)
        except CiRequestMismatchError as e:
            return CiRequestNote(label=label, changed=False, did=str(e), mismatch=True)
        except CiRequestError as e:
            return CiRequestNote(label=label, changed=False, did=f"the request failed: {e}")
        if report.manual_lines:
            steps = ", ".join(report.manual_lines)
            return CiRequestNote(label=label, changed=False, did=steps, manual=True)
        return CiRequestNote(label=label, changed=report.changed, did=report.summary())

    return ask


def _label_or_none(repo_root: Path) -> str | None:
    """The declared request label, or None when there is none or fr cannot read it: it only
    names the label in a red line's deferral hint (review l-errors-r5)."""
    from fr.run.ci_evidence import CiEvidenceRefused, declared_request_label

    try:
        return declared_request_label(repo_root)
    except CiEvidenceRefused:
        return None


def read_verdict(
    repo_root: Path,
    client: Any,
    repo: str,
    branch: str,
    recorded: str | None,
    modes: Modes,
    *,
    wait: float,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> Verdict:
    """The verdict for *branch*'s PR (the run's *recorded* url first) after a poll of up
    to *wait* seconds. `SettleRefused` or `SettlePending` on a failure, as above."""
    from fr.ghclient import HostRefusedError, UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS, forge_error_kind
    from fr.settle import poll, target
    from fr.settle.evaluate import merged_verdict, unsupported_verdict

    no_ci = target.ci_none(repo_root)
    view: dict[str, Any] = {}
    try:
        found = target.open_pr(client, repo, branch, recorded)
        if isinstance(found, str):
            return merged_verdict(found, target.local_head(repo_root))
        pr, view = found
        gates = None
        if modes.ci.mode != "off" and not no_ci:
            gates = target.gate_names(repo_root, client, repo, str(view.get("base_ref") or ""))
        return poll.settle(
            client,
            repo,
            pr,
            gate_names=gates,
            modes=modes,
            ci_none=no_ci,
            wait=wait,
            clock=clock,
            sleep=sleep,
            committed_at=lambda sha: target.committed_at(repo_root, sha),
            first_view=view,
            request=ci_requester(repo_root, client, pr),
            deferral_label=lambda: _label_or_none(repo_root),
        )
    except UnsupportedForgeOperation as e:
        # Review p2-r2: with no head from the forge, the local HEAD, never an empty `@`.
        head = str(view.get("head_oid") or "") or target.local_head(repo_root)
        return unsupported_verdict(modes, backend=e.backend, op=e.op, head=head)
    except HostRefusedError as e:
        # A host trust refusal does not answer on a retry (fr.run.evidence.ci.ci_tests_witness).
        raise SettleRefused(f"the forge refused the host: {e}") from e
    except FORGE_ERRORS as e:
        if forge_error_kind(e) in TRANSIENT_FORGE_KINDS:
            raise SettlePending(f"the forge read failed, try again: {e}") from e
        raise SettleRefused(f"the forge refused the read: {e}") from e
