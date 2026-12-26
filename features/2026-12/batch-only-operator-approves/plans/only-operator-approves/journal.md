<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-only-operator-approves--only-operator-approves

<!-- fr:journal kind=decision scope=plan id=ooa1-own-login-on-the-list created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-own-login-on-the-list · decision · fr's own login on the approvers list is an approver like any other (phase 1)

R2 comes before R4 when the login fr acts as is on the list: its label then counts without
`preapproved-fr`. fr cannot tell the operator's own label from the driver's when both use one
login. The docs tell the operator to give the sessions a login of their own and to keep it
off the list.

<!-- fr:journal kind=decision scope=plan id=ooa1-relabel-is-the-only-remedy created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-relabel-is-the-only-remedy · decision · A force-push or a move that is no clean succession counts as a changed diff (phase 1)

`Refused.moved` is true for the three refusals whose only remedy is to add the label again:
the diff changed, a force-push, and a head that is not a clean succession. All other refusals
are "cannot be told" and leave the record.

<!-- fr:journal kind=decision scope=plan id=ooa1-stale-void created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-stale-void · decision · A label added again at the live diff is a first approval, also when the old record would be voided (phase 1)

In a repo with the list, a listed login's label at the live diff counts whatever the record
says. So a label that was removed and added again between two passes is recorded, not voided.
Without the list this stays a void, as before.

<!-- fr:journal kind=discovery scope=plan id=ooa1-facts-schema created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-facts-schema · discovery · Facts are schema 27, because a config with `approvers` is a new key on disk (phase 1)

An older fr refuses a facts file with the new key, so the stamp moves. A file below 27 reads as
having no list until the next collect; the driver collects before it decides. Another batch that
bumps the facts schema will conflict here.

<!-- fr:journal kind=discovery scope=plan id=ooa1-page-under-another-login created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-page-under-another-login · discovery · A page drawn under another login than the driver's shows the driver's own approval as not counted (phase 1)

A page knows fr's own login from the facts (the login that ran collect). When someone draws the
page after collecting under another login, the driver's preapproved label looks like another
login's. The page then shows less than the driver counts, never more, so R6 holds.
docs/merge-protection.md says so.

<!-- fr:journal kind=discovery scope=plan id=ooa1-approval-labels-module created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-approval-labels-module · discovery · The label creation moved to triage/approval_labels.py (phase 1)

approval.py had no room under its 1,000 lines. `ensure_approval_label`, `approval_label_missing`
and `facts_without_label` moved with their callers. The new verdict is `approval.judge_label`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the adder read was split out of label_trusted while going green, so both questions share it; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the preapproval rule is one function in label_trust.py that the driver and the verdict share; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the admission refusal and the entry's events became shared helpers while going green; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

the scenario reuses merge-train-label-gate's fake forge, and quiet_clone's second half became quiet_config; nothing was left to clean
