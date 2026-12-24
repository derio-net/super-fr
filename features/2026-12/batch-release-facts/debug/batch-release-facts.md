<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-release-facts--batch-release-facts

<!-- fr:journal kind=repro scope=debug id=repro-2085 created=2026-12-24T20:40:34+00:00 -->
### repro-2085 · repro · A squash merged by the forge without (#N) is absent from the driver's release facts

`logged_prs` (packages/fr/src/fr/triage/release_facts.py) keeps a first-parent commit only when its subject matches `(#N)` or `Merge pull request #N`; any other commit is skipped and sets no `unknown`. GitHub's `commits/<sha>/pulls` names the PR for each of 14 recent first-parent commits checked, and none for release commits.
