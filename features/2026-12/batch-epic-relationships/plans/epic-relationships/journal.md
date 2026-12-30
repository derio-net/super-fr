<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-epic-relationships--epic-relationships

<!-- fr:journal kind=decision scope=plan id=links-closed-chart-refused created=2026-12-30T00:00:44+00:00 phase=1 -->
### links-closed-chart-refused · decision · `fr epic links <slug>` of a closed chart exits 2 (phase 1)

The plan lists "exit 2 for an unknown slug, a closed chart". `links` shows live charts
(R6: "one chart or all live ones"); a closed chart is reached as a target from the live
charts that name it. The refusal says so.

<!-- fr:journal kind=decision scope=plan id=links-within-group created=2026-12-30T00:00:44+00:00 phase=1 -->
### links-within-group · decision · One chart's view shows its same-chart Needs as a group of their own (phase 1)

R6 puts same-chart `Needs` in the JSON contract, and "with a slug, charts and links are
those the text shows". The text therefore has a `needs within the chart` group, so the
one-chart JSON carries them too and the two never disagree.

<!-- fr:journal kind=decision scope=plan id=malformed-binding-holds-every-child created=2026-12-30T00:00:44+00:00 phase=1 -->
### malformed-binding-holds-every-child · decision · A binding row whose From is not one child holds every child of its chart (phase 1)

