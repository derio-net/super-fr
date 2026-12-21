<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-inventory-readiness--quiet-inventory-readiness

<!-- fr:journal kind=repro scope=debug id=repro-2158 created=2026-12-21T20:18:53+00:00 -->
### repro-2158 · repro · Inventory holds a completed train's superseded release slot

Offline synthetic forge (tests/unit/fixtures/adopt_quiet/offline.py): quiet repo whose queue record has a 3-slot release train landing slot 3, then one-slot trains; slot 2 keeps its provisional release (one commit on its landed combination). Base script `--redacted example-one` prints `quiet without-app blocked queue`, summary blocked=1, exit 1. Cause: `inspect` holds every `fr-queue/` tip the default branch does not contain.

<!-- fr:journal kind=repro scope=debug id=repro-2159 created=2026-12-21T20:19:10+00:00 -->
### repro-2159 · repro · Inventory collapses plan notice, unrelated histories and missing trees into unreadable

Same offline harness, synthetic GitHub answers. (a) private GitHub.com repo whose fr-config rules read answers GitHub's exact HTTP 403 upgrade-or-public notice: base prints `unreadable`, exit 1. (b) branch compare answering HTTP 404 'No common ancestor': whole repo `unreadable`. (c) size 0, default branch present, default tip tree 404: `unreadable` with no code, nothing distinguishes it from emptiness or denial. Cause: `get()` raised one undifferentiated `unreadable` for every non-2xx answer.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-subject created=2026-12-21T20:19:27+00:00 -->
### ruled-out-subject · ruled-out · Recognising a slot by its release subject or a landed parent alone

