"""A planless fix's post-merge tester steps (spec 2026-12-batch-workflow-solo §D, R12, R13;
review p5-r1): the merged walker for a debug run that recorded no plan.

An instance (`tester`, `tester@<env>`) owns the `post-merge` tester steps of the run's reviewed
`followup` whose `env` is its environment (none for the unscoped one). Each outcome is a
`discovery` entry in the run's own debug journal, in its `after-merge/` part once the feature
merged: where its planless operations record (`fr.ops.source.OpsSource.journal`), so the
merged feature stays frozen. The entry's first body line binds it to the run, the instance,
the step, the landing the step was walked for (the PR's merged head) and the digest of the
reviewed obligations. Only the latest entry of a step bound to this run, instance and digest
counts, and, where the reader knows the landing, to that landing: an outcome the PR itself
carried cannot name the head that carries it, so it never discharges a step `fr gate pass`
reads. Only `ran` and `na` discharge one; `owed` and `fail` keep it held. A reader that knows
the PR has not merged, or cannot read the head it merged at, passes `UNLANDED`: then no outcome
discharges a step (the Definition of Done, the close-out).

A journal entry is no human receipt (as for the pre-merge results, `fr.tester.pre`): the walker
records an outcome only after the human confirms it at a terminal, and then writes a private
receipt of its binding line outside the checkout on this host. `fr gate pass` passes a planless
tester instance only when each discharging outcome has its receipt here (`require_receipts`),
so whoever can write the journal or its `after-merge/` part cannot pass the instance by hand;
a step recorded on another host is walked again here.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from fr.ops.holds import GateItem
    from fr.ops.source import OpsSource
    from fr.run.followup import Followup, HumanStep
    from fr.run.model import RunState
    from fr.tester.pre import Prompt

ENTRY_PREFIX = "tester-"
DISCHARGING = ("ran", "na")
UNLANDED = ""
"""The landing of a PR whose merged head is not known: no outcome names it."""
_SHA_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_ANSWERS = ("ran", "na", "owed", "fail", "stop")
_BINDING_RE = re.compile(
    r"^tester-outcome run=(?P<run>\S+) instance=(?P<instance>\S+) step=(?P<step>\S+) "
    r"landing=(?P<landing>[0-9a-f]{7,64}) obligations=(?P<digest>[0-9a-f]{64}) "
    r"outcome=(?P<outcome>ran|na|owed|fail)$"
)


class PostWalkError(ValueError):
    """The walk cannot go on: named, nothing more recorded (exit 2)."""


@dataclass(frozen=True)
class Outcome:
    """One recorded outcome, as its binding line names it."""

    run: str
    instance: str
    step: str
    landing: str
    digest: str
    outcome: str


def binding_line(o: Outcome) -> str:
    """The first body line of an outcome entry (`parse_binding` reads it back)."""
    return (
        f"tester-outcome run={o.run} instance={o.instance} step={o.step} landing={o.landing} "
        f"obligations={o.digest} outcome={o.outcome}"
    )


def parse_binding(body: str) -> Outcome | None:
    m = _BINDING_RE.match((body or "").split("\n", 1)[0].strip())
    if m is None:
        return None
    return Outcome(m["run"], m["instance"], m["step"], m["landing"], m["digest"], m["outcome"])


def merged_head(view: Mapping[str, Any]) -> str | None:
    """The head a PR merged at, from its forge view (`pr_view`): the landing its outcomes and
    its pass name. None when it is not merged or the head is not a commit id."""
    if str(view.get("state") or "") != "MERGED":
        return None
    head = str(view.get("head_oid") or "")
    return head if _SHA_RE.fullmatch(head) else None


def post_steps(declaration: Followup, instance: str) -> tuple[HumanStep, ...]:
    """The post-merge tester steps *instance* owns, in declaration order."""
    from fr.gates import GateInstance

    env = GateInstance.parse(instance).env
    return tuple(s for s in declaration.tester if s.phase == "post-merge" and s.env == env)


def latest_outcomes(
    journals: Sequence[Path],
    run: str,
    instance: str,
    digest: str,
    landing: str | None,
    *,
    strict: bool = False,
) -> dict[str, Outcome]:
    """Step id -> its latest outcome bound to *run*, *instance*, *digest* and, when given,
    *landing*, over *journals* read in order (the journal, then its `after-merge/` part).
    *strict*: a journal that exists but cannot be read or parsed raises (`OSError`,
    `JournalParseError`) instead of reading as no entries."""
    from fr.journal.model import entries_at, parse_journal

    latest: dict[str, Outcome] = {}
    for path in journals:
        read = parse_journal(path.read_text()) if strict and path.exists() else entries_at(path)
        for e in read:
            if e.kind != "discovery" or not e.id.startswith(ENTRY_PREFIX) or e.resolves:
                continue
            o = parse_binding(e.body)
            if (
                o is None
                or (o.run, o.instance, o.digest) != (run, instance, digest)
                or (landing is not None and o.landing != landing)
            ):
                continue
            latest[o.step] = o
    return latest


def _receipt(root: Path, repo: str, o: Outcome) -> Path:
    """Where this host keeps the receipt of outcome *o* on *repo*'s PR: private, at the user
    level, never inside the checkout."""
    from fr.artifacts.layout import layout_for
    from fr.run.ticket_inputs import content_digest

    home = Path.home() / ".local" / "state" / "fr" / "tester-post"
    path = home / content_digest(f"{repo}:{binding_line(o)}")
    at = layout_for(root, read_only=True)
    if any(path.resolve().is_relative_to(p.resolve()) for p in (root, at.root)):
        raise PostWalkError("the tester receipt must be outside the checkout")
    if home.is_symlink() or path.is_symlink():
        raise PostWalkError("the tester receipt is a link")
    return path


@dataclass(frozen=True)
class ReceiptProblem:
    """Why this host holds no usable receipt for an outcome: *absent* (never walked here),
    or rejected for *why*, which names the receipt's path."""

    absent: bool
    why: str


