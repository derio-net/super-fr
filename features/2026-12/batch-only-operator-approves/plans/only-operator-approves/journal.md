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
