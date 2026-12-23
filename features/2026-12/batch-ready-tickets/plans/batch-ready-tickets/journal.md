<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ready-tickets--batch-ready-tickets

<!-- fr:journal kind=decision scope=plan id=d-source-fields created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-source-fields · decision · TicketSource carries `published` (the placement commit, None for a checkout) and `origin` (the origin's branches) beside root, layout, head, branch and config_root (phase 1)

The plan named a sixth field `published`; the spec also needs the origin's branch list for both publication answers, so it is a seventh field. `checkout(root)` computes head and branch eagerly but an empty head still raises inside `collect`, where it raised before.

<!-- fr:journal kind=decision scope=plan id=d-missing-input-row created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-missing-input-row · decision · A missing or changed input is the decision's blocker on a row, not an Unreadable run (phase 1)

The decision already names a missing plan or input (wake `repair plan` / `repair`), so the row says why it cannot start in words; Unreadable is kept for a cursor that does not parse or names another run, an unknown workflow, a forge failure, a workspace or record that cannot be read. The scenario therefore names an unknown workflow rather than a missing plan.

<!-- fr:journal kind=decision scope=plan id=d-undecided-row created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-undecided-row · decision · A run no source can decide is a row with its cursor's step and two reasoned noes (phase 1)

A cursor only in this host's quiet fr checkout ("not published, no workspace on this host"), or a published cursor whose product branch is on no origin ("product branch not on the origin"), has no decision to project; it is listed with its cursor's step instead of being dropped.

<!-- fr:journal kind=decision scope=plan id=d-no-forge created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-no-forge · decision · With no forge (origin names no owner/name) only the merge graph judges landed (phase 1)

The listing then asks a forge that knows no squash merge; `forge_for` gives the command a ClientMergedPrs whenever the origin names a forge repository.

<!-- fr:journal kind=discovery scope=plan id=d-insteadof-expands created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-insteadof-expands · discovery · `git remote get-url` expands insteadOf, so RunSource's owner/name needs the fake ssh in the scenario and a patched origin_slug in unit tests (phase 1)

The scenario reuses `walk_github_forge` (fake ssh + stateful fake gh), which also answers the squash merge and, pointed at a missing world file, the failing forge.

<!-- fr:journal kind=finding scope=plan id=f-unreadable-paths created=2026-12-23T09:57:49+00:00 phase=1 state=open review_scope=in -->
### f-unreadable-paths · finding [open] (reviewer: in scope) · An Unreadable reason can carry a host path outside the checkout and main (e.g. the fr-config worktree in an unknown-workflow message) (phase 1)

`_Reader.refuse` strips the root and the main checkout only (`ticket_inputs.cause`). The reasons are printed locally and are not part of the exported unit, but `--json` output could carry them; also strip `~/.cache/fr/worktrees/<repo>`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a mechanical move of the reads onto TicketSource; the only duplication it made (layout per call) it removed

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

published() reuses Inputs and project unchanged; feature_dirs was later shared with the listing in T4

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the rule moved verbatim out of dispatch.py; QuietPlans now only asks it, nothing left twice

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

the command only fetches, calls listing and prints; RunSource only digests and maps rows to items

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

scenario, docs and tables only: no code to clean