def receipt_problem(root: Path, repo: str, o: Outcome) -> ReceiptProblem | None:
    """None when this host holds a private receipt, owned by this user, for outcome *o*."""
    import os

    path = _receipt(root, repo, o)
    try:
        if not path.is_file():
            return ReceiptProblem(True, f"no receipt at {path}")
        for p in (path, path.parent):
            st = p.stat()
            if st.st_uid != os.getuid():
                return ReceiptProblem(False, f"{p} belongs to uid {st.st_uid}, not this user")
            if st.st_mode & 0o077:
                return ReceiptProblem(
                    False, f"{p} is open to other users (mode {st.st_mode & 0o777:o})"
                )
        if path.read_text() != binding_line(o):
            return ReceiptProblem(False, f"{path} records another outcome")
    except OSError as exc:
        return ReceiptProblem(False, f"{path} cannot be read: {exc}")
    return None


def _write_receipt(root: Path, repo: str, o: Outcome) -> None:
    import os

    from fr.artifacts.atomic import write_text_atomic

    path = _receipt(root, repo, o)
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if path.parent.stat().st_uid != os.getuid() or path.parent.stat().st_mode & 0o077:
        raise PostWalkError(f"the tester receipt directory {path.parent} must be private")
    write_text_atomic(path, binding_line(o), mode=0o600)


