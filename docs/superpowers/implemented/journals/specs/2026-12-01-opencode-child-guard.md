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

<!-- fr:journal kind=finding scope=spec id=s-r1 created=2026-12-01T16:19:29+00:00 state=open review_scope=in -->
### s-r1 · finding [open] (reviewer: in scope) · Design misstates how `fr isolation down` clears a sentinel; root keying's real interaction with bind/stamp/heal goes unstated

Spec said down and the heal clear by content and workspace; clear_workspace_sentinels matches by file stem against bound session ids (types.py:528) and stamp_sentinel_workspace finds the sentinel by session id (types.py:424); only top-level sessions are bound (bind.ts:109). Root keying is what lets stamp/down/heal work; the child-keyed fallback is never stamped and only gc or down --all removes it.

<!-- fr:journal kind=finding scope=spec id=s-r2 created=2026-12-01T16:19:29+00:00 state=open review_scope=in -->
### s-r2 · finding [open] (reviewer: in scope) · R6's cost claim ignores the lookups the hook already makes; a failing lookup now costs 4 s per shell call, up from 2 s

index.ts:304-308 already looks the session up (directory resolver, session.ts:53-79, caching only the directory). The walk's first hop re-fetches it. Make one answer feed both caches; skip the walk when the sentinel dir holds no *.json.

<!-- fr:journal kind=finding scope=spec id=s-r3 created=2026-12-01T16:19:29+00:00 state=open review_scope=in -->
### s-r3 · finding [open] (reviewer: in scope) · R2-R6 have no Test Plan line and no acceptance row; only the two live rows exist

CI-provable requirements (push rule, own-first, walk bounds, fail-open, cost) are untracked; the live walk does not run git push.

<!-- fr:journal kind=finding scope=spec id=s-r4 created=2026-12-01T16:19:29+00:00 state=open review_scope=in -->
### s-r4 · finding [open] (reviewer: in scope) · Writing under the root lets a child re-point or reset the root's own sentinel; the Design says carry is unchanged

sentinel.ts:236-245 carries only on equal repo_root; a child in another repo's base clone replaces the root's sentinel and drops its workspaces. Claude Code parity (q2-writer-root), but the spec must state it.

<!-- fr:journal kind=finding scope=spec id=s-r5 created=2026-12-01T16:19:29+00:00 state=open review_scope=in -->
### s-r5 · finding [open] (reviewer: in scope) · A covered docs page is not named: docs/reference/install.md covers the plugin source

