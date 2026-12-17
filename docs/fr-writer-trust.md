---
title: "Protecting quiet history without blocking writers"
tldr: |
  Audit the shared fr branch for protection against deletion and history rewrites.
  Normal writers still push directly. A fast-forward can replace a release fragment:
  the proposed review record below is a separate decision, not a guarantee today.
standalone_style: broadsheet
covers:
  - scripts/check-fr-history.py
  - packages/fr/src/fr/git_policy/push.py
  - packages/fr/src/fr/git_policy/vouch.py
  - packages/fr/src/fr/placement/move_write.py
  - scripts/changes.py
reviewed: 2026-12-17 quiet branch history audit and proposed release review boundary
---

# Protecting quiet history without blocking writers

Under quiet, features share the `fr` branch. It is a working log, unlike `fr-config`,
where changes go through review. A PR per update would interrupt ordinary bookkeeping.
**Proposal (#2006): protect the branch's history, not every edit.** This page and the
command do not apply policy. Adoption needs a separate operator decision.

## Audit one GitHub repository

```sh
python3 scripts/check-fr-history.py --proposal
python3 scripts/check-fr-history.py OWNER/REPO
```

The first command prints JSON offline: one active branch ruleset for `refs/heads/fr`
only, no exclusions or bypass actors, `deletion` and `non_fast_forward` only.
The second uses `gh` to read github.com. Give the repository explicitly. Use an account
that can see bypass actors; don't paste credentials into the command or the audit record.

| Exit | What you know | What to do |
|---|---|---|
| 0 | Both restrictions are effective from one matching repository ruleset with a visible empty bypass list, with no other rule types or classic protection detected. | Record the ruleset ID and test ordinary writes. This is not a permission check. |
| 1 | No such pair, a known bypass, or other constraints. Even a verified pair with extra rules or classic protection needs review. | Check the reason. Keep stronger protections; investigate direct-write compatibility separately. |
| 2 | Bad arguments, missing tool, branch not visible, failed read, inconsistent data or unknown bypass status. | Resolve the uncertainty and repeat. A 404 need not mean the branch is absent. |

The audit checks the `fr` branch name and classic `protection.enabled`, all pages of
`rules/branches/fr`, and repository `rulesets/{id}` details for effective pairs. A
`protected` badge, inherited or broader rules, or the right rules split between two
rulesets don't prove this specific policy. A hidden bypass list isn't empty. One
independent proven pair suffices even if a duplicate's bypass list is hidden. It cannot
override failed or contradictory reads, including an unprotected branch reporting a
floor. These are point-in-time reads, not a transaction; repeat after policy changes.

## What still needs trust

- A writer can still append a commit replacing or deleting any file, including another
  feature's evidence. Ancestors stay reachable; the latest contents need not be honest.
  `fr push` vets pending commits locally and sends the exact vetted metadata tip. A
  different client need not perform those checks. Administrators can change the rules.
- An update restriction would narrow who can push, not what an allowed account can
  write. A shared account doesn't identify a session. Inventory host, cloud, gate,
  close-out and maintenance writers before considering that option. Use a **separate**
  ruleset so any writer exceptions cannot bypass history protection. The proposal adds
  no update restriction, PR, check or signature requirement.
- A hand-added `gate:…-passed` label is forge state, not a push. No branch rule prevents
  it. Keep this risk visible on #2006. #1798 concerns who can authorize a merge, not
  enforcement of those labels. #1954 concerns anchoring the ledger, not proof of review
  of release text.

## Operator rollout and rollback

1. **Establish a baseline.** Audit first. No effective rules is exit 1, not 2. Review
   the current tip, existing policies and writer inventory. Save the tip SHA, ruleset
   details and a recoverable copy outside the checkout, for example after fetching:

   ```sh
   git fetch origin refs/heads/fr:refs/remotes/origin/fr
   git rev-parse refs/remotes/origin/fr
   git bundle create /safe/location/fr-before.bundle refs/remotes/origin/fr
   git bundle verify /safe/location/fr-before.bundle
   ```

   Finish any placement move first. Old-layout recovery in `move_write._put_aside`
   can require renaming a disused branch by deleting its old ref. The floor blocks
   that deletion too. Never delete an active `fr` or bypass protection to retry a push.
2. **Canary on a disposable repository.** Review the proposal JSON. On that repository
   alone, create the dedicated ruleset using the GitHub ruleset editor and record its
   ID. Confirm exit 0. Exercise the following before considering production:

   - Start with a new feature branch and pending metadata. `fr push` publishes both
     refs together using `git push --atomic` (a missing remote branch counts as pending
     code). Once the remote feature branch exists and has no unpushed product commits,
     add bookkeeping only and run `fr push` again: only `fr` should move.
   - From two clones with different features, let B publish first, then A. Check both
     changes survive and B's tip remains an ancestor. A fetches and replays when it
     loses a race, with at most three push attempts. Repeat with conflicting edits to
     the same file: expect refusal naming the path, not a forced update.
   - **Disposable repository only:** attempt deletion and a forced divergent update.
     Expect refusal and the original tip. Include the rejected update in an atomic
     push with a valid code update: neither ref should move.

   `tests/unit/test_fr_history.py` exercises these server restrictions locally with
   `receive.denyDeletes` and `receive.denyNonFastForwards`; `test_push_quiet.py` covers
   conflicts and bounded retry. Local Git is not proof of GitHub enforcement.
3. **Adopt only after separate authorization.** Recheck the target and baseline. Create
   only the reviewed rule, save its ID, audit again and observe ordinary direct and
   atomic writes. Do not run destructive probes on the target. Leave #2006 open until
   adoption and a successful target audit are recorded.
4. **Rollback on writer failures.** Pause affected writes. Compare the saved ID and
   current definition; if they changed, stop for review. Disable only the newly added
   ruleset, re-audit against the previous baseline and check normal writes. Preserve
   other protections and all commits. A missing or divergent history is an incident,
   not a reason to force-push a backup.

## Reviewed fragments: proposed contract, not implemented (#1971)

Today `scripts/changes.py` separates a fork's `<owner>:<branch>` from a local branch.
A maintainer can supply a fork fragment. Reusing the same head requires a fragment
change since the previous merge. Within the release's recorded `fr` snapshot, the
reader selects a first-parent commit by committer date at or before merge. The PR's
release-note display aids review; rendering quiet text as inert code limits markup.
Neither the display nor a release's `fr-commit:` snapshot proves what a reviewer saw.
A writer can append a backdated replacement with a different bump or summary.

**Preferred boundary:** an independent review authority, outside ordinary writer and
session credentials, keeps a protected record. A separately managed signing service
could instead sign the same record, but requires key rotation, revocation and durable
storage. A session signing its own input, a writer-supplied digest, PR text or a label
is not independent approval.

1. Display the exact fragment bytes and parsed bump and summary to the reviewer. On
   approval, atomically bind that displayed input to a versioned record: stable target
   repository and PR identity, source repository/fork and branch, exact product head,
   reviewer identity and SHA-256 of those bytes. Permit an explicit absence only for a
   PR that requires no fragment. Never fetch mutable bytes after approval to make a pin.
2. Retain the approved bytes and record independently through branch deletion or reuse,
   reruns and release candidates through final release. Check identities and digest
   before consuming bytes. A new head, substituted fragment or changed identity needs
   fresh approval. Read replacements and revocations from protected state. Reject replay
   across PRs or forks. A valid rerun of the same decision is not a new approval.
3. **After #2080**, verify every contributing PR at slot build, pre-landing
   recomputation and tag verification, including release-only trains. Bind the release
   to that verified set, not equality of global `fr` tips: unrelated appends must not
   invalidate it. The draft's R51 ancestry and version checks and R53a comparison of
   recomputed output cannot establish review. Equal rendered output can hide different
   inputs. Missing, stale, unavailable, conflicting, revoked or replayed evidence for an
   enforced PR must block release, never fall back to a timestamp.
4. **Stage separately.** First compare in report-only mode. Exercise backdating,
   replacement, deletion, fork collision, branch reuse, revocation, reruns and unrelated
   movement. Record an explicit cutover and PR cohort in protected state; review and
   pin open PRs before enrolling them. Keep any historical exceptions explicit. On a
   failure stop expanding the cohort, hold affected releases and repair or reapprove
   the record. Do not silently downgrade enrolled PRs. Keep #1971 open for consumer
   enforcement; the audit does not read pins or change release or queue behavior.
