<!-- fr:journal-schema=8 -->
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

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Adding Op.rows changes the obligations digest and the trust hash of every op, including ops that name no row

check: codebase
target: spec
evidence: packages/fr/src/fr/verification/lifecycle.py:116-121 (digest = json.dumps of gates + lo.op.model_dump(mode="json")); packages/fr/src/fr/ops/trust.py:184 (per-op trust hash = _sha(lo.op.model_dump(mode="json"))); packages/fr/src/fr/ops/model.py:46-70 (fields with defaults are dumped); packages/fr/src/fr/ops/gate.py:1739-1747 (run_binding refuses a digest that differs); spec "Compatibility", "Artifact versions"
scope: this change adds the field, and published digests already depend on these exact bytes (comment at lifecycle.py:119-120)
If `rows` gets a default (`()`), `model_dump` writes `"rows": []` for every op. That changes the reviewed-obligations digest of every delivered schema-2 planned run that has ops, so `run_binding` refuses its pass ("review and deliver the changed declaration again"). It also changes every op's trust fingerprint, so every grant lapses. The spec's "an op that names no row behaves as before in every command" is then false. The fix: make both digests leave out an unset `rows` (exclude_unset or exclude_defaults on that key), state this under Compatibility, and test it with an existing published digest.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The followup 1→2 hop contradicts "a pinned declaration keeps its digest"

check: codebase
target: spec
evidence: packages/fr/src/fr/artifacts/registry.py:840-850 (followup kind: no pinned_at, no stamp_span); packages/fr/src/fr/run/followup.py:80 (schema_version: Literal[1]), :233-236 (the pin is content_digest of the raw text); packages/fr/src/fr/ops/source.py check() (raw-bytes digest checked on every read); registry.py:1116-1128 (as_pinned exists only for kinds with pinned_at); spec "Artifact versions"
scope: the version bump and the promise about pinned bytes are both this spec's
The spec says "each hop only moves the stamp". It also says "the hop must not change the bytes a delivered debug run pinned". For `followup` these cannot both hold. Moving the stamp rewrites the file, and the debug pin and the run source's trust key (`SOURCE_KEY`) are digests of the raw text, so every delivered debug run would read "changed followup; reshape --reopen-debug". The spec should pick one route. Either version-1 declarations are never rewritten (no hop runs on them; the reader accepts `Literal[1, 2]`), or `followup` gets `pinned_at=1` and a `stamp_span`, and every pin digest goes through `as_pinned`.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The text binding placed in recorded_close does not reach fr ops status or the ops-pre unit, and its scope is ambiguous

check: codebase
target: spec
evidence: packages/fr/src/fr/ops/engine.py:187-196 (status closes proof/attested ops itself and never calls recorded_close); packages/fr/src/fr/ops/gate.py:1137-1157 (_closed trusts the LIVE status row and checks only that the entry is not excluded), :1859-1862 (stage 2 uses _unclosed over the live status rows); packages/fr/src/fr/ops/evidence.py:77-98; spec "What a proof is bound to", R16
scope: this change adds the binding
"`recorded_close` compares `text`, so every reader sees a changed op as open" is wrong. `fr ops status` (engine.status) and the gate's `_closed`/`_unclosed` close a proof or attested op without `recorded_close`, so a changed op would still read DONE (proof) in status and in stage 2. Comparing `text` wherever an entry carries it would also reopen ops that name no row, which contradicts R16 and Compatibility. The fix: put the binding in one predicate that both engine.status and recorded_close call, limit it to ops that name rows, and define the `text` digest exactly (for example the per-op hash at trust.py:184), including whether it covers `rows:`.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R13's late walk rests on a record that R15 says does not count

check: consistency
target: spec
evidence: R13 vs R15 ("A record of such an op without a head or a digest does not count"); packages/fr/src/fr/ops/placement.py:797-806 (evidence at the PR head or artifact pin counts for nothing in the stage); packages/fr/src/fr/ops/attest.py:1-11, 96-104 (prove on a DONE op records again after a confirmation); packages/fr/src/fr/ops/apply.py:313 (apply skips an op that is closed)
scope: both requirements are new and conflict
An op closed before it named a row has an entry with no `head` or `text`. If `text` covers `rows:`, adding the row changes the op's text and reopens it. So the walk R13 writes "with nothing run again" names a record that R15 and the gate never count. For a proof op, `apply` skips a closed op and `prove` writes a new entry, so "nothing is run again" holds only for an op closed by a check. The spec should limit R13 to check-closed ops, or say that R13 writes no walk for proof and attestation ops and prints the `fr ops prove` command that records again.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The promise that the op and the row "never disagree" contradicts "a later failed or open result writes nothing on the row"