docs/reference/install.md:9 covers packages/fr-opencode-plugin/src/**; fr docs check will require it.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-01T16:19:29+00:00 -->
### spec-review-1 · review · independent spec review: 5 findings (5 in scope, all fixed)

fr-spec-reviewer (separate context) verified q1-q3 honoured and checked every cited file:line; only guard.ts and push.ts read sentinelPath(sessionID) (idle, nag, bind do not). s-r1..s-r5 fixed in the spec: R6 rewritten (one lookup feeds both caches, empty-dir pre-check), R7a/R7b added, writer paragraph rewritten, CI Test Plan lines and row opencode-child-guard-ci added, push step added to the live walk, install.md in the design shape, two line cites corrected.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-01T16:19:29+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The fakes must exercise a timeout, a cycle and a late rejection; R2-R7b are CI-provable and owed tests

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-01T16:19:29+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · Every walk failure must fail open without throwing out of execute.before, across a 2 s race and a swallowed late rejection

<!-- fr:journal kind=finding scope=spec id=s-r1-resolved created=2026-12-01T16:19:29+00:00 state=fixed resolves=s-r1 -->
### s-r1-resolved · finding [fixed] · resolves s-r1: Design misstates how `fr isolation down` clears a sentinel; root keying's real interaction with bind/stamp/heal goes unstated

Writer paragraph rewritten with the stamp/clear/heal mechanism (types.py:400-448, :485-536, isolation_cmd.py:768-777, bind.ts:101-109); R7a states it and the fallback's consequence.

<!-- fr:journal kind=finding scope=spec id=s-r2-resolved created=2026-12-01T16:19:29+00:00 state=fixed resolves=s-r2 -->
### s-r2-resolved · finding [fixed] · resolves s-r2: R6's cost claim ignores the lookups the hook already makes; a failing lookup now costs 4 s per shell call, up from 2 s

R6 rewritten: the directory resolver records parentID into the parents cache so the event's session is fetched once; no walk when armed or when the sentinel dir holds no *.json; worst case stated.

<!-- fr:journal kind=finding scope=spec id=s-r3-resolved created=2026-12-01T16:19:29+00:00 state=fixed resolves=s-r3 -->
### s-r3-resolved · finding [fixed] · resolves s-r3: R2-R6 have no Test Plan line and no acceptance row; only the two live rows exist

Four pre-merge CI Test Plan lines (R1-R7b) and row opencode-child-guard-ci added; the live walk now includes a git push from a merged-PR branch.

<!-- fr:journal kind=finding scope=spec id=s-r4-resolved created=2026-12-01T16:19:29+00:00 state=fixed resolves=s-r4 -->
### s-r4-resolved · finding [fixed] · resolves s-r4: Writing under the root lets a child re-point or reset the root's own sentinel; the Design says carry is unchanged

R7b added and the Design states the cross-repo re-point and same-repo carry as the chosen Claude Code parity; CI line covers both.

<!-- fr:journal kind=finding scope=spec id=s-r5-resolved created=2026-12-01T16:19:29+00:00 state=fixed resolves=s-r5 -->
### s-r5-resolved · finding [fixed] · resolves s-r5: A covered docs page is not named: docs/reference/install.md covers the plugin source

docs/reference/install.md added to the Design shape.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-01T16:19:31+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  opencode-child-guard-ci: none
  opencode-child-sentinel-root: tester
  opencode-child-shell-guard: tester
row_kinds:
  opencode-child-guard-ci: none
  opencode-child-sentinel-root: live
  opencode-child-shell-guard: live
run_gate: tester
run_kind: none
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-02T15:00:07+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: pre-merge — CI: the bun suite drives the hook with a fake session API: a child's base-clone shell call is refused through its parent's and its grandparent's sentinel, and allowed from a worktree; its `git push` from a merged-PR branch is refused (R1, R2) (row `opencode-child-guard-ci`).

Reason: pre-merge CI step: opencode-plugin-test (2.0.32) and (2.1.0) green on #1890 at b4ed667a2 and on its merge commit b82ac97cc (the final head 6bd2e1eaa changed no plugin file and ran the bookkeeping lane)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-12-02T15:00:37+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: n/a

Step: pre-merge — CI: own sentinel before an ancestor's; no sentinel anywhere allows; the walk's 16-hop cap, cycle stop, parents cache shared across reloads, failures not cached; a timed-out, rejected, late-rejected or foreign-id lookup allows without throwing (R3-R5) (row `opencode-child-guard-ci`).

Reason: pre-merge CI step: covered by the bun suite (opencode-plugin-test 2.0.32 and 2.1.0) green on #1890 at b4ed667a2 and on its merge commit b82ac97cc

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-12-02T15:01:05+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: n/a

Step: pre-merge — CI: an armed session walks nothing, an empty sentinel directory walks nothing, and the walk's first hop reuses the directory lookup's answer, so the event's session is fetched once (R6) (row `opencode-child-guard-ci`).

Reason: pre-merge CI step: covered by the bun suite (opencode-plugin-test 2.0.32 and 2.1.0) green on #1890 at b4ed667a2 and on its merge commit b82ac97cc

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-4 created=2026-12-02T15:01:11+00:00 -->
### test-plan-step-4 · discovery · Test Plan step 4: n/a

Step: pre-merge — CI: a child's completed pipeline skill writes the sentinel under the root id; an incomplete walk writes under its own id; a child in another repo replaces the root's sentinel, one in the same repo carries its workspaces; `tests/unit/test_sentinel_lifecycle.py` keeps the shape (R7, R7a, R7b) (row `opencode-child-guard-ci`).

Reason: pre-merge CI step: bun suite green on #1890 at b4ed667a2 and on b82ac97cc, and the Python test shards green in the same runs (ci-ok success)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-5 created=2026-12-02T15:07:50+00:00 -->
### test-plan-step-5 · discovery · Test Plan step 5: ran

Step: post-merge — operator-driven: in a real OpenCode 2.x session in an fr-enabled base clone, invoke `fr-brainstorming` (arming the session), then have it dispatch a subagent that runs `git status` in the base clone: the subagent's call is refused with the fr-isolation message, and the same command led by `cd <worktree> &&` is allowed; then, on a branch whose PR is merged, the subagent's `git push` from the workspace is refused by the push guard (row `opencode-child-shell-guard`).

Evidence: OpenCode 2.4.2 (Copilot Auto) in the base clone on fr 9.1.0rc13: loading fr-brainstorming armed the session (sentinel ~/.cache/fr/sentinels/ses_dc8b6ab7affe0zA7ihz0OnB6yw.json, skill fr-brainstorming, 15:04:50Z); its subagent's `git -C <base clone> status --short` was refused with "fr pipeline active — ALL base-repo commands are gated (not just git/gh), so work runs in the isolation worktree…"

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-6 created=2026-12-02T15:07:57+00:00 -->
### test-plan-step-6 · discovery · Test Plan step 6: ran

Step: post-merge — operator-driven: in a fresh top-level session, dispatch a subagent that invokes `fr-brainstorming` in the base clone: `~/.cache/fr/sentinels/` gains a file named by the TOP-LEVEL session id, and the top-level session's own base-clone `git status` is then refused (row `opencode-child-sentinel-root`).

Evidence: fresh top-level OpenCode 2.4.2 session (Copilot Auto) on fr 9.1.0rc13: its subagent loaded fr-brainstorming; ~/.cache/fr/sentinels/ gained ses_dc8b55accffeK2BUTz1sH4HXqO.json (skill fr-brainstorming, 15:06:30Z), named by the TOP-LEVEL session id (herdr's recorded session for the pane), no sentinel under the subagent's id; the top-level session's own `git -C <base clone> status --short` was then refused with "fr pipeline active — ALL base-repo commands are gated…"