Intake runs no validator, and unknown is never satisfied. A binding row whose ends are not
two children (From empty or not S<n>, To not epic:<slug>#S<n>, or a To that does not parse)
gives a reason for every child it may concern: the named child, or every child when From
names none. A Decision cell on a row whose Kind is neither part-of nor related binds.

<!-- fr:journal kind=decision scope=plan id=own-chart-from-path created=2026-12-30T00:00:44+00:00 phase=1 -->
### own-chart-from-path · decision · The validator takes a chart's own slug from its file path (phase 1)

"A link to its own chart" is a file-alone rule, and the file names no slug. The validator
reads it from the path: `<slug>/epic.md` in an epic root, `<slug>.md` elsewhere (repo
layout, the save copy). `fr epic save` checks a scratch `<slug>.md` holding the raised text.

<!-- fr:journal kind=discovery scope=plan id=stamp-one-charts-are-stale created=2026-12-30T00:00:44+00:00 phase=1 -->
### stamp-one-charts-are-stale · discovery · With epic at 2, every chart at 1 is stale: previews refuse over it under repo (phase 1)

Under `repo` a chart at 1 is now a stale artifact of the checkout, so `fr epic render` and
`fr epic links` refuse over it until it is migrated, and a CI-context `publish --yes`
migrates it in place and then refuses the dirty chart. One test that meant only the plan
to be stale now writes its chart at 2. The scenario epics.sh already migrates before
validating. This repo's charts on the `fr` branch stay at 1 (stale, migratable).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-30T00:00:44+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

The green step already used ready.delivered as the only delivery rule and one _graph for both cycle checks; nothing was left to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-30T00:00:44+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Both readers were written against charts_from from the start (checkout_charts in check.py, Landed.charts in intake.py); nothing was left to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-30T00:00:44+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

lines() and document() were written over the one View that view() returns; nothing was left to fold.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A binding row with a good From but a malformed To holds every child of the chart, not only the one it names (phase 1)

links.py `held`. Breaks R4.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A repeated Relationships section is dropped by the parser, so run start releases a child its binding row should hold (phase 1)

model.py `parse_epic`; intake runs no validator.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · A misspelt Relationships heading passes the check and silently disables its binding rows (phase 1)

structure.py reports only missing required sections.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · fr epic links omits rows whose To does not parse and collapses rows that share an id (phase 1)

links.py view.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · With no remote ref, an unreadable archived chart crashes run start and fr epic child for every issue (phase 1)

intake.py reads archived files with no OSError handling.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Every epic check pays for another full read of specs and closed records, even with no relationships (phase 1)

check.py `checkout_charts`; measured 4 to 7 s in this repo.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · No intake test covers a target child with no issue; emptying Work.others leaves the selected tests green (phase 1)

tests/unit/test_epic_intake.py.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · The text of fr epic links does not say that a chart is closed (phase 1)

links.py `_chart_line`.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · docs/epics.md still says three sections hold a table and every other one is free prose (phase 1)

Made stale by the new table.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=out -->
### p1-r10 · finding [open] (reviewer: out of scope) · The epic table parser silently drops a row without a leading pipe, in every table (phase 1)

model.py `_table`. Markdown renders such a row; fr ignores it and the validator reports nothing. Fix: refuse a non-blank line directly under a table row.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-30T01:00:42+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · A binding row whose From is a well-formed id the chart lacks (S9) holds no child at run start, while docs/epics.md now says a From that names no child holds every child (phase 1)

Raised by the check of round 1.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-30T01:00:42+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: ten findings, one more in the fix check (phase 1)

Findings p1-r1 to p1-r11. Nine fixes checked in round 1, p1-r11 in round 2. p1-r10 is out of scope.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A binding row with a good From but a malformed To holds every child of the chart, not only the one it names (phase 1)

939ffdba78..634deae64f: a From that names a child holds that child alone, whatever To holds.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A repeated Relationships section is dropped by the parser, so run start releases a child its binding row should hold (phase 1)

parse_epic refuses a second Relationships section.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: A misspelt Relationships heading passes the check and silently disables its binding rows (phase 1)

parse_epic refuses the Relationships table under any other heading.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: fr epic links omits rows whose To does not parse and collapses rows that share an id (phase 1)

An unparsed To is shown as unknown with its raw text; rows are kept by position.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: With no remote ref, an unreadable archived chart crashes run start and fr epic child for every issue (phase 1)

A closed chart that cannot be read holds only the rows aimed at it.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Every epic check pays for another full read of specs and closed records, even with no relationships (phase 1)

Specs and closed records are read lazily and once per command: 3 spec reads, 8 before the feature.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: No intake test covers a target child with no issue; emptying Work.others leaves the selected tests green (phase 1)

A three-step intake test: held uncommitted, held committed, freed once landed.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: The text of fr epic links does not say that a chart is closed (phase 1)

The line of a closed chart says closed.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: docs/epics.md still says three sections hold a table and every other one is free prose (phase 1)

The guide counts Relationships among the tables.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=open resolves=p1-r10 out_of_scope=true -->
### p1-r10-resolved · finding [out-of-scope] · resolves p1-r10: The epic table parser silently drops a row without a leading pipe, in every table (phase 1)

The rule predates this change and covers all epic tables; changing it can refuse charts that pass today.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-30T01:00:42+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: A binding row whose From is a well-formed id the chart lacks (S9) holds no child at run start, while docs/epics.md now says a From that names no child holds every child (phase 1)

61a2854981: a From that is no child of the chart holds every child; tested.

<!-- fr:journal kind=decision scope=plan id=index-relationships-text created=2026-12-30T01:50:48+00:00 phase=2 -->
### index-relationships-text · decision · How a disclosed row reads in the index, and the count of the rest (phase 2)

A disclosed row prints `- L<n> · [S<n> ]<kind> <target>[ · prerequisite|suggestion]: <why>`,
the target being `#<parent>`, `S<n> of #<parent> (#<issue>|no issue yet)` or a related
`#<n>`. The rows to charts with no parent issue are one line:
`- <n> relationship(s) to charts with no issue[, <k> of them a prerequisite|prerequisites]`.
`LinkData` holds the fields both the text and the machine line are built from.

<!-- fr:journal kind=decision scope=plan id=index-behind-current-version created=2026-12-30T01:50:48+00:00 phase=2 -->
### index-behind-current-version · decision · index-behind of the current chart names no commit; `Behind` replaces the revision string (phase 2)

`Source.superseded` returns `Behind(commit)` for an older saved chart and `Behind()` when
the chart today renders the block with the numbers it recorded. `check` says "the index
holds an older issue number of a related chart", the preview "(it holds ...)". The
refusal to refresh an uncommitted chart under repo applies only to an older saved chart,
the case it was written for.

<!-- fr:journal kind=decision scope=plan id=index-links-facts-form created=2026-12-30T01:50:48+00:00 phase=2 -->
### index-links-facts-form · decision · `index_data(..., facts=True)` accepts an empty `links`; the facts are built from `IndexData.payload()` (phase 2)

`EpicIndex` always dumps `links` (with `from` by alias), so its validator passes
`facts=True`. Collection now builds `EpicIndex` from `IndexData.payload()`, the same
dict the machine line is rendered from, instead of `asdict` (which would carry the
Python field names). `binding` is `StrictBool` in the facts model, as in a block.

<!-- fr:journal kind=discovery scope=plan id=recording-forge-shared created=2026-12-30T01:50:48+00:00 phase=2 -->
### recording-forge-shared · discovery · The scenario's recording forge is shared by epics and epic-links (phase 2)

`tests/scenarios/fixtures/epics/recording_forge.py` holds the store `publish.py` defined
inline; `links.py` (the forge half of epic-links) seeds the children that exist before
the chart is published. A created issue takes the next number above the highest.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-30T01:50:48+00:00 phase=2 lens=security step=implement-phase -->
### lens-security-1 · lens · The published index must name no chart without a parent issue, in text or machine line (phase 2)

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-30T01:50:48+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

links.recorded was written as the one place that accepts a recorded disclosure, and Source.superseded applies it to the current version and every saved one through one inner function; nothing was left to fold.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-30T02:28:06+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Under quiet, related charts are read before the fetch: the first check calls a refreshed index drift, and publish --yes says nothing to change while the index is behind (phase 2)

publish.py `Source.read`; reproduced with a second host.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-30T02:28:06+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · Under repo, the authoritative render uses the checkout's related charts, so an older branch reports the default branch's correct index as drift (phase 2)

publish.py; reproduced.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-30T02:28:06+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · A closed epic's index becomes permanent drift when a related chart later gets an issue, and publish refuses closed epics (phase 2)

publish.py `superseded` returned nothing for a closed epic.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-30T02:28:06+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · The drift message and the guide do not name a related chart's changed number or removed child as a cause, and blame an outside edit (phase 2)

index.py and docs/epics.md.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-30T02:28:06+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Under repo, publish discloses issue numbers from uncommitted edits of other charts; discarding the edit leaves drift that publish refuses (phase 2)

publish.py; reproduced.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-30T02:28:06+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · fr epic check rebuilds every chart for each published epic (N x N reads, about 1 s per epic here) instead of sharing one input (phase 2)

epic_cmd.py and publish.py.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-30T02:28:06+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · No test covers a forged child issue number: disabling that check in links.recorded leaves the R11 tests green (phase 2)

test_epic_publish.py.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-30T02:28:06+00:00 phase=2 -->
### review-p2 · review · Phase 2 review: seven findings (phase 2)

Findings p2-r1 to p2-r7, all fixed and checked in one round.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-30T02:28:06+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Under quiet, related charts are read before the fetch: the first check calls a refreshed index drift, and publish --yes says nothing to change while the index is behind (phase 2)

d19d19b639: fetch first, then read the related charts at the fetched tip.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-30T02:28:06+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: Under repo, the authoritative render uses the checkout's related charts, so an older branch reports the default branch's correct index as drift (phase 2)

The authoritative render uses the charts at the default branch.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-30T02:28:06+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: A closed epic's index becomes permanent drift when a related chart later gets an issue, and publish refuses closed epics (phase 2)

A closed chart whose block renders with its recorded numbers gives a note, not a problem.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-30T02:28:06+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: The drift message and the guide do not name a related chart's changed number or removed child as a cause, and blame an outside edit (phase 2)

9b9cdb3fdb: the message and the guide name the cause.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-30T02:28:06+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Under repo, publish discloses issue numbers from uncommitted edits of other charts; discarding the edit leaves drift that publish refuses (phase 2)

An index write refuses while a chart whose numbers it shows differs from HEAD.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-30T02:28:06+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: fr epic check rebuilds every chart for each published epic (N x N reads, about 1 s per epic here) instead of sharing one input (phase 2)

One build per ref for the whole command, pinned by a test.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-30T02:28:06+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: No test covers a forged child issue number: disabling that check in links.recorded leaves the R11 tests green (phase 2)

The drift test covers parent number, child issue and child id.

<!-- fr:journal kind=decision scope=plan id=parent-only-refusal-after-read created=2026-12-30T02:50:39+00:00 phase=3 -->
### parent-only-refusal-after-read · decision · The --parent-only refusal runs once per invocation, right after the chart is read and before any check or forge write (phase 3)

`publish._parent_alone` is called from `publish()` alone, after `Source.read` and before
`validate`, the preview and `--yes`; a child added after the preview stops the next
invocation, and one added during `--yes` is caught by the existing `Source.unchanged`.
The message names the children and the ordinary preview command.

<!-- fr:journal kind=decision scope=plan id=status-awaiting-design-replaces-table created=2026-12-30T02:50:39+00:00 phase=3 -->
### status-awaiting-design-replaces-table · decision · `fr epic status` of a chart with no child prints only `no sub-features yet: awaiting design`, no empty table header (phase 3)

The run and spec warnings still follow. The table moved into `_status_table` unchanged.

<!-- fr:journal kind=decision scope=plan id=awaiting-design-cell created=2026-12-30T02:50:39+00:00 phase=3 -->
### awaiting-design-cell · decision · The ranked feature's state reads `awaiting design` when its native parent is open and read in full with no children (phase 3)

`EpicRelationships.members` returns a native group only when it is complete, so the cell
checks `members.native` open with no children; an incomplete read stays `epic not
collected`, a closed childless parent keeps `0 open`. The existing test that pinned
`0 open` for an open empty epic now expects `awaiting design`, as does the epics
scenario's "Known empty group". Only `_features_table` changed in triage/render.py.

<!-- fr:journal kind=discovery scope=plan id=parent-only-scenario-forge-half created=2026-12-30T02:50:39+00:00 phase=3 -->
### parent-only-scenario-forge-half · discovery · The epic-parent-only scenario drives the forge half in Python on the shared recording forge (phase 3)

`tests/scenarios/fixtures/epics/parent_only.py` records the decline with
`fr journal add --scope epic` in the scenario's own repository while the recording forge
is installed, so it proves no forge write; the shell half checks the journal holds
`parent-unpublished`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-30T02:50:39+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

Text only: the skill was folded to fit its 120 lines in the same step, and the guide section is new; no code to clean.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-30T03:02:15+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · The skill never says a decline covers the parent alone, and steps 1-3 are not limited to charts with children, so an agent can re-offer the declined parent or treat a split chart as barred (phase 3)

fr-wayfinding SKILL.md; R13.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-30T03:02:15+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · The skill says collection shows an unranked parent as awaiting design (the board shows that only once ranked), and the guide credits collection with a list that `fr triage check` prints (phase 3)

SKILL.md and docs/epics.md; R12.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-30T03:02:15+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · The interruption, no-title-match and keep-open rules now sit only in the ordinary publication step, so an uncertain parent-only creation can be followed by a fresh offer and a false decline (phase 3)

Caused by the restructuring of the publication steps.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-30T03:02:15+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · A ranked open epic whose trusted index lists sub-features but whose native links are gone shows `awaiting design` (phase 3)

triage/render.py `_features_table`.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-12-30T03:02:15+00:00 phase=3 -->
### review-p3 · review · Phase 3 review: four findings (phase 3)

Findings p3-r1 to p3-r4, all fixed and checked in one round.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-30T03:02:15+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: The skill never says a decline covers the parent alone, and steps 1-3 are not limited to charts with children, so an agent can re-offer the declined parent or treat a split chart as barred (phase 3)

e6a8f0f8f7: the skill stops after a decline, says what it covers, and names the charts the ordinary steps are for.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-30T03:02:15+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: The skill says collection shows an unranked parent as awaiting design (the board shows that only once ranked), and the guide credits collection with a list that `fr triage check` prints (phase 3)

The skill and the guide name `fr triage check`, and the board state once ranked.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-30T03:02:15+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: The interruption, no-title-match and keep-open rules now sit only in the ordinary publication step, so an uncertain parent-only creation can be followed by a fresh offer and a false decline (phase 3)

The rules moved to the paragraph that governs both paths.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-30T03:02:15+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: A ranked open epic whose trusted index lists sub-features but whose native links are gone shows `awaiting design` (phase 3)

An epic whose index lists sub-features keeps its count; tested.
