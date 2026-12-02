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

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A consumer pipeline pins the release of the fr that scaffolded or last migrated it: the running fr's own release tag, an RC tag when that fr is an RC (`tag_for_version`, unchanged). |
| R2 | A new registered artifact kind, `consumer-pipeline`, holds the files at the three scaffold paths (`fr.acceptance.ci.SCAFFOLD_PATHS`) whose text holds at least one super-fr git install line, `git+https://github.com/derio-net/super-fr[.git]@<ref>#subdirectory=packages/fr`. A file at those paths with no such line is not of the kind: it is never stamped, migrated, validated or checked. |
| R3 | The kind's version is read from the file's content, never from a written stamp key. Version 2: every super-fr install line matches `PIN_RE`, and the file has full history (GitHub and Gitea: every `actions/checkout` step sets `fetch-depth: 0`; GitLab: every job whose script holds a super-fr install line sets `GIT_DEPTH: "0"` in its `variables:`). Anything else is version 1. `current_version` is 2. |
| R4 | The 1 → 2 migration edits the file as text and changes only what R3 names. It replaces each unpinned install line with the running fr's pinned line (`FrPin.install_line()`), keeping its indentation and its YAML key or list marker. It leaves a line that already matches `PIN_RE` as it is. It adds or corrects the `fetch-depth: 0` or `GIT_DEPTH: "0"` that R3 needs. Every other byte stays the same. It works on GitLab's shared `.gitlab-ci.yml` too. If the migration cannot place an edit (for example, a checkout `with:` written in flow style), it raises, the file stays byte-identical, and the error names the file and the step. |
| R5 | A repair, `pin-follows-writer`, applies to a version-2 file that pins an fr older than the running fr, compared as versions (`packaging.version.Version`; `9.1.0rc12` < `9.1.0`). It rewrites each pinned install line to the running fr's pinned line. A pin equal to or newer than the running fr is never touched: the pin never moves backward. A tag the version parser cannot read is left alone. |
| R6 | The migration and the repair read the release commit with `fr.acceptance.pin.resolve_fr_pin`. If that read fails (no network, or the tag is not pushed yet), the artifact fails like any other migration: the file stays byte-identical, and the CLI-entry gate refuses the command with its usual lines, which name `FR_SKIP_MIGRATION=1`. The failure line names the tag that could not be read. |
| R7 | `fr acceptance check` reports an error for each `consumer-pipeline` file at version 1. The error names the file, says whether the install is unpinned or the history is shallow, and names `fr migrate artifacts --yes`. The R10 warning for a pin older than the running fr stays a warning. |
| R8 | super-fr's own pipelines are never of the kind: they install `./packages/fr`. A test holds that none of this repository's own files is a `consumer-pipeline` artifact, so its CI keeps installing the code under test. |
| R9 | Every pipeline that `fr acceptance init` and `init --refresh-ci` render reads as version 2. This holds for all three CI types and for every combination of the debt, Pages and comment jobs. |
| R10 | The `fr-acceptance` explainer says that a consumer's pipeline pins the fr that last wrote the repo, and that `fr migrate artifacts` moves an old or outdated pin. |

## Design

**The kind (R2, R3).** `consumer-pipeline` is registered in `fr.artifacts.registry` like
`agents`: three fixed paths at the product checkout's root (never the configuration space), an
`owns` predicate that keeps only files holding a super-fr git install line, and a content-read
stamp. `read_stamp` returns 1 or 2 from the content (R3). `write_version` writes nothing: it
checks that the file now reads as the target version and raises if it does not, so a migration
that left the file unfinished fails instead of looking current. `validate` reports a version-1
file the same way `fr acceptance check` does (R7). The kind is born at 2, so the runner's rule
"no schema migration for a version-1 kind" does not apply. Version 1 is the era before the pin,
recognised from content.

**The migration (R4).** This is a `SchemaMigration` 1 → 2 in a new module,
`fr.artifacts.consumer_pipeline`, imported from `fr/artifacts/__init__.py`. It works line by line
over the text. Install lines are matched by the super-fr URL. Checkout steps are found as
`uses: …actions/checkout@…` items, and their `with:` block is the lines indented under the step.
GitLab jobs are top-level keys whose block holds an install line. It builds the whole new text in
memory and resolves the pin once, before the first write. It writes once with
`write_text_atomic`. It refuses before writing when it cannot place an edit.

