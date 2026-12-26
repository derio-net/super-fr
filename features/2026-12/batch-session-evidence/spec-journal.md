<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-session-evidence

<!-- fr:journal kind=finding scope=spec id=se-unread-operator-claim created=2026-12-26T09:12:28+00:00 state=open review_scope=in -->
### se-unread-operator-claim · finding [open] (reviewer: in scope) · An operator claim that closes a finding is taken on the agent's word where fr cannot read the session

super-fr#1908, confirmed on main at bcf91c3ff8. fr.journal.operator.verify_operator_answer returns an advisory line, and fr.record.apply records the claim, when the session cannot be read: always on Hermes, with no harness detected, and on Claude Code, OpenCode or omp with no readable session. Two other operator checks already refuse there: git.push/git.pr ask (git_policy/ask.py) and the over-budget Hand off (run/leftovers.py). No operator decision is on the issue, and tests/scenarios/wayfinding.sh pins the advisory for a plain decision on Hermes, so which claims to refuse is a product decision.

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-26T09:29:05+00:00 input=true -->
### operator-brief · discovery · The operator brief

Batch `session-evidence` of derio-net/super-fr: 5 issues, delivered as ONE pull request.

Batch title: fr accepts only evidence it can trust from a session

super-fr#2040: transcript evidence readers trust model-controlled env and model-writable stores (as on OpenCode), so observed evidence defends against a sloppy agent, not a hostile one
Model-writable transcripts and the environment selecting them do not independently attest an action. Define which observations can authorize a gate before delegating decisions to #1730.
Note: Pair the threat model with #1798 and #1768; a better transcript parser alone cannot separate principals.

super-fr#1768: The transcript approval stealth relies on can be supplied by any process that sets FR_TRANSCRIPT_ROOT and the session id
Stealth's only gate is a transcript approval, and any process that sets `FR_TRANSCRIPT_ROOT` and the session id can supply it (`run/telemetry.py`). Same family as #1798: approval reachable by the agent.

super-fr#1908: journal resolve --state out-of-scope --answered-by operator is self-attested where the transcript cannot be read
`fr/journal/operator.py` `verify_operator_answer` (:56-110): when the transcript is not observable it returns an advisory and the `answered_by: operator` claim is recorded as stated (Claude Code with no readable transcript, Hermes always, OpenCode without the plugin export); `record/apply.py` `_verify` (:425-460) only prints it. Pre-existing posture; PR #1907 (leftovers gate, open) leans on this same claim to let an in-scope finding end out-of-scope, which raises its weight.
Note: Distinct from super-fr#1768 (transcript itself spoofable via FR_TRANSCRIPT_ROOT) and super-fr#1901 (tty spoofable); same operator-presence trust family. Raised from open PR #1907's run.

super-fr#1574: a tests log is never checked for a passing, complete run
#1559 review p3-r3: `run_cmd._read_suite_log` accepts any non-empty log, so a collect-only, failing, crashed or killed run passes as `tests` evidence.
Note: Feature group Local suite cost: after #1559 merges (same code).

super-fr#2259: On omp fr sees only a reviewer dispatched alone: a task call with several tasks prints another line than _SPAWNED in run/omp_store.py reads, so their review is refused as never dispatched
On omp, reviewers started together in one call are not recognised, so a real review is refused as never dispatched.
Note: Wave 38, session-evidence.

Why these belong together
PR 1 of the plan. Refuse a moved transcript store (FR_TRANSCRIPT_ROOT, FR_OPENCODE_DB, FR_OMP_SESSIONS_DIR) when an operator answer is checked; tests pass the store as an argument. State in the docs that observed evidence catches a careless agent, not a hostile one. #1574: a tests log must show a finished, passing run. #2259: recognise several reviewers sent in one omp call, each by its own id. The design is decided: read the operator decisions of 2026-12-22 in the last comments of each issue and in ~/.cache/fr/bug-plan-2026-12-22/approval-decisions.md, and do not reopen them. Its line numbers are from v11.1.0, so confirm each defect on main first; one that is gone gets evidence, not code. Fix small findings in this PR instead of filing them. Ask the operator only for a real product decision, in one round, after the finding is on record. pytest -n 4 at most, one run at a time; CI is the suite evidence. New sessions on Opus only. Change no login, token, role or ruleset. Leave the PR draft; never approve or merge.

