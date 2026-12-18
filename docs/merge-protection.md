---
title: "Merge protection for main"
tldr: |
  Main can require the ci-ok check and an up-to-date branch. The release workflow still pushes the release commit, as a GitHub App that only the ci-ok rule lets bypass. The app's key is a secret of the release environment, which only main can read.
standalone_style: broadsheet
covers:
  - scripts/setup-release-app.sh
  - scripts/setup-config-app.sh
  - scripts/workflows/fr-config-change.yml
  - .github/workflows/fr-config-change.yml
  - packages/fr/src/fr/config/change.py
  - packages/fr/src/fr/config/app.py
  - .github/workflows/release.yml
  - packages/fr/src/fr/triage/intake.py
  - scripts/ci_lane.py
  - .github/workflows/ci.yml
reviewed: 2026-12-17 a post-merge pass label counts only from a writer (t8-a2); 2026-12-17 a train makes and lands its own release; release.yml checks and tags under queue.release train, and the setup script keeps require ci-ok with no bypass when fr-config says train (gates-and-queue R35e, R51); 2026-12-15 still true; the test and bun jobs install bun from .bun-version (omp-harness phase 2), which the page does not name; 2026-12-15 still true; the validate-artifacts job gains a read token and pull-requests read to judge an in-flight feature, no protection or required check changes (fix/unmerged-newer-stamp-ci); 2026-12-13 under quiet fr reads the request label from fr-config and adds it itself while that branch is protected (quiet-ci-label); 2026-12-13 setup-config-app.sh gains a read-only --check for an op to use (quiet-gate-ops); 2026-12-12 setup-config-app.sh checks the app's installation as the app, with a token the key signs, because GitHub refuses gh's own token there, and a branch that only rulesets protect no longer counts as requiring a review; 2026-12-10 still true; ci_lane.py's code tree also leaves out the old artifact root, as fr's does (suite-freshness fix), no lane rule changes; 2026-12-10 quiet-cutover lens fixes, the ruleset step shows fr-config and trusts only a reviewed tip (--trust-fr-config), and the move refuses foreign fr-config files without --keep-config-from-branch (l-security-r2); 2026-12-10 quiet-cutover phase 6, a new section describes the configuration app, its workflow and its setup command (R21-R23); 2026-12-09 still true; CI's test-running pytest steps pass --fr-ended (fix/release-9-2-ended-suite), which the page does not name; 2026-12-09 still true after quiet-cutover phase 1 (the artifact root is named through one constant in tests and scripts; no behaviour changes); 2026-12-01 bookkeeping-lane-cost lens fixes, the audit's fast path and its stated limits (stat, a path naming neither tree, a leftover thread), the lane's measured cost and the timeout rule, and the reused lane refuses a re-run, a cancelled re-run and a failed git read; 2026-11-30 bookkeeping-lane-cost, artifact-tests runs the reads_records tests with a runtime audit, a 10-minute job, a per-test timeout and a budget test, and a new reused lane (R18-R23); 2026-12-01 still true; artifact-tests gets timeout-minutes 30 (queue-followups-2, #1868), which the page does not name; 2026-11-30 forge-text-redaction (the brief's two rules are reworded; fr triage issue show reads an issue with outside text withheld); 2026-11-30 run-state-ci-cost lens fixes, settle refuses when no re-run started, the label is read after a fetch, fork pull requests get no write and no token, a re-run that defers again is not re-run, a failed deferral is named; 2026-11-29 run-state-ci-cost, a new CI on demand section describes the deferred draft lane, the request label, fr pr request-ci and the bookkeeping lane (R18); 2026-11-29 the proof token is minted with metadata read alone (l-security-r3); 2026-11-29 the guard job and the environment required in both modes, and the script confirms before it mints (release-app-hardening-2); 2026-11-26 landing-method, the push landing paragraph says only a merge commit lands by push and a configured merge_method wins over the forge's default (R2, R8); 2026-11-23 still true; release.yml now runs its suite on Python 3.14, which the page does not name (ci-single-python, #1589); 2026-11-23 admit reads the issue's own host (URL key or --host), and dispatch re-reads an admit-pinned member live before it starts a batch (triage-hardening lens fixes); 2026-11-22 in issue intake, ready-fr admits only with a trusted fr triage admit marker that matches the content, and an ineligible issue's title is withheld (triage-hardening); 2026-11-23 a drained hold push starts the release on main through hold-relay, so the hold branch never reaches the release environment; 2026-11-22 the release app is a dedicated super-fr-release app, never frank's derio-fr-automation; the variable is replaced when it names another app; 2026-11-21 after lens review, both-modes environment note, conditional key prompt and deferred bypass; the key is a release environment secret; one setup script replaces the two stages; the security model and the runbook are rewritten (release-app-hardening); 2026-11-21 the wave driver has its own queue (no forge merge queue, no branch update), queue.land push needs a bypass actor or land merge, and ci-ok runs on fr-queue/**; 2026-11-20 the release job has a third authenticated push, the clear of a drained merge queue hold, and release.yml also starts on a drained hold push (wave merge queue)
---

# Merge protection for `main`

A ruleset can make the `ci-ok` check and an up-to-date branch mandatory for this repo's `main`. The
release workflow still has to push the release commit. So it does that as a
GitHub App, `super-fr-release`, which only the `require ci-ok` ruleset lets bypass. Specs:
the spec `2026-10-11-merge-train-safety` §F and
the spec `2026-11-21-release-app-hardening`.

<!-- site:illustration badge-gate -->

## Why an app

A push made with the workflow's `GITHUB_TOKEN` triggers no workflow. So a
release commit pushed that way never gets CI, and a ruleset that needs checks
would not accept it at all. With the app's token, a named identity that the ruleset
can exempt pushes the commit, and CI runs on it. `release.yml` then runs
once more on the release commit and finds nothing to do.

The release is a job graph, not one job (spec `2026-11-01-ci-speed` §3.D).
`prepare` and `publish` mint the app token. `prepare` stages the release commit.
Six `test` shards and a `collect` job run the suite on exactly that commit. They run
with a read-only `GITHUB_TOKEN`, used only by checkout and never persisted, and with no
forge token in the suite's env. `publish` pushes the commit only after `split-check`
has proved that the shards ran every collected test.

`publish` pushes only onto the commit that the release was staged on. If `main` moved
in the meantime, or the push loses the race, the run is superseded. It then pushes
nothing and exits 0, because the push that moved `main` starts the Release run that
releases. A push made with `[skip ci]` or with the `GITHUB_TOKEN` starts no run, so the
daily cron picks that one up instead. It never retries.

A rerun whose release commit already landed skips the push and only tags it. A run
dispatched with an explicit `version` exits non-zero instead. It prints the
`gh workflow run release.yml -f version=<X>` that dispatches it again. A refusal by the
ruleset is never treated as superseded: it fails, and names the ruleset and the app. A tag
that has no GitHub Release gets its Release on the next run.

Push and cron runs share one concurrency group and run one at a time. GitHub keeps only
one pending run per group. A later push run would replace a pending dispatched run, and
nothing would say so. So a dispatched run has a group of its own, and it can run beside
a push run. Only one of them can push, by the rule above. When both reach the tag, the
run that finds the other's tag on the same commit, or its Release, is done.

`release.yml` chooses the mode by the repo variable `FR_AUTOMATION_APP_ID`.
When the variable is not set, it falls back to `GITHUB_TOKEN`. That is why a repo that
has not adopted the app continues to work.

The `prepare` and `publish` jobs declare `environment: release` in both modes. Only the
app-token step depends on the variable. So in `GITHUB_TOKEN` mode too, these jobs run
only on `main`, and only when the repo has a `release` environment that allows `main`
alone. The environment is required in both modes.

A job that names an environment that does not exist makes GitHub create it, with no
branch policy. To stop that, the `guard` job runs first. It holds no secret and names
no environment. It runs `scripts/release_guard.py`, and `prepare` needs it, so `publish`
needs it too. The guard checks these things, in this order, and stops at the first that fails:

1. The ref is `refs/heads/main`. It reads nothing for this check. A `workflow_dispatch`
   from another branch stops here, and the message names the ref.
2. The `release` environment exists.
3. Its branch policy is custom branches, not protected branches.
4. Admins cannot bypass it.
5. It has exactly one deployment branch policy, the branch `main`.

When a check fails, or the guard cannot read the environment, the job prints one line
that starts with `refusing:`. The workflow then stops before any job reaches the key.
To fix it, run `scripts/setup-release-app.sh`. Its `env` step creates the environment and sets the policy.
The guard reads with the workflow token, which has `actions: read` for this job.

## Security model

The app is `super-fr-release`. This is what it can do, and where its key lives.

- **Why its own app.** An app's key works on every repo the app is installed on.
  It also works with every permission the app has.
  The environment and the rulesets protect this repo only.
  So the app serves this repo alone, with the release permissions alone.
  Its key is stored nowhere but the `release` environment.
  Do not use an app that another system uses.
  For example, `derio-fr-automation` is frank's app. Its key is on frank's cluster.
  The script does not accept an app with more repos or more permissions.
  Do not narrow a shared app to make the script pass. That breaks its other users.
- **What the app can do.** It has contents write and issues write on this repo only.
  It can push commits, create tags and releases, and write issues.
  It bypasses only the `ci-ok` check.
  It cannot force-push or delete `main`.
  It cannot move or delete a `v*` tag.
  The rulesets that hold those rules have no bypass actor.
- **Where the key lives.** The key is a secret of the `release` environment.
  Only the jobs `prepare` and `publish` name that environment.
  Its deployment branch policy allows `main` and nothing else.
  Admins cannot bypass that policy.
  A run on any other ref gets no key.
- **Who can read it.** Any job on `main` that names the environment can read it.
  No rule requires a pull request.
  So anyone with write access can push a job like that to `main`.
  After the require step, that push must come from a branch that passes `ci-ok`.
  So every user with write access can read the key.
  Repo admins can read it too, because they can change the environment.
  A branch run, a fork pull request and a user with read or triage access cannot read it.
  A pull-request rule on `main` would limit this to reviewed code.
  That is a separate decision.
- **What a leak allows.** Until you revoke the key, a holder can do three things.
  They can push a commit that skips CI onto `main`.
  They can create tags and releases.
  They can write issues.
  Deleting the key in the app's settings stops new tokens at once. A token already
  minted from it stays valid until it expires, at most 1 hour.

The release token is minted per job and revoked when the job ends.
It is never persisted in the checkout's git config.
`release.py` strips every forge token from the staged test run.
The token authenticates the two `git push` calls and the `gh release` and `gh issue` writes.
It also authenticates a third push, which clears a drained merge queue hold.
A push to the hold branch never gets the key.
The `hold-relay` job of that push holds no secret.
It only starts the release workflow on `main`.
Every other git command runs credential-free, and that includes the fetch of the hold.

## Operator steps, in order

One script does the setup: `scripts/setup-release-app.sh`.
It reads the live state first, and it does nothing for a step that is already right.
It shows each write and asks `apply? [y/N]`.
If you decline a step write, the script stops.
If you decline an optional cleanup, the script goes on.
`--dry-run` prints every write and makes none.

1. **In the web UI, create the app** if it does not exist.
    - Name it `super-fr-release`. Do not reuse an app that another system uses.
    - Turn the webhook off.
    - Set Repository permissions: Contents read and write, Issues read and write, Metadata read-only.
    - Set every other permission to No access.
    - Choose "Only on this account".
2. **In the web UI, install the app** on the org. Choose "Only select repositories". Select this repo only.
3. **In the web UI, generate a private key.** Download the `.pem` file. You do not need to copy the App ID: the script reads it from the installation.
4. **Run the script before the PR that adds `environment: release` merges.**

        scripts/setup-release-app.sh --repo OWNER/REPO --dry-run
        scripts/setup-release-app.sh --repo OWNER/REPO

    If the variable `FR_AUTOMATION_APP_ID` is set and no environment secret exists, releases fail.
    The script says so and offers to unset the variable.
    Decline the offer if the PR that adds the environment merges next.
    If the variable holds another app's ID, the script replaces it after it stores the key.
    The script then does these steps:
    - It checks the app installation and its permissions.
    - It creates the `release` environment with a main-only branch policy.
    - When no environment secret exists (or with `--rotate-key`), it asks for the `.pem` path. It proves the key belongs to the app (`GET /app`). Then it asks you to confirm, with default no, before it mints an installation token. The token can only read metadata. The prompt names the installation and says the token is revoked at once. With the token, it checks that the app reaches only this repo. A declined or unanswered prompt stops the script with nothing stored. It stores the key as the environment secret.
    - When the variable is not set, it waits to set it until main's `release.yml` declares the environment.
    - It removes the app's bypass from `protect main`. When `protect main` still holds the old `ci-ok` rule, it keeps the bypass there and leaves the move to the require step (step 7).
    - It creates `protect release tags`.
    - It says that the require step waits for a release that the app pushed.
5. **Merge the PR.** The Release run then passes `publish`.
    With the variable set, the app pushes the release.
    The new `v*` tag's commit then has a push-event CI run that `super-fr-release[bot]` triggered.
6. **Run the script again if the variable is not set.** The variable is not set when you unset it in step 4, or when the repo never had it.
    The script sets it now, because `main` declares the environment.
    The next release goes out as the app.
7. **Run the script again.** The require step creates `require ci-ok`.
    It holds the `ci-ok` check with "require branches to be up to date".
    The app is its only bypass actor.
    `--force` skips only the release check.
    If the old `protect main` still holds a `ci-ok` rule, the script creates `require ci-ok` first.
    It then removes that rule and the app's bypass from `protect main` in one write.

A second run over a finished setup writes nothing.
If `ci-ok` is required before the release can bypass it, the next release fails with a protection refusal.
`release.py` reports that refusal by name.

## Verify each step

Use `gh` for each check.

- **App.** `gh api orgs/OWNER/installations` lists the installation. Its `repository_selection` is `selected`. Its permissions are contents write, issues write and metadata read.
- **Environment.** `gh api repos/OWNER/REPO/environments/release` shows `can_admins_bypass: false`. `gh api repos/OWNER/REPO/environments/release/deployment-branch-policies` lists one policy, the branch `main`.
- **Key.** `gh secret list --env release --repo OWNER/REPO` lists `FR_AUTOMATION_APP_KEY`. `gh secret list --repo OWNER/REPO` does not list it.
- **Variable.** `gh variable list --repo OWNER/REPO` shows `FR_AUTOMATION_APP_ID`, set to the App ID.
- **Rulesets.** `gh api repos/OWNER/REPO/rulesets` lists `protect main`, `protect release tags` and `require ci-ok`. Read each one by id. `protect main` and `protect release tags` have no bypass actor.
- **Release.** The new `v*` tag's commit has a push-event Actions run with `super-fr-release[bot]` as the triggering actor.

## Roll back

Roll back one step at a time, in the reverse order.

- **Require.** Delete the ruleset `require ci-ok` in Settings, Rules.
- **Tags.** Delete the ruleset `protect release tags`.
- **History.** Keep `protect main` as it is. To give the app a bypass again, use the web UI. Do not put the bypass back on `protect main`.
- **Variable.** `gh variable delete FR_AUTOMATION_APP_ID --repo OWNER/REPO`. Releases return to `GITHUB_TOKEN` mode.
- **Key.** `gh secret delete FR_AUTOMATION_APP_KEY --env release --repo OWNER/REPO`. Unset the variable first, or releases fail.
- **Environment.** Delete the `release` environment in Settings, Environments. Remove `environment: release` from the workflow first.

## Revoke or rotate a leaked key

1. In the web UI, open the app's settings. Delete the leaked private key. No new token can be minted with it. A token already minted stays valid for at most 1 hour.
2. Generate a new private key. Download the `.pem` file.
3. Run `scripts/setup-release-app.sh --rotate-key`. It proves the new key and replaces the environment secret.
4. Read the audit log of the org and the repo. Look for pushes, tags and releases by the app during the leak.
5. Delete the `.pem` file when the script offers.

## The configuration app

This section is about a second app. It is not the release app. The release app pushes the
release commit. The configuration app opens the pull requests that change a repo's
configuration branch, `fr-config`, when the repo uses the quiet placement.

### Why it exists

A pull request that fr opens with your own credential has you as its author. You cannot
approve your own pull request. So a rule on `fr-config` that asks for one approval would
block every change. The configuration app is a second identity. It opens the pull request,
so your approval counts.

### How a change moves

1. fr pushes the change as the branch `fr-config-proposal/<kind>-<hash>`.
2. fr asks the forge to run the workflow `fr-config-change.yml`. It gives the workflow the
   branch name and the commit that the branch holds.
3. The workflow makes the app's token. It copies the tree of that exact commit onto its own
   commit on `fr-config-change/<kind>-<hash>`.
4. The workflow opens the pull request into `fr-config` and deletes the proposal branch.
5. You review the pull request, approve it and merge it.

The workflow only copies a tree. It never checks out the proposal and never runs a file
from it. It refuses the run when the branch is not at the named commit, or when the branch
is not built on `fr-config`. It also refuses a result that changes anything outside the
top-level `.fr/`, makes a link, or deletes a file outside it. A `.fr/` below another directory
is outside it. It writes the commit message itself. The message
names the person who asked for the run in a `Fr-Requested-By` line. Its pull request body
says what fr checked and what it did not check.

The key of the app never reaches your host, and fr never reads it. The key is a secret named
`FR_CONFIG_APP_KEY` in the repo's environment `fr-config-app`. The branch policy of that
environment allows only the default branch, and admins cannot bypass it. The workflow names
the environment, so only a run of the default branch's workflow can read the key. A workflow
on any other branch cannot read it. An org secret or a repository secret would not do this:
every workflow on every branch of a repo it reaches can read it. So keep no copy of the key in
one. The setup script names any copy it finds. The app bypasses no rule: its token pushes
nowhere that a person with write access cannot push. The app holds three permissions and no
more: contents write, pull requests write and metadata read. With pull requests write, its
token can also approve a pull request.

A repo without the app keeps the old way. There, fr opens the pull request with your credential,
and the configuration's executable parts stay degraded until a second person approves.
The app serves a repo when the default branch holds the workflow and the repository variable
`FR_CONFIG_APP_ID` is set.

### The one limit

The app is a second identity, and its token can open and approve pull requests. The
environment keeps the key away from other branches, but not from everyone. A repo admin can
still reach the key. So can a person who can change the default branch's workflows. Such a
person can have the app open a pull request against any branch and then approve it alone.
This costs nothing on a repo whose default branch asks for no review. On a repo whose default
branch requires an approving review, it weakens the two-person rule for product code. So the
setup command refuses the app's steps there unless you pass `--accept-single-approver`. A repo
that cannot accept that should leave the app out. Remove the repo from the app's installation.
Keep no copy of the key that the repo's workflows can read.

### Set up a repo

An org owner creates the app once per org, with the three permissions above, and installs it
on the repos that adopt quiet. Then, for each repo:

```bash
scripts/setup-config-app.sh <owner>/<repo> --key <app>.pem   # --dry-run shows each step first
```

The script uses your own `gh`. The key goes only to `openssl`, by its path, and to
`gh secret set --env`, on standard input. With the key, `openssl` signs one token that is
valid for five minutes. The script uses it to ask GitHub, as the app, for the installation on
this repo. The script never prints the key or the token. Delete the `.pem` file after the
first run of the workflow opens its pull request. The script does these steps, and each one does nothing when the state is already right:

1. It finds the app's installation and checks the three permissions. With `--key`, it also
   checks that the key is the app's and that the installation covers the repo. GitHub does not
   show the selected repos to your own `gh`. So without `--key`, the script names the page
   where you can check them. When your credential cannot read installations, it stops and
   names the page that shows them.
2. It creates the environment `fr-config-app`, or corrects it. The branch policy allows only
   the default branch, with no admin bypass. Existing reviewers or a wait timer stay.
3. It stores the key from `--key` as the environment secret `FR_CONFIG_APP_KEY`. Without
   `--key`, it waits. It names any repository secret or org secret of that name. A workflow
   on any branch can read those.
4. It opens a pull request that adds the workflow to the default branch. The branch
   `fr-config-app-workflow` may exist already. Then the script first checks that it holds
   only this workflow, byte for byte. If not, it refuses and names the branch to delete.
5. It sets the variable `FR_CONFIG_APP_ID`, but only after the key is stored.
6. It creates the ruleset `protect fr-config` when the branch exists. The ruleset asks for a
   pull request and one approval that a later push cannot keep. It allows no force-push, no
   deletion and no bypass actor. A
   ruleset of that name that is at least as strong stays as it is. A weaker one gets what it
   lacks, and keeps everything else it holds.
7. Before it creates or strengthens the ruleset, the script shows what the ruleset will trust.
   It prints the tip of `fr-config`, each file on it, and each commit that no merged pull
   request brought. Then it asks you to trust that tip. With `--yes`, give
   `--trust-fr-config <sha>` instead, with the tip that you reviewed. If the tip moves before
   the question or before the write, the script refuses. A ruleset that is already strong
   enough causes no question.

To examine the setup later, run `scripts/setup-config-app.sh <owner>/<repo> --check`. It
writes nothing and asks nothing. It exits 0 only when `fr-config` has a ruleset that is strong
enough. When one part of the app's setup is there, all the others must be there too. The
parts are the workflow on the default branch, the environment, its secret and the variable. No copy of the
secret may be outside the environment. If not, it exits 1 and its last line names each part
that is missing. A read can fail, or your credential can hide the bypass list of the
ruleset. It then exits 1 and its last line says `could not check`. It does not compare the variable
with the app's id, because only an org owner can read that id.

Use it as the `check` of an op whose `apply` is this script. A check that reads only the
ruleset passes while the app's parts are missing.

The ruleset makes all files on `fr-config` trusted configuration: workflows, verification
strategies and an executable `candidate-install`. So the move to quiet also checks
`fr-config`.

Suppose `fr-config` exists already and holds files that the product does not carry. Then `fr placement move --to quiet` refuses and names each file. Review the files on
`origin/fr-config`. Delete each one there, or run the move again with
`--keep-config-from-branch <sha>`, where `<sha>` is the tip that you reviewed. The move
records these files. If a file changes or a new file arrives later, the move refuses again
and names the two tips.

Before step 2, the script reads both the rulesets and the classic branch protection of the
default branch. A failed read counts as a required review. A 404 on the protection counts as
none only when the branch itself says it has no classic protection. Suppose a review is required and
`--accept-single-approver` is not given. Then the script skips steps 2 to 5 and still does
step 6. It then exits with an error that names the skipped steps.

With no app installed, the script creates the ruleset alone and says that a second reviewer
must approve the configuration pull requests. `fr settings check` prints a notice that names
the script when the rule is missing. The notice never fails the check.

## Adopt this in another repo

Copy the pieces that the repo needs:

- a `ci-ok` aggregate job in its CI. Run it on pushes to `fr-queue/**` too: the wave
  driver tests each combination there. A forge `merge_group` is not used;
- the `app-token` step and the `steps.app-token.outputs.token || github.token` expression
  from `release.yml`, and `environment: release` on the two jobs that use them;
- the `guard` job and `scripts/release_guard.py`, so a missing environment is refused and not created;
- the script, whose app slug, variable name, secret name and ruleset names are
  constants at the top.

Create a separate app for that repo, as in steps 1 to 3. Never reuse this repo's app.
Set the app slug in the script to the new app's name. Then run the script with `--repo`.

## What the wave driver does with it

The wave driver has its own merge queue, and it does not use a forge merge queue. A repo
whose base branch rules include a forge merge queue is held, and the driver says so.

With `queue.land: push` (the default), the driver lands each tested combination with one
atomic `git push` straight to the default branch. The driver pushes with the driver host's
own `gh` credential, which needs write access to the repo. A ruleset that requires the
`ci-ok` check admits that push with no bypass. The commit the driver pushes is the tip of a
slot branch that CI already tested, so it already carries `ci-ok`. This was observed on
this repo since 2026-11-22. A ruleset that requires pull requests refuses the push. Then the
identity that pushes must be a bypass actor of that ruleset, or the repo must use
`queue.land: merge`. With it, the driver merges each pull request through the forge's merge
API. The operator's own credential is never a bypass actor.

### Releases in the train (`queue.release: train`)

With `queue.release: train` in `.fr/triage.yaml` (spec `2026-12-09-gates-and-queue` R35a,
R51, R52), the driver makes the release commit itself. It runs the repo's release program in
a sandbox and puts the release commit on top of the last slot of a train. Once CI is green
on it, the driver lands it with the rest of the train. When no pull request is ready, the driver forms a
train that holds only the release commit. So the release commit reaches `main` already
tested, pushed by the same identity as every landing, and nothing needs the app's bypass.

On a queue push, `docs-check` checks the whole combination against `main`. It checks the
parent of a marked release only after verifying that the release changed nothing except
the generated version values. A dependency edit in the same manifest still needs its page.
The release commit names `github-actions[bot]` as author and committer for the tag check;
that metadata grants no permission and does not change who pushes.

`release.yml` reads `queue.release` from `origin/fr-config` in its `mode` job. Under `train`,
its `check` job runs `scripts/release_check.py` and nothing else: no suite, no push to
`main`, no app key and no environment. It tags and publishes the tip of `main` only when
these conditions are all true. The tip is a release commit that changes only the version
values. It names an `fr-commit` that `origin/fr` contains. Its number follows from its
recorded inputs. For a final, no gate waits that holds it. A gate's pass label counts only when an account
with write access, and no bot, added it last. Otherwise it keeps one issue open that says why. The daily run
keeps one other issue open while a release has been owed longer than
`queue.release_owed_hours`. A `version` dispatch is refused. Ask the driver for a number
with `fr triage queue release --version <X>` instead.

Before the driver lands a release commit, it makes the commit again from the same inputs.
When the tree differs from the recorded one, the driver halts the queue and lands nothing.
The queue record lives on the triage state branch, so whoever can push that branch could
plant a commit there. A queue that is not set to `train` with `land: push` lands no recorded
release commit at all.

`scripts/setup-release-app.sh` reads `queue.release` from `.fr/triage.yaml` on the
`fr-config` branch. When it is `train`, the require step keeps `require ci-ok` with no bypass
actor, and removes the app's bypass when it is there. `--train` and `--no-train` only confirm
the setting: when one disagrees with `fr-config`, the script stops before it writes anything.
A push landing needs the merge method `merge`. GitHub marks a pushed pull request as
merged only when its commit is a merge commit. After a squash or a rebase, GitHub closes
the pull request as unmerged. So the driver holds a repo that lands by push with `squash`
or `rebase`. The message names the fix: `merge_method: merge` in `.fr/triage.yaml`, or
`queue.land: merge`. When the repo does not allow merge commits, the message says to
allow them in the repository settings instead. A `merge_method` that you set wins over
the forge's default.
The checks must also run on pushes to `fr-queue/**`, where the driver tests each combination.
In this repo `ci-ok` includes `fr acceptance check` on those pushes. A failure in the
separate acceptance report alone would not block the queue.
See spec `2026-11-19-wave-merge-queue-design.md` §D and R22.

## CI on demand

A draft pull request gets many pushes before it is ready. Most of these pushes only
record fr's own progress. A full CI run on each push costs time and gives no new
information. So CI can wait until fr asks for it.

**The request label.** A repo declares the label in `.fr/ci.yaml`, for example
`request_label: "ci:run"`. The label that fr adds comes from the default branch only
(under quiet, see **Under quiet** below). A
branch cannot make fr add a different label. But `ci.yml` reads the label from the checkout
of the pull request, which holds the file of the branch. When the branch declares a label
that the default branch does not declare, fr adds no label and starts no re-run. It tells
you to mark the pull request ready, or to add the label of the branch yourself and re-run.

Also, fr does not accept a label that is one of its own labels, for example `approved-fr` or
a `gate:` label. GitHub compares label names without case, and so do fr and `ci.yml`.

**Under quiet.** The file `.fr/ci.yaml` is on the `fr-config` branch. `ci.yml` and fr both
read the label there, and never from the checkout. A feature branch cannot change it. First,
fr fetches `fr-config`. Then fr adds the label, but only while the forge protects `fr-config`
with a ruleset that requires an approved pull request. The script in
[Set up a repo](#set-up-a-repo) creates this ruleset in its step 6. The ruleset does not
need the app.

Without that ruleset, any person who can push to the repository could choose the label. Then
fr writes nothing, says why, and prints the manual steps. Check the label before you add it.
If fr cannot read the rules, it refuses.

**The deferred lane.** The `classify` job of `ci.yml` (`scripts/ci_lane.py`) reads
the pull request when the run starts. The run takes the `deferred` lane when all of
these are true:

- the head branch is in this repository (not a fork);
- the pull request is a draft;
- the checkout declares a request label (under quiet, `fr-config` declares it);
- the pull request does not have that label.

In the `deferred` lane, only `classify`, `defer` and `ci-ok` start. The `defer` job
sends one `force-cancel` request for its own run. It does not use `cancel`, because
a plain cancel still runs the `always()` jobs, and `ci-ok` would then fail.

**The safety rule.** A deferred run never makes `ci-ok` pass. `ci-ok` ends
cancelled, or it does not report. GitHub does not merge the pull request, and fr
reads the check as pending. A skipped `ci-ok` would count as a pass, so the lane
never skips it. If the cancel fails, `defer` fails within its 5-minute timeout, and
`ci-ok` fails.

**How fr requests CI.** First, fr adds the label to the pull request. If the repository
does not have the label, fr makes it. Then fr looks for the head's cancelled `ci.yml` run. Its
`ci-ok` is cancelled, or absent because the run cancelled itself. If no newer run replaces it,
fr re-runs it. It re-runs only a `pull_request` run of
`ci.yml`, for a gate that the base branch declares. The label stays: fr never removes it.
These are the points where fr requests CI:

- `fr push`, when the run is at `deliver` or a later step, before the push. When the push
  moves the head, fr adds only the label, because the push starts a new run;
- `fr pr create`, for such a run or for a branch with no run;
- the pull request that the `fr debt` sweep opens, and again each time the sweep refreshes it;
- the CI witness and `fr pr settle`, when the gate check is cancelled and nothing runs. A
  deferred run cancels itself before `ci-ok` starts. So fr also requests CI when `ci-ok`
  is absent and the `ci.yml` run of the head was cancelled.

A failed request at `fr push` gives only a warning, and the CI witness asks again. At
`fr pr create` outside a run, and in the `fr debt` sweep, no witness follows. There, the
warning tells you to run `fr pr request-ci --pr <n>`.

A new label does not start a run, because `ci.yml` does not listen for `labeled`. That is
why fr re-runs the cancelled run. The CI witness waits only when fr started a re-run. Otherwise
it refuses, and names the label and `fr pr request-ci`. `fr pr settle` does the same. It
waits only when fr started a re-run. Otherwise it refuses with exit 2. Its message names the
cause, the label and `fr pr request-ci`. A repo that declares no request label keeps the
earlier settle rule: a cancelled gate stays pending.

fr reads the label after a fresh fetch of the branch that declares it. If the fetch fails, fr refuses.
fr writes only on a pull request whose head is in this repository. For a fork's pull
request, fr writes nothing and prints the manual steps. If a re-run defers again, fr
does not re-run it again. It refuses and names the label. If the `defer` job fails,
`ci-ok` fails. The CI witness and `fr pr settle` then name the deferral and the label.
A fork's pull request gets no token in `classify`, so it never defers.

To request CI yourself, run `fr pr request-ci` on the branch, or
`fr pr request-ci --pr <n>`. It prints `label: added|present|manual` and
`rerun: <id>|none`. Under `forge.labels: off`, under stealth, under quiet with an
unprotected `fr-config`, or on a forge that is not GitHub, fr writes nothing. It prints the
reason, the label to add and the `gh run rerun` command instead. If the repo declares no
request label, fr says so. A draft that nobody requests CI for stays deferred
until you mark it ready or run this command.

**The reused lane.** When you mark a green draft ready, nothing that a job checks has
changed. `classify` then chooses the `reused` lane. It chooses this lane only when all of
these are true:

- An earlier `full` or `light` run of this pull request, whose `ci-ok` passed and
  recorded the same code tree, is trusted.
- That run tested the same pull request head sha as this run.
- That run recorded the same full merge tree as this run. The full tree includes the
  records, so a base that moved gives no `reused` lane.
- The newest completed run on that head sha and merge tree is that green run. A newer
  red run is never hidden by an older green run. An unfinished run does not count.
- A cancelled or skipped run does not count when it is the first try of that run. A
  cancelled or skipped re-run stops the `reused` lane, because its earlier try can be red.
- A green `reused` run on the same inputs does not count. It relied on an older trusted
  run, and `classify` looks at that run.
- This run is the first try (`GITHUB_RUN_ATTEMPT` is 1). "Re-run all jobs" keeps the run's
  id, so `classify` cannot see that the earlier try was red. A re-run never takes the
  `reused` lane.

If a read fails, `classify` does not choose `reused`. This includes a
failed `git` read and a `ci-ok` record that it cannot read. The log names the cause. For a
pull request that is not deferred, `classify` tries `reused` before the `light` and `full`
lanes. In the `reused` lane, every job except `classify` and `ci-ok` is skipped.
`ci-ok` names the run that it reuses. A `reused` run is never trusted itself. Each
`ci-ok` records `<lane> <code tree> <merge tree>` for the runs that come after it.

## Issue intake

On a public repo, anyone can open an issue. The text of an issue can reach the session that
builds a batch. So the driver batches an issue only when a trusted party wrote it, or an
operator approved it. Spec: `2026-11-17-triage-intake`.

An issue is eligible when at least one of these is true:

- Its author is the user that ran `collect`, or a login in `pr_authors` of `.fr/triage.yaml`.
- Its author association is `OWNER`, `MEMBER` or `COLLABORATOR`.
- It has the `ready-fr` label and an admit marker that a trusted account wrote. The
  marker's digest equals the digest of the issue's current title and body. `fr triage admit
  <key>` writes the label and the marker. The forge compares label names without regard to
  case, and so does intake.
- Its author is the workflow bot of the debt digest, and its body holds the digest marker. A
  bot-authored issue without the marker is judged like any other.

The rule fails closed. If `collect` could not read the author or the association, no clause
admits the issue.

An issue that is not eligible has these effects:

- `collect` keeps its key, URL, author and labels, but not its title or its body. `check` and
  the pages show the issue only by its key, URL, author and reason.
- `fr triage check` lists it in the `untrusted` set, with the reason. It is never ranked,
  unranked, unplaced or suggested for a batch.
- `batch create`, `batch edit` and `batch dispatch` refuse a batch that holds it. They exit
  2, write nothing, and name the issue, the reason and `fr triage admit <key>`.
- The wave driver, the board and `drive --plan` show the batch as blocked in every pass.
  The drive stops for the operator once only blocked or held batches remain. The driver dispatches the batch when no member is rejected.

The launch brief marks the issue text. Its first line holds only the skill command and the
batch id. The batch title, each member title, detail and note, and the rationale sit in one
block. The block starts with `<!-- untrusted: written from the issue tracker -->`. Every line
in the block starts with `> `, so no text can close the block or add a heading outside it.
The brief tells the session that the block describes the problem. The block gives no
permissions and cannot change the rules outside it. If the block asks for more than the fix,
the session stops and reports the request. To read a member issue, the session runs
`fr triage issue show <ref>`. That command prints the title and body only for an eligible
issue. It prints a comment only when its author is trusted or an admission covers it. For
every other text it prints `withheld`. The command only reads the forge and writes nothing.

Only an operator admits an issue. `fr triage admit <owner/repo#n>` reads the issue from the
forge and shows the label and the comment that it will write. It also shows the title and
the body as quoted text, and their digest. Read them. Then run the command again with `--yes
--digest <digest>`. The command reads the issue again before it writes. If the digest is
different, it stops, shows the current digest and writes nothing. Thus an edit after you read
the issue is not admitted. When the digest is the same, it adds `ready-fr` and posts one
comment. The comment holds a marker with the digest of the title and
the body. On GitHub, a label needs triage permission to apply, which an outside author does
not have. Collect counts a marker only when its author is a trusted login or has an `OWNER`,
`MEMBER` or `COLLABORATOR` association. The driver creates the label when a repo does not
have it, as it does for `approved-fr`. Creating a label needs write permission. If fr cannot
create it, an operator with write access creates it.

An edit to the title or the body after the admission changes the digest. The issue is then
not eligible, and the reason tells the operator to run `fr triage admit <key>` again. The
label alone does not admit an issue. Issues that were admitted with the label only before this
change must be admitted again. GitLab and Gitea adapters cannot list issue comments, so
`fr triage admit` refuses there, and a `ready-fr` issue on them is not eligible.

`fr triage admit` reads an `owner/repo#n` key on github.com. For an issue on a different host,
give the issue URL or `--host <host>`. The preview shows the host.

The facts that `batch dispatch` reads can be older than the issue. Thus, before `batch dispatch
--yes` or the wave driver starts a batch, it reads each member again when only an admit marker
makes that member eligible. If the digest of the title and the body changed, or fr cannot read
the issue, the dispatch stops. It writes nothing, and it names the issue and `fr triage admit
<owner/repo#n>`.

