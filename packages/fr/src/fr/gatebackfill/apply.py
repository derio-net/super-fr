"""`fr gate backfill --yes`: apply the reviewed plan file to the forge (spec
2026-11-01-gate-backfill §F, §G; R6-R10, R15).

Forge writes go only through the `GhClient` the command obtained, one method per verb in
`_Writer`, which also owns the lazy label bookkeeping (#1268's rule: a label is ensured right
before the first write that uses it, never in a dry run). The engine reads the forge only for
the facts an idempotent write needs.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fr.archive_followups import authored_by, owned_owed_key, owners
from fr.gatebackfill import trackers
from fr.gatebackfill.candidates import MANIFEST_HINT
from fr.gatebackfill.close import (
    EvidenceReader,
    closes_blocked,
    discharged_evidence,
    gh_close_for,
    holders_by_key,
    other_holder,
)
from fr.gatebackfill.model import BackfillError, PlanClose, PlanEntry, PlanFile
from fr.ghclient import GhClient, UnsupportedForgeOperation, require_closable, require_supported
from fr.hostclient import FORGE_ERRORS, forge_error_kind
from fr.labels import FR_AWAITING_LIVE, FR_OWED, LabelDef, gate_label

OPEN_FIELDS = "number,title,body,labels,author"
OPEN_LIMIT = 500
_FAILURES: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)
_ISSUE_URL = re.compile(r"/(\d+)/?$")
_REF = re.compile(r"^(?P<repo>[\w.-]+/[\w.-]+)#(?P<n>\d+)$")


class ApplyRefusedError(BackfillError):
    """The plan cannot be applied at all: nothing was written."""


@dataclass
class EntryResult:
    key: str
    actions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    """Informational lines; never a write, so `ApplyReport.writes` does not count them."""
    skipped: str | None = None
    error: str | None = None

    def line(self) -> str:
        if self.error:
            return f"  {self.key}: FAILED: {self.error}"
        if self.skipped:
            return f"  {self.key}: skipped: {self.skipped}"
        said = "; ".join([*self.actions, *self.notes])
        return f"  {self.key}: {said or 'nothing to do'}"


@dataclass
class ApplyReport:
    results: list[EntryResult] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.error)

    @property
    def writes(self) -> int:
        return sum(len(r.actions) for r in self.results)

    def lines(self) -> list[str]:
        return [*self.notes, *(r.line() for r in self.results)]


class _Writer:
    """Every forge write of an apply, with each label ensured once, just before first use."""

    def __init__(self, client: GhClient, repo: str) -> None:
        self.client, self.repo = client, repo
        self._ensured: set[str] = set()

    def _ensure(self, labels: list[LabelDef]) -> None:
        for lab in labels:
            if lab.name not in self._ensured:
                self.client.ensure_labels(self.repo, [lab])
                self._ensured.add(lab.name)

    def pr_label(self, pr: int, label: LabelDef) -> None:
        self._ensure([label])
        self.client.edit_pr_labels(self.repo, pr, add=frozenset({label.name}), remove=frozenset())

    def issue_labels(self, number: int, labels: list[LabelDef]) -> None:
        self._ensure(labels)
        self.client.edit_issue_labels(
            self.repo, number, add=frozenset(lab.name for lab in labels), remove=frozenset()
        )

    def create_issue(self, title: str, body: str, labels: list[LabelDef]) -> str:
        self._ensure(labels)
        url = self.client.create_issue(
            self.repo, title=title, body=body, labels=frozenset(lab.name for lab in labels)
        )
        m = _ISSUE_URL.search(str(url))
        if not m:
            raise BackfillError(f"the forge returned no issue reference ({url!r})")
        return f"{self.repo}#{m.group(1)}"

    def rewrite_body(self, number: int, body: str) -> None:
        self.client.edit_issue_body(self.repo, number, body)

    def comment(self, number: int, body: str) -> None:
        self.client.comment_issue(self.repo, number, body)

    def close(self, number: int, comment: str) -> None:
        self.client.close_issue(self.repo, number, comment)


def _names(issue: dict[str, Any]) -> set[str]:
    return {
        str(lab.get("name", "")) if isinstance(lab, dict) else str(lab)
        for lab in issue.get("labels") or []
    }


class _Apply:
    def __init__(
        self, root: Path, client: GhClient, repo: str, report: ApplyReport,
        *, issues: bool, comments: bool, authors: Collection[str] = (),
    ) -> None:  # fmt: skip
        self.root, self.client, self.repo = root, client, repo
        self.issues, self.comments = issues, comments
        self.report = report
        self.w = _Writer(client, repo)
        self.authors = authors
        self.trusted: frozenset[str] = frozenset()  # whose trackers and comments are fr's own
        self.open: list[dict[str, Any]] = []
        self._runs: dict[str, list[str]] | None = None
        self._adoptions: dict[int, trackers.AdoptStates | None] = {}

    def run_for(self, head_ref: str) -> str | None:
        """The run naming *head_ref*; the cursors are read once per apply (p2-r8)."""
        if self._runs is None:
            self._runs = trackers.runs_by_head(self.root)
        return trackers.run_for_head(self.root, head_ref, index=self._runs)

    def read(self) -> None:
        """The facts every tracker decision needs; read before the first write."""
        if not self.issues:
            return
        self.trusted = owners(self.client.viewer_login(), self.authors)
        self.open = self.client.list_issues(self.repo, "open", OPEN_LIMIT, OPEN_FIELDS)
        if len(self.open) >= OPEN_LIMIT:
            raise ApplyRefusedError(
                f"{len(self.open)} open issues is the read cap: fr cannot be sure no tracker "
                "exists yet, and would file duplicates"
            )

    def adoptions(self, issue: dict[str, Any]) -> trackers.AdoptStates | None:
        """`trackers.adoptions` of an open issue, its comments read once per apply."""
        n = int(issue["number"])
        if n not in self._adoptions:
            self._adoptions[n] = trackers.adoptions(
                owned_owed_key(issue, self.trusted),
                issue.get("body"),
                self.trusted,
                lambda: self.client.list_issue_comments(self.repo, n),
            )
        return self._adoptions[n]

    def _of_key(self, key: str) -> list[dict[str, Any]]:
        hits = [i for i in self.open if owned_owed_key(i, self.trusted) == key]
        return sorted(hits, key=lambda i: int(i["number"]))

    def owned_all(self, key: str) -> list[dict[str, Any]]:
        """fr's own trackers of *key*, the ones it may rewrite and close: an adopted issue is
        none, whoever wrote it."""
        return [i for i in self._of_key(key) if self.adoptions(i) is None]

    def adopted_own(self, key: str) -> dict[str, Any] | None:
        """The issue of *key* by a trusted login that was adopted, for this key or another,
        before its author was trusted."""
        return next((i for i in self._of_key(key) if self.adoptions(i) is not None), None)

    def owned(self, key: str) -> dict[str, Any] | None:
        hits = self.owned_all(key)
        return hits[0] if hits else None

    def _authored(self, comments: list[dict[str, Any]]) -> list[str]:
        return [str(c.get("body") or "") for c in comments if authored_by(c, self.trusted)]

    # --- one entry -------------------------------------------------------------------------

    def entry(self, e: PlanEntry, fresh: PlanEntry | None) -> EntryResult | None:
        kind, adopt_ref = e.decision_kind, e.adopt_ref
        if kind not in ("owed", "adopt"):
            return None
        res = EntryResult(e.key)
        if fresh is None:
            res.skipped = "no longer owed (not a candidate any more)"
            return res
        if e.pr is None or e.gate is None:
            res.skipped = "no delivering PR" if e.pr is None else "no gate: set gate: in the plan"
            return res
        if fresh.pr is None or fresh.pr.number != e.pr.number:
            if fresh.ambiguous:
                now = f"is ambiguous ({', '.join(f'#{n}' for n in fresh.ambiguous)})"
            else:
                now = f"re-resolves to {f'#{fresh.pr.number}' if fresh.pr else 'none'}"
            res.skipped = (
                f"delivering PR {now}, plan recorded #{e.pr.number}; set pr: {MANIFEST_HINT}"
            )
            return res
        if fresh.gate != e.computed_gate:
            res.skipped = f"gate re-resolves to {fresh.gate}, plan recorded {e.computed_gate}"
            return res
        try:
            self._apply(e, adopt_ref, res)
        except _FAILURES as exc:
            res.error = str(exc)
        except BackfillError as exc:
            res.error = str(exc)
        return res

    def _target(self, e: PlanEntry, ref: str) -> tuple[dict[str, Any] | None, str]:
        """`(open adopt target, why not)`; an fr-owned tracker is never one (R8, R15), unless
        it was adopted for this key before its author was trusted (`trackers.adoptions`)."""
        m = _REF.match(ref)
        if m is None or m.group("repo").lower() != self.repo.lower():
            return None, f"adopt target {ref} is not in {self.repo}"
        n = int(m.group("n"))
        for i in self.open:
            if i.get("number") == n:
                own = owned_owed_key(i, self.trusted)
                if own is None:
                    return i, ""
                states = self.adoptions(i)
                if states is not None and (own == e.key or any(k == e.key for k, _, _ in states)):
                    return i, ""
                return None, f"adopt target {ref} is an fr-owned tracker"
        try:
            state = str(self.client.view_issue(self.repo, n).get("state") or "").upper()
        except _FAILURES as exc:
            if forge_error_kind(exc) != "info":
                raise  # only a not-found reads as "does not exist"; the rest is the entry's error
            return None, f"adopt target {ref} does not exist"
        if state == "CLOSED":
            return None, f"adopt target {ref} is closed"
        return None, f"adopt target {ref} is not among the open issues"

    def _apply(self, e: PlanEntry, adopt_ref: str | None, res: EntryResult) -> None:
        assert e.pr is not None and e.gate is not None
        pr, gate = e.pr.number, e.gate
        tracked = self.issues
        issue_state = ""
        if tracked and e.issue is not None:
            issue_state = str(self.client.view_issue(self.repo, e.issue).get("state") or "").upper()
        target: dict[str, Any] | None = None
        existing = self.owned(e.key) if tracked else None
        if tracked and adopt_ref is not None:
            target, why = self._target(e, adopt_ref)
            if target is None:
                res.skipped = why
                return
        elif tracked and existing is None:  # fr's own tracker comes first (p1-r16)
            target = self.adopted_own(e.key)  # stays adopted: never rewritten or closed (p1-r14)
        elif existing is not None:
            old = str(existing.get("body") or "")
            held = trackers.fr_gate_marker(old)
            marker = held or trackers.fr_passed_marker(old)
            if marker is not None and marker != (gate, pr):
                named = (
                    f"gate:{marker[0]} pr:{marker[1]}"
                    if held is not None
                    else f"gate:{marker[0]}-passed pr:{marker[1]} (tracked only)"
                )
                res.skipped = (
                    f"fr-owned tracker {self.repo}#{existing['number']} names {named}, "
                    f"not gate:{gate} pr:{pr}; fix the plan entry's gate or "
                    "reconcile the tracker, then re-run"
                )
                return
        own_open = tracked and adopt_ref is None and e.issue is not None and issue_state == "OPEN"
        own_open = own_open and e.key.startswith("issue:")
        if own_open:
            res.skipped = (
                f"{e.key} is itself open: adopt it (decision: adopt {e.key.removeprefix('issue:')})"
                " or give the manifest entry an issue:"
            )
            return
        require_supported(self.client, "edit_pr_labels")  # before the first write
        view = self.client.pr_view(self.repo, pr)
        if str(view.get("state") or "") != "MERGED":
            res.skipped = f"PR #{pr} is {view.get('state') or 'unknown'}, not merged"
            return
        if target is not None and self.comments:
            for duplicate in self.owned_all(e.key):
                require_closable(self.client, self.repo, int(duplicate["number"]))
        labels = {str(n) for n in view.get("labels") or []}
        # gh#1322: a passed gate is never put back (that would re-hold the release and reverse
        # the operator's pass). The item is still owed, so it is tracked only.
        passed = gate_label(gate, passed=True).name in labels
        if passed:  # R8: a pass label counts only by the one rule; one that does not is held
            from fr.triage.ops_pre_pass import OpsPreUnreadError, vouched_passes

            try:
                passed = gate_label(gate, passed=True).name in vouched_passes(
                    self.client, self.repo, pr, sorted(labels)
                )
            except OpsPreUnreadError as exc:
                raise BackfillError(str(exc)) from exc
            if not passed:
                res.notes.append(
                    f"gate:{gate}-passed on PR #{pr} does not count (a login with write access "
                    f"must have added it, and one must have written a `fr:gate-pass {gate}` "
                    "comment there): the gate is held; pass it with its walker or `fr gate pass`"
                )
        if passed:
            res.notes.append(f"gate:{gate} already passed on PR #{pr}; tracked only, no relabel")
        elif (
            gate_label(gate).name not in labels and gate_label(gate, passed=True).name not in labels
        ):
            self.w.pr_label(pr, gate_label(gate))
            res.actions.append(f"PR #{pr}: + {gate_label(gate).name}")
        if tracked:
            run_id = self.run_for(str(view.get("head_ref") or ""))
            extra = [FR_AWAITING_LIVE] if e.walk_only else []
            if target is not None:
                ref = self._adopt(e, target, pr, gate, run_id, extra, res, passed=passed)
            else:
                ref = self._own(e, existing, pr, gate, run_id, extra, res, passed=passed)
            if issue_state == "CLOSED" and e.issue is not None:
                self._link(e, ref, res)
        if passed:
            cmd = trackers.discharge_command(
                e.key, repo_root=self.root, check=(self.client, self.repo) if tracked else None
            )
            res.notes.append("discharge the key itself: " + cmd.replace("\n", "; "))

    def _own(
        self, e: PlanEntry, existing: dict[str, Any] | None, pr: int, gate: str,
        run_id: str | None, extra: list[LabelDef], res: EntryResult, *, passed: bool = False,
    ) -> str:  # fmt: skip
        title = e.title or e.key
        if passed:
            body = trackers.passed_tracker_body(e.key, title, gate, pr, repo_root=self.root)
        else:
            body = trackers.tracker_body(e.key, title, gate, pr, run_id=run_id)
        if existing is None:
            ref = self.w.create_issue(f"Owed: {e.title or e.key}", body, [FR_OWED, *extra])
            res.actions.append(f"filed tracker {ref}")
            return ref
        n = int(existing["number"])
        ref = f"{self.repo}#{n}"
        old = str(existing.get("body") or "")
        current = (
            trackers.fr_passed_marker(old) == (gate, pr)
            if passed
            else trackers.fr_gate_marker(old) is not None
        )  # a held tracker whose gate has since passed becomes tracked only (gh#1322)
        if not current:
            self.w.rewrite_body(n, body)
            res.actions.append(f"rewrote tracker {ref}")
        missing = [lab for lab in extra if lab.name not in _names(existing)]
        if missing:
            self.w.issue_labels(n, missing)
            res.actions.append(f"{ref}: + {', '.join(lab.name for lab in missing)}")
        return ref

    def _adopt(
        self, e: PlanEntry, target: dict[str, Any], pr: int, gate: str,
        run_id: str | None, extra: list[LabelDef], res: EntryResult, *, passed: bool = False,
    ) -> str:  # fmt: skip
        n = int(target["number"])
        ref = f"{self.repo}#{n}"
        want = (e.key, gate, pr)
        read = trackers.fr_adopt_passed_marker if passed else trackers.fr_adopt_marker
        comments = self.client.list_issue_comments(self.repo, n)
        if not self.comments:
            res.notes.append(f"{ref}: adopted without a comment (forge.comments: off)")
        elif not any(read(b) == want for b in self._authored(comments)):
            text = (
                trackers.adopt_passed_comment(e.key, gate, pr, repo_root=self.root)
                if passed
                else trackers.adopt_comment(e.key, gate, pr, run_id=run_id)
            )
            self.w.comment(n, text)
            res.actions.append(f"commented on {ref}")
        missing = [lab for lab in [FR_OWED, *extra] if lab.name not in _names(target)]
        if missing:
            self.w.issue_labels(n, missing)
            res.actions.append(f"{ref}: + {', '.join(lab.name for lab in missing)}")
        for dup in self.owned_all(e.key):
            if dup.get("number") != n and not self.comments:
                res.notes.append(
                    f"duplicate {self.repo}#{dup['number']} left open: its close is a comment "
                    "(forge.comments: off)"
                )
            elif dup.get("number") != n:
                self.w.close(int(dup["number"]), f"Duplicate of {ref}; tracking moved there.")
                res.actions.append(f"closed duplicate {self.repo}#{dup['number']}")
        return ref

    def _link(self, e: PlanEntry, ref: str, res: EntryResult) -> None:
        assert e.issue is not None
        if ref == f"{self.repo}#{e.issue}":
            return
        if not self.comments:
            res.notes.append(f"closed issue #{e.issue} not linked to {ref} (forge.comments: off)")
            return
        marker = trackers.link_marker(e.key, ref)
        comments = self.client.list_issue_comments(self.repo, e.issue)
        if any(b.rstrip().endswith(marker) for b in self._authored(comments)):
            return
        self.w.comment(e.issue, trackers.link_comment(e.key, ref))
        res.actions.append(f"linked closed issue #{e.issue} to {ref}")

    # --- the closes (spec 2026-11-08-sweep-fixes R13, R15) -------------------------------------

    def closes(self, closes: list[PlanClose]) -> None:
        """Apply the recorded closes, each re-checked against the forge and the checkout. Nothing
        but this run's own reads decides: the plan file only names what to look at."""
        from fr.archive import merge_evidence

        if not closes:
            return
        if not (self.issues and self.comments):  # a close carries a comment (R9)
            self.report.notes.append(
                "  no tracker closes: tracker writes are off "
                "(forge.issues or forge.comments off, or tracking none)"
            )
            return
        evidence = merge_evidence(self.root, fetch=False)
        blocked = closes_blocked(self.root, evidence)
        if blocked is not None:
            self.report.notes.append(f"  no tracker closes: {blocked}")
            return
        reader = EvidenceReader(self.root, evidence=evidence)
        holders = holders_by_key(self.open, self.trusted)
        for c in closes:
            res = EntryResult(c.key)
            try:
                self._close(c, reader, holders, res)
            except _FAILURES as exc:
                res.error = str(exc)
            self.report.results.append(res)

    def _close(
        self,
        c: PlanClose,
        reader: EvidenceReader,
        holders: dict[str, set[int]],
        res: EntryResult,
    ) -> None:
        m = _REF.match(c.ref)
        if m is None or m.group("repo").lower() != self.repo.lower():
            res.skipped = f"close target {c.ref} is not in {self.repo}"
            return
        n = int(m.group("n"))
        issue = next((i for i in self.open if i.get("number") == n), None)
        if issue is None:
            res.notes.append(f"{c.ref} is no longer open")
            return
        evidence = discharged_evidence(self.root, c.key, reader=reader)
        if evidence is None:
            res.skipped = f"{c.key} is no longer discharged; the next dry run decides it"
            return
        holder = other_holder(holders, c.key, n)
        if holder is not None:
            res.skipped = f"{holder} also carries the key's marker"
            return
        require_closable(self.client, self.repo, n)
        if c.adopted:
            self._close_adopted(c, n, issue, evidence, res)
            return
        body = str(issue.get("body") or "")
        if (
            owned_owed_key(issue, self.trusted) != c.key
            or trackers.fr_passed_marker(body) is None
            or self.adoptions(issue) is not None
        ):
            res.skipped = f"{c.ref} is not an fr-owned tracked-only tracker of this key"
            return
        self.w.close(n, f"Discharged, closed by the gate backfill: {evidence}")
        res.actions.append(f"closed tracker {c.ref}")

    def _close_adopted(
        self, c: PlanClose, n: int, issue: dict[str, Any], evidence: str, res: EntryResult
    ) -> None:
        states = self.adoptions(issue)
        if states is None:
            res.skipped = f"{c.ref} is not an adopted issue"
            return
        comments = self.client.list_issue_comments(self.repo, n)
        prs = [pr for (key, _, pr), state in states.items() if key == c.key and state == "passed"]
        if not prs:
            res.skipped = (
                f"{c.ref} carries no tracked-only comment for this key by this account or a "
                "pr_authors login"
            )
            return
        posted = trackers.adopt_discharged(comments, self.trusted)
        if not any((c.key, pr) in posted for pr in prs):
            self.w.comment(n, trackers.adopt_discharged_comment(c.key, prs[0], evidence))
            res.actions.append(f"commented the evidence on {c.ref}")
        res.notes.append(f"close it yourself: {gh_close_for(c.ref, evidence)}")