<!-- fr:journal kind=decision scope=spec id=se-unread-choice created=2026-12-26T09:29:05+00:00 decided_by=operator -->
### se-unread-choice · decision · Refuse operator claims that close or loosen something where fr cannot read the session

The operator chose the recommended option on se-unread-operator-claim: refuse a resolution of a finding, a narrowing decision and a lowered exit; keep recording a plain decision, marked unverified. The cost named in the question: on Hermes a finding cannot be closed in his name.

<!-- fr:journal kind=decision scope=spec id=se-omp-batch-gone created=2026-12-26T09:29:05+00:00 decided_by=operator -->
### se-omp-batch-gone · decision · super-fr#2259 is already fixed on main: evidence, not code

omp_store._children reads the ids from the task result's own progress list since gh#2207. The test test_children_started_together_by_one_task_call_are_all_observed pins it. This run adds a live dispatch of two reviewers in one call.

<!-- fr:journal kind=decision scope=spec id=se-suite-half-gone created=2026-12-26T09:29:05+00:00 decided_by=operator -->
### se-suite-half-gone · decision · super-fr#1574: failing, killed and cut-off runs are refused on main (gh#1942); the rest is not

Run against main: suite_end.unfinished accepts a collect-only log, a log in which nothing passed, a failed unittest or go log and any plain text. R5 closes those. A log with no test summary needs the suite's own exit=0 as its last line, so another runner's bare log is refused, with the documented command form in the message.

<!-- fr:journal kind=decision scope=spec id=se-verification-default created=2026-12-26T09:29:05+00:00 decided_by=operator -->
### se-verification-default · decision · Verification is the shape's default, candidate

Not asked: the brief limits questions to a product decision, and every changed behaviour can be walked on an installed build.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-26T09:29:05+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change decides which evidence can stand for the operator

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-26T09:29:05+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · The whole suite moves off the variables the fix refuses, so a test can go green for the wrong reason

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · --no-questions still reads the session in gate_provenance, so R1 would refuse it

check: codebase
target: spec
evidence: spec R1 ("Clearing a gate with `--no-questions` … works as before"), Design "The operator's answer"; packages/fr/src/fr/run/provenance.py:639 (`rounds = observed_gate_rounds(record)` runs unconditionally) vs :674 (`if no_questions:` branch comes after it)
scope: R1 promises a bypass that the code it changes would break
gate_provenance calls observed_gate_rounds before it tests no_questions. Once answered_rounds_since raises MovedStoreError, a `--no-questions --reason` resolve with a variable set is refused. That contradicts R1's last sentence. derive_gate_answer returns early (provenance.py:551-552), but gate_provenance does not. The Design should say gate_provenance skips the read under no_questions, and the Test Plan or scenario should pin that.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · derive_gate_answer raising RunRefusal inside record.apply is not a refusal apply_record's callers catch

check: codebase
target: spec
evidence: Design names `derive_gate_answer (a RunRefusal)`; packages/fr/src/fr/record/apply.py:293-299 (`_run_context` calls it); run_cmd.py:3369-3372 catches only RecordRefusedError around apply_record; provenance.py:546-549 docstring says derive_gate_answer works "without its refusals or writes"
scope: the design picks a translation that the record path does not handle (unsure whether an outer `_refusals()` wraps it, so tagged in)
On the step-record path (`fr run resolve --record`), MovedStoreError reaches derive_gate_answer through record.apply._run_context. Every refusal there is a RecordRefusedError, and that is what the resolve-record handler prints as "refused: … nothing applied". The spec should either have derive_gate_answer let MovedStoreError through so _run_context turns it into RecordRefusedError, or name the handler that catches RunRefusal there. derive_gate_answer's "without its refusals" contract also changes and should be stated.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A third test fixture sets the variables; the spec names only conftest's two

