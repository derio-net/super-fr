---
fr_schema: 3
---
# Wave driver truth: one in-flight cap, hand-backs that reach the session, `done` is idle

Issues: derio-net/super-fr#1821, derio-net/super-fr#1822, derio-net/super-fr#1823 (triage
batch `driver-truth`).

## Background

Three driver defects stalled waves 27 and 28 on 2026-11-30.

1. **Two cap counts** (#1821). The pure pass (`fr/triage/batch_drive.py`, step 4) counts an
   in-flight slot as a batch in `IN_FLIGHT` that is not a delivered PR waiting on a later
   queue than the open one (wave-merge-queue R36). The executor
   (`fr/triage/wave_driver_execute.py`, `run_pass`) starts its count from every batch in
   `LIVE_STAGES`, R36 not applied, and refuses a planned `dispatch` once that count reaches
   the cap (`_act`). With two R36-exempt PRs, every pass planned two dispatches and refused
   them, and wave 28 never started.
2. **Hand-backs that cannot reach the session** (#1822).
   - `fr_herdr.runner.HerdrRunner` reads a session's status by tab label
     (`_tabs_labelled`), which survives a restart, but `message` prompts by agent name
     (`agent prompt <agent_name(item.id)>`). herdr clears a name when its agent exits, and
     `fr_herdr.restart.restart` falls back to typing the `claude` command when
     `agent start <name>` is refused (`_start_named`), so the relaunched agent has no name.
     The message then fails `agent_not_found` while the status reads idle.
   - `queue_exec._eject` records `queue_eject` and returns the hand-back's line. A failed or
     waiting hand-back says "retried next pass", but the entry has left the queue and no
     later pass tries it again. #1789's session sat idle for about 28 hours.
3. **herdr `done` read as "no session"** (#1823). herdr reports `done` for a live agent whose
   turn finished while its pane was not focused ("idle and done normally indicate the agent is
   ready for input"; herdr's own guide). `fr_claude_cloud` documents `done` the same way: the
   agent finished its last turn and can still be messaged. Yet `handback_rules.red_decision`
   maps `done` to `needs_you`, and the conflict and archive-conflict paths
   (`wave_driver_recovery.py`, `wave_driver_export.py`) treat it like `absent`, starting a
   fresh conflict session beside a live one. The batch board (`readiness._whose_move`) calls
   such a PR the operator's move. The red hand-back also fires on any red head, including a
   mid-run push long before `deliver`, where red CI is expected and the run's own loop owns it.

## Requirements

| ID | Requirement |
|---|---|
| R1 | One pure function decides which batches hold an in-flight slot: a batch in an in-flight stage, less a delivered PR that waits on a later queue than its repo's open one (R36). The pass plans dispatches against it, and the plan carries that occupant set as it stood before this pass's dispatches. |
| R2 | The executor starts its in-flight count from the plan's occupant set, never from its own stage count. A planned dispatch the executor still refuses on the cap is printed as a warning that names the plan's occupants and the executor's count, never as a silent `held`. |
| R3 | One definition says whether a session status can take a message: `idle` and `done` can. The red decision, the conflict hand-back (at a probe and at a merge), the archive-conflict hand-back and the shared offer step all read it: a `done` session is messaged as an idle one, never recorded as "no session can take it" and never given a fresh conflict session. `absent` keeps its meaning. |
| R4 | The batch board's "whose move" reads a `done` session as the session's move, as it reads an idle one. |
| R5 | A failing batch PR is handed back to its session only when the run cursor at that head records `deliver` done, or when no run cursor names the branch. A cursor at an earlier step gives a warning that the run's own loop owns the red head, with no event and no hand-back. A cursor that is unread, read at another head, or has no clone gives a warning that the hand-back waits, with no event, planned again next pass. Each of these warnings is said once per batch, head and cursor state, never on every pass. An eject's hand-back (R8) is not subject to this rule. |
| R6 | The herdr runner messages a session through the pane that hosts the agent in the item's labelled tab, the identity its status is read from. A tab with no agent pane, or with more than one, is a failed message that names the item. The managed-pane checks keep their meaning. |
| R7 | A herdr restart whose plan names the agent re-applies the name to the pane once the session has resumed, when the pane's agent does not carry it. A failed rename leaves the restart successful and its outcome says the name was not restored. |
| R8 | When the merge queue ejects a batch entry for a conflict or a red combination and the eject's decision is not `skip`, the executor records a `handback_owed` event on the batch first, before it records `queue_eject` and before it tries the hand-back, so no crash between them leaves an eject with nothing owed. The event carries what a retry needs: the PR, the head, the reason, the detail, the failing checks, the conflict paths, the base, the slots and the decision. An operator eject, a `skip` decision and a non-batch entry record none. |
| R9 | An owed hand-back is discharged by a later event of the same batch at the same head whose kind matches its reason (`red_handback` for `red`, `conflict` for `conflict`), whatever it delivered, or by the PR's live head moving away from it. |
| R10 | Each pass, the pure pass plans the hand-back of every batch whose latest owed hand-back is not discharged and whose open PR is still at that head, and counts it as pending work. The executor runs it through the same hand-back an eject uses, budgets included. "retried next pass" is said only where such a retry is planned. |
| R10a | An owed hand-back still not discharged 30 minutes after its event is shown as a Need on the board and in the driver's Needs, naming the batch, the PR, the head and the reason, so a hand-back that no session takes (a runner this driver does not carry, a session that stays blocked, a status that cannot be read) never stalls unseen. |
| R11 | The triage judgements file moves to schema 15: every engine write stamps 15, every reader accepts 1–15, and a file stamped below 15 that carries a `handback_owed` event is refused. The fr-triage skill (and its two mirrors), the pages and AGENTS.md lines that state the stamp say 15. |

## Design

### R1, R2 — the cap (`batch_drive.py`, `wave_driver_execute.py`)

`batch_drive.cap_occupants(snap, stages, open_waves) -> frozenset[str]` holds step 4's
comprehension unchanged (the R36 test reads `wave_queue.waits_on_queue`). Step 4 copies it
into its working `occupants` set, and the returned `Pass` gains `occupants: frozenset[str]`,
the set before any planned dispatch. `run_pass` sets `in_flight = len(plan.occupants)` (`plan` is the `Pass`). The
`_act` cap check stays as a guard; when it fires it returns a `warn` line, "planned, but the
executor counts N in flight against the cap M (plan: <occupants>)", so a disagreement is seen.

### R3, R4 — `done` takes a message (`handback_rules.py`, recovery, export, readiness)

`handback_rules.TAKES_MESSAGE = frozenset({"idle", "done"})` and `takes_message(status)`.
`red_decision` rule 3: `takes_message` → `handback`, `absent` → `needs_you`, else `wait`.
`_offer` messages when `takes_message(status)` and then returns `"idle"`, so its three callers
(probe conflict, merge conflict, archive conflict) keep one `status == "idle"` branch; their
"no session" tests become `status in (None, "absent")`. `_recover` passes the read status to
`red_decision` unchanged. `readiness._whose_move` reads `done` with `idle`. The herdr and
cloud runners keep reporting `done`: the protocol's six values do not change.

### R5 — red after deliver (`batch_drive._member_reports`)

For a failing PR, `_member_reports` calls `handback_plan.red_actions(bid, pr, delivered,
warned)` with `readiness.delivered(batch, pr, qs)` and `snap.warned`:

- `delivered` or `no-cursor`: `_red_action`, as today (moved with it).
- `at-step`: `Action("warn", …, "PR #N CI failing at H: <checks>; run R is at S: its own loop
  owns it")`, not `red`, so the executor writes no event.
- `unread`, `stale-head`, `no-clone`: `Action("warn", …, "…; <reason>: the hand-back waits")`,
  not `red`.

Each non-red warn carries the key `red-wait\0<batch>\0<head>\0<state>` in `head`, and
`red_actions` returns nothing for a key already in `snap.warned`, as the existing once-said
warns do (`_idle_actions`), so it is said once per batch, head and cursor state.

`batch_drive.py` is budget-held (1,900 lines, 1,840 used), so R5's branch and R10's planning
live in the new pure module `fr/triage/handback_plan.py`; `batch_drive.py` keeps only
`cap_occupants` and two calls.

The queue's eject goes through `_queue_hand_back` → `_recover`, not `_member_reports`, so it is
unaffected (an entry is admitted only once delivered).

### R6, R7 — herdr identity (`fr_herdr/runner.py`, `fr_herdr/restart.py`)

`HerdrRunner._agent_pane(item)`: one `tab list` and one `agent list`; the agents whose
`tab_id` is one of the item's labelled tabs; exactly one → its `pane_id`, else `HerdrError`
("no agent pane in the tabs labelled <item>" or "<n> agent panes …"). `message` prompts
`agent prompt <pane_id> <text>` on both its paths; the managed path already holds that pane
(`d.pane`) and prompts it. `restart.restart`, after `_same_session`, reads the pane's agent:
when `plan.name` is set and the agent's `name` differs, `agent rename <pane> <plan.name>`; an
error there gives `Outcome(pane, True, "restarted; name not restored: <error>")`.

### R8–R11 — the owed hand-back (`model.py`, `queue_exec.py`, `batch_drive.py`, `wave_driver_queue.py`)

`HandbackOwedEvent(kind="handback_owed", at, pr, head, reason: conflict|red, detail, checks,
paths, base, slots, decision)` joins `BatchEvent`; `SCHEMA_15_EVENTS = {"handback_owed"}`
joins `_EVENT_SCHEMAS`; `JUDGEMENTS_SCHEMA: Literal[15] = 15`, `JUDGEMENTS_READS` gains 15, and
the stamp-history comment gains a line for 15. The surfaces that state the stamp move with it:
`plugins/super-fr/skills/fr-triage/SKILL.md` (`schema: 15`, pinned by
`tests/unit/test_fr_triage_skill_schema.py`) and its OpenCode and Hermes mirrors (regenerated by
`scripts/sync-opencode.py` and `scripts/sync-hermes.py`), `docs/explainers/fr-triage.md`,
`docs/herdr-control-sessions.md`, and the two AGENTS.md lines that say "writes 14".

`QueuePorts` gains `owe: Callable[[QueueAction], None] | None`. `_eject` calls it first, before it
records `queue_eject`, for a `conflict` or `red` reason whose `decision` is not `skip`. A re-eject
after a crash owes a second time, which R9 discharges like the first. The driver's `owe` appends
the event to the batch (an `OtherEntry` such as `closeout#N` has no batch and owes nothing here:
R27's own close-out hand-back keeps its rules).

`handback_rules.owed_handback(batch, live_head) -> HandbackOwedEvent | None` is the pure
discharge rule of R9 (the matching kind, at the owed head, after the owed event).
`handback_plan.owed_actions(snap)` plans `Action("eject-handback", bid, detail, pr, head)` for
each open batch PR it returns one for (`batch_drive_types.ActionKind` gains `eject-handback`),
and the pass counts each as pending work. `_act` rebuilds the `QueueAction` from the event and
calls `_queue_hand_back`. A delivered, decided (`needs_you`) or budget-held hand-back writes its
event and stops being planned.

R10a: `views.needs_you` adds a `handback-owed` Need for each batch whose `owed_handback` is older
than 30 minutes at `snap.now`, read from the same pure rule, so the board and the driver agree.
The paths that write no event (a runner this driver does not carry, a session that stays
`blocked` or `unknown`, a status read that fails) therefore surface there instead of stalling.

## Design shape

```
packages/fr/src/fr/triage/
  batch_drive.py          + cap_occupants()            R1   one occupant rule
                          ~ step 4 uses it; Pass.occupants
                          ~ _member_reports -> handback_plan.red_actions   R5
                          ~ calls handback_plan.owed_actions               R10
  handback_plan.py        + red_actions(): after deliver, warns said once  R5   (new, pure)
                          + owed_actions(): `eject-handback` per owed      R10
  batch_drive_types.py    ~ ActionKind + "eject-handback"                  R10
  views.py                ~ needs_you + "handback-owed" after 30 min       R10a
  wave_driver_execute.py  ~ in_flight = len(plan.occupants); cap guard warns  R2
                          + _act("eject-handback") -> _queue_hand_back      R10
  handback_rules.py       + TAKES_MESSAGE, takes_message()                  R3
                          ~ red_decision rule 3 reads it
                          + owed_handback()                                 R9
  wave_driver_recovery.py ~ _offer messages idle|done; "no session" = absent  R3
  wave_driver_export.py   ~ archive conflict: done is not "no session"      R3
  readiness.py            ~ _whose_move: done is the session's move         R4
  queue_exec.py           ~ _eject: ports.owe(action) before queue_eject    R8
  wave_driver_queue.py    + owe(): append handback_owed                     R8
  model.py                + HandbackOwedEvent, schema 15                    R11
packages/fr-herdr/src/fr_herdr/
  runner.py               + _agent_pane(); message -> agent prompt <pane>   R6
  restart.py              ~ after resume: agent rename <pane> <name>        R7
plugins/super-fr/skills/fr-triage/SKILL.md  ~ schema: 15 (+ 2 mirrors)      R11
docs/explainers/fr-triage.md, docs/herdr-control-sessions.md, AGENTS.md  ~ 15  R11
```

## Verification

strategy: candidate
gate: herdr-handback-live=tester
settle.conflicts: report — batch driver-truth: the wave driver owns this PR's mergeability
settle.ci: report — batch driver-truth: the wave driver owns this PR's CI

- driver-cap-one-rule: none — (R1, R2) CI unit tests over the pure pass and the executor with two R36-exempt PRs at the cap.
- driver-done-takes-handback: none — (R3, R4) CI unit tests over `red_decision`, the three conflict offers and the board with a fake runner reporting `done`.
- driver-red-after-deliver: none — (R5) CI unit tests over `red_actions` for each `delivered` state, said once per head.
- driver-eject-handback-owed: none — (R8–R11, R10a) CI unit tests over the queue executor (owe before eject, no owe on `skip`), the pure pass, the Need and the schema gate, with a fake messenger that fails once.
- herdr-handback-by-pane: none — (R6, R7) CI unit tests over `HerdrRunner.message` and `restart` with herdr's CLI faked.
- herdr-handback-live: live — (R6, R7) only a real herdr server shows a hand-back reaching a restarted, unnamed agent and a restart keeping the name.

The run's `candidate` walk installs the branch into a throwaway prefix and smokes it.

## Test Plan

- [tester] (rows: herdr-handback-live) post-merge — operator-driven: on the live wave driver with herdr, restart an idle batch
  session with `fr-herdr restart-idle --yes`, then check `herdr agent list` shows the agent
  under its `b-…` name. Make that batch's PR red after `deliver` (or wait for a queue eject)
  and see the driver line "handed back to its session" and the prompt arrive in the pane,
  including when the agent's name was cleared by hand first (`herdr agent rename <pane>
  --clear`). Record the walk on `herdr-handback-live`.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-batch-driver-truth | `derio-net/super-fr` | `2026-11-30-batch-driver-truth` | — |
