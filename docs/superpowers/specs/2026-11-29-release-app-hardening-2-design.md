---
fr_schema: 2
---
# Release app hardening, round two: queue trust and release guard

Issues: derio-net/super-fr#1610, derio-net/super-fr#1611, derio-net/super-fr#1612,
derio-net/super-fr#1604, derio-net/super-fr#1607 (triage batch `release-app-hardening-2`).
All five are out-of-scope findings filed by two earlier lens reviews
(`2026-11-21-release-app-hardening`, `2026-11-19-wave-merge-queue`).

## Background

Two areas, each with a trust gap that an earlier review recorded and left.

**The wave merge queue's trust model** (#1604, #1607).

1. Three labels carry trust: `approved-fr` (the operator's approval to merge, bound to a
   patch-id when fr records it, `fr.triage.approval.judge_approval`), `fr-queue:release`
   (the DevOps stage released a `gate:devops` PR, `settle_release`) and
   `fr-queue:postmerge-done` (the post-merge ops finished, `settle_postmerge_done`). fr never
   reads WHO added a label. The two `fr-queue:*` labels also need a marker comment, and
   `_trusted_markers` (`packages/fr/src/fr/triage/approval.py:513`) accepts a marker whose
   author's association is OWNER, MEMBER or COLLABORATOR (`fr.triage.claims.trusted_author`).
   GitHub lets an account with the **triage** role add labels, and a triage-role
   collaborator's association is COLLABORATOR. So a triage-role holder can approve a PR,
   release it past the DevOps stage, or lift the post-merge barrier: all three labels and
   both markers.
2. When a repo declares a `version:` block in `.fr/triage.yaml`, the queue's executor runs
   `version.set` and `version.relock` while it builds a combination
   (`packages/fr/src/fr/triage/queue_exec.py:143` `_apply_slot`, `:313`). They go through
   `Worktree.run` → `gitseam.run_declared` (`packages/fr/src/fr/triage/gitseam.py:630`). The
   command text comes from the default branch, but it executes in a tree that holds the
   queued PRs' code (`uv lock` reads the PR's build config, `npm install` runs its lifecycle
   scripts, a `scripts/set_version.py` is the PR's copy). `run_declared` passes the driver's
   whole environment (forge tokens, `SSH_AUTH_SOCK`, the real HOME with `~/.config/gh`), runs
   in a linked worktree whose `.git` points at the base clone's git directory (PR code can
   plant a hook that runs on the driver's next git command), and has no timeout and no
   process-group kill. The `mirrors:` commands run PR code too, but already contained:
   `run_mirror` (`gitseam.py:550`) runs them in a git-less export with `mirror_env` (named
   variables, an empty HOME), in a process group of their own, killed when they end, with a
   timeout (spec `2026-11-24-ci-economy` R11). This repo declares no `version:` block, so the
   gap is a consumer repo's.

**The release workflow and its setup script** (#1610, #1611, #1612).

3. `prepare` and `publish` in `.github/workflows/release.yml` name `environment: release`
   directly. On a ref the environment's branch policy does not admit (a `workflow_dispatch`
   on a branch), GitHub fails the job with a generic deployment-protection error. When the
   environment does not exist, GitHub creates it on first use with no protection, and the
   job runs. `docs/merge-protection.md` explains both; nothing in the workflow refuses them.
4. `prove_key` (`scripts/setup-release-app.sh:331`) mints an installation token
   (`POST /app/installations/<id>/access_tokens`) to list the installation's repositories,
   before any confirmation. Every other credential-bearing action in the script is shown and
   confirmed first (`act`). The token is scoped to this repo and revoked at once, so the
   exposure is nil, but the order breaks the script's own rule.
5. `test_header_states_both_token_modes_and_the_bypass_actor` and its siblings in
   `tests/unit/test_release_workflow.py` assert only that the header comment contains
   phrases. A header can say "only `prepare` and `publish` name the environment" while a
   third job names it, and the header test stays green.

## Requirements