Rejected: a subject, branch name or landed parent can be forged or coincidental (issue's own constraint, operator direction). Evidence must come from the queue record AND the forge together.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-global-train created=2026-12-21T20:19:48+00:00 -->
### ruled-out-global-train · ruled-out · Requiring no later train or build anywhere in the record

Rejected (operator direction): the observed bug is exactly a 3-slot train followed by several completed slot-1-only trains; a global 'no later train' rule would keep slot 2 held. Only incompatible later use or loss of the SAME slot, or an open/uncertain train, holds it.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-21T20:20:03+00:00 -->
### root-cause · root-cause · Two missing distinctions in fr-adopt-quiet's reads

#2158: `inspect` treated slot ancestry as the only evidence, but a release train builds slot k+1 on slot k's combination, not its release, so every earlier provisional release stays divergent after the train lands. #2159: `get()` mapped every failed `gh api` read to one `unreadable` code, so GitHub's exact plan notice on rules routes, its exact no-common-ancestor compare answer and its empty-repository commits answer could not be told from denial, SSO, rate limits or a missing tree.

<!-- fr:journal kind=finding scope=debug id=fix-readiness created=2026-12-21T20:23:17+00:00 state=fixed -->
### fix-readiness · finding [fixed] · Inventory tells completed release slots, plan limits, unrelated histories and missing trees apart

c88d22ffa9 (scripts/fr-adopt-quiet.py; fr.triage.move_blockers.superseded_slots via placement_cmd's reader; docs/merge-protection.md) and 29fe5b4d70 (tests/unit/test_fr_adopt_quiet_readiness.py, offline fixture). Failing-first: base script exits 1 with 'blocked queue' / 'unreadable' on each synthetic case; fixed script exits 0 for the 3-slot + two 1-slot train sequence (normal and redacted) and names rules-plan, protection-plan, unrelated-history, tree-missing and the other fixed codes. Held: open train, slot reuse/loss/release-only reuse, unlanded entry, tampered release sha, extra product commit or path, unmarked commit, unreadable or conflicting state copy. --yes refuses a plan-limited repo with rules-plan before any write.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-21T20:43:00+00:00 -->
### review-1 · review · Independent review (anthropic/claude-opus-5-5) of the

Reviewer InventoryFixReview2 (fresh dispatch after the step was reissued at d5e0f1b4d5), read-only over `git diff origin/main...HEAD`; it re-lists the first attempt's d-r1 (InventoryFixReview at 7145bf32b6) as fixed and raised nothing new; ran the 16 readiness tests in the devcontainer.
Raised one in-scope finding (d-r1). Confirmed: slot claim reads only the latest record of
repo+scope, no claim with an open train or an outside-train build, last use of the same
slot must be the release build, its train ended after exactly one landing naming the
entry; forge corroboration (one ahead commit = tip, parent = combo = merge base, release
subject and queue trailer, paths within the landed release); any unreadable or
disagreeing state copy holds; plan refusal precedes any write; exact-match codes;
redacted output prints fixed codes only; layering intact.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-21T20:43:00+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Rules reads use --paginate --slurp, which wraps the 403 body in an array, so the plan notice was never matched; fixture hid it

`listing()` reads branch rules with `gh api --paginate --slurp`; gh writes the error page
inside a JSON array, so `failure()` saw a list and classified the plan notice as
`forbidden`. The offline fixture returned the bare object, so tests passed regardless.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-21T20:43:00+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Rules reads use --paginate --slurp, which wraps the 403 body in an array, so the plan notice was never matched; fixture hid it

d5e0f1b4d5: `failure()` unwraps a one-element array before the exact match; the offline
forge now wraps error bodies in an array whenever `--slurp` is passed. Proven failing
first: with the unwrap disabled, test_the_plan_notice_is_no_protection_and_no_failure and
test_a_plan_limited_repo_is_refused_before_any_write fail (2 failed, 14 passed); restored,
58 passed (test_fr_adopt_quiet*.py) in the devcontainer.

<!-- fr:journal kind=discovery scope=debug id=docs-writing-standard created=2026-12-21T21:25:19+00:00 -->
### docs-writing-standard · discovery · site-build's writing check failed five new long sentences in docs/merge-protection.md

CI site-build (ste standard, max 25 words) failed the new inventory paragraphs. cb08cae3f9
splits them into shorter sentences and a list with the same content; the pinned blog-craft
checker passes all 36 pages locally and CI is green at cb08cae3f9. The declaration is
unchanged: followup none, as the operator answered.

<!-- fr:journal kind=review scope=debug id=review-2 created=2026-12-21T21:40:59+00:00 -->
### review-2 · review · Renewed independent review (anthropic/claude-opus-5-5) at 3c7b071cb3

The docs-only commit cb08cae3f9 (writing standard) made review-1 stale; debug was reopened
for its declaration and the review renewed. Reviewer InventoryFixReview3 at cb08cae3f9
raised d-r2 and d-r3 (docs vs code); InventoryFixReview4 at 2de2f5a7a6 confirmed both and
raised d-r4. Final fresh dispatch InventoryFixReview5 at 3c7b071cb3: d-r2, d-r3, d-r4
fixed, no new finding, code paths re-checked (slot claim, forge corroboration, plan notice
scope, refusal before write, emptiness, redaction), 16 readiness tests pass in the
devcontainer.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-21T21:40:59+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · merge-protection.md said any other 404 is unreadable, but a classic-protection 404 means none while the branch confirms it is off

Raised against cb08cae3f9 (docs/merge-protection.md vs scripts/fr-adopt-quiet.py get(classic=True) and review_required).

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-21T21:40:59+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · merge-protection.md list no longer said every state copy must state the same facts

Raised against cb08cae3f9 (docs vs settle_slots' identical-claim rule).

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-21T21:40:59+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · merge-protection.md said any other 404 stays unreadable right before the compare no-common-ancestor hold

Raised against 2de2f5a7a6 (docs vs failure()/compare()/inspect unrelated-history hold).

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-21T21:40:59+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: merge-protection.md said any other 404 is unreadable, but a classic-protection 404 means none while the branch confirms it is off

2de2f5a7a6 states the classic-protection 404 exactly (none only if the branch confirms classic protection is off); confirmed by InventoryFixReview5.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-21T21:40:59+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: merge-protection.md list no longer said every state copy must state the same facts

2de2f5a7a6 adds "Every copy states the same facts, the next four items"; confirmed by InventoryFixReview5.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-21T21:40:59+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: merge-protection.md said any other 404 stays unreadable right before the compare no-common-ancestor hold

3c7b071cb3 moves the unrelated-history sentences before "Any other 404 stays unreadable"; confirmed by InventoryFixReview5. Pinned writing-standard checker and fr docs check pass.
