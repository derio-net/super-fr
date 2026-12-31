---
title: "Merge protection for main"
tldr: |
  The queue lands trains that have passed ci-ok. The guarded release workflow only checks and tags them: no app key, no push to main, and no bypass.
standalone_style: broadsheet
covers:
  - scripts/setup-release-app.sh
  - scripts/setup-config-app.sh
  - scripts/fr-adopt-quiet.py
  - packages/fr/src/fr/commands/placement_cmd.py
  - scripts/workflows/fr-config-change.yml
  - .github/workflows/fr-config-change.yml
  - packages/fr/src/fr/config/change.py
  - packages/fr/src/fr/config/app.py
  - .github/workflows/release.yml
  - packages/fr/src/fr/triage/intake.py
  - packages/fr/src/fr/triage/label_trust.py
  - plugins/super-fr/hooks/lib/fr-approval-command.sh
  - plugins/super-fr/hooks/fr-approval-guard.sh
  - packages/fr-harness-core/src/approval.ts
  - scripts/ci_lane.py
  - .github/workflows/ci.yml
---

# Merge protection for `main`

Require `ci-ok` on an up-to-date branch, with no bypass. The queue tests each
combination on `fr-queue/**`, including its release commit when owed, before it
lands the train. `release.yml` does not create that commit or push to `main`.

<!-- site:illustration badge-gate -->

## Set up train protection

Run `scripts/setup-release-app.sh --repo OWNER/REPO --dry-run` to preview. Run
without `--dry-run` to apply; confirm each write. Declining a write stops the
script, and rerunning a completed setup writes nothing. Despite its historical
name, the script does not read or configure a release app.

Setup keeps additional protected branches and tags. Before proposing any write it
checks that each named ruleset targets the expected kind and explicitly includes
`~DEFAULT_BRANCH` or `refs/tags/v*`, as applicable. It stops on exclusions or a
conflicting scope. Review those rules yourself rather than replacing their scope.

It keeps these protections:

- The `release` environment allows the branch `main` alone, and admins cannot
  bypass its policy. The workflow guards on that policy but does not enter the
  environment.
- `require ci-ok` requires an up-to-date branch and has no bypass actor.
- `protect main` prevents force-pushes and deletion, with no bypass actor.
- `protect release tags` prevents moving or deleting `v*` tags, with no bypass
  actor. The checker can still create a tag.

Verify the environment and its deployment branch policies under Settings →
Environments, and verify all three active rulesets under Settings → Rules.
Do not add a bypass to fix a failed release: repair the failed check or update the
train and let CI run again.

## Adopting this in another repo

Run required checks on pushes to `fr-queue/**`, not just on pull requests. A
forge merge queue is not used. If you want the queue to make releases, set
`queue.release: train` and give it a release program. Adapt the guarded check
and tag workflow to your release format. `queue.release: none` or an omitted
`release:` runs the queue without releases. `queue.release: workflow` is retired:
the driver refuses that repo until you choose `train` or `none`.

These rulesets are also what lets a batch's green CI stay proof when `main` moves on
(queue-verified delivery, in the workflow shapes reference). fr reads them: a bypass actor on
any ruleset that supplies the strict gate rule or the force-push block, or a bypass list the
account fr reads with cannot see, keeps the current-base rule for new proof, and fr names that
fact. Proof already recorded under the queue is refused from then on, and a delivered batch that
relies on it is held until you restore the rule or its session delivers again. On
pull-request runs this repo's `ci-ok` prints the merge commit it tested as an
`fr-tested-merge` notice. In another repo, have every gate check's job print it too:
`echo "::notice title=fr-tested-merge::$GITHUB_SHA"`.

If you are retiring an old release app, first confirm the train protections and
check-and-tag workflow are in force. Then retire its unused credentials and
installation separately. Do not remove the `release` environment or change the
configuration app as part of that cleanup.

## Trust one quiet configuration commit

Prefer an enforced review rule. A private **github.com** repository may already
allow direct pushes to its default branch. In that case the owner can accept the
risk of **one exact `fr-config` commit**. The two branches move independently.
A writer could change an installer, direct a service to a different host, expose
profile secrets, or change which tests or merges count. An owner grant is not a
review, a GitHub permission or a promise to trust later commits.

