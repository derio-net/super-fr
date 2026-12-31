<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-origins-freshness--origins-freshness

<!-- fr:journal kind=decision scope=plan id=origins-forge-read-type created=2026-12-31T08:50:49+00:00 phase=1 -->
### origins-forge-read-type · decision · ForgeGap is the one reason type for facts.json; ForgeRead = Facts | ForgeGap (phase 1)

`triage_origins_cmd.read_forge(target, scope)` reads the scope's `facts.json` once per
render or check and returns the facts or a `ForgeGap` (`missing`, `unreadable`,
`another scope`, with the loader's own message as `detail`). The source line reads
`ForgeGap.source` (None → `never`), Coverage and `check` read `Later.unknown`, which
`later_issues` takes from `ForgeGap.why`. `render_origins` takes `forge=` and
`scope_args=` as required keyword arguments, so no caller renders without them.

<!-- fr:journal kind=decision scope=plan id=origins-later-unknown created=2026-12-31T08:50:49+00:00 phase=1 -->
### origins-later-unknown · decision · A forge facts collect time that is earlier, or that cannot be compared, gives no count (phase 1)

`later_issues` sets `unknown` and keeps what it found when `facts.json` was collected
before the defect facts ("the forge facts were collected before the defect facts, so
newer issues cannot be known") and also when either collect time cannot be read ("the
collect times cannot be compared"): unknown is never zero. The list is newest filed
first, issues with no readable creation date last, then by key.

<!-- fr:journal kind=decision scope=plan id=origins-scope-args-one-function created=2026-12-31T08:50:49+00:00 phase=1 -->
### origins-scope-args-one-function · decision · Origins' refresh commands carry triage_kanban_cmd.scope_args, from the command and the driver (phase 1)

`render` passes `triage_kanban_cmd.scope_args(repo, org, dir, workspace)` (imported
inside the command, as triage_drive_cmd does) and the driver's page pass passes its own
`self.scope_args`, the same list it gives the Batches page. `refresh_commands` quotes
each command with `shlex.join`. With no `--dir`, the arguments name `--workspace`, as
the Batches page's do.

<!-- fr:journal kind=discovery scope=plan id=origins-age-future-time created=2026-12-31T08:50:49+00:00 phase=1 -->
### origins-age-future-time · discovery · The age script gives no age to a source time ahead of the reader's clock (phase 1)

In the first capture the fixture's forge facts were stamped later than the machine's
clock, so `forge facts` showed no "(… ago)" (AGE_SCRIPT skips a time a minute or more
ahead). The fixture now uses an earlier time; the page behaves as the shell spec says.

<!-- fr:journal kind=discovery scope=plan id=origins-phone-commands-wrap created=2026-12-31T08:50:49+00:00 phase=1 -->
### origins-phone-commands-wrap · discovery · At 390px the refresh commands wrap at hyphens inside paths and flags (phase 1)

`code.cmd` uses `white-space: pre-wrap; overflow-wrap: anywhere`, so at 390px a command
breaks after a hyphen (`--` / `since`, `fr-visual-` / `origins`). The page never
scrolls sideways (scrollWidth 390 at 390px) and a copied command is one line.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-31T08:50:49+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

scenario, documentation and browser evidence only: no product code to clean; the one look fix the screenshots asked for (the classified share in parentheses) is its own commit

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-31T09:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · "Not collected yet" shows 0 when facts.json skipped a repo or truncated its issue list (phase 1)

origins.py later_issues never read Facts.skipped or the truncations, so an unread repo looked complete.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-31T09:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The classified share rounds to 100% while issues are still unclassified (phase 1)

299 of 300 read 100%.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-31T09:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · A known count of 0 shows an intro and an empty list (phase 1)

No sentence said there were none.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-31T09:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · After the three refresh steps the not-collected count is a dash, with no remedy named (phase 1)

Collecting makes facts.json the older file; nothing named fr triage collect.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-31T09:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The printed collect command drops a raised limit (phase 1)

A window that needed a raised limit is refused with the defaults.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-31T09:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The render help, cli.md and the fr-origins skill disagree about facts.json (phase 1)

render reads facts.json too, and check exits 0 when it is unreadable.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-31T09:02:09+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · A full issue list always turns "Not collected yet" into a dash (phase 1)

Even a list that goes back past the window start gave a dash, and the printed command could not clear it.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-31T09:02:09+00:00 phase=1 -->
### p1-review · review · Phase 1 review by ReviewOne: 7 findings in scope with its fix check, all fixed (phase 1)

ReviewOne raised p1-r1 to p1-r6 and drove the pages in a browser with fresh screenshots. They were fixed in a030bfe60e. CheckOneA checked them and raised p1-r7, fixed in ea28375f29 and checked by CheckOneB.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-31T09:02:09+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: "Not collected yet" shows 0 when facts.json skipped a repo or truncated its issue list (phase 1)

A skipped repo or a cut repo or issue list gives a dash with its reason; tested for both, with and without rows.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-31T09:02:09+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The classified share rounds to 100% while issues are still unclassified (phase 1)

Only everything is 100% and only nothing 0%: >99% and <1% otherwise. Tested.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-31T09:02:09+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: A known count of 0 shows an intro and an empty list (phase 1)

It says None and still names the limit of the forge facts. Tested.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-31T09:02:09+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: After the three refresh steps the not-collected count is a dash, with no remedy named (phase 1)

The page and check print the scope's own fr triage collect command; the skill says to run it after collecting. Tested.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-31T09:02:09+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The printed collect command drops a raised limit (phase 1)

Step 1 says to raise the limit collect names when it refuses. The limits are not recorded, since an older fr refuses a facts file with an unknown key.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-31T09:02:09+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The render help, cli.md and the fr-origins skill disagree about facts.json (phase 1)

Help, cli.md, skill and mirrors corrected.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-31T09:02:09+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: A full issue list always turns "Not collected yet" into a dash (phase 1)

The figure is known when the list goes back past the window; where no option helps, no command is printed. Tested on both sides of the boundary.

<!-- fr:journal kind=decision scope=plan id=architecture-measurement-type created=2026-12-31T09:43:13+00:00 phase=2 -->
### architecture-measurement-type · decision · One Measurement holds the counts of the now commit; "measure nothing" is measure_code=False (phase 2)

`architecture.Measurement` (taken_at, canonical definitions, per subsystem then and now,
the residual with its folders, the total at the now commit, and that commit's line
counts) replaces the mapping on `PageWritten.measured`, the driver's `_measured` and its
port. `write_architecture(measurement=, measure_code=)`: a passed measurement is used
only when its definitions equal the current canonical ones, else the writer measures
again; with `measure_code=False` (the driver without a clone) it reads no clone and no
directory and shows no measurement it was handed. Keeping the counts lets the
definition record's effect be worked out with no further git process.

<!-- fr:journal kind=decision scope=plan id=architecture-record-first-entry created=2026-12-31T09:43:13+00:00 phase=2 -->
### architecture-record-first-entry · decision · The record's first entry needs no measurement; every later one needs a measurement under the new definitions (phase 2)

The first entry holds the definitions alone, so any render that has a subsystems.yaml
starts the record, also the driver without a clone. A change is appended only with a
measurement taken under the new definitions; its effect is measured at that
measurement's now commit (`ref@commit` from `Measurement.total`). An entry is
`{schema: 1, recorded_at, definitions: [...], effect: {ref, commit, rows: [{name,
before, after}]}}`, rows by subsystem name then Other, a side that does not define a
subsystem `null`. `definitions` source: the latest entry's time when it equals the
current definitions, else `not recorded yet`; `unreadable` while any entry cannot be
read (nothing is then written); `none` without a subsystems.yaml.

<!-- fr:journal kind=decision scope=plan id=architecture-shared-share created=2026-12-31T09:43:13+00:00 phase=2 -->
### architecture-shared-share · decision · The share rule lives in render.share; Origins and Architecture both read it (phase 2)

Origins' `_share` (only all is 100%, only none is 0%) moved to `fr.triage.render.share`
(a dash with no total); Origins' classified share and Architecture's coverage figure
both call it.

<!-- fr:journal kind=decision scope=plan id=architecture-observed-dirs created=2026-12-31T09:43:13+00:00 phase=2 -->
### architecture-observed-dirs · decision · OBSERVED_FILES takes a directory entry, matched by state_ref.observed (phase 2)

`OBSERVED_FILES = ("dwell.json", "definitions/")`; `observed(rel)` matches a whole name
or a file under a directory entry, as `_allowed` does for REF_FILES. A fetch over a
moved ref never counts a definitions file as a clash: the branch's copy wins and a
local entry it lacks goes (the next render records the change again).

<!-- fr:journal kind=discovery scope=plan id=manifest-bad-unquoted-date created=2026-12-31T09:43:13+00:00 phase=2 -->
### manifest-bad-unquoted-date · discovery · An unquoted impossible date in a manifest crashed resolve_manifest with a ValueError (phase 2)

YAML reads `authored: 2026-13-40` as a timestamp and raises ValueError, which
`resolve_manifest` did not catch. It is now refused as "not a valid manifest", with
the file's name; a quoted one is refused as "`authored:` of <file> must be a date".

<!-- fr:journal kind=discovery scope=plan id=architecture-phone-effect-table created=2026-12-31T09:43:13+00:00 phase=2 -->
### architecture-phone-effect-table · discovery · The first capture showed the effect table wrapping its header letter by letter at 390px (phase 2)

With six columns the Definition changes table scrolled sideways and broke "Subsystem"
mid-word at 390px. It now has four columns (Subsystem, Files and Lines as
`before → after`, Change) with nowrap figures and tighter cells on a phone; the size
table's commits cell no longer wraps (its rows were very tall), and the table scrolls
inside its wrapper as before. The page never scrolls sideways (scrollWidth 390).

<!-- fr:journal kind=discovery scope=plan id=origin-main-ahead created=2026-12-31T09:43:13+00:00 phase=2 -->
### origin-main-ahead · discovery · origin/main is 179 commits past this branch's merge base (phase 2)

The branch is based on d0e055296d (v11.16.0); origin/main is at v11.19.0. The fast
tier and `fr docs check --base origin/main` ran against it; the branch was not
rebased (shared branch, pushed commits).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-12-31T09:43:13+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

scenario, documentation and browser evidence only: no product code to clean; the two look fixes the screenshots asked for (the definition change's before → after table on a phone, the commits column of the size table, and the pending change no longer saying nothing changed) are their own commit, 1d1616bf03

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · A directory name that is not UTF-8 crashes the Architecture render (phase 2)

os.fsdecode keeps the byte as a surrogate, and the Other card prints it.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · A failed measurement is dated as measured and reused by the driver (phase 2)

A pending definition change then stayed unrecorded.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · An entry stamped earlier than the newest one is never seen as recorded (phase 2)

Every render added another entry.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · With an unreadable entry the page says No change, or compares with the wrong predecessor (phase 2)

What an entry changed was worked out from the one before it.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Emptying subsystems.yaml is never measured or recorded (phase 2)

Only a non-empty list was measured.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · An empty glob or theme is written to the record and refused on reading (phase 2)

Writer and reader disagreed.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Without subsystems.yaml the page hides the existing record (phase 2)

It said no definitions are recorded.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · The first-record page says each entry was measured (phase 2)

The first entry holds no measurement.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · The guides omit what an older fr does to definitions/ and authored: (phase 2)

A push by an older fr leaves the record out.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · A change back is dropped when the entry before it is lost (phase 2)

A to B to A with B lost read as no change.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · The same change made again is dropped when the entry between is lost (phase 2)

A to B to A to B with the third entry lost left out the latest change.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-12-31T10:08:17+00:00 phase=2 state=open review_scope=out -->
### p2-r10 · finding [open] (reviewer: out of scope) · A long subsystem name overflows the Where it hurts list at 390px (phase 2)

ol.hurts measures 492px in 358px. Fix: overflow-wrap: anywhere on .hurts li.

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-31T10:08:17+00:00 phase=2 lens=errors step=review-phase -->
### lens-errors-1 · lens · ReviewTwo: a failed measurement and broken record entries are where the page said more than it knew (phase 2)

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-31T10:08:17+00:00 phase=2 -->
### p2-review · review · Phase 2 review by ReviewTwo: 9 findings in scope, 1 out; two more from the fix checks; all in scope fixed (phase 2)

ReviewTwo raised p2-r1 to p2-r10 and drove the pages in a browser with fresh screenshots. CheckTwoA checked the fixes in c147dfd25e and raised p2-r11, fixed in 0d6ba94404 and checked by CheckTwoB, who raised p2-r12, fixed in 196c9255b3 and checked by CheckTwoC.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: A directory name that is not UTF-8 crashes the Architecture render (phase 2)

A byte that is not UTF-8 shows as its hex code. Tested over a real tree.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: A failed measurement is dated as measured and reused by the driver (phase 2)

A measurement that could not count the now commit is taken again, and one with no figure is not dated. Tested: failure, then a good pass.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: An entry stamped earlier than the newest one is never seen as recorded (phase 2)

A new entry is named after the newest one, whatever the clock says; recorded_at keeps the real time. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: With an unreadable entry the page says No change, or compares with the wrong predecessor (phase 2)

Each entry holds the definitions it changed from, and nothing is said of no change while an entry is unreadable. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Emptying subsystems.yaml is never measured or recorded (phase 2)

An existing subsystems.yaml is measured, empty or not. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: An empty glob or theme is written to the record and refused on reading (phase 2)

One set of models writes and reads. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Without subsystems.yaml the page hides the existing record (phase 2)

The entries stay, and the page says there are no definitions now. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: The first-record page says each entry was measured (phase 2)

The sentence shows only with a measured change. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: The guides omit what an older fr does to definitions/ and authored: (phase 2)

Both guides and the fr-audit skill say to upgrade the hosts of a shared scope together, and why.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: A change back is dropped when the entry before it is lost (phase 2)

An entry repeats the last one only when it came from the same definitions. Tested, with the race of two renders.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: The same change made again is dropped when the entry between is lost (phase 2)

Each entry names the one that was newest when it was written; only two renders that saw the same one read as one. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-12-31T10:08:17+00:00 phase=2 state=open resolves=p2-r10 out_of_scope=true -->
### p2-r10-resolved · finding [out-of-scope] · resolves p2-r10: A long subsystem name overflows the Where it hurts list at 390px (phase 2)

The list and its style are older than this change.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · An unquoted impossible classified_at date in origins.yaml escapes load_origins as a ValueError, so check and render show a traceback that does not name the file

An unquoted impossible classified_at date in origins.yaml escapes load_origins as a ValueError, so check and render show a traceback that does not name the file

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A failed measurement (bad --now-ref, git error) gives no reason or warning, and silently holds back a pending definition change

A failed measurement (bad --now-ref, git error) gives no reason or warning, and silently holds back a pending definition change

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · A definition record that cannot be written stops the whole Architecture page, and a definitions/ that cannot be listed reads as empty and gets a false first entry

A definition record that cannot be written stops the whole Architecture page, and a definitions/ that cannot be listed reads as empty and gets a false first entry

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · Origins render drops why facts.json is unreadable and why a repo was skipped, and offers collect even when the remedy is to upgrade fr

Origins render drops why facts.json is unreadable and why a repo was skipped, and offers collect even when the remedy is to upgrade fr

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · A state fetch deletes or replaces local definitions/ entries without reporting it, so unpushed intermediate changes vanish unseen

A state fetch deletes or replaces local definitions/ entries without reporting it, so unpushed intermediate changes vanish unseen

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · "Changes are recorded since" gives the first readable entry's date as the start of the record when an older entry is unreadable

"Changes are recorded since" gives the first readable entry's date as the start of the record when an older entry is unreadable

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · The definition record's clock-based names need a clock bump, a persisted `after`, `_repeats` and a read-time collapse; a sequence number with the existing os.link removes them all

The definition record's clock-based names need a clock bump, a persisted `after`, `_repeats` and a read-time collapse; a sequence number with the existing os.link removes them all

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · Record names mislead: Entry.after is a file name while Moved.after is a count, append and effect are ambiguous at the call site, and only a test reads append's bool

Record names mislead: Entry.after is a file name while Moved.after is a count, append and effect are ambiguous at the call site, and only a test reads append's bool

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · Two YYYY-MM-DD readers, one per phase, disagree: classified_at accepts 20261201 and 2026-W49-2, authored refuses both

Two YYYY-MM-DD readers, one per phase, disagree: classified_at accepts 20261201 and 2026-W49-2, authored refuses both

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · origins._coverage builds four parts with nested states and a repeated show_all call, and recomputes check_origins; split it

origins._coverage builds four parts with nested states and a repeated show_all call, and recomputes check_origins; split it

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · Checkout.text_line_counts has no production caller left, only the test that guards the moved-HEAD case

Checkout.text_line_counts has no production caller left, only the test that guards the moved-HEAD case

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · state_ref.observed repeats the entry-matching rule already in _allowed

state_ref.observed repeats the entry-matching rule already in _allowed

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r7 · finding [open] (reviewer: in scope) · OTHER is defined in two modules, and the single-use _theme_of restates the theme-owner rule that canonical implements

OTHER is defined in two modules, and the single-use _theme_of restates the theme-owner rule that canonical implements

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r8 · finding [open] (reviewer: in scope) · Measuring helpers are roundabout: a dead None branch in _sized, the total as _rest with no globs, and the unmatched files computed twice

Measuring helpers are roundabout: a dead None branch in _sized, the total as _rest with no globs, and the unmatched files computed twice

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r9 · finding [open] (reviewer: in scope) · _other_issues copies the anchor-numbering loop of fragments._anchor

_other_issues copies the anchor-numbering loop of fragments._anchor

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r10 · finding [open] (reviewer: in scope) · The details.show-all CSS is copied into Architecture and Origins, now three copies, instead of living beside components.show_all

The details.show-all CSS is copied into Architecture and Origins, now three copies, instead of living beside components.show_all

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r11 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r11 · finding [open] (reviewer: in scope) · fragments._dated is a fragment-mapping parser whose Entry is unpacked and rebuilt by _entry; the name does not say so

fragments._dated is a fragment-mapping parser whose Entry is unpacked and rebuilt by _entry; the name does not say so

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r12 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r12 · finding [open] (reviewer: in scope) · Origins keeps _pct beside the new share, so one page has two rounding rules (299 of 300 is 100% or >99%)

Origins keeps _pct beside the new share, so one page has two rounding rules (299 of 300 is 100% or >99%)

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r13 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r13 · finding [open] (reviewer: in scope) · shape.md says an entry needs a measured commit and holds before and after, but the first entry is written with neither

shape.md says an entry needs a measured commit and holds before and after, but the first entry is written with neither

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r14 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-simplicity-r14 · finding [open] (reviewer: out of scope) · A subsystem named `other` in lowercase gets the same HTML id as the Other card

A subsystem named `other` in lowercase gets the same HTML id as the Other card

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-audit guide and skill say an unmeasured render records nothing, but the first definitions entry is written without a measurement

fr-audit guide and skill say an unmeasured render records nothing, but the first definitions entry is written without a measurement

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-audit skill says order in subsystems.yaml is no change, but an order that moves a shared theme to another subsystem is recorded

fr-audit skill says order in subsystems.yaml is no change, but an order that moves a shared theme to another subsystem is recorded

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-triage guide calls Coverage the first section, but a manifest that does not name it gets it after its own entries

fr-triage guide calls Coverage the first section, but a manifest that does not name it gets it after its own entries

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-audit skill and AGENTS.md put the generated Architecture sections before the fragments, but unnamed sections come after the manifest's entries

fr-audit skill and AGENTS.md put the generated Architecture sections before the fragments, but unnamed sections come after the manifest's entries

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-audit.md documents the definition record but its covers list omits definitions.py and triage_architecture_cmd.py

fr-audit.md documents the definition record but its covers list omits definitions.py and triage_architecture_cmd.py

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · _write_pages docstring still says Architecture measures only on the first pass and a wave-finish pass

_write_pages docstring still says Architecture measures only on the first pass and a wave-finish pass

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r7 · finding [open] (reviewer: out of scope) · fr-triage guide says the Origins page ends with causes, but the conclusion is third and Every issue is last

fr-triage guide says the Origins page ends with causes, but the conclusion is third and Every issue is last

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r8 · finding [open] (reviewer: out of scope) · fr-origins skill says the state is never committed, but origins.yaml and its fragments are pushed on the state branch

fr-origins skill says the state is never committed, but origins.yaml and its fragments are pushed on the state branch

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r9 · finding [open] (reviewer: out of scope) · fr-triage skill says the state lives in the workspace, contradicting its own cache directory statement and the code

fr-triage skill says the state lives in the workspace, contradicting its own cache directory statement and the code

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r10 · finding [open] (reviewer: out of scope) · fr-audit skill's refresh advice names overview and origins collect, which Architecture does not read, instead of fr triage collect

fr-audit skill's refresh advice names overview and origins collect, which Architecture does not read, instead of fr triage collect

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r11 · finding [open] (reviewer: out of scope) · fr-audit skill's usage collect harness list omits omp

fr-audit skill's usage collect harness list omits omp

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r12 · finding [open] (reviewer: out of scope) · fr-origins skill lists the board as a page with fragments, but Batches takes none

fr-origins skill lists the board as a page with fragments, but Batches takes none

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r13 · finding [open] (reviewer: out of scope) · fr-triage skill names .fr/settings.yaml for triage.state_repo without saying it is on fr-config under quiet

fr-triage skill names .fr/settings.yaml for triage.state_repo without saying it is on fr-config under quiet

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14 created=2026-12-31T10:59:58+00:00 state=open review_scope=out -->
### l-docs-accuracy-r14 · finding [open] (reviewer: out of scope) · AGENTS.md describes a durable copy and README in docs/triage/, which is not in the tree

AGENTS.md describes a durable copy and README in docs/triage/, which is not in the tree

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · test_the_same_manifest_with_and_without_a_mapping renders twice on the real clock and fails when the two renders fall in different seconds (it did in the baseline run)

test_the_same_manifest_with_and_without_a_mapping renders twice on the real clock and fails when the two renders fall in different seconds (it did in the baseline run)

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · No test covers an added subsystem or a changed baseline ref in Definition changes; dropping either from the page still passes

No test covers an added subsystem or a changed baseline ref in Definition changes; dropping either from the page still passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · "Not collected yet" is never computed over a group or org scope; matching by issue number or ignoring the repo of a cut list still passes

"Not collected yet" is never computed over a group or org scope; matching by issue number or ignoring the repo of a cut list still passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The closed-issue case of the full-issue-list test sorts behind the cut, so dropping the open-only filter still passes

The closed-issue case of the full-issue-list test sorts behind the cut, so dropping the open-only filter still passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The "collect times cannot be compared" path has no test (a count instead of a dash passes), nor does a creation time with a UTC offset

The "collect times cannot be compared" path has no test (a count instead of a dash passes), nor does a creation time with a UTC offset

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · No test that a measurement under old definitions stays hidden when measuring again fails; falling back to it passes (R15)

No test that a measurement under old definitions stays hidden when measuring again fails; falling back to it passes (R15)

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · --now-ref is only ever tested as HEAD; ignoring it or recording "HEAD" in a permanent entry still passes

--now-ref is only ever tested as HEAD; ignoring it or recording "HEAD" in a permanent entry still passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · Other's "then" figure with an unresolvable shared then_ref is untested; zero instead of a dash passes

Other's "then" figure with an unresolvable shared then_ref is untested; zero instead of a dash passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · Unreadable record entries are tested only as broken JSON; removing the file-name check passes and a misnamed entry would crash the next change

Unreadable record entries are tested only as broken JSON; removing the file-name check passes and a misnamed entry would crash the next change

<!-- fr:journal kind=finding scope=plan id=l-tests-r10 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r10 · finding [open] (reviewer: in scope) · Coverage's empty-window state ("no issue was collected", dash share) is untested; the wrong sentence passes

Coverage's empty-window state ("no issue was collected", dash share) is untested; the wrong sentence passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r11 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-tests-r11 · finding [open] (reviewer: in scope) · shape.md says every new definitions entry needs a measured commit and holds before -> after; the first entry needs none and holds the definitions alone

shape.md says every new definitions entry needs a measured commit and holds before -> after; the first entry needs none and holds the definitions alone

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r15 created=2026-12-31T10:59:58+00:00 state=open review_scope=in -->
### l-simplicity-r15 · finding [open] (reviewer: in scope) · Overview's "Show all" control lost its CSS: render.py dropped the details.show-all rule but still calls show_all (lines 1023, 1069) and never adds components.SHOW_ALL_CSS to its CS

Overview's "Show all" control lost its CSS: render.py dropped the details.show-all rule but still calls show_all (lines 1023, 1069) and never adds components.SHOW_ALL_CSS to its CSS

<!-- fr:journal kind=decision scope=plan id=definition-numbers created=2026-12-31T10:59:58+00:00 -->
### definition-numbers · decision · Definition entries are numbered files, not named for a time

The spec's Design names an entry `<stamp>.json` as snapshots are. A clock-based name needed a bump past the newest name, a stored back-reference and a collapse at read time (p2-r3, p2-r11, p2-r12, l-simplicity-r1). A number after the newest entry's does all of it with the link that never replaces a file. R11 to R13 hold unchanged; recorded_at keeps the time.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-31T10:59:58+00:00 -->
### lens-review · review · Lens review: docs-accuracy, errors, simplicity, tests

37 findings in scope, all fixed in 026e7c8815 and 99b9620a60 and checked by CheckLensA and CheckLensB; 9 out of scope.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: An unquoted impossible classified_at date in origins.yaml escapes load_origins as a ValueError, so check and render show a traceback that does not name the file

load_origins refuses any value YAML cannot read, naming the file.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A failed measurement (bad --now-ref, git error) gives no reason or warning, and silently holds back a pending definition change

Each ref git gave nothing for is named with its reason in a warning and a page note.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: A definition record that cannot be written stops the whole Architecture page, and a definitions/ that cannot be listed reads as empty and gets a false first entry

A failed write is a note and the page still renders; a directory that cannot be listed is unreadable, never empty.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: Origins render drops why facts.json is unreadable and why a repo was skipped, and offers collect even when the remedy is to upgrade fr

The reason is a warning and a note; a skipped repo carries its own; for a newer schema no collect command is offered.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: A state fetch deletes or replaces local definitions/ entries without reporting it, so unpushed intermediate changes vanish unseen

The fetch warns of each entry it replaced before it was pushed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: "Changes are recorded since" gives the first readable entry's date as the start of the record when an older entry is unreadable

With an unreadable entry the page says which readable entry is the oldest.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: The definition record's clock-based names need a clock bump, a persisted `after`, `_repeats` and a read-time collapse; a sequence number with the existing os.link removes them all

Entries are numbered; the link refuses a taken number. The clock bump, `after`, `_repeats` and the collapse are gone. See decision definition-numbers.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: Record names mislead: Entry.after is a file name while Moved.after is a count, append and effect are ambiguous at the call site, and only a test reads append's bool

write_entry and measure_effect; `after` is gone; no unused return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: Two YYYY-MM-DD readers, one per phase, disagree: classified_at accepts 20261201 and 2026-W49-2, authored refuses both

One parse_day in timestamps.py.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: origins._coverage builds four parts with nested states and a repeated show_all call, and recomputes check_origins; split it

Split into _not_collected, _refresh_steps and _coverage.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: Checkout.text_line_counts has no production caller left, only the test that guards the moved-HEAD case

Removed; the test measures.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: state_ref.observed repeats the entry-matching rule already in _allowed

One _listed.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r7 -->
### l-simplicity-r7-resolved · finding [fixed] · resolves l-simplicity-r7: OTHER is defined in two modules, and the single-use _theme_of restates the theme-owner rule that canonical implements

One OTHER and one theme_owners.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r8 -->
### l-simplicity-r8-resolved · finding [fixed] · resolves l-simplicity-r8: Measuring helpers are roundabout: a dead None branch in _sized, the total as _rest with no globs, and the unmatched files computed twice

A _Tree with sized and held; the unmatched files are worked out once.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r9 -->
### l-simplicity-r9-resolved · finding [fixed] · resolves l-simplicity-r9: _other_issues copies the anchor-numbering loop of fragments._anchor

One unique_id in components.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r10 -->
### l-simplicity-r10-resolved · finding [fixed] · resolves l-simplicity-r10: The details.show-all CSS is copied into Architecture and Origins, now three copies, instead of living beside components.show_all

One rule beside show_all, in every page.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r11-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r11 -->
### l-simplicity-r11-resolved · finding [fixed] · resolves l-simplicity-r11: fragments._dated is a fragment-mapping parser whose Entry is unpacked and rebuilt by _entry; the name does not say so

_fragment_entry, and replace().

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r12-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r12 -->
### l-simplicity-r12-resolved · finding [fixed] · resolves l-simplicity-r12: Origins keeps _pct beside the new share, so one page has two rounding rules (299 of 300 is 100% or >99%)

_pct is gone.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r13-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r13 -->
### l-simplicity-r13-resolved · finding [fixed] · resolves l-simplicity-r13: shape.md says an entry needs a measured commit and holds before and after, but the first entry is written with neither

shape.md says what the first entry holds.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r14-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-simplicity-r14 out_of_scope=true -->
### l-simplicity-r14-resolved · finding [out-of-scope] · resolves l-simplicity-r14: A subsystem named `other` in lowercase gets the same HTML id as the Other card

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-audit guide and skill say an unmeasured render records nothing, but the first definitions entry is written without a measurement

The text now says what the code does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-audit skill says order in subsystems.yaml is no change, but an order that moves a shared theme to another subsystem is recorded

The text now says what the code does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-triage guide calls Coverage the first section, but a manifest that does not name it gets it after its own entries

The text now says what the code does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-audit skill and AGENTS.md put the generated Architecture sections before the fragments, but unnamed sections come after the manifest's entries

The text now says what the code does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-audit.md documents the definition record but its covers list omits definitions.py and triage_architecture_cmd.py

The text now says what the code does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: _write_pages docstring still says Architecture measures only on the first pass and a wave-finish pass

The text now says what the code does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r7 out_of_scope=true -->
### l-docs-accuracy-r7-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r7: fr-triage guide says the Origins page ends with causes, but the conclusion is third and Every issue is last

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r8 out_of_scope=true -->
### l-docs-accuracy-r8-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r8: fr-origins skill says the state is never committed, but origins.yaml and its fragments are pushed on the state branch

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r9 out_of_scope=true -->
### l-docs-accuracy-r9-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r9: fr-triage skill says the state lives in the workspace, contradicting its own cache directory statement and the code

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r10 out_of_scope=true -->
### l-docs-accuracy-r10-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r10: fr-audit skill's refresh advice names overview and origins collect, which Architecture does not read, instead of fr triage collect

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r11 out_of_scope=true -->
### l-docs-accuracy-r11-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r11: fr-audit skill's usage collect harness list omits omp

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r12 out_of_scope=true -->
### l-docs-accuracy-r12-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r12: fr-origins skill lists the board as a page with fragments, but Batches takes none

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r13 out_of_scope=true -->
### l-docs-accuracy-r13-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r13: fr-triage skill names .fr/settings.yaml for triage.state_repo without saying it is on fr-config under quiet

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14-resolved created=2026-12-31T10:59:58+00:00 state=open resolves=l-docs-accuracy-r14 out_of_scope=true -->
### l-docs-accuracy-r14-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r14: AGENTS.md describes a durable copy and README in docs/triage/, which is not in the tree

Older than this change; the lens reviewer tagged it out of scope.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: test_the_same_manifest_with_and_without_a_mapping renders twice on the real clock and fails when the two renders fall in different seconds (it did in the baseline run)

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: No test covers an added subsystem or a changed baseline ref in Definition changes; dropping either from the page still passes

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: "Not collected yet" is never computed over a group or org scope; matching by issue number or ignoring the repo of a cut list still passes

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The closed-issue case of the full-issue-list test sorts behind the cut, so dropping the open-only filter still passes

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The "collect times cannot be compared" path has no test (a count instead of a dash passes), nor does a creation time with a UTC offset

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: No test that a measurement under old definitions stays hidden when measuring again fails; falling back to it passes (R15)

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: --now-ref is only ever tested as HEAD; ignoring it or recording "HEAD" in a permanent entry still passes

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: Other's "then" figure with an unresolvable shared then_ref is untested; zero instead of a dash passes

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: Unreadable record entries are tested only as broken JSON; removing the file-name check passes and a misnamed entry would crash the next change

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r10-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r10 -->
### l-tests-r10-resolved · finding [fixed] · resolves l-tests-r10: Coverage's empty-window state ("no issue was collected", dash share) is untested; the wrong sentence passes

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-tests-r11-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-tests-r11 -->
### l-tests-r11-resolved · finding [fixed] · resolves l-tests-r11: shape.md says every new definitions entry needs a measured commit and holds before -> after; the first entry needs none and holds the definitions alone

Tested (or, for the shape file, corrected).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r15-resolved created=2026-12-31T10:59:58+00:00 state=fixed resolves=l-simplicity-r15 -->
### l-simplicity-r15-resolved · finding [fixed] · resolves l-simplicity-r15: Overview's "Show all" control lost its CSS: render.py dropped the details.show-all rule but still calls show_all (lines 1023, 1069) and never adds components.SHOW_ALL_CSS to its CS

The rule is in the CSS every page carries, with a test over the six pages.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved-2 created=2026-12-31T11:06:51+00:00 phase=2 state=open resolves=p2-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2386 -->
### p2-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2386] · resolves p2-r10: A long subsystem name overflows the Where it hurts list at 390px (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2386.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r14-resolved-2 created=2026-12-31T11:06:51+00:00 state=open resolves=l-simplicity-r14 tracked_by=https://github.com/derio-net/super-fr/issues/2387 -->
### l-simplicity-r14-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2387] · resolves l-simplicity-r14: A subsystem named `other` in lowercase gets the same HTML id as the Other card

Filed at deliver as https://github.com/derio-net/super-fr/issues/2387.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved-2 created=2026-12-31T11:09:25+00:00 state=open resolves=l-docs-accuracy-r7 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r7-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r7: fr-triage guide says the Origins page ends with causes, but the conclusion is third and Every issue is last

One issue covers the eight documentation findings.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved-2 created=2026-12-31T11:09:41+00:00 state=open resolves=l-docs-accuracy-r8 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r8-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r8: fr-origins skill says the state is never committed, but origins.yaml and its fragments are pushed on the state branch

One issue covers the eight documentation findings.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved-2 created=2026-12-31T11:10:00+00:00 state=open resolves=l-docs-accuracy-r9 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r9-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r9: fr-triage skill says the state lives in the workspace, contradicting its own cache directory statement and the code

One issue covers the eight documentation findings.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved-2 created=2026-12-31T11:10:20+00:00 state=open resolves=l-docs-accuracy-r10 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r10-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r10: fr-audit skill's refresh advice names overview and origins collect, which Architecture does not read, instead of fr triage collect

One issue covers the eight documentation findings.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved-2 created=2026-12-31T11:10:42+00:00 state=open resolves=l-docs-accuracy-r11 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r11-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r11: fr-audit skill's usage collect harness list omits omp

One issue covers the eight documentation findings.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved-2 created=2026-12-31T11:11:01+00:00 state=open resolves=l-docs-accuracy-r12 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r12-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r12: fr-origins skill lists the board as a page with fragments, but Batches takes none

One issue covers the eight documentation findings.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved-2 created=2026-12-31T11:11:21+00:00 state=open resolves=l-docs-accuracy-r13 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r13-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r13: fr-triage skill names .fr/settings.yaml for triage.state_repo without saying it is on fr-config under quiet

One issue covers the eight documentation findings.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14-resolved-2 created=2026-12-31T11:11:40+00:00 state=open resolves=l-docs-accuracy-r14 tracked_by=derio-net/super-fr#2385 -->
### l-docs-accuracy-r14-resolved-2 · finding [deferred → derio-net/super-fr#2385] · resolves l-docs-accuracy-r14: AGENTS.md describes a durable copy and README in docs/triage/, which is not in the tree

One issue covers the eight documentation findings.
