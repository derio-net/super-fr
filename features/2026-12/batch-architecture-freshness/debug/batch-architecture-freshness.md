<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-architecture-freshness--batch-architecture-freshness

<!-- fr:journal kind=repro scope=debug id=replay created=2026-12-20T15:11:04+00:00 -->
### replay · repro · Published pipeline reports 36 of 57 pinned; fixed facts rebuild to 6 of 234

State 3129b9c2050c, facts.json SHA256 465175177ac0732fc36e7de34110f20c3a9daa18a41efa6831da9505c1dafaed. On a private copy run python -IS authored-src/pipeline.py; 30 pins drop and architecture/pipeline.html changes from 4d1e239c5a69 to 027d51ac7d8a.

<!-- fr:journal kind=hypothesis scope=debug id=compare created=2026-12-20T15:11:20+00:00 -->
### compare · hypothesis · The authored output was retained across facts changes

The reviewed builder filters pins to open issue numbers and lists dropped numbers. The state sync transports source and fragment as separate files; no freshness comparison against fixed facts was found.

<!-- fr:journal kind=root-cause scope=debug id=stale created=2026-12-20T15:11:38+00:00 -->
### stale · root-cause · No check ties the stored pipeline fragment to a reproducible build of its inputs

The existing generator correctly excludes 30 no-longer-open pins. Its output can remain stale unnoticed because it is consumed as authored HTML without comparing it to a rebuild.
