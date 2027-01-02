<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-ci-reliability

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-02T07:59:30+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: post-merge — operator-driven: after this change and one more pull request have landed through the queue, open a later CI run's `plan` job. Its notice names a queue run as the source, with that run's commit and an age, and not `.test_durations`.

Evidence: https://github.com/derio-net/super-fr/actions/runs/53242632365/job/164881389134 plan chose stored timings from successful fr-queue slot-1 run 53179367316 attempt 1, landed commit 7ac4f7d476531c5a6968a3852100051dd4934fe2, age 9 h 3 min, 39320 tests, not the committed fallback. Operator confirmed the notice.
