<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-push-settings-gate

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-01T16:27:08+00:00 input=true -->
### brief · discovery · Operator brief: batch push-settings-gate (#1770, #1769)

/fr-goal batch push-settings-gate. Batch `push-settings-gate` of derio-net/super-fr: 2 issues, delivered as ONE pull request.
Batch title: Every product-repo writer reads git.push and git.pr, placement move first.
#1770: fr placement move pushes product-side branches to a stealth target without reading git.push, the setting the S2 a-la-carte work introduced.
#1769: Other product-repo writers (batch publish/create_pr, debt create_pr, the ops gate push) never consult git.push/git.pr. Each needs an operator --yes, so lower risk than #1770.
Why together: Tier 2: S2's git.push setting is ignored by placement move (#1770) and four other writers (#1769).
Delivery rules: branch feat/batch-push-settings-gate; draft PR once the spec is committed, closing both issues; no member issue as a phase tracking_issue; no fr pr settle loop; never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=d0-operator-direction created=2026-12-01T16:27:08+00:00 decided_by=operator -->
### d0-operator-direction · decision · Stealth never pushes without interactive approval; quiet stays autonomous

Operator, before the question round: "stealth mode should actually never push without interactive approval and, if the fr files are in another repo, I would presume that ci shouldn't be an issue at all. But quiet mode could be something I see myself using for normal repos that just want to keep the super-fr churn (e.g. closeouts) out of the main branches ... So autonomy there can be tolerated, even encouraged."
Applied: every product writer honours git.push/git.pr (stealth forces ask); quiet defaults to auto and its own fr/fr-config branches are never gated.

<!-- fr:journal kind=decision scope=spec id=q1-approval-mechanism created=2026-12-01T16:27:08+00:00 decided_by=operator -->
### q1-approval-mechanism · decision · Run-less writers ask on the terminal (/dev/tty); no terminal refuses

Answer: Terminal prompt (Recommended). fr asks on /dev/tty naming each write; an agent's piped input cannot answer; with no terminal it refuses and names the command. (R1, R2)

<!-- fr:journal kind=decision scope=spec id=q2-move-policy created=2026-12-01T16:27:08+00:00 decided_by=operator -->
### q2-move-policy · decision · placement move reads settings once at start; stealth at either end asks

Answer: Start + stealth asks (Recommended). (R3)

<!-- fr:journal kind=decision scope=spec id=q3-debt-in-ci created=2026-12-01T16:27:08+00:00 decided_by=operator -->
### q3-debt-in-ci · decision · Debt sweep under ask with no terminal skips with a notice, exit 0

Answer: Skip with notice (Recommended). (R5)

<!-- fr:journal kind=decision scope=spec id=q4-scope created=2026-12-01T16:27:08+00:00 decided_by=operator -->
### q4-scope · decision · Gate the five writers and require a git-policy posture for every write site

Answer: Five + tripwire posture (Recommended). (R7)

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-12-01T16:27:08+00:00 decided_by=operator -->
### q5-verification · decision · Verification candidate, gate developer

Answer: candidate, gate developer (Recommended). Recorded in the spec's ## Verification.

<!-- fr:journal kind=finding scope=spec id=s-r1-1 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-1 · finding [open] (reviewer: in scope) · R7's per-site posture can't describe push_product_branch, which three kinds of caller share

push_product_branch is reached from fr push (run-ask), placement move and migrate-branch; the ops Gate.publish/push_branch/archive_and_publish are shared by the ops and tester gates; push_cmd itself has no scanner site.

<!-- fr:journal kind=finding scope=spec id=s-r1-2 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-2 · finding [open] (reviewer: in scope) · fr placement migrate-branch pushes product branches outside a run and the spec never names it

placement/drift.py:348, :509 push_product_branch; never reads git.push.

<!-- fr:journal kind=finding scope=spec id=s-r1-3 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-3 · finding [open] (reviewer: in scope) · fr tester gate pushes the ops branch and opens the housekeeping PR, but R6/R8 name only fr ops gate

commands/tester_cmd.py:38, tester/gate.py:473, :482 share the ops gate's publish path.

<!-- fr:journal kind=finding scope=spec id=s-r1-4 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-4 · finding [open] (reviewer: in scope) · The ops gate pushes once per stage from stage 3 on; R6 and §E don't say when the question is asked

