---
fr_schema: 4
---
# Green PR evidence that survives a main advance under an enforced queue

Issue #2337. A worker's `tests: ci` evidence is refused once `main` moves, although the wave
merge queue will build and test the exact landing combination anyway. With frequent landings and
slow CI an unchanged PR keeps chasing `main`. This spec splits the two proofs. The worker proves
the unchanged PR revision against the base its CI really tested. The queue proves the
combination that lands. The split applies only where the forge itself enforces the queue's proof,
and only to PRs the wave driver manages. Everywhere else today's current-base rule stays.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | *Queue-verified delivery* applies to a schema-2 run only when all of this is read now and holds: its branch is a batch branch; its target is the repo's default branch; the repo's queue configuration, read at the reviewed tip of its configuration space, runs CI on combinations and lands by push; the queue has no configuration refusal; the target branch's active rulesets require every gate check under the strict policy and block force-pushes; each ruleset that supplies one of those rules shows an empty bypass list; no rule requires a forge merge queue. A fact that is false, hidden, malformed or that the forge cannot answer means it does not apply, and fr says which fact. A read that failed for now decides nothing: the worker's return stays pending and the driver reads again. |
| R2 | Under R1 a green result proves the PR head against the base its CI tested when the run started. That base must be a commit of the target branch's history as it is now. It need not be the present tip. |
| R3 | The tested base is read from the merge commit the run tested, never from the branch point, the PR's creation, a push log or the base GitHub reports for the run. fr takes the merge commit from the gate check's own `fr-tested-merge` notice. Without a notice it takes the merge commit already recorded for this return, then the live merge ref, and accepts either only when every gate run was created at or after that commit was written. The commit's parents must be exactly the tested base and the PR head. Every gate check must resolve to the same merge commit. A notice that is malformed, repeated or names a commit that fails this is refused, not skipped. |
| R4 | Under R1 a target branch that only moved forward never causes a refusal, a new CI run, an empty commit, a merge from the target or a reissued delivery or review. This holds while CI runs, before delivery resolves, on reuse of a phase's proof, during publication recovery and while waiting for admission. |
| R5 | The evidence still falls when anything it proves changes: the PR head or code tree, the PR or its target branch, the set of gate checks, a gate run that was replaced, superseded, cancelled or failed, a conflicting PR, or a target branch that no longer contains the tested base. Missing or pending proof is never a pass, and stale base metadata is never reported as a test failure. |
| R6 | The recorded witness names the tested head, the tested base, the merge commit, the gate runs and that it relies on the queue. The PR body says which base was tested and that the queue verifies the landing combination. Nothing describes the result as proof of a newer combination. |
| R7 | A batch whose delivery relies on the queue, or may, is admitted and lands only in a pass whose driver proved R1's forge and configuration facts for its repo. A fact never asked for counts as not proven. When a fact lapsed, the batch is held with the reason and what to do, and leaves its train. When the read failed, the batch is not admitted, and an open train that holds such a batch waits as it is, landing nothing. The batch is admitted again once the facts are proven. The hold changes nothing about whether the batch counts as delivered, a red PR's hand-back or the request for approval. |
| R8 | The queue's own proof does not change: each candidate is built from the queue base, the preceding entries, the PR and any release change, and lands only on its own green checks or on the existing exact-combination proofs. A changed predecessor is rebuilt and verified in the queue, with no worker CI run. |
| R9 | A run outside R1 keeps the current-base rule unchanged: any branch that is not a batch branch (the driver's own close-out, archive, export and housekeeping branches included), a repo without the enforced queue, a schema-1 run, GitLab and Gitea. Evidence recorded under that rule is rechecked under that rule. |
| R10 | A local full-suite log under R1 is bound to the newest target commit the tested tree contains, not to the target's present tip, and follows R4 and R5. |
| R11 | This repo's `ci-ok` job prints the `fr-tested-merge` notice on pull-request runs, and the workflow page documents the line for other repos, with the rule that every gate check's job prints it. |
| R12 | Skills, batch and hand-back briefs and docs tell a worker to merge the target branch only for a named blocker: a conflict, an upstream fix the PR needs, or an integration failure that needs a change in the PR. Being behind, stale base metadata or a normal landing are not reasons. A merge changes the revision, which then needs its own checks. |

## Design

### A. Is the queue enforced: `fr/queue_enforcement.py`

One function decides R1's forge and configuration facts, for the worker and the driver:

`unenforced(client, repo, base, block, versioned, gates, default) -> str | None`

It has three outcomes. A fact that is false or cannot be proven is returned as text: a hidden
bypass list, a malformed reply, `UnsupportedForgeOperation`, and the free-plan 403 that
`_plan_lacks_rulesets` recognises, which means the repo has no rulesets. A forge read that failed for now raises
the forge's own error. `None` means proven. The worker turns the raised error into the pending
exit 75 with nothing recorded, never into the current-base rule: that would send it to merge
`main` over a blip. The worker's configuration read follows the same split: `ProtectionReadError`
and `UncheckedTipError` are failed reads and stay pending; any other `SettingsError`, a
configuration branch that is not protected and an absent or malformed `queue:` block are reasons.
The function is pure given the client. The callers read `block` and `gates`: the worker through
`read_checked` on the configuration space and `ci_evidence._gate_names`, the driver through the
facts it already holds and `required_names`. Checks, in order:

1. `base` is `default`, and `queue_refusal(block, ci_none=False, versioned=...)` is `None` with
   `ci: push` and `land: push`. Under `land: merge` the forge judges the PR's own head, so it
   does not enforce the combination.
2. `client.branch_rules(repo, base)` is a well-formed list with no `merge_queue` rule.
3. A `non_fast_forward` rule exists, and every gate is named by a `required_status_checks` rule
   whose `strict_required_status_checks_policy` is `true`. Strict is required because without it
   a person can merge a stale head with the forge's own button.
4. For each ruleset that supplies a rule counted in step 3, a new client read
   `ruleset(repo, id)` (`GET repos/{repo}/rulesets/{id}`) returns `enforcement: active` and
   `bypass_actors: []`. GitHub leaves `bypass_actors` out for a token that may not see it. An
   absent key is unproven, so such a worker keeps the current-base rule.

Classic branch protection does not count: its administrator exemption is not in these reads.
Steps 2 to 4 parse the replies in this module, which names a malformed one. It uses
`blocks_force_push` of `fr.config.protection` only for the force-push answer, because that
function reads a malformed list as "no". `protection.py` is not edited. This settles how plan step
P1.T2.S4 is read: one reader of the force-push rule, and the shape check here.

The worker first asks whether the branch is a batch branch, by the two prefixes of
`fr.triage.batch` (`BRANCH_PREFIX`, `FIX_BRANCH_PREFIX`) through one new predicate beside
`driver_managed` in `fr.settle.managed`. `driver_managed` itself is too wide: only a batch has the
admission hold of D. The order is branch, then the `queue:` block, then the forge, so any other
run makes no new forge read. The branch name chooses the rule but is no authority: the forge facts
carry the safety. A person who merges a batch PR by hand is held to an up-to-date head by the
strict policy of step 3.

### B. What CI tested: `fr/run/ci_evidence.py`

`verify_ci` asks A once when `expected_base` is given. When it answers a reason, the present
strict path runs unchanged; a refusal that a moved base causes there also prints the reason, so a
worker sees why the relaxed rule did not apply.

Under the queue rule:

- `queue_base` replaces `proof_base`: the same remote and target-name checks, then it fetches the
  live target tip itself instead of refusing a stale fetch.
- `queue_base` answers the live tip, which is only what the tested base must lead to. It is never
  compared for equality and never written to the witness.
- `_tested_merge` replaces the parent and `base_sha` comparison of `_gate_proof`. It finds the
  merge commit in R3's order, fetches it by SHA, requires parents `[tested base, head]`, and
  requires the tested base to be an ancestor of the live tip. Every gate must resolve to the same
  merge commit. `_ran_on_the_parent` still requires a `pull_request` run of this PR alone against
  this target, created at or after the merge commit's committer date, whichever way the commit
  was found. A gate that is a commit status has no check run, so it can only use the live or
  recorded merge commit.
- The closing recheck still requires the same pushed head. It no longer requires an unmoved tip.

The notice is a check-run annotation of level `notice`, title `fr-tested-merge` and one full SHA as
its message. `commit_checks` records gain `check_run_id`, and the client gains
`check_annotations(repo, check_run_id)`. Here `ci_lane.py record`, which `ci-ok` already runs with
the tested commit, prints it beside its own notice, whose reader selects by title. The notice comes
from a workflow the PR can edit, as the gate's own verdict does. It cannot name anything but a real merge of the PR head onto a commit of
the target, and the queue tests the landing whatever it says.

### C. Witness, reuse and recovery

The witness gains one field: `ci:<head>+<tested base>;landing=queue;proof=<merge>.<digest>;tree=<tree>`,
and for a log `<log>@<sha>;base=<merge base>;landing=queue;tree=<tree>`. One small parser reads both
forms for `ci_evidence`, `suite`, `proof_recovery` and `pr_body`; today each splits the string itself.
No cursor field changes, so the `run` kind keeps its version.

Recovery and reuse choose the rule from the recorded witness. With `landing=queue` they require A
to hold now and then apply R5, passing the recorded merge commit to `_tested_merge`, so a rebuilt
merge ref does not lose the proof. Without it they apply today's rule. A lapse of A refuses with
the missing fact.

`delivery_pr` never asks A. It takes the rule from a witness that was proven moments before: the
`tests` evidence the same resolve just verified, or in recovery the recorded one, which `_check`
then verifies with A. With `landing=queue` it uses `queue_base`, otherwise `proof_base`. So a
failed enforcement read cannot surface in `deliver` as a PR that could not be read.

Four places compare the recorded base with the present one today: the recovery check at the top
of `verify_ci`, `_confirmed_proof` (the lost acknowledgement, where the receipt commit is already
on the PR), `proof_recovery._check` for a log and `reuse_tests_witness` for a log. With
`landing=queue` each instead requires the
recorded base to be the recorded merge commit's first parent (for a log, the merge base) and an
ancestor of the live tip. `ci_tests_witness` gains the recorded witness as an argument, so
`reuse_tests_witness` can pass it on. A fresh log in `tests_witness` asks A in the same order
(branch, `queue:` block, forge) and, when proven, records the merge base with the tip `queue_base`
answers, instead of calling `proof_base`.

### D. Admission: the driver

`cursor_position` sets a new `CursorPosition.queue_evidence` when `deliver`'s `tests` evidence
carries `landing=queue` (also through `tests: reuse`). `facts.json` moves one schema version. An
older file reads `True`, as `pre_ops` does: what is not known holds until it is collected again.
Several cursors fold to true when any of them is.

The pass asks A once for each repo with such a batch, before any of `_wave_queue_reads`' early
exits, so a repo with no queue record yet is asked too. The inputs the driver feeds A follow the
same split. A repo collect skipped this pass, a default branch that could not be read, and a
`required_names` or `_queue_refusal` failure caused by `ProtectionReadError` or `UncheckedTipError`
are `unread`; `required_names` keeps that cause on the `TriageError` it raises. Only a disproved
fact is `lapsed`. `Snapshot` and `QueueSnapshot` carry the
answer as a positive fact, `enforcement`: `proven`, `lapsed` with the reason, or `unread` with the
cause. The default is `unread`.

The hold is an admission condition of its own, not a `Delivered` state: `delivered` also decides
whether a red PR goes back to its session and whether an approval is asked for, and neither may
change. `_admission` refuses a batch with `queue_evidence` unless the answer is `proven`, and
`_decide` answers a new last verdict in place of `merges-next`, `queue-unproven`: `Approved, held:
its evidence relies on the merge queue, and <reason>`. An unapproved batch reads as today. The
pass's `held` action carries the same reason. `_next` says: restore the rule, or have the session
deliver again on the current base. For `unread` the driver moves next and reads again.

`lapsed` takes the entry out of a train as a voided approval does. `unread` makes an open train
that holds a member with `queue_evidence` wait through the existing rule for a failed approval
read (`_unread_train`): it is not landed, rebuilt or ended, and the cause is said once. A train
with no such member goes on.

The board gets the same answer through `BoardReads`. A render with no live reads shows `unread`.

### E. Words

`MANAGED_SENTENCE`'s callers gain one shared sentence for R12. `fr-goal` says the same at its
settle and review steps. `docs/reference/workflow-shapes.md` states both proof contracts, and
`docs/explainers/fr-wave-driver.md` the hold.

### Not in scope

No change to rulesets, labels, approvals or the repo's queue settings. No change to the queue's
trust rules. No migration of evidence recorded by an older fr.

## Design shape

```diff
  packages/fr/src/fr/
+   queue_enforcement.py         # is the landing proof enforced by the forge, or why not
    ghclient.py                  # port: + ruleset, + check_annotations
    real_ghclient.py             # delegates both to the REST client
    real_ghrestclient.py         # the two REST reads; check_run_id on commit_checks
    settle/managed.py            # + the batch-branch predicate, + the R12 sentence
    run/
      ci_evidence.py             # strict path as is; + queue_base, + _tested_merge
      evidence/ci.py             # pending on a failed enforcement read; takes a recorded witness
      evidence/suite.py          # log and reuse witnesses under either rule
      deliver.py                 # the PR identity check under either rule
      proof_recovery.py          # rechecks by the rule the witness recorded
    record/pr_body.py            # names the tested base and who proves the landing
    triage/
      cursor.py, model.py        # CursorPosition.queue_evidence
      wave_driver_queue.py       # reads enforcement once per repo and pass
      batch_drive.py, views.py   # carry the answer from the driver and the board
      wave_queue.py              # an unread answer makes an open train wait
      queue_exec.py              # required_names keeps the cause of a failed read
      batch_dispatch.py          # briefs say when to merge the target (R12)
      queue_handback.py          # hand-back briefs say the same
      board_reads.py             # the same answer for the board
      readiness.py               # + verdict "queue-unproven", refused admission
  scripts/ci_lane.py             # record prints fr-tested-merge beside ci-lane
```

```mermaid
sequenceDiagram
  participant W as worker
  participant CI
  participant Q as queue
  CI->>CI: PR A tested as merge of M and A
  Q->>Q: B lands, main moves to M2
  W->>W: deliver A: proof (M, A) stands
  Q->>CI: candidate of M2 and A
  CI-->>Q: green
  Q->>Q: land the tested candidate
```

## Verification

strategy: candidate

- queue-evidence-main-advances: candidate — an installed build delivers across main advances against a local forge stub
- queue-evidence-lapse: candidate — the same walk weakens each enforcement fact in turn
- queue-evidence-standalone: candidate — the same walk repeats the advance on an unmanaged branch

Unit tests cover each refusal of R1, R3 and R5, the two-PR queue regression of R8 with a reused
exact proof and a changed predecessor, and the driver's hold. They also cover the free-plan 403 as
a reason, each driver input that means `unread` rather than `lapsed` (an open train waits), and a
`deliver` whose forge fails while the PR exists. This repo's `ci-ok` notice is
visible on this PR's own checks before merge.

## Test Plan

Nothing to walk: the installed build is walked before merge, and the queue's landing path is unchanged.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-queue-delivery-evidence--queue-delivery-evidence | `derio-net/super-fr` | `2026-12-batch-queue-delivery-evidence--queue-delivery-evidence` | — |
