<!-- fr:journal-schema=6 -->
# Journal: 2026-12-never-started-git-dates--never-started-git-dates

<!-- fr:journal kind=hypothesis scope=debug id=timing created=2026-12-19T16:00:30+00:00 -->
### timing · hypothesis · Adoption can predate the conversion

The placement write uses product time T. Conversion stamps its merge newest + 1. If adoption falls back to the same wall-clock second T, the first effective(at) should refuse the original freeze.

<!-- fr:journal kind=repro scope=debug id=same-second created=2026-12-19T16:00:55+00:00 -->
### same-second · repro · Same-second adoption fails at the first effective(at)

On 3a35ae9fd2f7 run tests/unit/test_never_started.py::test_a_branch_starts_it_after_the_conversion_and_its_rows_stay_merged with a pytest collection hook wrapping Shop.fr: before dispatch, setdefault GIT_COMMITTER_DATE to @<origin/main %ct> +0000. Product 1797696037, conversion 1797696038, adoption tip 1797696037: line 157 raised FoldError, placement history cannot establish the original freeze.
