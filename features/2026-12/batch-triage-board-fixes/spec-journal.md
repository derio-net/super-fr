<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-triage-board-fixes

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-25T06:30:23+00:00 input=true -->
### operator-brief · discovery · Batch triage-board-fixes: The triage board tells the truth

Nine member issues, delivered as one PR: super-fr#1814 (the facts-only board shows an
unrecorded First as approved), super-fr#1845 (Batches page scrolls sideways at phone width:
merge-queue report table), super-fr#1847 (a cancelled-only PR the driver will re-run is a
failing-ci Need), super-fr#1900 (the board's readiness does not know a repo is held under
ask), super-fr#1911 (shared_paths suffix matching is pairwise), super-fr#1854 (_URL_RE and
the repo regex accept any host and a repo segment like ../..), super-fr#1855 (forge error
text is printed after redact only, or not even that), super-fr#1179 (drive lock checked only
at the start of each watch iteration), super-fr#2184 (importing triage_kanban_cmd or
triage_admit_cmd before fr.cli fails on a cycle; wanted: every fr.commands module imports on
its own, one test holds it, shared names moved out, no lazy import that only hides the cycle).

Owns triage/views.py, lanes.py, kanban_render.py, history.py, path_match.py and the admit,
issue and kanban commands. Confirm each defect on main first. Fix small findings in this PR
instead of filing them. The other wave 37 batches own the other areas. pytest -n 2 at most in
the container, one run at a time; CI is the suite evidence. New sessions on Opus only. Leave
the PR draft; never approve or merge. No member issue is a phase tracking_issue. The wave
driver owns the PR's mergeability and CI: no fr pr settle loop.

<!-- fr:journal kind=decision scope=spec id=board-reads-live created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### board-reads-live · decision · The board reads the driver's three live answers at render time

Question 1. Chosen over hedged wording from facts alone and over storing the answers in facts.json. Read only when they can change the page; a failed read is said on the page.

<!-- fr:journal kind=decision scope=spec id=verify-candidate created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### verify-candidate · decision · Verified by candidate: CI tests, installed-build scenarios, a 390px browser check

Question 2. No post-merge row, so no gate and no Test Plan.

<!-- fr:journal kind=decision scope=spec id=hosts-stay-open created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### hosts-stay-open · decision · Any well-formed host is still accepted

GitHub Enterprise hosts are supported by --host and tested. The gh and glab adapters already refuse a host the operator is not logged in to (GhHostRefusedError, GlabHostRefusedError), so the parser only checks the shape. Told to the operator with the question round.

<!-- fr:journal kind=decision scope=spec id=light-shape created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### light-shape · decision · One agentic phase, on fr-goal-light

Nine small fixes in one area, read by one reviewer.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-25T06:30:23+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · R5 and R7 are about failed reads and what an error prints
