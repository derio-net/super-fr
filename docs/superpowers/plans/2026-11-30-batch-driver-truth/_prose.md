# Wave driver truth — implementation plan

Three phases, one per member issue, in the order the stall bit: the cap (#1821) unblocks
dispatch, `done`/deliver (#1823) makes red and conflict hand-backs land on live sessions, and
the herdr identity plus the owed eject hand-back (#1822) closes the 28-hour stranding.

Phase 1 is the skeleton: its first task is the change fragment and a trivial test, so CI runs
green on the branch before the cap change lands. `batch_drive.py` is budget-held (1,900 lines,
1,840 used), so phases 2 and 3 put their planning logic in the new pure module
`fr/triage/handback_plan.py` and leave only calls in `batch_drive.py`.

Phase 3 moves the triage judgements file to schema 15 (`handback_owed`). That stamp is pinned by
the fr-triage skill and its two generated mirrors (`test_fr_triage_skill_schema.py`), so the
phase regenerates both mirrors. Judgements live in the triage cache, not in a registered
artifact kind, so no `fr migrate` hop is owed: readers accept 1–15 and a writer stamps 15.
