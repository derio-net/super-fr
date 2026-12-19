<!-- fr:journal-schema=6 -->
# Journal: 2026-12-never-started-git-dates--never-started-git-dates

<!-- fr:journal kind=hypothesis scope=debug id=timing created=2026-12-19T16:00:30+00:00 -->
### timing · hypothesis · Adoption can predate the conversion

The placement write uses product time T. Conversion stamps its merge newest + 1. If adoption falls back to the same wall-clock second T, the first effective(at) should refuse the original freeze.

<!-- fr:journal kind=repro scope=debug id=same-second created=2026-12-19T16:00:55+00:00 -->
### same-second · repro · Same-second adoption fails at the first effective(at)

On 3a35ae9fd2f7 run tests/unit/test_never_started.py::test_a_branch_starts_it_after_the_conversion_and_its_rows_stay_merged with a pytest collection hook wrapping Shop.fr: before dispatch, setdefault GIT_COMMITTER_DATE to @<origin/main %ct> +0000. Product 1797696037, conversion 1797696038, adoption tip 1797696037: line 157 raised FoldError, placement history cannot establish the original freeze.

<!-- fr:journal kind=root-cause scope=debug id=clock created=2026-12-19T16:01:06+00:00 -->
### clock · root-cause · The fixture left the adoption and amendment on wall time

After quiet.write at the product merge time, the fixture unset GIT_COMMITTER_DATE. Conversion creates a merge one second after the newest write. A fast adoption can then appear at the original cutoff despite descending from that later merge. RefHistory.intact_freeze correctly rejects that ancestry. Part of #1934.

<!-- fr:journal kind=finding scope=debug id=ordered-dates created=2026-12-19T16:02:16+00:00 state=fixed -->
### ordered-dates · finding [fixed] · Date adoption and amendment from the converted commit

Only tests/unit/test_never_started.py changes. The test reads the conversion commit time (%ct), then sets GIT_COMMITTER_DATE one second later for adoption and two seconds later for the amendment. The same forced fallback passed. All 17 focused cases passed, including both recorded variants of backdated adoption and the backdated retirement. No freeze check or assertion changed.

<!-- fr:journal kind=review scope=debug id=date-order-review created=2026-12-19T16:04:23+00:00 -->
### date-order-review · review · Independent review of the fixture timing change

DateOrderReview reviewed 041feadcab83. No findings. The fixture dates adoption and amendment one and two seconds after the actual conversion commit, independent of elapsed time. All assertions and production backdating protections remain intact.

```review-findings
none
```
