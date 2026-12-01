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
