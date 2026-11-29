<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-closeout-across-release

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T23:12:57+00:00 input=true -->
### operator-brief · discovery · Batch closeout-across-release: the dispatch brief as given

/fr-goal batch closeout-across-release

Batch `closeout-across-release` of derio-net/super-fr: 3 issues, delivered as ONE pull request.

Batch title: Close-out works across a release, from the base clone, and for a debug run

super-fr#1711 — verify-merge / isolation down: a close-out across a release reads the release's version bump as work missing from the branch. A close-out across a release: verify-merge/isolation down read the release's version bump on a version-bearing surface as branch work missing from main, and refuse. Version surfaces (scripts/version_surfaces.py) should be excluded from the comparison.

super-fr#1761 — closeout: base-clone closeout leaves uncommitted journal, owed-issue discharge fails, acceptance row not moved. Following fr pickup's close-out sequence from the base clone: closeout outcome writes there then refuses to commit on main, the owed-issue discharge fails, and the acceptance row is not moved. The four printed steps disagree about where they run (seen in a consumer repo).

super-fr#1753 — fr archive --branch never archives a debug run's cursor and usage file (no plan to follow). fr archive --branch archives a run cursor only as a plan follower, so an fr-debugging run (no plan) keeps its cursor and usage file live; only --all moves them. Seen live on #1751.

Why these belong together: Tier 3: three ways a close-out is refused or half-done (version bump read as missing work, base-clone steps disagree, debug cursor never archived).

Delivery rules: branch feat/batch-closeout-across-release; draft PR as soon as the spec is committed, body with one "Closes derio-net/super-fr#<n>" line per member (1711, 1761, 1753); no member issue as a phase tracking_issue; the wave driver owns mergeability and CI (no fr pr settle loop); never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=d-1711-fix created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1711-fix · decision · #1711: merge-aware fork, no version-surface exclusion

Operator chose the merge-aware fork (recommended): when start is the fork, move it to the newest base commit the branch merged in after it. Version surfaces are not excluded: fr cannot know a consumer repo's version files.

<!-- fr:journal kind=decision scope=spec id=d-1761-outcome-site created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1761-outcome-site · decision · #1761.1: outcomes are recorded inside the archive workspace

Operator chose (recommended): under placement repo the brief brings up the housekeeping workspace right after verify-merge, the Test Plan outcomes run inside it, and closeout outcome refuses before writing on the default branch, naming the isolation up line. Quiet/stealth unchanged.

<!-- fr:journal kind=decision scope=spec id=d-1761-owed-discharge created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1761-owed-discharge · decision · #1761.2: --ran/--na --supersede discharges the owed entry

Operator chose (recommended): --ran or --na with --supersede over an owed step also resolves the owed entry fixed in the same commit and closes or prints its Closes line as fr journal resolve does; the owed issue's text names that command.

<!-- fr:journal kind=decision scope=spec id=d-1761-row-walk created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-1761-row-walk · decision · #1761.3: print set-status walk lines for walk-owed rows when the step names none

Operator chose (recommended): move nothing; after --ran on steps naming no rows, print one fr acceptance set-status --walk ... --status walked line per walk-owed row citing the spec.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-29T23:12:57+00:00 decided_by=operator -->
### d-verification · decision · Verification: shape default, gate developer; #1761.4 by rewording the carry line

Operator chose (recommended): rows verified by unit tests and CI (row lines none with reasons), run gate developer so nothing holds the close-out. #1761 point 4 is fixed by rewording CARRY_LINE to name fr migrate artifacts --yes.
