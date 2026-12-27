---
title: "Protecting quiet history without blocking writers"
tldr: |
  Audit the shared fr branch for protection against deletion and history rewrites.
  Normal writers still push directly. A fast-forward can replace a release fragment.
  A release and an approval are bound to the fragment the push log places.
standalone_style: broadsheet
covers:
  - scripts/check-fr-history.py
  - packages/fr/src/fr/git_policy/push.py
  - packages/fr/src/fr/git_policy/vouch.py
  - packages/fr/src/fr/placement/move.py
  - packages/fr/src/fr/placement/move_write.py
  - scripts/changes.py
  - scripts/release_check.py
  - packages/fr/src/fr/release_fragments.py
  - packages/fr/src/fr/placement/pushlog.py
  - packages/fr/src/fr/placement/release_reader.py
  - packages/fr/src/fr/triage/approved_fragment.py
---

# Protecting quiet history without blocking writers

Under quiet, features share the `fr` branch. It is a working log, unlike `fr-config`,
where fr proposes changes by PR. A PR per update would interrupt ordinary bookkeeping.
Even enforced history protection on `fr` cannot authorize executable configuration.
A [local owner grant](merge-protection.md#trust-one-quiet-configuration-commit)
covers only one `fr-config` commit, never the `fr` log or its writers.
**Proposal (#2006): protect the branch history, not every edit.** The command applies
no policy. Adoption needs a separate operator decision.

## Audit one GitHub repository

```sh
python3 scripts/check-fr-history.py --proposal
python3 scripts/check-fr-history.py OWNER/REPO
```

The first command prints JSON offline. It proposes one active branch ruleset for
`refs/heads/fr` only. It has no exclusions or bypass actors. The only restrictions
are `deletion` and `non_fast_forward`.

The second command uses `gh` to read github.com. Give the repository explicitly.
Use an account that can see bypass actors. Do not paste credentials into the command
or the audit record.

| Exit | What you know | What to do |
|---|---|---|
| 0 | One matching repository ruleset enforces both restrictions. Its bypass list is visibly empty. The audit found no extra rule types or classic protection. | Record the ruleset ID. Test ordinary writes. This is not a permission check. |
| 1 | No such pair, a known bypass, or other constraints. Even a verified pair with extra rules or classic protection needs review. | Check the reason. Keep stronger protections. Investigate direct writes separately. |
| 2 | Bad arguments, missing tool, branch not visible, failed read, inconsistent data or unknown bypass status. | Resolve the uncertainty. Repeat the audit. A 404 need not mean the branch is absent. |

The audit checks the `fr` branch name and classic `protection.enabled`. It reads all
pages of `rules/branches/fr` and repository `rulesets/{id}` details for effective pairs.
A `protected` badge does not prove this policy. Neither do inherited or broader rules,
or the right rules split between two rulesets.

A visible bypass disqualifies that ruleset. A hidden list proves nothing. In either
case, another ruleset can still prove the floor independently.

Malformed or contradictory evidence stops the audit with exit 2, even if another
ruleset looks valid. For example, `[null]` is not a list of actors. A deploy key
can have a null `actor_id`, but the entry must identify the actor type. An inherited
organization rule must name the repository owner. An unprotected branch cannot
report effective rules. These reads happen at different times. Repeat the audit
after policy changes.

## What still needs trust

A writer can still append a commit replacing or deleting any file, including evidence
from another feature. Ancestors stay reachable. The latest contents need not be honest.
`fr push` vets pending commits locally and sends the exact vetted metadata tip. A
different client need not perform those checks. Administrators can change the rules.

Prefer quiet for a schema 2 workflow: a step that changes only state publishes `fr`
alone without requesting product CI. With changed code, the two branches move
together. If a boundary waits for permission or the remote refuses the pair,
other features cannot push it for you. Resume the owning run with `fr run advance`
in its original workspace before pushing other work.

A product repository's commit hooks are not a guard on `fr` or `fr-config`.
Linked worktrees share the default hooks directory. These branches lack the
product files those hooks expect. For its own placement commits, fr skips hooks
but keeps Git's signing settings. The initial migration copy is an unsigned Git
object. Product commit hooks and pre-push checks still run.

An update restriction would narrow who can push, not what an allowed account can
write. A shared account does not identify a session. Inventory host, cloud, gate,
close-out and maintenance writers before considering that option. Use a **separate**
ruleset so writer exceptions cannot bypass history protection. The proposal adds
no update restriction, PR, check or signature requirement.

A hand-added `gate:…-passed` label is forge state, not a push. No branch rule prevents
it, but alone it passes nothing. A pass label counts only with fr's `fr:gate-pass` comment by a login
with write access ([what a pass label needs](explainers/fr-exit-gates.md#what-a-pass-label-needs)).
This stops a careless swap. It does not stop a login with write access that also writes that
comment by hand, and under `forge.comments: off` the label alone still counts. Keep this risk
visible on #2006.

Issue #1798 concerns who can authorize a merge, not enforcement of those labels.

The triage driver judges a merged pull request's gates by the `fr` commit it landed with
(#1954). The forge's push log of `fr` names that commit, and the forge sets its times, so a
backdated commit date moves nothing. The log proves where the branch stood only while old
commits of `fr` cannot be removed: that is the ruleset above (#2006). Without it a writer can
rewrite the branch so that the commit the log names is no longer in its history. The driver
then cannot tell the landing, passes nothing and reports the gate as held. The driver keeps the
commit it found in its triage state, which nobody reviews. A writer who plants a record there
chooses the commit, as one who plants an approval chooses the approval. A kept record is
checked against the pull request and the branch's history each time, and is not proof of review.

## Operator rollout and rollback

### 1. Establish a baseline

Audit first. No effective rules is exit 1, not 2. Review the current tip, existing
policies and writer inventory. Save the tip SHA, ruleset details and a recoverable copy
outside the checkout. For example:

```sh
git fetch origin refs/heads/fr:refs/remotes/origin/fr
git rev-parse refs/remotes/origin/fr
git bundle create /safe/location/fr-before.bundle refs/remotes/origin/fr
git bundle verify /safe/location/fr-before.bundle
```

Finish any placement move first. A new move refuses while any checkout it would carry
holds an unpublished committed boundary of a run, or an interrupted publication. The
move would take it somewhere the run never published to. It names
each checkout; finish each with `fr run advance <run>` there first. A checkout fr
cannot read is named too. Even a repository with configuration alone uses
the move: `fr-config` gets its settings and carried files, and `fr` starts with
the placement README. If a move stops before publication, a retry verifies its
copy again. A checkpoint that disagrees with the retained copy cannot authorize
a push. Investigate the original clone rather than forcing either branch.

Old-layout recovery in `move_write._put_aside` can
require renaming a disused branch by deleting its old ref. The floor blocks that
deletion too. Never delete an active `fr`. Never bypass protection to retry a push.

### 2. Test on a disposable repository

Review the proposal JSON. On that repository alone, create the dedicated ruleset in
the GitHub ruleset editor. Record its ID. Confirm exit 0 before these tests.

- Start with a new feature branch and pending metadata. `fr push` publishes both
  refs together using `git push --atomic`. A missing remote branch counts as pending
  code. Wait until the remote branch exists with no pending product commits.
  Add bookkeeping only. Run `fr push` again. Only `fr` should move.
- Use two clones with different features. Let B publish first, then A. Check both
  changes survive and the tip from B remains an ancestor. A fetches and replays when
  it loses a race, with at most three push attempts. Repeat with conflicting edits to
  the same file. Expect refusal naming the path, not a forced update.
- When archiving a run merged before delivery, change the placement tip from
  another clone before publication. Expect refusal, not replay: retry archive
  against the new tip so it checks the frozen run again.
- **Disposable repository only:** attempt deletion and a forced divergent update.
  Expect refusal and the original tip. Include the rejected update in an atomic
  push with a valid code update. Neither ref should move.

`tests/unit/test_fr_history.py` exercises these server restrictions locally with
`receive.denyDeletes` and `receive.denyNonFastForwards`. `test_push_quiet.py` covers
conflicts and bounded retry. Local Git is not proof of GitHub enforcement.

### 3. Adopt only after separate authorization

Recheck the target and baseline. Create only the reviewed rule. Save its ID.
Audit again. Observe ordinary direct and atomic writes. Do not run destructive probes
on the target. Leave #2006 open until the operator records adoption and a successful target audit.

### 4. Roll back on writer failures

Pause affected writes. Compare the saved ID and current definition. If they changed,
stop for review. Disable only the newly added ruleset. Audit against the previous
baseline. Check normal writes. Preserve other protections and all commits. A missing
or divergent history is an incident, not a reason to force-push a backup.

## Reviewed fragments: what binds them (#1971)

The operator decided on 2026-12-22 not to build a protected review record. Instead the
release and the approval are bound to the fragment as the forge's push log places it.

**The release.** A release reads each merged PR's change fragment as `fr` stood just
before the merge. The forge's push log says where that was, never a date written in a
commit. A push in the same second as the merge counts as after it. The release never
reads later than its own `fr-commit:`. It also never reads later than the `fr-commit:`
of the first release commit that holds the PR. So a candidate and its final read the
same fragment.

A landed PR that the forge closed without marking it merged has no merge time from the
forge. A release commit names the PRs of its own slot (`landed: #12 #13`). When it names
this one, the fragment is read at its `fr-commit:`, as the release read it. Otherwise
the date of the landing commit decides.

When the log cannot say where `fr` stood, the release is not made and the check does not
tag. Both name the PR and why. When the log is cut before a merge, set a final tag by
hand on a later commit of the default branch. The release then needs to read back only
to that tag.

A branch name can be used again. Its fragment then counts only when its content differs
from what the same path held at the previous merge from that head. That merge is the
earlier landing commit on the default branch. When a landing is not known, it is the
earlier one by time. A fragment that does not count is left out and named. A commit that
only touches a file, or edits it and puts it back, makes it no newer.

When the log does not reach back to that previous merge, the release is still made. The
fragment is then compared with the oldest commit the log knows. One that has not changed
since is left out, and the note says that the log did not reach the earlier merge.

Several files can count for one PR. The old layout's file is read when there is one.
Otherwise the one that `fr`'s history changed last is read.

The driver and the check place every PR with the same code
(`fr.release_fragments.place`). The check reads the log with the workflow's token, and
decides with no forge credential. The check also refuses a tip whose notes hold a
summary that is not one of the fragments it read. The next pull request that lands makes
the release again. The program picks its number from the tags, the gates and the
fragments. So the number is the same one unless those changed.

The driver says once which PRs were left out, and the check's issue names them too. An
older driver cannot read the program's notes, so it does not say that it is too old.
When the check refuses its release, the check's issue says to install fr from `main` on
the driver's host.

**The approval.** Under quiet an approval records a SHA-256 of the PR's change fragment
beside its patch-id. It covers the path and the content. When several files name the
head, it covers them all, in the order the release would pick them. A later change voids
it like a changed diff. So does a push that only touches or swaps one of several. The
driver then removes the label. The comment, the output and the board say that the change
fragment changed.

A fragment that cannot be read holds the approval. So does a file that the release's own
reader would take and fr's index does not. One example is a file in a directory whose
name is no feature's. The reason names the file, and removing it from `fr` ends the
hold.

A first label is recorded only while the fragment is the one that stood when the label
was added. A slot is not built when its PR's fragment at the release's `fr` commit is
not the approved one. Under `queue.release: train` the driver fetches `fr` again just
before each landing push. It then holds every PR of the slot to its approval once more,
also when the slot carries no release. A difference ends the train, and a read that
failed waits. Under `repo` the fragment is in the diff.

### What stays open

A writer who can plant an approval in the triage state can plant a digest too. In a repo
with an `approvers:` list, the planted approval still needs a listed login's label.

The driver approves a pull request added with `--preapproved` again by itself. A changed
fragment voids that approval, and a later pass approves the new one with no review.

Under `queue.release: none` nothing compares the fragment again at the landing. Under
`train`, some seconds pass between the last check of a slot with no release and its
landing. The next release reads a push to `fr` in those seconds, and compares it with no
approval.

A PR merged by hand has no recorded digest. Its fragment is the one at its merge. An
approver who does not read the text is not helped. A writer can hold approvals by
pushing a feature file that cannot be read, or one that only the release's reader takes.

The push log proves something only while `fr` cannot be rewritten. Only the ruleset
above forbids that, and only in a repo that adopted it.
