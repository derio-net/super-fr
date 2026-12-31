"""The wave driver's per-repo and per-PR reads (spec 2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from functools import partial
from typing import Any

from rich.markup import escape

from fr.artifacts import paths
from fr.ghclient import GhClient
from fr.reason_text import exc_reason
from fr.triage.approval import ApprovalVerdict, PatchIdOf, Told, dated, undecided
from fr.triage.approved_fragment import (
    FragmentReader,
    NoFragments,
    PassFragments,
)
from fr.triage.approved_fragment import Unread as FragmentUnread
from fr.triage.batch import (
    BatchStage,
    Obligations,
    Unread,
    allowed_authors,
    batch_branch,
    batch_repo,
    batch_workflow,
    distrust,
    last_dispatch,
    recorded_branch,
    resolve_launch,
)
from fr.triage.batch_drive import (
    ARCHIVE_PREFIXES,
    IdleSession,
    attributed,
    checks_verdict,
    closeout_event,
    closeout_item_id,
    housekeeping_branch,
    idle_session,
    is_archived,
)
from fr.triage.batch_drive_types import Action, ChecksVerdict, LivePr
from fr.triage.batch_merge import pr_checks_verdict
from fr.triage.batch_preflight import _orchestrator as _orchestrator
from fr.triage.batch_preflight import _with_runner as _with_runner
from fr.triage.ci_rerun import gates_for, read_verdict
from fr.triage.drive_errors import DriverRefusal, TransientPassFailure, classify
from fr.triage.errors import TriageError
from fr.triage.gated_merged import Typed
from fr.triage.gitseam import Checkout, GitError, NotAClone, origin_or_none
from fr.triage.model import (
    Batch,
    CloseoutEvent,
    Facts,
    Launch,
    PullRequest,
)
from fr.triage.prerequisites import (
    NoCloneError,
    StartProof,
    pass_proofs,
    runs_here,
    unread_wait,
)
from fr.triage.runview import view_of
from fr.triage.session_tabs import batch_sessions
from fr.triage.wave_driver_ports import DriverState
from fr.triage.wave_driver_reach import ForgeReadError


def _closeout_head(batch: Batch) -> str:
    """`chore/closeout-<batch branch with / as ->`: the close-out head only *batch*
    can produce, from the branch it was last dispatched on."""
    last = last_dispatch(batch)
    return housekeeping_branch(last.branch if last else batch_branch(batch), None, None)


def _judge(
    client: GhClient,
    repo: str,
    pr: LivePr,
    counts: Mapping[str, int] | None,
    ci_none: bool,
    head: str | None = None,
) -> tuple[ChecksVerdict, tuple[str, ...]]:
    """*pr*'s checks verdict, read now: the collected counts stand in for every check
    only while the PR is still at the head they were collected for (*head*, read
    fresh); otherwise every check is read live."""
    if counts is not None and (head is None or head == pr.head):
        return checks_verdict(client.pr_required_checks(repo, pr.number), counts, ci_none=ci_none)
    return pr_checks_verdict(client, repo, pr.number, ci_none=ci_none)


def _pinned(
    client: GhClient,
    repo: str,
    pr: LivePr,
    counts: Mapping[str, int] | None,
    *,
    ci_none: bool,
) -> LivePr:
    """*pr* as the archive step may merge it (p2-r6, security): the head is read, then
    the checks, then the head again, so the verdict is for the head the merge is pinned
    to. A head that moved between the two reads is `pending` this pass, never green; the
    base and `mergeable` are the second read's, for the head it reports."""
    before = client.pr_view(repo, pr.number)
    head = str(before.get("head_oid") or pr.head)
    verdict, failing = _judge(client, repo, pr, counts, ci_none, head)
    after = client.pr_view(repo, pr.number)
    if str(after.get("head_oid") or head) != head:
        verdict, failing = "pending", ()
    return replace(_viewed(pr, after), head=head, checks=verdict, failing=failing)


def _viewed(pr: LivePr, view: Mapping[str, Any]) -> LivePr:
    """*pr* with the base, head and `mergeable` a fresh `pr_view` read reports: the
    verdict and the head it describes come from the same read (p2-r6)."""
    return replace(
        pr,
        base=str(view.get("base_ref") or ""),
        head=str(view.get("head_oid") or pr.head),
        mergeable=str(view.get("mergeable") or ""),
        merge_state=str(view.get("merge_state") or ""),
    )


def _no_patch_id(pr: int, head: str, *, fresh: bool = False) -> str | None:
    """The reader for a repo whose clone cannot be read: every approval by `reaches`."""
    return None