Use a canonical HTTPS or Git SSH `origin` in a quiet checkout. Authenticate `gh`
as the personal owner or an active owner of the organization, not a collaborator,
repository administrator or bot. Git must be able to fetch. The credential needs
read access to the private repository, metadata, contents, branches and effective
rules. For an organization, it must also read your membership (for example
`read:org` with a classic token). Check organization SSO authorization.
The repository must be active. Both its actual default and `fr-config` must be
unprotected, including classic protection and rulesets. Only the specific GitHub
Free private-repository rules limitation counts in place of empty rules, never
a generic 403, 404, missing permission or a partial rule. Do not remove protection
to qualify. Set up full enforcement instead.

```sh
fr settings trust
git fetch origin refs/heads/fr-config:refs/remotes/origin/fr-config
tip=$(git --no-replace-objects rev-parse refs/remotes/origin/fr-config)
git --no-replace-objects ls-tree -r "$tip"
git --no-replace-objects show "$tip:.fr/settings.yaml"
```

Compare the full SHA with `observed`. Inspect **every file** in that tree, not
just the last diff. Use `git --no-replace-objects show "$tip:<path>"` for each.
Only if you accept those exact contents:

```sh
fr settings trust --grant --expect "$tip"
fr settings trust
fr settings trust --revoke
```

Inspection shows enforcement, owner grant or neither, and the stored and observed
commits. The last command removes the grant locally, even offline. The private
record under `~/.config/fr/config-trust/` belongs to this user on this machine;
do not commit it, share it or link it into a checkout. It cannot protect against
an already compromised user account. Neither `fr` artifacts nor a profile, PR or
environment setting can authorize a commit.

fr checks identity, policy and the tip again on use. A changed tip, transfer,
different account or new default invalidates the grant. If a read fails, check
`gh auth status --hostname github.com`, permissions, origin and connectivity;
inspect again and review the new tree before renewing. `--no-fetch` for placement
does not make stale configuration executable. Configuration changes still use
pull requests. This grant covers executable profiles, workflows, strategies,
candidate install, ops configuration, the [stations file](stations.md) that
selects access, guarded CI settings and guarded triage
values. It does **not** replace ops trust, authorize dispatch pins, select
`triage.state_repo`, or allow fr to write a CI request label. Those last three
still require enforcement under quiet. The [shared `fr` history](fr-writer-trust.md)
has different guarantees. The rollout script's `--trust-fr-config` below is a
separate confirmation for setting up rules, not this grant.

## The configuration app

The optional configuration app opens the pull requests that change a repo's
configuration branch, `fr-config`, when the repo uses the quiet placement. It
does not make or tag releases.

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

