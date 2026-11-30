<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-page-ux

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-30T09:43:42+00:00 input=true -->
### brief · discovery · Operator brief (verbatim)

Currently history.html has a lot of data but it's hard to navigate, we should improve the UX a bit. Past waves of "what's running..." in batches.html should also move to history.html I think in some form that's easier to digest (opinions?). Another thing I would like to have, is the kanban board of batches.html in history.html, with a time-axis I can drag to see the issues moving through the board and a play button to do it automatically (with configurable time step). This view of the kanban board should show each batch with wall time and the time per wave where available. Another thing, parts that are not being updated by the driver, like the "Found or made?" as well as the section "The 2026-10-02 closing order, and how it went", need to be converted to a historical archive, committed into the repo (if safe) and be removed from the history.html.

<!-- fr:journal kind=decision scope=spec id=d-replay-source created=2026-11-30T10:36:24+00:00 decided_by=operator -->
### d-replay-source · decision · Replay is rebuilt from events, with the dwell ledger's exact columns where it exists

Operator chose option A. Before the ledger's first interval the replay shows Proposed/Waiting, Running, PR open, Closing out, Done (and cancelled), marked "reconstructed"; the Needs-you lanes are not replayed there. Recording gate-label timestamps (option C) is out of scope.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-30T10:36:24+00:00 decided_by=operator -->
### d-verification · decision · Verification is candidate only, no tester gate

Operator chose `candidate`: the installed build renders both pages from a fixture state; unit tests cover the span rebuild; the replay's interaction gets a script-load smoke check, no browser test and no post-merge walk.

<!-- fr:journal kind=decision scope=spec id=d-layout-opinions created=2026-11-30T10:36:24+00:00 decided_by=operator -->
### d-layout-opinions · decision · Past waves move from Batches to History as one summary table; snapshots fold into the replay

Proposed to the operator (opinions 1-5) and not objected to: Batches keeps only the open wave's queue report and time; History shows one row per finished wave, expandable to its batches, queue report and time per column; the Snapshot timeline becomes ticks on the replay slider; a sticky nav; the three 2026-10-02 fragments become one frozen archive page under history/archive/, the claude.ai link dropped.
