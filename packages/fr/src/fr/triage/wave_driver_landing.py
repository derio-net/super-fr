"""The wave driver's landing baselines (spec 2026-12-batch-landing-evidence R5, R6, R8): the
commit each merged gated PR landed with, found once per pass for both routes (a batch's PR and
one outside every batch) and kept in `judgements.yaml` with `--yes`.

A repository's push log is read once in a pass, for all its PRs that have no kept record, and
only as far back as the oldest of them asks.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

from fr._hosts import redact_url
from fr.artifacts import paths
from fr.artifacts.view import ArtifactView
from fr.hostclient import FORGE_ERRORS
from fr.placement.pushlog import PushLog, PushLogReadError
from fr.settings import SettingsError
from fr.triage.baseline import (
    Baseline,
    LandedPr,
    Unknown,
    find_baseline,
    forge_cause,
    forge_url,
    log_source,
    push_log,
)
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.model import Facts, Judgements, PullRequest
from fr.triage.runview import view_of
from fr.triage.wave_driver_ports import DriverState
from fr.triage.wave_driver_reach import ForgeReadError


class LandingMixin(DriverState):
    """Where the driver reads a merged PR's gates: its landing baseline."""

    def _landing(
        self, facts: Facts, judgements: Judgements, checkout: Checkout, pr: PullRequest
    ) -> Baseline | Unknown:
        """*pr*'s landing baseline (R5): the record kept for it when it still holds, else
        found and remembered for `_keep_baselines`. A forge, a clone or a view that cannot say
        what was merged is a reason that may pass. The merge time is the gate-labelled copy's
        (`_merged_at`), the head branch `pr_view`'s: the REST client's gated copy names none. A
        PR whose head repository is another one (a fork, or one that is gone) is never this
        repository's run, whatever its branch is called: a reason that may pass."""
        kept = next((b for b in judgements.baselines if (b.repo, b.pr) == (pr.repo, pr.number)),
                    None)  # fmt: skip
        try:
            view = view_of(checkout)
        except TriageError as exc:
            return Unknown(f"the landing of PR #{pr.number} cannot be read ({exc})")
        by_hand = view.placement != paths.STEALTH  # a stealth target's forge takes no pass
        try:
            head, merge, branch, source = self._merged_of(facts, pr)
            if head and merge and source.lower() != pr.repo.lower():  # else: nothing named
                where = f"fork {source}" if source else "fork that is gone"
                return replace(Unknown(f"PR #{pr.number} comes from the {where}"), by_hand=by_hand)
            landed = LandedPr(pr.repo, pr.number, branch, head, merge, _merged_at(facts, pr))
            got = find_baseline(
                checkout, view, landed, kept=kept, log=lambda: self._push_log(facts, pr.repo, view)
            )
        except (TriageError, SettingsError) as exc:  # a `GitError` is a `TriageError`
            got = Unknown(f"the landing of PR #{pr.number} cannot be read ({exc})")
        except FORGE_ERRORS as exc:  # keyed on its kind: a forge's text changes (l-errors-r4)
            why = f"what PR #{pr.number} merged cannot be read"
            got = Unknown(f"{why} ({exc})", cause=f"{why} ({forge_cause(exc)})")
        found = got.record if kept is None else None
        if found is not None:
            self._found_baselines[pr.repo, pr.number] = found
        return got if isinstance(got, Baseline) else replace(got, by_hand=by_hand)

    def _merged_of(self, facts: Facts, pr: PullRequest) -> tuple[str, str, str, str]:
        """`(merged head, merge commit, head branch, head repository)` of merged *pr*, read once
        in the process: none changes after the merge. The branch is *pr*'s own when the forge
        names none; the head repository is "" for a fork that is gone."""
        key = (pr.repo, pr.number)
        if key not in self._merged_prs:
            live = self.client(facts, pr.repo).pr_view(pr.repo, pr.number)
            got = (
                str(live.get("head_oid") or ""),
                str(live.get("merge_commit") or ""),
                str(live.get("head_ref") or pr.head_ref),
                str(live.get("head_repo") or ""),
            )
            if not all(got):
                return got  # not remembered: the forge may name them on a later read
            self._merged_prs[key] = got
        return self._merged_prs[key]

    def _push_log(self, facts: Facts, repo: str, view: ArtifactView) -> PushLog:
        """The push log of *view*'s placement branch, one per repository and branch in a pass:
        the product's own `fr` under quiet, the tracking repository's branch under stealth."""
        remote, branch = log_source(view)
        url = forge_url(remote) if remote is not None else None
        slug = url.split("/", 3)[3] if url is not None else repo
        if (slug, branch) not in self._push_logs:
            read: Callable[[], Iterator[Any]]
            if remote is not None and url is None:
                read = _no_forge(remote)
            else:
                client = self.client(facts, repo) if url is None else self.ports.make_client(url)
                read = lambda: client.branch_moves(slug, branch)  # noqa: E731
            self._push_logs[slug, branch] = push_log(read)
        return self._push_logs[slug, branch]

    def _keep_baselines(self, facts: Facts, judgements: Judgements) -> None:
        """Write the records this pass found, and drop those of PRs that hold no post-merge
        gate any more, of a repository whose gated PRs this pass read whole (R5). A lost race
        with another writer skips the pass."""
        unread = {s.repo for s in facts.skipped} | {u.repo for u in facts.gated_unread}
        unread |= {w.target for w in facts.warnings if w.source == "gated-prs"}
        unread |= set(self._unread)
        # by the counted labels: a pass label that does not count, or was not counted, holds too
        held = {(p.repo, p.number) for p in facts.gated_counted(unread=True)}
        kept = [b for b in judgements.baselines if (b.repo, b.pr) in held or b.repo in unread]
        new = [r for k, r in sorted(self._found_baselines.items()) if k in held or k[0] in unread]
        if kept + new == list(judgements.baselines):
            return
        try:
            self.ports.save_baselines(
                self.target / "judgements.yaml", kept + new, read=judgements.baselines
            )
        except TriageError as exc:
            raise ForgeReadError(str(exc), code=2) from exc


def _merged_at(facts: Facts, pr: PullRequest) -> str | None:
    """*pr*'s merge time as the gate-labelled merged set holds it, else *pr*'s own: the first copy
    collect filed of a PR (an issue's, a judgement's) may lack it."""
    key = (pr.repo.lower(), pr.number)
    listed = [*facts.gated_prs, *facts.passed_prs]  # held, or held only by a pass that counts not
    gated = next((p for p in listed if (p.repo.lower(), p.number) == key), None)
    return (gated.merged_at if gated is not None else None) or pr.merged_at


def _no_forge(remote: str) -> Callable[[], Iterator[Any]]:
    def read() -> Iterator[Any]:
        raise PushLogReadError(f"the tracking repository {redact_url(remote)} is on no forge")

    return read
