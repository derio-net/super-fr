<!-- fr:journal-schema=5 -->
# Journal: 2026-12-01-run-leftovers-phase

<!-- fr:journal kind=decision scope=plan id=leftover-fix-reopens-first created=2026-12-01T22:39:30+00:00 phase=1 -->
### leftover-fix-reopens-first · decision · A leftover's "fix it" way out reopens it first, so the fix needs no operator (phase 1)

`unauthorized_fixes` (unchanged) refuses a `fixed` record straight out of an effective
out-of-scope without `answered_by=operator`. So the "fix it" line that R3/R4/R5 print is
`fr journal add --kind finding --resolves <id> --state open ...` (a reopen; `--phase N` or
`--global` in a plan journal), fix it, then `fr journal resolve --state fixed`, which needs
no operator. Verified through the CLI (reopen, fix, `fr journal check` exits 0). The other
way out is an out-of-scope record carrying `--answered-by operator` (R2).

<!-- fr:journal kind=decision scope=plan id=reverse-check-window created=2026-12-01T22:39:30+00:00 phase=1 -->
### reverse-check-window · decision · R1a's reverse check: own-phase ids only, refuted ones exempt, skipped over a malformed or unreadable return (phase 1)

A phase review owns `p<N>(<letter>)?-r<k>` for ITS phase N (a finding filed against a later
phase keeps its reviewer's phase in its id). The window is the step's `since` (created at
or after it, to the second) — the rule the spec/debug forward check already used, now one
helper `created_since`. A minted id already resolved `refuted` no longer refuses (the
journal is append-only, so that is the cure the refusal names). When a block is malformed
the forward refusal already fires and the reverse direction waits for the re-dispatch; when
a return is unreadable it is noted `unobserved=reviewer-return`.

<!-- fr:journal kind=discovery scope=plan id=leftover-fixture-renames created=2026-12-01T22:39:30+00:00 phase=1 -->
### leftover-fixture-renames · discovery · Existing fixtures that filed a run-authored id out of scope now model a reviewer's `out` finding (phase 1)

`tests/unit/test_deliver_leftovers.py` and `tests/unit/test_journal_file.py` used `f1`
(run-authored, untagged) as a truly out-of-scope finding; under R1 that is a leftover, so
they now use the spec reviewer's `s1` tagged `out`. `test_journal_cmd.py`'s
`test_require_reviews_passes_with_only_out_of_scope_findings` likewise journals `p1-r1`
tagged `out`, and `tests/integration/test_exit_gates_deliver.py`'s `p1-f2` is now
`p1-r2` (the fast tier's first pass caught it). No `review-findings` fixture needed renaming: the verdict capture for
`check_returned_findings-problems` holds malformed returns, over which the reverse check
waits.

<!-- fr:journal kind=discovery scope=plan id=docs-stale-until-phase-3 created=2026-12-01T22:39:30+00:00 phase=1 -->
### docs-stale-until-phase-3 · discovery · fr docs check reports fr-debugging.md, reference/cli.md and reference/workflow-shapes.md stale (phase 1)

This phase touched code those pages cover (journal model/file/leftovers, journal_cmd,
run_cmd, deliver, the review-return checks). Phase 3's prose task (R15) owns the page
edits; `deliver` refuses until then.

<!-- fr:journal kind=discovery scope=plan id=plan-spec-journal-slug-public created=2026-12-01T22:39:30+00:00 phase=1 -->
### plan-spec-journal-slug-public · discovery · fr.plan_review.journal._spec_journal_slug renamed plan_spec_journal_slug (phase 1)

journal-check reads the journal of the spec a plan's `_meta.yaml` names through it; it was
already imported across modules (`plan_review/sizing.py`), so it is public now.

<!-- fr:journal kind=discovery scope=plan id=fast-tier-workers created=2026-12-01T22:39:30+00:00 phase=1 -->
### fast-tier-workers · discovery · The fast tier selects ~12.4k tests here (journal.model is imported almost everywhere); run with -n 6 (phase 1)

`--fr-scope origin/main` selected 12,443 tests because this phase changes
`fr.journal.model`. At `-n 2` on this loaded host (load ~15 on 12 cores) it paced at ~3 h,
so it ran with the same selection at `-n 6`: 12325 passed, 118 skipped in 35 min, after
the last code commit.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-01T22:39:30+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the reverse check reuses the one dispatch walk and one message builder (review_return.unreturned_problem) from both callers; the only cleanup, passing the lens grammar's match instead of a lambda, landed in its own commit

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-01T22:39:30+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

the filing refusal and the archive body read leftover_ids through the formatter (fr.journal.leftovers) and the one _ends_in filter; nothing duplicated to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · R1a's phase reverse check owned only the reviewed phase's ids (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · R1a judged only ids journaled inside a review window (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · legacy s-r<k> spec-reviewer ids counted as run-authored (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · printed reopen line reused a derived id (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-01T23:55:20+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 4 findings, all in scope, all fixed (phase 1)

Dispatched reviewer read journal/model.py, journal/leftovers.py, journal/file.py, run/review_return.py, run/evidence/review.py and lenses.py, run/deliver.py, record/pr_body.py, archive_followups.py, journal_cmd.py, run_cmd.py and the tests. Confirmed R1-R5, layering and the fixture renames; judged the executor reopen-first decision sound. Raised p1-r1..p1-r4, all fixed with tests (86331a99f, e1682a4b7, c6cc2682e, 9c80a506b); fast tier 12420 passed.

<!-- fr:journal kind=decision scope=plan id=reverse-check-window-2 created=2026-12-01T23:55:20+00:00 phase=1 -->
### reverse-check-window-2 · decision · Supersedes reverse-check-window: a phase review owns every phase id (p1-r1); the later-phase filing case still holds because the id is in the reviewer block (phase 1)

Review p1-r1 showed own-phase narrowing left a minting route.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: R1a's phase reverse check owned only the reviewed phase's ids (phase 1)

Fixed in 86331a99f: _owns removed, a phase review owns the whole FINDING_ID_RE; pinned by TestReverseReviewerReturn::test_a_phase_review_owns_every_phases_ids_not_only_its_own (later-phase filing still pinned by test_a_reviewer_files_a_later_phases_finding_under_its_own_phase).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: R1a judged only ids journaled inside a review window (phase 1)

Fixed in e1682a4b7: the record engine (_check_reviewer_ids) and fr journal add refuse a reviewer-grammar finding id unless the writing step is the review that owns that grammar (review_target, owned_id_grammars; no step ids hard-coded); pinned by tests/unit/test_record_reviewer_ids.py and test_record_verbs.py::test_journal_add_with_no_run_journals_a_reviewer_grammar_id.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: legacy s-r<k> spec-reviewer ids counted as run-authored (phase 1)

Fixed in e1682a4b7: frozen LEGACY_SPEC_FINDING_ID_RE, owned by the spec target at reverse check and write time, read through reviewer_id_grammars(); pinned by test_the_spec_reviewers_legacy_spelling_tagged_out_is_not_a_leftover and the s-r1-13 write-time cases. Blast radius measured: 0 leftovers in all 16 live plan and 22 live spec journals.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: printed reopen line reused a derived id (phase 1)

Fixed in c6cc2682e: --id <fid>-reopen-<n>; pinned by TestJournalCheckLeftovers::test_the_printed_reopen_and_fix_lines_work_twice through the real CLI.

<!-- fr:journal kind=decision scope=plan id=generated-phase-sizing-waiver created=2026-12-02T01:52:23+00:00 phase=2 -->
### generated-phase-sizing-waiver · decision · Deviation: plan_review/sizing.py (outside phase 2's files) exempts a generated leftovers phase from the split-reason and tier-reason gates (phase 2)

R8 says the generated phase passes `fr plan self-review`'s phase checks. As agentic phase
#N it needed a recorded split reason (`phase-split-<plan>-pN`) and, inheriting the plan's
highest tier, a tier reason. Writing a split decision with a reason token would misstate why
the phase exists, so sizing skips a phase that `fr.journal.leftovers.generated_phases` names
(packages/fr/src/fr/plan_review/sizing.py, packages/fr/src/fr/journal/leftovers.py).

<!-- fr:journal kind=decision scope=plan id=sec-ask-window created=2026-12-02T01:52:23+00:00 phase=2 -->
### sec-ask-window · decision · Security review: the Grow / Hand off reader counts only decisions made after the request, newest wins; unpaired answers on a readable transcript refuse (phase 2)

`fr.run.leftovers._recorded_choice` keeps a decision only when its `created` is at or
after the request's `at` (as `git_policy.ask._approved` does); a later change of mind is
recorded under `<request-id>-<k>` (journal ids are create-only) and the newest wins. An
unreadable transcript stays advisory (R12) with the advisory line printed; a readable one
whose answers do not pair with their questions refuses. Tests:
test_a_decision_older_than_the_request_is_ignored, test_of_two_decisions_the_newer_wins,
test_answers_that_do_not_pair_on_a_readable_transcript_are_refused.

<!-- fr:journal kind=decision scope=plan id=sec-marker-reserved created=2026-12-02T01:52:23+00:00 phase=2 -->
### sec-marker-reserved · decision · Security review: the leftovers markers are reserved ids and bound to the generated phase file's digest (phase 2)

(a) `fr.journal.leftovers.reserved_marker_id` (`leftovers-phase`, `leftovers-lens`, and
`<id>-<k>`): the record engine (`fr.record.apply`, which `fr journal add` goes through)
refuses them; only `fr.run.leftovers.generate` writes a marker, directly through
`append_journal_entry`, with no flag to bypass the engine. (b) the marker body records
`phase file digest: sha256:<hex>` over the phase header (minus `tracking_issue`) and tasks;
`generated_phases` waives a phase only while its file still matches, so ticking keeps the
waiver and an edit loses it. Tests: test_the_marker_ids_are_reserved_to_fr,
test_ticking_the_generated_phase_keeps_its_waiver,
test_an_edited_generated_phase_is_judged_like_any_other,
test_a_marker_without_the_phase_digest_waives_nothing.

<!-- fr:journal kind=decision scope=plan id=ask-request-per-marker created=2026-12-02T01:52:23+00:00 phase=2 -->
### ask-request-per-marker · decision · The leftovers request is stored per branch and marker kind, and re-asked with the same id until decided (phase 2)

The request lives in the git dir under `leftovers-<branch>--<marker>` (never committed), so
re-running the refused command names the same request id rather than minting a new one per
HEAD; once the marker exists (Grow) or the leftovers are deferred (Hand off), decide()
returns Complete before reading it. The spec journal holds the decision; a run with no
spec journal is refused.

<!-- fr:journal kind=discovery scope=plan id=whole-group-resolve-stays-open created=2026-12-02T01:52:23+00:00 phase=2 -->
### whole-group-resolve-stays-open · discovery · A whole-group `resolve --step implement` that generates the phase saves the group still running; the next advance dispatches phase N (phase 2)

The record path (`_resolve_member`) dispatches the new phase in the same call through
`_advance_after_record`; the flag forms do not advance, so the flat whole-group resolve and a
flag-form member resolve leave the cursor on the open group for `fr run advance`.

<!-- fr:journal kind=discovery scope=plan id=p2-fixture-renames created=2026-12-02T01:52:23+00:00 phase=2 -->
### p2-fixture-renames · discovery · A run-authored out-of-scope finding now grows the group, so one fixture and two tripwires moved (phase 2)

tests/unit/test_run_evidence_findings.py's out-of-scope review case used `f-a`
(run-authored): a leftover, so the group completion now asks; it is the reviewer's `p1-r1`
tagged `out`, as phase 1 renamed its fixtures. The hand-off's forge writes are listed in
test_tripwire_forge_writes.py's GATED (require_forge(issues, labels) inside hand_off), and
test_run_leftovers_phase.py carries the `own_artifacts` mark. Fast tier after the last code
commit: 12877 passed, 118 skipped (37 min at -n 6).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-02T01:52:23+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

size_figures is the extraction itself: _size now renders from it, and the merge-base lookup _run and size_figures share is one helper (_merge_base_or_why); nothing left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-02T01:52:23+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

approves() became chose(..., 'Approve'), the one comparison; two short functions, nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-02T01:52:23+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

the three call sites share one helper (_leftovers_generated); to stay inside run_cmd's line budget the stalled-attempt formatters moved to fr.run.liveness (stalled_payload, stalled_line)

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-12-02T01:52:23+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

the witness and adopt both read leftovers.carried_states; the open-finding refusal now carries each finding's own scope and slug instead of a second loop

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-02T02:42:18+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · a change of mind never passed on a readable transcript; the request never rotated (phase 2)

Raised by the independent phase-2 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-02T02:42:18+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · hand_off ignored the archive lookup's fail-closed reason (phase 2)

Raised by the independent phase-2 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-02T02:42:18+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · a whole-group resolve that generates left earlier units first (phase 2)

Raised by the independent phase-2 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-02T02:42:18+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · budget ratio and comparison duplicated from proportionality (phase 2)

Raised by the independent phase-2 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-02T02:42:18+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 4 findings, all in scope, all fixed (phase 2)

Dispatched reviewer read run/leftovers.py, journal/leftovers.py, git_policy/ask.py, proportionality.py, run_cmd.py call sites, run/writes.py, evidence/journals.py, adopt.py, record/apply.py, plan_review/sizing.py, archive_followups.py and the tests. Confirmed byte restore on Ask, same-chain dispatch, marker bound, tracking-off path, budget, R8 fields, carried gate, layering, both security fixes, and justified the sizing.py waiver. Raised p2-r1..p2-r4, fixed in d436753ed; fast tier 12888 passed. Accepted trade-off: a refusal by a later gate in the same resolve after the request was consumed re-asks the operator under a new id (fails toward asking).

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-02T02:42:18+00:00 phase=2 lens=security step=review-phase -->
### lens-security-1 · lens · the operator-choice verification (transcript pairing, request lifecycle) and the hand-off forge write are trust boundaries this feature adds (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-02T02:42:18+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: a change of mind never passed on a readable transcript; the request never rotated (phase 2)

Fixed in d436753ed: _recorded_choice judges only the newest round naming the id against the newest decision's title, and acting consumes the request; pinned by test_a_change_of_mind_on_a_readable_transcript_acts_on_the_newest_answer, test_a_free_text_answer_to_an_earlier_round_does_not_block_the_latest, test_acting_on_the_choice_consumes_the_request.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-02T02:42:18+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: hand_off ignored the archive lookup's fail-closed reason (phase 2)

Fixed in d436753ed: hand_off refuses when lookup.reason is set, filing and writing nothing; pinned by test_hand_off_files_nothing_when_the_issue_listing_fails.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-02T02:42:18+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: a whole-group resolve that generates left earlier units first (phase 2)

Fixed in d436753ed: units_done_before marks earlier expected units done (attempts kept); pinned by test_a_whole_group_resolve_generates_instead_of_completing asserting the next advance briefs phase/2/implement-phase.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-02T02:42:18+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: budget ratio and comparison duplicated from proportionality (phase 2)

Fixed in d436753ed: proportionality.over_budget is the one comparison and journal.leftovers.names_id the one <base>-<k> test; pinned by test_over_budget_is_the_size_flags_comparison and test_the_leftovers_module_holds_no_ratio_of_its_own.

<!-- fr:journal kind=decision scope=plan id=lens-return-shared-call created=2026-12-02T04:20:08+00:00 phase=3 -->
### lens-return-shared-call · decision · The lens return reuses the group's leftovers call; run_cmd.py stays at its budget (phase 3)

`fr.run.leftovers.kind_of(step)` names the kind structurally (`for_each: phase` →
phase, evidence `lenses` → lens), `before_step_completes` is the one decide/generate
call for both, and `after_generated` picks `return_to_phases` (lens) or
`units_done_before` (whole-group resolve). run_cmd.py's `_leftovers_generated` now
serves all four call sites and stays at 4111 lines. The flag form saves the returned
cursor and the next advance briefs the new phase; the record path chains that
advance in the same call. The lens marker names the lens review entry
("After the lens review <id>.").

<!-- fr:journal kind=decision scope=plan id=return-clears-cli-output created=2026-12-02T04:20:08+00:00 phase=3 -->
### return-clears-cli-output · decision · return_to_phases also clears exit, stdout and emitted on each rewound step (phase 3)

Beyond R10's "drop evidence, keep closed attempts", a rewound `cli` step
(journal-check) loses its `exit`/`stdout`, and every rewound step its `emitted`, so
a `pending` step never carries the outcome of the pass it is about to repeat. `gate`
and `answered_by` are kept (sticky by design). Each rewound record's `at` is the
return's time.

<!-- fr:journal kind=discovery scope=plan id=lens-rule-fixtures created=2026-12-02T04:20:08+00:00 phase=3 -->
### lens-rule-fixtures · discovery · Four captured refusal fixtures embed the lens return rule verbatim (phase 3)

tests/fixtures/run_verdict/evidence/{lenses_witness-*,verify_lens_reviewers-problems}.txt
capture fr's own refusal output, which prints `lens_review_rule`; R10a's wording
change was applied to them as a text substitution (no other byte moved).

<!-- fr:journal kind=discovery scope=plan id=docs-pages-p3 created=2026-12-02T04:20:08+00:00 phase=3 -->
### docs-pages-p3 · discovery · fr docs check also named review-lenses.md, index.md and why-fr.md (phase 3)

Beyond fr-debugging.md, cli.md and workflow-shapes.md: review-lenses.md (lenses/review.py)
gained R10/R10a text; index.md and why-fr.md (SKILL.md, fr-goal.yaml) are still true and
were stamped; 01-fr-goal.md (R15) was edited though not flagged. The writing-standard
check passes (one 29-word sentence split: the checker does not split at a lowercase `fr`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-02T04:20:08+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

one f-string in lens_review_rule changed; the evidence check already took any k, so nothing to extract

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-02T04:20:08+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

a new scenario script and its one-line test registration; it reuses _lens_fixture.sh's lens_base, nothing duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-12-02T04:20:08+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

prose and comment edits only; no code to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-02T05:14:50+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · the lens return checked the shape after generate() wrote, stranding a plain-flag resolve (phase 3)

Raised by the independent phase-3 reviewer; verified against the code and prose by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-02T05:14:50+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · 'leftover' kept its old meaning in fr-goal §8 and 01-fr-goal.md (phase 3)

Raised by the independent phase-3 reviewer; verified against the code and prose by the orchestrator.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-12-02T05:14:50+00:00 phase=3 -->
### review-p3 · review · phase 3 review: 2 findings, both in scope, both fixed (phase 3)

Dispatched reviewer read run/steps.py, run/leftovers.py, the lens resolve in run_cmd.py, run/writes.py, lenses/review.py, the new tests and scenario, both skills, the manifests, the four pages and the acceptance fragment. Confirmed ordering (evidence + close before the decision), structural return, cleared cli output, status/idle, the second-pass refusal, R10a, the scenario and rows, layering and the run_cmd budget. Raised p3-r1, p3-r2; fixed in 55f0b8f7b and 83b3a2e77; fast tier 13141 passed.

<!-- fr:journal kind=decision scope=plan id=lens-no-return-target created=2026-12-02T05:14:50+00:00 phase=3 -->
### lens-no-return-target · decision · A lens step with no for_each: phase step before it generates no lens leftovers phase; deliver refuses the leftovers (R4) (phase 3)

Chosen in the p3-r1 fix over refusing at lens-review: the run still reaches deliver, where the gate names each leftover and its two ways out.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-02T05:14:50+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: the lens return checked the shape after generate() wrote, stranding a plain-flag resolve (phase 3)

Fixed in 55f0b8f7b: pure return_target() checked before decide/generate; with no phase step before the lens step fr generates nothing and deliver refuses the leftovers (R4); pinned by test_a_lens_leftover_with_no_phase_step_generates_nothing_plain_flag and ..._record, plus test_return_target_is_the_phase_step_through_the_lens_step.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-02T05:14:50+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: 'leftover' kept its old meaning in fr-goal §8 and 01-fr-goal.md (phase 3)

Fixed in 83b3a2e77: those sentences now say out-of-scope finding / unaccounted items; leftover keeps the R1 meaning; workflow-shapes.md describes the no-return-target case; mirrors re-synced; fr docs check 34 pages current, writing-standard check OK.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · workflow-shapes.md:91-93 read as if the run notes use the reviewer ids

Raised by the docs-accuracy lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · generate() wrote non-atomically; a half-write was committed and the rerun completed silently

Raised by the errors lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · carried_states skipped what it could not read (gate failed open)

Raised by the errors lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · hand_off swallowed an ensure_labels failure

Raised by the errors lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · journal add hid why it refused (unresolvable shape, unreadable cursor)

Raised by the errors lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · an unreadable transcript let a self-recorded Hand off stand

Raised by the errors lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-02T06:35:20+00:00 state=open review_scope=out -->
### l-errors-r6 · finding [open] (reviewer: out of scope) · a stored ask was reused after the carried set changed

Raised by the errors lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · Hand off accepted as advisory on an unreadable transcript

Raised by the security lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · the generated-phase waiver digest was unkeyed

Raised by the security lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · unsanitised journal text in the hand-off issue body

Raised by the security lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · before_group_completes was a pass-through layer

Raised by the simplicity lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · _reopen/_close duplicated; journals re-parsed per finding

Raised by the simplicity lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · two shapes for a carried finding; hand-parsed qids

Raised by the simplicity lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · R1a enforced twice with a heavy write-time layer

Raised by the simplicity lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · duplicate _reopen name, MARKERS alias with type: ignore

Raised by the simplicity lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · no test that a non-operator or free-text decision leaves the Ask

Raised by the tests lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · reverse-check waiting branches untested

Raised by the tests lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · hand_off/decide refusals untested

Raised by the tests lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · unreadable plan/size never driven through decide

Raised by the tests lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · 2x boundary not pinned through decide; RATIO grep test

Raised by the tests lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-02T06:35:20+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · unparseable-journal refusals untested

Raised by the tests lens reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2026-12-02T06:35:20+00:00 state=open review_scope=out -->
### l-security-r4 · finding [open] (reviewer: out of scope) · journal resolve --state out-of-scope --answered-by operator is self-attested where the transcript cannot be read

Raised by the security lens. The answered_by trust model on harnesses fr cannot read predates this feature (R2 pins it as it is).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2026-12-02T06:35:20+00:00 state=open review_scope=out -->
### l-simplicity-r6 · finding [open] (reviewer: out of scope) · stalled_payload/stalled_line relocated into liveness.py for the run_cmd budget

Raised by the simplicity lens as harmless.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-02T06:35:20+00:00 -->
### lens-review-1 · review · lens review: 5 lenses, 24 findings (21 in scope fixed, 1 out-of-scope fixed, 1 out-of-scope filed, 1 refuted)

One reviewer per lens (docs-accuracy, errors, security, simplicity, tests), each given only its own lens, the diff from b82ac97cc and the shape file. No lens found the shape contradicting the diff. l-security-r1 = l-errors-r5 led to amending spec R12 (Hand off fails closed on an unreadable transcript). Fixes in c5414a296, def4198ab, 4f935a0e7, b55a6404f, 3fee39ecf; fast tier 13178 passed, scenario green, fr docs check 34 pages current.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: workflow-shapes.md:91-93 read as if the run notes use the reviewer ids

3fee39ecf: rewritten to name the reviewer ids and say a run note uses another id.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: generate() wrote non-atomically; a half-write was committed and the rerun completed silently

c5414a296: every check and parse before the first write (RunRefusal naming the finding, nothing written); marker-exists with an unreopened carried leftover refuses naming it; pinned by test_a_half_written_generate_is_refused_naming_the_finding_never_reopened and test_generate_refuses_a_carried_finding_its_journal_lacks_and_writes_nothing.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: carried_states skipped what it could not read (gate failed open)

c5414a296: refuses naming the qid for malformed/unknown-scope/missing/unparseable; pinned by test_carried_states_refuses_what_it_cannot_read and test_an_unparseable_carried_journal_refuses_the_review_and_adopt.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: hand_off swallowed an ensure_labels failure

c5414a296: reported in the outcome naming the label; pinned by test_a_label_that_cannot_be_ensured_is_reported.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: journal add hid why it refused (unresolvable shape, unreadable cursor)

4f935a0e7: fr/run/running.py is the one walk; the refusal names the run and cause; pinned by test_a_run_whose_shape_cannot_be_resolved_refuses_naming_it and test_an_unreadable_cursor_refuses_naming_it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: an unreadable transcript let a self-recorded Hand off stand

c5414a296 (with spec R12 amended): Hand off refuses on an unreadable transcript, Grow stays advisory; pinned by test_a_hand_off_with_an_unreadable_transcript_is_refused_and_writes_nothing.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: a stored ask was reused after the carried set changed

c5414a296: the request id carries a digest of the carried qids; a changed set asks again; pinned by test_a_changed_carried_set_asks_again_and_the_old_answer_covers_nothing. Fixed although tagged out: the request is this feature's own code.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: Hand off accepted as advisory on an unreadable transcript

Same fix as l-errors-r5 (c5414a296, spec R12 amended); pinned by test_a_hand_off_with_an_unreadable_transcript_is_refused_and_writes_nothing and test_grow_with_an_unreadable_transcript_generates_with_the_advisory.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: the generated-phase waiver digest was unkeyed

c5414a296: the waiver also requires the phase tasks to equal leftover_task for the marker's qids; pinned by test_a_hand_written_marker_over_an_authored_phase_is_judged_like_any_other.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: unsanitised journal text in the hand-off issue body

c5414a296: inert_comments escapes <!-- and --> in carried text and the archive body; pinned by test_an_injected_marker_in_a_carried_finding_does_not_resolve_to_the_issue.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: before_group_completes was a pass-through layer

c5414a296: inlined; kind carried in the outcome; _units_done_before private.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: _reopen/_close duplicated; journals re-parsed per finding

c5414a296: one _resolutions builder; journals loaded once per decision.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: two shapes for a carried finding; hand-parsed qids

c5414a296: parse_qualified_id; carried_states returns Carried; witness takes a precomputed list.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: R1a enforced twice with a heavy write-time layer

4f935a0e7: one owner of running review targets (fr/run/running.py). The write-time layer stays: it closes review p1-r2's minting route, which the read-time check cannot see; an unresolvable shape now refuses naming its cause.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: duplicate _reopen name, MARKERS alias with type: ignore

c5414a296: _reopen_command; Kind beside LEFTOVERS_MARKERS; alias deleted. Complete kept separate from GroupOutcome (a decide result vs a step-hook result).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: no test that a non-operator or free-text decision leaves the Ask

def4198ab: test_a_decision_not_the_operators_exact_choice_leaves_the_ask.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: reverse-check waiting branches untested

b55a6404f: test_a_malformed_or_missing_block_makes_the_reverse_direction_wait, test_an_unnamed_childs_unreadable_return_is_noted_unobserved.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: hand_off/decide refusals untested

def4198ab: six refusal tests incl. test_a_rerun_hand_off_reuses_the_marker_issue.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: unreadable plan/size never driven through decide

def4198ab: test_an_unreadable_plan_and_an_unreadable_size_each_ask_saying_why.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: 2x boundary not pinned through decide; RATIO grep test

def4198ab: test_the_budget_boundary_through_decide (20/10 Generate, 21/10 Ask); grep test deleted.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-02T06:35:20+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: unparseable-journal refusals untested

b55a6404f: deliver gate and journal check parse-error tests, plus a plain --state done deliver refusal in a shape with no lens step.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2026-12-02T06:35:20+00:00 state=open resolves=l-security-r4 out_of_scope=true -->
### l-security-r4-resolved · finding [out-of-scope] · resolves l-security-r4: journal resolve --state out-of-scope --answered-by operator is self-attested where the transcript cannot be read

Not caused by this change: the advisory operator claim on an unreadable transcript is the existing record-engine posture (R2 pins it unchanged). Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2026-12-02T06:35:20+00:00 state=refuted resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [refuted] · resolves l-simplicity-r6: stalled_payload/stalled_line relocated into liveness.py for the run_cmd budget

Not a defect: a deliberate relocation required by the run_cmd.py module budget tripwire; nothing to fix or file.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved-2 created=2026-12-02T06:37:42+00:00 state=open resolves=l-security-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1908 -->
### l-security-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1908] · resolves l-security-r4: journal resolve --state out-of-scope --answered-by operator is self-attested where the transcript cannot be read

Filed at deliver as https://github.com/derio-net/super-fr/issues/1908.
