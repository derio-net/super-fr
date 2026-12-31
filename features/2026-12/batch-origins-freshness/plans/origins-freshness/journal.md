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