ops/gate.py:701-721 publishes every stage >= 3, again after a refresh merge and before the housekeeping PR.

<!-- fr:journal kind=finding scope=spec id=s-r1-5 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-5 · finding [open] (reviewer: in scope) · The configuration-change PR already reads git.pr through require_approval, but the spec calls it exempt and says only two writers read the settings

config/change.py:240 _approve calls require_approval; its PR site is _forge_open_pr (:89).

<!-- fr:journal kind=finding scope=spec id=s-r1-6 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-6 · finding [open] (reviewer: in scope) · The exemption reason for the queue and close-out sites is false, so stealth can still land on its target unattended (d0)

push-ask-with-driven-triage reads only post_merge, export, version, post_merge_restart (settings/check.py:49); queue is not a driven key and the driver never reads the settings.

<!-- fr:journal kind=finding scope=spec id=s-r1-7 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-7 · finding [open] (reviewer: in scope) · R8's docs target doesn't exist; the pages that describe git.push/git.pr are not named

01-fr-goal.md (Asking before a push or a pull request) and fr-debugging.md (stealth paragraph) describe it; no page covers settings/model.py.

<!-- fr:journal kind=finding scope=spec id=s-r1-8 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-8 · finding [open] (reviewer: in scope) · Background says 'Five other writers' but its table lists four

The count, table and requirements disagree.

<!-- fr:journal kind=finding scope=spec id=s-r1-9 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-9 · finding [open] (reviewer: in scope) · R8 has no acceptance row and no Verification line

The help-text requirement was covered by no row.

<!-- fr:journal kind=finding scope=spec id=s-r1-10 created=2026-12-01T16:35:14+00:00 state=open review_scope=in -->
### s-r1-10 · finding [open] (reviewer: in scope) · Citation slips: move.py:885/:1335 call _push_branch, not _push_product; require_approval is at push_cmd.py:238 and pr_cmd.py:164

_push_product is reached only through _push_branch (move.py:285-291), which also pushes quiet's branches.

<!-- fr:journal kind=finding scope=spec id=s-r1-11 created=2026-12-01T16:35:14+00:00 state=open review_scope=out -->
### s-r1-11 · finding [open] (reviewer: out of scope) · batch adopt's remote branch delete (and close/comment) on the product repo sits outside git.push/git.pr

triage/batch_adopt.py:368-390: forge writes that are neither a push nor a PR creation.

<!-- fr:journal kind=review scope=spec id=spec-review-r1 created=2026-12-01T16:35:14+00:00 -->
### spec-review-r1 · review · independent spec review: 11 findings (10 in, 1 out)

fr-spec-reviewer checked the spec against decisions d0 and q1-q5, every remote write site (tripwire push sites and every create_pr/pr_create caller), and its own consistency with the acceptance fragment. In scope s-r1-1..s-r1-10, all fixed in the spec and rows; out of scope s-r1-11.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-01T16:35:14+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · The change exists to stop unapproved writes to a stealth target; its exemptions and shared pushers are where that guarantee could leak

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-01T16:35:14+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The posture tripwire and fake-prompt unit tests are the main proof; they must fail on a mis-postured or bypassing caller

<!-- fr:journal kind=finding scope=spec id=s-r1-1-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-1 -->
### s-r1-1-resolved · finding [fixed] · resolves s-r1-1: R7's per-site posture can't describe push_product_branch, which three kinds of caller share

R9 and Design §G: the registry is keyed by scanner sites and PR callers; a shared posture lists each caller with its own posture, and the tripwire checks the caller set against the syntax tree.

<!-- fr:journal kind=finding scope=spec id=s-r1-2-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-2 -->
### s-r1-2-resolved · finding [fixed] · resolves s-r1-2: fr placement migrate-branch pushes product branches outside a run and the spec never names it

migrate-branch added to the Background table, R4 and Design §B.

<!-- fr:journal kind=finding scope=spec id=s-r1-3-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-3 -->
### s-r1-3-resolved · finding [fixed] · resolves s-r1-3: fr tester gate pushes the ops branch and opens the housekeeping PR, but R6/R8 name only fr ops gate

fr tester gate named in the table, R7, §E, §H, the shape and the terminal-writers row.

<!-- fr:journal kind=finding scope=spec id=s-r1-4-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-4 -->
### s-r1-4-resolved · finding [fixed] · resolves s-r1-4: The ops gate pushes once per stage from stage 3 on; R6 and §E don't say when the question is asked

