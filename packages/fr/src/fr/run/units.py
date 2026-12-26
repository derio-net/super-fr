"""The ONE module that knows how a run cursor stores a unit.

Spec `2026-09-20-unit-record-unification-design.md` collapsed three per-unit
maps — `StepRecord.items` (state), `StepRecord.dispatch` (attempts) and the
top-level `RunState.accounting` (cost) — into a single `StepRecord.units` map
of `UnitRecord`. Three key spaces over one identity is how a unit's state
drifted from its history: `_complete_step` carried the maps forward one at a
time and silently deleted every dispatch record the day a step completed
(finding f7), and `_advance_group` had to re-derive the join at four call
sites.

**This module is the seam that made that collapse reviewable.** Phase 2 wrote
it over the OLD shape, changing no behaviour; phase 3 re-implemented exactly
these functions over `units` and swapped the model, and the callers did not
move. The invariant that bought that is a grep — outside this module,
`fr/run/model.py`, `fr/run/legacy.py` and `fr/artifacts/`, nothing in
`packages/fr/src/fr` names `.units` on a cursor (nor, before it, `.items`,
`.dispatch` or `.accounting`). Keep it: the next shape change is this file.

So every function here is **pure and shape-neutral**: it speaks of units,
states, attempts and cost, never of which map a fact lives in. Anything that
would force a caller to know the storage — "give me the units map" — is
deliberately absent.

Two rules of the v5 shape that this module, and only this module, upholds:

- **A write to one half of a unit never drops the other.** State and attempts
  live in ONE record now, so a wholesale state write (`with_unit_states`) is
  exactly the operation that could delete a unit's history — f7, one shape
  later. Every writer below edits a `UnitRecord` with `model_copy`, never
  rebuilds one from the half it was given.
- **One timestamp.** The moment fr dispatched a unit is its attempt's
  `dispatched`, recorded once.

Cost is no longer here: run 7 moved each attempt's estimate and measurement
into the run's usage file (spec `2026-09-25-lean-cost-aware-process-design.md`
§5.B.4), and with them the per-unit cost readers and their tripwire.
"""

from __future__ import annotations

from collections.abc import Mapping

from fr.run.model import (
    Attempt,
    RunState,
    StepRecord,
    UnitRecord,
)

__all__ = [
    "UnitAttempt",
    "attempts",
    "dispatch_recorded",
    "evidence_of",
    "fan_out_states",
    "last_attempt",
    "next_attempt_number",
    "open_attempt",
    "retire_failed_evidence",
    "unit_keys",
    "unit_record",
    "unit_state",
    "unit_states",
    "with_unit_record",
    "with_attempt_appended",
    "with_attempt_replaced",
    "with_evidence",
    "with_last_attempt_replaced",
    "with_unit_state",
    "with_unit_states",
]

UnitAttempt = Attempt
"""What one attempt to hold a unit is, named once so callers never spell the
concrete class. It was `DispatchRecord` until the v5 flip re-pointed it here —
one line, and `run_cmd.py`, which constructs
`UnitAttempt(dispatched=..., agent_type=..., harness=..., model=...)` and
annotates with it throughout, did not change."""


def _units(record: StepRecord) -> dict[str, UnitRecord]:
    """`record`'s unit map as a fresh mutable dict — the only `.units` read."""
    return dict(record.units or {})


def _with_units(record: StepRecord, mapping: dict[str, UnitRecord]) -> StepRecord:
    """`record` carrying `mapping` — the only `.units` write. An empty map is
    stored as absent, so a step with no units dumps no `units:` key at all."""
    return record.model_copy(update={"units": mapping or None})


# --------------------------------------------------------------- unit state


def unit_state(record: StepRecord, key: str) -> str | None:
    """`key`'s state under `record`, or `None` when it has none.

    `None` covers two genuinely different situations and deliberately does not
    distinguish them, because no caller needs to: a unit this step has never
    recorded, and a `step/<step-id>` unit which by §4.B carries no state at all
    (`StepRecord.state` is that fact's one home).
    """
    unit = (record.units or {}).get(key)
    return None if unit is None else unit.state