class _NotedPatchIds:
    """*reader*, whose unread answers are *noted* (PR, head, why): an approval is held on
    either of them. It keeps the reader's `clean_since`: without one, an approval is judged
    with no succession check at all. *fragments* is the pass's change-fragment reader (spec
    2026-12-batch-release-fragment-pin R9): required, so no wrapped reader drops it; None only
    when the placement was read and keeps the fragment in the PR's diff."""

    def __init__(
        self,
        reader: PatchIdOf,
        noted: Callable[[int, str, str], None],
        fragments: PassFragments | None,
    ) -> None:
        self._reader, self._noted = reader, noted
        since = getattr(reader, "clean_since", None)
        self.clean_since = None if since is None else partial(self._since, since)
        self.fragments = fragments

    def __call__(self, pr: int, head: str, *, fresh: bool = False) -> str | None:
        found = self._reader(pr, head, fresh=fresh)
        if not found:
            self._note(pr, head)
        return found

    def _note(self, pr: int, head: str) -> None:
        self._noted(pr, head, getattr(self._reader, "unread", {}).get((pr, head), ""))

    def _since(
        self, since: Callable[[int, str, str], bool | None], pr: int, approved: str, head: str
    ) -> bool | None:
        clean = since(pr, approved, head)
        if clean is None:
            self._note(pr, head)
        return clean