check: codebase
target: spec
evidence: Design "The test suite … its two fixtures that set the variables"; tests/conftest.py:782,791; tests/unit/fixture_templates.py:186-197 (`build_paths` sets FR_TRANSCRIPT_ROOT and FR_OPENCODE_DB for every template build); tests/unit/test_fixture_templates.py (`test_every_autouse_path_variable_that_names_a_tests_dir_is_in_the_build_sandbox` ties the two lists together)
scope: as written, every templated run keeps the variables, so its operator answers are refused, or it goes green for the wrong reason (lens-tests-1)
build_paths writes the same two variables into every template sandbox. A started_run or at_deliver template copied into a test would therefore carry a moved store. The spec, and its Design shape, should name fixture_templates.build_paths and say it drops the variables along with the conftest fixtures. The other unit fixtures that export them (tests/unit/omp_fixture.py:40, tests/unit/opencode_fixture.py:76) should move to `store` or HOME too.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The "cannot read" hints tell the agent to set the very variable R1 refuses

check: consistency
target: spec
evidence: packages/fr/src/fr/run/observed.py:925,955 ("check FR_OPENCODE_DB / XDG_DATA_HOME"), :972 ("check FR_OMP_SESSIONS_DIR"); printed for "questions" by journal/operator.py (verify_operator_answer, the opencode/omp branch) and by provenance.py:247-255 (gate_degradation_notice)
scope: the change turns these hints into a route to a guaranteed refusal
When the session cannot be read, verify_operator_answer and the gate notice quote why_unobservable, which tells the reader to check or set FR_OPENCODE_DB or FR_OMP_SESSIONS_DIR. After R1, following that advice for an operator answer is refused with exit 2. The Design should change why_unobservable's wording for `questions`, or for every operator-answer caller, to point at the harness's own store (HOME, XDG_DATA_HOME) and never at the FR_ variables.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R1 removes the only route for a Claude Code store moved by CLAUDE_CONFIG_DIR

check: codebase
target: spec
evidence: Design "XDG_DATA_HOME and HOME are not covered: they move the harness's own store too"; packages/fr/src/fr/run/telemetry.py:416-420 (`transcript_root` reads only FR_TRANSCRIPT_ROOT, else Path.home()/.claude/projects); packages/fr-herdr/src/fr_herdr/restart.py:147-150 (the repo already knows CLAUDE_CONFIG_DIR moves the Claude Code store)
scope: unsure whether such operators exist; tagged in because R1 strands them with no way forward
On Claude Code, CLAUDE_CONFIG_DIR is the harness's own store variable, the counterpart of XDG_DATA_HOME on OpenCode. fr ignores it today, so FR_TRANSCRIPT_ROOT was the only way to follow a moved store. After R1, every operator answer for such an operator becomes "not observable": the gate is recorded as claimed and R3 refuses every closing claim. The spec should have transcript_root honour CLAUDE_CONFIG_DIR, as fr_herdr does, and say so in R4. Otherwise it should state that this case is accepted.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R5's "nothing passed is refused" holds only for pytest and unittest summaries; the rule accepts other runners' empty runs