def require_receipts(root: Path, state: RunState, instance: str, landing: str, repo: str) -> None:
    """Raise `PostWalkError` unless every post-merge step *instance* owns whose latest bound
    outcome discharges it has this host's receipt: a journal entry alone passes nothing."""
    from fr.journal.model import JournalParseError

    source, declaration = _declared(root, state)
    assert source.digest is not None
    try:
        latest = latest_outcomes(
            source.journals() or [], state.run, instance, source.digest, landing, strict=True
        )
    except (OSError, JournalParseError) as exc:
        raise PostWalkError(f"run {state.run}'s debug journal cannot be read: {exc}") from exc
    problems = {
        step.id: problem
        for step in post_steps(declaration, instance)
        if (o := latest.get(step.id)) is not None
        and o.outcome in DISCHARGING
        and (problem := receipt_problem(root, repo, o)) is not None
    }
    rejected = {s: p.why for s, p in problems.items() if not p.absent}
    if rejected:
        raise PostWalkError(
            f"{instance}: this host's receipt of a human confirming step(s) "
            f"{', '.join(rejected)} is rejected: {'; '.join(rejected.values())}. Make it this "
            "user's and private (directory 0700, file 0600), or remove it and walk the step "
            f"again: `fr tester gate --run {state.run} --yes`"
        )
    if problems:
        raise PostWalkError(
            f"{instance}: no receipt on this host of a human confirming step(s) "
            f"{', '.join(problems)}; walk them here at a terminal: "
            f"`fr tester gate --run {state.run} --yes`"
        )


def _declared(root: Path, state: RunState) -> tuple[OpsSource, Followup]:
    from fr.ops.source import SourceError, run_source
    from fr.run.followup import parse_followup

    try:
        source = run_source(root, state.run, state=state)
        source.check()
        assert source.declaration is not None and source.digest is not None
        return source, parse_followup(source.declaration)
    except (SourceError, ValueError, OSError) as exc:
        raise PostWalkError(
            f"run {state.run}'s reviewed declaration cannot be read: {exc}"
        ) from exc


def post_items(
    root: Path, state: RunState, instance: str, *, landing: str | None = None
) -> list[GateItem]:
    """One gate item per post-merge tester step *instance* owns, discharged only by its
    latest bound outcome `ran` or `na` (for *landing* when given; `UNLANDED`: none). Raises
    `PostWalkError` when the declaration cannot be read: its steps are unknown, never none."""
    source, declaration = _declared(root, state)
    return _items(source, declaration, state.run, instance, landing)


def undischarged_post(root: Path, state: RunState, landing: str) -> list[GateItem]:
    """Every declared post-merge tester step of planless *state*, over all its instances in
    declaration order, with no latest bound outcome `ran` or `na` for *landing* (`UNLANDED`:
    every step): what still holds its feature's close-out (R13). Raises `PostWalkError` when
    the declaration cannot be read and `fr.journal.model.JournalParseError` when a journal
    cannot: never "nothing owed"."""
    from fr.gates import GateInstance

    source, declaration = _declared(root, state)
    instances = dict.fromkeys(
        str(GateInstance("tester", s.env)) for s in declaration.tester if s.phase == "post-merge"
    )
    return [
        item
        for instance in instances
        for item in _items(source, declaration, state.run, instance, landing, strict=True)
        if not item.discharged
    ]


def _items(
    source: OpsSource,
    declaration: Followup,
    run: str,
    instance: str,
    landing: str | None,
    *,
    strict: bool = False,
) -> list[GateItem]:
    from fr.ops.holds import GateItem

    assert source.digest is not None
    journals = source.journals() or []
    latest = latest_outcomes(journals, run, instance, source.digest, landing, strict=strict)
    out = []
    for step in post_steps(declaration, instance):
        o = latest.get(step.id)
        if landing == UNLANDED:
            why = "the PR's merged head is not known, so no outcome is bound to its landing"
        elif o is None:
            why = "no recorded outcome"
        else:
            why = f"recorded {o.outcome} at {o.landing[:12]}"
        out.append(
            GateItem(
                f"tester step {step.id} ({instance})",
                o is not None and o.outcome in DISCHARGING,
                f"{why} — {step.action}; expect {step.expect}",
            )
        )
    return out


class PostForge(Protocol):
    def pr_view(self, repo: str, number: int) -> dict[str, Any]: ...
    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]: ...
    def repo_permission(self, repo: str, login: str) -> str: ...


