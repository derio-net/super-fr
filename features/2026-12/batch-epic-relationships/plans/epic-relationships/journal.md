<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-epic-relationships--epic-relationships

<!-- fr:journal kind=decision scope=plan id=links-closed-chart-refused created=2026-12-30T00:00:44+00:00 phase=1 -->
### links-closed-chart-refused · decision · `fr epic links <slug>` of a closed chart exits 2 (phase 1)

The plan lists "exit 2 for an unknown slug, a closed chart". `links` shows live charts
(R6: "one chart or all live ones"); a closed chart is reached as a target from the live
charts that name it. The refusal says so.

<!-- fr:journal kind=decision scope=plan id=links-within-group created=2026-12-30T00:00:44+00:00 phase=1 -->
### links-within-group · decision · One chart's view shows its same-chart Needs as a group of their own (phase 1)

R6 puts same-chart `Needs` in the JSON contract, and "with a slug, charts and links are
those the text shows". The text therefore has a `needs within the chart` group, so the
one-chart JSON carries them too and the two never disagree.

<!-- fr:journal kind=decision scope=plan id=malformed-binding-holds-every-child created=2026-12-30T00:00:44+00:00 phase=1 -->
### malformed-binding-holds-every-child · decision · A binding row whose From is not one child holds every child of its chart (phase 1)

Intake runs no validator, and unknown is never satisfied. A binding row whose ends are not
two children (From empty or not S<n>, To not epic:<slug>#S<n>, or a To that does not parse)
gives a reason for every child it may concern: the named child, or every child when From
names none. A Decision cell on a row whose Kind is neither part-of nor related binds.

<!-- fr:journal kind=decision scope=plan id=own-chart-from-path created=2026-12-30T00:00:44+00:00 phase=1 -->
### own-chart-from-path · decision · The validator takes a chart's own slug from its file path (phase 1)

"A link to its own chart" is a file-alone rule, and the file names no slug. The validator
reads it from the path: `<slug>/epic.md` in an epic root, `<slug>.md` elsewhere (repo
layout, the save copy). `fr epic save` checks a scratch `<slug>.md` holding the raised text.

<!-- fr:journal kind=discovery scope=plan id=stamp-one-charts-are-stale created=2026-12-30T00:00:44+00:00 phase=1 -->
### stamp-one-charts-are-stale · discovery · With epic at 2, every chart at 1 is stale: previews refuse over it under repo (phase 1)

Under `repo` a chart at 1 is now a stale artifact of the checkout, so `fr epic render` and
`fr epic links` refuse over it until it is migrated, and a CI-context `publish --yes`
migrates it in place and then refuses the dirty chart. One test that meant only the plan
to be stale now writes its chart at 2. The scenario epics.sh already migrates before
validating. This repo's charts on the `fr` branch stay at 1 (stale, migratable).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-30T00:00:44+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

The green step already used ready.delivered as the only delivery rule and one _graph for both cycle checks; nothing was left to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-30T00:00:44+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Both readers were written against charts_from from the start (checkout_charts in check.py, Landed.charts in intake.py); nothing was left to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-30T00:00:44+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

lines() and document() were written over the one View that view() returns; nothing was left to fold.