class ReadsMixin(DriverState):
    """The wave driver's per-repo and per-PR reads."""

    def _default_branch(self, repo: str) -> str:
        """*repo*'s default branch, the only base a close-out or archive PR may have; ""
        when the clone cannot say, which matches no base."""
        try:
            return self._reader(repo).default_branch()
        except TriageError as exc:
            self._unreadable(repo, exc)
            return ""

    def _hand_closeout(self, facts: Facts, repo: str, batch: Batch) -> LivePr | None:
        """The close-out PR started by hand for *batch*, merged first, else open: the
        one on `chore/closeout-<batch branch>`, a head only this batch produces, the
        attribution the archive step already trusts (gh#912). A closed one is
        abandoned and attributes nothing. Only a `trusted` PR is adopted (gh#936):
        batch branch names are predictable, and an adopted open PR is merged by the
        archive step once green, so a fork's or a foreign author's never is."""
        client, allowed = self.client(facts, repo), allowed_authors(repo, facts)
        found = [
            p
            for p in self.ports.live_head_prs(client, repo, _closeout_head(batch), allowed)
            if p.trusted
        ]
        for state in ("MERGED", "OPEN"):
            pick = next((p for p in found if p.state == state), None)
            if pick is not None:
                return pick
        return None

    def _cancelled_only(self, client: GhClient, repo: str, pr: LivePr, handed: bool) -> LivePr:
        """*pr* with the re-run verdict its failing CI asks for (batch-driver-resilience
        R12-R14); unchanged when it is not failing or was handed back at this head. A read
        the forge refuses leaves it None: red, as today."""
        if pr.checks != "failing":
            return pr
        root = self.path_of(repo)
        verdict = read_verdict(
            client, repo, pr.head, lambda: gates_for(root, client, repo, pr.base),
            self._rerun_memo, self.ports.say, handed=handed,
        )  # fmt: skip
        return pr if verdict is None else replace(pr, rerun=verdict)

    def _landing_view(self, facts: Facts) -> Callable[[str, int], Mapping[str, Any]]:
        """`pr_view` of a prerequisite's merged PR, kept for the process once it names its
        merge commit (2026-12-batch-prerequisite-ancestry R1): a merged PR never changes. Any
        other answer, a failure too, is kept for this view alone (one per pass, p2-r17)."""
        other: dict[tuple[str, int], Mapping[str, Any] | Exception] = {}

        def view(repo: str, number: int) -> Mapping[str, Any]:
            if (repo, number) in self._landings:
                return self._landings[repo, number]
            if (repo, number) not in other:
                try:
                    answer = self.client(facts, repo).pr_view(repo, number)
                except Exception as exc:  # noqa: BLE001 — raised again, read on the next pass
                    other[repo, number] = exc
                else:
                    merged = answer.get("state") == "MERGED" and answer.get("merge_commit")
                    (self._landings if merged else other)[repo, number] = answer
            got = self._landings.get((repo, number)) or other[repo, number]
            if isinstance(got, Exception):
                raise got
            return got

        return view

    def _proofs(
        self,
        facts: Facts,
        batches: Sequence[Batch],
        chosen: Sequence[Batch],
        stages: Mapping[str, str],
        labels: Mapping[str, tuple[str, ...] | None],
        lifecycle: Mapping[str, Obligations],
    ) -> dict[str, StartProof]:
        """The landings' proofs of the chosen batches that could start (R1-R6), asked every
        pass. A remote runner's start is never read (R3). A proposed batch that waits on typed
        obligations no read answered is said held, once per batch and cause (R12)."""

        def local(batch: Batch) -> bool:
            try:
                return runs_here(batch, facts, self.adapter.runner_for(batch))
            except TriageError:
                return True  # refused: never dispatched by this driver, `refused` holds it

        proofs = pass_proofs(
            chosen, batches, facts, stages=stages, labels=labels, lifecycle=lifecycle,
            view=self._landing_view(facts), clone=self._proof_clone, local=local,
            scope=tuple(self.scope_args),
        )  # fmt: skip
        by_id = {b.id: b for b in batches}
        for b in chosen:  # p2-r10, p2-r19, p2-r20: each hold asked again, counted on its own
            if (p := proofs.get(b.id)) and p.hold and (repo := batch_repo(b, facts)):
                self._hold_again[f"{b.id}\0{p.hold.kind}\0{p.hold.found}"] = repo
            for d in b.after if stages.get(b.id) == "proposed" else ():  # p2-r25: gated one
                if not isinstance(life := lifecycle.get(d, ""), Unread):
                    continue
                if labels.get(d, ()) is not None:  # l-errors-r4: why, with its cause
                    wait = unread_wait(b, d, life, self.scope_args)
                    self._report_once(
                        f"obligations\0{b.id}\0{d}\0{life.cause}", f"held {b.id}: waits for {wait}"
                    )
                if repo := batch_repo(by_id[d], facts):
                    self._hold_again[f"{b.id}\0obligations-unread\0{d}"] = repo
        return proofs

    def _proof_clone(self, repo: str) -> Checkout:
        """*repo*'s fetched clone for a proof (2026-12-batch-prerequisite-ancestry p2a-r1): with
        no `--checkout` for it, the working directory's clone only when its origin is *repo*,
        never another repository's; a checkout the command refuses is a `TriageError`, so it
        holds that batch alone and never ends the pass. A working directory in no clone is no
        clone here; one git cannot read raises git's words (l-errors-r5)."""
        if self.path_of(repo) is None:
            try:
                here = origin_or_none(self.ports.make_checkout(None))  # l-errors-r8
            except NotAClone:
                here = None
            if (here or "").lower() != repo.lower():
                raise NoCloneError(repo, "the driver was given no `--checkout` for it")
        try:
            return self._fetched_reader(repo)
        except TriageError:
            raise
        except Exception as exc:
            if self.ports.is_refusal(exc):  # `open_checkout` refused it, as printed above
                raise NoCloneError(repo, "its clone was refused") from exc
            raise

    def _fetched_reader(self, repo: str) -> Checkout:
        """`_reader`, fetched once per pass (p4-r7): every read of `origin/<default>` a
        pass makes shares one fetch, however many batches ask."""
        checkout = self._reader(repo)
        self._fetch_once(repo, checkout)
        return checkout

    def _fetch_once(self, repo: str, checkout: Checkout) -> None:
        """Fetch *checkout* unless this pass already did, recording a failure so every
        later fetch of the repo in the pass raises the same `GitError` (R19): the one
        place a pass's fetch is made, whoever asks."""
        if repo in self._fetch_failed:
            raise self._fetch_failed[repo]  # R19: one fetch per repo per pass, failed or not
        if repo not in self._fetched:
            try:
                checkout.fetch()
            except GitError as exc:
                self._fetch_failed[repo] = exc
                raise
            self._fetched.add(repo)

    def _forget_fetches(self) -> None:
        """A new pass fetches each repo again."""
        self._fetched = set()
        self._fetch_failed = {}

    def _patch_id_of(self, facts: Facts, repo: str) -> PatchIdOf:
        """This pass's `patch_id_reader` for *repo* (wave-merge-queue R12), over the clone
        fetched once per pass; one per repo per pass, so each head is read once. An approval may
        wait on an id that could not be read, so the next pass reads the repo again (R14a), and
        git's reason is said, once per PR, head and cause. So is a change fragment that was not
        read, unless no later read can tell it."""
        if repo not in self._patch_ids:
            reader: PatchIdOf = _no_patch_id
            unfetched = ""
            fragments: FragmentReader | None
            try:
                checkout = self._fetched_reader(repo)
            except GitError as exc:
                unfetched = str(exc)
                fragments = NoFragments(
                    f"the clone of {repo} cannot be read: {exc}", cause="the clone cannot be read"
                )
            else:
                reader = self.ports.patch_id_reader(checkout, self.ports.pr_branches(facts, repo))
                fragments = self._fragments(facts, repo, checkout)

            def noted(pr: int, head: str, why: str) -> None:
                self._queue_again.add(repo)
                if cause := unfetched or why:
                    self._report_once(
                        f"patch-id\0{repo}\0{pr}\0{head}\0{cause}",
                        f"{repo}#{pr}: git could not judge its diff at {head[:12]}, and an "
                        f"approval that needs it waits: {cause}",
                    )

            def unread(pr: int, got: FragmentUnread) -> None:
                if not got.lasting:
                    self._queue_again.add(repo)
                self._report_once(
                    f"fragment\0{repo}\0{pr}\0{got.cause or got.why}",
                    f"{repo}#{pr}: its change fragment could not be read, and an approval that "
                    f"needs it waits: {got.why}",
                )

            self._patch_ids[repo] = _NotedPatchIds(
                reader, noted, None if fragments is None else PassFragments(fragments, unread)
            )
        return self._patch_ids[repo]

    def _fragments(self, facts: Facts, repo: str, checkout: Checkout) -> FragmentReader | None:
        """*repo*'s change-fragment reader for this pass, over its placement's view and the
        push log `_push_log` keeps for the pass (R6, R8): None when the placement keeps the
        fragment in the PR's diff, and one whose every answer is unread when the placement or
        its view cannot be read (R9)."""
        try:
            view = view_of(checkout)
        except TriageError as exc:
            return NoFragments(f"the placement of {repo} cannot be read: {exc}")
        if view.placement != paths.QUIET:
            return None
        return FragmentReader(view, lambda: self._push_log(facts, repo, view))

    def _tell(
        self, judged: Mapping[tuple[str, str], ApprovalVerdict],
        prs: Mapping[tuple[str, str], PullRequest], unread: set[str], now: datetime,
    ) -> dict[tuple[str, str], ApprovalVerdict]:  # fmt: skip
        """The verdicts of *judged*, by repo and entry key, each undecided one with the time its
        cause was first seen, and what the pages are told: these, for *prs* as the facts have
        them, and the last ones of the repos this pass did not read (*unread*). Of an entry the
        pass approved itself after it judged the label, they are told nothing until the next."""
        told = {k: v for k, v in self._told.items() if k[0] in unread}
        out = dict(judged)
        for key, verdict in judged.items():
            if (cause := undecided(verdict)) is not None:
                last = self._told.get(key)
                was = undecided(last.verdict) if last is not None else None
                since = was.since if was is not None and was.key == cause.key else None
                verdict = out[key] = dated(verdict, since or now)
            if key not in self._approved_now:
                told[key] = Told(verdict, prs[key].head_oid, frozenset(prs[key].labels or ()))
        self._told.clear()
        self._told.update(told)
        return out

    def _live_patch_ids(self, facts: Facts, repo: str, view: dict[str, Any]) -> PatchIdOf | None:
        """The snapshot's patch-id reader for the PR in *view*: none unless it is open (R12:
        read while the PR is open and before it lands); `judge_approval` reads it only
        when the PR carries `approved-fr`."""
        return self._patch_id_of(facts, repo) if view.get("state") == "OPEN" else None

    def _reader(self, repo: str) -> Checkout:
        """The clone for a read: the checked one with --yes, else leniently opened
        (plan mode never refuses on a clone it does not write)."""
        return self.checkout(repo) if self.yes else self.ports.make_checkout(self.path_of(repo))

    def _ci_none(self, repo: str) -> bool:
        """Whether the repo declares `ci none` (R4), as last fetched and never as the clone's
        working tree has it, which may be on any branch (review rg-5). Cached for the pass; an
        unreadable declaration is not `none`, and `_ci_unread` holds why."""
        if repo not in self._ci:
            try:
                checkout = self._fetched_reader(repo)
                self._ci[repo] = self.ports.ci_none_at(checkout)
            except TriageError as exc:
                self._ci[repo] = False  # an unreadable declaration is not `none`
                self._ci_unread[repo] = str(exc)
                self._unreadable(repo, exc)
        return self._ci[repo]

    def _unreadable(self, repo: str, exc: TriageError) -> None:
        """Record, in plan mode, that *repo*'s clone could not be read: the pass reports
        it once instead of presenting a guess as the plan (gh#991). With --yes a read
        that fails is fatal to the pass already."""
        if not self.yes:
            self._clone_unread.setdefault(repo, str(exc))

    def _archived(self, repo: str, merge_commit: str, branch: str | None = None) -> bool | None:
        """Whether the batch merged by *merge_commit* was closed out already: the run
        artifacts it added are all gone from `origin/<default>` (`is_archived`), as
        `fr archive` leaves them, whether a driver or a hand ran the close-out. Under quiet
        and stealth (*branch*: the batch's branch) nothing ever leaves the default branch,
        so it is the close-out's own `merged:` record of the feature, read through the
        view (R8, `fr.closeout.closed_out_at`). None in plan mode when the clone cannot be
        read: unknown, never "not archived" (gh#991). A close-out record that does not
        parse (`CloseOutRefused`) is not "archived" either: the close-out is planned, and
        `close_out` refuses on the same record, which the executor records as a Need
        (l-errors-r6, r7); nothing is written to the broken file."""
        from fr.artifacts.view import ViewUnreachable
        from fr.closeout import CloseOutRefused, closed_out_at

        try:
            checkout = self._fetched_reader(repo)
            if branch is not None:
                view = self.view_of_repo(repo)
                if view is None:
                    raise TriageError(f"no clone of {repo} to read its close-out record")
                try:
                    return closed_out_at(view, branch)
                except ViewUnreachable as exc:
                    raise TriageError(str(exc)) from exc
                except CloseOutRefused:
                    return False
            tip = f"origin/{checkout.default_branch()}"
            return is_archived(
                checkout.added_paths(merge_commit), lambda p: checkout.exists_at(tip, p)
            )
        except TriageError as exc:
            if self.yes:  # a fetch on a degraded forge: read again next pass (gh#921)
                raise ForgeReadError(str(exc), code=2) from exc
            self._unreadable(repo, exc)
            return None

    def _released(self, repo: str, merge_commit: str) -> bool | None:
        try:
            checkout = self._fetched_reader(repo)
            return checkout.released_after(merge_commit)
        except TriageError as exc:
            if self.yes:  # as `_archived` (gh#921)
                raise ForgeReadError(str(exc), code=2) from exc
            self._unreadable(repo, exc)
            return None

    def _archive_prs(
        self, facts: Facts, repo: str, batch: Batch, event: CloseoutEvent
    ) -> list[LivePr]:
        """Archive PR candidates: the open `chore/*` PRs collect read (with files and
        checks), unlinked or linked to an issue (merge-truth R7), plus any PR on the
        close-out's own heads, merged ones included. A head-found open PR the facts do
        not hold has its checks read live, never assumed pending (R7). An open one this
        batch owns, the only kind the archive step merges, is judged between two fresh
        reads of its head (`_pinned`)."""
        if self._quiet(repo):  # R8: no archive PR under quiet and stealth
            return []
        client = self.client(facts, repo)
        allowed = allowed_authors(repo, facts)
        ci_none = self._ci_none(repo)
        out: dict[int, LivePr] = {}
        counts: dict[int, Mapping[str, int]] = {}  # the collected checks, at the facts' head
        for pr in facts.collected_prs(repo):
            if (
                pr.state != "OPEN"
                or not pr.head_ref.startswith(ARCHIVE_PREFIXES)
                or pr.number in out
            ):
                continue
            counts[pr.number] = pr.checks or {}
            out[pr.number] = LivePr(
                number=pr.number, state="OPEN", draft=pr.is_draft, head=pr.head_oid,
                checks="pending", head_ref=pr.head_ref, files=tuple(pr.files),
                trusted=distrust(pr.author, pr.cross_repo, allowed) is None,
            )  # fmt: skip
        heads = {_closeout_head(batch)}
        heads |= {event.archive} if event.archive else set()
        for head in sorted(heads):
            for found in self.ports.live_head_prs(client, repo, head, allowed):
                if found.state != "OPEN" or found.number not in out:
                    out[found.number] = found
        judged: list[LivePr] = []
        for p in out.values():
            if p.state != "OPEN":
                judged.append(p)
            elif attributed(p, batch, event):
                judged.append(_pinned(client, repo, p, counts.get(p.number), ci_none=ci_none))
            else:  # never merged by this step: its verdict is only reported
                verdict, failing = _judge(client, repo, p, counts.get(p.number), ci_none)
                judged.append(replace(p, checks=verdict, failing=failing))
        return judged

    def _placement_of(self, repo: str) -> str:
        """Where *repo* keeps fr's artifacts, read once per pass from its clone's settings
        (memo reset by `_placements`): `repo`, `quiet`, `stealth`, `unread: <why>` when the
        settings cannot be read, or `unread clone: <why>` when the clone cannot (review
        p8-r4: never `repo` then, which the batch engine would refuse for a repo that may be
        quiet)."""
        from fr.triage import placement_gate
        from fr.triage.batch_closeout import UNREAD_CLONE

        if repo not in self._placement_memo:
            try:
                path = self._fetched_reader(repo).path
            except (GitError, TriageError) as exc:  # the clone itself: gh#991's handling
                found = UNREAD_CLONE + (" ".join(str(exc).split()) or type(exc).__name__)
            else:
                found = placement_gate.read_placement(path)  # `unread: <why>` on a bad file
            self._placement_memo[repo] = found
        return self._placement_memo[repo]

    def _final_since(
        self, repos: set[str], skip: Mapping[str, str] | None = None
    ) -> tuple[dict[str, str | None], dict[str, str]]:
        """repo -> the commit time of its last final tag (None: it has none), read from its
        clone (`fr.triage.release_facts.final_since`, the window `fr release status` reads;
        review t8-b1), and repo -> why it was not read: the waiting list then leaves that
        repo unread, fail closed. A repo in *skip* (the pass's unread repos: no clone, or
        collect skipped it) is unread with that reason and never opened, so no read falls
        back to the current directory's clone."""
        from fr.triage import release_facts

        read: dict[str, str | None] = {}
        skip = skip or {}
        unread: dict[str, str] = {r: skip[r] for r in repos if r in skip}
        for repo in sorted(repos - set(skip)):
            try:
                read[repo] = release_facts.final_since(self._fetched_reader(repo))
            except (GitError, TriageError) as exc:
                unread[repo] = exc_reason(exc)
        return read, unread

    def _gate_typed(self, facts: Facts) -> Typed:
        """The waiting list's typed reader (spec 2026-12-batch-workflow-solo §D): what a merged
        PR's schema-2 runs still owe at its landing, through the reader `fr release status`
        uses (`fr.triage.ops_pre_pass.typed_waits`) on the repo's client; a failed read
        raises, and the repo is then unread with its reason."""
        from fr.triage import ops_pre_pass

        def typed(repo: str, number: int) -> Sequence[str]:
            return ops_pre_pass.typed_waits(self.client(facts, repo), repo, number)

        return typed

    def _final_envs(
        self, repos: set[str], skip: Mapping[str, str] | None = None
    ) -> tuple[dict[str, Mapping[str, bool] | None], dict[str, str]]:
        """repo -> its environments and whether each holds a final (gates-and-queue R36b;
        None: it lists none), from the same clone's settings `_placement_of` read, through
        the one reader the board uses too (`read_final_envs`, p8-r4); and repo -> why they
        were not read. Every instance of an unread repo holds a final, the side that admits
        fewer gated PRs (R36a), and its waiting lines say so. A repo in *skip* is unread with
        its reason and never opened (`_final_since`)."""
        from fr.triage.final_envs import read_final_envs

        read: dict[str, Mapping[str, bool] | None] = {}
        skip = skip or {}
        unread: dict[str, str] = {r: skip[r] for r in repos if r in skip}
        for repo in sorted(repos - set(skip)):
            if (placement := self._placement_of(repo)).startswith("unread"):
                unread[repo] = placement
                continue
            try:
                envs, why = read_final_envs(self._fetched_reader(repo).path)
            except (GitError, TriageError) as exc:  # l-errors-r6: the reason is kept
                envs, why = None, f"its clone could not be read: {exc_reason(exc)}"
            if why is None:
                read[repo] = envs
            else:
                unread[repo] = why
        return read, unread

    def _quiet(self, repo: str) -> bool:
        """Whether *repo* keeps fr's artifacts off its product branch (quiet, stealth), by
        `_placement_of`; an unread placement counts as off it (fail closed: no archive PR is
        read for it)."""
        return self._placement_of(repo) != "repo"

    def _quiet_inputs_moved(self, repo: str, batch: Batch) -> bool:
        """R9, review p8-r5: whether the inputs of a quiet batch's held close-out (its feature
        root and `after-merge/` directory on the placement ref) changed after the hold the driver
        recorded, so a new attempt can find something different. False when there is no hold, or
        when it cannot be read: the hold stands, and the read failure is reported once, never read
        as "unchanged" in silence (l-errors-r8)."""
        from fr.triage.batch_drive import closeout_hold

        if (hold := closeout_hold(batch)) is None or (path := self.path_of(repo)) is None:
            return False
        feature = recorded_branch(batch)
        try:
            at = self.ports.close_out_inputs_changed(path, feature=feature)
        except Exception as exc:  # noqa: BLE001 - any failure: reported, the hold stands
            why = " ".join(str(exc).split()) or type(exc).__name__
            self._report_once(
                f"inputs\0{batch.id}\0{why}",
                f"cannot tell whether the inputs of {feature}'s held close-out changed ({why}): "
                f"it is not tried again until they can be read; run `fr closeout feature "
                f"--feature {feature}` to retry now",
            )
            return False
        return at is not None and at > hold.at

    def _existing(
        self, facts: Facts, closing: list[Batch], repos: dict[str, str], *, soft: bool = False
    ) -> tuple[frozenset[str], frozenset[str]]:
        """The close-out items the runners already hold live, so a kill between the
        dispatch and its event never starts a second session (§B step 2), and the
        items actually asked about. Only the close-outs that are due are probed
        (review rg-10): a runner that cannot start one now must not stop a merge or a
        dispatch. A runner's preflight refusal is reported once and exits 2.

        *soft*: the stale-close-out probe (gh#1025), a report only. A runner that cannot
        load or refuses is skipped, and its items are left unasked, so none is called
        stale on a read that never happened."""
        found: set[str] = set()
        by_runner: dict[str, list[Any]] = {}
        for b in closing:
            launch = self._launch(facts, b, repos[b.id])
            if not self.adapter.carries(str(launch.runner)):
                continue  # left to the driver that carries it, never loaded here (p4-o2)
            probe = self.ports.work_item(
                id=closeout_item_id(repos[b.id], b.id),
                unit="run",
                workflow=batch_workflow(b),
                repo=repos[b.id],
                parent=None,
                inputs=(),
                # The group the close-out itself carries: a runner's preflight reads it
                # (herdr needs no workspace of its own for a grouped item, review p1-r1).
                payload={
                    "kind": "closeout",
                    "harness": launch.harness,
                    "model": launch.model,
                    "group": self.group_of(b),
                },
                tracking=None,
            )
            by_runner.setdefault(str(launch.runner), []).append(probe)
        asked: set[str] = set()
        for name, probes in by_runner.items():
            if soft:
                loaded = self._try_runner(name)
                if loaded is None or loaded.preflight(probes):
                    continue
                runner = loaded
            else:
                runner = self.runner(name)
                refusal = runner.preflight(probes)
                if refusal:
                    raise DriverRefusal(
                        f"runner-refused:{name}", f"runner `{name}` refused: {refusal}"
                    )
            found |= runner.existing_dispatches(probes)
            asked.update(p.id for p in probes)
        return frozenset(found), frozenset(asked)

    def _sessions(
        self, facts: Facts, finished: list[Batch], repos: dict[str, str]
    ) -> frozenset[str]:
        """The sessions of finished batches that a closing runner holds live: each
        item against the runner its own event recorded (the batch's last dispatch,
        the close-out's own; a `hand` close-out has no session), and each fresh conflict
        session against the one it was started on (`fresh_sessions`). One preflight and
        one `existing_dispatches` per runner; a runner that cannot load, cannot close,
        or refuses is skipped, never an exit (R10). The sessions are `batch_sessions`'s, the
        one builder the show step reads too."""
        if not finished:
            return frozenset()

        by_runner: dict[str, list[Any]] = {}
        for b in finished:
            repo = repos[b.id]
            for ref in batch_sessions(repo, b):
                item_id, name = ref.item, ref.runner
                if name is None:  # a fresh session, started on the runner `_launch` resolves
                    try:
                        name = str(self._launch(facts, b, repo).runner)
                    except (DriverRefusal, TransientPassFailure) as exc:  # the pass goes on
                        self._report_once(
                            f"closing\0{item_id}\0{exc}",
                            f"cannot tell which runner holds {item_id}, so it is not closed: {exc}",
                        )
                        continue
                probe = self.ports.work_item(
                    id=item_id, unit="run", workflow=batch_workflow(b), repo=repo, parent=None,
                    inputs=(), payload={"group": self.group_of(b)}, tracking=None,
                )  # fmt: skip
                by_runner.setdefault(name, []).append(probe)
        for name, probes in by_runner.items():
            runner = self._try_runner(name)
            if runner is None or not self.ports.session_supports(runner, "closer"):
                continue
            try:
                refusal = runner.preflight(probes)
                held = set() if refusal else runner.existing_dispatches(probes)
            except Exception as exc:  # noqa: BLE001 - closing is best effort
                refusal = str(exc) or type(exc).__name__
                held = set()
            if refusal:
                self._report_once(f"closing\0{name}\0{refusal}",
                                  f"runner `{name}` cannot close sessions: {refusal}")  # fmt: skip
                continue
            for probe in probes:
                if probe.id in held:
                    self._probes[probe.id] = (runner, probe)
        return frozenset(self._probes)

    def _idle(
        self,
        facts: Facts,
        chosen: list[Batch],
        repos: dict[str, str],
        stages: dict[str, BatchStage],
        archives: dict[str, tuple[LivePr, ...]],
        now: datetime,
    ) -> tuple[IdleSession, ...]:
        """The sessions the runner reports idle with nothing to show for it (R7).

        Only candidates are probed: a batch whose last dispatch is older than the repo's
        `idle_session_minutes` and that has no PR, and a recorded, unfinished close-out
        older than that. One `session_statuses` per runner, and soft: a runner that cannot
        load, refuses or raises is skipped, so no session reads idle from a read that never
        happened. The verdict itself is `idle_session`, the one definition the board reads."""
        candidates: list[tuple[Batch, bool, str]] = []  # (batch, is_closeout, runner name)
        for b in chosen:
            repo, stage = repos.get(b.id), stages.get(b.id)
            if repo is None or stage is None:
                continue
            threshold = facts.config_for(repo).idle_session_minutes
            dispatch, event = last_dispatch(b), closeout_event(b)
            for is_closeout, owner in ((False, dispatch), (True, event)):
                if owner is None or (is_closeout and owner.runner == "hand"):
                    continue
                # A candidate is a session `idle_session` would report were it idle: the
                # rule alone decides what is owed work, so no second test lives here.
                if idle_session(
                    b, repo=repo, closeout=is_closeout, status="idle", stage=stage,
                    archives=archives.get(repo, ()), now=now, threshold=threshold,
                ) is not None:  # fmt: skip
                    candidates.append((b, is_closeout, str(owner.runner)))
        by_runner: dict[str, list[tuple[Batch, bool, Any]]] = {}
        for b, is_closeout, name in candidates:
            probe = self.ports.probe_item(
                repos[b.id], b, closeout=is_closeout, prefix=self.workspace_prefix
            )
            by_runner.setdefault(name, []).append((b, is_closeout, probe))
        found: list[IdleSession] = []
        for name, entries in by_runner.items():
            runner = self._try_runner(name, "idle sessions are not reported")
            if runner is None or not self.ports.session_supports(runner, "inspector"):
                continue
            probes = [probe for _, _, probe in entries]
            try:
                refusal = runner.preflight(probes)
                statuses = {} if refusal else runner.session_statuses(probes)
            except Exception as exc:  # noqa: BLE001 - reporting is best effort
                refusal, statuses = str(exc) or type(exc).__name__, {}
            if refusal:
                self._report_once(
                    f"idle-probe\0{name}\0{refusal}",
                    f"runner `{name}` cannot report session status: {refusal}",
                )
                continue
            for b, is_closeout, probe in entries:
                repo = repos[b.id]
                idle = idle_session(
                    b, repo=repo, closeout=is_closeout, status=statuses.get(probe.id),
                    stage=stages[b.id], archives=archives.get(repo, ()), now=now,
                    threshold=facts.config_for(repo).idle_session_minutes,
                )  # fmt: skip
                if idle is not None:
                    found.append(idle)
        return tuple(found)

    def _batch_sessions(
        self, facts: Facts, chosen: list[Batch], repos: dict[str, str], live: Mapping[str, LivePr]
    ) -> dict[str, str]:
        """The live status of each batch session a pass decides from, by batch id (the
        Snapshot's `session_status`): an open PR whose CI fails (a run at a step whose
        session is gone is handed back, lens review l-errors-r1) and one an eject hand-back is
        owed at (its Need says what is in the way, l-errors-r2). Soft, like `_idle`: a runner
        that cannot load, cannot say or raises leaves its batches out, said once. A batch
        whose events name no runner has no session: `absent`, as the red recovery reads it."""
        from fr.triage.handback_rules import owed_handback

        out: dict[str, str] = {}
        by_runner: dict[str, list[tuple[Batch, Any]]] = {}
        for b in chosen:
            pr, repo = live.get(b.id), repos.get(b.id)
            if pr is None or repo is None or pr.state != "OPEN":
                continue
            if pr.checks != "failing" and owed_handback(b, pr.head) is None:
                continue
            name, target = self._session_target(facts, b, repo)
            if name is None:
                out[b.id] = "absent"
            elif self.adapter.carries(name):
                by_runner.setdefault(name, []).append((b, target))
        for name, entries in sorted(by_runner.items()):
            runner = self._try_runner(name, "its sessions' status is not read")
            if runner is None or not self.ports.session_supports(runner, "inspector"):
                continue
            try:
                statuses = runner.session_statuses([target for _, target in entries])
            except Exception as exc:  # noqa: BLE001 - a status nobody read is not known
                self._report_once(
                    f"session-status\0{name}\0{exc}",
                    f"runner `{name}` cannot report session status: {exc}",
                )
                continue
            for b, target in entries:
                if (status := statuses.get(target.id)) is not None:
                    out[b.id] = str(status)
        return out

    def _marker_ignored(self, repo: str, number: int) -> Callable[[str], None]:
        """Say once why a marker comment on *repo*#*number* is not counted (l-errors-r1)."""

        def say(line: str) -> None:
            self._report_once(f"marker\0{repo}\0{number}\0{line}", f"{repo}#{number}: {line}")

        return say

    def _report_once(self, key: str, message: str) -> bool:
        """Print *message* the first time *key* is seen; whether it was printed."""
        if key in self.warned:
            return False
        self.warned.add(key)
        self.ports.err_console(f"[yellow]warning:[/yellow] {escape(message)}", soft_wrap=True)
        return True

    def _close_sessions(self, action: Action) -> str:
        """Close *action*'s sessions. Never a failure: a busy or raised close is
        reported once per batch and cause, and the pass goes on (R10). Returns the
        outcome line, or "" for a cause already reported."""
        closed: list[str] = []
        busy: list[str] = []
        failed: list[tuple[str, Exception]] = []
        for item_id in action.items:
            runner, probe = self._probes[item_id]
            try:
                outcome = str(runner.close(probe))  # type: ignore[attr-defined]
            except Exception as exc:  # noqa: BLE001 - closing is best effort
                failed.append((item_id, exc))
                continue
            (busy if outcome == "busy" else closed).append(item_id)
        # A cause is the item and what kept it open (an exception by its type, never
        # its message), so a sibling closing, or a timeout's figure, is not a new
        # cause (review p2-r2). The bitwise `|` keeps every cause recorded.
        fresh = False
        for item_id in busy:
            fresh |= self._report_cause(action.batch, f"{item_id}\0busy")
        for item_id, error in failed:
            fresh |= self._report_cause(action.batch, f"{item_id}\0{type(error).__name__}")
        done = f"closed {', '.join(closed)}" if closed else ""
        if (busy or failed) and not fresh:
            return done  # every cause reported already: only what closed is news
        parts = [done] if done else []
        if busy:
            parts.append(f"busy, retried later: {', '.join(busy)}")
        if failed:
            parts.append(f"failed to close {'; '.join(f'{i}: {e}' for i, e in failed)}")
        return "; ".join(parts)

    def _report_cause(self, batch: str, cause: str) -> bool:
        key = f"close\0{batch}\0{cause}"
        if key in self.warned:
            return False
        self.warned.add(key)
        return True

    def _launch(self, facts: Facts, batch: Batch, repo: str) -> Launch:
        try:
            if self.adapter.refusal(batch) is None:  # the driver's runner (R10)
                batch = _with_runner(batch, self.adapter.runner_for(batch))
            return resolve_launch(  # the clone's models.yaml, as dispatch_batch reads it (rg-8)
                batch, facts.config_for(repo), orchestrator=_orchestrator(self.checkout(repo).path)
            ).launch
        except TriageError as exc:
            raise classify(exc) from exc  # the loop's boundary decides (R2, R3)
