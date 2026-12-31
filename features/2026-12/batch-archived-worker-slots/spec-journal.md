<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-archived-worker-slots

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-31T09:35:10+00:00 input=true -->
### operator-brief · discovery · Batch archived-worker-slots: stop repeated closeouts from reserving worker slots and clarify Batches warnings (super-fr#2383)

Batch title: Stop repeated closeouts from reserving worker slots and clarify Batches warnings.

super-fr#2383: Wave driver repeatedly adopts old closeouts, indefinitely charging archived
batches against --max-workers. Wave 40 had four working sessions but six workers charged. Each
pass re-adopts archived consumer-delivery and opencode-child-guard, keeping the unreadable
legacy runner inside the 24-hour window.
Note: Fix repeated adoption and counting of historical duplicates together. Distinguish
actionable session failures from routine limits and archived-runner diagnostics in Batches. The
temporary eight-worker limit is not the fix.

Why these belong together: One wave 40 fix for #2383, including the operator comment on
Batches. Make legacy archive adoption idempotent and existing duplicate histories harmless to
capacity; preserve genuine unknown, working, blocked and newly dispatched sessions. Separate
routine limits from actionable warnings; identify affected batches, impact and next action,
deduplicate details. Verify with disposable mixed-runner fixtures across passes and restart,
and visually inspect Batches. Coordinate UI overlap with #2311, do not redesign the board. No
live triage writes, host changes, manual history editing or driver restarts. Leave the PR
draft; do not approve or merge.

Operator comment on the issue: the amber header combines an old herdr preflight refusal
suggesting reconfiguration, a generic fallback notice, and routine driver limits with the same
socket error printed for each old batch. Distinguish routine capacity counts from warnings,
identify the affected batches and whether the current wave is affected, and say whether to act
or no action is needed. Keep repeated underlying errors available once in expandable details.
Do not prescribe switching runners for healthy active workers. Preserve warnings when a
genuinely live session cannot be read.

<!-- fr:journal kind=discovery scope=spec id=root-cause created=2026-12-31T09:35:10+00:00 -->
### root-cause · discovery · closeout_of drops an archived event whose collected PR was closed unmerged, so every pass adopts it again

Read from the scope's state ref (read only): consumer-delivery has 2976 closeout events and
opencode-child-guard 2022, each naming a chore/closeout-* branch whose marker is closed and not
merged. The adoption copies `archive`, so closeout_of answers None for its own record.
claims_released events repeat too (1005 and 444), the last on 2026-12-08.

<!-- fr:journal kind=decision scope=spec id=old-records created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### old-records · decision · Old duplicate records: leave them and ignore them

Operator's answer to question 1 of 4. The driver does not rewrite recorded history; the state file keeps its size.

<!-- fr:journal kind=decision scope=spec id=finished-runner-line created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### finished-runner-line · decision · A runner that only finished batches used and fr cannot read: one neutral line with folded details

Operator's answer to question 2 of 4.

<!-- fr:journal kind=decision scope=spec id=both-pages created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### both-pages · decision · Overview gets the same notes as Batches

Operator's answer to question 3 of 4. The shared page header changes in one place; super-fr#2311 edits the same file.

<!-- fr:journal kind=decision scope=spec id=verification-candidate created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### verification-candidate · decision · Verified by the candidate strategy, with screenshots of Batches; no post-merge gate

Operator's answer to question 4 of 4.
