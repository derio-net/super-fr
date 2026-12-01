<!-- fr:journal-schema=4 -->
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
