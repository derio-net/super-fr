<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-opencode-child-guard

<!-- fr:journal kind=discovery scope=plan id=p1-claim-lookup created=2026-12-01T16:49:27+00:00 phase=1 -->
### p1-claim-lookup · discovery · the child-claim handler makes its own session.get per call (phase 1)

claim.ts looks the event's session up itself, so a session's get count in execute.before is 2 (claim + directory), not 1. R6 holds for the walk: it adds no lookup of the event's session. The tests compare against a no-walk baseline.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T16:49:27+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the bounded lookup was factored into one shared helper while writing the walk (S2); nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-01T16:49:27+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

docs, parity notes, fragment and rows only; no code to clean
