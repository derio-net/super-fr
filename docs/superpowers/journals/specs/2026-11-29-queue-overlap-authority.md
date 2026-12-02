<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-queue-overlap-authority

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-29T01:11:18+00:00 input=true -->
### brief · discovery · Operator brief and issue #1677, verbatim

## Operator brief (verbatim)

Specify derio-net/super-fr#1677, three wave merge queue gaps left after #1602. Read the issue on the forge first.
1. A conflict hand-back has the session merge `origin/main`, not the queue slot it will land on, so the fix can conflict again with the entries ahead of it.
2. Waves are composed without regard to file overlap. `fr triage check` reports plan overlaps; the queue does not use them.
3. No verb lets the operator queue an arbitrary PR. `fr triage queue add` admits only certain entry kinds; check what it refuses today.

Context:
- Read the wave merge queue spec (`2026-11-19-wave-merge-queue`) and the queue-followups spec (`2026-11-27-queue-followups`), under `docs/superpowers/specs/` or `implemented/specs/`.
- Read the code: `fr/triage/wave_queue.py`, `queue_exec.py`, `wave_overlap.py`, `approval.py`, `queue_requests.py`, and the queue verbs in `commands/triage_*`.
- Follow the AGENTS.md bridge audit rule: read `fr_dispatch` and the herdr runner before you touch hand-back.
-

 Wave-27 batch `arch-triage-ports` is reshaping the triage modules right now, and wave-28 batch `queue-followups-2` (#1772, #1785, #1739, #1742) touches the same queue. Specify against main, and name in the spec what it must sequence after.
- Item 3 interacts with the approval gate, and #1798 (a session's identity can approve) is still open. Say how an operator-queued arbitrary PR stays operator-only.

Scope: write the spec only. Do not plan or implement.
- Work in the fr-isolation workspace that fr-brainstorming opens (branch `feat/queue-gaps-1677`).
- Deliver the spec as a draft PR and report its number.
- Put your question round to the operator with your question tool.
- Redact third-party identities.

## Issue #1677: Queue: hand-backs merge the slot ahead, waves composed by file overlap, and the operator can queue any PR

## Problem

The wave merge queue (#1602) avoids merging `main` into waiting PRs only when git can stack them on its own. Three gaps remain after #1647 (CI economy: cancel superseded runs, skip landed combinations, regenerate generated files in the combination, light lane; PR #1669):

- a real conflict between entries is handed back with a brief to merge `origin/main`, so the PR conflicts again when the entries ahead land;
- waves are composed without looking at which files their batches change, so overlapping batches share a wave and serialise through hand-backs;
- a PR outside the open wave (an fr-arch feature, a hand-started fix) cannot join the queue: it is merged by hand, which re-conflicts every queued PR, or waits as a between-waves entry until no waved batch is unfinished.

## Asks

1. **A hand-back merges the combination ahead of the PR, not `origin/main`.** Today a real conflict found while building a combination is handed back with a brief to merge `origin/main`. When entries ahead of the PR are still in the queue, the session resolves against a main that is about to move, and the PR conflicts again as soon as they land (a second hand-back, budget spent). The brief names the slot commit the PR was being stacked on (`fr-queue/<scope>/slot-<k-1>`, the exact sha `land: push` will fast-forward `main` to) and tells the session to merge that commit. Once the entries ahead land, the PR already contains `main`'s head: no further merge, and its patch-id against `main` is its own change only, so an approval given after those landings stays valid. If an entry ahead is ejected, the slot is rebuilt and the brief is re-issued against the new slot. Seen on 2026-11-24 with #1628 (in the queue) and #1630 (same wave, same 11 files): merging the slot commit `24130aa17` by hand made #1630 land-ready the moment #1628 landed at that very sha.
2. **Compose waves by file overlap.** `fr triage batch suggest`, `batch create --wave` and `batch edit --wave` report pairs of batches in one wave whose expected change sets overlap outside generated files (by the issues' named paths, or, once PRs exist, by the PRs' changed files), and suggest either one batch or different waves. Batches that do not overlap stack in the queue and land together; batches that do are serialised by conflict hand-backs whatever the queue does.
3. **The operator (the orchestrating session) can put any PR into the queue.** Today the queue takes only the open wave's batch PRs, and a stray PR (an fr-arch feature, a hand-started fix) can join only by being merged by hand, which re-conflicts every queued PR (as on 2026-11-24 morning), or as a between-waves entry, which waits until no waved batch is unfinished. Add a verb, e.g. `fr triage queue add --pr <n> [--repo R]`, that admits any open PR of the repo into the open queue (or opens a between-waves queue for it when none is open) as an entry of the current queue, stacked and tested like any other, under the same approval rule (`approved-fr` pinned to the patch-id) and the same trust rules (same-repo branch, allowed author). It records a queue event naming who added it; `fr triage queue remove --pr <n>` takes it out. The wave's drain and release then include it, so a stray change ships in the next release without a hand merge.

Tests per ask: a hand-back brief names the slot commit and is re-issued after an ejection; `suggest`/`--wave` report an overlapping pair; `queue add` admits a non-wave PR under the approval and trust rules, records who added it, and the wave's drain waits for it.

Refs #1602, #1647, #1669. Moved here from #1647 so that PR #1669 stays scoped to CI economy.

<!-- fr:journal kind=discovery scope=spec id=shipped created=2026-11-29T01:11:18+00:00 -->
### shipped · discovery · #1677's three asks already shipped in PR #1688

Spec 2026-11-24-wave-queue-gaps R1-R16 (slot hand-back, re-issue, carry; overlap report; queue add/remove --preapproved) merged 2026-11-26 as PR #1688 with gate:tester; row wave-queue-gaps-live is walk-owed, which is why #1677 is open.

<!-- fr:journal kind=decision scope=spec id=d-scope created=2026-11-29T01:11:18+00:00 decided_by=operator -->
### d-scope · decision · Scope: the residual gaps only

Operator chose a new spec for what #1688 left; #1677 stays the tester-walk tracker.

<!-- fr:journal kind=decision scope=spec id=d-overlap created=2026-11-29T01:11:18+00:00 decided_by=operator -->
### d-overlap · decision · Overlap: plan files in the expected set, overlapping entries ordered behind

Operator chose: wave_overlap reads plan files between PR files and cited paths; the queue orders overlapping unbuilt entries behind the others; waves are never edited.

<!-- fr:journal kind=decision scope=spec id=d-early created=2026-11-29T01:11:18+00:00 decided_by=operator -->
### d-early · decision · Early brief only on a real trial-merge conflict

Operator chose a trial merge (trial_conflicts) onto the queue's last standing combination, for overlapping waiting entries only; a conflict is a normal hand-back. Overlap alone never briefs.

<!-- fr:journal kind=decision scope=spec id=d-authority created=2026-11-29T01:11:18+00:00 decided_by=operator -->
### d-authority · decision · Operator-only deferred to #1798 behind one QueueAuthority port

Operator chose no interim guard; the queue's identity decisions move behind one port with today's behaviour, which #1798 later replaces.

<!-- fr:journal kind=decision scope=spec id=d-refusals created=2026-11-29T01:11:18+00:00 decided_by=operator -->
### d-refusals · decision · queue add keeps every refusal

Operator chose to lift none of the refusals (author, fork, base, reserved kinds).

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-11-29T01:11:18+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: design-risk. the brief's premise was stale (#1688 shipped all three asks); a second question settled that an early brief fires on a trial-merge conflict, not on file overlap alone

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-29T01:20:06+00:00 -->
### spec-review-1 · review · independent spec review: 12 findings

Findings s1-s12, all in scope, all fixed in the spec. The reviewer verified that every recorded decision (d-scope, d-overlap, d-early, d-authority, d-refusals) is honoured.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Same-pass trial conflicts on one path are ejected wait-behind and never re-enter

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The trial's tip and the hand-back's onto are computed by different functions

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A stable partition after _by_readiness breaks close-out last

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · trial_wanted needs planner state; batch_drive.py is touched

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The one matcher changes plan_overlap's rule

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The authority tripwire cannot tell queue-request judging from PR-author trust

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · QueueAuthority cannot decide without facts and a per-repo client

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · _eject's gap is the ref of a never-built non-batch entry

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The plan read reaches modules the shape omits

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The fr-wave-driver explainer is made stale

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R6's eject detail drops the paths

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-11-29T01:20:06+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · Sequencing issue numbers and the unverifiable batch

Independent spec review (fr-spec-reviewer).

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-29T01:20:06+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · trial and ordering paths hinge on same-pass interactions that need targeted planner tests

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-29T01:20:06+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · trial git failures, unread plans and unread files fall back and must warn once

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Same-pass trial conflicts on one path are ejected wait-behind and never re-enter

R7 added: a trial conflict sharing a path with an earlier conflict this pass is not ejected and keeps its place; §C step 4.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The trial's tip and the hand-back's onto are computed by different functions

R5/R6 now trial onto the pass's stack target (aimed) and use a result only while head and target are unchanged; §C steps 1 and 3.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A stable partition after _by_readiness breaks close-out last

§B puts the overlap group into the sort key after c.last; R3 says the close-out is last whatever it shares; test named in Verification.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: trial_wanted needs planner state; batch_drive.py is touched

Trials are now a planner action (queue-trial) run through a port and used next pass; batch_drive.py is in the Design shape; §F names the held-module lines and states the window is entries[:depth] before landing.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The one matcher changes plan_overlap's rule

R2 names the rule exactly (equality, same_file only with a cited side, plan_overlap's glob rule incl. **/ and * ? only); new path_match module avoids the import cycle; plan_overlap's reports stay identical.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The authority tripwire cannot tell queue-request judging from PR-author trust

R9 scopes the port to the recorded identity and the R13 adder check; PR-author trust stays; the tripwire checks no viewer_login in the two modules and no adder-vs-allowed_authors comparison in _preapprove; is_operator is asked inside _preapprove at the same place and order (R10).

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: QueueAuthority cannot decide without facts and a per-repo client

requester(repo) uses the repo's client; is_operator(adder, repo, facts) takes the pass's facts; the authority holds none.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: _eject's gap is the ref of a never-built non-batch entry

R5 restricts trials to batch entries; Out of scope says why; the wrong _eject line is gone from §C and the shape.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The plan read reaches modules the shape omits

§A gives the plans map keyed by batch id through every surface, names the CLI-verb and dispatch read paths, and batch_dispatch.py and triage_batch_cmd.py are in the shape.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The fr-wave-driver explainer is made stale

§G and the shape name docs/explainers/fr-wave-driver.md and the fr-triage.md stamp.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R6's eject detail drops the paths

R6 now: the detail names the paths and adds the trial note.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-11-29T01:20:06+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: Sequencing issue numbers and the unverifiable batch

§E names #1520 under #1318 and says the plan confirms queue-followups-2 against the live state.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-29T01:20:09+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  queue-overlap-live: tester
  queue-overlap-order: none
  queue-overlap-plan-paths: none
  queue-request-authority: none
  queue-trial-handback: none
row_kinds:
  queue-overlap-live: live
  queue-overlap-order: none
  queue-overlap-plan-paths: none
  queue-request-authority: none
  queue-trial-handback: none
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=prereqs-landed created=2026-12-02T08:57:02+00:00 -->
### prereqs-landed · discovery · Spec §E prerequisites have landed on main (6c5817d44)

arch-triage-ports (#1520) and queue-followups-2 (#1739, #1772, #1742, #1785) are all closed and merged; main is at 6c5817d44. The plan re-checks the spec's file:line citations against this sha.

<!-- fr:journal kind=decision scope=spec id=gate-no-questions-brainstorm created=2026-12-02T08:57:02+00:00 -->
### gate-no-questions-brainstorm · decision · Operator gate `brainstorm` cleared without asking

Batch queue-overlap-authority implements the already-merged spec docs/superpowers/specs/2026-11-29-queue-overlap-authority-design.md (PR #1804) as its contract; the batch brief forbids re-brainstorming. Its operator decisions (d-scope, d-overlap, d-early, d-authority, d-refusals) were answered in two rounds in that run and are in this spec journal.