check: consistency
target: spec
evidence: R5 ("A log … in which nothing passed, is refused even when it ends in exit=0"); acceptance row tests-log-shows-a-pass; packages/fr/src/fr/run/evidence/suite_end.py:36-46 (`_MARK` summary group: pytest stats, `collected`, `Ran N tests` only), :61-63 (ends_in_exit_0)
scope: the requirement and the acceptance row claim a behaviour the stated design does not give
A log with no summary that `_MARK` recognises passes on `exit=0` alone. Under SUITE_FORM, real empty or collect-only runs are all accepted:
- `go test ./...` where every package prints `?  pkg [no test files]`;
- `cargo test` with `test result: ok. 0 passed; …` (not at line start, so not a summary);
- `jest --passWithNoTests` ("No tests found, exiting with code 0");
- `pytest -p no:terminal`, which prints nothing;
- `pytest --co -qq`: at -qq pytest prints `path: N` lines and no stats line, so it is collect-only, yet accepted.
Either narrow R5 and the row to "a pytest or unittest summary that shows a collection or no pass is refused", or recognise these forms. The `--co -qq` case contradicts R5's collect-only sentence directly.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The unittest verdict rule is ambiguous and judges real runners wrongly

check: consistency
target: spec
evidence: Design "Test logs": "`Ran N tests` counts as passed when N is not 0 and its verdict line is `OK`; `FAILED (...)` is a failure"; suite_end.py:43 (`Ran \d+ tests? in …s` is a summary)
scope: R5's new positive half is underspecified, so it fails both ways
Real cases the Design does not settle:
- `OK (skipped=5)` after `Ran 5 tests`: nothing passed, yet it is accepted if "OK" means a prefix;
- `OK (skipped=1)` or `OK (expected failures=1)` on a passing run: refused if "OK" means the exact line;
- Django, which prints `Destroying test database…` after `OK`, so the verdict is not the last line;
- Twisted trial (`Ran 5 tests in 0.1s` then `PASSED (successes=5)`), which matches the summary but neither verdict, so an honest run is refused even with `exit=0`.
Define the verdict line as the first non-blank line after `Ran N`. Define it as `OK` or `OK (…)`, with passes = N minus skipped. Say what happens to any other verdict, and add these cases to the tests.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Judging only the last summary hides a failed run earlier in the same log

check: consistency
target: spec
evidence: R5 ("Its last test summary reports …"); suite_end.py:96-104 (only the last `summary` is kept and checked with `_FAILURES`); packages/fr/src/fr/harness/long_commands.py:19-21 (SUITE_FORM records the rc of the last command in `cmd` only)
scope: R5 writes the "last summary" rule into the requirement; unsure whether an honest log ever holds a failing summary before a passing one, so tagged in
A careless `cmd` such as `pytest tests/unit -q; pytest tests/integration -q`, run in SUITE_FORM, writes `1 failed, 40 passed` and then `12 passed … exit=0`. That log passes R5. Refusing any summary that counts a failure costs nothing, because the pytest report sections already keep quoted logs out (`reporting`). Otherwise the spec should say this case is accepted.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The R6 row names a scenario, but the spec's evidence for R6 is a live dispatch in this run

check: consistency
target: spec
evidence: acceptance.yaml row omp-reviewers-started-together (`scenario: tests/scenarios/session-evidence.sh`, no `verify: live`); Design "Reviewers started together" ("This run starts two reviewers in one call … which is the live evidence"); decision se-omp-batch-gone; ## Test Plan ("Nothing to walk … the candidate walk runs each one")
scope: row, Design and Test Plan describe three different kinds of evidence for one requirement
A scenario script cannot start two omp reviewers in one `task` call. The live evidence the Design names is neither a row level nor in the Test Plan. The Test Plan also says both "nothing to walk" and "the candidate walk runs each one". Mark the R6 row `verify: live`, or point it at tests/unit/test_run_observed_omp.py:664. Make the Test Plan say which rows the candidate walk runs and where R6's live dispatch is recorded.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The Design shape leaves out files the Design changes

