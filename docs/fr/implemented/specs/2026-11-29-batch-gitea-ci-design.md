---
fr_schema: 3
---
# Gitea CI scaffold blockers

Issues: derio-net/super-fr#1690, derio-net/super-fr#1590 (triage batch `gitea-ci`).

## Background

Two defects stop the scaffolded acceptance CI on a Gitea repo.

1. **The upload step always fails** (#1690). The Gitea template of
   `fr acceptance init --with-ci` (`WORKFLOW_TEMPLATE_GITEA`,
   `packages/fr/src/fr/acceptance/scaffold.py:200-261`) ends its `matrix` job with
   "Build report" and "Upload report artifact". The upload uses
   `actions/upload-artifact`, pinned for Gitea to v4.6.2
   (`ACTION_PINS[("actions/upload-artifact", "gitea-actions")]`, `scaffold.py:619-622`).
   The v4 toolkit treats every server other than github.com as GHES and refuses:
   `@actions/artifact v2.0.0+, upload-artifact@v4+ and download-artifact@v4+ are not
   currently supported on GHES.` The `matrix` job therefore fails on every Gitea run.
   This was seen live on a throwaway Gitea 1.24 with act_runner v0.6.1. The last v3
   (v3.2.1) runs on node16, and a fork that skips the check is a third-party action
   running with the consumer's token. The job summary
   (`fr acceptance summary >> "$GITHUB_STEP_SUMMARY"`) already carries the report on
   Gitea, and Gitea gets no Pages job (`PAGES_STEP` has no Gitea entry), so nothing
   reads the built HTML. An existing Gitea file is refreshed with
   `fr acceptance init --refresh-ci` (`fr.acceptance.scaffold.refresh_ci`,
   `scaffold.py:931-977`), but it recognises a GitHub or Gitea file only by a
   `name: acceptance-report` header plus an `fr acceptance digest` or `fr debt issue` step
   (`_FR_STEP`, `scaffold.py:928`). A Gitea file scaffolded without the debt job has
   neither step, so today it is reported `foreign` and keeps the failing step.
2. **No default ref in a Gitea CI checkout** (#1590). `fr.git.remote_default_ref`
   (`packages/fr/src/fr/git.py:272-295`, work in `_default_ref_of`, `git.py:298-323`)
   knows two sources: `refs/remotes/<remote>/HEAD`, then
   `refs/remotes/<remote>/{main,master,trunk,develop}` (`WELL_KNOWN_DEFAULTS`,
   `git.py:182`). `actions/checkout` with `fetch-depth: 0` fetches every branch but
   writes no `origin/HEAD`. So on a Gitea repo whose default branch is, say, `dev`,
   neither source resolves. In CI, `fr.acceptance.amend.branch_refusals`
   (`amend.py:322-336`) then refuses: "the repo has a remote but no default ref". About
   20 callers share the resolver (`fr docs check`'s base, `fr archive`, the auto-commit
   guard in `fr.artifacts.commit._default_branch`, the PR body, lens rules). They all
   miss in the same way, or pick a stale `main` over the real default branch. The CI
   has the answer already: GitLab sets `CI_DEFAULT_BRANCH`, and the GitHub and Gitea
   Actions event payload at `$GITHUB_EVENT_PATH` carries `repository.default_branch`.
   That answer is about one repository only: the one the CI job checked out
   (`CI_PROJECT_DIR` on GitLab, `GITHUB_WORKSPACE` on GitHub and Gitea Actions). fr also
   asks the resolver about other checkouts (a quiet or stealth tracking clone,
   `fr.placement.merged`, `fr.settings.load`), and the CI's name must not leak into them.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The Gitea template's `matrix` job has no report build step and no artifact upload step. Its header comment no longer says that the report is uploaded. The GitHub and GitLab templates do not change. |
| R2 | `ACTION_PINS` has no `actions/upload-artifact` entry for `gitea-actions`. Every action that the Gitea template still uses stays pinned by commit. |
| R3 | In CI (the one `in_ci()` answer), `fr.git.remote_default_ref` has a third source, the CI's named default branch. It comes after `<remote>/HEAD` and before the well-known names. Two pairs are read, in this order: `CI_DEFAULT_BRANCH` for the checkout at `CI_PROJECT_DIR`; then the string `repository.default_branch` in the JSON file that `GITHUB_EVENT_PATH` names, for the checkout at `GITHUB_WORKSPACE`. A pair whose name is empty or absent is skipped. |
| R4 | fr uses a pair's name only for the repository the CI checked out: the toplevel of the root it is asked about must equal the pair's directory (both resolved). It uses the name only when `refs/remotes/<remote>/<name>` exists. Otherwise the resolver goes on to the well-known names, as before. |
| R5 | A missing, unreadable or malformed event file, a missing, empty or non-string value, an unset or different checkout directory, or a name that is not a plain branch name gives no name. A plain branch name passes `git check-ref-format --branch` with exit 0, prints back exactly the input (so `@{-1}` is refused, not expanded), and does not start with `-`. None of these raises or refuses. |
| R6 | Outside CI, fr does not read the CI's name, and the resolver's answers do not change. |
| R7 | A cached answer (`fr.git_cache`) that came from the CI's name is invalidated when that remote-tracking ref changes, the same as an answer from the other sources. |
| R8 | The acceptance check's message about a missing default ref (`amend.py:328-333`) also names the CI's default branch as a source it tried. |
| R9 | The "is this CI?" answer (`CI_ENV_VARS` and `in_ci`) moves to a leaf module that imports no other fr module. `fr.artifacts.trigger` re-exports both names, so there stays one definition, and `fr.git` gains no dependency on the CLI-entry gate. |
| R10 | `fr acceptance init --refresh-ci` also recognises a GitHub or Gitea `acceptance-report` file by an `fr acceptance check` step, so a Gitea file scaffolded without the debt job is rewritten, not reported `foreign`. |

## Design

**Gitea template (R1, R2).** Delete the "Build report" and "Upload report artifact"
steps from `WORKFLOW_TEMPLATE_GITEA` and change the header line "The built report is
uploaded as an artifact." to say that the summary carries the report and Gitea keeps no
report artifact (upload-artifact v4 refuses any server that is not github.com). Remove
the Gitea `upload-artifact` entry from `ACTION_PINS`. Rewrite the module comment
above the template (`scaffold.py:190-195`): it names report generation, an artifact upload
and a `--link-mode github` gap that only the deleted Build report step had. Regenerate
`tests/fixtures/acceptance_scaffold/gitea-actions{,.published}.golden`.

**Refresh (R10).** Widen `_FR_STEP` to `fr acceptance digest|fr debt issue|fr acceptance
check`. The `name: acceptance-report` header stays required, so a file that is not fr's is
still left alone. A consumer then updates any scaffolded Gitea file with
`fr acceptance init --refresh-ci`.

**CI detection (R9).** Move `CI_ENV_VARS`, its truthiness rule and `in_ci` from
`fr/artifacts/trigger.py:199-238` to a new leaf module `fr/ci_env.py` (stdlib only).
`trigger.py` imports them back, so `trigger.CI_ENV_VARS` and `trigger.in_ci` keep working
for every caller and for `tests/unit/test_migration_trigger.py`'s literal pin.

**CI default branch (R3-R7).** Add `_ci_default_branch(root) -> str | None` to `fr/git.py`.
It returns None unless `fr.ci_env.in_ci()` is true. It walks the two pairs of R3 in order.
For each one, it skips the pair unless the pair's directory variable is set and
`Path(dir).resolve()` equals the resolved `git rev-parse --show-toplevel` of `root`. For the
event pair, it parses the file as JSON and takes `repository.default_branch` only when it
is a string. It runs `git check-ref-format --branch <name>`, which itself refuses a leading `-`,
and accepts the name
only when the exit is 0 and the printed line equals the input (R5). An unreadable or
malformed event file (`OSError`, `ValueError`, `KeyError`, `TypeError`, `RecursionError`)
gives no name. The first pair whose directory and name are both set decides; the event
file is read only when the first pair does not. A git that fails to name the toplevel is
a `GitRefusal`, and a git that cannot run raises `GitUnavailableError`, as for every
other source of the resolver: a lost CI name never reads as "the CI named none" (lens
review l-errors-r1). When no default ref resolves and the CI named a branch, the
acceptance check's refusal names the `git fetch <remote> <name>` that would fix it. `_default_ref_of` calls it after the `HEAD` source
fails and before the well-known loop. When `_verified(refs/remotes/<remote>/<name>)` is
true, it returns `<remote>/<name>` with the name in `consulted`. A `GitRefusal` from
`_verified` passes through as it does today. For R7, `_through_cache` adds the CI's name
(when there is one) to its `watched` names, so the fingerprint taken before and after the
computation covers that ref. The environment does not change within a process, so the
name itself needs no fingerprint.

**Test isolation.** `tests/conftest.py`'s autouse scrub (`conftest.py:195-203`) also removes
`CI_DEFAULT_BRANCH`, `CI_PROJECT_DIR`, `GITHUB_EVENT_PATH` and `GITHUB_WORKSPACE`, so a test
that sets `CI=1` under GitHub Actions does not read super-fr's own event, and the new tests
set every source themselves.

**Docs.** `docs/docs-currency.md:109-111` says how the base is read; add the CI's default
branch between `origin/HEAD` and the well-known names. Re-stamp
`docs/explainers/fr-acceptance.md` and `docs/reference/acceptance-matrix.md`
(`covers: packages/fr/src/fr/acceptance/**`) when they stay true, or edit them where they
name the Gitea report artifact.

**Message (R8).** Add "no CI-named default branch (`CI_DEFAULT_BRANCH`, the event's
`repository.default_branch`)" to the refusal's list of sources.

## Design shape

```
packages/fr/src/fr/
├── acceptance/scaffold.py   ~ WORKFLOW_TEMPLATE_GITEA: − Build report, − Upload report artifact;
│                              ~ header comment; ACTION_PINS: − (upload-artifact, gitea-actions)
│                              ~ module comment (190-195); _FR_STEP += fr acceptance check (R10)
├── acceptance/amend.py      ~ branch_refusals: the no-default-ref line names the CI source (R8)
├── ci_env.py                + CI_ENV_VARS, in_ci  (moved from artifacts/trigger.py; leaf, R9)
├── artifacts/trigger.py     ~ re-exports CI_ENV_VARS, in_ci from fr.ci_env
└── git.py                   + _ci_default_branch(root)  (CI only; pair bound to its checkout dir;
                                env, else event JSON; plain branch name only)
                             ~ _default_ref_of: <remote>/HEAD → CI name → main|master|trunk|develop
                             ~ _through_cache: watched += CI name
tests/
├── fixtures/acceptance_scaffold/gitea-actions{,.published}.golden   ~ regenerated
├── conftest.py              ~ scrub CI_DEFAULT_BRANCH, CI_PROJECT_DIR, GITHUB_EVENT_PATH, GITHUB_WORKSPACE
└── unit/                    + tests for each source order, refusal and cache case
docs/
├── docs-currency.md         ~ the base: origin/HEAD → CI default branch → well-known names
├── explainers/fr-acceptance.md, reference/acceptance-matrix.md   ~ reviewed stamp (or edit)
```

## Verification

strategy: candidate
gate: tester
settle.conflicts: report — batch gitea-ci: the wave driver owns this PR's mergeability
settle.ci: report — batch gitea-ci: the wave driver owns this PR's CI

- gitea-scaffold-no-upload: none — (R1, R2, R10) CI golden, pin and refresh tests over the rendered Gitea template
- ci-default-branch-source: none — (R3-R9) CI unit tests over real git repos with a fake CI environment and event file
- gitea-ci-walk: live — (R1, R3) only a real Gitea act_runner shows the matrix job green on a repo whose default branch is outside main/master/trunk/develop

The run's `candidate` walk installs the branch into a throwaway prefix and smokes it.

## Test Plan

- pre-merge — CI: the Gitea golden files carry no build or upload step, and the pin table
  has no Gitea upload-artifact entry; `--refresh-ci` rewrites a no-debt Gitea file that
  carries the old upload step, and still leaves a foreign file alone (row
  `gitea-scaffold-no-upload`).
- pre-merge — CI: in a fake CI environment, `remote_default_ref` resolves
  `CI_DEFAULT_BRANCH`, then the event file's `repository.default_branch`; an empty
  `CI_DEFAULT_BRANCH` falls through to the event file; it ignores a name with no
  remote-tracking ref, a second repository whose toplevel is not the pair's directory, a
  malformed file, a non-string value, and the invalid names `@{-1}`, `-x` and `a..b`;
  `<remote>/HEAD` still wins; outside CI nothing changes; a moved ref invalidates the
  cache; the acceptance check's refusal line names the CI source; `fr.git` does not import
  `fr.artifacts` (row `ci-default-branch-source`).
- post-merge — operator-driven: on a throwaway Gitea with act_runner, create a repo whose
  default branch is `dev`, run `fr acceptance init --with-ci` with the released fr, push,
  and see the `matrix` job go green on push and on a pull request into `dev`. Record the
  walk on `gitea-ci-walk` (rows: gitea-ci-walk).

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-29-batch-gitea-ci | `derio-net/super-fr` | `2026-11-29-batch-gitea-ci` | — |
