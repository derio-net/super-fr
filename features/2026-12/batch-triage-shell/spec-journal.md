<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-triage-shell

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-29T23:00:11+00:00 input=true -->
### brief · discovery · The operator's brief (super-fr#2310)

Operator's dispatch: "batch triage-shell. Batch `triage-shell` of derio-net/super-fr: 1 issues, delivered as ONE pull request."

super-fr#2310, "Triage experience: S1 triage-shell":
"Consistent wide layout, navigation, typography and source dates. Remember section folds across refreshes. Replace Backlog with Overview: attention, active waves, next work and folded changes."

Batch note: "S1: one report shell and Overview with consistent navigation, source dates and persistent folds. Start after wave 39 in parallel with #2322. This opens S2, S11 and S12."

Why: "Start the Triage experience epic with #2310. Read the published triage-experience chart and its S1 decisions, use the epic child intake and cover the shared navigation, layout, source dates, persistent folds and Overview in the browser. Do not absorb later children or the cross-epic graph. Leave the PR draft; do not approve or merge."

<!-- fr:journal kind=decision scope=spec id=q1-names created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q1-names · decision · Rename to Overview and delete the old file

Question 1: what happens to the old Backlog names. Operator's answer: the same rename (overview.html, `fr triage overview`, `fr triage backlog` kept as an old name), and the old backlog.html is deleted, so bookmarks to it break. Not the recommended forwarding page.

<!-- fr:journal kind=decision scope=spec id=q2-layout created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q2-layout · decision · Sticky top bar, content up to 1600px

Question 2: the shared layout. Operator's answer: one top bar that stays visible (scope and page links), content up to 1600px, prose at a readable line length, boards at full width.

<!-- fr:journal kind=decision scope=spec id=q3-fonts created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q3-fonts · decision · Embed IBM Plex in each page

Question 3: typography given that reports work offline (epic D5). Operator's answer: embed IBM Plex in each page, accepting the larger files. Not the recommended system fonts.

<!-- fr:journal kind=decision scope=spec id=q4-long-lists created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q4-long-lists · decision · Group attention by kind, first rows shown

Question 4: long lists. Operator's answer: attention grouped by who or what must act, each group with its count and first 5 rows, next work with its first 10, the rest behind show all; nothing is dropped.

<!-- fr:journal kind=decision scope=spec id=q5-waves created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q5-waves · decision · Overview shows waves with work started

Question 5: which waves. Operator's answer: waves with work started and not finished, each summarised with its batch table; the other unfinished waves and the batches with no wave in a closed section.

<!-- fr:journal kind=decision scope=spec id=q6-batch-cards created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q6-batch-cards · decision · Batch cards stay on Overview in a closed section

Question 6: where the batch cards and planned merge order go. Operator's answer: one closed section at the bottom of Overview, so links to a batch still work; S3 moves them.

<!-- fr:journal kind=decision scope=spec id=q7-fold-news created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q7-fold-news · decision · A closed section stays closed and is marked changed

Question 7: new items in a section the reader closed. Operator's answer: it stays as left, with the new count and a changed mark until opened.

<!-- fr:journal kind=decision scope=spec id=q8-dates created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q8-dates · decision · Exact source times plus a counting age, no stale verdict

Question 8: how pages show the age of their sources. Operator's answer: one line in the same place on every page with exact UTC times and an age that keeps counting; no stale verdict.

<!-- fr:journal kind=decision scope=spec id=q9-verification created=2026-12-29T23:00:11+00:00 decided_by=operator -->
### q9-verification · decision · Verify with candidate, no gate after merge

Question 9: verification. Operator's answer: strategy candidate plus browser screenshots at desktop and phone width; nothing is held after the merge.

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-29T23:00:11+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · five renderers move onto one shell; the old per-page chrome must really go

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-29T23:00:11+00:00 lens=docs-accuracy step=brainstorm -->
### lens-docs-accuracy-1 · lens · the page, file and command names change in the skill, its mirrors and the docs
