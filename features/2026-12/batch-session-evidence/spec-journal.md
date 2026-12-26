<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-session-evidence

<!-- fr:journal kind=finding scope=spec id=se-unread-operator-claim created=2026-12-26T09:12:28+00:00 state=open review_scope=in -->
### se-unread-operator-claim · finding [open] (reviewer: in scope) · An operator claim that closes a finding is taken on the agent's word where fr cannot read the session

super-fr#1908, confirmed on main at bcf91c3ff8. fr.journal.operator.verify_operator_answer returns an advisory line, and fr.record.apply records the claim, when the session cannot be read: always on Hermes, with no harness detected, and on Claude Code, OpenCode or omp with no readable session. Two other operator checks already refuse there: git.push/git.pr ask (git_policy/ask.py) and the over-budget Hand off (run/leftovers.py). No operator decision is on the issue, and tests/scenarios/wayfinding.sh pins the advisory for a plain decision on Hermes, so which claims to refuse is a product decision.
