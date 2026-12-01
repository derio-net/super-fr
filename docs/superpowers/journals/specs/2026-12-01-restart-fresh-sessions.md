<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-restart-fresh-sessions

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-01T18:33:36+00:00 input=true -->
### operator-brief · discovery · Batch restart-fresh-sessions brief (super-fr#1843, #1857)

/fr-goal batch restart-fresh-sessions — derio-net/super-fr, 2 issues, ONE pull request.
Batch title: Driver: restart spares fresh sessions; operator entries that close an issue are admitted.
super-fr#1843 — triage: the post-merge restart restarts sessions the same pass just started, losing their
names and duplicating a close-out. wave_driver_execute.py runs restart_idle() with no exclude after starting
close-outs and dispatches in the same pass; a just-started session reads idle, is restarted nameless, the
driver loses it and starts a second close-out (#1839/#1841). Expected: exclude every item the pass started
plus sessions younger than a grace; a restarted session keeps its name or the restart reports the name it
could not restore; before a second close-out, adopt an open PR on the earlier close-out's branch.
super-fr#1857 — triage: an operator queue entry for a PR that closes an issue is never admitted.
operator_entries.py looks the entry up only in top-level facts.prs; a PR that closes an issue is filed under
facts.issues[].prs, so it is refused as never read and holds the wave drain (#1846, #1859). Expected: one
accessor every reader uses, a test pinning such an entry. Also: collect's "prs ... limit 200" warning is
about all-state history, not open PRs.
Delivery: branch feat/batch-restart-fresh-sessions; draft PR with "Closes derio-net/super-fr#1843" and
"Closes derio-net/super-fr#1857"; no member issue as a phase tracking_issue; no fr pr settle loop (the wave
driver owns mergeability and CI); never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=q1-fresh-guard created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q1-fresh-guard · decision · Fresh guard: driver state + engine process age

Operator chose: the driver passes exclude = handles of every session its state records as started within the grace (dispatch, closeout, collected marker, fresh conflict, replacement), AND the herdr engine skips claude processes younger than the grace. Spec R1, R3.

<!-- fr:journal kind=decision scope=spec id=q2-grace created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q2-grace · decision · Grace is 10 minutes

Operator chose 10 minutes, one shared constant. Spec R2.

<!-- fr:journal kind=decision scope=spec id=q3-duplicate-closeout created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q3-duplicate-closeout · decision · Adopt an abandoned close-out's open PR, flag a late one

Operator chose: before starting a new close-out, reopen a closed PR-less marker whose branch has an open PR; a PR appearing later on such a branch while another close-out covers the batches is a Need. Spec R7-R9.

<!-- fr:journal kind=decision scope=spec id=q4-tripwire created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q4-tripwire · decision · Tripwire keeps PR lookups on the Facts accessor

Operator chose a tripwire over raw facts.prs reads in fr/triage with a reasoned allowlist. Spec R12.

<!-- fr:journal kind=decision scope=spec id=q5-pr-warning created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q5-pr-warning · decision · Reword the PR-history truncation warning

Operator chose to keep the warning and name the all-state history list; no facts shape change. Spec R13.

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q6-verification · decision · Verification: CI unit tests, no gate

Operator chose strategy none, every row proven by CI unit tests, no Test Plan row and no post-merge gate.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-01T18:33:36+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · restart and adoption paths must fail closed and report, never restart or start twice silently