**The repair (R5, R6).** A `Repair` on the same kind. `applies` reads every `PIN_RE` tag in the
file and compares it with `fr.__version__`. `fn` resolves the running fr's pin and replaces the
pinned lines. The CLI-entry gate therefore moves the pin forward on the first fr command after an
upgrade, in a workspace or a terminal (committed on the branch) and in CI (in place, never
committed). In a CI that runs the pinned fr, the pin equals the running fr, so nothing is
stale.

**The check (R7).** `fr.acceptance.check` asks the kind for its version-1 files (beside the
existing `stale_pin_warning` call) and adds one error for each. In practice the gate has already
migrated before the check runs, so the error is a backstop for a run with
`FR_SKIP_MIGRATION=1` and for an fr installed before this change.

**What does not change.** `tag_for_version`, `resolve_fr_pin`, `INSTALL_LINE`, `PIN_RE`, the
scaffold templates and `--refresh-ci` stay as they are. The scaffold already writes version-2
files; R9 pins that with a test.

## Design shape

```text
packages/fr/src/fr/artifacts/
  registry.py               ~ + kind `consumer-pipeline` (3 scaffold paths, content stamp,
                              current_version 2)                                     (R2, R3)
  consumer_pipeline.py      + read_stamp / owns / validate helpers                  (R2, R3)
                            + 1 -> 2 SchemaMigration: pin unpinned lines, full history (R4)
                            + Repair pin-follows-writer: move an older pin forward   (R5, R6)
  __init__.py               ~ import consumer_pipeline (registers both)
packages/fr/src/fr/acceptance/
  check.py                  ~ + error per version-1 consumer-pipeline file           (R7)
  pin.py                    = tag_for_version / PIN_RE / INSTALL_LINE unchanged       (R1)
tests/unit/
  test_consumer_pipeline_kind.py  + stamp, owns, migration per CI type and era, repair,
                                    never backward, network failure, byte-identity    (R2-R6)
  test_acceptance_check*.py       + unpinned / shallow pipeline is an error           (R7)
  test_acceptance_scaffold_pins.py + every rendered variant reads as version 2       (R9)
  test_validate_artifacts.py      + this repo holds no consumer-pipeline artifact    (R8)
tests/scenarios/
  consumer-ci-pin.sh        + fixture consumer with an old @main shallow pipeline,
                              local bare repo for the tag; migrate, check green       (R4, R7)
docs/explainers/fr-acceptance.md ~ the pin follows the writer; migrate moves it      (R10)

flow, per fr command in a consumer repo (CLI-entry gate):
  pipeline @main or shallow  --v1-->  migrate 1->2 --> pinned to running fr, full history
  pinned vOLD < running fr   --repair-> re-pinned to running fr
  pinned >= running fr       --------> untouched (never backward)
  ls-remote fails            --------> file unchanged, command refused (FR_SKIP_MIGRATION=1)
```

## Verification

strategy: candidate
gate: tester
settle.conflicts: report — batch consumer-ci-pin: the wave driver owns this PR's mergeability
settle.ci: report — batch consumer-ci-pin: the wave driver owns this PR's CI

- consumer-pipeline-pin-follows-writer: none — (R1, R5) CI unit tests drive the repair with a stubbed tag read: an older pin moves forward, an equal or newer one is untouched
- acceptance-check-flags-unpinned-pipeline: none — (R7) CI unit tests run the check over an unpinned and a shallow pipeline
- own-ci-not-consumer-pipeline: none — (R8) a CI test lists this repository's artifacts and finds no consumer-pipeline file
- scaffold-renders-current-pipeline: none — (R9) CI tests render every scaffold variant and read its version
- consumer-pipeline-live: live — (R1, R4, R5) only a released fr, installed in a real consumer repo's pipeline, shows that pipeline migrated and green on its CI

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
- A policy that a stable release which tightens a rule ships a migration for it. The repo's
  artifact-versioning rule already requires a migration for every shape change. A content rule
  with no shape change is its own decision.
- super-fr's own CI, which keeps installing its checkout (R8).
- Rewriting a whole pipeline to the current scaffold. `fr acceptance init --refresh-ci` stays the
  way to do that.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-02-consumer-ci-pin | `derio-net/super-fr` | `2026-12-02-consumer-ci-pin` | — |
