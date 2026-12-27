---
title: "Protecting quiet history without blocking writers"
tldr: |
  Audit the shared fr branch for protection against deletion and history rewrites.
  Normal writers still push directly. A fast-forward can replace a release fragment.
  The proposed review record below is a separate decision.
standalone_style: broadsheet
covers:
  - scripts/check-fr-history.py
  - packages/fr/src/fr/git_policy/push.py
  - packages/fr/src/fr/git_policy/vouch.py
  - packages/fr/src/fr/placement/move.py
  - packages/fr/src/fr/placement/move_write.py
  - scripts/changes.py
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

## Reviewed fragments: proposed contract, not implemented (#1971)

Today `scripts/changes.py` separates a fork head (`<owner>:<branch>`) from a local branch.
A maintainer can supply a fork fragment. Reusing the same head requires a fragment
change since the previous merge. The reader starts from the recorded `fr` snapshot.
It selects a first-parent commit by committer date at or before merge. The release-note
display on the PR aids review. Rendering quiet text as inert code limits markup.
Neither the display nor a release snapshot (`fr-commit:`) proves what a reviewer saw.
A writer can append a backdated replacement with a different bump or summary.

**Preferred boundary:** an independent review authority keeps a protected record outside
ordinary writer and session credentials. A separately managed signing service could
instead sign the same record. That requires key rotation, revocation and durable storage.
A session signing its own input does not establish independent approval. Neither does a
writer-supplied digest, PR text or a label.

### Bind approval to the displayed input

Display the exact fragment bytes and parsed bump and summary to the reviewer.
On approval, atomically bind that displayed input to a versioned record. Include the
stable target repository and PR identity, source repository or fork, branch and exact
product head. Include reviewer identity and SHA-256 of those bytes. Permit an explicit absence
only for a PR that requires no fragment. Never fetch mutable bytes after approval to
make a pin.

Retain the approved bytes and record independently through branch deletion or reuse,
reruns and release candidates through final release. Check identities and digest before
consuming bytes. A new head, substituted fragment or changed identity needs fresh
approval. Read replacements and revocations from protected state. Reject replay across
PRs or forks. A valid rerun of the same decision is not a new approval.

### Where to verify each PR in the v10 release train

Check every contributing PR at slot build, pre-landing recomputation and tag verification,
including release-only trains. Bind the release to that verified set, not equality of
global `fr` tips. Unrelated appends must not invalidate it. The v10 release train
(#2080) checks ancestry and version before it tags a release (R51). Before landing,
it compares recomputed output (R53a). Neither check establishes review. Equal rendered
output can hide different inputs. Missing, stale, unavailable, conflicting, revoked or
replayed evidence for an enforced PR must block release. Never fall back to a timestamp.

### Stage enforcement separately

First compare in report-only mode. Exercise backdating, replacement, deletion, fork
collision, branch reuse, revocation, reruns and unrelated movement. Record an explicit
cutover and PR cohort in protected state. Review open PRs before enrollment. Pin their
approved inputs. Keep any historical exceptions explicit. On a failure stop expanding
the cohort. Hold affected releases. Repair or reapprove the record. Do not silently
downgrade enrolled PRs. Keep #1971 open for consumer enforcement. The audit does not
read pins or change release or queue behavior.
