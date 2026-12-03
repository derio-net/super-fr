# The bookkeeping lane, narrow and bounded; a green head marked ready reuses its run

Spec: `2026-11-29-run-state-ci-cost-design.md`, amendment 2026-11-30 (R12-R15, R18-R23).

One agentic phase. The two asks (a narrow, budgeted bookkeeping selection; the `reused` lane)
share `ci_lane.py`, `ci.yml` and `docs/merge-protection.md`, and one review covers both. Tier
`hard`: it changes what the merge gate `ci-ok` trusts (R23's trust rule) and installs an audit
hook every test session runs under (R20).

The record readers to mark come from a measurement audit of the old selection (spec Design E):
25 tests in 14 modules, about 120 worker-seconds. The audit itself, live from T1, names any the
list missed as soon as that test runs; the full lane at `deliver` runs it over the whole suite.

At `deliver`, compare the PR's full-lane shard durations with main's latest full run and record
the difference in the PR (spec Design E: above 5% is a finding).