@dataclass
class PostWalk:
    """One `fr tester gate --run <id>` of a planless run: where it reads and records, the
    forge, the operator (None: a preview) and how `fr gate pass` runs."""

    root: Path
    state: RunState
    repo: str
    pr: int
    forge: PostForge
    prompt: Prompt | None
    say: Callable[[str], None]
    gate_pass: Callable[[list[str]], int]


def _instance(w: PostWalk, landing: str, digest: str) -> str | None:
    """The tester instance this walk is for: the run's first owed instance in R3's order,
    refused while an earlier one it owes is unpassed. None: the run owes no tester instance."""
    from fr.gates import gate_of, ordered_instances
    from fr.placement.forge_guard import in_stealth
    from fr.run.followup import ops_post_route
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader
    from fr.verification.exit import run_exit
    from fr.verification.labels import walker_command
    from fr.verification.lifecycle import (
        ObligationsUnknownError,
        missing_post,
        stealth_unpublished,
    )

    run = w.state.run
    try:
        life = read_lifecycle_markers(
            w.forge.list_issue_comments(w.repo, w.pr), marker_writer(TrustReader(w.forge, w.repo))
        )
    except ObligationsUnknownError as exc:
        raise PostWalkError(f"PR #{w.pr}: {exc}; nothing can pass them") from exc
    published = life.owed.get(run)
    if published is None and in_stealth(w.root):
        raise PostWalkError(stealth_unpublished(run, w.pr))
    if published is None or published.digest != digest:
        raise PostWalkError(
            f"run {run}'s reviewed obligations are not the ones published on PR #{w.pr}: "
            "nothing can pass them; deliver it again"
        )
    owed = ordered_instances(
        missing_post(life, landing).get(run, ()), run_exit(w.root, w.state).envs
    )
    mine = next((i for i in owed if gate_of(i) == "tester"), None)
    if mine is not None and owed.index(mine) > 0:
        earlier = owed[0]
        how = (
            f"`{walker_command(earlier, run)}`"
            if gate_of(earlier) == "tester"
            else ops_post_route(run, w.pr, earlier)
        )
        raise PostWalkError(f"{earlier} is owed and comes before {mine}; pass it first: {how}")
    return mine


def _strict_entries(source: OpsSource) -> list[Any]:
    """Every entry of *source*'s journal parts, read strictly: a part that exists but cannot
    be read or parsed raises `PostWalkError`, never reads as no entries."""
    from fr.journal.model import JournalParseError, parse_journal

    try:
        return [
            e for p in source.journals() or [] if p.exists() for e in parse_journal(p.read_text())
        ]
    except (OSError, JournalParseError) as exc:
        raise PostWalkError(f"the debug journal cannot be read, nothing recorded: {exc}") from exc


def _record(w: PostWalk, source: OpsSource, o: Outcome, text: str) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now
    from fr.ops.record_commit import recording

    assert source.journal_name is not None
    path = source.journal()
    taken = {e.id for e in _strict_entries(source)}
    sid, k = f"{ENTRY_PREFIX}{o.step}", 1
    while sid in taken:
        k += 1
        sid = f"{ENTRY_PREFIX}{o.step}-{k}"
    entry = JournalEntry(
        kind="discovery",
        scope="debug",
        id=sid,
        created=journal_now(),
        title=f"{o.instance} step {o.step}: {o.outcome}",
        body=f"{binding_line(o)}\n{text}",
    )
    name = source.journal_name

    def append() -> JournalEntry:
        append_journal_entry(path, name, entry)
        return entry

    with recording(w.root, source.key, path) as rec:
        rec.write(append, phase="post-merge")  # pushed at once under quiet
    _write_receipt(w.root, w.repo, o)


