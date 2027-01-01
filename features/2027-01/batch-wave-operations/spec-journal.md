<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-wave-operations

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-01T21:13:24+00:00 input=true -->
### brief · discovery · Issue super-fr#2312: Triage experience S3 wave-operations

Title: Triage experience: S3 wave-operations

Body: Replace Batches with Operations, preserving links and Kanban. Default to Flow by wave with issue membership, workflow and session evidence, PR versus queue CI, wait owner, dwell and gate holds. Summarise infrastructure, landed work and repetitive activity.

Batch brief: S3: Operations shows where each issue is, who is waiting, and which CI is running. Preserve Kanban and existing links. Prioritize after S2. Use available session evidence from #2291 and #2292, not a new live service. Deliver #2312 as the published triage-experience child S3 of #2309. Use epic child intake and the published decisions; build on the shared shell and earlier children. Default to Flow by wave, retain Kanban, identify wait owner, CI context, gates and dwell. Use the actual #2291 and #2292 session evidence. Verify in a browser with realistic data and preserve existing links. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=settled-before created=2027-01-01T21:13:24+00:00 -->
### settled-before · discovery · What the operator settled before this run

From the fr-operations journal (local-views-exploration) and the epic: rename Batches to Operations; Flow replaces Kanban as the landing view and the last selected view is remembered per scope; the hybrid of compact batch rows, progress strips, separate PR and queue CI status and a contextual inspector; the drawer is the primary detail mechanism. Not asked again.

<!-- fr:journal kind=discovery scope=spec id=queue-ci-not-stored created=2027-01-01T21:13:24+00:00 -->
### queue-ci-not-stored · discovery · The check results of a queue build are not in the page's sources

facts.json holds check counts of a PR's head. For a queue entry the page has its state and its queue_built event; the slot checks are read live by the driver and stored nowhere. The epic rules out a new collector, so Operations shows state, slot, base and time, links to the commit's checks, and says the results are not on the page.

<!-- fr:journal kind=decision scope=spec id=strip-delivery-stages created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### strip-delivery-stages · decision · The progress strip shows six delivery stages, the same for every batch

Design, Build, PR CI, Approval, Queue, After merge, with the run's own step named under it, so rows compare at a glance. Not the run's own workflow steps.

<!-- fr:journal kind=decision scope=spec id=gates-rows-plus-group created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### gates-rows-plus-group · decision · Gate-held batches stay rows in their wave; other held PRs share one closed group

A wave with only gates left starts closed. Held merged PRs that belong to no batch are one closed section with a count. Not a single After merge section for all of it.

<!-- fr:journal kind=decision scope=spec id=needs-you-first created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### needs-you-first · decision · Rows that wait for the operator come first, the longest wait on top

Then the rest by stage. Rows may move when the page reloads.

<!-- fr:journal kind=decision scope=spec id=four-tabs created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### four-tabs · decision · The drawer has Summary, Session, CI and Timeline for a batch; Artifacts waits

The operator had agreed to five tabs earlier. The page's sources hold no spec or plan path, and a new read is outside this epic, so the operator chose four now.

<!-- fr:journal kind=decision scope=spec id=kanban-as-today created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### kanban-as-today · decision · A Kanban card expands in place as today and gets a link that opens the drawer

Flow rows open the drawer.

<!-- fr:journal kind=decision scope=spec id=publish-without-sessions created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### publish-without-sessions · decision · The published copy leaves out everything observed from sessions, and the activity log

Stage, PR, CI, queue state and gates stay. Follows the epic's Brief: keep private observations out of shared reports.

<!-- fr:journal kind=decision scope=spec id=verify-candidate created=2027-01-01T21:13:24+00:00 decided_by=operator -->
### verify-candidate · decision · Verified with the candidate strategy and a real browser; no gate after the merge

Install the build, run a scenario over fixture state, and drive the page with realistic data: wide, phone, light, dark, keyboard, scripts off.

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2027-01-01T21:13:24+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · The page is renamed across the skill, its mirrors and several docs pages

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2027-01-01T21:13:24+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · A second view over the same board must not grow a second set of rules