check: consistency
target: spec
evidence: spec "Closing an op records the walk" ("so the two never disagree" and "A later failed or open result writes nothing on the row"); acceptance.yaml row op-closes-with-its-row ("so the op and the row never disagree"); R15 (a changed text reopens the op)
scope: the design and its acceptance row state incompatible guarantees
Once the walk is written, the op can reopen through a failed check, an `open` result, a changed text or a moved head. The row then stays `walked` while the op is open: the disagreement the issue asks to remove. Either the row goes back to `walk-owed` (or loses the walk) when a naming op reopens, or the design text and the row's acceptance should say only that closing writes both, and that the gate holds on the open op.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Taking the op entry back on a failed walk reverses the record-commit contract and loses the trace of an op that ran

check: codebase
target: spec
evidence: packages/fr/src/fr/ops/record_commit.py:20-24 and :139-147 (a commit failure never replaces the op's result; only a stealth push takes the entry back), :107-117 and :120-127 (only journal files are judged dirty and committed); packages/fr/src/fr/ops/placement_writes.py:219-243 (require_clean also judges acceptance fragments); spec "Closing an op records the walk"
scope: the new atomic write is this change's
`fr ops apply` records after a mutating op already ran. Taking that entry back when the walk cannot be written leaves an action with no record. Two more gaps: `Recording` judges only the journal for uncommitted changes, so the commit would take another writer's uncommitted fragment edits as evidence; and the spec does not say what happens when the shared commit fails (today both files stay on disk). `Recording` also lacks the op set, the run and the rows it would need. The spec should say that the walk is computed and validated before the op runs or the entry is appended (refuse first), that the fragment is judged clean beside the journal, that both stay on disk on commit failure as today, and what is taken back, if anything, for an apply result.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Moving _row_walks does not give the ops commands what it needs (spec rows, PR head, artifact pin, target fragment)

check: codebase
target: spec
evidence: packages/fr/src/fr/commands/closeout_cmd.py:443-499 (rows citing the spec; head-free status from pr_head and artifact_pin; feature = fragment_slug_for_spec), :502-545 (_spec_rows), :583-640 (_pin_walks, _head_walks, typer refusals), :233-262 (written through engine.apply_record with RecordTarget(feature=…)); packages/fr/src/fr/ops/gate.py:2141-2142 (the stage passes --pr-head and --artifact-pin); packages/fr/src/fr/acceptance/amend.py:45-58 (the amendment fragment comes from the run's spec)
scope: the move and its new callers are this change's
`_row_walks` only knows rows that cite a spec. It decides `walked` over walks free of the PR head and the artifact pin, which the stage supplies as flags, and it writes through the record engine into the spec slug's fragment. An operator running `fr ops prove` or `attest` by hand has no PR head, no pin and no gate state. A debug run has no spec, and under `repo` it has no spec-slug fragment for an amendment. The design should say that the shared module takes its rows from `run_coverage`, where each placement's debug-run target fragment comes from, and how `walked` is decided without the head and pin (or that the gate decides it).

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R14's "walked by evidence that counts" is not defined against the gate's existing walk exclusions or against several naming ops

check: consistency
target: spec
evidence: R14; packages/fr/src/fr/ops/placement.py:797-806 (Exclusions.walks: walks at the PR head or the artifact pin); packages/fr/src/fr/ops/gate.py:2359-2373 (head_free_walks, row_walked); spec Design ("its evidence names the op and the journal entry"; "When several ops name a row, the walk is written once all of them are closed")
scope: this change adds the new pass condition
The spec does not say which walks count. R14 should say that a row counts as walked only by a walk outside the head and pin exclusions whose op entries still count under R15 and `_excluded`. When several ops name a row, the walk names one entry. A later stale record of another naming op then cannot be seen from the walk. Either the walk names the entry of every naming op, or the gate derives the row's state from the ops each time.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R21 has no design, and the stage's existing reopen mechanism is not named

check: consistency
target: spec
evidence: R21; packages/fr/src/fr/ops/gate.py:2091-2101 (refresh only before stages 4-7), :1849-1862 (stage 2 checks _unclosed and applies nothing); packages/fr/src/fr/ops/refresh.py:118-123 (closure_exclusions), :392-458 (refresh_artifact reopens changed ops); Design shape lists gate.py "changed ops" only
scope: R21 is a requirement of this spec that nothing in the Design serves
A rerun resumes at the first stage not yet recorded, so after stage 1 a changed pre-merge op goes to stage 2, which only refuses. The text binding (R15) reopens only proof and attestation ops that name rows. A changed op that names no row, closed by proof or attestation, stays closed. The spec should say that R21 extends `refresh` and `refresh_artifact` (drift → reopen → back to stage 1) to the pre unit. It should also list refresh.py, and say how that reopen and the `text` binding relate.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · Under repo placement, a late op re-cuts stage 1, misdirects R22 and makes every row proof stale

check: codebase
target: spec
evidence: spec "Publishing late ops" ("Under the repo placement ops.yaml is a file of the PR"); packages/fr/src/fr/ops/gate.py:1546-1551 (refuses a workspace not cut from the PR head), :1849-1856 (stage 2 refuses a moved head), :1702 (run_binding reads obligations from the ops workspace); packages/fr/src/fr/ops/gate.py:156-160 and packages/fr/src/fr/commands/ops_gate_cmd.py:347-353 (clean_succession = no change of the PR's diff)
scope: R15, R17 and R22 are new and all meet here
Under `repo`, a commit that edits ops.yaml moves the PR head. The ops workspace must then be torn down and re-cut (`redo_stage_1`), and until it is, `run_binding` reads the old ops, so R22's refusal would name `fr ops publish` when the real fix is re-cutting stage 1. The commit also changes the PR's diff, so under R15 every proof of every row-naming op goes stale after any op fix. The spec should: leave fr's own artifact paths out of the R15 diff comparison under `repo` (or state the consequence); make R22 name the re-cut under `repo`; define how `fr ops prove`, inside the container and without gate state, finds "the newest product commit below fr's own evidence commits"; and cover `repo` in a scenario.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · The followup validator cannot hold rows_without_op alone, and a followup none: is not said to leave rows out

check: codebase
target: spec
evidence: packages/fr/src/fr/run/followup.py:95-98 (none allows no other key), :99-100 (a declaration needs ops or tester steps); packages/fr/src/fr/ops/model.py:198-206 (OpsFile none vs ops); R5, R7
scope: R5 and R7 add this key to a model whose current rules refuse it
A debug run whose only manual item is a row left out with a reason cannot write `rows_without_op`. With `none:` no other key is allowed, and without it the declaration is refused for having no ops or tester steps. R5 says the plan's `none:` leaves out every such row, but says nothing about a followup's `none:`. The spec should say that a followup `none:` leaves out every row, or relax the validator so `rows_without_op` can stand alone. It should also say whether `none:` together with `rows_without_op` is refused in ops.yaml.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · A row left out with a reason loses its walk route and checkbox, and nothing says whether it still owes a walk

check: consistency
target: spec
evidence: R5, R23; packages/fr/src/fr/record/pr_body.py:1369-1435 (today every operator-driven pre-merge row gets a walk command and a Ready checkbox)
scope: R23 removes the route for all rows, including those R5 leaves out
After R23 a left-out row shows only its reason. It has no command, no checkbox, no op and no gate, so if its walk is still owed before the merge, nothing routes it or holds it. The spec should say either that leaving a row out means no walk is owed before the merge, or that a left-out row keeps its walk route (and say what holds it).

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The row sets in R2, R6 and R7 and the Compatibility warning do not line up

check: consistency
target: spec
evidence: R2 ("not walked yet"), R6 ("a rows: id that is not such a row … A row that is already walked may keep its op"), R7 (R2, R3, R5, R6, but not R12), Compatibility ("fr ops gate prints a warning for an uncovered row")
scope: the inconsistencies are in this spec's own text
R6 refuses ids that are not "such a row", meaning R2's set of rows not walked yet, and then lets walked rows keep their op. The R6 check needs its own set: pre-merge, operator-driven rows of the run, walked or not. Debug ops can name rows (R1), but R7 does not hold debug runs to R12, so a check could close a row that names harnesses. The `fr ops gate` warning in Compatibility has no requirement or acceptance row, and no Design shape entry. These should be aligned.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The Design shape leaves out files the Design needs, and the sequence diagram shows only the quiet case

check: plan
target: spec
evidence: Design shape vs Design text; packages/fr/src/fr/journal/model.py:90 (OP_BODY_KEYS, op_body: the new head, text, harness and model keys); packages/fr/src/fr/artifacts/registry.py:631-655, 840-850, 862-905, 988-1003 (four version bumps, plus migration modules); packages/fr/src/fr/commands/run_cmd.py:1143 (brainstorm and spec-review prose refusal, the R4 warning); packages/fr/src/fr/ops/attest.py (--harness, --model); packages/fr/src/fr/ops/apply.py:313 (R13); packages/fr/src/fr/ops/refresh.py (R21)
scope: the shape is a picture of this change and draws less than the text describes
The tree leaves out journal/model.py, registry.py and the migrations, run_cmd.py, attest.py and apply.py, and refresh.py. It also leaves out docs/ops.md, the five skills and the two scenarios (outside its root). The mermaid step "O->>F: op evidence and the row's walk, one commit" is true under quiet. Under `repo` the evidence goes to the ops branch, which the text and the diagram should say.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · fr ops publish can reuse sync_exit_labels only if it treats the non-raising outcomes as refusals and reads the digests itself

check: codebase
target: spec
evidence: packages/fr/src/fr/verification/labels.py:174-189 (off and unsupported-forge outcomes return a warning), :197-203 (an unreadable exit returns SyncOutcome.unknown), :115-125 (_target with an explicit PR never checks that it is open), :239-305 (publish_obligations returns nothing about the old or new digest); packages/fr/src/fr/run/deliver.py:186-197 (deliver maps unknown to a refusal)
scope: the reuse claim and R17/R18's outputs are this spec's
Reuse is sound in general: labels and marker keep one writer, and the explicit `pr` parameter exists. But `sync_exit_labels` reports an unreadable exit, a forge that cannot label, and `forge.labels: off` as outcomes, not exceptions. It also never says the old or new digest. R18 should list those cases as refusals, as `deliver_label_sync` does. "Prints the old and new digest" needs its own lifecycle read before and after. The "PR is not open" check of R18 must be made before the call.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-29T23:16:06+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · The walk-<row-id> stub passes self-review as written, against the stub's own invariant

check: consistency
target: spec
evidence: R9 (stub writes check: proof plus the walk's commands); packages/fr/src/fr/ops/stub.py:1-7 and packages/fr/src/fr/commands/ops_cmd.py stub docstring (a stub's check is TODO so an unfinished stub cannot pass); packages/fr/src/fr/plan_review/checks.py:668-679 (only TODO is refused); packages/fr/src/fr/record/pr_body.py:1334-1366 (prerelease_route, the hand-assembled line)
scope: the new stub shape is this change's; unsure whether intended, tagged in scope
With `check: proof` and commands copied from `walk_command` or `prerelease_route`, the stub is a finished op that nobody has read. That is the #2296 failure: steps carried as text that nothing checked. Either keep a sentinel self-review refuses until the agent confirms the commands, or say in the spec why a proof stub needs no review and who checks its `commands:`.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-29T23:16:06+00:00 -->
### spec-review · review · independent spec review: 16 findings

verified:
- packages/fr/src/fr/ops/gap.py:150-171 — ops_gap returns [] unless an ops-post instance is in the gates; it reads Test Plan steps only
- packages/fr/src/fr/defaults/verifications/prerelease.yaml:7-8, client-live.yaml:7-8 — when: pre-merge, driver: operator, no gate declared
- packages/fr/src/fr/record/pr_body.py:1326, 1334, 1369 — walk_command, prerelease_route, pre_merge_owed_lines; Ready checkbox at 1430-1434
- packages/fr/src/fr/ops/model.py:46-70, 83-89, 191-206 — Op/_OpFields have no rows link; OpsFile has none:
- packages/fr/src/fr/verification/labels.py:132 — sync_exit_labels(repo_root, state, pr, *, client)
- packages/fr/src/fr/run/deliver.py:125, 186 and packages/fr/src/fr/commands/verification_cmd.py:213-218 — sync callers (spec-bearing steps, deliver, verification set only when changed)
- packages/fr/src/fr/verification/lifecycle.py:95 — run_owed; packages/fr/src/fr/ops/gate.py:1685 — run_binding
- packages/fr/src/fr/ops/evidence.py:77, 160 — recorded_close, record_op; journal/model.py:90 OP_BODY_KEYS lacks head and text
- packages/fr/src/fr/ops/gate.py:1137, 1170 — _closed, _excluded; refresh.py:118 closure_exclusions
- packages/fr/src/fr/ops/gate.py:156 and packages/fr/src/fr/commands/ops_gate_cmd.py:347 — GateHost.clean_succession
- packages/fr/src/fr/ops/record_commit.py:94 — Recording.write
- packages/fr/src/fr/commands/closeout_cmd.py:443 — _row_walks (amendment fragment kept via fragment_slug_for_spec)
- packages/fr/src/fr/plan_review/checks.py:624 — _ops_gap_issues
- packages/fr/src/fr/run/deliver.py:280 — deliver_prose_gate
- packages/fr/src/fr/verification/rows.py:343 — row_verification_issues
- packages/fr/src/fr/ops/prose.py:20-49, 147 — the post-merge word lists and spec_prose_refusal; record/pr_body.py:249 handwritten_after_merge
- packages/fr/src/fr/ops/lint.py:277 — print_only
- packages/fr/src/fr/ops/stub.py, debug_stub.py, holds.py:256 (pre_merge_op_items), run/followup.py, record/model.py:400 (StepRecord.followup embeds the declaration)
- packages/fr/src/fr/artifacts/registry.py:647 (journal 7), :841 (followup 1), :899 (record 15), :994 (ops 3); artifacts/ops_env.py:1-40 (a hop refuses a new key under the old stamp)
- packages/fr/src/fr/ops/gate.py:2133-2196 — fr-ops-probe / op:<id> as the walker of a passing probe
- packages/fr/src/fr/commands/ops_cmd.py:528, 601, 615, 830, 915 — apply, attest, prove, stub (--run preview), gate; ops_gate_cmd.py:490-497 --gate ops-pre
- packages/fr/src/fr/commands/run_cmd.py:1483-1491 — fr run reshape --reopen-debug; commands/dod_cmd.py:54 fr run dod; cli.py:207 fr push
- docs/ops.md and tests/scenarios/ops-gate-split.sh exist
- decisions q1-opt-out (R5), q2-closer (R10/R11), q3-debug-amend (R20), q4-head-binding (R15), q5-verification (## Verification candidate, ## Test Plan with no walk) — each is followed by the spec
- acceptance.yaml — R1-R27 each cited by one row's origin

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-29T23:16:06+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · New refusals, two files in one commit and "unknown is never covered": each failure path needs one reading as a whole.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-29T23:16:06+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · The head and text binding of a proof and the exclusions for walks are trust boundaries between a PR and the operator.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-29T23:16:06+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The change must hold under quiet, repo and debug runs, and keep the digests of runs already delivered.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Adding Op.rows changes the obligations digest and the trust hash of every op, including ops that name no row

Compatibility now says an unset `rows` is left out of the obligations digest and the trust digest, with a test that holds an earlier published digest.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The followup 1→2 hop contradicts "a pinned declaration keeps its digest"

The followup kind gets `pinned_at: 1` and a stamp span; every reader of the pin digest reads the text as pinned at version 1.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The text binding placed in recorded_close does not reach fr ops status or the ops-pre unit, and its scope is ambiguous

One predicate in evidence.py, called by recorded_close and engine.status, for ops that name rows only. The digest is the per-op one of fr.ops.trust.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R13's late walk rests on a record that R15 says does not count

R13 split: a check-closed op gets the missing walk; a proof or attestation from before the op named the row does not count and is made again.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The promise that the op and the row "never disagree" contradicts "a later failed or open result writes nothing on the row"

R10 now records a failing walk and `walk-owed` when a walked row's op is later recorded failed or open.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Taking the op entry back on a failed walk reverses the record-commit contract and loses the trace of an op that ran

The order of the writes is stated: rows and fragment are resolved and judged clean before anything runs, a failed commit leaves both files on disk, and an apply result is never taken back outside stealth.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Moving _row_walks does not give the ops commands what it needs (spec rows, PR head, artifact pin, target fragment)

Only the walk builder moves. The callers bring rows, target fragment, head and pin; the target fragment is defined for planned and debug runs; the status is bookkeeping and the gate decides.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R14's "walked by evidence that counts" is not defined against the gate's existing walk exclusions or against several naming ops

R14 defines it: each naming op closed by evidence that counts and a passing walk outside the head and pin exclusions, worked out each time. The walk names the entry of every naming op.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R21 has no design, and the stage's existing reopen mechanism is not named

R21 and the design extend refresh.py to the ops-pre unit and say how the reopen and the digest relate.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: Under repo placement, a late op re-cuts stage 1, misdirects R22 and makes every row proof stale

R15 compares product code first, so a commit that only changes fr's artifacts keeps proofs; R22 names the re-cut; `head` is defined as the merge base with the feature branch; a repo-placement part is in the scenario.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: The followup validator cannot hold rows_without_op alone, and a followup none: is not said to leave rows out

R5: rows_without_op stands beside ops or tester steps, a whole-file `none:` (followup too) leaves out every such row, and both keys together are refused.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: A row left out with a reason loses its walk route and checkbox, and nothing says whether it still owes a walk

R5: leaving a row out means nobody walks it before this merge; the row keeps its status and the PR body says it was not walked and why.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The row sets in R2, R6 and R7 and the Compatibility warning do not line up

R6 has its own row set, R7 adds R12, and the gate warning is part of R14.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The Design shape leaves out files the Design needs, and the sequence diagram shows only the quiet case

The design shape is two trees with every file named, and the text says what differs from the diagram under `repo`.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: fr ops publish can reuse sync_exit_labels only if it treats the non-raising outcomes as refusals and reads the digests itself

R18 lists the non-raising outcomes as refusals and the design reads the published obligations before and after.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-29T23:16:06+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: The walk-<row-id> stub passes self-review as written, against the stub's own invariant

The stub keeps `check: TODO`, which self-review refuses until the author has read the commands.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-29T23:16:42+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  debug-premerge-row-needs-op: none
  late-ops-published: none
  op-closes-with-its-row: none
  op-proof-bound-to-build: none
  ops-answer-with-the-op: none
  premerge-row-left-out-with-reason: none
  premerge-row-needs-op: none
  premerge-steps-not-prose: none
row_kinds:
  debug-premerge-row-needs-op: candidate
  late-ops-published: candidate
  op-closes-with-its-row: candidate
  op-proof-bound-to-build: candidate
  ops-answer-with-the-op: none
  premerge-row-left-out-with-reason: candidate
  premerge-row-needs-op: candidate
  premerge-steps-not-prose: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-premerge-ops-coverage--premerge-ops-coverage-p2 created=2026-12-29T23:22:44+00:00 -->
### phase-split-2026-12-batch-premerge-ops-coverage--premerge-ops-coverage-p2 · decision · risk-first: the refusal lands and is reviewed before the DevOps stage's trust rules change

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-premerge-ops-coverage--premerge-ops-coverage-p2 created=2026-12-29T23:23:03+00:00 -->
### tier-2026-12-batch-premerge-ops-coverage--premerge-ops-coverage-p2 · decision · hard: it changes which evidence the ops-pre gate accepts, a commit path every op record uses, and an artifact kind

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-premerge-ops-coverage--premerge-ops-coverage-p3 created=2026-12-29T23:23:33+00:00 -->
### phase-split-2026-12-batch-premerge-ops-coverage--premerge-ops-coverage-p3 · decision · ask: ops that change after delivery reach the open PR with one command, and the pages and skills say so

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-31T02:34:58+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: both scenarios run before the merge against the candidate build.

Reason: the step declares nothing to walk (recorded at deliver, R10)
