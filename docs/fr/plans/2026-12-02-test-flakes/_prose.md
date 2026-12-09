# Test flakes — gc status takes no index lock, bash by path, a moving clock

One agentic phase for batch `test-flakes` (super-fr#1719, #1636, #1791), spec
`2026-12-02-test-flakes-design.md`.

- **R4 (#1791)** first, as the smoke: the smallest change, a test that must now see a re-stamp.
- **R3 (#1636)**: resolve bash before narrowing PATH.
- **R1 (#1719)**: the only product change — `--no-optional-locks` on the three `git status`
  reads the gc sweep reaches, proven by argv tests and one real-git test with a control step.
- **R2 (#1719)**: the scenario fails at the add that left work uncommitted, not three commands later.

Every RED step proves its test bites (a temporary mutation, a control assertion) before GREEN.
The repo declares `tests: ci`: the phase runs the fast tier last and returns `tests_log: none`.
