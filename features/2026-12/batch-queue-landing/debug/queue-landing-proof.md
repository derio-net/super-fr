<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-queue-landing--queue-landing-proof

<!-- fr:journal kind=repro scope=debug id=repro-five created=2026-12-24T20:41:58+00:00 -->
### repro-five · repro · All five members reproduce at e28aeaaeb (v11.5.0)

Throwaway pytest over the real functions, 5 passed (each asserts its defect).
- #2081: a commit with the tested combination's parents and an extra file; land_push returned landed and main moved to it.
- #1816: slot_check with ci-ok=failure beside a cancelled job of the same run: verdict failing.
- #1861: merge_ref_trust_allowed is True under push (nothing required) and under merge while the branch has no non_fast_forward rule; branch_rules is never asked.
- #1894: the R12 scanner run over fr/commands finds pr_branches (prs, batch_prs) and _known_pr (prs, batch_prs).
- #1913: queue add builds ForgeLoginAuthority with a lambda that drops its repo argument.

<!-- fr:journal kind=hypothesis scope=debug id=hyp-one-cause created=2026-12-24T20:42:10+00:00 -->
### hyp-one-cause · hypothesis · Hypothesis: one root cause behind the five members

The batch rule assumes one cause. Candidate: the queue accepts indirect evidence (parents, a conclusion, time) for the tree it lands.

<!-- fr:journal kind=ruled-out scope=debug id=out-one-cause created=2026-12-24T20:42:24+00:00 -->
### out-one-cause · ruled-out · Ruled out: the five do not share one cause

Only #2081, #1816 and #1861 touch the landing proof, and each fails at a different place: land_push, slot_check, merge_ref_trust_allowed. #1894 is PR lookup in fr/commands and #1913 an unused lambda argument with no effect. No single edit fixes two of them.

<!-- fr:journal kind=discovery scope=debug id=live-exposure created=2026-12-24T20:42:38+00:00 -->
### live-exposure · discovery · On this repo main forbids force-push and requires ci-ok, so #1861 is not reachable here

rules/branches/main holds deletion, non_fast_forward and required_status_checks (ci-ok). Under land: push merge_ref_trust_allowed is already off. #1861 matters for a consumer repo with trust_merge_ref on.

<!-- fr:journal kind=decision scope=debug id=five-causes-answered created=2026-12-24T20:48:43+00:00 -->
### five-causes-answered · decision · Fix all five causes in this PR; rebuild-and-halt for #2081; one re-run for #1816; no follow-up

Asked in one form after the investigation found five causes; the answers came back at 20:45:48Z: scope all-five, tree rebuild-halt, cancelled rerun-once, followup none. Recorded without answered-by: the form was opened while the entries above were still being written, so fr's transcript check, which counts only a question asked after the last entry, refuses the claim.

<!-- fr:journal kind=root-cause scope=debug id=root-causes created=2026-12-24T21:13:28+00:00 -->
### root-causes · root-cause · Five separate causes, one per member

- #2081: landing evidence is the recorded commit's parents (queue_exec.land_push), because the tree was only ever computed at build and never again; the record naming the commit is on the unreviewed state branch.
- #1816: slot_check judges a required check by its own conclusion; the cancelled-only rule (ci_rerun.rerun_verdict) admitted pull_request runs alone and no queue reader called it.
- #1861: queue_trust pins time on the premise that main only moves forward, and merge_ref_trust_allowed read required checks but never the rule that makes the premise true.
- #1894: pr_branches and _known_pr predate Facts.collected_prs, and the R12 tripwire scans fr/triage only.
- #1913: queue add's client factory closes over one client and drops its repo argument.

<!-- fr:journal kind=finding scope=debug id=fixed-five created=2026-12-24T21:13:52+00:00 state=fixed -->
### fixed-five · finding [fixed] · Fixed, one commit per cause, each pinned by a test that failed first

27 tests failed before the fixes (plus one file that could not load) and pass after.
- #2081: queue_tree_proof.prove_trees merges the entries again before the push; another tree halts. test_queue_land.py, test_queue_regen.py.
- #1816: read_slots asks read_verdict with event push; the queue-rerun action starts the failed jobs once. test_queue_exec.py, test_wave_queue_trains.py, test_triage_batch_drive_cmd.py.
- #1861: trust is off unless a ruleset blocks force-pushes, under both land modes. test_queue_trust_rules.py.
- #1894 and #1913: the accessors, the repo argument, and the tripwire over fr/commands. test_triage_queue_cmd.py, test_tripwire_collected_prs.py.

<!-- fr:journal kind=finding scope=debug id=retry-dead-end created=2026-12-24T21:14:16+00:00 state=fixed -->
### retry-dead-end · finding [fixed] · A halt over a planted commit could not be retried

queue_retry only lifts the halt; the recorded commit stayed in the train, so the next landing would halt on it again until main moved. The halt text promised a rebuild. The halt now also ends the train, for a planted release commit too.
