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
