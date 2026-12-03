<!-- fr:journal-schema=5 -->
# Journal: 2026-12-02-consumer-ci-pin

<!-- fr:journal kind=discovery scope=spec id=brief-1910 created=2026-12-02T12:22:20+00:00 input=true -->
### brief-1910 · discovery · Operator brief: batch consumer-ci-pin (super-fr#1910)

Batch `consumer-ci-pin` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Consumer CI pins the latest stable fr and existing pipelines migrate to it.

super-fr#1910 — Consumer CI installs fr from main (an RC): pin to the latest stable
release and migrate existing pipelines. Consumer pipelines scaffolded before the pin still
install `fr` from `@main` (an RC today), and `acceptance/pin.py` `tag_for_version` pins the
scaffolding fr's own version, RCs included (`9.1.0rc12` -> `v9.1.0-rc.12`). A rule
tightened on main turned consumer gates red for ten days. Fix: pin to the latest stable
tag, migrate existing pipelines (GitHub, Gitea, GitLab), and let `fr acceptance check`
report an unpinned or RC pin. Wave 29, its own batch; super-fr's own CI stays on main.

Issue body (summary): pipelines scaffolded before #1308 still carry
`uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"`
and no `fetch-depth: 0`; observed 2026-12-02 in at least six consumer repos running fr
9.1.0rc12 while the latest stable tag was v9.0.0 (consumer repos unnamed here). Expected:
consumer CI installs the latest stable fr, never an RC, never main; the fix reaches existing
consumers through a migration; super-fr's own CI stays on main. Suggested scope: stable pin
even when the running fr is an RC; an `fr migrate artifacts` migration for GitHub, Gitea and
GitLab that also brings `fetch-depth: 0`; `fr acceptance check` reports an unpinned or RC
pin; a stable release that tightens a rule ships its migration. Not in scope: the three
content rules themselves.

<!-- fr:journal kind=decision scope=spec id=q1-pin-follows-writer created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q1-pin-follows-writer · decision · Pin target: follow the writer (RC included)

Question 1. Operator asked what happens when an RC fr installed on the host writes a
consumer repo's artifacts while CI pins an older stable: an older fr refuses an artifact
stamped newer than it knows (spec 1 -> 3 and acceptance-fragment 2 -> 3 since v9.0.0), so a
stable pin below an RC writer turns CI red. Answer: "Follow the writer" — pin the release of
the fr that last scaffolded or migrated the repo, an RC tag when that fr is an RC; a newer
fr moves the pin forward, never backward; `@main` is always migrated away. This overrides
the issue's "never an RC".

<!-- fr:journal kind=decision scope=spec id=q2-targeted-rewrite created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q2-targeted-rewrite · decision · Migration: targeted line rewrite, all three CI types

Question 2. Answer: a content-stamped artifact kind over the three scaffold paths; replace
only the fr install line and add `fetch-depth: 0` / `GIT_DEPTH: "0"` when missing; works on
GitLab's shared .gitlab-ci.yml; other bytes kept. Not a full re-render via --refresh-ci.

<!-- fr:journal kind=decision scope=spec id=q3-check-error created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q3-check-error · decision · `fr acceptance check`: an unpinned pipeline is an error; super-fr's own CI stays as is

Question 3. Answer: error, naming the file and `fr migrate artifacts --yes`; a pin merely
older than the running fr stays the R10 warning. The operator added: "what about super-fr's
ci? It's reasonable to stay at @main, isn't it?" — answered: super-fr's pipelines install
`./packages/fr` (the checkout), not a super-fr git URL, so they are never of the kind and
keep running the code under test; the spec states it as R8.

<!-- fr:journal kind=decision scope=spec id=q4-offline-refuses created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q4-offline-refuses · decision · A failed tag read refuses like any migration

Question 4. Answer: "Refuse like any migration" — when the migration or the pin repair
cannot read the release commit (offline, tag not pushed), the file stays byte-identical and
the gate refuses the command with its usual lines, naming FR_SKIP_MIGRATION=1.

