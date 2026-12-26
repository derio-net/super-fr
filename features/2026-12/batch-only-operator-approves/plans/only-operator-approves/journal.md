<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-only-operator-approves--only-operator-approves

<!-- fr:journal kind=decision scope=plan id=ooa1-own-login-on-the-list created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-own-login-on-the-list · decision · fr's own login on the approvers list is an approver like any other (phase 1)

R2 comes before R4 when the login fr acts as is on the list: its label then counts without
`preapproved-fr`. fr cannot tell the operator's own label from the driver's when both use one
login. The docs tell the operator to give the sessions a login of their own and to keep it
off the list.

<!-- fr:journal kind=decision scope=plan id=ooa1-relabel-is-the-only-remedy created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-relabel-is-the-only-remedy · decision · A force-push or a move that is no clean succession counts as a changed diff (phase 1)

`Refused.moved` is true for the three refusals whose only remedy is to add the label again:
the diff changed, a force-push, and a head that is not a clean succession. All other refusals
are "cannot be told" and leave the record.

<!-- fr:journal kind=decision scope=plan id=ooa1-stale-void created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-stale-void · decision · A label added again at the live diff is a first approval, also when the old record would be voided (phase 1)

In a repo with the list, a listed login's label at the live diff counts whatever the record
says. So a label that was removed and added again between two passes is recorded, not voided.
Without the list this stays a void, as before.

<!-- fr:journal kind=discovery scope=plan id=ooa1-facts-schema created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-facts-schema · discovery · Facts are schema 27, because a config with `approvers` is a new key on disk (phase 1)

An older fr refuses a facts file with the new key, so the stamp moves. A file below 27 reads as
having no list until the next collect; the driver collects before it decides. Another batch that
bumps the facts schema will conflict here.

<!-- fr:journal kind=discovery scope=plan id=ooa1-page-under-another-login created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-page-under-another-login · discovery · A page drawn under another login than the driver's shows the driver's own approval as not counted (phase 1)

A page knows fr's own login from the facts (the login that ran collect). When someone draws the
page after collecting under another login, the driver's preapproved label looks like another
login's. The page then shows less than the driver counts, never more, so R6 holds.
docs/merge-protection.md says so.

<!-- fr:journal kind=discovery scope=plan id=ooa1-approval-labels-module created=2026-12-26T12:38:53+00:00 phase=1 -->
### ooa1-approval-labels-module · discovery · The label creation moved to triage/approval_labels.py (phase 1)

approval.py had no room under its 1,000 lines. `ensure_approval_label`, `approval_label_missing`
and `facts_without_label` moved with their callers. The new verdict is `approval.judge_label`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the adder read was split out of label_trusted while going green, so both questions share it; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the preapproval rule is one function in label_trust.py that the driver and the verdict share; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the admission refusal and the entry's events became shared helpers while going green; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-26T12:38:53+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

the scenario reuses merge-train-label-gate's fake forge, and quiet_clone's second half became quiet_config; nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=earlier-round-1 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-1 · finding [open] (reviewer: in scope) · A failed push read makes --preapproved replace an approver's own approved-fr and record instead of waiting (phase 1)

Raised by ReviewerPhase1 as p1-r1.

**p1-r1: medium. `packages/fr/src/fr/triage/operator_entries.py:328-331` and `approval.py:383`**
- **What goes wrong:** a failed read of the branch's pushes makes the driver throw away an approver's own good approval. `judge_label` returns a failed push read as `cause="labelled"` with `unread=None`. `_preapprove` only waits when `unread` is set, so it goes on. Its docstring says "One it cannot judge this pass waits."
- **Case (I ran it):** PR #10 has a recorded approval from listed login `op`, a counting `preapproved-fr`, and a `--preapproved` request. On the next pass `head_changes` raises HTTP 503. The driver posts the audit comment, records a new approval, removes `op`'s `approved-fr` and adds its own.
- **Effect:** R3 says this approval should not count on that pass and the record should stay. Instead the PR stays approved, and the approval now ends when `preapproved-fr` goes, although `op` approved the PR directly.
- **Fix:** pass the `Unread` from `labelled_first` through `Refused` into `Judged.unread`, keeping `cause="labelled"`. `_preapprove` then waits, and `board_reads` no longer needs to re-read the cached changes. Add a test: removing `or now.unread is not None` breaks nothing in the 12 related test files I ran.
- **Scope:** in, because this phase wrote the branch that replaces the label.

<!-- fr:journal kind=finding scope=plan id=earlier-round-2 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-2 · finding [open] (reviewer: in scope) · Setup docs omit that a driver running as a listed login keeps its approval after preapproved-fr is removed (phase 1)

Raised by ReviewerPhase1 as p1-r2.

**p1-r2: medium. `docs/merge-protection.md:515-535`, and the comment text in `operator_entries.py:252`**
- **What goes wrong:** the setup steps never say which login the driver uses. If the driver runs as the operator, whose login is on the list, `preapproved-fr` no longer controls the approval.
- **Case (I ran it):** `approvers: [robot]`, and fr acts as `robot`. The driver preapproves, then `preapproved-fr` is removed. The PR is still approved on the next pass.
- **Effect:** line 535 ("When you remove `preapproved-fr`, that approval ends on the next pass") and the audit comment are both false in this setup. An operator who follows the five steps and keeps running the driver himself is in it. The journal accepts the behaviour (`ooa1-own-login-on-the-list`), but the page does not state it.
- **Fix:** add a step that the driver must also run under a login that is not on the list. Say what happens otherwise: remove `approved-fr` too.
- **Scope:** in, because these are new docs that promise something the code does not do in a likely setup.

<!-- fr:journal kind=finding scope=plan id=earlier-round-3 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-3 · finding [open] (reviewer: in scope) · A page judges fr's own login by who ran collect, so it can show an approval the driver does not count (phase 1)

Raised by ReviewerPhase1 as p1-r3.

**p1-r3: low. `packages/fr/src/fr/triage/board_reads.py:235-237`**
- **What goes wrong:** a page can show an approval that the driver does not count. The page takes "fr's own login" from `facts.viewer`, the login that ran `collect`.
- **Case (I ran the verdict both ways):** `sam` ran `fr triage collect`, `sam` last added `approved-fr`, `op`'s `preapproved-fr` counts, and a live record exists. The page's reader answers `Approved`. The driver, acting as `robot`, answers "sam is not on this repo's `approvers:` list".
- **Effect:** this breaks R6. The journal entry `ooa1-page-under-another-login` says a page shows "less than the driver counts, never more", which is wrong.
- **Fix:** store the login the driver approved with, for example on the lease or `driver.yaml`, and use it on pages. Without one, show an own-login label as not counted, with the reason. Correct the journal entry.
- **Scope:** in, because the `own=facts.viewer` rule is new here.

<!-- fr:journal kind=finding scope=plan id=earlier-round-4 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-4 · finding [open] (reviewer: in scope) · Docs say the driver's own pages show what it counts, which is false after a clean merge of main (phase 1)

Raised by ReviewerPhase1 as p1-r4.

**p1-r4: low. `docs/merge-protection.md:538`**
- **What goes wrong:** "The driver's own pages show what it counts" is not true after a clean merge of `main`. Every page, the driver's included, is judged with `_no_patch_id`.
- **Case:** `op` labels head A, and the branch then merges `main` cleanly to B. The driver counts the approval. Its own board says the label is not counted and "This page compares no diff". `test_a_label_on_a_head_that_moved_says_what_the_page_did_not_compare` pins that page text.
- **Related text:** `docs/explainers/fr-triage.md` says the board does not count such a label "until the driver … records the approval". The record does not change the page either, because it is stored at head A.
- **Fix:** say that after any later push a page shows the label as not counted, even while the driver counts it. Or give the driver's own pages its patch-id reader.
- **Scope:** in, because the sentence is new and wrong.

<!-- fr:journal kind=finding scope=plan id=earlier-round-5 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-5 · finding [open] (reviewer: in scope) · Two drivers with different unlisted logins replace each other's label and comment on every pass (phase 1)

Raised by ReviewerPhase1 as p1-r5.

**p1-r5: low. `packages/fr/src/fr/triage/operator_entries.py:376-385`**
- **What goes wrong:** two drivers with different unlisted logins replace each other's label forever.
- **Case (from reading the code):** two scopes, say a repo scope on one host and an org scope on another, both hold a `--preapproved` request for the same PR, and `preapproved-fr` counts. Each driver sees the other's `approved-fr` as "another login". It ends its own record, posts a new audit comment, records again and swaps the label. That is one comment and two label writes per driver per pass. `test_with_a_list_another_logins_label_is_replaced_by_the_drivers_own_check` pins one such replacement.
- **Why it is new:** without the list, a label that is already on stops `_preapprove`, so this cannot happen.
- **Fix:** replace another login's label at most once per head. If it comes back at the same head, report it and stop.
- **Scope:** in, because this phase added the replacement.

<!-- fr:journal kind=finding scope=plan id=earlier-round-6 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-6 · finding [open] (reviewer: in scope) · Four new rules (init and dispatch label creation, in-train state, Held relabel) can be removed with the related tests still green (phase 1)

Raised by ReviewerPhase1 as p1-r6.

**p1-r6: low. Tests**
- **What goes wrong:** four new rules can be removed without failing any of the 12 related test files I ran:
  - `commands/init_cmd.py:173`: `listed` forced to False, so `fr init` never creates `preapproved-fr`.
  - `triage/batch_dispatch.py:952`: the same for the first dispatch.
  - `triage/wave_queue.py:1557`: `and not uncounted` removed, so a train member whose label does not count reads `in train …`.
  - `triage/approval.py:384`: the `Held` half removed, so a label added again at the live head stays held when git cannot relate it to the old record.
- **Limit:** I did not run the full suite or `test_triage_batch_drive_cmd.py` against these changes.
- **Fix:** add one short test for each.
- **Scope:** in, because the untested lines are new.

<!-- fr:journal kind=finding scope=plan id=earlier-round-7 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-7 · finding [open] (reviewer: in scope) · batch merge run by the operator ends the driver's approval, swaps in the operator's own label, then refuses as not approved (phase 1)

Raised by ReviewerPhase1Round2 as p1-r1.

**p1-r1: medium. `packages/fr/src/fr/triage/operator_entries.py:357` and `approval.py:384`**
- **What goes wrong:** when the operator runs `fr triage batch merge` himself, fr takes his login for the driver's. It ends the real driver's approval and puts the operator's own label in its place.
- **Case (I ran it):** this is the setup the docs recommend, with `approvers: [op]` and the driver running as `robot`.
  - PR #101 has a `preapproved-fr` that counts, plus the driver's own `approved-fr` and record.
  - `op` runs `fr triage batch merge b1 --yes`.
  - fr ends the record ("robot is not on this repo's `approvers:` list"), posts the audit comment, removes `robot`'s label and adds `op`'s.
  - It then exits 2 with "not approved: b1".
