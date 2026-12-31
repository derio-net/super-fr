# shard_timings fixtures

Cut on 2026-12-31 from the artifacts of this repo's green queue run 52889289214
(`fr-queue/s-f7ea4061/slot-1`, a push, attempt 1, commit
`622cdfeb03d474521e17b5d8b5a697dc5e789dba`), downloaded with
`gh run download 52889289214 -R derio-net/super-fr`. `scripts/split_check.py check` passed
on the full files before the cut (37340 tests, 10 shards).

- `run-52889289214/durations-shard-<n>/shard-durations.json` — the shard's slowest test and
  two others, with their real node ids and figures. The directory layout is the one
  `actions/download-artifact` gives `split-check` (`shards/durations-shard-*/shard-durations.json`).
- `run-52889289214/collected/collected.txt` — the lines of the run's `collected` artifact that
  name those 30 tests, in their order, and a summary line with their count.
- `test_durations.json` — the same ids, as far as they are in the committed `.test_durations`
  at that commit, with its figures: the fallback a plan uses when nothing is stored.
