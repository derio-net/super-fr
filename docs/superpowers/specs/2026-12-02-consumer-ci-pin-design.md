---
fr_schema: 3
---
# Consumer CI pins the fr that wrote the repo, and old pipelines migrate to it

## Background

Batch `consumer-ci-pin` (super-fr#1910). A consumer repo's acceptance pipeline, scaffolded by
`fr acceptance init`, installs fr in CI and runs `fr acceptance check`. Since spec
`2026-11-18-consumer-delivery` R9 and R10 (#1308), a new scaffold pins the install to a release
commit, in the one format `fr.acceptance.pin` owns:

```text
uv tool install "git+https://github.com/derio-net/super-fr@<40-hex sha>#subdirectory=packages/fr"  # v<tag>
```

`PIN_RE` (`packages/fr/src/fr/acceptance/pin.py`) reads that line back, and `stale_pin_warning`
warns from `fr acceptance check` when the pin is older than the running fr.

Pipelines scaffolded before that change were never migrated. Every scaffold before #1548
(commit 66e02916d) wrote the same unpinned line for all three CI types:

```text
uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"
```

Scaffolds before #1408 (commit 6981145dc) also checked out shallow: GitHub and Gitea's
`actions/checkout` step had no `fetch-depth: 0`, and the GitLab `acceptance-report:` job had no
`GIT_DEPTH: "0"`. Today `fr acceptance check` needs the default branch's full history to order
acceptance amendments, so a shallow checkout is refused.

Observed 2026-12-02 (from the issue): such pipelines in at least six consumer repos ran fr
9.1.0rc12 from `main`, while the latest stable tag was `v9.0.0`. One consumer's matrix check was
red on its default branch for ten days, because rules tightened on `main` reached it with no
migration in the repo.

**Why the pin follows the writer.** The issue asked for "the latest stable release, never an RC".
The question round showed a second failure in the other direction. An fr refuses an artifact
stamped newer than it knows (`fr validate artifacts` fails a newer stamp, and the models are
`extra="forbid"`). Since `v9.0.0` the `spec` kind moved from 1 to 3, `acceptance-fragment` from 2
to 3, and `record`, `run` and `agents` moved too. So the operator's agents, running an installed
9.1.0 RC in a consumer repo, write a spec that a CI pinned to `v9.0.0` refuses. CI is safe only
when it runs the same fr as the newest fr that wrote the repo's artifacts. `@main` breaks that by
running ahead of the writer. "Newest stable" breaks it by falling behind an RC writer. The
operator chose: **the pin follows the writer**, RC included. That is today's `tag_for_version`,
which this spec keeps.

**super-fr's own CI.** super-fr's pipelines install the checkout itself
(`uv tool install ./packages/fr`, `.github/workflows/acceptance-report.yml`), not a
`git+…super-fr@…` URL. They stay that way.


**When the pin moves (spec review s1).** A first draft moved the pin inside the CLI-entry gate on
every upgrade, as a repair. Every RC the operator installs would then make every consumer repo
stale. The gate refuses on the default branch, in a dry run, in a daemon checkout and offline, so
every fr command in a consumer's base clone would be refused until a repin PR merged. So the pin
moves where the writer's work starts instead. That is `fr run start`, whose branch carries the
artifacts that writer stamps, or an explicit `fr acceptance repin`. The one-time move away from
`@main` is a shape change of a new artifact kind, and it goes through the gate like any other.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A consumer pipeline pins the release of the fr that scaffolded or last moved it: the running fr's own release tag, an RC tag when that fr is an RC (`tag_for_version`, unchanged). |
| R2 | A new registered artifact kind, `consumer-pipeline`, holds the pipelines fr scaffolded at the three scaffold paths (`fr.acceptance.ci.SCAFFOLD_PATHS`). A GitHub or Gitea file belongs to it when it has the `name: acceptance-report` header and a super-fr git install line, `git+https://github.com/derio-net/super-fr[.git]@<ref>#subdirectory=packages/fr`. A GitLab file belongs to it when it has a top-level `acceptance-report:` job and such a line. Any other file at those paths is not of the kind: it is never stamped, migrated, validated or checked. |
| R3 | The kind's version is read from the file's content, never from a written stamp key. Version 2: every super-fr install line matches `PIN_RE`, and the file has full history. For GitHub and Gitea, full history means every `actions/checkout` step sets `fetch-depth: 0`. For GitLab, it means every job whose block holds a super-fr install line sets `GIT_DEPTH: "0"`, either in the job's own `variables:` or in the file's top-level `variables:`. Anything else is version 1. `current_version` is 2. |
| R4 | The 1 → 2 migration edits the file as text and changes only what R3 names. It replaces each unpinned install line with the running fr's pinned line (`FrPin.install_line()`), keeping the line's indentation and its YAML key or list marker. It leaves a line that already matches `PIN_RE` as it is. It adds or corrects the `fetch-depth: 0` or the job-level `GIT_DEPTH: "0"` that R3 needs. Every other byte stays the same, and this includes GitLab's shared `.gitlab-ci.yml`. When the migration cannot place an edit (for example, a checkout `with:` written in flow style), it raises and the file stays byte-identical. Like any failed migration, this holds the CLI-entry gate. The error names the file, the step, and the two ways out: edit the step by hand into the scaffold's block form, or run `fr acceptance init --refresh-ci`. |
| R5 | `fr.acceptance.pin` gains a forward move, `repin`. For each `consumer-pipeline` file at version 2, it rewrites each install line whose own tag is older than the running fr (compared with `packaging.version.Version`, so `9.1.0rc12` < `9.1.0`) to the running fr's pinned line. Lines whose tag is equal or newer, and tags the parser cannot read, stay byte-identical. The pin never moves backward. `repin` is not part of the CLI-entry gate. |
| R6 | `fr run start` calls `repin` in the new workspace before it writes the run, and commits any change as its own commit on the run's branch, `chore(fr): repin consumer pipeline to <tag>`. `fr acceptance repin` runs the same move on demand and commits it like `fr acceptance init` does; on the default branch it writes the file and reports that it did not commit. A repo with no `consumer-pipeline` file is unchanged and silent. |
| R7 | The migration (R4) and `repin` (R5, R6) read the release commit with `fr.acceptance.pin.resolve_fr_pin`. When that read fails (no network, or the tag is not pushed yet), nothing is written. The migration fails like any other migration: the gate refuses with its usual lines, which name `FR_SKIP_MIGRATION=1`. `fr run start` refuses before it creates the workspace, naming the tag, and `FR_SKIP_MIGRATION=1` skips the repin there. `fr acceptance repin` exits 2, naming the tag. |
| R8 | `fr acceptance check` reports an error for each `consumer-pipeline` file whose committed content (the blob at `HEAD`, or the working tree when there is no `HEAD` or the file is untracked) is version 1. The gate's in-place migration in CI therefore does not hide it. The error names the file, says whether the install is unpinned or the history is shallow, and names `fr migrate artifacts --yes`. A pin older than the running fr stays a warning (consumer-delivery R10), and that warning now names `fr acceptance repin`. |
| R9 | super-fr's own pipelines are never of the kind, because they install `./packages/fr`. A test holds that none of this repository's own files is a `consumer-pipeline` artifact, so its CI keeps installing the code under test. |
| R10 | Every pipeline that `fr acceptance init` and `init --refresh-ci` render reads as version 2, for all three CI types and every combination of the debt, Pages and comment jobs. |
| R11 | When GitHub refuses a push because the credential may not create or update workflow files (git's error holds `refusing to allow` and `workflow`), `fr push` says that the branch changes a workflow file. It names the fix: a credential with workflow permission, for example `gh auth refresh -s workflow`. |
| R12 | The `fr-acceptance` explainer says that a consumer's pipeline pins the fr that last wrote the repo, that `fr run start` and `fr acceptance repin` move the pin forward, and that `fr migrate artifacts` moves an `@main` pipeline. |

## Design

**The kind (R2, R3).** `consumer-pipeline` is registered in `fr.artifacts.registry`. Its three
paths go in `locators`, which only `iter_paths_of` reads (`registry.py` line 819). Their docstring
is widened from "a moved kind's history" to "every path the kind is globbed at", so the field no
longer means only a move. The stamp is read from content and is not `location_stamp`, so position
in the tuple means nothing. `roots` returns the product checkout's root only, never the
configuration space. `owns` and `read_stamp` live in `registry.py`, as the `agents` kind's do, and
`validate` lives in `fr.artifacts.structure`. This avoids a cycle: `fr.artifacts.runner` imports
`registry`. `write_version` writes nothing. It reads the file back and raises unless it now reads
as the target version, so an unfinished migration fails instead of looking current. Because a
stale artifact is reported before `validate` runs (`validate.py` lines 183-197), `validate` checks
version-2 structure only: every super-fr install line matches `PIN_RE`, and its tag starts with
`v`. The kind is born at 2. The runner's rule that a version-1 kind registers no migration does not
apply, because version 1 is the pre-pin era, recognised from content.

**The migration (R4).** This is a `SchemaMigration` from 1 to 2 in a new module,
`fr.artifacts.consumer_pipeline`, imported from `fr/artifacts/__init__.py`. It works line by line.
Install lines are matched by the super-fr URL. Checkout steps are `uses: …actions/checkout@…` list
items, and their `with:` block is the set of lines indented under the item. GitLab jobs are
top-level keys whose block holds an install line; a job's `variables:` is inserted after its
`stage:`/`image:` lines, where the scaffold puts it. The migration resolves the pin once, builds
the new text in memory, refuses before writing when it cannot place an edit, and writes once with
`write_text_atomic`.

**The forward move (R5-R7).** `repin(root, *, ls_remote)` lives in `fr.acceptance.pin`, beside the
format it edits. It returns the files it changed, and it resolves the pin only when some line is
older. `fr run start` calls it after the workspace exists and before the run file is written, so
the repin commit comes before `chore(fr): run … start`. A read failure is checked before the
workspace is created: start first asks whether any line is older, and if one is, it resolves the
pin before `fr isolation up`. The command is `fr acceptance repin` in
`commands/acceptance_cmd.py`.

**The check (R8).** `fr.acceptance.check` reads each kind file's `HEAD` blob through git, decides
its version with the kind's `read_stamp` logic over that text, and adds one error per version-1
file, beside the existing `stale_pin_warning` call. **Consequence, stated:** when this merges,
every consumer whose pipeline still installs `@main` runs this fr in CI. Its acceptance check then
fails, naming the fix, until its migration commit merges. That is the error the operator chose
(decision q3-check-error). It also turns red pipelines that are already failing for the reasons
#1910 lists into a red one that says what to do.

**Pushing a workflow edit (R11).** The migration and the repin both commit a change under
`.github/workflows/` or `.gitea/workflows/`. GitHub refuses that push from an OAuth token without
the `workflow` scope, or from an app token without workflows permission. `fr push` already
surfaces git's stderr. R11 adds a line that names the cause and the fix. Gitea and GitLab have no
such rule.

**What does not change.** `tag_for_version`, `resolve_fr_pin`, `INSTALL_LINE`, `PIN_RE`, the
scaffold templates and `--refresh-ci` stay as they are. `stale_pin_warning` changes only its
remedy. The scaffold already writes version-2 files, and R10 pins that with a test.

## Design shape

```text
packages/fr/src/fr/artifacts/
  registry.py               ~ + kind `consumer-pipeline`: locators = 3 scaffold paths, roots =
                              product root, content read_stamp + owns, current_version 2;
                              `locators` docstring widened                           (R2, R3)
  structure.py              ~ + validate_consumer_pipeline (version-2 structure)     (R3)
  consumer_pipeline.py      + 1 -> 2 SchemaMigration: pin unpinned lines, full history (R4, R7)
  __init__.py               ~ import consumer_pipeline
packages/fr/src/fr/acceptance/
  pin.py                    ~ + repin(root): move older pins forward, never backward  (R5, R7)
                            ~ stale_pin_warning remedy -> `fr acceptance repin`       (R8)
  check.py                  ~ + error per version-1 consumer-pipeline file at HEAD    (R8)
packages/fr/src/fr/commands/
  acceptance_cmd.py         ~ + `fr acceptance repin`                                 (R6)
  run_cmd.py / fr/run/...   ~ `fr run start` repins before writing the run            (R6, R7)
  push_cmd.py               ~ workflow-permission refusal named with its fix          (R11)
tests/unit/                 + kind stamp/owns/migration per CI type and era, byte identity,
                              layout refusal, mixed pins, never backward, tag-read failure,
                              check at HEAD with the gate on, start repin, push message,
                              this repo owns no consumer pipeline, every scaffold is v2
tests/scenarios/
  consumer-ci-pin.sh        + fixture consumer with an old @main shallow GitHub pipeline and a
                              local bare repo for the tag; unsets FR_SKIP_MIGRATION; check fails;
                              `fr migrate artifacts --yes`; commit; check passes        (R4, R8)
docs/explainers/fr-acceptance.md ~ the pin follows the writer; repin; migrate         (R12)

when the pipeline changes, in a consumer repo:
  any fr command, pipeline @main/shallow --gate: migrate 1->2--> pinned to running fr, full history
  fr run start, pin older than running fr --repin commit-------> pinned to running fr
  fr acceptance repin                     --same---------------> pinned to running fr
  pin >= running fr                       ---------------------> untouched (never backward)
  tag read fails                          ---------------------> nothing written; refused
```

## Verification

strategy: candidate
gate: tester
settle.conflicts: report — batch consumer-ci-pin: the wave driver owns this PR's mergeability
settle.ci: report — batch consumer-ci-pin: the wave driver owns this PR's CI

- consumer-pipeline-migrates: candidate — (R2-R4, R7) the `consumer-ci-pin.sh` scenario installs the candidate, walks an @main shallow pipeline through `fr migrate artifacts --yes`, and checks before and after; CI unit tests cover Gitea, GitLab, the layout refusal and the tag-read failure
- consumer-pipeline-pin-follows-writer: none — (R1, R5-R7) CI unit tests drive `repin`, `fr run start` and `fr acceptance repin` with a stubbed tag read: an older pin moves forward, an equal or newer one does not, mixed pins move only the older line
- acceptance-check-flags-unpinned-pipeline: none — (R8) CI unit tests run the check, with the gate on, over a committed unpinned and a committed shallow pipeline
- own-ci-not-consumer-pipeline: none — (R9) a CI test lists this repository's artifacts and finds no consumer-pipeline file
- scaffold-renders-current-pipeline: none — (R10) CI tests render every scaffold variant and read its version
- push-names-workflow-permission: none — (R11) a CI unit test feeds `fr push` git's refusal text
- consumer-pipeline-live: live — (R1, R4, R6) only a released fr, installed in a real consumer repo's pipeline, shows that pipeline migrated and green on its CI

The explainer (R12) is checked by `fr docs check` and the `docs-accuracy` lens, not by a row.

## Test Plan

1. [tester] (rows: consumer-pipeline-live) post-merge — operator-driven: after the next release
   that carries this change, run any fr command in a workspace of one consumer repo whose
   acceptance pipeline still installs fr from `@main`. The gate commits a `chore(fr): migrate`
   commit that pins the install line to that release and adds full history. Push it as a pull
   request: the acceptance pipeline goes green on that pull request.

## Out of scope

- The three content rules that turned consumers red (dotted requirement ids, derived reports,
  merged rows). They are correct; the problem was meeting them with no migration.
- Pinning "the newest stable release" or refusing an RC pin. The operator chose to follow the
  writer (R1), because a stable pin below an RC writer refuses the RC's artifacts.
- Moving the pin on every fr upgrade through the gate (see "When the pin moves").
- A policy that a stable release which tightens a rule ships a migration for it. The repo's
  artifact-versioning rule already requires a migration for every shape change. A content rule
  with no shape change is its own decision.
- Two branches started on either side of an upgrade both change the install line, so the second
  to merge conflicts on that line. The conflict is one line, and the newer pin wins.
- super-fr's own CI, which keeps installing its checkout (R9).
- Rewriting a whole pipeline to the current scaffold. `fr acceptance init --refresh-ci` stays the
  way to do that.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-02-consumer-ci-pin | `derio-net/super-fr` | `2026-12-02-consumer-ci-pin` | — |