def unit_record(record: StepRecord, key: str) -> UnitRecord | None:
    """`key`'s whole `UnitRecord` (state, attempts, evidence), or `None`."""
    return (record.units or {}).get(key)


def with_unit_record(record: StepRecord, key: str, unit: UnitRecord) -> StepRecord:
    """`record` with `key` set to `unit` wholesale — for a writer that has
    already composed the whole unit (`fr.run.adopt.carry_forward`)."""
    mapping = _units(record)
    mapping[key] = unit
    return _with_units(record, mapping)


def unit_states(record: StepRecord) -> dict[str, str]:
    """Every unit of `record` that carries a state, as a plain mutable dict.

    A copy, always: the models are frozen, and a caller that merges markers
    into this map (`_advance_group`, `_resolve_member`) must not be able to
    mutate the cursor by accident. A `step/<step-id>` unit has no state and is
    therefore absent here — it is not a unit with the state `None`.
    """
    return {key: unit.state for key, unit in (record.units or {}).items() if unit.state is not None}


def with_unit_state(record: StepRecord, key: str, state: str) -> StepRecord:
    """`record` with `key`'s state set to `state`, creating the unit if needed."""
    states = unit_states(record)
    states[key] = state
    return with_unit_states(record, states)


def with_unit_states(record: StepRecord, states: dict[str, str]) -> StepRecord:
    """`record` with its unit states replaced wholesale by `states`.

    **Attempts already recorded survive — always.** State and attempts live in
    one `UnitRecord`, so this is exactly the operation that could drop a
    unit's history (the f7 defect, one shape later). Hence:

    - a key in `states` keeps its existing record and only its state moves;
    - a key NOT in `states` loses its state, but a unit that still has
      attempts or evidence is kept, stateless, rather than deleted. Callers
      only ever widen the map (`{**states, **manual_markers}`), so this is a
      guard and not a live path — but the wrong default here is silent loss.
    """
    existing = _units(record)
    merged: dict[str, UnitRecord] = {}
    for key, unit in existing.items():
        if key in states:
            continue
        if unit.attempts or unit.evidence:
            merged[key] = unit.model_copy(update={"state": None})
    for key, state in states.items():
        prior = existing.get(key)
        merged[key] = (
            UnitRecord.model_validate({"state": state})
            if prior is None
            else UnitRecord.model_validate({**prior.model_dump(), "state": state})
        )
    # Order: the caller's order for stated units (it is what `fr run status`
    # prints and what a diff of the cursor shows), stateless survivors first
    # only because they were there first.
    return _with_units(record, merged)


# ------------------------------------------------------------------ attempts


def attempts(record: StepRecord, key: str) -> tuple[UnitAttempt, ...]:
    """Every attempt recorded for `key`, oldest first — empty when there are
    none. An empty tuple is a real answer, never "unknown": a unit fr adopted
    from a plan on disk was genuinely never dispatched."""
    unit = (record.units or {}).get(key)
    return () if unit is None else tuple(unit.attempts)


def next_attempt_number(state: RunState, owner: str, key: str) -> int:
    """Reshape may reopen a unit; retained prefixes are not new attempts."""
    high = 0
    for records in (state.steps, *(history.steps for history in state.reshape_history or ())):
        if owner in records:
            prior = attempts(records[owner], key)
            if prior:
                last = prior[-1].ticket
                high = max(high, len(prior), last.number if last else 0)
    return high + 1


def retire_failed_evidence(record: StepRecord, key: str) -> StepRecord:
    """On retry keep a failed ticket's proof with its owner, never as current proof."""
    unit = unit_record(record, key)
    if not unit or not unit.evidence or len(unit.attempts) < 2:
        return record
    previous = unit.attempts[-2]
    if previous.outcome != "failed" or not previous.ticket:
        return record
    archived = previous.ticket.model_copy(update={"prior_evidence": unit.evidence})
    old = previous.model_copy(update={"ticket": archived})
    history = (*unit.attempts[:-2], old, unit.attempts[-1])
    return with_unit_record(
        record, key, unit.model_copy(update={"evidence": None, "attempts": history})
    )


