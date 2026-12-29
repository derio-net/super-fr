<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-premerge-ops-coverage

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-29T22:57:56+00:00 input=true -->
### operator-brief · discovery · The operator's brief: batch premerge-ops-coverage (#2307)

Batch `premerge-ops-coverage` of derio-net/super-fr: 1 issue, delivered as ONE pull request.

Batch title: Require tracked operations for manual pre-merge verification

#### super-fr#2307
Delivery can succeed with manual pre-merge verification only in prose. `ops/gap.py` checks ops-post command steps, not coverage of operator-driven pre-merge rows. Adding ops after delivery also needs a supported way to republish the gate.
Note: Open wave 40 in parallel with #2310 and #2322. Cover plan and debug runs, row-to-op evidence, reasoned opt-out, gate refresh after edits and the #2296 regression. Coordinate shared skill edits with #2322; keep epic intake and operator verification separate.

#### Why these belong together
Fix #2307 for planned and debug runs. Cover row-to-op evidence, reasoned opt-out and refreshing a gate after delivery edits. Use #2296 as the regression case, never operate on its real PR or release its hold. Coordinate shared skill edits with #2322 and delivery edits with #2337; preserve the independent CI evidence contract. Leave the PR draft; do not approve or merge.

#### Issue super-fr#2307, title, body and the member's comment
Manual operations must always arrive as fr ops: refuse a pre-merge operator step that no op carries

#### Problem

A run can deliver a PR whose manual operator work is prose and loose commands, with no op. #1848 closed this for post-merge steps. Pre-merge steps are still open, and nothing refuses them.

Seen on #2296 (run `2026-12-batch-cloud-worker-adoption`). Its row `cloud-grant-live-walk` uses the `prerelease` strategy, so the operator must create a repo, list a signing key, protect a branch, cut a pre-release, configure a Cloud environment, start a session, sign, observe and record. The run passed spec review, plan self-review, `deliver` and three lens reviews with:

- no `ops.yaml` in the plan, so no `ops-pre` gate and no `gate:ops-pre` label. Only the draft state, an `fr:owed` issue and a checklist held the merge;
- the steps as text printed by a scenario script and as a command line in the PR body's `## Pre-merge verification owed`;
- two wrong steps in that text. Nothing had ever run or checked them: the installed `fr` has no `grant sign`, and a pasted public key carries a comment that the signer list refuses.

The agent then gave the operator a list of ad hoc shell commands in chat.

#### Why it matters

An op has a check, a recorded result and a place in git. When a step turns out wrong, the fix is a tracked change to the op and the next run uses it. A loose command leaves no trail, and its correction is lost with the session.

#### Wanted