check: consistency
target: spec
evidence: ## Design shape vs ## Design; packages/fr/src/fr/record/apply.py:485-519 (`_verify`, binding and note), packages/fr/src/fr/verification/set.py:150-156 (binding), packages/fr/src/fr/run/omp_store.py:168-176 (`find_session_file` calls sessions_dir(env) itself), tests/unit/fixture_templates.py:195-196, tests/scenarios/_ask_approve.sh:81-83, docs/omp.md, docs/reference/workflow-shapes.md, docs/explainers/fr-debugging.md
scope: the shape is a claim about the change, and it shows less than the Design says
Missing from the shape:
- record/apply.py and verification/set.py, which pass `binding` and add the unverified note;
- omp_store.find_session_file, which needs the `store` as well as sessions_dir;
- the three other docs pages and the fr-goal and fr-debugging skill text;
- fixture_templates.py and the scenario scripts that move off FR_TRANSCRIPT_ROOT (_ask_approve.sh and others).
The shape also marks `answered_rounds_since` as added, but it already exists (telemetry.py:702); only its signature changes. Add these entries.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-26T09:39:30+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Where the session cannot be read, R3 leaves fr's printed ways forward naming a command it always refuses

check: consistency
target: spec
evidence: R3 ("names the ways forward: … or run the command from a session fr can read"); decision se-unread-choice; packages/fr/src/fr/journal/leftovers.py:228-231 ("let it stand: ask the operator, then … --state out-of-scope --answered-by operator"); packages/fr/src/fr/run/evidence/journals.py:255-263 ("… --state fixed --answered-by operator"); packages/fr/src/fr/run/deliver.py:150-152
scope: the change makes these hints false wherever fr cannot read the session, and always on Hermes
On Hermes no session is readable, so "run it from a session fr can read" does not exist there. The leftovers and unauthorized-fix refusals still print an `--answered-by operator` command that R3 now refuses. A run can still move forward (reopen and fix, Grow, or move the finding off `fixed`), but the spec should require these hints and R3's refusal text to name only the routes that work where the session is unread. It should also cover the `deliver` exit-guard hint, whose `fr verification set … --answered-by operator` is refused under R3.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-26T09:39:30+00:00 -->
### spec-review · review · independent spec review: 11 findings

verified:
- packages/fr/src/fr/run/telemetry.py:702 — answered_rounds_since(env, since)
- packages/fr/src/fr/run/telemetry.py:644 — operator_answered_since wraps answered_rounds_since (:662)
- packages/fr/src/fr/run/telemetry.py:71,416-420 — FR_TRANSCRIPT_ROOT, transcript_root
- packages/fr/src/fr/run/telemetry.py:505 — claude_code_session
- packages/fr/src/fr/run/telemetry.py:1794,1809 — FR_OPENCODE_DB, OpenCodeReader.database
- packages/fr/src/fr/run/omp_store.py:54,95 — FR_OMP_SESSIONS_DIR, sessions_dir
- packages/fr/src/fr/run/omp_store.py:562 — _children reads progress ids (R6 already fixed)
- tests/unit/test_run_observed_omp.py:664 — test_children_started_together_by_one_task_call_are_all_observed
- packages/fr/src/fr/run/observed.py:847 — observed_session(env, session)
- packages/fr/src/fr/run/provenance.py:213,527,544,555 — gate_degradation_notice, observed_gate_rounds, derive_gate_answer, gate_provenance
- packages/fr/src/fr/journal/operator.py:20,24,56 — OperatorClaimRefusedError, verify_operator_claim, verify_operator_answer
- packages/fr/src/fr/git_policy/ask.py:59,286 — AskRefusedError, _verify_answer
- packages/fr/src/fr/run/leftovers.py:347,375 — _recorded_choice via ask.answered_rounds_since
- packages/fr/src/fr/verification/set.py:150-156 — a lowered exit calls verify_operator_answer
- packages/fr/src/fr/record/apply.py:357,382,485 — _UNVERIFIED_NOTE, _stamped_decider, _verify
- packages/fr/src/fr/run/verdict.py:40 — RunRefusal
- packages/fr/src/fr/run/evidence/suite_end.py:61,66,92 — ends_in_exit_0, unfinished, _run_without_an_end
- packages/fr/src/fr/run/evidence/suite.py:234,256 — the callers of unfinished and ends_in_exit_0; `finished=False` keeps "a return that is not done"
- packages/fr/src/fr/harness/long_commands.py:21 — SUITE_FORM
- tests/conftest.py:766,787 — the two autouse fixtures that set the variables; :601 gives every test its own HOME
- docs/explainers/01-fr-goal.md, docs/omp.md, docs/reference/workflow-shapes.md, docs/explainers/fr-debugging.md, packages/fr/src/fr/harness/parity.yaml, tests/scenarios/wayfinding.sh — exist
- no caller reads an operator answer outside the ones the Design lists (grepped answered_rounds_since, operator_answered_since, observed_gate_rounds, verify_operator_answer, verify_operator_claim, the three FR_ variables, and `.answered_rounds(`)

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-26T09:39:30+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · Asked for by the spec reviewer: five paths gain an exit-2 refusal, and each printed way forward has to work on every harness

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: --no-questions still reads the session in gate_provenance, so R1 would refuse it