def open_attempt(record: StepRecord, key: str) -> UnitAttempt | None:
    """`key`'s OPEN attempt (`returned is None`), or `None` when it is free.

    The witness of decision u1: a unit is HELD iff this is not `None`. At most
    one attempt is open and it is the LAST one — `validate_run` enforces both —
    so the tail is the whole answer. A `synthesized` attempt is never a hold
    (`fr.run.model.Attempt.synthesized`): it has no `returned` only because fr
    never knew one, and its unit may long since be `done`.
    """
    recorded = attempts(record, key)
    if not recorded or recorded[-1].returned is not None or recorded[-1].synthesized:
        return None
    return recorded[-1]


def dispatch_recorded(record: StepRecord, key: str) -> bool:
    """Did fr ever RECORD dispatching `key` — is there any witness at all?

    False for a unit with no attempts (adopted from disk, or never reached),
    and ALSO for one whose only attempt is `synthesized`: that attempt carries
    a migrated cost snapshot, not a hold, and a cursor that predates the
    dispatch record has no witness however much it has spent. `advance` falls
    back to the unit's state in exactly this case and no other (decision u1).
    """
    return any(not attempt.synthesized for attempt in attempts(record, key))


def _with_attempts(record: StepRecord, key: str, recorded: tuple[UnitAttempt, ...]) -> StepRecord:
    mapping = _units(record)
    unit = mapping.get(key) or UnitRecord()
    mapping[key] = unit.model_copy(update={"attempts": recorded})
    return _with_units(record, mapping)


def with_attempt_appended(record: StepRecord, key: str, attempt: UnitAttempt) -> StepRecord:
    """`record` with `attempt` appended to `key`'s history.

    Never overwrites: a failed unit that is retried, or one `--redispatch`ed
    over a lost agent, keeps every prior attempt. That list is the forensic
    trail gh-503 asked for. The unit's STATE is untouched — and a unit that
    did not exist yet is created without one, which is exactly right for the
    one caller that does that: a flat step's `step/<step-id>` unit (§4.B).
    """
    return _with_attempts(record, key, (*attempts(record, key), attempt))


def with_attempt_replaced(
    record: StepRecord, key: str, index: int, attempt: UnitAttempt
) -> StepRecord:
    """`record` with the attempt at `index` (as `attempts` lists them) replaced: the closed
    review whose checked round is read when the next one is issued."""
    recorded = attempts(record, key)
    return _with_attempts(record, key, (*recorded[:index], attempt, *recorded[index + 1 :]))


def with_last_attempt_replaced(record: StepRecord, key: str, attempt: UnitAttempt) -> StepRecord:
    """`record` with `key`'s LAST attempt replaced by `attempt`.

    The one mutation shape every write to an open hold shares — `claim`'s
    identity fill, `claim --abandoned`, `--redispatch`'s abandon and
    `resolve`'s close all rewrite exactly the tail, because the open attempt
    IS the tail. Callers establish that the unit is held (`open_attempt`);
    this does not re-derive it, so there stays exactly one place that decides
    what "open" means. A key with no attempt at all is a caller bug and raises
    `KeyError`, as it did when the attempts had a map of their own.
    """
    recorded = attempts(record, key)
    if not recorded:
        raise KeyError(key)
    return _with_attempts(record, key, (*recorded[:-1], attempt))


# --------------------------------------------------------------- evidence


def evidence_of(record: StepRecord, key: str) -> dict[str, str]:
    """`key`'s verified evidence — `{obligation: journal entry id}` (§4.E).

    An empty dict is a real answer and covers two situations the caller does
    not need to tell apart: a step that declares no obligation at all, and a
    unit resolved before the gate existed. The SECOND is visible debt — but
    "which units owe evidence" is a question about the MANIFEST (which steps
    declare it), not about the cursor, so it is answered by the caller that
    has one, not guessed at here.

    A copy: the models are frozen, and no reader may hand a caller something
    that looks mutable but silently is not part of the cursor.
    """
    unit = (record.units or {}).get(key)
    return dict(unit.evidence or {}) if unit is not None else {}


