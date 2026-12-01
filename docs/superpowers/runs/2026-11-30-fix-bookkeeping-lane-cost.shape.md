# Shape of the change

```
.github/workflows/ci.yml
  ~ artifact-tests   timeout-minutes 20 -> 10;
                     pytest -m reads_records -n 4 --timeout=120   (was -m own_artifacts -n auto)
  ~ every job's `if` false in lane `reused` (validate-artifacts, docs-check, site-build too)
  ~ ci-ok            record step runs for `reused`; notice gains the merge tree
  ~ lane comments    six lanes, reads_records, reused

scripts/ci_lane.py                                   (stdlib, py3.10)
  + REUSED           same head sha ∧ same full merge tree (git tree, records included)
                     ∧ the newest completed run on those inputs is a trusted green full|light
                       (unfinished, and a FIRST attempt's cancelled / skipped, passed over;
                        a cancelled / skipped re-run blocks; a green bookkeeping or reused
                        run passed over to the run it rested on; a red one blocks)
                     ∧ this run's GITHUB_RUN_ATTEMPT is 1 (a re-run never reuses)
  + RecordUnreadableError   an unreadable candidate or a failed git read -> neither reused
                            nor bookkeeping; each cause named on stderr and in the error
  ~ record           ::notice ci-lane::<lane> <code tree> <merge tree>
  ~ parse_notice     2 or 3 tokens (a 2-token notice: bookkeeping only)
  ~ verdict          reused passes on classify alone; ci-ok names the run reused

tests/records_audit.py   + one sys.addaudithook per process: open / listdir / scandir under
                           <root>/docs/{superpowers,acceptance}/ (realpath both sides)
                           fast path: a path naming neither tree word returns at once
                           charged to the running item (from any thread), or to a module's
                           items at collection; `busy` per thread
                           -> unmarked: error naming the path and `reads_records`
                              (a teardown that raised gets it as a note)
                         + reads_records(timeout=N) -> mark.timeout(N) only under --timeout
                         + FR_RECORDS_LIST=<path> -> {node id: timeout|null} at collection
tests/conftest.py        + install(REPO_ROOT), register the plugin
pyproject.toml, uv.lock  + marker reads_records; + dev dep pytest-timeout

tests/unit/
  + test_records_audit.py    subprocess sessions: unmarked/marked, listdir, symlinked root,
                             module-level read, fixture repo, chdir, class mark, -n 2,
                             teardown error, threads, stat and neutral-path limits, the list
  + test_records_timeout.py  a hang fails named; the override only under --timeout
  + test_records_budget.py   sum(.test_durations, the FR_RECORDS_LIST lane) <= timeout*60*4/2;
                             recorded x 4 > --timeout -> a timeout covering it, < the job
  ~ test_ci_lane_bookkeeping.py, test_ci_lanes_workflow.py   reused lane, verdict, shape
  ~ 41 record readers (25 measured + 16 the audit named) + reads_records;
    two with timeout=300; + the readers the audit cannot see (a stat, git ls-files)

docs/merge-protection.md   ~ reads_records + audit, the 10-minute job, the reused lane
packages/fr/src/fr/run/code_tree.py   ~ docstring names reads_records
.changes/fix-bookkeeping-lane-cost.yaml   patch
```

```
PR run ──► classify ──► deferred? ──────────────────────────────► (unchanged)
                         └─ runs of this PR (ci.yml, same repo), newest first
                              ├─ attempt 1 ∧ same head ∧ same merge tree ∧ newest is green
                              │  full|light ──► reused: classify, ci-ok (names the run)
                              ├─ any candidate or git read failed ──► neither ──► light | full
                              ├─ same code trees ──► bookkeeping: artifact checks +
                              │                      ~53 reads_records tests (10 min, 120 s/test)
                              └─ none ──► light | full
```
