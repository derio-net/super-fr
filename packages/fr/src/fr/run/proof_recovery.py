"""Recheck the returning attempt's committed proof before releasing a held boundary."""

from __future__ import annotations

from pathlib import Path

from fr.ghclient import HostRefusedError
from fr.git import GitUnavailableError
from fr.hostclient import FORGE_ERRORS, PrIdentityError, client_for
from fr.run import ci_evidence, units
from fr.run.ci_evidence import CiEvidenceRefused
from fr.run.code_tree import code_tree, dirty_code_paths
from fr.run.evidence.suite import FRESH_LOG_WITNESS
from fr.run.model import RunState
from fr.run.ticket_inputs import digest
from fr.run.witness import parse_witness


def _check(root: Path, state: RunState, witness: str, pr: str | None) -> None:
    from fr.run.deliver import same_pr

    base = state.base_branch or ""
    parsed = parse_witness(witness)
    if parsed is None:
        raise CiEvidenceRefused("the returned tests proof is malformed")
    proof = parsed.inner()
    if not proof.tree or proof.tree != code_tree(root) or dirty_code_paths(root):
        raise CiEvidenceRefused("the returned tests proof no longer covers the product tree")
    if pr is not None:
        identity = ci_evidence.delivery_pr(
            root, client_for(root), base, state.branch, recovery=True, witness=proof.text()
        )
        if not same_pr(identity["url"], pr):
            raise CiEvidenceRefused("the open PR changed after the delivery return")
    if proof.kind == "ci":
        live = ci_evidence.verify_ci(root, expected_base=base, recovery=proof.text())
        if live != proof.text():
            raise CiEvidenceRefused("the returned CI proof was replaced or its base changed")
    else:
        # The original log can live outside this checkout. Its committed witness, not
        # some other unit's most recent log (or a new local file), is what we recheck,
        # by the rule it recorded.
        if not FRESH_LOG_WITNESS.fullmatch(proof.log):
            raise CiEvidenceRefused(
                f"the returned suite proof names no full-suite log: {proof.log!r}"
            )
        live, _ = ci_evidence.log_base(root, None, state.branch, base, recorded=proof)
        if (stands := ci_evidence.base_stands(root, proof, live)) is not None:
            raise CiEvidenceRefused(f"the returned suite proof's {stands}")


def revalidate(root: Path, state: RunState, key: str) -> None:
    """Raise CiPending (75) while the returned proof's CI is still running, or while whether
    the merge queue it relies on is enforced cannot be read (`EnforcementUnread`), or
    CiEvidenceRefused (2), which also names a forge whose other reads failed: that outage is
    never pending CI. Never redo a completed effect."""
    for record in state.steps.values():
        for unit in units.unit_keys(record):
            attempts = units.attempts(record, unit)
            if not attempts or not (ticket := attempts[-1].ticket):
                continue
            if digest((ticket.id, ticket.number, "return")) != key:
                continue
            if (
                ticket.refusal
                or ticket.effect != "agent"
                or "tests" not in ticket.terms["evidence"]
            ):
                return
            witness = units.evidence_of(record, unit).get("tests")
            if not witness or attempts[-1].outcome != "done":
                raise CiEvidenceRefused(f"{unit}: missing returned tests proof")
            pr = None
            if "pr" in ticket.terms["emits"]:
                pr = (record.emitted or {}).get("pr") or state.pr
                if not pr:
                    raise CiEvidenceRefused(f"{unit}: missing delivered PR")
            try:
                _check(root, state, witness, pr)
            except (GitUnavailableError, HostRefusedError, PrIdentityError) as exc:
                raise CiEvidenceRefused(f"{unit}: cannot revalidate tests: {exc}") from exc
            except FORGE_ERRORS as exc:
                raise CiEvidenceRefused(
                    f"{unit}: cannot read the forge to revalidate tests (not pending CI): {exc}"
                ) from exc
            return
    raise CiEvidenceRefused("publication receipt does not identify a current returned unit")