def with_evidence(record: StepRecord, key: str, evidence: Mapping[str, str]) -> StepRecord:
    """`record` with `evidence` MERGED onto `key`'s existing evidence.

    Merged, never replaced, for the same reason `_resolve_member` merges
    `emitted`: a step may carry more than one obligation and they need not be
    satisfied in one call. The unit is created (stateless) when absent rather
    than silently dropping the write — `with_unit_states` already keeps a
    stateless unit that has evidence, so such a record is representable and
    must not be lost between here and there.
    """
    mapping = _units(record)
    prior = mapping.get(key)
    merged = {**(prior.evidence if prior is not None and prior.evidence else {}), **evidence}
    base = prior.model_dump() if prior is not None else {}
    mapping[key] = UnitRecord.model_validate({**base, "evidence": merged or None})
    return _with_units(record, mapping)


def without_tests_evidence(record: StepRecord, key: str) -> StepRecord:
    """`record` with `key`'s `tests` witness removed, and `tests` dropped from
    its `unobserved` list — what a new attempt resolved with no suite log
    leaves (review r2-3): a witness belongs to the attempt that ran the suite.
    Unchanged when the unit carries no `tests` evidence."""
    mapping = _units(record)
    prior = mapping.get(key)
    if prior is None or not prior.evidence or "tests" not in prior.evidence:
        return record
    evidence = {k: v for k, v in prior.evidence.items() if k != "tests"}
    gates = [g for g in evidence.get("unobserved", "").split(",") if g and g != "tests"]
    if gates:
        evidence["unobserved"] = ",".join(gates)
    else:
        evidence.pop("unobserved", None)
    mapping[key] = prior.model_copy(update={"evidence": evidence or None})
    return _with_units(record, mapping)


# ----------------------------------------------------------------- the units


def unit_keys(record: StepRecord) -> tuple[str, ...]:
    """Every unit key `record` knows anything about, sorted.

    A flat `kind: agent` step records a `step/<step-id>` unit with attempts
    and no state, and it must not be invisible to a walk.
    """
    return tuple(sorted(record.units or {}))


def fan_out_states(state: RunState) -> dict[str, str]:
    """The unit states of the step that fans out — NOT of the cursor.

    At most one step of a shape fans out (`for_each: phase`), and adoption
    deliberately moves the cursor PAST it when every phase is done, so reading
    the cursor's record made "N/M phases complete" vanish for exactly the steps
    where it is most worth printing. Scanning for the record that carries unit
    states needs no knowledge of the workflow's step names.
    """
    for record in state.steps.values():
        states = unit_states(record)
        if states:
            return states
    return {}


# ------------------------------------------------------------ last attempt
#
# Cost left the cursor in run 7 (the usage file holds it); `last_attempt` stays
# because a unit's tail attempt is still what a resolve closes.


def _owner(state: RunState, key: str) -> str | None:
    # Flat loops share phase/N keys. The cursor owns the current evidence
    # window, even if an earlier loop already closed the same phase.
    current = state.steps.get(state.cursor)
    if current and key in (current.units or {}):
        return state.cursor
    for step_id, record in state.steps.items():
        if key in (record.units or {}):
            return step_id
    return None


def last_attempt(state: RunState, key: str) -> UnitAttempt | None:
    """`key`'s most recent attempt anywhere in `state`, or `None`.

    Handed back whole rather than as a timestamp, because a caller needs
    several of its fields at once: the window edges `dispatched`/`returned`,
    and the `(session, agent)`
    pair that says WHICH transcript is this attempt's (§4.D.1).
    """
    step_id = _owner(state, key)
    if step_id is None:
        return None
    recorded = attempts(state.steps[step_id], key)
    return recorded[-1] if recorded else None
