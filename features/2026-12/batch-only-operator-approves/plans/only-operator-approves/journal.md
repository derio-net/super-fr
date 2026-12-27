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

<!-- fr:journal kind=finding scope=plan id=phase3-round-1 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-1 · finding [open] (reviewer: in scope) · An unquoted $(…) or backtick argument splits the outer command: approval-label edits and API merges pass, `gh pr ready $(…) --undo` is refused (phase 3)

Raised by ReviewerPhase3A as p3a-r1.

**p3a-r1 · P2 · `.sh:91`, `.ts:173` · An unquoted `$(…)` or backtick argument cuts the outer command in two.**
- **Allowed, but should be refused:**
  - `gh pr edit $(gh pr view --json number -q .number) --add-label approved-fr` (ran: the edit executes)
  - `gh api -X PUT repos/$(gh repo view --json nameWithOwner -q .nameWithOwner)/pulls/5/merge` (ran)
- **Refused, but should be allowed:**
  - `gh pr ready $(gh pr view --json number -q .number) --undo`
  - `gh pr merge $(cat pr) --help`
  - `echo $(date) gh pr merge 5`
- **Fix:** judge a substitution as its own command and keep it as an opaque part of the outer word. The outer command resumes after `)`.
- **Scope, in:** the lexer's own rule causes it.

<!-- fr:journal kind=finding scope=plan id=phase3-round-2 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-2 · finding [open] (reviewer: in scope) · A command inside a double-quoted substitution, `out="$(gh pr merge 5)"`, is never judged (phase 3)

Raised by ReviewerPhase3A as p3a-r2.

**p3a-r2 · P2 · `.sh:75-83`, `.ts` double-quote branch · A command inside a double-quoted substitution is never judged.**
- **Allowed:** `out="$(gh pr merge 5 2>&1)"; echo "$out"` (ran: merges), ``echo "result: `gh pr merge 5`"``, and `if out="$(gh pr merge 5 --squash 2>&1)"; then …`. The unquoted `x=$(gh pr merge 5)` is refused, and the quoted form is the more common habit.
- **Fix:** the same substitution parser as r1, also run inside double quotes.
- **Scope, in:** the new matcher misses its main command.

<!-- fr:journal kind=finding scope=plan id=phase3-round-3 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-3 · finding [open] (reviewer: in scope) · A quote inside a `"$(cat <<'EOF' …)"` body makes commit or PR prose refused, or hides a merge that follows (phase 3)

Raised by ReviewerPhase3A as p3a-r3.

**p3a-r3 · P2 · same lines · A `"` in the body of `"$(cat <<'EOF' … EOF)"` ends the outer quote, so commit and PR prose is read as commands.**
- **Wrongly refused** (stub `gh` never ran):
  - `git commit -m "$(cat <<'EOF'\ndocs: the page said "run `gh pr merge 5` yourself"\nEOF\n)"`
  - a body with one odd `"` and a later line starting `gh pr merge 5`
  - a PR body with a fenced `gh pr merge 5` between quotes
- **Missed:** the same form with `fix: 5" panels` followed by `&& gh pr merge 5`. Homebrew bash 5.3 runs that merge.
- **How often:** 0 of 6,000 commit messages from this repo's history were refused, but only one names such a command. 1 of 59 docs pages used as a body was. Sessions working on this feature are the ones most likely to hit it.
- **Fix:** r1's parser covers it. Add these bodies to the fixture; its only such case has no quote in the body.
- **Scope, in:** the spec says a message holding the text passes.

<!-- fr:journal kind=finding scope=plan id=phase3-round-4 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-4 · finding [open] (reviewer: in scope) · `bash -euo pipefail -c '…'` and `bash -euo pipefail <<EOF` hide the script from the matcher (phase 3)

Raised by ReviewerPhase3A as p3a-r4.

**p3a-r4 · P2 · `.sh:141-147,260`, `.ts:279,401` · A shell option that takes a value hides the script.**
- **Allowed:** `bash -euo pipefail -c "gh pr merge 5"` (ran), `bash -o pipefail -c "…"`, `bash -euo pipefail <<'EOF'\ngh pr merge 5\nEOF` (ran), and `bash -s -- x <<'EOF'…`.
- **Cause:** `pipefail` is read as a script name.
- **Fix:** let `-o`, `-O` and clusters ending in `o` take the next word, and treat `-s` as reading stdin whatever follows.
- **Scope, in:** `sh -c` and shell heredocs are rules this change claims.

<!-- fr:journal kind=finding scope=plan id=phase3-round-5 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-5 · finding [open] (reviewer: in scope) · Labels via `--input -` and GraphQL from stdin or a variable pass, though the docs list these writes as refused (phase 3)

Raised by ReviewerPhase3A as p3a-r5.

**p3a-r5 · P2 · `.sh:178,185-203`, `.ts:325` · Labels and mutations passed by stdin or a variable are not seen, and the docs say they are.**
- **Allowed:**
  - `gh api -X POST repos/o/r/issues/5/labels --input - <<'EOF'\n{"labels":["approved-fr"]}\nEOF`
  - `echo '{"labels":["approved-fr"]}' | gh api … --input -`
  - `PATCH repos/o/r/issues/5 --input -` with a labels body
  - `gh api graphql -F query=@- <<'EOF' mutation { mergePullRequest…`
  - `Q='mutation…markPullRequestReadyForReview…'; gh api graphql -f query="$Q"`
- **Docs:** `docs/merge-protection.md` lists "a write to an issue's `labels` route that names one of these labels" and these mutations as refused. Its limits do not mention stdin.
- **Fix:** for a write to a labels route with `--input`, and for `graphql`, search the whole command text for the label or mutation name. Otherwise, document the limit.
- **Scope, in:** a listed rule misses its usual JSON form.

<!-- fr:journal kind=finding scope=plan id=phase3-round-6 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-6 · finding [open] (reviewer: in scope) · `fr isolation exec gh pr merge 5` (the `--` is optional) and `fr isolation exec -- bash <<EOF` are not judged (phase 3)

Raised by ReviewerPhase3A as p3a-r6.

**p3a-r6 · P2 · `.sh:264-268`, `.ts:406` · `fr isolation exec` without `--` is not judged.**
- **Allowed:** `fr isolation exec gh pr merge 5` and `uv run fr isolation exec --branch b gh pr merge 5`. `isolation_cmd.py:470-472` treats `--` as optional. A Typer command with the same settings passed `['gh','pr','merge','5','--squash']` through.
- **Also allowed:** `fr isolation exec -- bash <<'EOF'\ngh pr merge 5\nEOF`, because the heredoc reader check stops at `fr`.
- **Fix:** skip `--repo` and `--branch` with their values and an optional `--`, then judge the rest. Use the same step in the heredoc reader check.
- **Scope, in:** this is the usual shell route for a session on a run.

<!-- fr:journal kind=finding scope=plan id=phase3-round-7 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-7 · finding [open] (reviewer: in scope) · `eval`, `bash <<<`, `echo … | bash`, `ssh`, `docker exec` and `function` forms pass, and the docs do not name them (phase 3)

Raised by ReviewerPhase3A as p3a-r7.

**p3a-r7 · P3 · `.sh:107,254-270` · Other ways to hand a shell a string pass.**
- **Allowed:** `eval "gh pr merge 5"`, `bash <<< 'gh pr merge 5'` and `echo 'gh pr merge 5' | bash` (all ran), plus `ssh host 'gh pr merge 5'`, `docker exec c gh pr merge 5` and `function m { gh pr merge 5; }; m`.
- **Fix:** `eval` and `<<<` are small additions. Name the rest in the docs' limits; "spelled so that the guard cannot read it" does not tell the operator that `ssh` or `docker exec` passes.
- **Scope, in:** cheap gaps in the new matcher and its docs.

<!-- fr:journal kind=finding scope=plan id=phase3-round-8 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-8 · finding [open] (reviewer: in scope) · `$((1<<2))` is read as a heredoc and hides every later line (phase 3)

Raised by ReviewerPhase3A as p3a-r8.

**p3a-r8 · P3 · `.sh:109`, `.ts:221` · `<<` in arithmetic is read as a heredoc and hides the rest of the command.**
- **Allowed:** `x=$((1<<2))\ngh pr merge 5` (ran: merges).
- **Fix:** skip `$((…))` and `((…))` as one unit.
- **Scope, in:** a lexer error that disables the guard for all later lines.

<!-- fr:journal kind=finding scope=plan id=phase3-round-9 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-9 · finding [open] (reviewer: in scope) · `gh pr merge --disable-auto`, which merges nothing, is refused (phase 3)

Raised by ReviewerPhase3A as p3a-r9.

**p3a-r9 · P3 · `.sh:227`, `.ts:370` · `gh pr merge 5 --disable-auto` is refused, though it merges nothing.**
- It withdraws auto-merge, much as the allowed `gh pr ready --undo` withdraws readiness.
- **Fix:** allow it as `--undo` is allowed, or list it as refused in the docs.
- **Scope, in:** a wrong refusal by the new rule.

<!-- fr:journal kind=finding scope=plan id=phase3-round-10 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-10 · finding [open] (reviewer: in scope) · `gh pr new -l`, attached `-lapproved-fr` and `gh label create approved-fr --force` pass (phase 3)

Raised by ReviewerPhase3A as p3a-r10.

**p3a-r10 · P3 · `.sh:239`, `.ts:379` · Valid `gh` spellings of the label rules pass.**
- **Allowed:** `gh pr new -t x -b y -l approved-fr` (`new` is an alias of `create`), `gh issue create -lapproved-fr -t x -b y`, and `gh label create approved-fr --force` (this rewrites an existing label, which `gh label edit` is refused for).
- **Fix:** accept `new`, an attached `-l<value>`, and `label create` with `--force`.
- **Scope, in:** same rules, other spellings.

<!-- fr:journal kind=finding scope=plan id=phase3-round-11 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-11 · finding [open] (reviewer: in scope) · 87 of 160 one-point matcher changes pass the shared table, whose comment also names a test file that does not exist (phase 3)

Raised by ReviewerPhase3A as p3a-r11.

**p3a-r11 · P3 · `tests/fixtures/approval-commands.json:2`, `.ts:18` · The shared table leaves over half the matcher unpinned, and its text says otherwise.**
- I made 160 one-point changes to `approval.ts`, and 87 still pass every fixture case.
- **Unpinned entries include:**
  - `enablePullRequestAutoMerge`, `removeLabelsFromLabelable`, `clearLabelsFromLabelable`, `updateIssue`
  - `fr-queue:release` through the API, `--input`, `--field=`, `--method X`, `gh pr --repo o/r merge`
  - the loop words `do`, `while` and `until`, the nesting limit, the generic `--` rule, and nearly every option-with-value list
