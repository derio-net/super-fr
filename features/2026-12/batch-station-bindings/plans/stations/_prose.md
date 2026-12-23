# Stations, host bindings and `fr hosts check`

One agentic phase. The two files, the guarded read and the check are one reviewable ask: neither
file has a reader without the other, and the check is the only thing that uses them.

Order: the pure models and the shipped file; the guarded read, the one part a mistake makes
unsafe; runner facts and the pure check; the command; scenarios and the page.

`ConfigSpace.text` comes from PR #2196 (#2010). The operator chose to write this now and merge
`main` once that PR has landed, before deliver; the branch never carries its commits.

Not touched: `fr/isolation`, `fr/triage`, the merge queue. S4-C adds `capacity` to the same
`hosts` command group; whichever lands second merges `commands/hosts_cmd.py`.

The container VM has 2 CPUs and 2 GiB: `-n 2` at most, one pytest at a time. The suite evidence
is CI (`tests: ci`).
