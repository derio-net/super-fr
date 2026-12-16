<!-- fr:journal-schema=5 -->
# Journal: 2026-12-quiet-fr-writes--quiet-fr-writes

<!-- fr:journal kind=repro scope=debug id=repro-2056 created=2026-12-16T14:10:35+00:00 -->
### repro-2056 · repro · fr settings paths --shell/--json starts the branch's feature on fr, commits it and pushes the fr branch

Reproduced in a throwaway quiet repo (local bare origin, tests/unit/test_quiet_reads_write_nothing.py). On a quiet branch with no feature yet, `fr settings paths --shell` and `--json` move the fr worktree's HEAD, the local branches and the ORIGIN: paths_answers(create=True) -> _clean_answers -> layout.start() -> fr.placement.own.begin -> _begin_quiet, which commits feature.yaml and calls atomic_push. So a read also publishes every unpushed commit in the shared fr worktree (#2057). The 13 other documented reads (settings show/check, status, acceptance status [--brief], run status, pickup --branch, debt --offline, lenses list, docs status, validate artifacts, services, isolation status, and paths --no-create) write nothing on the same fixture.
