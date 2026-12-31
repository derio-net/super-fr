<!-- fr:journal-schema=7 -->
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
