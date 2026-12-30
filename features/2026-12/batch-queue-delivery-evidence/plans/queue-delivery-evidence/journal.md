<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-queue-delivery-evidence--queue-delivery-evidence

<!-- fr:journal kind=decision scope=plan id=d-queue-evidence-default created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-queue-evidence-default · decision · CursorPosition.queue_evidence defaults False in code; a facts file below schema 28 reads it True (phase 1)

The spec says an older facts file reads `queue_evidence` as True, "as pre_ops does". A field
default of True would also make every CursorPosition built in code (dozens of test fixtures
and any future constructor) rely on the queue. Instead the field defaults False, `cursor_position`
always sets it, and `Facts._queue_evidence_before_28` (a before-validator) sets True on every
cursor of a file whose schema is below `QUEUE_EVIDENCE_SCHEMA` (28). File-level behaviour is
the spec's; FACTS_SCHEMA moves 27 -> 28.

<!-- fr:journal kind=decision scope=plan id=d-forge-type-before-rules created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-forge-type-before-rules · decision · queue_rule asks `fr services` for the forge type before any rules read (phase 1)

So a GitLab or Gitea run with a local log makes no forge call at all (not even one that raises
UnsupportedForgeOperation): the forge type is a reason ("the forge is gitlab, whose rules fr
does not read"), read after the `queue:` block and before `git ls-remote --symref origin HEAD`.

<!-- fr:journal kind=decision scope=plan id=d-ruleset-404-is-a-reason created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-ruleset-404-is-a-reason · decision · a 404 on `GET rulesets/{id}` is a reason, not a failed read (phase 1)

A ruleset the token cannot read stays unreadable on every retry, so treating it as a failed
read would hold a worker pending forever; `unenforced` names it ("cannot be read with this
token (HTTP 404)"). Every other forge error propagates.

<!-- fr:journal kind=decision scope=plan id=d-every-supplying-ruleset created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-every-supplying-ruleset · decision · every ruleset that supplies a counted rule must be active with an empty bypass list (phase 1)

R1 is read literally: each ruleset supplying the force-push block or a strict rule naming a
gate is read, even when another ruleset supplies the same rule. A non-strict rule naming a
gate supplies nothing counted, so its ruleset is not read.

<!-- fr:journal kind=decision scope=plan id=d-recheck-param created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-recheck-param · decision · verify_ci gains `recheck=` for a reuse, beside `recovery=` (phase 1)

A `tests: reuse` of a CI witness passes the recorded witness as `recheck`: it chooses the rule
and offers its merge commit to `_tested_merge`, without recovery's semantics (a receipt commit
one ahead of the remote, the lost-acknowledgement branch).

<!-- fr:journal kind=decision scope=plan id=d-log-base created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-log-base · decision · one `ci_evidence.log_base` binds a local log under either rule (phase 1)

Fresh logs (tests_witness), log reuse and log recovery all go through `log_base`: a fresh log on
a batch branch asks R1 (branch, block, forge type, forge); under the queue rule it records
`merge-base(HEAD, tip fetched now)`. A recorded witness keeps its recorded rule.

<!-- fr:journal kind=discovery scope=plan id=x-required-names-keeps-cause created=2026-12-30T02:36:45+00:00 phase=1 -->
### x-required-names-keeps-cause · discovery · required_names already keeps the cause of a failed read (phase 1)

`queue_exec.required_names` raises `TriageError(...) from exc`, so `__cause__` already carries
the ProtectionReadError / UncheckedTipError; `read_enforcement` reads it there and queue_exec
needed no change for it.

<!-- fr:journal kind=finding scope=plan id=f-repo-enforced-today created=2026-12-30T02:36:45+00:00 phase=1 state=open review_scope=out -->
### f-repo-enforced-today · finding [open] (reviewer: out of scope) · this repo already satisfies R1's forge facts (phase 1)

Captured 2026-12-30: main's rulesets 17365086 (force-push block) and 27838472 (strict ci-ok)
are active with empty bypass lists, so batch PRs here take the queue rule as soon as this ships.

<!-- fr:journal kind=decision scope=plan id=d-held-why-in-readiness created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-held-why-in-readiness · decision · the pass's held reason moved to readiness.held_why instead of raising batch_drive's budget (phase 1)

The draft raised the batch_drive.py line budget to 1440 for the queue-unproven branch of `_member_reports`. Instead every held reason of an approved batch (not delivered, gated, queue-unproven) is one function, `readiness.held_why`, and batch_drive.py is 1428 lines under its unchanged 1430 budget. A queue-unproven held action carries the verdict and the next move, which `merge_refusal` (`fr triage batch merge`) repeats.

<!-- fr:journal kind=decision scope=plan id=d-config-before-clone created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-config-before-clone · decision · R1's configuration facts are judged before any clone, fetch or forge read (phase 1)

The draft read the default branch (and, on the board, opened the clone) before judging the `queue:` block, so a repo with no queue cost a clone read and a board test caught it. `queue_enforcement.block_refusal` (split out of `configuration_refusal`) and `config_lapse` answer `lapsed` from the collected config first, in `read_enforcement`, the board's `_enforcement` and the driver's `_enforcement_reads`.

<!-- fr:journal kind=decision scope=plan id=d-fixtures-state-no-queue created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-fixtures-state-no-queue · decision · delivered cursors in older-schema test fixtures state queue_evidence false (phase 1)

The 34 triage failures of the draft were facts built at schemas below 28 (DELIVERED in triage_board_fixtures, test_triage_board_lanes, the schema-18 cursor-read test and the triage-board-truth scenario facts) whose cursors now read True, plus the facts-schema pin and the generated claim/settle/config-skew/cancelled fixtures (regenerated). None relied on the queue, so each cursor says `queue_evidence: false` and the assertions are unchanged; the gated-window KeyErrors were the same cause (a held batch is not on the gated waiting list).

<!-- fr:journal kind=decision scope=plan id=d-scenario-verify-ci created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-scenario-verify-ci · decision · the scenario walks the installed build's verify_ci, not a whole schema-2 run (phase 1)

tests/scenarios/queue-delivery-evidence.sh drives the installed candidate's own interpreter into `fr.run.ci_evidence.verify_ci` (what deliver, a reuse and a publication recovery ask) with the real REST client behind a fake `gh` and real git, instead of a ticketed schema-2 run through `fr run resolve`: the three rows are about the proof, and an interrupted publication cannot be staged through the CLI without a crash hook. The fake serves captures derived per request (its README names each field).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-30T02:36:45+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

one added notice line and its title constant in an existing function; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-30T02:36:45+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

one shared sentence beside MANAGED_SENTENCE, words in a skill and four pages, and a scenario; no code to clean