def walk(w: PostWalk) -> int:
    """Ask each step of the next owed tester instance that is not discharged, record each
    answer, and pass the instance with `fr gate pass` once every step is discharged: 0 when
    passed or nothing is owed, 1 when something stays owed or was declined, 2 on a refusal
    (`PostWalkError`). Without a prompt, a preview that changes nothing."""
    from fr.journal.model import JournalParseError
    from fr.ops.answers import TooManyMisses, ask_answer

    run = w.state.run
    view = w.forge.pr_view(w.repo, w.pr)
    if str(view.get("state") or "") != "MERGED":
        raise PostWalkError(f"PR #{w.pr} is not merged: its post-merge steps wait for the merge")
    landing = merged_head(view)
    if landing is None:
        raise PostWalkError(f"PR #{w.pr}'s merged head was not read, so no landing is known")
    source, declaration = _declared(w.root, w.state)
    assert source.digest is not None
    instance = _instance(w, landing, source.digest)
    if instance is None:
        w.say(f"run {run} owes no tester instance on PR #{w.pr}; nothing to walk")
        return 0
    steps = post_steps(declaration, instance)
    try:
        latest = latest_outcomes(
            source.journals() or [], run, instance, source.digest, landing, strict=True
        )
    except (OSError, JournalParseError) as exc:
        raise PostWalkError(f"run {run}'s debug journal cannot be read: {exc}") from exc
    w.say(f"Tester gate of run {run}: {instance} on PR #{w.pr}, landed at {landing[:12]}")
    open_steps = []
    for step in steps:
        o = latest.get(step.id)
        problem = (
            receipt_problem(w.root, w.repo, o)
            if o is not None and o.outcome in DISCHARGING
            else None
        )
        done = o is not None and o.outcome in DISCHARGING and problem is None
        shown = o.outcome if o else "none"
        if problem is not None:
            shown += ", no receipt on this host" if problem.absent else f", {problem.why}"
        w.say(f"  {step.id}: {step.action} — expect {step.expect} [{shown}]")
        if not done:
            open_steps.append(step)
    notes = f"Tester gate of run {run}: post-merge steps of {instance} recorded"
    argv = ["gate", "pass", "--repo", w.repo, "--pr", str(w.pr), "--gate", instance, "--run",
            run, "--notes", notes]  # fmt: skip
    if w.prompt is None:
        w.say(f"--yes would walk {len(open_steps)} step(s), then `fr {' '.join(argv)} --yes`")
        w.say("nothing done; re-run with --yes to act")
        return 0
    for step in open_steps:
        text = f"{instance} step {step.id}: {step.action}\n  expect: {step.expect}\n" + (
            "Walk it, then answer `ran <evidence>`, `na <reason>`, `owed <why>`, `fail <what>` "
            "or `stop`:"
        )
        try:
            how, said = ask_answer(w.prompt.ask, text, _ANSWERS)
        except TooManyMisses as exc:
            raise PostWalkError(str(exc)) from exc
        if how == "stop":
            w.say("stopped; nothing more was recorded")
            return 1
        if not w.prompt.confirm(f"Record {step.id}: {how} {said} for {landing[:12]}?"):
            w.say("not confirmed; nothing more was recorded")
            return 1
        o = Outcome(run, instance, step.id, landing, source.digest, how)
        _record(w, source, o, said)
        latest[step.id] = o
    held = [
        s.id
        for s in steps
        if (o := latest.get(s.id)) is None
        or o.outcome not in DISCHARGING
        or receipt_problem(w.root, w.repo, o) is not None
    ]
    if held:
        w.say(f"{instance} still owes {', '.join(held)}; no pass was run")
        return 1
    if not w.prompt.confirm(f"Pass {instance} with `fr {' '.join(argv)} --yes`?"):
        w.say("not confirmed; nothing passed")
        return 1
    code = w.gate_pass([*argv, "--yes"])
    if code != 0:
        raise PostWalkError(f"`fr gate pass --gate {instance}` exited {code}")
    return 0
