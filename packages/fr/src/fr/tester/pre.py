"""Pre-merge human checks. A file in the PR is not a human receipt."""

from __future__ import annotations

import getpass
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

import yaml
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.layout import layout_for
from fr.git import git_answer
from fr.isolation.marker import marker_at, marker_mode_holds
from fr.isolation.where import require_harness_host
from fr.placement.quiet import run_lock
from fr.run import returns, units, writes
from fr.run.code_tree import code_tree, dirty_code_paths
from fr.run.followup import (
    Obligations,
    Text,
    declaration_path,
    is_debug,
    obligations,
)
from fr.run.model import RunState, Ticket, load_run_state
from fr.run.ticket_inputs import content_digest
from fr.yamlio import StrictLoader


class Prompt(Protocol):
    def ask(self, text: str) -> str: ...
    def confirm(self, text: str) -> bool: ...


class Result(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    run: Text
    step: Text
    ticket: Text
    actor: Text
    at: AwareDatetime
    outcome: Literal["ran", "na", "fail", "owed"]
    evidence: Text
    tree: Text
    declaration: Text


class Results(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    schema_version: Literal[1]
    results: tuple[Result, ...] = Field(min_length=1)


def _history(path: Path, run: str) -> tuple[str | None, tuple[Result, ...]]:
    if not path.exists():
        return None, ()
    return _parse(path.read_bytes().decode(), run)


def _parse(text: str, run: str) -> tuple[str, tuple[Result, ...]]:
    try:
        history = Results.model_validate(yaml.load(text, Loader=StrictLoader))  # noqa: S506
    except yaml.YAMLError as exc:
        raise ValueError(f"tester-results: {exc}") from exc
    if any(item.run != run for item in history.results):
        raise ValueError("foreign tester-results")
    return content_digest(text), history.results


def _receipt(root: Path, ticket: Ticket) -> Path:
    home = Path.home() / ".local" / "state" / "fr" / "tester-pre"
    path = home / content_digest(f"{ticket.repo}:{ticket.feature}:{ticket.id}")
    at = layout_for(root, read_only=True)
    if any(path.resolve().is_relative_to(p.resolve()) for p in (root, at.root)):
        raise ValueError("tester receipt must be outside the checkout")
    if home.is_symlink() or path.is_symlink():
        raise ValueError("linked tester receipt")
    return path


def _ticket(state: RunState) -> Ticket:
    record = state.steps.get("deliver")
    attempt = units.open_attempt(record, "step/deliver") if record else None
    if not is_debug(state) or state.cursor != "deliver" or not attempt or not attempt.ticket:
        raise ValueError("tester-pre needs an active debug deliver attempt")
    return attempt.ticket


def _location(root: Path, state: RunState) -> Path:
    require_harness_host(root, "tester")
    marker = marker_at(root)
    if (
        not marker
        or marker.get("branch") != state.branch
        or marker_mode_holds(root, marker)
        or git_answer(root, "branch", "--show-current").stdout.strip() != state.branch
        or dirty_code_paths(root)
    ):
        raise ValueError("tester-pre needs the clean, committed fix in its active workspace")
    return declaration_path(layout_for(root, read_only=True), state.run, "tester-results")


def _recorded(ticket: Ticket) -> str | None:
    return next(
        (t.results.get("tester-pre") for t in reversed(ticket.transitions) if t.event == "human"),
        None,
    )


def witness(root: Path, state: RunState, source: Obligations) -> str:
    """Only a complete latest set, tied to the same issued attempt, can pass."""
    assert source.declaration and source.digest
    if not source.declaration.pre:
        return "none:" + source.digest
    ticket = _ticket(state)
    path = _location(root, state)
    if ticket.code_tree != code_tree(root):
        raise ValueError("tester-pre: stale fix")
    value = result_proof(
        state.run, ticket, source, path.read_bytes().decode() if path.exists() else None
    )
    receipt = _receipt(root, ticket)
    if (
        not receipt.is_file()
        or any(
            p.stat().st_mode & 0o077 or p.stat().st_uid != os.getuid()
            for p in (receipt, receipt.parent)
        )
        or receipt.read_text() != value
    ):
        raise ValueError("tester-pre: no protected receipt here; reconfirm at a terminal")
    return value


def result_proof(run: str, ticket: Ticket, source: Obligations, text: str | None) -> str:
    assert source.declaration and source.digest
    if not source.declaration.pre:
        return "none:" + source.digest
    if not text or content_digest(text) != _recorded(ticket):
        raise ValueError("tester-pre: missing or changed results for this fix")
    value, history = _parse(text, run)
    latest = {
        r.step: r
        for r in history
        if r.ticket == ticket.id and r.declaration == source.digest and r.tree == ticket.code_tree
    }
    for step in source.declaration.pre:
        if step.id not in latest or latest[step.id].outcome not in ("ran", "na"):
            raise ValueError(f"tester-pre: {step.id} not verified")
    return value


@writes.commits_run_writes("tester-pre")
def _append(
    root: Path, run: str, ticket: Ticket, before: str | None, results: list[Result]
) -> None:
    current = load_run_state(root, run)
    writes.note_loaded(root, current)
    path = _location(root, current)
    value, prior = _history(path, run)
    if before != value or _ticket(current) != ticket:
        raise ValueError("tester-pre: competing results or changed attempt")
    data = Results(schema_version=1, results=(*prior, *results))
    text = yaml.safe_dump(data.model_dump(mode="json"), sort_keys=False)
    digest = content_digest(text)
    attempt = units.open_attempt(current.steps["deliver"], "step/deliver")
    assert attempt
    changed = returns.transition(
        root,
        current,
        "step/deliver",
        attempt,
        token=ticket.id,
        predecessor=ticket.revision,
        event="human",
        results={"tester-pre": digest},
    )
    receipt = _receipt(root, ticket)
    receipt.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if receipt.parent.stat().st_uid != os.getuid() or receipt.parent.stat().st_mode & 0o077:
        raise ValueError("tester receipt directory must be private")
    writes.remember(path)
    write_text_atomic(path, text)
    writes.note_record_write(root, path)
    writes.save_run_state_noted(root, changed)
    writes.commit_run_writes_now()
    write_text_atomic(receipt, digest, mode=0o600)


def walk(root: Path, run: str, prompt: Prompt | None) -> tuple[list[str], bool]:
    state = load_run_state(root, run, read_only=True)
    ticket = _ticket(state)
    path = _location(root, state)
    tree = code_tree(root)
    source = obligations(root, state, reviewed=True, tree=tree)
    assert source.declaration and source.digest
    if ticket.inputs.get("followup") != source.digest or ticket.code_tree != tree:
        raise ValueError("stale delivery; renew review and delivery")
    before, _ = _history(path, run)
    if _recorded(ticket) and before != _recorded(ticket):
        raise ValueError("tester-pre: previous results have changed")
    steps = source.declaration.pre
    if not steps:
        return ["No pre-merge tester work declared. Nothing done."], True
    lines = [f"{s.id} ({s.env or 'unscoped'}): {s.action} — expect {s.expect}" for s in steps]
    if prompt is None:
        return [*lines, "Preview: nothing done; use --yes at a terminal."], True
    results = []
    for step, line in zip(steps, lines, strict=True):
        answer = prompt.ask(f"{line}\nran <evidence>, fail <why>, owed <why>, na <reason>")
        word, _, evidence = answer.strip().partition(" ")
        result = Result.model_validate(
            dict(
                run=state.run,
                ticket=ticket.id,
                step=step.id,
                actor=getpass.getuser(),
                at=datetime.now(UTC),
                outcome=word,
                evidence=evidence,
                tree=ticket.code_tree,
                declaration=source.digest,
            )
        )
        if not prompt.confirm(f"Confirm {step.id}: {word} {evidence} for {ticket.code_tree}?"):
            raise ValueError("human confirmation declined; nothing recorded")
        results.append(result)
    with run_lock(root, writing=True):
        _append(root, state.run, ticket, before, results)
    return ["Pre-merge tester results recorded."], all(r.outcome in ("ran", "na") for r in results)