R1 and R7: one question per invocation at its first gated write, covering the rest of the invocation; §E names when.

<!-- fr:journal kind=finding scope=spec id=s-r1-5-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-5 -->
### s-r1-5-resolved · finding [fixed] · resolves s-r1-5: The configuration-change PR already reads git.pr through require_approval, but the spec calls it exempt and says only two writers read the settings

Background now says three writers read the settings; §G declares _forge_open_pr run-ask and open_change's push exempt.

<!-- fr:journal kind=finding scope=spec id=s-r1-6-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-6 -->
### s-r1-6-resolved · finding [fixed] · resolves s-r1-6: The exemption reason for the queue and close-out sites is false, so stealth can still land on its target unattended (d0)

New R8 and §F: the driver and batch merge write nothing to a repo under ask (repo held, rest proceeds), and DRIVEN_TRIAGE_KEYS gains queue; the operator-typed closeout verb is terminal-ask (R5). New row push-gate-driver-held.

<!-- fr:journal kind=finding scope=spec id=s-r1-7-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-7 -->
### s-r1-7-resolved · finding [fixed] · resolves s-r1-7: R8's docs target doesn't exist; the pages that describe git.push/git.pr are not named

R10 and §H name 01-fr-goal.md and fr-debugging.md; the shape lists them.

<!-- fr:journal kind=finding scope=spec id=s-r1-8-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-8 -->
### s-r1-8-resolved · finding [fixed] · resolves s-r1-8: Background says 'Five other writers' but its table lists four

The Background table lists seven run-less writers and R3-R7 gate all seven.

<!-- fr:journal kind=finding scope=spec id=s-r1-9-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-9 -->
### s-r1-9-resolved · finding [fixed] · resolves s-r1-9: R8 has no acceptance row and no Verification line

R10 is an origin of push-gate-terminal-writers, whose Verification line now names the help text.

<!-- fr:journal kind=finding scope=spec id=s-r1-10-resolved created=2026-12-01T16:35:14+00:00 state=fixed resolves=s-r1-10 -->
### s-r1-10-resolved · finding [fixed] · resolves s-r1-10: Citation slips: move.py:885/:1335 call _push_branch, not _push_product; require_approval is at push_cmd.py:238 and pr_cmd.py:164

Citations corrected: _push_product reached only through _push_branch; require_approval at push_cmd.py:238, pr_cmd.py:164.

<!-- fr:journal kind=finding scope=spec id=s-r1-11-resolved created=2026-12-01T16:35:14+00:00 state=open resolves=s-r1-11 out_of_scope=true -->
### s-r1-11-resolved · finding [out-of-scope] · resolves s-r1-11: batch adopt's remote branch delete (and close/comment) on the product repo sits outside git.push/git.pr

Branch deletes, PR comments and closes are forge writes git.push/git.pr do not govern; this change did not add them. Listed in the spec's Out of scope.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-01T16:35:16+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  push-gate-driver-held: none
  push-gate-placement-move: developer
  push-gate-site-postures: none
  push-gate-terminal-writers: none
row_kinds:
  push-gate-driver-held: none
  push-gate-placement-move: candidate
  push-gate-site-postures: none
  push-gate-terminal-writers: none
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-push-settings-gate-p2 created=2026-12-01T16:38:24+00:00 -->
### phase-split-2026-11-30-push-settings-gate-p2 · decision · ask: #1769's other run-less writers, help text and docs (R5-R7, R10) are reviewable apart from the gate and #1770's placement writers

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-push-settings-gate-p3 created=2026-12-01T16:38:27+00:00 -->
### phase-split-2026-11-30-push-settings-gate-p3 · decision · ask: the unattended driver rule (R8) and the posture registry (R9), last because the registry must name every site the earlier phases touched

<!-- fr:journal kind=finding scope=spec id=s-r1-11-resolved-2 created=2026-12-01T20:56:44+00:00 state=open resolves=s-r1-11 tracked_by=https://github.com/derio-net/super-fr/issues/1898 -->
### s-r1-11-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1898] · resolves s-r1-11: batch adopt's remote branch delete (and close/comment) on the product repo sits outside git.push/git.pr

Filed at deliver as https://github.com/derio-net/super-fr/issues/1898.