- **Effect:**
  - A good approval is refused.
  - `approved-fr` now carries `op`'s name, although `op` never added it. It therefore outlives `preapproved-fr`, while `docs/merge-protection.md:541` promises the opposite for a driver that is not on the list.
- **Fix:**
  - In a `batch merge` pass (`queue_only`), do not replace labels.
  - There, do not end a live record whose label another login added while `preapproved-fr` counts. Say that the label is the driver's to judge, as a drawn page does.
  - Add this case as a test.
- **Scope:** in, because this phase added both the ending and the replacement.

<!-- fr:journal kind=finding scope=plan id=earlier-round-8 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-8 · finding [open] (reviewer: in scope) · The replaced marker is posted before the replacement, so one failed write blocks the preapproval at that head with a false reason (phase 1)

Raised by ReviewerPhase1Round2 as p1-r2.

**p1-r2: medium. `packages/fr/src/fr/triage/operator_entries.py:378-392` and `:420`**
- **What goes wrong:** the "replaced" marker is posted before the replacement happens. If a later write fails, fr takes the replacement as done and stops at that head.
- **Case (I ran it):** `sam`'s `approved-fr` is on, and `op`'s `preapproved-fr` counts.
  - The comment is posted, then removing the label fails with HTTP 502. A failed write of the record does the same.
  - On the next three passes the PR is not approved. fr says it "replaced another login's label there once and such a label is back", which is false.
  - If only the final label add fails, the driver recovers.
- **Effect:** one short forge error blocks a preapproved PR until a person removes the label or a new head is pushed. The message sends the operator looking for a second driver that does not exist.
- **Fix:** count a replacement only when it happened. For example, also require a `labeled` event for `approved-fr` by fr's own login after the marker comment. Add tests for a failed record and a failed removal.
- **Scope:** in, because the marker is new in the fix for the earlier p1-r5.

<!-- fr:journal kind=finding scope=plan id=earlier-round-9 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-9 · finding [open] (reviewer: in scope) · Preapproval waits forever, without saying so, when the order of an approver's label and the pushes can never be told (phase 1)

Raised by ReviewerPhase1Round2 as p1-r3.

**p1-r3: low. `packages/fr/src/fr/triage/operator_entries.py:355` and `approval.py:390`**
- **What goes wrong:** the fix for the earlier p1-r1 also waits in cases that no later pass can resolve. `told` is False for every refusal that is not `moved`, not only for a failed read.
- **Case (I ran it):** `op` added both `approved-fr` and `preapproved-fr`. Either a push has the same second as the `approved-fr` label, or the push record holds nothing before it.
  - The driver never approves, and a new green head does not help.
  - It says why the label is not recorded, but not that it holds up the preapproval or that removing `approved-fr` fixes it.
- **Effect:** this breaks R4 ("the driver approves each green head"). It also contradicts `docs/explainers/fr-wave-driver.md:447` ("does not stop the driver").
- **Fix:** wait only on a failed read, which includes an unread patch-id or succession. For an order that cannot be told, let the driver make its own checks, or report once that removing `approved-fr` lets it continue.
- **Scope:** in, because the wait is new in this phase.

<!-- fr:journal kind=finding scope=plan id=earlier-round-10 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-10 · finding [open] (reviewer: in scope) · No test covers _page_ids, so the driver's pages can lose the compared diffs unnoticed (phase 1)

Raised by ReviewerPhase1Round2 as p1-r4.

**p1-r4: low. `packages/fr/src/fr/triage/wave_driver_reads.py:248`**
- **What goes wrong:** nothing tests that the driver's pages really get the diffs its pass compared.
- **Case (I ran it):** I made `_page_ids` always return an empty map. All 399 tests in the drive, board-reads and approver-board files passed. In the wider set of related files, only the four `test_init_scaffold.py` tests failed, and they also fail without the change. The existing tests use a fake `_page_ids`, expect `{}`, or pass `driver_ids` by hand.
- **Effect:** the fix for the earlier p1-r4 can be lost unnoticed. The driver's board would again show a counted approval as not counted after a clean merge of `main`.
- **Fix:** add one test that runs a pass on a PR whose head moved by a clean merge, then checks the approval on the board the driver writes.
- **Scope:** in, because the method is new and untested.

<!-- fr:journal kind=finding scope=plan id=earlier-round-11 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-11 · finding [open] (reviewer: in scope) · Under a counting preapproved-fr, an approver's approved-fr added again at the new diff is voided and removed because the old record decides first (phase 1)

Raised by ReviewerPhase1Round3 as p1-r1.

**p1-r1: low. `packages/fr/src/fr/triage/approval.py:360-361`**

**What goes wrong:** when a PR has a counting `preapproved-fr` and an old record, fr strips the operator's own new approval. The `preapproved-fr` branch returns the record's verdict before it looks at who added `approved-fr` and at which head.

**Case (I ran it through the settle functions and the operator-entry pass):**
1. `op` is on the list and has added `preapproved-fr`. The driver approves and records head A.
2. A push changes the diff to head B.
3. `op` reviews B, removes `approved-fr` and adds it again before the driver's next pass.
4. The driver voids the record of A, removes `op`'s new label, and comments "approval voided … Review the new head and label it approved-fr again."

Without `preapproved-fr`, the same steps record `op`'s approval at B.

**Effect:**
- The operator is told to repeat a review he just did.
- If B is green and still queued with `--preapproved`, the driver approves it itself one pass later.
- If B's checks are not green, or the request was removed, the operator's approval is lost until he labels again. With pending checks it stayed unapproved on all three passes I ran.
- It fails on the safe side: nothing merges that should not.

**Conflict in the documents:** the code follows the spec table's first row ("judged by the record, as today"). It contradicts R2 and the journal decision `ooa1-stale-void`, which says a listed login's label at the live diff counts "whatever the record says". Before `1122eef84a`, a listed login's label was judged first, so this case worked.

**Fix:** when the record's verdict is `Void` under a counting `preapproved-fr`, first check whether a listed login added `approved-fr` at the live diff. If so, return `First`; otherwise keep the void. Add that case to `test_under_a_preapproval_the_record_decides_whoever_added_the_label`, and add the exception to the spec's first row. If you prefer the current behaviour, correct `ooa1-stale-void` instead.

**Scope:** in, because the simplification in this range introduced it.

<!-- fr:journal kind=finding scope=plan id=earlier-round-12 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-12 · finding [open] (reviewer: in scope) · The setup steps move the driver off the owner's login, which ends an owner grant, so pr_authors and queue are dropped and nothing merges (phase 1)

Raised by ReviewerPhase1Round5 as p1-r1.

