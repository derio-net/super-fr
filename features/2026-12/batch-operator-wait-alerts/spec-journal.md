<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-operator-wait-alerts

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-29T09:00:07+00:00 input=true -->
### operator-brief · discovery · The operator's brief: batch operator-wait-alerts (#2291, #2292)

Batch `operator-wait-alerts` of derio-net/super-fr: 2 issues, delivered as ONE pull request.

Batch title: Distinguish blocked workers from progress and escalate unanswered questions

#### super-fr#2291
Wave driver: distinguish operator waits from active work and show time in state
P1. The driver said four in flight while three workers waited on questions for about 17 hours. Preserve capacity counts but expose activity, evidence and age separately.
Note: One signal for the driver, board and #2292, including quiet passes, stale reads and restarts.

#### super-fr#2292
Wave driver: alert the orchestrator immediately on operator questions and escalate unanswered waits
P1. Two simultaneous operator waits were missed and another was relayed manually. None was resolved by the driver reporting four in flight.
Note: Immediate alert, five-minute reminder and fifteen-minute escalation. Test restart, multiple unanswered forms, resolution, notification failure and a real disposable Herdr walk.

#### Why these belong together
P1 after the 17-hour wave 39 stall. One evidence-based signal for existing board, driver, and durable notifications. Implement all #2291 and #2292 requirements, including immediate, 5-minute and 15-minute notices, quiet passes and restarts. No auto-answer or draft interaction. Independently of #2290, verify live with disposable simultaneous forms and driver restart. Do not touch real worker forms. Leave PR draft; do not approve or merge.

#### Issue super-fr#2291, body
P1 — Wave 39 incident, fr 11.10.1. The driver reported four batches in flight. One agent was working and three had `status.state=blocked`, `kind=question` in hc for about 17 hours. Quiet probes did not tell the operator which ones needed decisions. Capacity accounting is not progress reporting.

Expected:
- Give each live batch an evidence-based current activity and elapsed time on the existing driver summary and board. Distinguish active implementation, review, awaiting operator, CI running on the current PR head, queue wait, stalled, completed and unknown/unreachable. Keep simultaneous facts visible, especially an operator wait while CI or queue work also exists. Do not infer activity from a live process, or human questions from every generic block.
- Surface each human wait under Needs you with batch, issue, actionable session locator and first-observed age. Keep aggregate in-flight counts for scheduling, with a working vs waiting breakdown. Do not free a slot, redispatch, or change approval or gate rules merely because a worker is blocked.
- Observe session changes even with quiet forge inputs. Retain the original wait age over driver restarts and transient unavailable reads; distinguish unknown times from zero. Clear on positive resolution, and track a subsequent question separately. Avoid saving private prompts, drafts or transcripts to shared state. Expose one consistent signal for notifications.
- Exercise mixed-state sessions, quiet probes, restart and reconnect, conflicting signals, a replacement, CI and queue transitions. Demonstrate against real disposable workers, including simultaneous forms and an active peer. This is a fix to existing surfaces, not a dependency on a future dashboard.

#### Issue super-fr#2292, body
P1 — Wave 39 incident, fr 11.10.1. Three omp workers waited on forms for roughly 17 hours. A question was relayed manually, two were missed. The operator should not have to inspect every worker or keep a particular orchestrator turn running.

Expected:
- On detecting an operator question, alert the responsible orchestrator immediately and keep an actionable operator-visible notice until resolved. Identify the batch, issue, human-readable tab or recovery route and wait age. Do not send raw private questions or answers to public state. Never type into drafts, approve, submit, dismiss or answer a worker’s form.
- Remind after 5 minutes unanswered and escalate visibly at 15 minutes. Keep deadlines independent of forge changes, quiet probes and long passes. Give each outstanding question its own identity and timer. Coalesce simultaneous alerts without losing any worker. Avoid repeating each notice on every pass; a new question in the same session must still alert.
- Survive driver/orchestrator restart, replacement or disconnection. Reconcile outstanding waits and missed deadlines without an alert storm or treating an unavailable read as an answer. Make unavailable delivery explicit with an operator fallback. End reminders promptly on resolution.
- Test deadlines with a controlled clock, restarts before/after thresholds, duplicate events, multiple forms, a lost notification sink, resolution and a second question. Require a live disposable Herdr acceptance walk with simultaneous questions, driver restart and verified visible, actionable alerts without duplicates or lost drafts. Do not depend on the fr Operations dashboard.

<!-- fr:journal kind=discovery scope=spec id=measured-hc-question created=2026-12-29T09:00:07+00:00 -->
### measured-hc-question · discovery · hc reports a question with a stable start time

hc 0.1.23, omp, this session's own terminal during the question round: `blocked` with
`kind: question`; `status_ms` unchanged for the 10 minutes the form was open; `msg` holds
text of the question; `working` with a new `status_ms` after the answer. The driver
terminal's `parent` in `hc get` is the orchestrator's terminal.

<!-- fr:journal kind=decision scope=spec id=q1-delivery created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q1-delivery · decision · Alerts reach the orchestrator by a guarded hc send

Operator's answer to question 1: a message with `hc send`, only when the session is not
itself blocked and its input box is seen to be empty; otherwise nothing is typed, the
notice is shown as undelivered on the driver output and board, and fr tries again.

<!-- fr:journal kind=decision scope=spec id=q2-target created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q2-target · decision · The orchestrator is the labelled terminal, else the driver's parent

Operator's answer to question 2: the terminal labelled `fr_orchestrator=<scope>` when there
is exactly one, else the driver terminal's parent, looked up at each alert.

<!-- fr:journal kind=decision scope=spec id=q3-operator-fallback created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q3-operator-fallback · decision · An optional host command for escalations and undelivered notices

Operator's answer to question 3: an optional command in the scope's host settings, like
`publish`, for the 15-minute escalation and any notice the orchestrator did not get. Off
until set.

<!-- fr:journal kind=decision scope=spec id=q4-kinds created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q4-kinds · decision · Questions and permission prompts both start notices

Operator's answer to question 4: both need a person.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-12-29T09:00:07+00:00 decided_by=operator -->
### q5-verification · decision · Strategy candidate, with a live walk on disposable terminals

Operator's answer to question 5: scripted scenarios with a controlled clock, plus one live
scenario the agent runs on disposable hc terminals with real omp forms, before the merge.
No gate after the merge.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-29T09:00:07+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · a watcher that fails silently repeats the 17-hour stall

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-29T09:00:07+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · deadlines, restarts and a thread need tests that catch a lost or doubled notice

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-29T09:00:07+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · fr types into another agent's terminal and handles private question state

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-29T09:00:07+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · the driver pages describe what the operator sees and sets up