R1 and Design: gate_provenance reads the rounds only without no_questions.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: derive_gate_answer raising RunRefusal inside record.apply is not a refusal apply_record's callers catch

Design: derive_gate_answer lets the error through and record.apply turns it into RecordRefusedError.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A third test fixture sets the variables; the spec names only conftest's two

Design names fixture_templates.build_paths, omp_fixture and opencode_fixture.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The "cannot read" hints tell the agent to set the very variable R1 refuses

R3a: no message about an operator's answer names a refused variable; why_unobservable changes for questions.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R1 removes the only route for a Claude Code store moved by CLAUDE_CONFIG_DIR

Design states that CLAUDE_CONFIG_DIR is not followed, why, and what such an operator does. R4's text says it.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R5's "nothing passed is refused" holds only for pytest and unittest summaries; the rule accepts other runners' empty runs

R5 is narrowed to pytest and unittest summaries; exit=0 is all fr can judge for another runner, and the limit is written down.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The unittest verdict rule is ambiguous and judges real runners wrongly

Design defines the verdict line, the skipped count and what any other verdict means.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Judging only the last summary hides a failed run earlier in the same log

R5: no run in the log failed. Design says where a failure counts and where a quoted one does not.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The R6 row names a scenario, but the spec's evidence for R6 is a live dispatch in this run

The row takes strategy none with its reason, and the Test Plan names the three rows the walk runs.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The Design shape leaves out files the Design changes

The Design shape lists the missing files and marks answered_rounds_since as changed, not added.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Where the session cannot be read, R3 leaves fr's printed ways forward naming a command it always refuses

R3a and Design: the three messages and the refusal name a way forward that needs no readable session.

<!-- fr:journal kind=finding scope=spec id=se-unread-operator-claim-resolved created=2026-12-26T09:39:30+00:00 state=fixed resolves=se-unread-operator-claim -->
### se-unread-operator-claim-resolved · finding [fixed] · resolves se-unread-operator-claim: An operator claim that closes a finding is taken on the agent's word where fr cannot read the session

Settled by the operator (se-unread-choice) and written as R3 and R3a; phase 1 builds it, with its tests.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-26T09:39:51+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  omp-reviewers-started-together: none
  operator-answer-moved-store: none
  operator-claim-unread-session: none
  tests-log-shows-a-pass: none
row_kinds:
  omp-reviewers-started-together: none
  operator-answer-moved-store: candidate
  operator-claim-unread-session: candidate
  tests-log-shows-a-pass: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=se-one-phase created=2026-12-26T09:41:10+00:00 -->
### se-one-phase · decision · One agentic phase: the asks share their files and one review can judge them

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-26T15:57:23+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate walk runs the other three rows on an installed build before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