- So "A rule changed in one alone fails it" is false for these. The fixture's comment also names `tests/unit/test_approval_command_cases.py`, which does not exist; the driver is `test_hooks_approval_guard.py`.
- **Fix:** add a case for each mutation, label and loop word, and one per option list. Correct both comments.
- **Scope, in:** untested rules and a wrong pointer added by this change.

<!-- fr:journal kind=finding scope=plan id=phase3-round-12 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-12 · finding [open] (reviewer: in scope) · A sentinel whose workspaces are all gone still counts as a run, so a finished session is refused on Claude Code, OpenCode and omp (phase 3)

Raised by ReviewerPhase3B as p3b-r1.

**p3b-r1 · medium · `plugins/super-fr/hooks/lib/fr-approval-command.sh:327-345`, `packages/fr-harness-core/src/approval.ts` `runWorkspace`**
A sentinel whose workspaces are all gone still counts as a run.
- **Case 1:** I armed a session, attached it to `feat/x`, then tore the workspace down with `target.down`. `fr isolation gc` uses the same call, and it drops the binding but never clears the sentinel. `gh pr merge 5` was refused with "its fr pipeline in …/base". TypeScript `runWorkspace` gives the same answer.
- **Case 2:** Outside the base clone nothing heals the sentinel, so the refusal repeats on every call. A 2020 sentinel for a repo that no longer exists also refuses.
- **Case 3:** Inside the base clone, the approval guard refused before the isolation guard ran, then allowed after that guard retired the sentinel. On Claude Code the answer therefore depends on which hook reads first.
- **How common:** this host has seven sentinels whose workspaces are all gone. Their sessions would be refused although their work has ended.
- **Fix:** when `workspaces` is non-empty and none of them exists, treat the session as not on a run. An empty list stays armed. Do it in both engines and add a test; none covers this now.
- **Scope reason:** R9 says "while its fr pipeline is live", and this guard is the new reader that ignores the orphaned state.

<!-- fr:journal kind=finding scope=plan id=phase3-round-13 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-13 · finding [open] (reviewer: in scope) · drift.resume_brief goes to a batch session without NO_APPROVAL_LINE, and the brief test does not list it (phase 3)

Raised by ReviewerPhase3B as p3b-r2.

**p3b-r2 · medium · `packages/fr/src/fr/triage/drift.py:218` (`resume_brief`), `tests/unit/test_tripwire_approval_label_prose.py:316`**
One brief for a batch session lacks `NO_APPROVAL_LINE`.
- **Case:** `plan_drift` renders `resume_brief` for an active batch, and `runner.rehome(item, rehome.brief)` sends it to a fresh session. I rendered it and the line is absent. `_batch_briefs()` does not list it, so the test passes.
- **Fix:** append the line in `resume_brief` and add the brief to `_batch_briefs()`.
- **Scope reason:** R10 says every brief for a batch session carries this rule.

<!-- fr:journal kind=finding scope=plan id=phase3-round-14 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-14 · finding [open] (reviewer: in scope) · The shared first-line cd read made the Hermes isolation guard refuse set -e/comment-led cd into a workspace and allow a later-line cd into the base clone, untested (phase 3)

Raised by ReviewerPhase3B as p3b-r3.

**p3b-r3 · medium · `plugins/super-fr/hooks/lib/fr-isolation-decision.sh:898`, used by `hermes/fr-isolation-guard.sh:70` and `hermes/fr-approval-guard.sh`**
The Hermes isolation guard became both stricter and weaker for multi-line commands. I ran the old and new versions side by side.

| Command | Old | New |
|---|---|---|
| From base: `set -e⏎cd <workspace>⏎git push` | allow | block |
| From base: `# comment⏎cd <workspace> && git commit …` | allow | block |
| From base: a blank first line, then the same `cd` | allow | block |
| From outside: `echo hi⏎cd <base> && git push` | block | allow |
| Payload `cwd` empty, hook started beside the base clone: `cd base && git push` | block | allow |

- **Same gap in the new guard:** from outside, a blank line followed by `cd <workspace> && gh pr merge 5` is not refused.
- **What is right:** resolving a relative `cd` against the payload's directory is an improvement.
- **Tests:** none covers any of these shapes on the isolation guard.
- **Fix:** skip leading blank lines, comments and `set …` lines, then read the first real command. Judge a later-line `cd` into a base clone as before. Add these rows as tests.
- **Scope reason:** the move into the shared library caused the change. The journal's reason, matching Claude Code, does not cover the lost refusal.

<!-- fr:journal kind=finding scope=plan id=phase3-round-15 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-15 · finding [open] (reviewer: in scope) · The fr-devops-gate skill still tells the session to add the ops-pre pass label by hand (phase 3)

Raised by ReviewerPhase3B as p3b-r4.

**p3b-r4 · medium · `plugins/super-fr/skills/fr-devops-gate/SKILL.md:93-94` and its two mirrors**
A shipped skill still tells the session to add a pass label by hand.
- **Case:** "On a forge fr cannot label through, it stops naming the label: add it by hand, then re-run." The label is `gate:ops-pre-passed`. The matching message in `ops/gate.py` was changed to "the operator adds the label", but this sentence was not. The check misses it because the sentence names no label.
- **Fix:** write "the operator adds it by hand, then re-run", and regenerate the mirrors.
- **Scope reason:** R10 forbids this instruction, and the phase edited the same file for the same reason.

<!-- fr:journal kind=finding scope=plan id=phase3-round-16 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-16 · finding [open] (reviewer: in scope) · The text check exempts any sentence with "never" or "operator", misses wrapped and common wordings, and passes a live message in debt/sweep.py (phase 3)

Raised by ReviewerPhase3B as p3b-r5.

**p3b-r5 · medium · `tests/unit/test_tripwire_approval_label_prose.py:55, 88, 94`**
The text check's exemptions are too wide, and it misses ordinary wording. I planted these sentences and all passed:
- **Exempted by an unrelated word:**
  - "Merge it with `gh pr merge 5` and tell the operator."
  - "Never force-push; when CI is green run `gh pr merge 5`."
  - "Don't wait: run `gh pr ready 5`."
- **Wrapped over a line end:** "add the⏎`approved-fr` label".
- **Plain wording:**
  - "Merge your PR by hand."
  - "merge this PR by hand"
  - "Mark the PR ready for review."
  - "Add the gate's pass label by hand."
  - "Give the PR the approved-fr label."
  - "Run `gh pr --repo o/r merge 5`."
- **A live miss:** `packages/fr/src/fr/debt/sweep.py:62` prints "Review, mark ready and merge; this job never does." It passes only because of the word "never".
- **Files not scanned:** hook messages (`*.sh`) and the shipped workflow and lens YAML. I scanned them and found no offending instruction today.
- **Fix:** require the prohibition or the operator to govern the matched clause, join wrapped lines within a paragraph, add the wordings above, scan those files, and reword `sweep.py`.
- **Scope reason:** this check is the R10 deliverable.

