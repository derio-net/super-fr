<!-- fr:journal-schema=8 -->
# Journal: 2027-01-host-compute-memory--host-compute-memory

<!-- fr:journal kind=repro scope=debug id=repro created=2027-01-01T11:02:35+00:00 -->
### repro · repro · test_host_compute fails on Linux when under 15% of the host's memory is free

Queue run 53125657139, job test (3): the step that expects the CPU answer got the memory one. On demand: main's script with /proc/meminfo made to say 14% free fails every time, at an earlier step that starts a second command (`wait-live b 4`).

<!-- fr:journal kind=root-cause scope=debug id=host-memory created=2027-01-01T11:02:44+00:00 -->
### host-memory · root-cause · The scenario replaces the host's memory reading on macOS only

host-compute.sh puts a stub `sysctl` on PATH under Darwin. On Linux fr reads /proc/meminfo, which nothing replaced, so the runner's own free memory decided every step that starts a command while another holds CPUs.

<!-- fr:journal kind=finding scope=debug id=linux-memory created=2027-01-01T11:02:53+00:00 state=fixed -->
### linux-memory · finding [fixed] · The scenario's memory reading is fixed on Linux too

A sitecustomize on PYTHONPATH answers /proc/meminfo with $STUB_MEMORY percent, 60 unless set, and leaves every other read alone. The low-memory step, skipped on Linux until now, runs there and proves the stand-in is in force: red in 60f4c32284 (exit 0, expected 75). Green on Linux, on Linux with the outer reading at 14%, and on macOS. No product change.

<!-- fr:journal kind=review scope=debug id=review-1 created=2027-01-01T11:06:06+00:00 -->
### review-1 · review · Independent review of 32a71dcada..bb06e10f33 - no findings

Read-only review by HostComputeReview: the stand-in's reach through nested fr, make and sh -c, the other reads of /proc, the other host readings, shell quoting and cleanup, and the follow-up declaration. Raised nothing.

<!-- fr:journal kind=discovery scope=debug id=merged-main created=2027-01-01T13:15:15+00:00 -->
### merged-main · discovery · main was merged into this branch after its first review

The branch's CI failed only the nine tests of super-fr#2402, whose fix (PR #2403) was not on main yet. Once it landed (1315580966), main was merged with no conflict (e0de00c7b1). This fix's own diff is unchanged: one file, tests/scenarios/host-compute.sh.

<!-- fr:journal kind=review scope=debug id=review-2 created=2027-01-01T13:17:36+00:00 -->
### review-2 · review · Independent review of 1315580966..e0de00c7b1 - no findings

Read-only review by HostComputeReview2 at the merged head: the merge of main is the automatic one, the branch's diff is still the one script, and the stand-in, the other readings, the shell details and the follow-up declaration hold. Raised nothing.