**p1-r1: medium. `docs/merge-protection.md:523-528`**
- **What goes wrong:** the setup steps stop every merge in a repo that runs on an owner grant. That is a private quiet repo with no rule on `fr-config`, set up as "Trust one quiet configuration commit" describes. The grant holds only while fr acts as the owner. Step 5 moves the driver to a login that is not the owner.
- **Case (I ran it on the grant test's fake GitHub, with `approvers`, `pr_authors` and `queue: {ci: push}` in the file):**

| fr acts as | `approvers` | `pr_authors` | `queue` | Allowed PR authors |
|---|---|---|---|---|
| the owner | `[owner]` | `[owner, sessions]` | `ci: push` | both |
| the sessions' login | `[owner]` | dropped | dropped | the sessions' login only |

- **Effect:**
  - Without `queue:` the driver refuses the repo's queue, so nothing lands there. The operator's own PRs are no longer accepted either.
  - Granting again as the new login is refused: "authenticate as the personal owner or an active organization owner".
  - fr prints why it ignores the grant and the keys, but this section never mentions that the steps cause it.
  - Step 4 also moves the `fr-config` tip, which ends the grant until it is renewed.
- **Fix:** add a first step. Under quiet, `pr_authors` and `queue` count only with an enforced review rule on `fr-config`, or with an owner grant, which ends when the driver stops running as the owner. So set up the rule before step 5 (`scripts/setup-config-app.sh <owner>/<repo> --rules-only`). Where the plan allows no rule, the driver cannot move to another login.
- **Scope:** in, because these new steps tell the operator to make the switch that breaks the setup.

<!-- fr:journal kind=finding scope=plan id=earlier-round-13 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-13 · finding [open] (reviewer: in scope) · A running driver that checked the repo's labels before the list was added never creates preapproved-fr, yet tells the approver to add it (phase 1)

Raised by ReviewerPhase1Round5 as p1-r2.

**p1-r2: low. `packages/fr/src/fr/triage/operator_entries.py:324-328` and `:382`**
- **What goes wrong:** a running driver may never create `preapproved-fr` after you add the list. `_preapprove` remembers the repos it has checked in `driver._preapproved`, which lasts for the whole process. A check made before the list existed marks the repo as done, without that label. The other callers use a set that is new on each pass.
- **Case (I ran it):**
  1. With no list, the driver preapproves two PRs that the operator added.
  2. The list is then added. On the next three passes fr says "the PR carries no preapproved-fr label: a login on this repo's `approvers:` list adds it".
  3. The label is never created in the repo. A new driver object creates it at once.
- **Effect:** the operator is told to add a label that does not exist. This breaks R4 ("fr creates the label in the repo when it is missing"). It follows the documented order: new fr first, then the list. It affects only a repo with no selected open batch PR, because the settle step or a dispatch creates the label otherwise.
- **Fix:** use the per-pass `driver._label_seen` in both calls, or include `listed` in the remembered key. Add this case as a test.
- **Scope:** in, because the `listed` label and the call at line 328 are new here, and the old memory does not account for them.

<!-- fr:journal kind=finding scope=plan id=earlier-round-14 created=2026-12-26T14:30:05+00:00 phase=1 state=open review_scope=in -->
### earlier-round-14 · finding [open] (reviewer: in scope) · The setup steps do not say that approved-fr labels the sessions added earlier under the operator's login still count (phase 1)

Raised by ReviewerPhase1Round5 as p1-r3.

**p1-r3: low. `docs/merge-protection.md:517-528`**
- **What goes wrong:** the steps do not say that approvals the sessions made earlier under your login still count. Until step 5 the sessions act as you, so fr cannot tell their `approved-fr` from yours.
- **Case (I ran it):** `approved-fr` was added by login `op` before the list existed. The list `[op]` is then added and fr moves to another login. The PR is still admitted on both later passes.
- **Effect:** a PR that a session approved itself, and that waits on red checks or a gate, still merges once it is ready, if its diff has not changed. The operator believes that only he has approved since the switch.
- **Fix:** add a last step. After the switch, check every open PR that carries `approved-fr` or `preapproved-fr`, and remove each label you did not add yourself.
- **Scope:** in, because the new steps promise approvals "to yourself" and leave this out.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-26T14:30:05+00:00 phase=2 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The setup docs do not say that the sessions' new write login can itself approve a change to fr-config, so a session can add an approver despite the review rule (phase 2)

docs/merge-protection.md, the setup steps and `A change to the list`. The rule that setup-config-app.sh makes asks for one approval and does not say whose. With a write login of their own, a session can approve and merge a change to `approvers:`. Say so, and tell the operator to make himself code owner of `.fr/` on the configuration branch and to require a code owner's review there. Fixed in phase 2, which edits the same page.

<!-- fr:journal kind=decision scope=plan id=p1-no-own-login created=2026-12-26T14:30:05+00:00 phase=1 -->
### p1-no-own-login · decision · fr has no special case for its own login (replaces ooa1-own-login-on-the-list) (phase 1)

The driver and the sessions may share a login, so who added approved-fr under a preapproval proves nothing. While an approver's `preapproved-fr` counts and a live record exists, the record decides. Otherwise the last adder of `approved-fr` must be on the list, fr's own login included. So a login the driver runs as must stay off the list, or its label outlives `preapproved-fr`. The docs and the audit comment say so. The spec's R4 and table were changed to this during the review.

<!-- fr:journal kind=discovery scope=plan id=p1-page-verdict created=2026-12-26T14:30:05+00:00 phase=1 -->
### p1-page-verdict · discovery · A page judges a label the same way whoever draws it (replaces ooa1-page-under-another-login) (phase 1)

The one difference left is the diff. A page somebody draws compares none, so after a later push, even a clean merge, it does not show the approval as counted. The driver's own pages use the diffs its last pass compared. On the same collected facts a page can show less than the driver counts, never more.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-26T14:30:05+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: 14 findings fixed over five rounds; the closing round raised one, for the docs of phase 2 (phase 1)

The closing round read 45ec71bc63 and raised p1-r1, a docs gap that phase 2 fixes, because it edits the same page. Earlier rounds raised fourteen, journaled as earlier-round-1 to earlier-round-14, all in scope and fixed. Round 4 raised none. A fix changes the code a review ticket covers, so each round went to a fresh reviewer (ReviewerPhase1, then Round2 to Round6).

<!-- fr:journal kind=finding scope=plan id=earlier-round-1-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-1 -->
### earlier-round-1-resolved · finding [fixed] · resolves earlier-round-1: A failed push read makes --preapproved replace an approver's own approved-fr and record instead of waiting (phase 1)

The unread push read is carried by the verdict; since 1122eef84a preapproval never touches a label that is on. Tests: test_a_failed_push_read_is_carried_by_the_verdict, test_with_a_list_a_label_that_is_on_is_left_as_it_is.

<!-- fr:journal kind=finding scope=plan id=earlier-round-2-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-2 -->
### earlier-round-2-resolved · finding [fixed] · resolves earlier-round-2: Setup docs omit that a driver running as a listed login keeps its approval after preapproved-fr is removed (phase 1)

The setup steps keep the driver's login off the list and say what happens otherwise. Test: test_the_audit_comment_says_how_the_approval_really_ends.

<!-- fr:journal kind=finding scope=plan id=earlier-round-3-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-3 -->
### earlier-round-3-resolved · finding [fixed] · resolves earlier-round-3: A page judges fr's own login by who ran collect, so it can show an approval the driver does not count (phase 1)

fr's own login is no longer special, so no page needs to know it (1122eef84a).

<!-- fr:journal kind=finding scope=plan id=earlier-round-4-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-4 -->
### earlier-round-4-resolved · finding [fixed] · resolves earlier-round-4: Docs say the driver's own pages show what it counts, which is false after a clean merge of main (phase 1)

The driver's pages use the diffs its pass compared, and the docs say what a drawn page shows. Test: test_the_drivers_page_uses_the_diffs_its_pass_compared.

<!-- fr:journal kind=finding scope=plan id=earlier-round-5-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-5 -->
### earlier-round-5-resolved · finding [fixed] · resolves earlier-round-5: Two drivers with different unlisted logins replace each other's label and comment on every pass (phase 1)

No label is ever replaced (1122eef84a). Test: test_two_drivers_with_a_login_each_write_nothing_in_turn.

<!-- fr:journal kind=finding scope=plan id=earlier-round-6-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-6 -->
### earlier-round-6-resolved · finding [fixed] · resolves earlier-round-6: Four new rules (init and dispatch label creation, in-train state, Held relabel) can be removed with the related tests still green (phase 1)

One test per rule, each failing when its rule is removed (4ada3d3052).

<!-- fr:journal kind=finding scope=plan id=earlier-round-7-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-7 -->
### earlier-round-7-resolved · finding [fixed] · resolves earlier-round-7: batch merge run by the operator ends the driver's approval, swaps in the operator's own label, then refuses as not approved (phase 1)

While preapproved-fr counts the live record decides, whoever added approved-fr. Test: test_an_approver_who_runs_batch_merge_keeps_the_drivers_preapproval.

<!-- fr:journal kind=finding scope=plan id=earlier-round-8-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-8 -->
### earlier-round-8-resolved · finding [fixed] · resolves earlier-round-8: The replaced marker is posted before the replacement, so one failed write blocks the preapproval at that head with a false reason (phase 1)

The marker is gone; a failed comment, record or label write recovers. Test: test_a_failed_write_of_a_preapproval_recovers_on_the_next_pass.

<!-- fr:journal kind=finding scope=plan id=earlier-round-9-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-9 -->
### earlier-round-9-resolved · finding [fixed] · resolves earlier-round-9: Preapproval waits forever, without saying so, when the order of an approver's label and the pushes can never be told (phase 1)

Preapproval no longer waits for the push record. Test: test_an_approvers_label_whose_order_cannot_be_told_does_not_stop_the_preapproval.

<!-- fr:journal kind=finding scope=plan id=earlier-round-10-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-10 -->
### earlier-round-10-resolved · finding [fixed] · resolves earlier-round-10: No test covers _page_ids, so the driver's pages can lose the compared diffs unnoticed (phase 1)

Test: test_the_board_a_pass_writes_counts_an_approval_kept_by_a_clean_merge.

<!-- fr:journal kind=finding scope=plan id=earlier-round-11-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-11 -->
### earlier-round-11-resolved · finding [fixed] · resolves earlier-round-11: Under a counting preapproved-fr, an approver's approved-fr added again at the new diff is voided and removed because the old record decides first (phase 1)

32247feed6: an approver's label at the live diff beats a void. Test: test_under_a_preapproval_the_record_decides_whoever_added_the_label.

<!-- fr:journal kind=finding scope=plan id=earlier-round-12-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-12 -->
### earlier-round-12-resolved · finding [fixed] · resolves earlier-round-12: The setup steps move the driver off the owner's login, which ends an owner grant, so pr_authors and queue are dropped and nothing merges (phase 1)

docs/merge-protection.md: a first step about the review rule and the owner grant (45ec71bc63).

<!-- fr:journal kind=finding scope=plan id=earlier-round-13-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-13 -->
### earlier-round-13-resolved · finding [fixed] · resolves earlier-round-13: A running driver that checked the repo's labels before the list was added never creates preapproved-fr, yet tells the approver to add it (phase 1)

The label check is per pass. Test: test_a_list_added_while_the_driver_runs_creates_the_label_an_approver_needs.

<!-- fr:journal kind=finding scope=plan id=earlier-round-14-resolved created=2026-12-26T14:30:05+00:00 phase=1 state=fixed resolves=earlier-round-14 -->
### earlier-round-14-resolved · finding [fixed] · resolves earlier-round-14: The setup steps do not say that approved-fr labels the sessions added earlier under the operator's login still count (phase 1)

docs/merge-protection.md: a last step to check every open PR that already carries one of the labels (45ec71bc63).

<!-- fr:journal kind=decision scope=plan id=ooa2-one-helper created=2026-12-26T15:34:40+00:00 phase=2 -->
### ooa2-one-helper · decision · Close-out, `after` and the board read a batch PR's gates through one helper over what collect judged (phase 2)

`collect` counts the pass labels of each merged batch PR of a batch not closed out
(`PullRequest.passes_counted`, through `ClientForge.vouched_passes`), and
`PullRequest.gate_labels` puts a pass that does not count back as its hold.
`batch_drive.settled_labels` is the one helper the ledger, the unknown-ledger set and
`dependency_labels` ask. A closed-out batch keeps its labels as read: a close-out starts
only once no gate holds the batch, so no pass is read again for it. A pass whose count
was not read makes the ledger unknown, which holds the close-out. `known_settled_labels`
carries a PR without a read only when its counted labels hold nothing.

<!-- fr:journal kind=decision scope=plan id=ooa2-walkers-walk-again created=2026-12-26T15:34:40+00:00 phase=2 -->
### ooa2-walkers-walk-again · decision · The walkers read a pass that does not count as its hold, so their own pass is the remedy (phase 2)

`Gate.labels` returns `counted_labels`, cached per view. A hand-swapped pass therefore
reads as held, the walker walks the gate again, and its pass writes the `fr:gate-pass`
comment, which makes the label count. A pass whose count cannot be read is a refusal
(exit 2), as an unread label set already was.

<!-- fr:journal kind=decision scope=plan id=ooa2-checker-settings created=2026-12-26T15:34:40+00:00 phase=2 -->
### ooa2-checker-settings · decision · The release checker reads forge.comments from origin/fr-config's quiet switch, else the checkout; a missing branch is unknown (phase 2)

`release_forge.forge_comments_off` follows the spec's reader table literally: no
`origin/fr-config` is unknown (the gate state is unknown and the check refuses), a
branch whose `.fr/settings.yaml` says `placement: quiet` decides, anything else defers to
the checkout's `.fr/settings.yaml` (absent: on). It is read only when a merged PR in the
window carries a post-merge pass label.

<!-- fr:journal kind=finding scope=plan id=ooa2-cut-by-creation created=2026-12-26T15:34:40+00:00 phase=2 state=open review_scope=in -->
### ooa2-cut-by-creation · finding [open] (reviewer: in scope) · The pass-label list is ordered by creation, so a PR opened before the last final and merged after it can sit past a cut list (phase 2)

`collect` lists the merged PRs carrying a pass label newest first, as the forge orders
them: by creation. When such a list returns its limit, the waiting list is unread unless
the oldest PR it returned was created at or before the last final. A PR created before
the final, merged after it, and beyond the limit is not in the list, so a hand-swapped
pass on it is not held by the merge queue's waiting list. `fr release status` and the
release check read every merged PR of the window themselves, so a final is not cut over
it. Closing it needs a read ordered by merge time, or one scoped to the window, which
the label lists do not offer.

<!-- fr:journal kind=finding scope=plan id=ooa2-config-codeowners created=2026-12-26T15:34:40+00:00 phase=3 state=open review_scope=out -->
### ooa2-config-codeowners · finding [open] (reviewer: out of scope) · fr-config cannot hold a CODEOWNERS file, so a personal repo cannot require the operator's own review of a change to approvers (phase 3)

GitHub reads CODEOWNERS only from the root, `.github/` or `docs/` of the base branch,
and fr refuses to adopt or push an `fr-config` whose tree holds anything outside `.fr/`
(`placement.quiet.config_tree_problem`, the hooks' `_fr_config_tree_ok`, marker.ts
`configTreeOk`). The protection check (`config/protection.py`) would accept a rule with
code owners on. docs/merge-protection.md now tells the operator that the review rule
takes any write login's approval, to use a required-reviewer team for `.fr/**` in an
organization, and to read every change to `fr-config` himself in a personal repo.
Allowing `.github/CODEOWNERS` on the configuration branch would close it for personal
repos; it changes the configuration branch's shape in Python, the bash hooks and
fr-harness-core.

<!-- fr:journal kind=finding scope=plan id=ooa2-cut-by-creation-resolved created=2026-12-26T15:34:40+00:00 phase=2 state=fixed resolves=ooa2-cut-by-creation -->
### ooa2-cut-by-creation-resolved · finding [fixed] · resolves ooa2-cut-by-creation: The pass-label list is ordered by creation, so a PR opened before the last final and merged after it can sit past a cut list (phase 2)

collect reads the pass-label lists newest update first (gh `--search sort:updated-desc`
with `updatedAt`, REST `issues?...&sort=updated&direction=desc`), and `passed_cut` is the
oldest update a cut list reached. A PR merged after the last final was updated after it,
so a cut list covers the window exactly when it reached back to the final; otherwise the
repo is unread. Hold-label lists are unchanged. Tests:
test_gate_pass_readers.py::test_a_pr_opened_before_the_last_final_and_merged_after_it_is_never_missed,
test_list_merged_prs_by_label.py::test_the_cli_path_lists_by_last_update_newest_first_when_asked
and ::test_the_rest_path_lists_by_last_update_newest_first_when_asked.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-26T15:34:40+00:00 phase=2 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The setup docs do not say that the sessions' new write login can itself approve a change to fr-config, so a session can add an approver despite the review rule (phase 2)

docs/merge-protection.md, step 1 of "Set up two logins" and "A change to the list", now
say that the review rule on fr-config takes an approval from any login with write access
other than the last pusher, so the sessions' login could approve a change to approvers:
(for example one fr opens through the configuration app). A CODEOWNERS file cannot live
on fr-config (it holds only .fr/, and GitHub reads CODEOWNERS only from the root, .github/
or docs/), so the page says what to do instead: a required-reviewer team holding only the
operator for .fr/** in an organization (setup-config-app.sh keeps it, and fr's protection
check accepts it), and reading every change to fr-config in a personal repo. Filed as
ooa2-config-codeowners.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-26T15:34:40+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the rule went in as one function (vouched_passes) plus counted_labels over it, and the script's copy is held to it by the shared table; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-26T15:34:40+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the scenario reuses merge-train-label-gate's fake forge with two world switches, and the docs link one section of the exit-gates page; nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=phase2-round-1 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-1 · finding [open] (reviewer: in scope) · The walkers walk an uncounted pass again, then `fr gate pass` refuses it (exit 2), against the docs and ooa2-walkers-walk-again (phase 2)

Raised by ReviewerPhase2A as p2a-r1.

**p2a-r1 (P1): the walkers walk everything, then their own pass is refused**
- **Where:** `packages/fr/src/fr/commands/gate_cmd.py:685-688`, reached from `tester/gate.py:466-474` and from `ops/gate.py` `stage_6` and `stage_7`.
- **Case:** a PR carries only a hand-swapped `gate:tester-passed`, and the run is `fr-goal@1`.
  - `Gate.labels` now reads it as held, so `fr tester gate` walks every step with the human.
  - It then runs `fr gate pass --gate tester --run r1 --yes`. That command reads the raw labels, goes to `_require_counted_pass` and exits 2 with no writes.
  - I ran that argv with `["gate:tester-passed"]` and with both labels on the PR. Both exit 2.
- **Contradiction:** `docs/tester-gate.md` ("walks the steps again, and its pass writes the comment") and decision `ooa2-walkers-walk-again` both say this works. Only a schema-2 run that still owes the gate gets through.
- **Why tests miss it:** `TTree.fr` fakes `gate pass` as a plain label swap.
- **Fix:** have the walker put the hold back (remove the pass label, add `gate:<i>`) just before it calls `fr gate pass`. Otherwise it must refuse with the remedy before the first step, and the doc and decision must change. Test it against the real `gate pass`.
- **Scope in:** this phase made the walkers see the gate as held.

<!-- fr:journal kind=finding scope=plan id=phase2-round-2 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-2 · finding [open] (reviewer: in scope) · `dependency_labels` reads a PR with unread labels as ungated though it is in passed_prs or its list was cut, so `after` is satisfied (phase 2)

Raised by ReviewerPhase2A as p2a-r2.

**p2a-r2 (P1): a batch that waits for another is released when the label read fails**
- **Where:** `packages/fr/src/fr/triage/batch.py:563-571`.
- **Case:** the merged PR's `pr_labels` read fails, so `labels` is None, and the PR's `gate:ops-post-passed` was hand-swapped.
  - The PR is in `facts.passed_prs`, not `gated_prs`, so the fallback returns `[]`.
  - `dependency_state` then answers `satisfied`. It also answers `satisfied` when `passed_cut` says the list was cut.
  - The same fallback serves closed-out batches, because collect no longer reads their labels.
- **Fix:** return None (unknown) when the PR is in `passed_prs` or its repo is in `passed_cut`. Add a test for both.
- **Scope in:** R8 names a batch that waits for another, and this phase added both lists without reading them here.

<!-- fr:journal kind=finding scope=plan id=phase2-round-3 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-3 · finding [open] (reviewer: in scope) · `earlier_open` ignores an earlier PR whose ops-post hold was hand-swapped, so later post-merge ops run ahead of it (phase 2)

Raised by ReviewerPhase2A as p2a-r3.

**p2a-r3 (P1): the DevOps landing order ignores an earlier PR with a swapped pass**
- **Where:** `packages/fr/src/fr/ops/order.py:98-123`, also used by `ops/post_ready.py`.
- **Case:** #7 landed before #8.
  - With `gate:ops-post` on #7, `earlier_open` returns `[(7, ('ops-post',))]`.
  - After a hand swap to `gate:ops-post-passed` it returns `[]`, so #8's post-merge ops run ahead of #7's owed ones.
  - The docstring still says a `-passed` label is "trusted as the ledger is".
- **Fix:** also list the `ops-post` pass labels and judge each PR landed before this one with `counted_labels`. A failed read must raise `OrderReadError`.
- **Scope in:** R8 covers every reader and names the DevOps walker.

<!-- fr:journal kind=finding scope=plan id=phase2-round-4 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-4 · finding [open] (reviewer: in scope) · A loose or closed-out PR held by an uncounted pass gets no board or Kanban card and no driver pass (phase 2)

Raised by ReviewerPhase2A as p2a-r4.

**p2a-r4 (P2): the board shows no card for a held PR outside an open batch**
- **Where:** `packages/fr/src/fr/triage/lanes.py:207`, and the same source in `triage/pr_gates.py:108-122`.
- **Case:** a loose PR, or a closed-out batch's PR, carries only a hand-swapped `gate:tester-passed`.
  - It holds the release and the waiting list, but `unlisted_gated_prs` returns `[]`. Neither the board nor Kanban's Needs-you says who must act.
  - A PR in `gated_prs` that also has a swapped second gate shows only the first gate.
  - `loose_prs` skips it too, so the driver never passes it when its rows are walked.
- **Fix:** let collect judge the pass labels of these PRs as it does for batch PRs, and read them through `gate_labels()`. Show a "not read" need when the count is unknown.
- **Scope in:** R8 names the board, and `passed_prs` already holds these PRs.

<!-- fr:journal kind=finding scope=plan id=phase2-round-5 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-5 · finding [open] (reviewer: in scope) · With no final release, every past pass costs about 5 forge reads per full pass, and at 200 PRs the waiting list is unread for good (phase 2)

Raised by ReviewerPhase2A as p2a-r5.

**p2a-r5 (P2): a repo with no final release pays for every past pass on each full pass, then stops admitting gated PRs**
- **Where:** `packages/fr/src/fr/triage/gated_merged.py:104-108` and `:119-140`; `triage/collect.py:1311-1318`.
- **Case:** `queue.release: none` with no `v*` final tag, so `since` is None and every merged PR counts.
  - **Cost:** properly passed PRs lose their hold label, so they were not in these lists before. With 50 of them, `gated_reads` made 251 forge calls on the first pass and 250 on the second (two comment reads, events, permission and view per PR).
  - **Block:** at 200 PRs on one pass label the list is cut, and with no final to reach back to, the repo is unread on every pass. No gated PR is admitted again, and nothing the operator does to a PR clears it.
- **Fix:** keep a counted verdict per PR, as `known_settled_labels` does for batches, and page the pass-label list until it is complete when there is no final.
- **Scope in:** the pass-label lists and the cut rule are new. The second half follows the spec's literal wording, so the spec needs the case too.

<!-- fr:journal kind=finding scope=plan id=phase2-round-6 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-6 · finding [open] (reviewer: in scope) · A pass over a label an untrusted login added re-adds it without a new event, so it never counts and the driver repeats it (phase 2)

Raised by ReviewerPhase2A as p2a-r6.

**p2a-r6 (P2): a pass over a label added by an untrusted login never counts, and the driver repeats it**
- **Where:** `packages/fr/src/fr/verification/labels.py:546-550`.
- **Case:** a login with triage access, or a bot, added `gate:tester-passed`, and every row is walked.
  - Collect reads the gate as held, so the driver plans `gate-pass`. `pass_gate` comments and adds a label that is already there, which creates no new event.
  - I called `pass_gate` twice. `vouched_passes` stayed `()` and the last adder stayed `guest`.
  - The driver reports `gate:tester -> gate:tester-passed` each time, and the next collect holds it again.
  - A schema-2 `fr gate pass` prints "passed" in the same situation.
- **Fix:** when the pass label is on the PR but its adder does not count, remove it and add it again, as `ops/gate.py` `add_queue_label(readd=…)` already does for ops-pre.
- **Scope in:** the driver saw this label as settled before this phase.

<!-- fr:journal kind=finding scope=plan id=phase2-round-7 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-7 · finding [open] (reviewer: in scope) · The acceptance refusal says the PR does not carry a pass label it has, and a failed count loses its reason (phase 2)

Raised by ReviewerPhase2A as p2a-r7.

**p2a-r7 (P2): the acceptance refusal says the PR lacks a label it visibly has**
- **Where:** `packages/fr/src/fr/acceptance/ledger_fold.py:456-461` and `:309-310`; `placement/merged.py:916-924`.
- **Case:** with a hand-swapped `gate:tester-passed`, `_missing` returns `gate:tester-passed`, so the message reads "merged PR #9 does not carry gate:tester-passed".
  - A failed event, comment, permission or settings read becomes None with its error dropped. The operator reads "PR #9's labels were not read", although they were.
- **Fix:** say that the label is there but does not count, with the remedy. Carry the `OpsPreUnreadError` text on `MergedPr`.
- **Scope in:** both wrong messages come from filling `MergedPr.labels` with counted labels.

<!-- fr:journal kind=finding scope=plan id=phase2-round-8 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-8 · finding [open] (reviewer: in scope) · `fr gate backfill` still trusts the raw pass label and reports a held gate as already passed (phase 2)

Raised by ReviewerPhase2A as p2a-r8.

**p2a-r8 (P3): `fr gate backfill` still trusts the raw pass label**
- **Where:** `packages/fr/src/fr/gatebackfill/apply.py:306-308`; `gatebackfill/delivery.py:272-276`.
- **Case:** a PR with a hand-swapped pass label. The plan marks the gate passed. Apply prints "already passed on PR #n; tracked only, no relabel" and files the tracker in the passed form, while the release waits on that gate.
- **Fix:** ask `vouched_passes`. For a pass that does not count, report it with the remedy and do not use the tracked-only form. An unreadable count is the entry's error.
- **Scope in:** R8 says every reader of the gates.

<!-- fr:journal kind=finding scope=plan id=phase2-round-9 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-9 · finding [open] (reviewer: in scope) · A malformed pass label becomes a phantom hold on the release, while collect's waiting list does not find it (phase 2)

Raised by ReviewerPhase2A as p2a-r9.

**p2a-r9 (P3): a mistyped pass label now holds a release, and the readers disagree**
- **Where:** `packages/fr/src/fr/labels.py:278-289`; `triage/collect.py:1264-1277`.
- **Case:** `gate:tester`, a counted `gate:tester-passed` and a stray `gate:ops-post@Prod-passed`.
  - `release_holds` gave `()` for these labels. It now gives `('ops-post@Prod',)`, a label that is not on the PR, so "relabel it" cannot be followed.
  - `_gate_label_names` skips that pass label, so the waiting list does not find such a PR while `fr release status` holds it.
- **Fix:** choose one answer for a malformed pass. Either drop it as before, or hold it everywhere, list it in collect, and name the label that is really on the PR.
- **Scope in:** turning a pass into its hold is new here.

<!-- fr:journal kind=finding scope=plan id=phase2-round-10 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=out -->
### phase2-round-10 · finding [open] (reviewer: out of scope) · GitLab and Gitea lack the label-event and PR-by-head reads, so a pass label cannot be counted there (phase 2)

Raised by ReviewerPhase2A as p2a-r10.

**p2a-r10 (P3): on GitLab a hand-set pass label no longer clears an acceptance row through `ClientMergedPrs`**
- **Where:** `packages/fr/src/fr/placement/merged.py:916-924`; `ghclient.py` `UnsupportedBatchOps`.
- **Case:** by reading the code only, glab and tea have neither `label_events` nor `list_prs_by_head`.
  - The merged-PR read already fails there before any label is judged, so this phase changes nothing today.
  - A backend that gains only `list_prs_by_head` would read every passed PR as "not read".
- **Fix:** none needed now. Note it where GitLab support is tracked.
- **Scope out:** the missing reads are older than this change.

<!-- fr:journal kind=finding scope=plan id=phase2-round-11 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-11 · finding [open] (reviewer: in scope) · release.yml's check job has no PyYAML, so forge_comments_off crashes and nothing is tagged once a merged PR carries a pass label (phase 2)

Raised by ReviewerPhase2B as p2b-r1.

**p2b-r1 · P0 · `scripts/release_forge.py:583` with `.github/workflows/release.yml` ("Check the tip of main and tag it")**
- **Problem:** `forge_comments_off` does `import yaml`, but the `check` job runs `uv run --no-project python scripts/release_check.py check` with no PyYAML. Only the `mode` step has `--with pyyaml==6.0.3`.
- **Case:** I ran the function under a clean uv-managed 3.14 on a quiet repo and got `ModuleNotFoundError: No module named 'yaml'`, exit 1. With `--with pyyaml==6.0.3` it returns `False`.
- **Trigger:** any PR merged since the last final that carries a post-merge pass label.
- **Impact:** under quiet, `expected_version` calls `merged_facts` for release candidates too, so RCs and finals both die. `check` and `main` catch only `ReleaseError` and `GateStateUnknownError`. The run ends in a traceback, tags nothing and files no issue.
- **Why tests miss it:** they run in the project venv, which has yaml.
- **Fix:** add `--with pyyaml==6.0.3` to the `check` step. Add a test that the step provides it, or run the script in an environment without the project.
- **Scope, in:** the import is new in this change.

<!-- fr:journal kind=finding scope=plan id=phase2-round-12 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-12 · finding [open] (reviewer: in scope) · an uncounted pass at an environment with holds_final: false now holds the final, because release_status judges environments from the raw labels (phase 2)

Raised by ReviewerPhase2B as p2b-r2.

**p2b-r2 · P1 · `packages/fr/src/fr/release_status.py:207`**
- **Problem:** `gates` now comes from the counted labels, but `instances = held_gates(labels)` still reads the raw ones. A gate put back in place of its pass is not in `instances`, so its environment's `holds_final: false` is ignored.
- **Case:** I ran it with `final_envs={"stage": False}`:

| Labels | Before this change | Now |
|---|---|---|
| `gate:tester@stage` | close-out only | close-out only |
| `gate:tester@stage-passed`, not counted | nothing waits | **holds the final** |

- **Impact:** one uncounted pass on a staging environment blocks every final. `fr release status`, `--from-json` (the release check) and the train's `queue_release` all use this function. The merge queue's own rule (`wave_queue.py:416`) handles it correctly, so the two disagree.
- **Fix:** keep the result of `_verified_pass` and compute both `release_holds` and `held_gates` from it. Add a test with an environment that holds no final.
- **Scope, in:** putting the hold back is new. With both labels present, the bug existed before.

<!-- fr:journal kind=finding scope=plan id=phase2-round-13 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-13 · finding [open] (reviewer: in scope) · pass_gate re-adds a label that is already on, which makes no new event, so a pass first added by a login without write access never counts (phase 2)

Raised by ReviewerPhase2B as p2b-r3.

**p2b-r3 · P1 · `packages/fr/src/fr/verification/labels.py:547-550` (`pass_gate`)**
- **Problem:** a gate passed again does not count when the label's last adder has no write access (a triage login, a bot, or someone who lost access). `pass_gate` adds a label that is already there, and GitHub records no new `labeled` event for that. The old adder stays the last one.
- **Case:** I ran `pass_gate` against a fake that models this. After the comment and the edit, `counted_labels` still returns `gate:tester`, and a second pass changes nothing. With a writer as the adder it works.
- **Impact:**
  - For a typed schema-2 run, `fr gate pass` prints "passed" while the release stays held.
  - The tester walker then forgets the instance and walks it again on each rerun.
  - The driver's rows-walked route plans the same pass on every pass (from reading `gate_actions`, not run).
- **Fix:** when the pass label is on the PR but does not count, remove it first and then add it. Test it with a fake that records no event for a repeated add.
- **Scope, in:** the readers now see that label as held, which sends fr down this path.

<!-- fr:journal kind=finding scope=plan id=phase2-round-14 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-14 · finding [open] (reviewer: in scope) · fr tester gate walks a hand-swapped gate again and its nested fr gate pass then refuses (exit 2) for a run with no typed obligation, against the docs (phase 2)

Raised by ReviewerPhase2B as p2b-r4.

**p2b-r4 · P2 · `docs/tester-gate.md:22-26`, `packages/fr/src/fr/tester/gate.py:456-478`, decision `ooa2-walkers-walk-again`**
- **Problem:** the page says that on a hand-swapped label `fr tester gate` walks the steps again "and its pass writes the comment". The walker runs `fr gate pass`, which reads the raw labels. For a run with no typed obligation it takes the retry branch and refuses.
- **Case:** I ran that nested command for a `fr-goal@1` run with only `gate:tester-passed` on the PR. It exits 2 with "does not count … remove gate:tester-passed". So the operator walks every step and is refused at the end. A schema-2 run that still owes the gate does not take this branch.
- **Same path:** `fr ops gate` calls the same command at stage 7, and its stage 6 is documented to run it too.
- **Test gap:** the walker tests check only `labels()` and `tester_held`, never the pass.
- **Fix:** let `fr gate pass` treat an uncounted pass as held when a walker calls it, together with r3's remove-then-add. Otherwise have the walker refuse before the first step, and correct the page.
- **Scope, in:** the page text and the decision are from this change.

<!-- fr:journal kind=finding scope=plan id=phase2-round-15 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-15 · finding [open] (reviewer: in scope) · the release checker and fr disagree on comment association, a 404 login and event order, and the shared table has no such rows (phase 2)

Raised by ReviewerPhase2B as p2b-r5.

**p2b-r5 · P2 · `scripts/release_forge.py:317` (`_writes`) and `:553-566`, `tests/unit/gate_pass_table.py`**
- **Problem:** the checker and fr disagree on PRs the shared table does not hold. I ran both over the same data:

| Case | fr | Checker |
|---|---|---|
| A writer's comment whose association is `CONTRIBUTOR` (GitHub can show this for a concealed org member) | does not count | counts |
| A marker comment or label by a login the permission route answers 404 for | reads as no permission; a good comment beside it still counts | unknown, so the release is refused |
| Events not in time order | newest by `created_at` | last in the list |

- **Impact:** in the first row, fr holds a pass that the docs say counts ("a login with write access").
- **Fix:** ask only for write access in `_passed_instances`, or state the association rule in the docs and add it to the script. Read a 404 as no permission in `_writes`, and order events by `created_at`. Add the three rows to the table, which today hard-codes `MEMBER`.
- **Scope, in:** the spec asks for a test that holds both to the same answers.

<!-- fr:journal kind=finding scope=plan id=phase2-round-16 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-16 · finding [open] (reviewer: in scope) · the release checker reads each passed PR's comments twice (phase 2)

Raised by ReviewerPhase2B as p2b-r6.

**p2b-r6 · P3 · `scripts/release_forge.py:554` and `:751`**
- **Problem:** each PR with a pass label has its comments fetched twice, once in `gate_passes_vouched` and again in the obligations loop. My count for one PR was `issues/9/comments: 2`.
- **Impact:** both reads are paginated, inside a 10-minute job. The two answers can also differ if a comment lands between them.
- **Fix:** read the comments once per PR and pass them to both.
- **Scope, in:** the spec says the script "reads the comments it already fetches".

<!-- fr:journal kind=finding scope=plan id=phase2-round-17 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-17 · finding [open] (reviewer: in scope) · fr-writer-trust, ops, fr-devops-gate and fr-wave-driver still describe the old pass-label rule (phase 2)

Raised by ReviewerPhase2B as p2b-r7.

**p2b-r7 · P3 · docs that still describe the old rule**
- `docs/fr-writer-trust.md:88` calls a hand-added pass label an open risk to "keep visible on #2006", which this change closes for repos with comments on.
- `docs/ops.md:707` and `docs/explainers/fr-devops-gate.md:160` say an unrecorded `gate:ops-post-passed` label counts once the blockers are empty. It now also needs fr's comment. Both pages were stamped as unchanged.
- `docs/explainers/fr-wave-driver.md:348` and `:869` say only "who added a pass label" is read. The comment is read too.
- **Fix:** one sentence in each place, linking to "What a pass label needs".
- **Scope, in:** this change made them wrong.

<!-- fr:journal kind=finding scope=plan id=phase2-round-18 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-18 · finding [open] (reviewer: in scope) · A carried "does not count" survives forge.comments going off or access being granted, so the waiting list, close-out and after stay held and no pass clears them (phase 2)

Raised by ReviewerPhase2C as p2c-r1.

**p2c-r1 · P2 · a stored "does not count" outlives what caused it**
- **Where:** `packages/fr/src/fr/triage/collect.py:1348-1361` (`_count`). `_ledger_reads` at `:1414` reuses the same answer.
- **Problem:** the answer is carried while `updatedAt` and the labels are the same. Turning `forge.comments` off, or giving a login write access, changes neither.
- **Case (run):**

| What changed after the first collect | Carried | Live rule |
|---|---|---|
| `forge.comments: off` | `[]`, so `gate:tester` holds | passed |
| the login that added the label gets write access | `[]`, so it holds | passed |
| the passer loses write access | passed | does not count |

- **Impact:** in the first two rows the waiting list, close-out, `after` and the board stay held, while `fr release status` reads the gate as passed.
  - The remedy does not help. `fr gate pass` reads live, says "already passed" and leaves the PR unchanged, so the carried answer never moves.
  - If the rows are walked, the driver plans the pass again. I called its `_pass_gate` three times on such a PR, and each call reported `gate:tester -> gate:tester-passed` as progress. With comments off, nothing it writes changes the PR.
- **Fix:** carry an answer only when every pass label on the PR counts, and read the others again on each pass. They are few. Add a test that changes the setting and the permission with `updatedAt` fixed. The third row fails safe at release, which reads live; the docs should say that close-out and `after` keep a pass once counted.
- **Scope, in:** the carried answer is new in this range.

<!-- fr:journal kind=finding scope=plan id=phase2-round-19 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-19 · finding [open] (reviewer: in scope) · The landing order re-judges every past ops-post pass on each ask: 3 reads per PR, a departed passer's old passes hold later ops, and it refuses at 1000 (phase 2)

Raised by ReviewerPhase2C as p2c-r2.

**p2c-r2 · P2 · the landing order judges every past `ops-post` pass, each time it is asked**
- **Where:** `packages/fr/src/fr/ops/order.py:117-143`.
- **Problem:** it counts every earlier PR with an `ops-post` pass label. There is no window, no stored answer, and a new `TrustReader` for each PR. It counts PRs at environments that cannot order against this instance too.
- **Case (run), 60 earlier PRs passed at `@stage`:**
  - Asking for `ops-post@prod`, which none of them can hold, made 180 reads (60 events, 60 permission, 60 comments). Asking for `@stage` made another 180.
  - When the person who passed them later loses write access, all 60 hold every later `@stage` op, although fr passed them properly. A planless run has no `--before` to skip them (`ops/post_ready.py:145`).
  - One failed read on any old PR refuses the whole order.
  - At 1000 PRs with one pass label it always refuses. That limit used to cover only labels that still hold.
- **Today:** super-fr has 5 such PRs, so this grows with use.
- **Fix:** first drop the PRs whose instances `orders_against` says cannot hold this one. Share one `TrustReader`, and keep the counted answers for the run. List pass labels newest update first with a bound, instead of refusing at the limit. Decide and document what a departed passer means here.
- **Scope, in:** the order read no pass labels before the p2a-r3 fix.

<!-- fr:journal kind=finding scope=plan id=phase2-round-20 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-20 · finding [open] (reviewer: in scope) · A failed count inside pass_gate reaches the driver as a standing refusal: said once, failed_write unset, --once does not exit 1 (phase 2)

Raised by ReviewerPhase2C as p2c-r3.

**p2c-r3 · P3 · the driver swallows a failed count when it passes a gate**
- **Where:** `packages/fr/src/fr/verification/labels.py:540-543`, with `triage/wave_driver_execute.py:784-792`.
- **Problem:** `pass_gate` turns `OpsPreUnreadError` into `GateOrderRefused`. The driver treats that as a standing refusal, says it once and does not set `failed_write`.
- **Case (run), comments answer 502:** the first pass prints the reason and the next two print nothing. `failed_write` stays False, so `--once` does not exit 1 as it does for any other failed read there.
- **Fix:** let the unread error reach the driver as "retried later" with `failed_write` set. `fr gate pass` counts before it calls `pass_gate`, so it is not affected.
- **Scope, in:** this read inside `pass_gate` is new.

<!-- fr:journal kind=finding scope=plan id=phase2-round-21 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-21 · finding [open] (reviewer: in scope) · The board tells the operator to walk and pass a gate whose pass count was merely not read (phase 2)

Raised by ReviewerPhase2C as p2c-r4.

**p2c-r4 · P3 · the board says "held, pass it" for a gate whose count was not read**
- **Where:** `packages/fr/src/fr/triage/lanes.py:207-208`, `triage/model.py:1042-1055`.
- **Case (run):** a loose PR with `gate:tester-passed` and an unread count gives "merged, held by gate:tester (record its Test Plan steps…; or `fr gate pass --pr 12 …`)". The gate may be passed. After one bad spell of the forge, each such PR asks the operator for a walk nobody owes. Batch PRs already get the honest "could not be read" line.
- **Fix:** keep the card, but say that whether the pass counts was not read and that the next collect retries. Give no walk or pass command.
- **Scope, in:** the p2a-r4 fix added these cards.

<!-- fr:journal kind=finding scope=plan id=phase2-round-22 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-22 · finding [open] (reviewer: in scope) · ClientMergedPrs counts passes for every merged PR of a branch though only the acceptance fold reads the labels (phase 2)

Raised by ReviewerPhase2C as p2c-r5.

**p2c-r5 · P3 · every reader of merged PRs now pays for the count**
- **Where:** `packages/fr/src/fr/placement/merged.py:919-937`.
- **Problem:** `merged_prs` counts the passes of every merged PR of the branch, at three or more reads each. Only the acceptance fold uses the labels. The merge graph, plan dispatch, close-out, the in-flight check and the reshape check drop them. This is from reading the code.
- **Fix:** keep the raw labels on `MergedPr` and count them when the fold asks, for the one PR it picked.
- **Scope, in:** these reads are new.

<!-- fr:journal kind=finding scope=plan id=phase2-round-23 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-23 · finding [open] (reviewer: in scope) · No test pins the latest cut across several pass labels, nor the swap back to the hold when several typed runs owe the gate (phase 2)

Raised by ReviewerPhase2C as p2c-r6.

**p2c-r6 · P3 · two rules have no test**
- **Where:** `packages/fr/src/fr/triage/collect.py:1338`, `verification/labels.py:552`.
- **Cases (mutations on a copy in `/tmp`):**
  - Replacing `max(cuts)` with `min(cuts)` leaves all 171 collect and reader tests green. With two pass labels cut at different depths, `min` says the list reached the last final when one did not, so a swapped pass could go unseen.
  - Skipping the swap back to the hold when typed runs owe the gate leaves all 166 gate and lifecycle tests green. I ran the real code with two owners: after r1 the label is `gate:tester@prod`, and after r2 it is the pass. The code is right, but nothing pins it.
- **Fix:** add one test for each.
- **Scope, in:** both rules are from this range.

<!-- fr:journal kind=finding scope=plan id=phase2-round-24 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-24 · finding [open] (reviewer: in scope) · collect carries "does not count" while the PR is unchanged, so a pass that counts later (comments off, access granted, late events) stays held in the driver, and fr gate pass does not clear it (phase 2)

Raised by ReviewerPhase2D as p2d-r1.

**p2d-r1 · P2 · `packages/fr/src/fr/triage/collect.py:1351-1360` (`_count`), reused in `_ledger_reads` (~`:1414`)**
- **Problem:** collect also carries the answer "this pass does not count" for as long as the PR's `updatedAt` and labels stay the same. That answer can become wrong without the PR changing:
  - the operator sets `forge.comments: off`;
  - the login that added the label or wrote the comment gets write access;
  - the forge's event list lagged behind the label when collect first read it.
- **Case (run):** I called `_gated_prs` three times on one unchanged PR.
  - Pass 1: the rule said `[]`.
  - Passes 2 and 3: the rule said `["gate:tester-passed"]`, but collect kept `[]`, `gate_labels()` stayed `['gate:tester']`, and there was still only one read.
- **Impact (from reading the code):**
  - `fr release status` and the release checker see the gate as passed. The waiting list, the board and `after` still see it as held, and so does close-out through `_ledger_reads`.
  - `fr gate pass` does not clear it. It asks the live rule, prints "already passed" and leaves the PR's labels alone, so with no tracker to close, nothing changes on the PR.
  - `known_settled_labels` promises that a pass that did not count "is read again". The carried answer defeats that.
- **Why tests miss it:** the scenario's `comments: off` step asks only `fr release status`, never the driver.
- **Fix:** carry an answer only when every pass label on the PR counted, and read the others again on each full pass. Change the last sentence of "What a pass label needs" to match. Add a test where the rule's answer changes and `updatedAt` does not.
- **Scope, in:** the carried count is new in this range.

<!-- fr:journal kind=finding scope=plan id=phase2-round-25 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-25 · finding [open] (reviewer: in scope) · fr-exit-gates.md and ops.md still say a pass label is never removed, though pass_gate now removes an uncounted one; the ops.md paragraph is also garbled (phase 2)

Raised by ReviewerPhase2D as p2d-r2.

**p2d-r2 · P3 · `docs/explainers/fr-exit-gates.md:118-119`, `docs/ops.md:711-713`**
- **Problem:** both pages still say a pass label is never removed. The first says "nothing removes it", the second "fr never removes the label". `pass_gate` now removes a pass label that does not count, and the same exit-gates page says so at lines 226-227.
- **Also in `ops.md`:** the new sentence split the paragraph. "Stage 6 reads them itself. If one remains…" was about the blockers and now reads as if it were about labels.
- **Fix:** say that fr removes only a pass label that does not count, just before it passes the gate again. In `ops.md`, move the new sentences after the one about the blockers.
- **Scope, in:** this change made both sentences false.

<!-- fr:journal kind=finding scope=plan id=phase2-round-26 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-26 · finding [open] (reviewer: in scope) · fr-acceptance.md still says a hand-added passed label gets around the gated-row rule, and its stamp says the page holds (phase 2)

Raised by ReviewerPhase2D as p2d-r3.

**p2d-r3 · P3 · `docs/explainers/fr-acceptance.md:216`**
- **Problem:** the page says anyone who can push "can rewrite it, or add the passed label by hand" to get around the row rule. A label alone no longer does that, because `MergedPr.labels` now holds counted labels. Lines 186-187 also give the bare label as enough.
- **Stamp:** `.docs-reviews/feat-batch-only-operator-approves-2.yaml` says "what the page says of gated rows holds".
- **Fix:** say that the label needs fr's comment, link to "What a pass label needs", and drop the stamp line, since the page is then edited.
- **Scope, in:** this change made the sentence wrong and stamped the page as still true.

<!-- fr:journal kind=finding scope=plan id=phase2-round-27 created=2026-12-26T17:34:54+00:00 phase=2 state=open review_scope=in -->
### phase2-round-27 · finding [open] (reviewer: in scope) · fr-writer-trust.md dropped the open-risk note and neither it nor fr-exit-gates.md says a login with write access can also write the gate-pass comment by hand (phase 2)

Raised by ReviewerPhase2D as p2d-r4.

**p2d-r4 · P3 · `docs/fr-writer-trust.md:88-91`, `docs/explainers/fr-exit-gates.md:211-223`**
- **Problem:** the trust page dropped its open-risk note ("Keep this risk visible on #2006") and now says a hand-added label "passes nothing". Neither page says what remains possible. A session whose login has write access can write the `<!-- fr:gate-pass tester -->` comment by hand too, and then the pass counts.
- **Evidence:** the shared table's row "label and comment" is exactly this case, because the rule cannot tell who typed the comment. #2006 is still open.
- **Impact:** an operator would read this as protection against a session, but it only stops a careless one.
- **Fix:** add one sentence in both places: this stops a careless swap, not a login with write access that also writes the comment. Keep the pointer to #2006.
- **Scope, in:** this range removed the warning, and R11 asks the docs to say what this does not stop.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-26T17:34:54+00:00 phase=3 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · The landing order now needs `git fetch --tags origin`, so in an ops container without git credentials (an SSH origin) `fr ops apply --run` refuses every planless post-merge op, though the earlier passes count (phase 3)

ops_cmd.py's order_window, through ops/order.py and release_facts.final_since. When the fetch fails, use the final tags the clone already has: an older final only makes fr judge more passes. With no final tag either, refuse only when a pass-label list came back at its limit. Fixed in phase 3, so that its review reads the fix.

<!-- fr:journal kind=decision scope=plan id=p2-one-answer created=2026-12-26T17:34:54+00:00 phase=2 -->
### p2-one-answer · decision · Collect judges each listed pass label, and every reader of the facts asks that one answer (replaces ooa2-one-helper) (phase 2)

collect judges the pass labels of the listed merged PRs and of each merged batch PR, a closed-out one that another batch waits for included. It carries an answer only when every pass label on the PR counts and the PR is unchanged; the others are judged again on every full pass. An answer that was not read is unknown. The waiting list, the board, loose PRs, `after`, close-out and the driver read that answer.

<!-- fr:journal kind=decision scope=plan id=p2-uncounted-is-held created=2026-12-26T17:34:54+00:00 phase=2 -->
### p2-uncounted-is-held · decision · A pass that does not count is a held gate for the walkers and for `fr gate pass` (replaces ooa2-walkers-walk-again) (phase 2)

`pass_gate` first puts the hold back in place of the uncounted pass, hold added before the pass is removed, then comments and passes. A new label event then exists, and a failure at any write leaves the gate held until the last one.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-26T17:34:54+00:00 phase=2 -->
### review-p2 · review · Phase 2 review: 26 findings fixed over two rounds, one out of scope; the closing round raised one, fixed in phase 3 (phase 2)

The closing round read 77d783b957 and raised p2-r1, which phase 3 fixes so that its review reads the fix. Two earlier rounds of two reviewers each (ReviewerPhase2A to 2D) raised 27, journaled as phase2-round-1 to phase2-round-27: 26 in scope and fixed, one out of scope. On derio-net/super-fr's real merged PRs every pass fr made still counts, and the release checker and fr give the same answer.

<!-- fr:journal kind=finding scope=plan id=phase2-round-1-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-1 -->
### phase2-round-1-resolved · finding [fixed] · resolves phase2-round-1: The walkers walk an uncounted pass again, then `fr gate pass` refuses it (exit 2), against the docs and ooa2-walkers-walk-again (phase 2)

`fr gate pass` treats an uncounted pass as a held gate. Tests: test_a_hand_swapped_pass_is_a_held_gate_and_passes_so_that_it_counts, test_the_walker_passes_a_hand_swapped_tester_gate_so_that_it_counts.

<!-- fr:journal kind=finding scope=plan id=phase2-round-2-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-2 -->
### phase2-round-2-resolved · finding [fixed] · resolves phase2-round-2: `dependency_labels` reads a PR with unread labels as ungated though it is in passed_prs or its list was cut, so `after` is satisfied (phase 2)

`after` asks the listed count, and an unread count or a cut list is unknown. Test: test_an_after_on_a_pr_whose_labels_were_not_read_asks_the_listed_count.

<!-- fr:journal kind=finding scope=plan id=phase2-round-3-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-3 -->
### phase2-round-3-resolved · finding [fixed] · resolves phase2-round-3: `earlier_open` ignores an earlier PR whose ops-post hold was hand-swapped, so later post-merge ops run ahead of it (phase 2)

An earlier PR's ops-post pass is counted before it is ruled out. Test: test_the_landing_order_holds_an_earlier_pr_whose_ops_post_pass_does_not_count.

<!-- fr:journal kind=finding scope=plan id=phase2-round-4-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-4 -->
### phase2-round-4-resolved · finding [fixed] · resolves phase2-round-4: A loose or closed-out PR held by an uncounted pass gets no board or Kanban card and no driver pass (phase 2)

Loose and closed-out PRs get a card and a driver ledger. Test: test_a_loose_pr_held_by_an_uncounted_pass_gets_a_card_and_a_driver_ledger.

<!-- fr:journal kind=finding scope=plan id=phase2-round-5-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-5 -->
### phase2-round-5-resolved · finding [fixed] · resolves phase2-round-5: With no final release, every past pass costs about 5 forge reads per full pass, and at 200 PRs the waiting list is unread for good (phase 2)

collect judges each listed pass and carries the answer while it counts; with no final a cut list holds nothing back. Test: test_collect_counts_each_listed_pass_once_and_carries_it_while_the_pr_is_unchanged.

<!-- fr:journal kind=finding scope=plan id=phase2-round-6-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-6 -->
### phase2-round-6-resolved · finding [fixed] · resolves phase2-round-6: A pass over a label an untrusted login added re-adds it without a new event, so it never counts and the driver repeats it (phase 2)

`pass_gate` first puts the hold back, so a new label event exists. Tested with a fake that records no event for a label already on.

<!-- fr:journal kind=finding scope=plan id=phase2-round-7-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-7 -->
### phase2-round-7-resolved · finding [fixed] · resolves phase2-round-7: The acceptance refusal says the PR does not carry a pass label it has, and a failed count loses its reason (phase 2)

The message says the label is there but does not count, and an unread count carries its reason. Test in test_placement_merged.py.

<!-- fr:journal kind=finding scope=plan id=phase2-round-8-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-8 -->
### phase2-round-8-resolved · finding [fixed] · resolves phase2-round-8: `fr gate backfill` still trusts the raw pass label and reports a held gate as already passed (phase 2)

Backfill counts the pass in its plan and in apply. Test: test_the_backfill_plan_counts_a_pass_label_and_says_when_it_cannot.

<!-- fr:journal kind=finding scope=plan id=phase2-round-9-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-9 -->
### phase2-round-9-resolved · finding [fixed] · resolves phase2-round-9: A malformed pass label becomes a phantom hold on the release, while collect's waiting list does not find it (phase 2)

A malformed pass is dropped, as before. Test: the last row of test_an_uncounted_pass_becomes_its_hold_again.

<!-- fr:journal kind=finding scope=plan id=phase2-round-10-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=open resolves=phase2-round-10 out_of_scope=true -->
### phase2-round-10-resolved · finding [out-of-scope] · resolves phase2-round-10: GitLab and Gitea lack the label-event and PR-by-head reads, so a pass label cannot be counted there (phase 2)

True and older than this change: GitLab and Gitea offer no label events and no merged PRs by head, so no pass label is judged there. Nothing changes there today.

<!-- fr:journal kind=finding scope=plan id=phase2-round-11-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-11 -->
### phase2-round-11-resolved · finding [fixed] · resolves phase2-round-11: release.yml's check job has no PyYAML, so forge_comments_off crashes and nothing is tagged once a merged PR carries a pass label (phase 2)

The check step has PyYAML. Test: test_the_check_step_runs_with_what_the_checker_imports.

<!-- fr:journal kind=finding scope=plan id=phase2-round-12-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-12 -->
### phase2-round-12-resolved · finding [fixed] · resolves phase2-round-12: an uncounted pass at an environment with holds_final: false now holds the final, because release_status judges environments from the raw labels (phase 2)

release_status takes both answers from one counted list. Test: test_an_uncounted_pass_at_an_environment_that_holds_no_final_holds_only_the_close_out.

<!-- fr:journal kind=finding scope=plan id=phase2-round-13-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-13 -->
### phase2-round-13-resolved · finding [fixed] · resolves phase2-round-13: pass_gate re-adds a label that is already on, which makes no new event, so a pass first added by a login without write access never counts (phase 2)

Same fix as phase2-round-6.

<!-- fr:journal kind=finding scope=plan id=phase2-round-14-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-14 -->
### phase2-round-14-resolved · finding [fixed] · resolves phase2-round-14: fr tester gate walks a hand-swapped gate again and its nested fr gate pass then refuses (exit 2) for a run with no typed obligation, against the docs (phase 2)

Same fix as phase2-round-1.

<!-- fr:journal kind=finding scope=plan id=phase2-round-15-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-15 -->
### phase2-round-15-resolved · finding [fixed] · resolves phase2-round-15: the release checker and fr disagree on comment association, a 404 login and event order, and the shared table has no such rows (phase 2)

Write access alone decides, a login the forge does not know has none, and the newest event is by time, in both readers; three rows in the shared table.

<!-- fr:journal kind=finding scope=plan id=phase2-round-16-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-16 -->
### phase2-round-16-resolved · finding [fixed] · resolves phase2-round-16: the release checker reads each passed PR's comments twice (phase 2)

One comments read per PR. Test: test_the_checker_reads_the_comments_it_is_given_and_none_itself.

<!-- fr:journal kind=finding scope=plan id=phase2-round-17-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-17 -->
### phase2-round-17-resolved · finding [fixed] · resolves phase2-round-17: fr-writer-trust, ops, fr-devops-gate and fr-wave-driver still describe the old pass-label rule (phase 2)

The sentences are corrected in every page named, and in fr-exit-gates.md, tester-gate.md and gate-backfill.md.

<!-- fr:journal kind=finding scope=plan id=phase2-round-18-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-18 -->
### phase2-round-18-resolved · finding [fixed] · resolves phase2-round-18: A carried "does not count" survives forge.comments going off or access being granted, so the waiting list, close-out and after stay held and no pass clears them (phase 2)

An answer is carried only when every pass label counts (46030a0437). Test: in test_gate_pass_collect.py, the rule's answer changes while the PR does not.

<!-- fr:journal kind=finding scope=plan id=phase2-round-19-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-19 -->
### phase2-round-19-resolved · finding [fixed] · resolves phase2-round-19: The landing order re-judges every past ops-post pass on each ask: 3 reads per PR, a departed passer's old passes hold later ops, and it refuses at 1000 (phase 2)

The landing order drops PRs that cannot hold the instance, shares one reader and judges only passes no final proved. A test pins the reads.

<!-- fr:journal kind=finding scope=plan id=phase2-round-20-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-20 -->
### phase2-round-20-resolved · finding [fixed] · resolves phase2-round-20: A failed count inside pass_gate reaches the driver as a standing refusal: said once, failed_write unset, --once does not exit 1 (phase 2)

An unread count is retried later with failed_write set. Test in test_gate_cmd.py.

<!-- fr:journal kind=finding scope=plan id=phase2-round-21-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-21 -->
### phase2-round-21-resolved · finding [fixed] · resolves phase2-round-21: The board tells the operator to walk and pass a gate whose pass count was merely not read (phase 2)

The card says the count was not read and names no command.

<!-- fr:journal kind=finding scope=plan id=phase2-round-22-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-22 -->
### phase2-round-22-resolved · finding [fixed] · resolves phase2-round-22: ClientMergedPrs counts passes for every merged PR of a branch though only the acceptance fold reads the labels (phase 2)

MergedPr keeps the raw labels; the acceptance fold asks for the one PR it picked.

<!-- fr:journal kind=finding scope=plan id=phase2-round-23-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-23 -->
### phase2-round-23-resolved · finding [fixed] · resolves phase2-round-23: No test pins the latest cut across several pass labels, nor the swap back to the hold when several typed runs owe the gate (phase 2)

One test for two cut lists, one for two typed runs that share a swapped label.

<!-- fr:journal kind=finding scope=plan id=phase2-round-24-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-24 -->
### phase2-round-24-resolved · finding [fixed] · resolves phase2-round-24: collect carries "does not count" while the PR is unchanged, so a pass that counts later (comments off, access granted, late events) stays held in the driver, and fr gate pass does not clear it (phase 2)

Same fix as phase2-round-18.

<!-- fr:journal kind=finding scope=plan id=phase2-round-25-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-25 -->
### phase2-round-25-resolved · finding [fixed] · resolves phase2-round-25: fr-exit-gates.md and ops.md still say a pass label is never removed, though pass_gate now removes an uncounted one; the ops.md paragraph is also garbled (phase 2)

Both pages say that only a pass label that does not count is removed.

<!-- fr:journal kind=finding scope=plan id=phase2-round-26-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-26 -->
### phase2-round-26-resolved · finding [fixed] · resolves phase2-round-26: fr-acceptance.md still says a hand-added passed label gets around the gated-row rule, and its stamp says the page holds (phase 2)

fr-acceptance.md is edited and links to the rule.

<!-- fr:journal kind=finding scope=plan id=phase2-round-27-resolved created=2026-12-26T17:34:54+00:00 phase=2 state=fixed resolves=phase2-round-27 -->
### phase2-round-27-resolved · finding [fixed] · resolves phase2-round-27: fr-writer-trust.md dropped the open-risk note and neither it nor fr-exit-gates.md says a login with write access can also write the gate-pass comment by hand (phase 2)

Both pages say that this stops a careless swap, not a login with write access that also writes the comment.

<!-- fr:journal kind=decision scope=plan id=ooa3-matcher-is-a-lexer created=2026-12-26T18:28:13+00:00 phase=3 -->
### ooa3-matcher-is-a-lexer · decision · The matcher is a small shell lexer, POSIX awk on the bash side and TypeScript in the core, held equal by tests/fixtures/approval-commands.json (phase 3)

Words after quote removal, split into simple commands at separators, brackets, `$(` and
backticks; redirection targets dropped; a comment ends at its line. A heredoc's body is
judged only when a shell in its pipeline reads it (`bash <<EOF`, `cat <<EOF | sh`), so a body
written to a file passes. The command word is found past assignments, reserved words,
wrappers (env, command, xargs, sudo, timeout, nohup, ...) and `uv run`; `command -v` is a
lookup. `sh -c STR` and `fr isolation exec -- STR` are judged again on STR (depth 4), and a
`--` puts the next word at command position. A command that holds none of merge, ready,
label, enqueue, approved, passed or fr-queue costs no awk. The awk program runs on macOS's
awk under bash 3.2 and on gawk (tested here); mawk, CI's Linux awk, was not run locally.

<!-- fr:journal kind=decision scope=plan id=ooa3-who-is-on-a-run created=2026-12-26T18:28:13+00:00 phase=3 -->
### ooa3-who-is-on-a-run · decision · A session works on a run when it, or an ancestor (OpenCode, omp), is bound to a workspace that exists or holds a sentinel with a repo; unreadable state allows (phase 3)

The binding names the workspace; a sentinel names the first workspace it lists that exists,
else its repo. Claude Code's subagent carries its session's id. The Hermes guard refuses
inside a valid marker's workspace (after a leading cd too) and, like the other Hermes hooks,
refuses when the hook itself is broken (no library, no parser, a payload that is not JSON);
no git allows. omp's `user_bash` is never judged by it.

<!-- fr:journal kind=discovery scope=plan id=ooa3-shared-reads created=2026-12-26T18:28:13+00:00 phase=3 -->
### ooa3-shared-reads · discovery · fr_sentinel_of, fr_bound_worktree and fr_effective_dir moved into the decision library; the Hermes shell guard now resolves a relative leading cd against the payload's cwd and reads only the first line (phase 3)

The Claude isolation guard, the push guard and the idle guard read the sentinel and the
binding through the library now. hermes/fr-isolation-guard.sh used the hook process's own
directory for a relative `cd x && ...` and glued every line's `cd` target together; it now
does what the Claude guard does. fr_effective_dir uses sed's line address, not head: the
Hermes no-jq PATH test has no head.

<!-- fr:journal kind=decision scope=plan id=ooa3-text-check-scope created=2026-12-26T18:28:13+00:00 phase=3 -->
### ooa3-text-check-scope · decision · The text check also covers removing a gate's hold, skips one-token literals and bare command templates, and lists four operator board actions (phase 3)

R10 names merge, ready and adding the labels; the design's pass_spelling fix is about a hold
removed by hand, so removal is checked too. A literal that is one token (a route, a mutation
name) or starts with gh/glab/tea (hostclient's command tables, approval.ts's matched names)
tells nobody to run it. readiness.py's three next actions and views.py's need label are the
operator's board lanes; each is listed by exact text, and the test fails if one goes stale.
Messages reworded to name the operator: ops/gate.py (five), ci_request.py, labels.pass_spelling,
the --preapproved help, and fr-devops-gate's "you merge the PR by hand".

<!-- fr:journal kind=discovery scope=plan id=ooa3-omp-gate-timeout created=2026-12-26T18:28:13+00:00 phase=3 -->
### ooa3-omp-gate-timeout · discovery · fr-omp-extension's gate.test 'spaced, listed-looking and quoted names' timed out once at 5 s under the host's load and passes alone (phase 3)

Seen once in a full `bun test` of the extension while the host was loaded; rerun alone it
passed in 2 s. Unrelated to this phase's code.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-26T18:28:13+00:00 phase=3 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: The landing order now needs `git fetch --tags origin`, so in an ops container without git credentials (an SSH origin) `fr ops apply --run` refuses every planless post-merge op, though the earlier passes count (phase 3)

ops/order.py `order_window` reads `release_facts.final_since_held`: `final_since`, else, when
`git fetch --tags origin` fails, the last final tag the clone holds, with why the fetch
failed (`OrderWindow.unfetched`). `earlier_open` refuses only when there is no final at all
after a failed fetch and a pass-label list came back at `PASS_LIMIT` for an instance whose
environment holds a final. Tests in test_gate_pass_readers.py: an unreachable origin with no
tag and then a local v1.0.0 (and an rc) gives the local final's commit time; with no final
and no fetch a short list is judged, a cut one refuses naming the fetch error, and one at an
environment that holds no final is judged.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-26T18:28:13+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the lexer is one function per engine and the shared table holds them equal; the prefilter and the refusal text were factored while going green, so nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-26T18:28:13+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

the message fixes are one-sentence rewordings and the check's helpers (literal extraction, sentence split) are each used once; nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-12-26T18:28:13+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

the scenario reuses drive.ts for omp and adds one small OpenCode driver; the docs point to one section in merge-protection.md instead of repeating it; nothing was left to clean