1. **One legal place.** Every manual operation of a run, pre-merge or post-merge, lives in `ops.yaml` (or a debug run's `followup.ops`). This includes the setup and the walk of an operator-driven verification row.
2. **Refuse the gap.** `fr plan self-review`, the plan review and `deliver` refuse a run that has a pre-merge row with an operator-driven strategy (`client-live`, `prerelease`) and no pre-merge op that covers it. The message names the row and `ops.yaml`. A reasoned opt-out stays possible, as `none: <reason>` is today.
3. **Tie the row to its ops.** An op names the rows it proves, so closing the op and recording the walk are one action and cannot disagree.
4. **Render, do not write.** `## Pre-merge verification owed` names `fr ops gate --run <id> --gate ops-pre` when ops cover the row, not a hand-assembled install line.
5. **Refuse prose carriers.** The spec and PR-body checks of #1848 cover pre-merge operator commands too. A scenario script that only prints instructions for a person is reported.
6. **Late ops.** Say how a delivered run gains or changes an op, and give it a command that re-reads the plan and re-syncs the gate label. Today the sync runs only inside `deliver` and after a changing `fr verification set`.
7. **Iteration is normal.** Ops are often not right the first time. Document the loop: amend the op, trust it again, run it again, each step recorded. It must not need a new PR head or a new delivery.
8. **Skills.** fr-brainstorming, fr-plan, fr-goal, fr-debugging and fr-devops-gate say that an agent asked "how do I do this step" answers with the op and its `fr ops` command, and amends the op when it is wrong. It never hands over loose commands.

#### Done when

- A fixture run like #2296 is refused at plan self-review and at `deliver`, with a message that says what to add.
- The same run with covering ops carries `gate:ops-pre`, and the merge queue holds it until the pass.
- An op added after delivery puts the gate on the open PR through one documented command.

Related: #1848 (post-merge half), #1866 (debug runs and ops), #1614 (ops that only print).

comment by YiannisDermitzakis (MEMBER), 2026-12-29T07:31:54Z:
What repairing #2296 by hand showed, for item 6 (late ops):

- Adding `ops.yaml` after `deliver` changes the run's exit at once, but nothing on the PR. No command publishes it: `fr run resolve --step deliver` has no open ticket, and `fr verification set` with only a new `--reason` keeps the old reason and reports "unchanged", before its label sync. The repair called `fr.verification.labels.sync_exit_labels` from Python.
- The pass is bound to a digest of the ops' text, so every correction of an op needs that publish again. Without it the operator finishes all ops and the pass is then refused.
- A recorded proof stays valid when the PR head moves. These ops compare the head's pre-release tag themselves. fr could bind a proof to the head it was made on.
- `fr ops status` and the gate read each check again, so a check on something that changes by itself (here: the latest release) reopens a finished op.

comment by YiannisDermitzakis (MEMBER), 2026-12-29T21:50:03Z:

<!-- fr:journal kind=discovery scope=spec id=regression-2296 created=2026-12-29T22:57:56+00:00 -->
### regression-2296 · discovery · What the #2296 run looks like, read only

Row `cloud-grant-live-walk`: `verify: prerelease`, status `walk-owed`, `scenario:` a script that prints what to observe. The plan had no `ops.yaml` until it was added by hand after `deliver`. The repair published it by calling `sync_exit_labels` from Python, and its last op records the walk with a hand-written `fr acceptance set-status --walk`. Nothing on that PR was changed for this run.

<!-- fr:journal kind=decision scope=spec id=q1-opt-out created=2026-12-29T22:57:56+00:00 decided_by=operator -->
### q1-opt-out · decision · A row is left without an op by a reason per row

Answer to question 1: a reason per row in ops.yaml or the debug followup, shown in the PR body. The agent may write it. The whole-plan `none: <reason>` still works.

<!-- fr:journal kind=decision scope=spec id=q2-closer created=2026-12-29T22:57:56+00:00 decided_by=operator -->
### q2-closer · decision · A check may close an op that proves a row

Answer to question 2: an automatic check may close it too, and the walk is recorded as walked by `fr-ops-probe`, as steps after the merge do today. This was not the recommended option.

<!-- fr:journal kind=decision scope=spec id=q3-debug-amend created=2026-12-29T22:57:56+00:00 decided_by=operator -->
### q3-debug-amend · decision · A changed debug declaration is reviewed again

Answer to question 3: keep the rule. The changed declaration is reviewed and delivered again (`fr run reshape --reopen-debug`), and `fr ops publish` names that route.

<!-- fr:journal kind=decision scope=spec id=q4-head-binding created=2026-12-29T22:57:56+00:00 decided_by=operator -->
### q4-head-binding · decision · A proof of a row is bound to the PR head

Answer to question 4: the PR head is recorded with each proof or attestation of an op that proves a row. The gate asks for it again when the diff changed since; a merge that leaves the diff unchanged keeps it.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-12-29T22:57:56+00:00 decided_by=operator -->
### q5-verification · decision · Verified by the candidate strategy, no gate after the merge

Answer to question 5: strategy `candidate`, with scenarios on a fixture run shaped like #2296. No gate holds the close-out.
