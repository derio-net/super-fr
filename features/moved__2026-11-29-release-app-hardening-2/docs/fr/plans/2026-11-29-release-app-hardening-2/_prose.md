# Release app hardening, round two — plan

Three agentic phases, one per independently reviewable ask of the spec:

1. **Queue trust (R1–R3, #1604)** — the skeleton. A pure `label_trust` module decides whether
   the account that added a trust label, or wrote a marker, holds write permission; two new
   forge reads feed it; the settle functions consult it only where they would record
   something new. `hard`: it changes the approval gate every queue landing relies on.
2. **Contained version commands (R4–R6, #1607)** — `run_contained` and `_run_version` give
   `version.set`/`relock` the mirrors' containment, with an `ast` tripwire.
3. **Release guard, header tests, setup confirm (R7–R11, #1611 #1610 #1612)** — one phase for
   the release workflow and its setup script, which share one test file family and one docs
   page.

No manual phase: the only operator work is the post-merge Test Plan (row `release-guard-live`).
No member issue is a phase tracking issue.
