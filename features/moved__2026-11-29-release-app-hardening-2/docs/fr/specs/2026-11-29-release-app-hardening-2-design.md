---
fr_schema: 3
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
   `_trusted_markers` (`packages/fr/src/fr/triage/approval.py:514`) accepts a marker whose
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
   gap is a consumer repo's. Mirror containment is not a sandbox: the command still runs as
   the driver's OS user with the filesystem and the network, so it can reach any path by its
   absolute name (the base clone's `.git`, `~/.config/gh`). What it removes is every
   credential and git directory the command would otherwise be HANDED: the environment, HOME,
   a git directory at its working directory, and any process outliving the step.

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
5. `test_header_states_both_token_modes_and_the_bypass_actor` (`tests/unit/test_release_workflow.py:218`)
   and its header siblings (`:343`, `:362`, `:426`) assert only that the header comment
   contains phrases. The structural facts the header states are pinned elsewhere in the same
   file: `test_r1_exactly_prepare_and_publish_declare_the_release_environment` (`:408`),
   `test_app_token_is_scoped_to_this_repo_with_contents_and_issues_write_only` (`:242`) and
   `test_checkout_persists_no_credential` (`:255`). Nothing ties a header sentence to the test
   that proves it, so the header can drift from the facts with every test green.

## Requirements

| ID | Requirement |
|---|---|
| R1 | The queue records an `approved-fr` approval, a `fr-queue:release` release or a `fr-queue:postmerge-done` lift only when the account that most recently added that label to the PR holds write, maintain or admin permission on the repo. |
| R2 | A `fr-queue:release` or `fr-queue:postmerge-done` marker comment counts only when its author holds write, maintain or admin permission on the repo, in addition to the existing association and start-of-body rules. |
| R3 | When fr cannot read who added a label or what permission an account holds, it records nothing for that PR in that pass and says which read failed; an account fr read as holding less than write (a `[bot]` account counts as less) is named with its permission in the line fr prints, with the remedy: a write-permission holder removes the label and adds it again. A recorded approval, release or lift stays governed by the existing patch-id rules. |
| R4 | The queue runs `version.set` and `version.relock` in a git-less export of the combination's tracked files, with the same environment, empty HOME, process group and kill rule as a `mirrors:` command, and with a timeout. |
| R5 | After a version command, the queue copies back only changed paths that match `version.files` or are lockfiles; a changed path outside those, a git metadata path, a non-regular file, a failure or a timeout hands the entry back naming the paths and the reason, and copies nothing. |
| R6 | No queue code path runs a repo-declared command (`version.set`, `version.relock`, `mirrors:`) with the driver's own environment or inside a directory that has a git directory; a test fails if one does. The containment is not a sandbox, and the text that describes it (the `VersionBlock` docstring, the change fragment) says what it does not stop. |
| R7 | `release.yml` has a `guard` job, holding no secret and naming no environment, that every job naming `environment: release` depends on; it refuses a ref other than `refs/heads/main` with a message naming the ref and the environment's main-only policy. |
| R8 | After the ref check passes, the `guard` job refuses, naming `scripts/setup-release-app.sh`, when the `release` environment does not exist, when its branch policy is not custom branches allowing exactly `main`, when admins can bypass it, or when it cannot read the environment; so GitHub never creates the environment on first use. This holds in both token modes: the `GITHUB_TOKEN` fallback now needs the environment too. |
| R9 | The guard's decision is a script in the repo that unit tests drive against recorded API answers, and the workflow job only runs it. |
| R10 | `scripts/setup-release-app.sh` asks for a confirmation (default no) before it mints an installation token; the prompt says what the token is for and that it is revoked at once, and a declined or unanswered prompt stops with nothing stored. Key ownership (`GET /app`) is still proven before the prompt; no JWT is held while the prompt waits, and the mint signs a fresh one. |
| R11 | Each claim `release.yml`'s header makes about which jobs name the environment, which jobs receive the app token, the token's permissions, checkout's persisted credentials and the guard is paired, in one test, with an assertion on the parsed workflow that proves it; the existing structural tests are reused, not duplicated. |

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

An actor whose login ends in `[bot]` is judged untrusted without a permission read: fr's
queue and the DevOps stage add labels as the operator's own `gh` login, never as an app, so a
bot-added trust label is not fr's word. The untrusted line names the remedy (R3): a label
already on the PR cannot be added again, so a write-permission holder removes it and adds it.

- `approved-fr`: `settle_approvals` (`approval.py:276`) and `settle_entry_approval`
  (`:422`) check it only where they would record a NEW approval (no live one at the PR's
  patch-id). Untrusted or unread → the verdict is `Unlabelled` for that pass and a line names
  why. A driver-added label (the `--preapproved` path, `operator_entries.py:314`) is added by
  the driver's own login and passes the same check.
- `fr-queue:release`: `settle_release` (`:566`, already given the client) checks the label
  adder before recording a new release. `settle_postmerge_done` (`:648`) takes no client
  today; it gains a `trust: TrustReader` parameter, and its caller
  (`triage_batch_cmd.py:7364`) passes the pass's reader.
- Markers (R2): `_trusted_markers` (`:514`) gains a `writer: Callable[[str], Trust]`
  argument and drops a marker whose author is not trusted. `read_release_marker` (`:554`)
  and `has_postmerge_marker` pass it through. `void_comment` (`:532`) uses `_trusted_markers`
  only to avoid posting a duplicate void comment, not to grant anything, so it keeps the
  association rule and reads no permission. The DevOps stage's own read
  (`fr/ops/gate.py:980` `_release_marker_now`) goes through `GateForge` (`gate.py:196`),
  which gains `label_events` and `repo_permission` too; its test fakes gain both.

### B. Contained version commands (R4–R6)

`gitseam.run_declared` and `Worktree.run` are removed. `run_contained(command, cwd, timeout,
**fields)` replaces them: the same `{name}` filling after `shlex.split`, then `run_mirror`'s
process handling (`mirror_env` with a fresh empty HOME, `start_new_session`, the group killed
on exit or timeout). `queue_exec` gains `_run_version(wt, version, entry, command, abort,
**fields)`, modelled on `_regenerate`: export the tracked files to a temporary directory with
no `.git`, snapshot, run, snapshot, refuse unsafe, irregular or out-of-bounds changes (R5),
copy back only `version.files` matches and lockfiles (`batch_version.is_lockfile`), then stage
exactly those paths. A refusal calls `abort` and raises a `VersionFailedError`, a subclass of
`MirrorFailedError` (`queue_exec.py:171`) whose words name the version command, so the
driver's existing hand-back path (`queue_exec.py:1519`) reports it with its reason. The
timeout is `VERSION_TIMEOUT_SECONDS = 600.0`.

Call sites and their `abort`:
- `_apply_slot` (`:143`) gains `entry` and `abort` parameters. From `_merged_tree` the merge
  is still uncommitted, so `abort` is `wt.abort_merge`. From the rebase path's final
  `_apply_slot` every pick is committed, so `abort` resets the worktree to the
  combination's previous tip (`wt.reset_hard(prev)`).
- The rebase loop's relock (`:313`) moves before `wt.continue_pick()`, so it runs while the
  pick is in progress, with `abort` = `wt.abort_pick`; its staged copy-back becomes part of
  the picked commit.

R6's test is concrete: `tests/unit/test_tripwire_declared_commands.py` parses `fr/triage` with
`ast` and fails when `subprocess` is imported anywhere but `gitseam.py`, when any function of
`gitseam.py` other than `_run`, `run_mirror` and `run_contained` calls `subprocess`, when
`run_contained` or `run_mirror` calls `_run`, or when `VersionBlock.set_`, `.relock` or
`Regen.mirrors` is passed to anything but `run_contained`/`run_mirror` in `queue_exec.py`. The
existing seam tripwire (`tests/unit/test_forge_adapter_batch_ops.py:509` `_SEAM_RUNNERS`, its
fixtures at `:540`/`:545` and the admitted `wt.run('uv lock')` example at `:557`) is updated
to name `run_contained` instead of `run_declared`.

Two consumer-visible effects, stated in the change fragment and on the docs page: a declared
command that needs git (`git describe`) now fails and hands the entry back; and a relock
against a private registry fails, because `mirror_env` carries no `UV_INDEX_*`, `PIP_*` or
`NPM_TOKEN` variable and the empty HOME has no `.npmrc`, `pip.conf` or `.netrc`. Such a repo
resolves its lockfile conflicts by hand (the entry is handed back, naming the command) or
locks against a registry that needs no credential.

### C. The release guard (R7–R9, R11)

`scripts/release_guard.py` (stdlib only, run with `uv run --no-project`) takes the ref and
the repo and reads through `gh api`: `repos/<repo>/environments/release` and its
`deployment-branch-policies`. It exits 0 only for ref `refs/heads/main` and an environment
with `deployment_branch_policy == {protected_branches: false, custom_branch_policies: true}`,
`can_admins_bypass: false` and exactly one policy `{name: main, type: branch}`; otherwise it
prints one `refusing:` line naming the cause and the fix (`scripts/setup-release-app.sh`, step
`env`) and exits 1. Its reader is a function argument, so tests pass recorded answers.

The ref check comes first and reads nothing: a ref other than `refs/heads/main` is refused
before any API call. Then the environment read, with `GH_TOKEN: ${{ github.token }}` in the
step's `env`. GitHub's "Get an environment" and "List deployment branch policies" endpoints
are readable with a token holding `actions: read` (and without authentication on a public
repo); `can_admins_bypass` and `deployment_branch_policy` are fields of the environment
response.

In `release.yml`, `guard` runs under `prepare`'s current `if:`, with `permissions:
{contents: read, actions: read}`, `timeout-minutes: 5`, a non-persisting checkout and no
environment and no secret. `prepare` gains `needs: guard`; `publish` reaches `guard` through
`prepare` (`needs: [prepare, split-check]`), so "every job naming the environment depends on
guard" is asserted over the transitive `needs` graph. The header gains one sentence on the
guard, and the header's two-modes paragraph says the `release` environment is required in
both modes (R8).

Existing tests the job changes, updated in the same phase: the job set
(`test_release_workflow.py:286-299`, six names → seven), the timeout map (`:302-311`, gains
`guard: 5`) and the loop at `:108-115` that expects every job but `prepare` and `hold-relay`
to be gated on `needs.prepare.outputs.cut` (`guard` joins the exempt pair: it runs before
`prepare`).

The header tests (R11) become one table-driven test: each row pairs a header phrase with the
structural check that proves it, the checks being the existing
`test_r1_exactly_prepare_and_publish_declare_the_release_environment`,
`test_app_token_is_scoped_to_this_repo_with_contents_and_issues_write_only` and
`test_checkout_persists_no_credential` bodies, factored into helpers both use, plus a new
guard check (no environment, no secret, every environment job depends on it). A phrase whose
row is removed, or a check that fails, fails the header test.

### D. Confirm before minting (R10)

`prove_key` keeps `GET /app` and the app-id comparison first, then clears `JWT`. Before the
`access_tokens` POST it calls a new `consent` helper: it prints `read: mint a short-lived
installation token for installation <id> to list the repositories it reaches; it is revoked
at once`, asks `continue? [y/N]`, and on a decline or EOF returns non-zero with `refusing: ...
nothing stored`. After a yes it signs a fresh JWT (`make_jwt`, 9-minute expiry) for the POST
alone, so a slow answer never meets an expired JWT and no JWT is held while the prompt waits.
`--dry-run` never calls `prove_key`, as today. `tests/unit/test_setup_release_app.py` drives it
with its existing fake API, including the order: `GET /app`, prompt, a second signing, POST.

### Docs

`docs/merge-protection.md` (the guard, the environment now required in both modes, and the
confirmation in step 3), `docs/ops.md` and the `fr-devops-gate` skill table (write permission
for the labels and markers, the `[bot]` rule and the remove-and-add remedy) are updated in
the same PR. No page describes the `version:` block today: its containment, what it does not
stop and the git and private-registry effects go in `VersionBlock`'s docstring
(`fr/triage/model.py:542`) and the change fragment; `fr docs check` names any other covered page (no page names `version.relock`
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
                                      ~ _trusted_markers(writer) ; settle_postmerge_done(trust)
                                      = void_comment keeps association only
    gitseam.py                      - run_declared, Worktree.run
                                      + run_contained (mirror_env, pgroup, timeout)
    queue_exec.py                   + _run_version: git-less export -> run -> copy back
                                      only version.files + lockfiles -> stage
                                      + VersionFailedError(MirrorFailedError)
                                      ~ _apply_slot(entry, abort) ; rebase relock before continue_pick
  commands/triage_batch_cmd.py      ~ one TrustReader per pass, passed to the settle calls
  ops/gate.py                       ~ GateForge + label_events, repo_permission
tests/unit/
  test_release_workflow.py          ~ header test: phrase <-> structural check table
                                      ~ job set (+guard), timeouts (+guard: 5), cut-gate exemptions
  test_tripwire_declared_commands.py + NEW  ast: subprocess only in gitseam's three runners
  test_forge_adapter_batch_ops.py   ~ _SEAM_RUNNERS: run_declared -> run_contained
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
- release-guard-live: live — only GitHub shows the guard refusing a real workflow_dispatch on a non-main ref, and passing its environment read on main with the workflow token

Every row but `release-guard-live` is proven by CI tests. The live row needs the merged
workflow on GitHub, so it is the Test Plan's only line and the tester gate holds the
close-out until it is walked.

## Test Plan

1. [tester] (rows: release-guard-live) post-merge — operator-driven: cut a branch from `main` after this merges, run
   `gh workflow run release.yml --ref <that branch>`
   and open the run: the `guard` job fails with a `refusing:` line naming the ref, and
   `prepare` and `publish` are skipped, never started.
2. [tester] (rows: release-guard-live) post-merge — operator-driven: open the first `release.yml` run on `main` after this merges
   (the merge's own push starts one): its `guard` job is green, so the environment read
   works with the workflow token, and `prepare` ran.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-29-release-app-hardening-2 | `derio-net/super-fr` | `2026-11-29-release-app-hardening-2` | — |
