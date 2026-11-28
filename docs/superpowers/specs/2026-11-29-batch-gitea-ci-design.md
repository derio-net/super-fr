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
   reads the built HTML.
2. **No default ref in a Gitea CI checkout** (#1590). `fr.git.remote_default_ref`
   (`packages/fr/src/fr/git.py:271-293`, work in `_default_ref_of`, `git.py:296-322`)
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

## Requirements

R1. The Gitea template's `matrix` job has no report build step and no artifact upload
    step. Its header comment no longer says that the report is uploaded. The GitHub and
    GitLab templates do not change.
R2. `ACTION_PINS` has no `actions/upload-artifact` entry for `gitea-actions`. Every
    action that the Gitea template still uses stays pinned by commit.
R3. In CI (`fr.artifacts.trigger.in_ci()`), `fr.git.remote_default_ref` has a third
    source, the CI's named default branch. It comes after `<remote>/HEAD` and before
    the well-known names. The name is `CI_DEFAULT_BRANCH` when it is set and not empty.
    Otherwise it is the string `repository.default_branch` in the JSON file that
    `GITHUB_EVENT_PATH` names.
R4. fr uses the CI's name only when `refs/remotes/<remote>/<name>` exists. Otherwise
    the resolver goes on to the well-known names, as before.
R5. A missing, unreadable or malformed event file, a missing, empty or non-string value,
    or a name that `git check-ref-format --branch` rejects gives no name. It never
    raises and never refuses.
R6. Outside CI, fr does not read the CI's name, and the resolver's answers do not change.
R7. A cached answer (`fr.git_cache`) that came from the CI's name is invalidated when
    that remote-tracking ref changes, the same as an answer from the other sources.
R8. The acceptance check's message about a missing default ref (`amend.py:327-332`) also
    names the CI's default branch as a source it tried.

## Design

**Gitea template (R1, R2).** Delete the "Build report" and "Upload report artifact"
steps from `WORKFLOW_TEMPLATE_GITEA` and change the header line "The built report is
uploaded as an artifact." to say that the summary carries the report and Gitea keeps no
report artifact (upload-artifact v4 refuses any server that is not github.com). Remove
the Gitea `upload-artifact` entry from `ACTION_PINS`. Regenerate
`tests/fixtures/acceptance_scaffold/gitea-actions{,.published}.golden`. A consumer
updates an existing file with `fr acceptance init --refresh-ci`, which already rewrites a
scaffolded file whose text differs from the current render.

**CI default branch (R3-R7).** Add `_ci_default_branch() -> str | None` to `fr/git.py`.
It returns None unless `in_ci()` is true. It imports `fr.artifacts.trigger.in_ci`
lazily, inside the function, so `fr.git` gains no import-time dependency. It reads
`CI_DEFAULT_BRANCH`, else parses `$GITHUB_EVENT_PATH` as JSON and takes
`repository.default_branch`. It validates the name with `git check-ref-format --branch`
and returns None on any failure (R5). `_default_ref_of` calls it after the `HEAD` source
fails and before the well-known loop. When `_verified(refs/remotes/<remote>/<name>)` is
true, it returns `<remote>/<name>` with the name in `consulted`. A `GitRefusal` from
`_verified` passes through as it does today. For R7, `_through_cache` adds the CI's name
(when there is one) to its `watched` names, so the fingerprint taken before and after the
computation covers that ref. The environment does not change within a process, so the
name itself needs no fingerprint.

**Message (R8).** Add "no CI-named default branch (`CI_DEFAULT_BRANCH`, the event's
`repository.default_branch`)" to the refusal's list of sources.

## Design shape

```
packages/fr/src/fr/
├── acceptance/scaffold.py   ~ WORKFLOW_TEMPLATE_GITEA: − Build report, − Upload report artifact;
│                              ~ header comment; ACTION_PINS: − (upload-artifact, gitea-actions)
├── acceptance/amend.py      ~ branch_refusals: the no-default-ref line names the CI source (R8)
└── git.py                   + _ci_default_branch()  (CI only; env, else event JSON; validated)
                             ~ _default_ref_of: <remote>/HEAD → CI name → main|master|trunk|develop
                             ~ _through_cache: watched += CI name
tests/
├── fixtures/acceptance_scaffold/gitea-actions{,.published}.golden   ~ regenerated
└── unit/                    + tests for each source order, refusal and cache case
```

## Verification

strategy: candidate
gate: tester
settle.conflicts: report — batch gitea-ci: the wave driver owns this PR's mergeability
settle.ci: report — batch gitea-ci: the wave driver owns this PR's CI

- gitea-scaffold-no-upload: none — (R1, R2) CI golden and pin tests over the rendered Gitea template
- ci-default-branch-source: none — (R3-R8) CI unit tests over real git repos with a fake CI environment and event file
- gitea-ci-walk: live — (R1, R3) only a real Gitea act_runner shows the matrix job green on a repo whose default branch is outside main/master/trunk/develop

The run's `candidate` walk installs the branch into a throwaway prefix and smokes it.

## Test Plan

- pre-merge — CI: the Gitea golden files carry no build or upload step, and the pin table
  has no Gitea upload-artifact entry (row `gitea-scaffold-no-upload`).
- pre-merge — CI: in a fake CI environment, `remote_default_ref` resolves
  `CI_DEFAULT_BRANCH`, then the event file's `repository.default_branch`; it ignores a
  name with no remote-tracking ref, a malformed file and an invalid name; `<remote>/HEAD`
  still wins; outside CI nothing changes; a moved ref invalidates the cache (row
  `ci-default-branch-source`).
- post-merge — operator-driven: on a throwaway Gitea with act_runner, create a repo whose
  default branch is `dev`, run `fr acceptance init --with-ci` with the released fr, push,
  and see the `matrix` job go green on push and on a pull request into `dev`. Record the
  walk on `gitea-ci-walk` (row `gitea-ci-walk`).

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-29-batch-gitea-ci | `derio-net/super-fr` | `2026-11-29-batch-gitea-ci` | — |