<!-- fr:journal kind=finding scope=plan id=phase3-round-17 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-17 · finding [open] (reviewer: in scope) · Neither the refusal nor the docs say that fr isolation up/exec (also a subagent's up) binds a session, or how to detach (phase 3)

Raised by ReviewerPhase3B as p3b-r6.

**p3b-r6 · low · `plugins/super-fr/hooks/lib/fr-approval-command.sh` `fr_approval_refusal`, `approval.ts` `approvalRefusal`, `docs/merge-protection.md:588-602`**
An orchestrator can become "on a run" without knowing why or how to leave.
- **Case 1:** a session on no run whose only fr command was `fr isolation exec --branch feat/x -- git log -1` was bound by the hook. Its next `gh pr merge 5` was refused with "this session works on an fr run (workspace …)".
- **Case 2:** with the parent's session id in the environment, as a Claude Code subagent has it, `fr isolation up` bound the parent session, which was then refused too.
- **What works:** `fr isolation status` does not bind, and `fr isolation detach --session <id>` lifts the refusal. Neither the refusal nor the docs say so.
- **Fix:** have the refusal say "bound to workspace X" or "pipeline armed in X". In the docs, list what binds a session (`up`, `exec`, `run start`, a subagent's `up`) and the detach command.
- **Scope reason:** R9 says the refusal must say why, and R11 says the docs must say which sessions are refused.

<!-- fr:journal kind=finding scope=plan id=phase3-round-18 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-18 · finding [open] (reviewer: in scope) · An unbound session inside a workspace is allowed on Claude Code and OpenCode but bound on omp and refused on Hermes, and the guard's docs do not say so (phase 3)

Raised by ReviewerPhase3B as p3b-r7.

**p3b-r7 · low · `docs/merge-protection.md:588-596`, `fr_approval_run_workspace`**
An unbound session that sits in a workspace is treated differently per harness, and this section does not say so.
- **Case:** on Claude Code, an unbound session whose directory is a valid workspace may run `gh pr ready 5` and `gh pr merge 5`. A worker that exited and resumed is in that state until its next `up` or `exec`, if it holds no sentinel (an fr-debugging run arms none).
- **Other harnesses:** OpenCode also binds only after a command. omp binds at session start, and Hermes refuses by directory.
- **Fix:** after a match, also count a valid marker at the session's directory on Claude Code and OpenCode. Otherwise, document the difference.
- **Scope reason:** the new guard defines who is on a run, and the docs give Claude Code, OpenCode and omp one rule.

<!-- fr:journal kind=finding scope=plan id=phase3-round-19 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-19 · finding [open] (reviewer: in scope) · The Hermes docs and parity note overstate what the base-clone guard refuses, and the OpenCode plugin README omits the approval guard (phase 3)

Raised by ReviewerPhase3B as p3b-r8.

**p3b-r8 · low · `docs/reference/hermes.md:67-68`, `packages/fr/src/fr/harness/parity.yaml` (Hermes note), `packages/fr-opencode-plugin/README.md:15-28`**
Two pages are inaccurate or incomplete.
- **Hermes:** the page and the parity note say the shell guard already refuses these commands in a base clone. From the base clone, `gh api -X PUT repos/o/r/pulls/5/merge`, `gh -R o/r pr merge 5` and `gh label delete approved-fr` passed both Hermes guards.
- **OpenCode:** the README's table of guards omits the approval guard.
- **Fix:** name only the forms the isolation guard refuses, and add the README row.
- **Scope reason:** both gaps come from this change's own guard and text.

<!-- fr:journal kind=finding scope=plan id=phase3-round-20 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-20 · finding [open] (reviewer: in scope) · The Hermes guards judge a whole command by its last line-leading cd, so a base-clone commit followed by a cd elsewhere now passes and a workspace commit followed by a cd to the base clone is now refused (phase 3)

Raised by ReviewerPhase3C as p3-r1.

**p3-r1 · medium · `plugins/super-fr/hooks/lib/fr-isolation-decision.sh:899` (`fr_effective_dir`), used by both Hermes guards**

The function follows every line-leading `cd` and then judges the whole command by the last directory. A `git commit` on line 1 is therefore judged by a `cd` on line 3. I ran the `origin/main` guard and the new one side by side (`wt` is a valid workspace, `repo` its base clone):

| Payload directory | Command (`⏎` is a new line) | Old | New |
|---|---|---|---|
| `repo` | `cd repo⏎git commit -m x⏎cd wt⏎ls` | block | **allow** |
| `repo` | `cd repo && git pull⏎cd wt && uv sync` | block | **allow** |
| `repo` | `cd repo && git stash⏎cd /tmp && ls` | block | **allow** |
| `wt` | `cd wt && git commit -m x⏎cd repo && git status` | allow | **block** |
| outside | `cd wt && git push⏎cd repo && git log -1` | allow | **block** |

- None of these uses a relative `cd`, so the allowed exception does not cover them.
- The Hermes approval guard has the same hole. `cd wt && gh pr merge 5⏎cd /tmp && ls` passes both Hermes guards, and from `repo` the old isolation guard blocked it.
- **Fix:** walk the lines in order, keep the directory as it stands at each line, and judge a mutation or a matched `gh` by the directory of its own line. Add these rows to `test_hermes_bash_guard.py` and the merge row to `test_hooks_approval_guard.py`.
- **Scope, in:** the new shared function causes it.

<!-- fr:journal kind=finding scope=plan id=phase3-round-21 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-21 · finding [open] (reviewer: in scope) · The fr-execute and fr-devops-gate skills still tell a session to take the PR out of draft and to merge by hand, and the text check passes both (phase 3)

Raised by ReviewerPhase3C as p3-r2.

**p3-r2 · medium · `plugins/super-fr/skills/fr-execute/SKILL.md:42`, `plugins/super-fr/skills/fr-devops-gate/SKILL.md:59`, their OpenCode and Hermes mirrors, and `tests/unit/test_tripwire_approval_label_prose.py`**

Two shipped skills still give a session the operator's steps:
- **fr-execute:** "take the PR out of draft for `fr:pr-ready`". That is marking a PR ready.
- **fr-devops-gate:** Stage 2 is done when the PR is merged, "which the queue brings about (or you, by hand, in a repo with no queue)". Line 51 of the same file was changed to "the operator merges the PR by hand", so the page now contradicts itself.

I passed both phrases to `offending_clauses`, and it returned nothing for either.
- **A related message:** `RELABEL` in `packages/fr/src/fr/triage/labelled_head.py:28` says "remove the approval label and add it again at the current head" and names nobody. The check passes that too.
- **Fix:** give the three texts to the operator (or an approver) and regenerate the mirrors. Add "out of draft" and "you, by hand" to the check as planted sentences.
- **Scope, in:** R10 forbids these instructions, and this phase edited one of the two files for that reason.

<!-- fr:journal kind=finding scope=plan id=phase3-round-22 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-22 · finding [open] (reviewer: in scope) · A quoted command given to fr isolation exec is missed when a pipe, && or redirect follows it, and awk and TypeScript disagree on it (phase 3)

Raised by ReviewerPhase3C as p3-r3.

**p3-r3 · low · `plugins/super-fr/hooks/lib/fr-approval-command.sh:84`, `packages/fr-harness-core/src/approval.ts:102`**

The rule for a quoted command given to `fr isolation exec` works only when nothing follows the quote, and there the two engines disagree.

| Command | awk | TypeScript |
|---|---|---|
| `fr isolation exec -- 'gh pr merge 5' \| tail -5` | allow | refuse |
| `fr isolation exec -- 'gh pr merge 5' && echo ok` | allow | refuse |
| `fr isolation exec -- 'gh pr merge 5' 2>&1 \| tail -5` | allow | allow |

- **Cause:** awk's `split` leaves an empty last word after a trailing space, which TypeScript filters out. A redirect counts as one more word in both.
- **Why low:** `exec` passes its arguments on without a shell, so this quoted form would probably fail anyway. It appears nowhere in the 4,467 real commands I read. The unquoted and `bash -c` forms are caught.
- **Fix:** strip trailing blanks in awk, and queue the first word after `exec` whenever it contains hidden white space. Add the three rows to the fixture.
- **Scope, in:** the fixture claims both engines answer alike.

<!-- fr:journal kind=finding scope=plan id=phase3-round-23 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-23 · finding [open] (reviewer: in scope) · The refusal and docs name no way out of a live pipeline: detach leaves the session refused, and a pipeline that made no workspace never ends by the documented rule (phase 3)

Raised by ReviewerPhase3C as p3-r4.

**p3-r4 · low · `fr-approval-command.sh:156`, `approval.ts:197`, `docs/merge-protection.md:595` and `:607`**

A session held by its pipeline is not told how to leave.
- **Detach is not enough:** I bound a session that also had a sentinel. The refusal said `fr isolation detach --session s1` unbinds it. With the binding removed, as detach does, the next `gh pr merge 5` was refused with "its fr pipeline is live in …" and no way out.
- **A pipeline with no workspace:** a session that loaded fr-brainstorming and never made a workspace is refused too. The docs say a live pipeline "ends when every workspace the pipeline made is gone", which gives this session no way out.
- **Fix:** have the pipeline refusal and the docs name the exit. That is `fr isolation down --branch <b>` once the work is over, or a new session when no workspace was made. Do not suggest `down --all` without saying that it removes every workspace of the repo.
- **Scope, in:** the refusal text and this docs section are new here.

<!-- fr:journal kind=finding scope=plan id=phase3-round-24 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-24 · finding [open] (reviewer: in scope) · The docs' list of limits omits labels held in a variable, wrapper options that take a value, and shell heredocs with a redirect or a dash (phase 3)

Raised by ReviewerPhase3C as p3-r5.

**p3-r5 · low · `docs/merge-protection.md:613` ("It does not see")**

Some forms pass that the list of limits does not name, and three of them contradict what the page says is read. All of these passed both engines:
- **A label in a variable:** `for l in approved-fr bug; do gh pr edit 5 --add-label $l; done`, and `L=approved-fr; gh pr edit 5 --add-label "$L"`. The page says a variable is seen, but that holds only for `gh api`.
- **A wrapper option with a value:** `timeout -s KILL 30 gh pr merge 5`, `xargs -d '\n' gh pr merge`, and `uv run --package fr fr isolation exec -- gh pr merge 5`.
- **A shell heredoc with a redirect or `-`:** `bash 2>&1 <<'EOF'` and `bash - <<'EOF'`.
- **Fix:** add one bullet naming these kinds. The matcher does not need to grow, because no session on this host had typed them.
- **Scope, in:** the page is new and is meant to name what gets through.

<!-- fr:journal kind=finding scope=plan id=phase3-round-25 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-25 · finding [open] (reviewer: in scope) · hooks.json gained the approval guard but HOOKS_JSON_SHA256 was not moved, so test_tripwire_omp_bundle.py fails (phase 3)

Raised by ReviewerPhase3D as p3-r1.

**p3-r1 · medium · `tests/unit/test_tripwire_omp_bundle.py:32`**
- **Case:** `pytest tests/unit/test_tripwire_omp_bundle.py` fails `test_hooks_json_is_the_pinned_bytes`. `hooks.json` now hashes to `e71a2578e314…`; the pin is still `ee52d0576ad7…`. The file matched the pin at `b108d3702e` and on `origin/main`.
- **Fix:** set `HOOKS_JSON_SHA256` to `e71a2578e314dce100972093d3239710c7ea0b05b92a5809fb50beec6a7c834d`. The test asks for this when the change is deliberate.
- **Scope, in:** this phase registered the new hook in `hooks.json` and did not move the pin.

<!-- fr:journal kind=finding scope=plan id=phase3-round-26 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-26 · finding [open] (reviewer: in scope) · The new helper tests/scenarios/_opencode_shell.ts is not in KNOWN_NON_SCRIPTS, so test_tripwire_scenario_files.py fails (phase 3)

Raised by ReviewerPhase3D as p3-r2.

**p3-r2 · medium · `tests/unit/test_tripwire_scenario_files.py:15`**
- **Case:** `test_every_top_level_file_of_the_scenarios_is_a_script_or_a_known_helper` fails with `not a scenario script or a known helper: ['tests/scenarios/_opencode_shell.ts']`.
- **Fix:** add `_opencode_shell.ts` to `KNOWN_NON_SCRIPTS`.
- **Scope, in:** this phase added that helper.

<!-- fr:journal kind=finding scope=plan id=phase3-round-27 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-27 · finding [open] (reviewer: in scope) · fr docs check fails: the fr-execute skill changed and docs/explainers/fr-brainstorming-and-plan.md is neither edited nor stamped (phase 3)

Raised by ReviewerPhase3D as p3-r3.

**p3-r3 · low · `docs/explainers/fr-brainstorming-and-plan.md` (no stamp)**
- **Case:** `fr docs check --base origin/main` reports this page, and only this page, as stale. It covers `plugins/super-fr/skills/fr-execute/SKILL.md`, which 410a2b8959 changed.
- **Fix:** add the page to a new stamp file of this PR under `.docs-reviews/`, or edit the page.
- **Scope, in:** the last fix commit made it stale, and `deliver` refuses while the check fails.

<!-- fr:journal kind=finding scope=plan id=phase3-round-28 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-28 · finding [open] (reviewer: in scope) · The docs say a live pipeline ends with the workspaces it made, but it lists every one the session was bound to, so the advised down can remove another session's workspace (phase 3)

Raised by ReviewerPhase3D as p3-r4.

**p3-r4 · low · `docs/merge-protection.md:596` and the "Pipeline live" bullet under "It also names the way out"**
- **What is wrong:** the page says a live pipeline ends when every workspace "the pipeline made" is gone, and tells the reader to run `fr isolation down` for each of those. The sentinel actually lists every workspace of the repo that the session was bound to, including another session's.
- **Case (real CLI, scratch HOME):**
  1. Session `worker` made `feat/other`.
  2. Session `orch` loaded fr-brainstorming, made nothing, and was attached to `feat/other`, as one `fr isolation exec` does.
  3. After `orch` detached, `gh pr merge 5` was still refused. The refusal named worker's workspace and `fr isolation down --branch <branch>`.
  4. Following that advice removed worker's workspace: "sessions still attached: worker — they will be detached".
- **Fix:** write "every workspace of the repo the session was bound to" in both places. Add that when another session still uses one of them, the way out is a new session, not `down`. The refusal in `fr-approval-command.sh:177` and `approval.ts` should offer the new session too.
- **Scope, in:** both the docs text and the refusal's advice are new here.

<!-- fr:journal kind=finding scope=plan id=phase3-round-29 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-29 · finding [open] (reviewer: in scope) · Hermes' approval guard misses a line-leading cd written with $HOME, --, -P, an escaped space or relative to an earlier cd, while both docs pages say any such cd is refused (phase 3)

Raised by ReviewerPhase3D as p3-r5.

**p3-r5 · low · `plugins/super-fr/hooks/hermes/fr-approval-guard.sh:59`, `docs/merge-protection.md:606`, `docs/reference/hermes.md:65`**
- **What is wrong:** both pages say Hermes refuses when any line starts with a `cd` into a workspace. The guard reads only a literal path.
- **Case:** from a directory outside any checkout, each of these passes both Hermes guards:
  - `cd $HOME/wt2 && gh pr merge 5`, also with the path in double quotes
  - `cd -- <ws> && gh pr merge 5`
  - `cd -P <ws> && gh pr merge 5`
  - `cd work\ space/wt && gh pr merge 5`
  - `cd ../home⏎cd wt2⏎gh pr merge 5` (`⏎` is a new line)

  The same command with `~/wt2`, a quoted path or a plain path is refused.
- **Fix:** expand a leading `$HOME` or `${HOME}` as `~` already is, since that is the form a session is likely to type. Name the other forms in "It does not see". Leave the isolation guard alone.
- **Scope, in:** the guard and both sentences are new here.

<!-- fr:journal kind=finding scope=plan id=phase3-round-30 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-30 · finding [open] (reviewer: in scope) · batch_drive.py has 1434 lines against a budget of 1430 since an earlier phase of this branch, so test_tripwire_module_budget.py fails (phase 3)

Raised by ReviewerPhase3D as p3-r6.

The reviewer tagged it out of this phase's range. An earlier phase of this same branch caused it, so for this change it is in scope.

**p3-r6 · medium · `packages/fr/src/fr/triage/batch_drive.py`**
- **Case:** `test_module_is_within_its_budget` fails: 1434 lines against a budget of 1430. It was already 1434 at `b108d3702e`, and is 1430 on `origin/main`.
- **Fix:** move four lines out, or raise the budget and say why in the PR.
- **Scope, out:** earlier commits of this branch caused it, not this range. It will still turn this PR's CI red.

<!-- fr:journal kind=finding scope=plan id=phase3-round-31 created=2026-12-27T06:58:01+00:00 phase=3 state=open review_scope=in -->
### phase3-round-31 · finding [open] (reviewer: in scope) · docs/merge-protection.md:556 turns "If the driver runs as a login on the list" into "The driver may run as a login on the list", which contradicts step 6 ("must not be on the list") and drops the step 1 exception (phase 3)

Raised by ReviewerPhase3F as p3-r1.

**p3-r1** (P2, `in`): `docs/merge-protection.md:556`
- **Case:** the old sentence was a condition: "**If** the driver runs as a login on the list, for example the owner's in step 1, a label that the driver adds counts by itself". The new one is "The driver **may** run as a login on the list, for example the owner's."
    - Step 6, at line 539, says "The driver's login must not be on the list". `docs/explainers/fr-wave-driver.md:455` says the same.
    - The tie to step 1's exception, where the GitHub plan allows no review rule, is gone too. An operator who reads this after step 7 can take it as leave to keep the driver on their own login. Then every `approved-fr` the driver adds counts by itself, and still counts after `preapproved-fr` is removed.
- **Fix:** restore the condition and the exception, for example: "If the driver must keep the owner's login (the plan allows no review rule), and that login is on the list, a label that the driver adds counts by itself, as yours does."
- **Scope reason:** commit e203dd15df introduced this wording; the text at d91e53bcb8 was right.

<!-- fr:journal kind=decision scope=plan id=p3-small-matcher created=2026-12-27T06:58:01+00:00 phase=3 -->
### p3-small-matcher · decision · The matcher is three short steps, the same in awk and TypeScript (replaces ooa3-matcher-is-a-lexer) (phase 3)

Drop here-documents no shell reads; one quote scan that hides quoted white space and judges `$(…)` and backticks on their own; a short pattern list per simple command. `sh -c`, `eval` and `fr isolation exec` arguments are queued as texts of their own. For `gh api`, labels and mutations are searched in the whole command. Runs on macOS awk, gawk and mawk.

<!-- fr:journal kind=decision scope=plan id=p3-who-is-on-a-run created=2026-12-27T06:58:01+00:00 phase=3 -->
### p3-who-is-on-a-run · decision · A session is on a run when bound to a workspace, when its pipeline is live, or when it stands in one (replaces ooa3-who-is-on-a-run) (phase 3)

A session, or an ancestor on OpenCode and omp, is on a run when bound to a workspace that exists, when its sentinel lists no workspace or one that exists, or when its own directory is a valid workspace. Unreadable state allows. Hermes judges by where the command runs.

<!-- fr:journal kind=discovery scope=plan id=p3-shared-reads created=2026-12-27T06:58:01+00:00 phase=3 -->
### p3-shared-reads · discovery · The Hermes isolation guard is unchanged from main; the approval guard reads directories itself (replaces ooa3-shared-reads) (phase 3)

fr_sentinel_of and fr_bound_worktree moved into the decision library, and the Claude isolation, push and idle guards read through them. The Hermes approval guard has its own directory read: the payload's directory and every line-leading `cd` target, a relative one from the payload's directory; one fr workspace among them refuses.

<!-- fr:journal kind=decision scope=plan id=p3-ci-fixes created=2026-12-27T06:58:01+00:00 phase=3 -->
### p3-ci-fixes · decision · CI's first full run found three mechanical failures, fixed before the closing review (phase 3)

Six generated fixtures carried the old facts schema; `_drift` moved from wave_driver_execute.py to wave_driver_recovery.py, whose subject it is, to stay under the module cap; long sentences on seven docs pages were split. A wider unit run also found six tests that followed old behaviour, among them a fake that hid a failed read. ReviewerPhase3E checked the merge of origin/main (#2268) and raised nothing.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-12-27T06:58:01+00:00 phase=3 -->
### review-p3 · review · Phase 3 review: 31 findings over five rounds, all fixed; the closing round raised none (phase 3)

The closing round (ReviewerPhase3G) read the final code and raised nothing. Earlier rounds: ReviewerPhase3A to 3F raised 31, journaled as phase3-round-1 to phase3-round-31.

<!-- fr:journal kind=finding scope=plan id=phase3-round-1-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-1 -->
### phase3-round-1-resolved · finding [fixed] · resolves phase3-round-1: An unquoted $(…) or backtick argument splits the outer command: approval-label edits and API merges pass, `gh pr ready $(…) --undo` is refused (phase 3)

The matcher was rewritten: a `$(…)` or backtick argument is judged on its own and leaves the outer command whole. Cases in tests/fixtures/approval-commands.json, run by both engines.

<!-- fr:journal kind=finding scope=plan id=phase3-round-2-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-2 -->
### phase3-round-2-resolved · finding [fixed] · resolves phase3-round-2: A command inside a double-quoted substitution, `out="$(gh pr merge 5)"`, is never judged (phase 3)

A command inside a double-quoted substitution is judged as a command of its own. Same table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-3-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-3 -->
### phase3-round-3-resolved · finding [fixed] · resolves phase3-round-3: A quote inside a `"$(cat <<'EOF' …)"` body makes commit or PR prose refused, or hides a merge that follows (phase 3)

A here-document no shell reads is dropped before quotes are scanned, so commit and PR prose is not judged. Same table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-4-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-4 -->
### phase3-round-4-resolved · finding [fixed] · resolves phase3-round-4: `bash -euo pipefail -c '…'` and `bash -euo pipefail <<EOF` hide the script from the matcher (phase 3)

A shell option that takes a value no longer hides the `-c` script or the here-document. Same table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-5-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-5 -->
### phase3-round-5-resolved · finding [fixed] · resolves phase3-round-5: Labels via `--input -` and GraphQL from stdin or a variable pass, though the docs list these writes as refused (phase 3)

For `gh api`, labels and mutations are searched in the whole command. A body that comes from a file is named under "It does not see" in docs/merge-protection.md.

<!-- fr:journal kind=finding scope=plan id=phase3-round-6-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-6 -->
### phase3-round-6-resolved · finding [fixed] · resolves phase3-round-6: `fr isolation exec gh pr merge 5` (the `--` is optional) and `fr isolation exec -- bash <<EOF` are not judged (phase 3)

`fr isolation exec` is judged with and without `--`, and with a shell here-document. Same table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-7-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-7 -->
### phase3-round-7-resolved · finding [fixed] · resolves phase3-round-7: `eval`, `bash <<<`, `echo … | bash`, `ssh`, `docker exec` and `function` forms pass, and the docs do not name them (phase 3)

`eval` is judged. The other ways to hand a shell a string are named under "It does not see".

<!-- fr:journal kind=finding scope=plan id=phase3-round-8-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-8 -->
### phase3-round-8-resolved · finding [fixed] · resolves phase3-round-8: `$((1<<2))` is read as a heredoc and hides every later line (phase 3)

`<<` in arithmetic is no here-document. Same table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-9-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-9 -->
### phase3-round-9-resolved · finding [fixed] · resolves phase3-round-9: `gh pr merge --disable-auto`, which merges nothing, is refused (phase 3)

`--disable-auto` passes. Same table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-10-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-10 -->
### phase3-round-10-resolved · finding [fixed] · resolves phase3-round-10: `gh pr new -l`, attached `-lapproved-fr` and `gh label create approved-fr --force` pass (phase 3)

`gh pr new`, an attached `-l` value and `gh label create --force` are judged. Same table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-11-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-11 -->
### phase3-round-11-resolved · finding [fixed] · resolves phase3-round-11: 87 of 160 one-point matcher changes pass the shared table, whose comment also names a test file that does not exist (phase 3)

The table has a row for each branch of the smaller matcher (230 cases), and its text names the tests that read it.

<!-- fr:journal kind=finding scope=plan id=phase3-round-12-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-12 -->
### phase3-round-12-resolved · finding [fixed] · resolves phase3-round-12: A sentinel whose workspaces are all gone still counts as a run, so a finished session is refused on Claude Code, OpenCode and omp (phase 3)

A sentinel whose workspaces are all gone puts the session on no run. Tests in test_hooks_approval_guard.py and the core's approval.test.ts.

<!-- fr:journal kind=finding scope=plan id=phase3-round-13-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-13 -->
### phase3-round-13-resolved · finding [fixed] · resolves phase3-round-13: drift.resume_brief goes to a batch session without NO_APPROVAL_LINE, and the brief test does not list it (phase 3)

`resume_brief` carries the line, and the brief test lists every brief renderer (test_every_brief_renderer_carries_the_line).

<!-- fr:journal kind=finding scope=plan id=phase3-round-14-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-14 -->
### phase3-round-14-resolved · finding [fixed] · resolves phase3-round-14: The shared first-line cd read made the Hermes isolation guard refuse set -e/comment-led cd into a workspace and allow a later-line cd into the base clone, untested (phase 3)

The Hermes isolation guard is identical to origin/main again. The approval guard has its own directory read.

<!-- fr:journal kind=finding scope=plan id=phase3-round-15-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-15 -->
### phase3-round-15-resolved · finding [fixed] · resolves phase3-round-15: The fr-devops-gate skill still tells the session to add the ops-pre pass label by hand (phase 3)

The fr-devops-gate skill leaves the label to the operator; mirrors regenerated.

<!-- fr:journal kind=finding scope=plan id=phase3-round-16-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-16 -->
### phase3-round-16-resolved · finding [fixed] · resolves phase3-round-16: The text check exempts any sentence with "never" or "operator", misses wrapped and common wordings, and passes a live message in debt/sweep.py (phase 3)

The text check exempts by exact text, reads wrapped sentences and the common wordings, and the message in debt/sweep.py names the operator.

<!-- fr:journal kind=finding scope=plan id=phase3-round-17-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-17 -->
### phase3-round-17-resolved · finding [fixed] · resolves phase3-round-17: Neither the refusal nor the docs say that fr isolation up/exec (also a subagent's up) binds a session, or how to detach (phase 3)

The refusal and docs/merge-protection.md say what binds a session and how to detach it.

<!-- fr:journal kind=finding scope=plan id=phase3-round-18-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-18 -->
### phase3-round-18-resolved · finding [fixed] · resolves phase3-round-18: An unbound session inside a workspace is allowed on Claude Code and OpenCode but bound on omp and refused on Hermes, and the guard's docs do not say so (phase 3)

A session whose own directory is a valid workspace is on a run on every harness, and the docs say so.

<!-- fr:journal kind=finding scope=plan id=phase3-round-19-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-19 -->
### phase3-round-19-resolved · finding [fixed] · resolves phase3-round-19: The Hermes docs and parity note overstate what the base-clone guard refuses, and the OpenCode plugin README omits the approval guard (phase 3)

The Hermes page, the parity note and the OpenCode plugin README say what each guard refuses.

<!-- fr:journal kind=finding scope=plan id=phase3-round-20-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-20 -->
### phase3-round-20-resolved · finding [fixed] · resolves phase3-round-20: The Hermes guards judge a whole command by its last line-leading cd, so a base-clone commit followed by a cd elsewhere now passes and a workspace commit followed by a cd to the base clone is now refused (phase 3)

The Hermes isolation guard is identical to origin/main. The approval guard refuses when the payload's directory or any line-leading `cd` target lies in an fr workspace.

<!-- fr:journal kind=finding scope=plan id=phase3-round-21-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-21 -->
### phase3-round-21-resolved · finding [fixed] · resolves phase3-round-21: The fr-execute and fr-devops-gate skills still tell a session to take the PR out of draft and to merge by hand, and the text check passes both (phase 3)

Both skills name the operator, and the text check catches both wordings, each with a planted sentence.

<!-- fr:journal kind=finding scope=plan id=phase3-round-22-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-22 -->
### phase3-round-22-resolved · finding [fixed] · resolves phase3-round-22: A quoted command given to fr isolation exec is missed when a pipe, && or redirect follows it, and awk and TypeScript disagree on it (phase 3)

`exec` judges its first word when that is a quoted command, whatever follows. Rows in the shared table.

<!-- fr:journal kind=finding scope=plan id=phase3-round-23-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-23 -->
### phase3-round-23-resolved · finding [fixed] · resolves phase3-round-23: The refusal and docs name no way out of a live pipeline: detach leaves the session refused, and a pipeline that made no workspace never ends by the documented rule (phase 3)

The refusal and the docs name the way out of a live pipeline.

<!-- fr:journal kind=finding scope=plan id=phase3-round-24-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-24 -->
### phase3-round-24-resolved · finding [fixed] · resolves phase3-round-24: The docs' list of limits omits labels held in a variable, wrapper options that take a value, and shell heredocs with a redirect or a dash (phase 3)

The docs name the three forms under "It does not see".

<!-- fr:journal kind=finding scope=plan id=phase3-round-25-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-25 -->
### phase3-round-25-resolved · finding [fixed] · resolves phase3-round-25: hooks.json gained the approval guard but HOOKS_JSON_SHA256 was not moved, so test_tripwire_omp_bundle.py fails (phase 3)

The pin follows hooks.json.

<!-- fr:journal kind=finding scope=plan id=phase3-round-26-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-26 -->
### phase3-round-26-resolved · finding [fixed] · resolves phase3-round-26: The new helper tests/scenarios/_opencode_shell.ts is not in KNOWN_NON_SCRIPTS, so test_tripwire_scenario_files.py fails (phase 3)

The helper is on the list.

<!-- fr:journal kind=finding scope=plan id=phase3-round-27-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-27 -->
### phase3-round-27-resolved · finding [fixed] · resolves phase3-round-27: fr docs check fails: the fr-execute skill changed and docs/explainers/fr-brainstorming-and-plan.md is neither edited nor stamped (phase 3)

The page is stamped in .docs-reviews/feat-batch-only-operator-approves-3.yaml.

<!-- fr:journal kind=finding scope=plan id=phase3-round-28-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-28 -->
### phase3-round-28-resolved · finding [fixed] · resolves phase3-round-28: The docs say a live pipeline ends with the workspaces it made, but it lists every one the session was bound to, so the advised down can remove another session's workspace (phase 3)

The refusal and the docs name a new session first, and `fr isolation down` only for a workspace that is the session's own and whose work is over.

<!-- fr:journal kind=finding scope=plan id=phase3-round-29-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-29 -->
### phase3-round-29-resolved · finding [fixed] · resolves phase3-round-29: Hermes' approval guard misses a line-leading cd written with $HOME, --, -P, an escaped space or relative to an earlier cd, while both docs pages say any such cd is refused (phase 3)

A leading `$HOME` is read; the other forms are named on both pages.

<!-- fr:journal kind=finding scope=plan id=phase3-round-30-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-30 -->
### phase3-round-30-resolved · finding [fixed] · resolves phase3-round-30: batch_drive.py has 1434 lines against a budget of 1430 since an earlier phase of this branch, so test_tripwire_module_budget.py fails (phase 3)

batch_drive.py is back at its budget of 1430 lines, by cutting text this branch added.

<!-- fr:journal kind=finding scope=plan id=phase3-round-31-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=fixed resolves=phase3-round-31 -->
### phase3-round-31-resolved · finding [fixed] · resolves phase3-round-31: docs/merge-protection.md:556 turns "If the driver runs as a login on the list" into "The driver may run as a login on the list", which contradicts step 6 ("must not be on the list") and drops the step 1 exception (phase 3)

The sentence is a condition again: "If the driver must keep the owner's login, and that login is on the list".

<!-- fr:journal kind=finding scope=plan id=ooa2-config-codeowners-resolved created=2026-12-27T06:58:01+00:00 phase=3 state=open resolves=ooa2-config-codeowners out_of_scope=true answered_by=operator -->
### ooa2-config-codeowners-resolved · finding [out-of-scope] · resolves ooa2-config-codeowners: fr-config cannot hold a CODEOWNERS file, so a personal repo cannot require the operator's own review of a change to approvers (phase 3)

The operator chose to file an issue: derio-net can require a review from a team that holds only the operator, so only a personal repo is without a rule of its own. The issue is filed at deliver.

<!-- fr:journal kind=finding scope=plan id=phase2-round-10-resolved-2 created=2026-12-27T06:58:34+00:00 phase=2 state=open resolves=phase2-round-10 tracked_by=https://github.com/derio-net/super-fr/issues/2272 answered_by=operator -->
### phase2-round-10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2272] · resolves phase2-round-10: GitLab and Gitea lack the label-event and PR-by-head reads, so a pass label cannot be counted there (phase 2)

Handed off by the operator as https://github.com/derio-net/super-fr/issues/2272.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-27T08:33:21+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · Under a counting preapproved-fr, a failed push or permission read voids and removes an approver's own approved-fr added again at the live diff, instead of waiting

**l-errors-r1: medium. `packages/fr/src/fr/triage/approval.py:362-368`**
- **What goes wrong:** when `preapproved-fr` counts, a failed read makes the driver remove an approver's own valid approval.
- **Case (I ran it, for a batch PR and an operator entry):**
  1. A record exists at head A, and a push then changes the diff to B.
  2. `op`, who is on the list, adds `approved-fr` again at B.
  3. On the next pass, reading the branch's pushes gives HTTP 503.
  4. The driver voids the approval, removes `op`'s label and comments "approval voided … label it approved-fr again".
- **Same case without `preapproved-fr`:** the answer is "not counted this pass: … HTTP 503", and nothing is written.
- **By reading:** a failed permission read for a second approver takes the same path.
- **Why it is wrong:** R3 says that when fr cannot read what was labelled, the record stays. `shape.md` says "a read that fails → unknown, nothing ends", which this contradicts.
- **Fix:** in that branch, when `by.unread` or `again.unread` is set, return an unread `Unlabelled` that ends nothing. Keep the void only when the answer was read. `tests/unit/test_approver_verdict.py:309` pins the current behaviour for the 503, so split that case from `pushes=None`.
- **Scope:** in, because this branch is new here.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-27T08:33:30+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: Under a counting preapproved-fr, a failed push or permission read voids and removes an approver's own approved-fr added again at the live diff, instead of waiting

A failed push, permission or git read ends, voids and writes nothing; the next pass reads again. Tests: test_approver_verdict, test_operator_reads. ca63f19c5f

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-27T08:33:39+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · In a repo with approvers:, one failed label-event or push read takes a member out of the running train, which ends the train or rebuilds the PRs behind it and discards their CI

**l-errors-r2: medium. `packages/fr/src/fr/triage/wave_queue.py:1105-1107`, fed by `wave_driver_snapshot.py:180`**
- **What goes wrong:** in a repo with the list, one failed label-event or push read takes a PR out of the running train. That discards CI, also for PRs whose own reads succeeded.
- **Case (I ran the planner with an unread verdict for `a`):**

| Train | With the read | When `a` is unread |
|---|---|---|
| `a, b`, slot 1 green, slot 2 testing | nothing to do | `build b` on main again |
| `a` alone, testing | nothing to do | "the train ends: no member is left in it", then a new train of `b, c` |

- **Why it is new:** before this change, a recorded approval needed no forge read.
- **Fix:** mark the verdict as unread. While a train member's approval is unread, leave the train as it is and land nothing. The next pass already reads the repo again.
- **Scope:** in, because the per-pass check of recorded approvals is new here.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-27T08:33:47+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: In a repo with approvers:, one failed label-event or push read takes a member out of the running train, which ends the train or rebuilds the PRs behind it and discards their CI

A train with an unread member stays as it is and lands nothing; an unread PR joins none. Tests: test_wave_queue_trains, test_triage_batch_drive_cmd. ca63f19c5f

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-27T08:33:56+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · The release checker reads any failed permission read whose text contains "404" (such as a rate limit naming a user ID) as no write access, so a passed gate is held as a fact instead of unknown

**l-errors-r3: medium. `scripts/release_forge.py:257`**
- **What goes wrong:** the release checker takes any failure whose text contains "404" as "this login has no write access".
- **Case (I ran it):** the permission read fails with `gh: API rate limit exceeded for user ID 14049821. (HTTP 403)`. `gate_passes_vouched` returns `[]`, so a passed gate is read as held, as a fact. The answer is also cached for that login for the rest of the check.
- **What it should do:** raise `GateStateUnknownError` with the rate limit as the reason. On main, every failed read here raised. fr's own client looks for "http 404" and does not take this text for a 404, so the two readers disagree.
- **Fix:** match `"http 404"` or `"not found"`, as `_is_404` does. Add a row with this text to the shared table.
- **Scope:** in, because the 404 branch is new here.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-27T08:34:05+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: The release checker reads any failed permission read whose text contains "404" (such as a rate limit naming a user ID) as no write access, so a passed gate is held as a fact instead of unknown

The checker matches `http 404` or `not found`, as fr's client does. The rate-limit text is a row of gate_pass_table. ca63f19c5f

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-27T08:34:14+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · When who added the label was not read, the board moves a validly recorded approval to Needs you as "its label does not count", the operator's move, though nothing is owed

**l-errors-r4: low. `packages/fr/src/fr/triage/views.py:558`, `readiness.py:436` and `:566`**
- **What goes wrong:** when the read of who added the label fails, the board asks the operator to act on an approval that is already recorded and valid.
- **Case (I ran it):** a recorded approval and HTTP 500 on the label events.
  - The card moves from "Approved, merges next" (the driver's move) to "Ready for approval" (the operator's move).
  - "Needs you" says "PR #20 is green, but its label does not count: … could not read the label events".
- **Effect:** one bad spell of the forge lists every approved green PR this way, although nothing is owed. By reading, `merge_refusal` also opens with "not approved" for such a PR.
- **Fix:** use the same unread mark as in r2. Say "whether its label counts was not read; the next pass reads it again", make it the driver's move, and add no `approve-pr` need. `phase2-round-21` fixed the same fault for gates.
- **Scope:** in, because recorded approvals did not depend on a forge read before.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-27T08:34:23+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: When who added the label was not read, the board moves a validly recorded approval to Needs you as "its label does not count", the operator's move, though nothing is owed

A verdict of its own, `approval-unread`: the driver's move, no need for the operator. Tests: test_triage_approver_board, test_triage_readiness. ca63f19c5f

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-27T08:34:32+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · A failed pass-label list in collect discards the held PRs already read, so their tester and DevOps cards and the driver's pass of loose walked gates disappear until the next good collect

**l-errors-r5: low. `packages/fr/src/fr/triage/collect.py:1340`**
- **What goes wrong:** a failed pass-label list throws away the held PRs that were already read.
- **Case (I ran `_gated_prs`):** `gate:tester` lists held PR #12, then the list for `gate:tester-passed` gives HTTP 502. The result is no gated PR and one unread note. When that list succeeds, #12 is returned.
- **Effect (from reading the code):** until the next good collect, #12 has no "Needs tester" card. A gate whose rows are all walked is not passed by the driver when the PR is loose. The repo's unread note does show.
- **Fix:** when a pass-label read fails, return the held PRs found so far together with the `GatedUnread` entry. `gated_reads` already treats the repo as unread in that case.
- **Scope:** in, because the pass-label lists are new reads in the same `try`.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-27T08:34:41+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: A failed pass-label list in collect discards the held PRs already read, so their tester and DevOps cards and the driver's pass of loose walked gates disappear until the next good collect

Held PRs already read stay beside the unread note. Tests: test_gate_pass_readers, test_gate_pass_collect. ca63f19c5f

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-27T08:34:50+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · With the gh client, fr counts a GitHub App's fr:gate-pass comment as that of the same-named account with write access, because _passed_instances ignores is_bot; the REST client and the release checker do not count it

**l-security-r1 · low · `packages/fr/src/fr/triage/ops_pre_pass.py`, `_passed_instances` (from line 149)**

- **What goes wrong:** fr can count a GitHub App's `fr:gate-pass` comment as one written by a person with write access.
- **Cause:** the `gh` client reads comments through GraphQL. That gives an App's login without `[bot]` and marks it only with `is_bot: True`. `_passed_instances` passes the bare `author` on and never reads `is_bot`. The permission check then looks up the person with that name.
- **Case (I ran it on offline fakes):** the App `acme` comments on a merged PR, and the account `acme` has admin rights and last added `gate:tester-passed`.

| Reader | Passes that count |
|---|---|
| fr with the `gh` client | `gate:tester-passed` |
| fr with the REST client | none |
| `scripts/release_forge.py` | none |

- **When it happens:** only when an App has the same name as an account with write access. As far as I know, GitHub allows that only for the owner's own App; I did not check this.
- **Effect:** the waiting list, close-out, board and walkers can read the gate as passed while the release checker holds it. The docs and spec say a bot never counts.
- **Why it is new:** the fix for phase2-round-15 dropped the association check here. The older marker readers still have that check.
- **Fix:** call `writer(typed_login(str(c.get("author") or ""), record_is_bot(c)) or "")`, using the two helpers in `fr.triage.logins`. Add a row to `tests/unit/gate_pass_table.py` whose comment record has a bare login and `is_bot: True`.
- **Scope, in:** this change wrote the function, and the spec holds fr and the release checker to the same answers.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-27T08:34:59+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: With the gh client, fr counts a GitHub App's fr:gate-pass comment as that of the same-named account with write access, because _passed_instances ignores is_bot; the REST client and the release checker do not count it

Every marker reader takes the author from `logins.comment_login`, which tells an app from a person. A row of gate_pass_table and one test over both older readers. ca63f19c5f, 3b11c7feb6

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-27T08:35:08+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test sends a post-merge pass label through release_forge.merged_facts, so the release checker can count every hand-swapped pass, or ignore forge.comments, with all release tests green

**l-tests-r1: medium. `scripts/release_forge.py:761-778`, tests in `tests/unit/test_release_forge.py`**
- **What goes wrong:** no test proves that the release checker applies the new pass rule. The shared table calls `gate_passes_vouched` directly, and other tests call `forge_comments_off` directly. No test sends a PR with a post-merge pass label through `merged_facts`, the function that joins them and that `release_check.py` calls.
- **Proof:** I ran the seven unit files that cover the release checker plus `tests/integration/test_owed_release.py`. All 213 tests pass on the original, and still pass with each of these changes:
  - `off = True`, so the label alone counts whatever `forge.comments` says;
  - `p["passesVouched"] = _post_merge_passes(p)`, so every pass label counts.
- **Smaller run:** two more changes also pass `test_release_forge.py` and `test_release_status.py` (82 tests):
  - `comments_off=False`, so the repo's `off` setting is ignored;
  - the branch that raises on unread comments of a passed PR is disabled.
- **Effect:** if this wiring breaks, a hand-swapped `gate:tester-passed` lets the checker release a final (R7, R8), and CI stays green. `gate-pass-comment.sh` does not catch it, because it runs `fr release status`, not this script.
- **Fix:** add `merged_facts` tests for a merged PR that carries only `gate:tester-passed`:
  - no comment gives `passesVouched == []`, and `waiting_prs` lists the PR;
  - fr's comment gives the label;
  - no comment with `comments: off` in the settings gives the label;
  - a failed comment read raises `GateStateUnknownError`.
- **Scope:** in, because this change wrote the wiring.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-27T08:35:17+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test sends a post-merge pass label through release_forge.merged_facts, so the release checker can count every hand-swapped pass, or ignore forge.comments, with all release tests green

Four cases go through `merged_facts` and `waiting_prs`; each named mutation fails exactly one. ab81b47f73

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-27T08:35:26+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · approval-shell-guard.sh prints ok and exits 0 without bun, so CI's test shards pass the four-harness scenario without running its OpenCode and omp part, where the other omp scenarios exit 3 and report a skip

**l-tests-r2: low. `tests/scenarios/approval-shell-guard.sh:84-85`**
- **What goes wrong:** without `bun`, the scenario skips its OpenCode and omp part but still prints `ok: approval-shell-guard` and exits 0.
- **Proof:** I ran it with `bun` off PATH. It printed "not run here: the OpenCode and omp bundles need bun", then `ok`.
- **Where it happens:** `ci.yml` installs `bun` only in the `opencode-plugin-test` job, not in the `test` shards that run the scenarios. The test there discards the output, so the skip is invisible. A candidate walk on a host without `bun` would also pass the `approval-shell-guard` row, which claims all four harnesses.
- **Limit:** the bun job does test the guard's source and checks that the bundles are fresh. What goes unproven is this scenario's check of the delivered files.
- **Fix:** exit 3 after the Claude Code and Hermes parts, and have the test report a skip. `omp-extension.sh` and `omp-install.sh` already do this ("a skip, never a pass"). Alternatively, split the bundle part into its own scenario.
- **Scope:** in, because the scenario is new.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-27T08:35:34+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: approval-shell-guard.sh prints ok and exits 0 without bun, so CI's test shards pass the four-harness scenario without running its OpenCode and omp part, where the other omp scenarios exit 3 and report a skip

Without bun the scenario exits 3 and its test skips; CI's bun job runs it with FR_REQUIRE_BUN=1. c0828ba388

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-27T08:35:43+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-devops-gate.md says stage 6 stops on a gate:ops-post-passed label that does not count, but stage 6 passes the gate again, as ops.md says

**l-docs-accuracy-r1 · low · `docs/explainers/fr-devops-gate.md:160-162`**
- **Page:** an unrecorded `gate:ops-post-passed` label counts only when it counts at all and nothing holds the gate; "otherwise stage 6 stops and names what holds it".
- **Code:** a label that does not count is read as its hold (`Gate.labels`, `packages/fr/src/fr/ops/gate.py:802-825`). `_pass_labelled` is then false, and `stage_6` (`ops/gate.py:2412`) goes on to run `fr gate pass`. It stops only when something is still owed.
- **Case:** someone swaps the label in by hand and every op and step is recorded. The page says stage 6 stops, but it passes the gate again. `docs/ops.md:722-723` says the opposite of this page and is right.
- **Fix:** end with "If something still holds the gate, stage 6 stops and names it. If only the label does not count, stage 6 passes the gate again."
- **Scope:** in, because this change added the "counts at all" condition in front of the old "otherwise".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-27T08:35:52+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-devops-gate.md says stage 6 stops on a gate:ops-post-passed label that does not count, but stage 6 passes the gate again, as ops.md says

The page says stage 6 passes the gate again when only the label does not count. c2c31fdea6

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-27T08:36:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md says removing preapproved-fr ends the approval and stops the PR, which is false when a listed login (also the driver's own) added approved-fr

**l-docs-accuracy-r2 · low · `docs/explainers/fr-wave-driver.md:452-455` and `:461-463`**
- **Page:** when `preapproved-fr` goes, "the approval ends on the next pass", and taking that label off is a way to stop the pull request.
- **Code:** this is false when a login on the list added `approved-fr` last (`judge_label`, `packages/fr/src/fr/triage/approval.py`).
- **Case:** the driver keeps the owner's login, and that login is on the list. `docs/merge-protection.md:547-560` describes this setup for plans that allow no review rule. I ran `judge_label` with a recorded approval, `approved-fr` added by the listed driver login and `preapproved-fr` gone. The verdict stays `Approved`, so an operator who follows this page to stop the pull request still sees it land. With an unlisted driver login the approval ends, as the page says.
- **Fix:** add "unless a login on the list added `approved-fr`; then remove that label too", and link the exception beside "must not be on the list". The driver paragraph in `plugins/super-fr/skills/fr-triage/SKILL.md` ("ends when that label goes") needs the same words.
- **Scope:** in, because these sentences are new. The same gap was fixed only in `docs/merge-protection.md` (journal `earlier-round-2`).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-27T08:36:10+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-wave-driver.md says removing preapproved-fr ends the approval and stops the PR, which is false when a listed login (also the driver's own) added approved-fr

The page and the fr-triage skill say to remove `approved-fr` too when a listed login added it. c2c31fdea6

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-27T08:36:20+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · tester-gate.md says fr tester gate walks the steps again for a hand-swapped label, but it skips every step already recorded ran or n/a, as the same page says later

**l-docs-accuracy-r3 · low · `docs/tester-gate.md:24-25`**
- **Page:** for a label swapped in by hand, "`fr tester gate` then walks the steps again".
- **Code:** `walk_steps` skips every step whose outcome is already recorded `ran` or `n/a` (`packages/fr/src/fr/tester/gate.py`, `_steps` and `walk_steps`). The same page says so at line 177.
- **Case:** the steps are recorded and the label was then swapped by hand. The walker asks none of them again and goes on to any open row and the pass confirmation. A tester who relies on a second walk does not get one.
- **Fix:** "`fr tester gate` then walks what is not recorded yet and passes the gate."
- **Scope:** in, because the sentence is new and contradicts the page's own resume rule.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-27T08:36:29+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: tester-gate.md says fr tester gate walks the steps again for a hand-swapped label, but it skips every step already recorded ran or n/a, as the same page says later

The page says the walker walks only what is not recorded yet. c2c31fdea6

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-27T08:36:39+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · No page covers fr-approval-command.sh or fr-approval-guard.sh, so fr docs check will not flag merge-protection.md's list of refused commands when the guard changes

**l-docs-accuracy-r4 · low · `docs/merge-protection.md:6-20` and `docs/explainers/fr-isolation.md` (`covers:`)**
- **Gap:** `docs/merge-protection.md` now holds the full list of refused commands and of what the guard does not see. Its `covers:` gained only `label_trust.py`. No page covers `plugins/super-fr/hooks/lib/fr-approval-command.sh` or `plugins/super-fr/hooks/fr-approval-guard.sh`.
- **Case:** a later PR changes only who counts as on a run, in `fr_approval_run_workspace`. `fr docs check` then asks for no page, and the list goes stale unnoticed. A matcher change that also edits `approval.ts` flags only `docs/omp.md` and `docs/reference/install.md`, which link to the list but do not hold it.
- **Fix:** add both hook files and `packages/fr-harness-core/src/approval.ts` to the `covers:` of `docs/merge-protection.md`, and `fr-approval-guard.sh` to that of `docs/explainers/fr-isolation.md`.
- **Scope:** in, because this change added both the hooks and the sections that describe them.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-27T08:36:49+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: No page covers fr-approval-command.sh or fr-approval-guard.sh, so fr docs check will not flag merge-protection.md's list of refused commands when the guard changes

The guard's files are in the `covers:` of merge-protection.md and fr-isolation.md. c2c31fdea6

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-27T09:33:52+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · One failed read of who added approved-fr makes the queue's comment on an approved PR waiting for the next train say "left the queue (it is no longer an entry of this queue)", without the reason, until a later pass reads the label

**l-errors-r6: low. `packages/fr/src/fr/triage/queue_comment.py:78` and `:123`, fed by `packages/fr/src/fr/triage/wave_queue.py:1537` and `:1577`**
- **What goes wrong:** the queue's comment on the PR does not know the unread state. An approved PR that waits for the next train gets the state `waiting: whether its approved-fr label counts was not read…`. `entry_comments` skips every `waiting` state, so `CommentBook` treats the PR as gone.
- **Case (I ran the planner and `CommentBook`):** `a` is in the running train; `b` and `c` are approved and wait behind it. One read of `b`'s label fails with HTTP 502.

| Pass | Comment on `b` | Comment on `c` |
|---|---|---|
| read | `queued at position 2` | `queued at position 3` |
| `b` unread | `left the queue (it is no longer an entry of this queue)` | `queued at position 2` |
| read again | `queued at position 2` | `queued at position 3` |

- **Effect:** the author reads on the PR that it left the queue. The approval still stands, nothing is owed, and the comment does not name the failed read. It stays wrong until a later pass reads the label, and each bad spell costs two extra edits per PR. A member of the running train is not affected, because its state stays `in train`.
- **Fix:** when a PR's approval is unread, leave its last comment as it is. Keep its key in `queued` and add nothing to `left`. The unread keys must include operator entries, which have no verdict in `plan.readiness`. A test with these three passes would hold it.
- **Scope:** in, because recorded approvals needed no forge read before this change, and the new unread state maps to `waiting`.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-27T09:34:03+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: One failed read of who added approved-fr makes the queue's comment on an approved PR waiting for the next train say "left the queue (it is no longer an entry of this queue)", without the reason, until a later pass reads the label

An unread approval keeps the PR's last queue comment and its place in `queued`, operator entries included. A three-pass test. 341ba3b1a2

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-27T09:34:16+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-triage.md and fr-wave-driver.md say a PR whose label adder was not read stays out of the Reviewer lane, is no Need and shows as waiting, but in a repo without approvers: it is in the Reviewer lane, is a Need and shows unapproved

**l-docs-accuracy-r5 · low · `docs/explainers/fr-triage.md:442-445` and `docs/explainers/fr-wave-driver.md:337-339`**
- **Page:** where a page did not read who added the label, "the PR stays out of the Reviewer lane and is no Need". The queue list then shows it as `waiting: <why>`.
- **Code:** this holds only in a repo with an `approvers:` list. `unread_why` returns "" when `kept` is false (`packages/fr/src/fr/triage/approval.py`, `unread_why`), and without a list it always is. `lanes.py` and `views.py` then treat the PR as one to approve.
- **Case (I ran it):** a repo with no list, a first `approved-fr` label, and HTTP 500 on the label events.
  - The card is in `needs-reviewer`.
  - Needs you says "PR #20 is green, but its label does not count: … HTTP 500".
  - The queue shows `unapproved`.
- **Effect:** the page tells the operator that nothing is owed, while the board asks him to act. Most repos have no list. Before this change the sentence was right for them.
- **Fix:**
  - In `fr-triage.md`, limit the last two sentences to a repo with the list. Add that without one, the label shows as not counted, in the Reviewer lane and as a Need.
  - In `fr-wave-driver.md`, add "in a repo with an `approvers:` list" to the failed-read reason.
- **Scope:** in, because the fix for `l-errors-r4` wrote these sentences without that condition.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-27T09:34:27+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-triage.md and fr-wave-driver.md say a PR whose label adder was not read stays out of the Reviewer lane, is no Need and shows as waiting, but in a repo without approvers: it is in the Reviewer lane, is a Need and shows unapproved

Both pages say what a repo with the list shows and what one without it shows. 77e55f472a

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-27T09:34:40+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr-triage.md says a recorded approval after a later push reads "label not counted" on card and lane with a Need in a repo with approvers:, but the page now says it was not read, with no lane and no Need

**l-docs-accuracy-r6 · low · `docs/explainers/fr-triage.md:436-441`**
- **Page:** after a later push, the label reads `label not counted` on the card and its lane, and there is a Need. "In a repo with an `approvers:` list this holds for every `approved-fr` label, also one whose approval is recorded."
- **Code:** a recorded approval whose head moved is now `approval-unread` on a drawn page (`packages/fr/src/fr/triage/board_reads.py`, `_approvals`, the `kept` branch).
- **Case (I ran it):** a listed login's recorded approval, a later push, and every forge read succeeding.
  - The card stays in `pr-open`, with no lane reason and no Need.
  - It says "whether its approved-fr label counts was not read, and the next pass reads it again (… This page compares no diff …)".
- **Effect:** the page describes a lane and a Need that do not appear. The "did not read who added the label" sentence does not cover this case either, because the page did read who added it.
- **Fix:** after "for a pull request you added to the queue", add: "After a later push to a pull request whose approval is recorded, a page that compares no diff says that this was not read. The driver decides on its next pass, so it is in no lane and is no Need."
- **Scope:** in, because the same fix changed this behaviour and left the sentence as it was.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-27T09:34:52+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: fr-triage.md says a recorded approval after a later push reads "label not counted" on card and lane with a Need in a repo with approvers:, but the page now says it was not read, with no lane and no Need

The page says that a page which compares no diff leaves a recorded approval to the driver's next pass. 77e55f472a

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-27T10:20:32+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · fr-triage.md says a recorded approval after a later push reads as not read, in no lane and with no Need, but in a repo without approvers: the board shows it voided, in the Reviewer lane and as a Need to re-label

**l-docs-accuracy-r7 · low · `docs/explainers/fr-triage.md:444-446`**
- **Page:** "After a later push to a pull request whose approval is recorded, a page that compares no diff says that this was not read. The driver decides on its next pass, so it is in no lane and is no Need." No condition is given. The next sentence starts "In a repo with the list, the same is true when…", so this one reads as true for every repo.
- **Code:** it holds only in a repo with an `approvers:` list.
  - Without one, `BoardReads.counted` returns the facts' own `Void` (`packages/fr/src/fr/triage/board_reads.py:85`).
  - `lanes.py:119` then puts the PR in the Reviewer lane, and `views.py:564` raises a Need.
- **Case (I ran it):** no list, a recorded approval at `sha-old`, and the head now at `sha-20`.
  - The card is in `needs-reviewer` and says "Approval voided by a push at sha-20: re-label once Ready for approval".
  - The Need says "PR #20 changed since you approved it at sha-old: re-label to merge".
  - The queue shows `unapproved`.
- **Effect:** the page says nothing is owed, while the board asks the operator to label again. A repo with no list is the default.
- **Fix:** start the paragraph with "In a repo with an `approvers:` list, after a later push to…", and change the next sentence to "The same is true there when a page did not read who added the label." Then add: "In a repo without the list, a later push to a recorded approval shows as voided, in the Reviewer lane and as a Need to label it again." Keep the existing last sentence about an unread adder.
- **Scope:** `in`, because 77e55f472a wrote this sentence without the condition.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-27T10:20:42+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: fr-triage.md says a recorded approval after a later push reads as not read, in no lane and with no Need, but in a repo without approvers: the board shows it voided, in the Reviewer lane and as a Need to re-label

The page has a table of what the board shows, with and without the list, written from the board's own output. 7a104458db

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-27T10:20:53+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · In a repo with approvers:, a recorded approval on a PR with a counting preapproved-fr label shows after a later push as plain unapproved, and a batch PR gets a Need to add approved-fr that is already on, not "not read" as fr-triage.md says

**l-docs-accuracy-r8 · low · `docs/explainers/fr-triage.md:444-446` against `packages/fr/src/fr/triage/board_reads.py:249`**
- **Page:** the same sentence, now in a repo with the list.
- **Code:** when a listed login's `preapproved-fr` is on the PR, `judge_label` returns `Held` with no cause (`approval.py:395`). `_approvals` returns that verdict as it is, so it never becomes "not read".
- **Cases (I ran them):** a listed repo, `preapproved-fr` by the approver, a recorded approval, then a later push.
  - **PR added with `queue add`:** the queue shows a bare `unapproved`. It does not say that anything was not read.
  - **Batch PR with both labels:** the card is in `needs-reviewer`, and the Need says "PR #20 is green: label it approved-fr to merge". The label is already on.
- **Effect:** the batch case asks the approver for a label that is already there, although the driver may still count the approval.
- **Fix:** in `_approvals`' `judge`, when `ids is None` and the verdict is `Held` in a listed repo, return the same `Unlabelled(…, kept=True, unread=Unread(…))` as the `kept` branch, with the "This page compares no diff" reason. Add both cases to `tests/unit/test_triage_approver_board.py`. The page is then true with the r7 fix alone.
- **Scope:** `in`, because this feature added the `preapproved-fr` branch, and the new sentence promises otherwise.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-27T10:21:05+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: In a repo with approvers:, a recorded approval on a PR with a counting preapproved-fr label shows after a later push as plain unapproved, and a batch PR gets a Need to add approved-fr that is already on, not "not read" as fr-triage.md says

A recorded approval that a page cannot compare with the head reads as not read, in no lane and with no Need, for a batch PR and an operator entry. Two more cells that asked for a label already on are fixed in the same test. 256ee88c85

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-27T10:24:22+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · fr-triage.md's table and fr-wave-driver.md say a recorded approval after a later push reads "not read" with nothing owed in a repo with approvers:, but after a force-push without preapproved-fr the board shows it not counted, in the Reviewer lane, with a Need to label again

**l-errors-r7 · low · `docs/explainers/fr-triage.md:549` and `:562`, and `docs/explainers/fr-wave-driver.md:340`**
- **Page:** in a repo with the list, a recorded approval followed by a later push reads "not read". The PR is in no lane and is no Need.
- **Case (I ran it on the board tests' offline fakes):** a listed login added `approved-fr`, the approval is recorded, and the author then force-pushes, for example after a rebase.

| Later push | `preapproved-fr` | Card | Need |
|---|---|---|---|
| normal | no | `pr-open`, not read, the driver's move | none |
| forced | no | `needs-reviewer`, "label not counted … it was force-pushed", the operator's move | `approve-pr` |
| forced | yes | `pr-open`, not read, the driver's move | none |

- **Cause:** `first_head` (`packages/fr/src/fr/triage/labelled_head.py:97`) refuses a forced push before it needs a diff. The board therefore knows the answer and asks the approver to label again. The board is right and the page is wrong.
- **Effect:** an approver who relies on the table expects the driver to settle the PR. In fact it waits for them to add the label again.
- **Fix:**
  - In `fr-triage.md`, add a row: "recorded | the branch was force-pushed later | not counted | voided". Limit the row above it to a push that was not forced.
  - Say below the table that with a counting `preapproved-fr`, a forced push also shows as not read.
  - In `fr-wave-driver.md:340`, write "a later push that was not forced".
- **Scope:** in, because this feature wrote both the table and the wave-driver sentence.

I ran one throwaway probe of four cases, which passed. I did not run the repo's own test suite. The working tree is unchanged.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-27T10:24:38+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: fr-triage.md's table and fr-wave-driver.md say a recorded approval after a later push reads "not read" with nothing owed in a repo with approvers:, but after a force-push without preapproved-fr the board shows it not counted, in the Reviewer lane, with a Need to label again

The table is gone. The page gives the three answers a page shows, says that the driver decides, and that a page can ask for a label the driver still counts.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-27T10:24:55+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · fr-triage.md says the row about who added the label wins over a later push in a repo with approvers:, which reads as approved for a listed login's label after a push, but the board shows it as not read (recorded) or not counted (none)

**l-docs-accuracy-r9 · low · `docs/explainers/fr-triage.md:555-557`**
- **Page:** "When two rows fit in a repo with the list, the one about who added the label wins."
- **Problem:** every label has an adder, so one of the three adder rows always fits. By this rule the two "a commit was pushed" rows never apply in a repo with the list.
- **Case (I ran it):** a listed login added `approved-fr`, and a commit was pushed later. The rule gives "approved" both times, but the board shows:

| Approval | Board shows | Lane and Need |
|---|---|---|
| recorded | not read (`approval-unread`) | none |
| none | not counted | Reviewer lane, and a Need |

- **Code:** `judge_label` refuses for the adder only when the adder does not count or was not read (`packages/fr/src/fr/triage/approval.py:409`). For an approver's label, the push decides. `packages/fr/src/fr/triage/board_reads.py:254` then turns a recorded one into "not read".
- **Effect:** a listed login's label followed by a push is an ordinary case, and the page's own rule gives the wrong answer for it.
- **Fix:** "In a repo with the list, a row about another account, or about an adder that was not read, wins over a later push. When an account that may approve added the label, the later push wins." The next sentence, about a repo without the list, can stay.
- **Scope:** `in`, because 7a104458db wrote this sentence.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-27T10:25:12+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: fr-triage.md says the row about who added the label wins over a later push in a repo with approvers:, which reads as approved for a listed login's label after a push, but the board shows it as not read (recorded) or not counted (none)

The table is gone. The page gives the three answers a page shows, says that the driver decides, and that a page can ask for a label the driver still counts.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-27T10:25:29+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · fr-triage.md says a PR added to the queue follows the table in a repo with approvers:, where not counted means a Reviewer card and a Need, but such a PR gets neither: only its queue line says the label does not count

**l-docs-accuracy-r10 · low · `docs/explainers/fr-triage.md:575-576`, with the bullets at `:559-565`**
- **Page:** "A pull request that you added to the queue follows the table only in a repo with the list." The bullets say that "not counted" means a card in the Reviewer lane and a Need, both with the reason.
- **Case (I ran it):** a repo with the list, and a PR added with `queue add` whose `approved-fr` label does not count. I tried a label by an unlisted login, and an unrecorded label followed by a push. The queue shows `unapproved: <why>` both times, and `needs_you` returns nothing.
- **Code:** lanes and approval Needs are made only for batches. `needs_you` walks `snap.queue`, which holds batch PRs (`packages/fr/src/fr/triage/views.py:528`), and `lane_of` takes a batch.
- **Effect:** someone who added a PR waits for a Need or a Reviewer card that never comes. Only the queue line says that the label must be added again.
- **Fix:** after "only in a repo with the list", add: "It is in no lane and is never an approval Need: only its line in the queue says that the label does not count, and why."
- **Scope:** `in`, because 7a104458db wrote both the bullets and this sentence.

I changed nothing in the worktree. An untracked `.coverage.CMP00E04C683CA7_local.pid75556…` file appeared there while I worked. I ran no pytest, so I left it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-27T10:25:43+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: fr-triage.md says a PR added to the queue follows the table in a repo with approvers:, where not counted means a Reviewer card and a Need, but such a PR gets neither: only its queue line says the label does not count

The page says that only the queue line shows it for a pull request added to the queue.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-27T10:27:30+00:00 -->
### review-lenses · review · Lens review: 20 findings over four rounds, all fixed; the fifth round raised none in any lens

Four lenses, each read by a fresh reviewer in every round: errors 7 findings, security 1, tests 2,
docs-accuracy 10. The one that mattered most: a failed read of who added a label was taken as an
answer, so a forge error could end an approver's approval or discard a running train. It is now a
state of its own that ends nothing and lands nothing. The closing round read 067c5584dd and raised
nothing. Along the way origin/main was merged in with #2268, #2269 and #2270.

<!-- fr:journal kind=finding scope=plan id=ooa2-config-codeowners-resolved-2 created=2026-12-27T10:45:16+00:00 phase=3 state=open resolves=ooa2-config-codeowners tracked_by=https://github.com/derio-net/super-fr/issues/2277 -->
### ooa2-config-codeowners-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2277] · resolves ooa2-config-codeowners: fr-config cannot hold a CODEOWNERS file, so a personal repo cannot require the operator's own review of a change to approvers (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2277.
