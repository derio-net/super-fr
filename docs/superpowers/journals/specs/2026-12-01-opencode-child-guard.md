<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-opencode-child-guard

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-01T16:15:24+00:00 input=true -->
### brief · discovery · Operator brief (batch opencode-child-guard, issue super-fr#1591)

Batch `opencode-child-guard` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: OpenCode plugin: child sessions are gated by their parent's pipeline sentinel.
super-fr#1591 — Child sessions have no sentinel of their own, so the shell and push guards
never fire for them in any directory. In the OpenCode plugin the shell and push guards return
early when no sentinel exists for the session id (guard.ts:184-190, push.ts:48-53), and
sentinel.ts:209-228 writes one only for a pipeline-skill call in the session itself, so child
sessions are never gated in any directory. Note: needs a live check of the child-session claim
before design. Issue body: "guard.ts:184-190, push.ts:48-53, sentinel.ts:209-228; pre-existing,
independent of the directory." (finding s-r6 of the 2026-11-19-consumer-followups spec review).
Delivery rules: branch feat/batch-opencode-child-guard; draft PR with `Closes derio-net/super-fr#1591`
once the spec is committed; run started with --issue 1591; no member issue as a phase
tracking_issue; the wave driver owns mergeability and CI (no fr pr settle loop); never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=q1-lookup-failure created=2026-12-01T16:15:24+00:00 decided_by=operator -->
### q1-lookup-failure · decision · A failed or timed-out parent lookup fails open

Operator chose fail open (recommended) over fail closed for children — matches every other ambiguity in guard.ts/push.ts; a failed lookup is not cached (R4, R5).

<!-- fr:journal kind=decision scope=spec id=q2-writer-root created=2026-12-01T16:15:24+00:00 decided_by=operator -->
### q2-writer-root · decision · A child's pipeline skill writes the sentinel under the root session's id

Operator chose "write under the root id" over readers-only — full Claude Code parity, where a subagent shares the root's session id (R7). A walk that does not reach a root falls back to the session's own id.

<!-- fr:journal kind=decision scope=spec id=q3-verification created=2026-12-01T16:15:24+00:00 decided_by=operator -->
### q3-verification · decision · Verification: CI, plus a post-merge live walk; gate tester

Operator chose CI + post-merge live walk (recommended). Strategy none pre-merge beyond CI (bun + pytest); both rows verify live post-merge, gate tester holds the close-out until walked.

<!-- fr:journal kind=decision scope=spec id=q-round2 created=2026-12-01T16:15:24+00:00 decided_by=operator -->
### q-round2 · decision · No second question round

Round 1 was not forecast to need a second; the answers were checked against session.ts, claim.ts, sentinel.ts and the local OpenCode store and opened no new operator-owned decision.