def apply_plan(
    repo_root: Path,
    plan: PlanFile | None,
    candidates: list[PlanEntry],
    client: GhClient,
    *,
    repo: str,
    issues: bool,
    comments: bool = True,
    authors: Collection[str] = (),
) -> ApplyReport:
    """Apply *plan*'s `owed` / `adopt` decisions. *candidates* are the entries re-resolved NOW
    (delivering PR and gate); what is applied is what the plan recorded, and an entry whose
    re-resolution differs is skipped. *authors* (the repo's `pr_authors`) are trusted beside the
    viewer: their trackers and comments are reused, never written twice (R7). Raises
    `ApplyRefusedError` before any write when the plan is missing or names another repo; a
    forge error is recorded on its entry and the rest go on."""
    if plan is None:
        raise ApplyRefusedError("no plan file: run the dry run first and review it")
    if plan.repo.lower() != repo.lower():
        raise ApplyRefusedError(f"the plan file names {plan.repo}, not {repo}")
    report = ApplyReport()
    run = _Apply(repo_root, client, repo, report, issues=issues, comments=comments, authors=authors)
    try:
        run.read()
    except _FAILURES as exc:
        raise ApplyRefusedError(f"cannot read the forge: {exc}") from exc
    fresh = {c.key: c for c in candidates}
    seen: set[str] = set()
    for e in sorted(plan.entries, key=lambda x: x.key):
        if e.key in seen:
            continue
        seen.add(e.key)
        res = run.entry(e, fresh.get(e.key))
        if res is not None:
            report.results.append(res)
    closing = {c.key for c in plan.closes}
    for key in sorted(set(fresh) - {e.key for e in plan.entries} - closing):
        report.notes.append(
            f"  {key}: a new candidate, not in the plan: dry-run again to decide it"
        )
    run.closes(plan.closes)
    return report