| ID | Requirement |
|---|---|
| R1 | The queue records an `approved-fr` approval, a `fr-queue:release` release or a `fr-queue:postmerge-done` lift only when the account that most recently added that label to the PR holds write, maintain or admin permission on the repo. |
| R2 | A `fr-queue:release` or `fr-queue:postmerge-done` marker comment counts only when its author holds write, maintain or admin permission on the repo, in addition to the existing association and start-of-body rules. |
| R3 | When fr cannot read who added a label or what permission an account holds, it records nothing for that PR in that pass and says which read failed; an account fr read as holding less than write is named with its permission in the line fr prints. A recorded approval, release or lift stays governed by the existing patch-id rules. |
| R4 | The queue runs `version.set` and `version.relock` in a git-less export of the combination's tracked files, with the same environment, empty HOME, process group and kill rule as a `mirrors:` command, and with a timeout. |
| R5 | After a version command, the queue copies back only changed paths that match `version.files` or are lockfiles; a changed path outside those, a git metadata path, a non-regular file, a failure or a timeout hands the entry back naming the paths and the reason, and copies nothing. |
| R6 | No queue code path runs a repo-declared command with the driver's own environment or inside a directory that has a git directory. |
| R7 | `release.yml` has a `guard` job, holding no secret and naming no environment, that every job naming `environment: release` depends on; it refuses a ref other than `refs/heads/main` with a message naming the ref and the environment's main-only policy. |
| R8 | The `guard` job refuses, naming `scripts/setup-release-app.sh`, when the `release` environment does not exist, when its branch policy is not custom branches allowing exactly `main`, when admins can bypass it, or when it cannot read the environment; so GitHub never creates the environment on first use. |
| R9 | The guard's decision is a script in the repo that unit tests drive against recorded API answers, and the workflow job only runs it. |
| R10 | `scripts/setup-release-app.sh` asks for a confirmation (default no) before it mints an installation token; the prompt says what the token is for and that it is revoked at once, and a declined or unanswered prompt stops with nothing stored. Key ownership (`GET /app`) is still proven before the prompt. |
| R11 | Each claim `release.yml`'s header makes about which jobs name the environment, which jobs receive the app token, the token's permissions and checkout's persisted credentials is checked against the parsed workflow, not only against the header text. |

## Design

### A. Who added the label (R1–R3)

Two new forge reads on the `GhClient` protocol (`packages/fr/src/fr/ghclient.py`),
implemented in `RealGhClient` (`gh api`) and `RealGhRestClient` (REST), and raising
`UnsupportedForgeOperation` on glab and tea (the queue already refuses those forges):

- `label_events(repo, number) -> list[dict]`: `repos/<repo>/issues/<n>/events`, paged, the
  `labeled` and `unlabeled` events as `{event, label, actor, created_at}`.
- `repo_permission(repo, login) -> str`: `repos/<repo>/collaborators/<login>/permission`'s
  `permission` (`admin`, `write`, `read`, `none`; GitHub reports maintain as `write` and
  triage as `read`).

A new module `fr/triage/label_trust.py` holds the rule, pure over an injected reader:
`WRITE_PERMISSIONS = {"admin", "write"}`, a `TrustReader` that caches events per PR and
permissions per login for one pass, `label_adder(events, label)` (the actor of the newest
`labeled` event for that label), and `label_trusted(reader, repo, pr, label) -> Trust`, where
`Trust` is trusted, untrusted (with the login and permission) or unread (with the reason).