<!-- fr:journal kind=decision scope=spec id=q5-candidate-plus-live created=2026-12-02T12:22:20+00:00 decided_by=operator -->
### q5-candidate-plus-live · decision · Verification: candidate walk pre-merge, post-merge live walk, gate tester

Question 5. Answer: CI tests plus a `candidate` walk scenario (fixture consumer with an old
@main pipeline, a local bare repo for super-fr's tags, migrate then check); one post-merge
Test Plan row walking a real consumer repo after the next release; run gate tester.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The pin repair makes every consumer repo stale on every fr upgrade (every RC too), and the spec never weighs what that does

Spec section Design, 'The repair (R5, R6)'; runner.py:407-429 (is_stale is true when any repair applies); trigger.py:531-542, 566-567, 625-636, 822-830 (dry-run, refuse-row, default-branch and failed-migration refusals). Once a repair moves the pin forward inside the gate, every installed release or RC marks every consumer repo stale. Every fr command in a base clone on the default branch, in a dry run, in a daemon checkout or offline is then refused until a repin PR merges, and every branch picks up an unrelated migrate commit.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Every repin commit edits .github/workflows/*, and GitHub refuses that push from a token without workflow permission

SCAFFOLD_PATHS (ci.py:31-35). GitHub refuses a push that changes a workflow file unless the token has the workflow scope (OAuth) or workflows permission (app). The spec does not say what happens then.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R7's check error can only be reached under FR_SKIP_MIGRATION=1, so CI stays green on an @main pipeline

trigger.py:561-565 and 674-753: in CI the gate migrates in place before the check runs, so the check reads version 2 and passes. This is the reverse of decision q3.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The Design shape puts the stamp, owns and validate helpers in the module that registers the migrations, which is a circular import

registry.py builds ARTIFACT_KINDS at import time, and runner imports registry (runner.py:60).

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The spec does not say how a kind declares three fixed paths, and the only existing multi-path field means something else

registry.py:100-101, 128-136, 819-833. `locators` is documented as a moved kind's history.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The candidate scenario q5 asked for is linked to no Verification row, and R2-R4, R6 and R10 have no row

Decision q5; Verification rows; tests/scenarios/_common.sh:15 exports FR_SKIP_MIGRATION=1 and CI=true.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · A pipeline file the migration cannot edit blocks every fr command in that repo indefinitely

R2 owned any file at the three paths holding a super-fr line; a FailedAction counts as stale (runner.py:413-425).

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R3's GitLab rule misses where the scaffold puts the install line and ignores a global GIT_DEPTH

scaffold.py:275-291 installs fr under before_script.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · With mixed pins, R5 rewrites a newer pin backward

The draft's repair fn replaced every pinned line once any one of them was older.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The stale-pin warning still tells users to run --refresh-ci, while the explainer will say a different command moves the pin

pin.py:142-145.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-02T12:30:53+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · The kind's validate never sees a version-1 file

validate.py:183-197 reports a stale stamp and returns before kind.validate is called.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-02T12:30:53+00:00 -->
### spec-review-1 · review · independent spec review: 11 findings (s1-s11), all in scope, all fixed in the spec

Dispatched fr-spec-reviewer (read-only) over the spec, its journal and the repo settings. It raised s1-s11, all tagged in scope; each was fixed in the spec (see the resolutions). Suggested lenses: errors, tests.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-02T12:30:53+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · a network-dependent refusal path runs at fr run start and in the gate's one-time migration of consumer repos

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-02T12:30:53+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · the check and the gate interact (R8), and the suite disables the gate by default

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The pin repair makes every consumer repo stale on every fr upgrade (every RC too), and the spec never weighs what that does

Fixed: the forward move is no longer a gate repair. `repin` (R5) runs at `fr run start` as the run branch's first commit, and on demand through `fr acceptance repin` (R6). Only the one-time 1 -> 2 move goes through the gate. 'When the pin moves' records why, and Out of scope records the cross-upgrade one-line conflict.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Every repin commit edits .github/workflows/*, and GitHub refuses that push from a token without workflow permission

Fixed: R11 makes `fr push` recognise git's refusal (`refusing to allow` ... `workflow`) and name the fix (`gh auth refresh -s workflow`). The Design states that Gitea and GitLab have no such rule.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R7's check error can only be reached under FR_SKIP_MIGRATION=1, so CI stays green on an @main pipeline

Fixed: R8 reads the committed blob at HEAD, so the in-place CI migration cannot hide the error, and its tests run with the gate on. The Design states the consequence: every @main consumer's check fails, naming the fix, until its migration merges.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The Design shape puts the stamp, owns and validate helpers in the module that registers the migrations, which is a circular import

Fixed: owns and read_stamp live in registry.py (as the agents kind's do), validate lives in fr.artifacts.structure, and consumer_pipeline.py holds only the migration.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The spec does not say how a kind declares three fixed paths, and the only existing multi-path field means something else

Fixed: the kind lists its three paths in `locators`, which only iter_paths_of reads (registry.py:819). Its docstring is widened to 'every path the kind is globbed at'. The stamp is read from content, not location_stamp, and `roots` is the product root.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The candidate scenario q5 asked for is linked to no Verification row, and R2-R4, R6 and R10 have no row

Fixed: consumer-pipeline-migrates is listed as `candidate` with the scenario and covers R2-R4 and R7. Each requirement now maps to a row, except the explainer, which is checked by fr docs check and the docs-accuracy lens (stated). The scenario unsets FR_SKIP_MIGRATION and runs `fr migrate artifacts --yes`, then commits.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: A pipeline file the migration cannot edit blocks every fr command in that repo indefinitely

Fixed: R2 narrows ownership to files fr scaffolded (the `name: acceptance-report` header, or GitLab's top-level `acceptance-report:` job), the test refresh_ci already uses. R4 accepts the hold for an unplaceable layout explicitly, like any failed migration, and names the two ways out (edit the step into block form, or --refresh-ci).

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R3's GitLab rule misses where the scaffold puts the install line and ignores a global GIT_DEPTH

Fixed: R3 says 'every job whose block holds a super-fr install line' and accepts GIT_DEPTH '0' in either the job's own variables: or the file's top-level variables:.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: With mixed pins, R5 rewrites a newer pin backward

Fixed: R5 rewrites only the lines whose own tag is older; equal, newer and unparseable tags stay byte-identical.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The stale-pin warning still tells users to run --refresh-ci, while the explainer will say a different command moves the pin

Fixed: R8 changes the warning's remedy to `fr acceptance repin`, and 'What does not change' now says stale_pin_warning changes only its remedy.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-02T12:30:53+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: The kind's validate never sees a version-1 file

Fixed: the Design says validate checks version-2 structure only (every install line matches PIN_RE, with a v tag).

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-02T12:30:55+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  acceptance-check-flags-unpinned-pipeline: none
  consumer-pipeline-live: tester
  consumer-pipeline-migrates: tester
  consumer-pipeline-pin-follows-writer: none
  own-ci-not-consumer-pipeline: none
  push-names-workflow-permission: none
  scaffold-renders-current-pipeline: none
row_kinds:
  acceptance-check-flags-unpinned-pipeline: none
  consumer-pipeline-live: live
  consumer-pipeline-migrates: candidate
  consumer-pipeline-pin-follows-writer: none
  own-ci-not-consumer-pipeline: none
  push-names-workflow-permission: none
  scaffold-renders-current-pipeline: none
run_gate: tester
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-02-consumer-ci-pin-p2 created=2026-12-02T12:33:20+00:00 -->
### phase-split-2026-12-02-consumer-ci-pin-p2 · decision · ask: the pin follows the writer (R1, R5-R7) is its own reviewable ask, at standard tier, after the kind exists

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-02-consumer-ci-pin-p1 created=2026-12-02T12:33:22+00:00 -->
### tier-2026-12-02-consumer-ci-pin-p1 · decision · hard: phase 1 adds a schema migration the CLI-entry gate runs before every fr command in consumer repos; a wrong stamp or edit blocks or corrupts their pipelines
