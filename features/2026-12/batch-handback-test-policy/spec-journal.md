<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-handback-test-policy

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-31T16:41:38+00:00 input=true -->
### operator-brief · discovery · Batch handback-test-policy: super-fr#2391

Queue handbacks must honor tests: ci and the bounded fast tier instead of requesting the full local suite.
The queue conflict and carry briefs request the suite regardless of tests: ci. After the two-line conflict on
#2384 the worker began a full local run beside a broad triage run, then stopped both under high host load.
Apply the established verification policy to recovery briefs, including the bounded fast tier where configured.
Keep CI as the full-suite evidence here and retain local-suite behavior where required. Align conflict, carry,
reissue and any related recovery guidance with the effective per-repo test policy. Respect CI-only suite evidence
and bounded fast tier; do not broaden local work or weaken gates. Use disposable fixtures, targeted tests and the
configured fast tier, not a local full suite or live wave. Independent of #2354 and #2366. Leave the PR draft,
do not approve or merge.

Issue, expected behavior: use the target repository's effective verification policy in every recovery brief,
including early conflicts, queue ejections, reissues, carry recovery and any red-check handback that asks for
tests; no second resolver, no hard-coded pytest flags. Under tests: ci, targeted local checks and the configured
bounded fast tier when present, with the correct base resolved; without a tier, invent none and do not fall back
to an unbounded suite. Leave full-suite evidence to CI on the revised head; a local advisory pass is never delivery
or landing evidence. Keep local-suite behavior where required. Preserve refusal semantics for unreadable policy or
an unresolved base, per-repo isolation, merge targets, safe push instructions, review renewal, approval and queue
gates. Exercise the rendered instructions in disposable tests: CI plus a tier, CI without one, local policy,
distinct repos, conflict and carry paths; check operator-facing guidance for conflicting instructions.

<!-- fr:journal kind=decision scope=spec id=q1-briefs created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q1-briefs · decision · Conflict, carry and red-CI briefs carry the policy

Round 1, question 1: conflict (reissue and early conflict included), carry and red CI. The archive-conflict brief stays as it is.

<!-- fr:journal kind=decision scope=spec id=q2-unread created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q2-unread · decision · An unread policy holds the hand-back

Round 1, question 2: send nothing, record nothing, say why once, retry on the next pass.

<!-- fr:journal kind=decision scope=spec id=q3-shared-line created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q3-shared-line · decision · Under tests: ci the shared line names the newer PR run first

Round 1, question 3: a local full-suite log only if the forge keeps reporting the old base. deliver's rules do not change.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2026-12-31T16:41:38+00:00 decided_by=operator -->
### q4-verification · decision · Verified by a candidate scenario, gate reviewer

Round 1, question 4: a disposable scenario runs the installed fr's driver against a fake forge and session and reads the text it sends. Nothing to walk after the merge.