- `approved-fr`: `settle_approvals` and `settle_entry_approval` check it only where they
  would record a NEW approval (no live one at the PR's patch-id). Untrusted or unread → the
  verdict is `Unlabelled` for that pass and a line names why. A driver-added label (the
  `--preapproved` path) is added by the driver's own login and passes the same check.
- `fr-queue:release` / `fr-queue:postmerge-done`: `settle_release` and
  `settle_postmerge_done` check the label adder before recording; `_trusted_markers` takes
  the reader and drops a marker whose author holds less than write (R2). `read_release_marker`
  in `fr/ops/gate.py` passes the same reader.

### B. Contained version commands (R4–R6)

`gitseam.run_declared` is replaced by `run_contained(command, cwd, timeout, **fields)`:
the same `{name}` filling after `shlex.split`, then `run_mirror`'s process handling
(`mirror_env` with a fresh empty HOME, `start_new_session`, the group killed on exit or
timeout). `queue_exec` gains `_run_version(wt, version, entry, command, abort, **fields)`
modelled on `_regenerate`: export the tracked files to a temporary directory with no `.git`,
snapshot, run, snapshot, refuse unsafe, irregular or out-of-bounds changes (R5), copy back
only `version.files` matches and lockfiles (`batch_version.is_lockfile`). `_apply_slot` and
the rebase loop call it. The timeout is `VERSION_TIMEOUT_SECONDS = 600.0`. A tripwire test
fails if any `fr/triage` module calls `subprocess` with a repo-declared command outside
`run_mirror`/`run_contained` (R6). A declared command that needs git (`git describe`) now
fails and hands the entry back; the change fragment says so.

### C. The release guard (R7–R9, R11)

`scripts/release_guard.py` (stdlib only, run with `uv run --no-project`) takes the ref and
the repo and reads through `gh api`: `repos/<repo>/environments/release` and its
`deployment-branch-policies`. It exits 0 only for ref `refs/heads/main` and an environment
with `deployment_branch_policy == {protected_branches: false, custom_branch_policies: true}`,
`can_admins_bypass: false` and exactly one policy `{name: main, type: branch}`; otherwise it
prints one `refusing:` line naming the cause and the fix (`scripts/setup-release-app.sh`, step
`env`) and exits 1. Its reader is a function argument, so tests pass recorded answers.

In `release.yml`, `guard` runs under `prepare`'s current `if:`, with `permissions:
{contents: read, actions: read}`, a non-persisting checkout and no environment; `prepare`
gains `needs: guard` (`publish` already needs `prepare`). The header gains one sentence on
the guard. The header tests become structural (R11): they parse the workflow and assert the
set of jobs naming `environment: release` is exactly `{prepare, publish}`, that `guard` names
none and holds no secret, that every `create-github-app-token` step sits in those two jobs
with exactly `permission-contents: write` and `permission-issues: write`, and that every
checkout sets `persist-credentials: false`. They keep a phrase check only for the header's
wording.

### D. Confirm before minting (R10)

`prove_key` keeps `GET /app` and the app-id comparison first. Before the `access_tokens`
POST it calls a new `consent` helper: it prints `read: mint a short-lived installation token
for installation <id> to list the repositories it reaches; it is revoked at once`, asks
`continue? [y/N]`, and on a decline or EOF returns non-zero with `refusing: ... nothing
stored`. `--dry-run` never calls `prove_key`, as today. `tests/unit/test_setup_release_app.py`
drives it with its existing fake API.

### Docs

`docs/merge-protection.md` (the guard, and the confirmation in step 3), `docs/ops.md` and the
`fr-devops-gate` skill table (write permission for the labels and markers) are updated in
the same PR; `fr docs check` names any other covered page (no page names `version.relock`
today).

## Design shape

```
.github/workflows/release.yml       + guard job (no secret, no env) ; prepare needs guard
scripts/
  release_guard.py                  + NEW  ref == main && env main-only, no admin bypass
  setup-release-app.sh              ~ prove_key: GET /app -> consent -> mint token
packages/fr/src/fr/
  ghclient.py                       + label_events, repo_permission (protocol)
  real_ghclient.py / real_ghrestclient.py   + both reads
  triage/
    label_trust.py                  + NEW  who added the label, write+?  (pure, cached)
    approval.py                     ~ new approval / release / lift only if adder write+
                                      ~ _trusted_markers: author write+
    gitseam.py                      - run_declared   + run_contained (mirror_env, pgroup, timeout)
    queue_exec.py                   + _run_version: git-less export -> run -> copy back
                                      only version.files + lockfiles
  ops/gate.py                       ~ read_release_marker gets the reader
tests/unit/test_release_workflow.py ~ header tests parse the workflow
```

```
label on PR ──► newest `labeled` event ──► actor ──► permission
                                               admin|write ─► record (patch-id rules as before)
                                               read|none   ─► nothing; say login + permission
                                               unread      ─► nothing; say which read failed
```

## Verification

strategy: none
gate: tester
settle.conflicts: report — batch release-app-hardening-2: the wave driver owns this PR's mergeability
settle.ci: report — batch release-app-hardening-2: the wave driver owns this PR's CI

- queue-trust-label-adder-write: none — unit tests drive the settle functions with fake label events and permissions
- queue-version-commands-contained: none — unit tests run the executor against a real git fixture with declared commands that write outside their files, read the environment and hang
- release-guard-refuses: none — unit tests drive scripts/release_guard.py with recorded API answers; the workflow wiring is pinned structurally
- setup-script-mint-confirmed: none — tests/unit/test_setup_release_app.py drives the script with its fake API
- release-guard-live: live — only GitHub shows the guard refusing a real workflow_dispatch on a non-main ref before any job names the environment

Every row but `release-guard-live` is proven by CI tests. The live row needs the merged
workflow on GitHub, so it is the Test Plan's only line and the tester gate holds the
close-out until it is walked.

## Test Plan

1. post-merge — operator-driven: cut a branch from `main` after this merges, run
   `gh workflow run release.yml --ref <that branch>`
   and open the run: the `guard` job fails with a `refusing:` line naming the ref, and
   `prepare` and `publish` are skipped, never started (row `release-guard-live`).
