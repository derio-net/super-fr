<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-release-fragment-pin--fragment-pin

<!-- fr:journal kind=decision scope=plan id=fragment-reader-takes-the-head-per-call created=2026-12-27T10:11:26+00:00 phase=1 -->
### fragment-reader-takes-the-head-per-call · decision · FragmentReader(view, log) takes the PR's head on each read, not a `heads` map (phase 1)

The spec names `FragmentReader(view, heads, log)` with `now(pr)`. Every caller already
holds the PR's live `pr_view` (head_ref, head_repo), so the head is passed per read
(`head_of(view, repo)`, a fork by its owner, a fork that is gone is unread) and bound
once per PR in `approval.PrFragment`. Behaviour is the spec's.

<!-- fr:journal kind=decision scope=plan id=stealth-reads-no-fragment-digest created=2026-12-27T10:11:26+00:00 phase=1 -->
### stealth-reads-no-fragment-digest · decision · Under stealth the driver's wrapper carries no fragment reader (phase 1)

R6 is stated for quiet, and the release train runs under quiet or `repo` only, so
`_NotedPatchIds.fragments` is None for any placement other than quiet (as for `repo`).

<!-- fr:journal kind=discovery scope=plan id=fr-change-add-pushes-to-fr created=2026-12-27T10:11:26+00:00 phase=1 -->
### fr-change-add-pushes-to-fr · discovery · `fr change add` committed and pushed this run's fragment to `fr` itself (phase 1)

The brief's command for the change fragment pushes on `fr` as part of its work; that is
the only push this step made.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

before() and at() were made to share one walk (_walk) and one join check (_joined) as they were written; nothing else was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

place() is new and small; the fr call of release_forge was shared with _run_release_decide (_run_fr) in the green step itself

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the earlier reader, _commit_before and the facts' `earlier` were removed in the green step; no copy was left behind

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

pages, the change fragment and the quality gate: no code to clean; the gate's one finding (the no-push-log forges' branch_moves signature) was fixed