Without the app, fr opens the pull request with your credential. Under enforced review
another person must approve it. On an eligible unprotected quiet repository, the
[local grant](#trust-one-quiet-configuration-commit) can authorize a commit already
on `fr-config`; it neither approves nor merges the pull request.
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

After `fr settings init` sets up quiet on a fresh origin, it reports whether the
`fr-config` rule is missing, separately from the optional app. It reports an unknown when
it could not check the forge. It creates `fr-config` and `fr` together in one push, or
neither. It refuses an origin with a separate or second push URL. For an origin that is a
local path, it asks no forge and names no path.

To protect the branch alone, run `scripts/setup-config-app.sh <owner>/<repo> --rules-only`
and review the tip it shows you. It runs only the ruleset (step 6 below) with its tip
review (step 7). It never reads or changes the
app's installation, environment, key, workflow or variable, so an app that is installed
stays as it is. `--rules-only --check` checks the ruleset alone.

If you also want the app, an org owner creates it once per org, with the three permissions
above. The owner installs it on the repos where it will open configuration changes. Then, for
each such repo:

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

### Inventory and adopt quiet across an organization

Use the scripts in a complete checkout or the installed marketplace copy. You need
Python 3 and the matching installed `fr` on `PATH`, with its Python interpreter beside it.
You also need Git with an identity and working HTTPS credentials, and a recent `gh` with
`--slurp`.
Log in beforehand with access to every repository you intend to cover. The list
can only include repositories visible to that login. Allow reads of branches,
trees, PRs, rules, protection and Actions variables. Setup also needs Bash, `jq`,
`openssl`, `curl` and permission to administer the relevant rules and, only if
chosen, the app. An ops terminal may have only `PATH` and `HOME`: do not rely on
an SSH agent or token environment variables.

```bash
python3 scripts/fr-adopt-quiet.py
python3 scripts/fr-adopt-quiet.py --redacted
python3 scripts/fr-adopt-quiet.py --yes
```

Enter organization names at the terminal, separated by spaces, or pass them as
arguments. Without `--yes`, the script reads the forge and local state but makes
no clone, plan or log. It checks the default branch for devcontainer profiles and
current or archived plans, and looks for the quiet switch. An unreadable or
truncated answer is not proof of absence. `native-preflight` means the move must
still check the local clone, workspaces and any other configured state stores.
Resolve open artifact branches, in-flight work, pending bookkeeping PRs and
unreleased fragments first. The review flag describes the default branch; app
presence means the workflow and repository variable are visible, not that the
app's credentials were tested.
The inventory exits nonzero if any listing or repository is unreadable, or any
repository is blocked. Resolve these before using the inventory as proof.

An unreadable row names a fixed code, in redacted output too:

| Code | Meaning | What to do |
|---|---|---|
| `rate-limited` | GitHub's rate limit (HTTP 429, or a rate-limit 403) | wait for the quota, then run again |
| `sso` | the organization's SAML single sign-on refused the login | authorize the login for that organization |
| `forbidden` | any other HTTP 403 | grant the login read access to what the table above lists |
| `not-found` | an HTTP 404 the codes below do not explain | check the repository and the login's access |
| `tree-missing` | the default branch exists but its tree answers HTTP 404 | check content access; this is not proof that the repository is empty |
| `default-missing` | no branch is the default branch | fix the default branch |
| `unreadable` | any other failed or malformed answer | consult the private log of an `--yes` run |

A repository is left out as empty only when it lists no branch and GitHub answers
that its Git repository is empty. A size of zero or a missing tree is never enough.

Two answers are facts, not failures, and the script matches both exactly. A
private repository on GitHub.com may answer a branch-rules read with an HTTP 403.
That answer asks you to upgrade the plan or make the repository public. The row
then shows `rules-plan` for the effective rules of `fr-config` or the default
branch. It shows `protection-plan` for classic protection of the default branch.
The branch itself must then also say it is unprotected. No rule applies there, so
the row also shows `missing-rule`. That is never protection. An owner's personal
grant from `fr settings trust` does not change it. `--yes` refuses such a
repository with `rules-plan` before any step. The rule it would end with cannot be
written there. The same notice on another host or a public repository stays
unreadable, as does any other 403. A branch may share no commit with the default
branch: GitHub's comparison then answers HTTP 404 with no common ancestor. The
script holds such a branch as `unrelated-history`, since its pending work is
unknown. A 404 on classic protection means there is none, if the branch confirms
that classic protection is off. Any other 404 stays unreadable.

A retained queue slot (`fr-queue/<scope>/slot-<k>`) that the default branch
holds is idle. A release train builds each slot on the combination of the slot
before it. It does not build on that slot's release commit. So the earlier slots
of a landed train keep their release commits. The script stops holding such a
slot only when all of these hold:

- Every copy of the scope's `fr-triage/<scope>` state that it finds is readable.
- Every copy states the same facts, the next four items.
- No train is open.
- The slot's last use built that release commit.
- The train that built it landed the slot's entry and then ended.
- Nothing lost or used the slot since.
- The default branch holds the recorded combination and lacks only the slot's tip.
- That tip is the queue's release commit on that combination, at the recorded version.
- The tip changes only paths that the train's landed release also changed.

Every other slot is held as `queue`. The inventory never deletes a slot.

`--yes` asks **which repositories** to select; there is no implicit “all”. Off
a terminal, name the organizations and use `--only owner/repo,owner/other`.
For each selection, the script reads the remote again. Even a quiet installation
with effective protection gets a read-only `--check --rules-only`. If this cannot
verify the named `protect fr-config` ruleset, the script reports `rule-unverified`
and counts it separately among pending repositories. It does **not** rewrite the
rule or set up an app. This can happen when an organization or differently named
ruleset supplies protection. In the repository and organization ruleset settings,
inspect every active rule targeting `fr-config`, including inherited rules. Confirm
that no actor can bypass the required review, force-push or deletion
restrictions. Ask a ruleset administrator if the bypass lists are hidden. A
manual check does not override the script's nonzero result for automated proof.

Existing product inputs (including settings and carried configuration)
go through `fr placement move --to quiet`; only an
empty start uses `fr settings init`. When the move pauses, merge the configuration
PR first, then retry. Review and land the removal draft from
`chore/fr-placement-move-to-quiet` too. Before proposing removal, the move checks
the carried files against `fr-config` again. If a file changed or went missing,
restore the expected copy by reviewed change before you retry.
A standalone move prints the PR command: `fr pr create` under `git.pr: auto`, and
under `ask` the `--open-removal-pr` command below. Adoption explicitly asks
`fr placement move --to quiet --open-removal-pr OWNER/REPO@SHA` to open the
verified removal as a draft. With `git.pr: ask`, retry at a terminal to approve
it. A change to either tip or the configuration during approval stops the
attempt; an existing matching PR is reused.

Missing protection uses `--rules-only`. Review the tip at the terminal, or provide
`--trust-fr-config owner/repo=SHA` for the **exact** tip already reviewed. No tip
is trusted automatically. Accepting the optional app is a separate choice for each
repository (`--app owner/repo` with `--only`). Install the app on that repository
first. Use the terminal to provide a key path on first setup. The rollout never
accepts a single approver on your behalf. Complete a partial app setup separately
using the procedure above and merge its workflow PR before retrying.
Use `--no-app owner/repo` with `--only` to withdraw a saved choice. This does
not remove an installed app. The summary counts the choices still on file,
not just fresh approvals. An initial setup leaves `fr-config` unprotected
until you review its tip and run the rule step.

Clones and private plans and logs stay under `$XDG_STATE_HOME/fr/adopt-quiet`
(default `~/.local/state/fr/adopt-quiet`), outside any repository. Keep them for
retries. On a non-interactive refusal, consult `adoption.log` privately for the
reader or command diagnostic. An interrupted write may have landed: check the
remote before retrying. Do not edit the clone or its checkpoint. An unexpected
origin, a dirty clone, an uncorroborated move or missing evidence requires investigation, not
another migration. **There is no undo.** Repair forward in the original clone
and retry the same selection. A refused or pending step stops that repository;
the others continue and the command exits nonzero. A retry checks the remote
again. The current default branch must contain the removal merge and no longer
hold the inputs. The private plan keeps the expected settings text so a retry
can check every carried setting on `fr-config` even after removal.
A retry follows advances to the default branch and appends to `fr` without
forcing either. An updated draft must still remove exactly the expected files
and change nothing else. Once that merge and the carried files are verified,
later reviewed configuration changes do not reopen the move.

For a proof note, copy **only** the single `summary` line from the redacted
inventory. After all selected work finishes, run the same apply directly a
second time. Record only its anonymous summary with the app choice counts,
`pending=0`, `rule-unverified=0` and `changed=0`. Keep names, paths, command
arguments, branch tips, logs and raw terminal output out of tracked evidence.

## What the wave driver does with it

The wave driver has its own merge queue, and it does not use a forge merge queue. A repo
whose base branch rules include a forge merge queue is held, and the driver says so. The
driver serves only a repo whose placement is quiet or stealth: it refuses a repo under the
`repo` placement and names `fr placement move --to quiet`. Its settings, `queue:` among them,
are in `.fr/triage.yaml` in the repo's configuration space, the `fr-config` branch under
quiet.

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
a sandbox and puts a release commit on top of each slot of a train. Once CI is green, the
driver lands the train up to its last green slot, with that slot's release commit. When no pull request is ready, the driver forms a
train that holds only the release commit. So the release commit reaches `main` already
tested, pushed by the same identity as every landing, and nothing needs the app's bypass.

On a queue push, `docs-check` checks the whole combination against `main`. It checks the
parent of a marked release only after verifying that the release changed nothing except
the generated version values. A dependency edit in the same manifest
still needs its page edited or stamped.
The release commit names `github-actions[bot]` as author and committer for the tag check;
that metadata grants no permission and does not change who pushes.

`release.yml` reads `queue.release` from `origin/fr-config` in its `mode` job. Under `train`,
its `check` job runs `scripts/release_check.py` and nothing else: no suite, no push to
`main`, no app key and no environment. It tags and publishes the tip of `main` only when
these conditions are all true. The tip is a release commit that changes only the version
values. It names an `fr-commit` that `origin/fr` contains. Its number follows from its
recorded inputs. Under quiet, the forge's push log says where `fr` stood for each merged
pull request. The notes hold only summaries of the fragments read there. For a final, no gate
waits that holds it. A gate's pass label counts only when two
things are true. An account with write access, and no bot, added it last. A `fr:gate-pass` comment
for that gate by such an account is on the pull request ([what a pass label
needs](explainers/fr-exit-gates.md#what-a-pass-label-needs)). The job reads `forge.comments` from
`.fr/settings.yaml` on `origin/fr-config` when that file says `placement: quiet`, else from the
checkout; under `forge.comments: off` the label alone counts. When `origin/fr-config` is missing
or the setting cannot be read, the gate state is unknown. When a check fails, it keeps one issue
open that says why.
Once the tip is tagged, it checks the `fr_version` floors added since the previous final.
Each floor above that final must name the released final, also for an RC. A mismatch never
blocks the tag. The job fails once and files one issue for that release naming each floor.
A later run over that tag finds the issue, open or closed, and passes without writing. The daily run
keeps one other issue open while a release has been owed longer than
`queue.release_owed_hours`. A `version` dispatch is refused. Ask the driver for a number
with `fr triage queue release --version <X>` instead.

Before the driver lands a release commit, it makes the commit again from the same inputs.
When the tree differs from the recorded one, the driver halts the queue and lands nothing.
The queue record lives on the triage state branch, so whoever can push that branch could
plant a commit there. A queue that is not set to `train` with `land: push` lands no recorded
release commit at all.

The check job needs the environment guard, reads gate facts with the workflow token,
and passes them to `fr release status` and `fr release fragments` without credentials. A failed tag or
publication can be retried by the next run. The old queue hold never vetoes the tag.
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

## Who approves a merge

The wave driver merges a pull request only when it carries an `approved-fr` label that counts.
In a repo with no list of approvers, the login that added the label last decides. The label counts
when that login has write access to the repo and is not a bot. Your coding sessions usually have
write access too. So a session can approve its own pull request there.

To keep approvals to yourself, name who approves in `.fr/triage.yaml`, in the repo's
configuration space (the `fr-config` branch under quiet):

```yaml
approvers: [your-login]
pr_authors: [your-login, sessions-login]
```

In a repo with the list, the login that added `approved-fr` last must be on the list and have
write access. The driver checks this on every pass, also for an approval it recorded before. The
one exception is an approval that you ask for in advance, below.

- **The label does not count.** The driver leaves it on the pull request, ends the recorded
  approval, and says why.
- **The driver cannot read who added the label, or which commit was labelled.** The approval does
  not count on that pass, and its record stays. The next pass reads it again. If a read failed for
  a pull request in a train, the train stays as it is and lands nothing until then.
- **The list is empty, or is not a list of names.** The file is invalid. The driver then merges
  nothing in that repo and says why.

Logins are compared without case.

### Set up two logins

The list helps only when the sessions do not use your login. Do these steps in this order:

1. Under quiet, set up the review rule on `fr-config` first: `scripts/setup-config-app.sh
   <owner>/<repo> --rules-only`. The notes below say what it does and does not give you.
2. Create a second forge login for the sessions and give it write access to the repo.
3. Install an fr that knows the list on every host that drives the repo. An older fr ignores the
   key. A driver on it still accepts a label from any login with write access.
4. Add both logins to `pr_authors`. A list there replaces the default, which is the login that
   ran `fr triage collect`. Without the sessions' login on it, their pull requests are not
   accepted.
5. Add `approvers:` with your login, through a reviewed change.
6. Switch the sessions to the second login, and the driver too. The driver's login must not be on
   the list. Use the sessions' login, or one more login of its own.
7. Look at every open pull request that carries `approved-fr` or `preapproved-fr`. Remove each
   label that you did not add yourself. Until step 6 the sessions used your login, so their labels
   look like yours.

About the review rule in step 1:

- Under quiet, `pr_authors` and `queue` are read only with that rule or with an
  [owner grant](#trust-one-quiet-configuration-commit). A grant ends when the driver stops
  running as the owner. Then nothing merges.
- If your GitHub plan allows no such rule, the driver must keep the owner's login. Move only the
  sessions in step 6, and renew the grant after each change to `fr-config`.
- The rule asks for one approval and does not say whose. Any login with write access can give it.
  So the sessions' login could approve a change to `approvers:`. Read
  [a change to the list](#what-the-list-does-not-stop) for what to do about it.

Read this if the driver must keep the owner's login and that login is on the list. A label that the
driver adds then counts by itself, as yours does. In that case `preapproved-fr` still decides
whether the driver approves a new head. But an approval the driver made stays when you remove
`preapproved-fr`. To take it back, remove `approved-fr` too.

An orchestrator that you trust to approve can have a login of its own. Put that login on the
list. Do not put the sessions' login on it.

### Approve in advance

The driver itself approves a pull request only when you ask for it in advance, with `fr triage
queue add --preapproved`. In a repo with the list that also needs a `preapproved-fr` label that a
login on the list added last. This label is created in the repo for you, but fr never adds it to
a pull request.

While the label counts, the driver checks and approves each green head. It adds `approved-fr` when
that label is not on yet. Such a recorded approval counts whoever added `approved-fr`. When you
remove `preapproved-fr`, it ends on the next pass, unless a login on the list added `approved-fr`.

After a later push, a page you draw does not show the approval as counted, because it compares no
diff. It says that this was not read, and asks you for nothing. This is also true after a clean
merge of the default branch. The driver's pages show what the driver last decided for the pull
request, until the head or the labels change. They do so also when its last pass did not read the
repo.

### What a session on a run may not type

A session that works on an fr run may not merge or approve its own work. On Claude Code,
OpenCode, omp and Hermes, a guard refuses it these `gh` commands:

- `gh pr merge` (`--disable-auto` passes), and `gh pr ready` without `--undo`;
- `--add-label`, or `--label` on a new PR or issue, with one of these labels: `approved-fr`,
  `preapproved-fr`, a gate's pass label (`gate:<gate>-passed`) or the old `fr-queue:release`;
- `--remove-label` with a gate's hold (`gate:<gate>`, not a pass);
- `gh label delete`, `gh label edit` and `gh label create --force` of any of these labels;
- `gh api` with a write to a pull request's merge route;
- `gh api` with a write to an issue's `labels` route that names one of these labels;
- `gh api` with a write to that route that replaces or clears the whole set, or deletes a gate's
  hold;
- `gh api` with a GraphQL mutation that merges, queues, marks ready or changes labels.

For `gh api`, the guard looks for the label or the mutation in the whole command. So it also sees
one passed by stdin or a variable.

The guard looks for `gh`, also by its full path, where a command starts:

- on a line of its own, or after `;`, `&&` or `|`;
- in `$(…)` or backticks;
- behind variable assignments;
- behind `env`, `command`, `exec`, `nohup`, `time`, `timeout`, `sudo`, `xargs` or `uv run`;
- in the command given to `sh -c`, `bash -c`, `zsh -c`, `eval`, `fr isolation exec` or `fr hosts run`;
- in a heredoc that `sh`, `bash` or `zsh` reads.

These pass:

- other quoted text, such as a search for `gh pr merge`, or a commit message or PR body that
  names it;
- a heredoc written to a file;
- reading a pull request, removing `approved-fr`, and `gh pr ready --undo`;
- fr's own commands (`fr gate pass`, `fr triage batch merge`).

#### Which sessions work on a run

On **Claude Code, OpenCode and omp**, a session is on a run in three cases:

- **Its pipeline is live.** It loaded fr-goal, fr-brainstorming or fr-execute. The pipeline lists
  every workspace of the repo that the session was bound to, also one that another session made.
  It is live until all of them are gone. One that lists none stays live for the session.
- **It is bound to an fr workspace that still exists.** `fr isolation up`, `fr isolation exec`,
  `fr isolation attach` and `fr run start` bind the session that runs them. This is so even when
  `exec` runs a single read. A subagent's `fr isolation up` on Claude Code binds the session that
  started it. By contrast, `fr isolation status` binds nothing.
- **Its own directory is inside an fr workspace.**

A subagent counts as the session that started it. When none of the three can be read, the command
passes.

**Hermes** records no pipeline and no binding. So the guard refuses the command in two cases:

- the session's directory lies in an fr workspace;
- any line of the command starts with a `cd` into one.

It does not work out which of these directories the `gh` runs in.

#### The way out

The refusal says which case it is, and that the step is yours, or a session's outside the run. It
also names the way out, for a session whose work in the workspace is over:

- **Bound:** `fr isolation detach --session <id>` unbinds it. This does not end a live pipeline.
- **Pipeline live:** use a new session, which works on no run. The other way is
  `fr isolation down --branch <branch>`, which removes a workspace. The pipeline ends with the last
  one it lists. Use it only for a workspace that is this session's own and whose work is over. It
  may be another session's.

When you ask an orchestrator to merge, run it in a session that works on no run. On Hermes, run
the command from outside any checkout, with no `cd` into a workspace. In a base clone, Hermes'
isolation guard refuses a plain `gh pr merge` or `gh pr ready`. A command that you type yourself
with `!` in omp is never refused.

#### What the guard does not see

The guard catches a habit. It is no boundary. It does not see:

- a script file, a shell function or alias, or another program that calls the forge;
- a command sent elsewhere or through another program: `ssh`, `docker exec`, `find -exec`,
  `echo … | bash` or `bash <<< …`;
- a heredoc for a program other than `sh`, `bash` and `zsh`;
- a `$(…)` in a heredoc that no shell reads;
- a label held in a shell variable (`gh pr edit 5 --add-label "$L"`);
- a `gh` behind a wrapper option that takes a value (`timeout -s KILL 30`, `xargs -d`,
  `uv run --package`);
- a shell's heredoc with a redirect or a `-` before it (`bash 2>&1 <<EOF`, `bash - <<EOF`);
- through `gh api`, a change of a label's definition, or a body that comes from a file;
- through `gh api`, a change of the labels as a field of the issue itself (`PATCH …/issues/5`).

On Hermes, the guard sees a `cd` into a workspace only by a plain or quoted path, `~` or `$HOME`.
It does not see one with:

- an option (`cd -P`, `cd --`);
- an escaped space or another variable;
- a path relative to an earlier `cd`.

A session that works on no run may still remove a gate's hold. That opens the gate of a run that
published no obligations.

### What the list does not stop

- **A change to the list.** Anyone who can change the branch that holds it without a review can
  add a login. The next section says what to do.
- **A direct push.** An agent whose login may push to the default branch can still push a commit
  that passed the required checks. Only the branch's rulesets stop that.
- **Your own browser or token.** An agent that controls a browser where you are logged in, or
  that can read your token, acts as you.

So the list stops a careless session. It is not a boundary against an agent that sets out to get
around it.

#### Protect the list itself

The list is only as safe as the review rule on the branch that holds it. It is obeyed also when
the branch has no such rule. To ignore it would let every login with write access approve.

The rule that `scripts/setup-config-app.sh` makes takes an approval from any login with write
access, other than the one that pushed last. The sessions' login has write access. So it can
approve a change to `approvers:` that another login opened, for example one that comes through the
configuration app.

- **In an organization,** add a required reviewer to the `pull_request` rule of the `fr-config`
  ruleset. Name a team that holds only you, for the files `.fr/**`. The script keeps that setting
  when it runs again.
- **In a repo that a person owns,** GitHub has no way to keep a login with write access from
  approving. Read every change to `fr-config` before it merges.

A `CODEOWNERS` file with "Require review from Code Owners" does not work here. GitHub reads that
file only from the root, `.github/` or `docs/` of the branch. But `fr-config` holds only `.fr/`,
and fr refuses to adopt or push one that holds anything else.

## CI on demand

A draft pull request gets many pushes before it is ready. Under the `repo` placement, most of these pushes only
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
- That run recorded the same full merge tree as this run. The full tree includes all of the
  base, fr's records too under the `repo` placement, so a base that moved gives no `reused`
  lane.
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

- Its author is the user that ran `collect`, or a login in `pr_authors` of `.fr/triage.yaml`
  (in the repo's configuration space: the `fr-config` branch under quiet).
- Its author association is `OWNER`, `MEMBER` or `COLLABORATOR`.
- It has the `ready-fr` label and an admit marker that a trusted account wrote. The
  marker's digest equals the digest of the issue's current title, body and outside comments.
  `fr triage admit <key>` writes the label and the marker. The forge compares label names
  without regard to case, and so does intake.
- Its author is the workflow bot of the debt digest, and its body holds the digest marker. A
  bot-authored issue without the marker is judged like any other. fr knows the bot as
  `github-actions[bot]` or `app/github-actions`. It also knows it as `github-actions`, but only
  on a record that says the account is a bot. A user account named `github-actions` is judged
  like any other author.

`pr_authors` also decides two forge writes outside triage. `fr debt issue` edits or closes a
debt issue that a listed login wrote. The gate backfill, and the closing of its trackers at a
gate pass, treat a listed login's trackers and comments as fr's own. A listed bot (`x[bot]` or
`app/x`) matches only a bot account.

The rule fails closed. If `collect` could not read the author or the association, no clause
admits the issue.

An issue that is not eligible has these effects:

- `collect` keeps its key, URL, author and labels, but not its title or its body. `check` and
  the pages show the issue only by its key, URL, author and reason.
- `fr triage check` lists it in the `untrusted` set, with the reason. It is never ranked,
  unranked, unplaced or suggested for a batch.
- `batch create`, `batch edit` and `batch dispatch` refuse a batch that holds it. They exit
  2, write nothing, and name the issue, the reason and `fr triage admit <key>`.
- The wave driver, the board and `fr triage batch drive` without `--yes` show the batch as
  blocked, on each pass that is not quiet.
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
forge and shows the label and the comment that it will write. It also shows the title, the
body and each comment by an outside author as quoted text, and their digest. Read them. Then run the command again with `--yes
--digest <digest>`. The command reads the issue again before it writes. If the digest is
different, it stops, shows the current digest and writes nothing. Thus an edit after you read
the issue is not admitted. When the digest is the same, it adds `ready-fr` and posts one
comment. The comment holds a marker with the digest of the title, the
body and the outside comments. On GitHub, a label needs triage permission to apply, which an outside author does
not have. Collect counts a marker only when its author is a trusted login or has an `OWNER`,
`MEMBER` or `COLLABORATOR` association. The driver creates the label when a repo does not
have it, as it does for `approved-fr`. Creating a label needs write permission. If fr cannot
create it, an operator with write access creates it.

An edit to the title or the body after the admission changes the digest. So does a new, edited
or deleted comment by an outside author. The issue is then
not eligible, and the reason tells the operator to run `fr triage admit <key>` again. The
label alone does not admit an issue. Issues that were admitted with the label only before this
change must be admitted again. GitLab and Gitea adapters cannot list issue comments, so
`fr triage admit` refuses there, and a `ready-fr` issue on them is not eligible.

`fr triage admit` reads an `owner/repo#n` key on github.com. For an issue on a different host,
give the issue URL or `--host <host>`. The preview shows the host.

The facts that `batch dispatch` reads can be older than the issue. Thus, before `batch dispatch
--yes` or the wave driver starts a batch, it reads each member again when only an admit marker
makes that member eligible. If the digest changed, or fr cannot read
the issue, the dispatch stops. It writes nothing, and it names the issue and `fr triage admit
<owner/repo#n>`.

