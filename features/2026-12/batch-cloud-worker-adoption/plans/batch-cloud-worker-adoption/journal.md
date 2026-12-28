<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption

<!-- fr:journal kind=decision scope=plan id=p1-session-bare created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-session-bare · decision · A grant records the Cloud session id without its cse_/session_ prefix (phase 1)

`grant.session_of` reads CLAUDE_CODE_REMOTE_SESSION_ID only when CLAUDE_CODE_REMOTE=true and drops
either prefix, so the request (and so the grant) names the bare id; `same_session` drops both
prefixes on each side, so the operator may type `--session cse_x` or `session_x`.

<!-- fr:journal kind=decision scope=plan id=p1-canonical-text created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-canonical-text · decision · The signature is verified over the text as received, and that text must also be canonical (phase 1)

ssh-keygen verifies the exact bytes received (a re-ordered or re-spaced text with the old signature
fails), and `Grant.parse` additionally refuses any text that is not the sorted, compact form of its own
fields, so one grant has one text. Both are tested.

<!-- fr:journal kind=decision scope=plan id=p1-drift created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-drift · decision · A detached HEAD is not branch drift; ancestry is still judged, and "cannot tell" is drift (phase 1)

As for a worktree workspace (R8 "treated as in a worktree workspace"), a detached HEAD (a rebase in
progress) is not branch drift. HEAD must still descend from the assigned revision; when fr cannot tell
(the commit is absent), that is drift with a named reason, never a pass. `up` deepens a shallow clone
once (`git fetch --unshallow`) before judging.

<!-- fr:journal kind=decision scope=plan id=p1-mode-holds created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-mode-holds · decision · marker_mode_holds answers authority and drift for a granted marker (phase 1)

No Python caller needs the shell guard's split (which keeps a drifted shell open), so
`marker.marker_mode_holds` returns `granted.held_problem` (authority, then drift) and
`valid_workspace` and `fr run start` refuse on drift through it. `grant.authority` and `grant.drift`
stay separate functions for phase 2's guards.

<!-- fr:journal kind=decision scope=plan id=p1-r14-seam created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-r14-seam · decision · The R14 refusal is granted.require_grant, called by `up` and by `fr run start` (phase 1)

`isolation_cmd._up_target` and `run.workspace.ensure_run_workspace` call it before any target is
asked to create a workspace; the `_target` and `_select_target` seams keep their one-argument shape
(existing tests monkeypatch them). It is skipped outside a Cloud session and where a preparer's
external marker adopts the checkout (R16).

<!-- fr:journal kind=decision scope=plan id=p1-signer-placement created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-signer-placement · decision · The signer reader judges the placement from the marker and the fetched switch, not outside_repo (phase 1)

`outside_repo` refuses when a state record says quiet but the marker is gone, which is exactly a
worker whose marker was deleted and whose grant should adopt it again (R12). `grant_signers._placement`
reads `stealth` from the marker and quiet/repo from the fetched switch.

<!-- fr:journal kind=discovery scope=plan id=p1-quiet-fragment created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-quiet-fragment · discovery · Under quiet the change fragment lives on `fr`, not in `.changes/` (phase 1)

scripts/check-change-fragment.py refuses a `.changes/` fragment here and asks for the feature root's
`change.yaml` on `fr`. `fr change add` pushes `fr`, a network write this step may not make, so the
fragment (bump minor) was written to features/2026-12/batch-cloud-worker-adoption/change.yaml and
committed locally on the `fr` checkout (960667a2ed), not pushed. The plan's `.changes/` file was not
kept. The check passes once `fr` is pushed.

<!-- fr:journal kind=discovery scope=plan id=p1-loopback-server created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-loopback-server · discovery · The loopback proxy form is exercised through a local git http-backend (phase 1)

tests/scenarios/fixtures/cloud-grant/git-http.py serves http://127.0.0.1:<port>/git/<owner>/<name>
with smart HTTP, so cloud-grant-adopt.sh walks the whole adoption through that origin form as well as
through a github.com-spelled origin served by a local ssh. The real Cloud proxy's shape is still
unmeasured; the live walk records it.

<!-- fr:journal kind=discovery scope=plan id=p1-gc-order created=2026-12-28T01:48:13+00:00 phase=1 -->
### p1-gc-order · discovery · The worktree gc sweep classifies a granted record before any PR lookup (phase 1)

`gc._gc_one` returns the granted verdict before `_pr_from`, so a sweep never asks a forge about a
Cloud worker's checkout; external records keep their existing order (R16), and both share `_adopted`.

<!-- fr:journal kind=finding scope=plan id=p1-docs-stale created=2026-12-28T01:48:13+00:00 phase=2 state=open review_scope=in -->
### p1-docs-stale · finding [open] (reviewer: in scope) · fr docs check reports three pages stale for this branch (phase 2)

`fr docs check --base origin/main` names docs/explainers/fr-isolation.md (phase 2 edits it),
docs/explainers/fr-audit.md (covers usage/capture.py) and docs/reference/workflow-shapes.md (covers
run/workspace.py). Phase 1's file list holds none of them; each needs an edit or a
`.docs-reviews/feat-batch-cloud-worker-adoption.yaml` stamp before deliver.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-28T01:48:13+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

grant.py was written as the closed values, the two encodings and the two-part check; the one later cleanup (repo_of over urlsplit for a bracketed loopback host) came with Task 2, and nothing was left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-28T01:48:13+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

grant_signers.py reuses trust.origin, trust.GithubRules, trust._branch, protection.branch_protection, branchrefs.run_network and space.rel; the only new code is the loopback rule and the strict line reader, with no second copy to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-28T01:48:13+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

isolation_grant_cmd.py is wiring over grant.request_for/request_text, TtyPrompt and strip_control; the request text is shared with the R14 refusal in granted.py, so there was nothing to merge

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · fr run start returns a granted checkout from its state record without checking the grant (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · R10 is bypassed when up runs from another worktree or the marker is missing or corrupt (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The signer list at the verified tip is read through local git replace refs (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A refused up leaves the rejected fr-config in the tracking ref that offline checks trust (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · Signer parsing splits on U+2028, U+0085, VT, FF and CR, so a comment can hide a live signer (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The granted record is saved before the marker, so a failed marker write leaves a trusted record (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · Offline grant checks accept any host whose URL ends in the same owner/name (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · up --grant adopts a checkout whose HEAD is detached (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · A shallow clone that holds the revision as another tip is refused without deepening (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · grant sign counts stale or non-branch refs under refs/remotes/origin as origin branches (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · Under repo or stealth placement the worker is told to request a grant that can never work (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · A granted marker naming another branch than its grant is accepted (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · A tag with the branch's name breaks adoption and skips the R14 refusal (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · A corrupt marker in status, a deeply nested grant word and a missing --repo end in tracebacks (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · The checkout field can be padded to imitate other fields at the signing prompt (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · The printed operator commands do not shell-quote the branch and session (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · GrantedTarget.up skips check_slug_free and can overwrite another branch's record (phase 1)

Raised by Phase1Reviewer2289.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · A quiet clone without origin/fr-config is told no grant can work and gets no request (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · One undecodable state record makes every up and fr run start end in a traceback (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r20 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r20 · finding [open] (reviewer: in scope) · fr run start accepts an external marker for another branch over an expired granted record (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r21 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r21 · finding [open] (reviewer: in scope) · A granted marker with no branch is reported as several branches and a valid grant cannot repair it (phase 1)

Raised by Phase1FixCheckA.

<!-- fr:journal kind=finding scope=plan id=p1-r22 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r22 · finding [open] (reviewer: in scope) · A broken or old-location quiet switch is hidden, so the worker gets a useless request or is told the repo is under 'repo' (phase 1)

Raised by Phase1FixCheckB.

<!-- fr:journal kind=finding scope=plan id=p1-r23 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r23 · finding [open] (reviewer: in scope) · An old-location quiet switch is still missed when origin/fr was not fetched or with --no-fetch, so the worker is told 'repo' or gets a useless request (phase 1)

Raised by Phase1FixCheckC.

<!-- fr:journal kind=finding scope=plan id=p1-r24 created=2026-12-28T16:24:45+00:00 phase=1 state=open review_scope=in -->
### p1-r24 · finding [open] (reviewer: in scope) · When origin has no fr-config and the new fetch of fr fails, _placement ignores the failure and reports an old-location quiet repo as 'repo' (phase 1)

Raised by Phase1FixCheckD. `_placement` in `isolation/grant_signers.py` ignores the result of the `fr` fetch and answers `repo`. Wrong advice only, when the network fails between two calls: nothing is adopted, a retry corrects it. Fix: ask `ls-remote` for both branches, and answer unknown when `fr` is listed and its fetch fails.

<!-- fr:journal kind=decision scope=plan id=p1-two-lists created=2026-12-28T16:24:45+00:00 phase=1 -->
### p1-two-lists · decision · Offline, a signer counts only when both the verified and the last fetched list name it (phase 1)

The spec's sentence "The guards read the last fetched `refs/remotes/origin/fr-config:.fr/worker-signers`" is too weak: any fetch can move that ref, so a list fr refused could be trusted offline (p1-r4). `verified` records the tip github.com confirmed in fr's own ref, `refs/fr/worker-signers`, as its last step. Offline, a signer counts only when its line is byte-equal in that list and in the last fetched one. A fetch can remove a signer at once, never add one or change its key. A missing ref, or an absent or malformed list on either side, refuses. Both refs are looked up exactly (`git show-ref --verify`), never with `rev-parse`, which falls back to a tag of the same name. Phase 2's shell guard applies this rule. This review cannot edit the spec, so this decision corrects its sentence. A process that can write the clone's own refs stays outside what a grant protects.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-28T16:24:45+00:00 phase=1 -->
### p1-review · review · Phase 1 review: 24 findings, 23 fixed and confirmed, 1 left open (phase 1)

Phase1Reviewer2289 read the phase and raised p1-r1 to p1-r17. Four fix checks by fresh reviewers followed (Phase1FixCheckA to Phase1FixCheckD); the operator allowed the fourth. They confirmed p1-r1 to p1-r23 fixed at 601336155d. p1-r24, low, was raised by the last check and is not fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: fr run start returns a granted checkout from its state record without checking the grant (phase 1)

fr run start and the workspace check require the grant to hold for a granted record. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: R10 is bypassed when up runs from another worktree or the marker is missing or corrupt (phase 1)

One helper reads the primary checkout's marker and every record; another branch is refused from anywhere in the repo. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The signer list at the verified tip is read through local git replace refs (phase 1)

The list and the ancestry are read with --no-replace-objects, regular files only. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A refused up leaves the rejected fr-config in the tracking ref that offline checks trust (phase 1)

Offline, a signer counts only when its identical line is in the list fr verified (refs/fr/worker-signers) and in the last fetched one; both refs are looked up exactly, so no tag stands in. See decision p1-two-lists. Fixed at 601336155d.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: Signer parsing splits on U+2028, U+0085, VT, FF and CR, so a comment can hide a live signer (phase 1)

The list is read as bytes and split on LF alone; CR, CRLF and other separators or control characters refuse the file. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The granted record is saved before the marker, so a failed marker write leaves a trusted record (phase 1)

The marker is written whole before the record; a failure restores what was there. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: Offline grant checks accept any host whose URL ends in the same owner/name (phase 1)

The offline check uses the same strict origin rule as up. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: up --grant adopts a checkout whose HEAD is detached (phase 1)

up refuses a detached HEAD; an adopted checkout tolerates one. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: A shallow clone that holds the revision as another tip is refused without deepening (phase 1)

A shallow clone deepens once whenever the ancestry is not proven. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: grant sign counts stale or non-branch refs under refs/remotes/origin as origin branches (phase 1)

sign fetches the origin's branches into a private namespace and tests containment there. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: Under repo or stealth placement the worker is told to request a grant that can never work (phase 1)

Where no grant can work, up and grant request give that reason and print no request. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: A granted marker naming another branch than its grant is accepted (phase 1)

The marker's branch must be the grant's. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: A tag with the branch's name breaks adoption and skips the R14 refusal (phase 1)

The branch is read from the full ref. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: A corrupt marker in status, a deeply nested grant word and a missing --repo end in tracebacks (phase 1)

Bad markers, oversized or nested grant words and a missing --repo refuse with a message. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: The checkout field can be padded to imitate other fields at the signing prompt (phase 1)

Request fields are strict and the prompt escapes what it shows. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: The printed operator commands do not shell-quote the branch and session (phase 1)

The branch and the session are shell-quoted in the printed commands. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: GrantedTarget.up skips check_slug_free and can overwrite another branch's record (phase 1)

Adoption checks that the state file is free for this branch. Fixed at 930bec3dee.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: A quiet clone without origin/fr-config is told no grant can work and gets no request (phase 1)

A missing fr-config ref is fetched; an unknown placement still prints the request. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: One undecodable state record makes every up and fr run start end in a traceback (phase 1)

An undecodable record is skipped with a warning that names a possible adoption. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r20-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r20 -->
### p1-r20-resolved · finding [fixed] · resolves p1-r20: fr run start accepts an external marker for another branch over an expired granted record (phase 1)

Only a granted marker serves a granted record. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r21-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r21 -->
### p1-r21-resolved · finding [fixed] · resolves p1-r21: A granted marker with no branch is reported as several branches and a valid grant cannot repair it (phase 1)

A marker with no usable branch is repaired by a valid grant. Fixed at 9ba6ad5857.

<!-- fr:journal kind=finding scope=plan id=p1-r22-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r22 -->
### p1-r22-resolved · finding [fixed] · resolves p1-r22: A broken or old-location quiet switch is hidden, so the worker gets a useless request or is told the repo is under 'repo' (phase 1)

A switch fr cannot read refuses with its own reason. Fixed at 8f10edfa08.

<!-- fr:journal kind=finding scope=plan id=p1-r23-resolved created=2026-12-28T16:24:45+00:00 phase=1 state=fixed resolves=p1-r23 -->
### p1-r23-resolved · finding [fixed] · resolves p1-r23: An old-location quiet switch is still missed when origin/fr was not fetched or with --no-fetch, so the worker is told 'repo' or gets a useless request (phase 1)

The fr branch is fetched when origin has no fr-config, and a local old-location switch is named under --no-fetch. Fixed at 601336155d.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-cloud-worker-adoption-0ad27bfc2b08 created=2026-12-28T16:24:46+00:00 phase=1 decided_by=operator -->
### review-rounds-feat-batch-cloud-worker-adoption-0ad27bfc2b08 · decision · the operator marks 1 open finding(s) as follow-ups (phase 1)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p1-r24

<!-- fr:journal kind=finding scope=plan id=p1-r24-resolved created=2026-12-28T16:24:46+00:00 phase=1 state=open resolves=p1-r24 out_of_scope=true answered_by=operator -->
### p1-r24-resolved · finding [out-of-scope] · resolves p1-r24: When origin has no fr-config and the new fetch of fr fails, _placement ignores the failure and reports an old-location quiet repo as 'repo' (phase 1)

A known open defect: the operator's answer to review-rounds-feat-batch-cloud-worker-adoption-0ad27bfc2b08.

<!-- fr:journal kind=decision scope=plan id=p2-shell-python-helper created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-shell-python-helper · decision · The shell guard checks a grant with git and ssh-keygen in the shell and the rest in the resolved python3 (phase 2)

`_fr_grant_check` (plugins/super-fr/hooks/lib/fr-isolation-decision.sh) runs git (refs looked
up with `show-ref --verify --hash`, lists read by commit id with `--no-replace-objects`, a
regular file only, bytes into a private `mktemp -d` directory removed by an EXIT trap) and
`ssh-keygen -Y verify` through the library's resolvers (`FR_SSH_KEYGEN_CANDIDATES` is new).
The checks git cannot answer (the grant's canonical text and fields, SHAPE read as bytes,
the two-list intersection, the namespace, life, session, origin rule, checkout, linked,
branch drift) run in the resolved python3 with `-I`, ported from grant.py and
grant_signers.py with the same messages. With only jq resolvable the case refuses, named:
a Cloud worker always has python3, and one engine keeps the table's answers equal.

<!-- fr:journal kind=decision scope=plan id=p2-held-split created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-held-split · decision · granted.held answers (authority, drift); held_problem composes it unchanged (phase 2)

Phase 1 code changed without a behaviour change: `granted.held_problem` became
`held(...) -> (authority, drift)` plus a two-line `held_problem`, so the shared table's
Python engine reads the same split the shell guard makes (drift judged only once the grant
gives authority). All phase 1 test files pass unedited.

<!-- fr:journal kind=decision scope=plan id=p2-switch-off-on-load created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-switch-off-on-load · decision · The library unsets FR_GRANTS_ACCEPTED and sets it to 0 when it loads; only the two Claude Code entry scripts set it to 1 (phase 2)

`unset` drops an exported value, so no environment can turn grants on: the table runs every
case through the library as Hermes loads it with `FR_GRANTS_ACCEPTED=1` in its environment,
and the Hermes entry scripts refuse end to end (tests/unit/test_hooks_granted.py). OpenCode
and omp go through marker.ts, which refuses the mode, held by the table in
decision-cases.test.ts. The refusal names the reason via the new
`fr_isolation_grant_reason`, which both Claude Code guards add to their deny.

<!-- fr:journal kind=decision scope=plan id=p2-preflight-tmp created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-preflight-tmp · decision · Every command of the Cloud preflight leads with `cd /tmp` or is an fr command the guard allows (phase 2)

The skill arms the shell guard before the preflight runs, so `~/.local/bin/fr --version`,
the `export PATH`, the doctor (`cd /tmp && fr cloud doctor --repo <checkout>`) and the
setup script (saved to /tmp/fr-cloud-setup.sh, run with `cd /tmp && bash
fr-cloud-setup.sh`) all lead with `cd /tmp`; `<checkout>` is the session's working
directory, which the worker fills in. A test feeds each command span of the preflight to
the real guard with a live sentinel. needs_action sentences sit on their own lines so the
commands are never inside one.

<!-- fr:journal kind=discovery scope=plan id=p2-run-start-other-origin created=2026-12-28T17:01:03+00:00 phase=2 -->
### p2-run-start-other-origin · discovery · fr run start fetches the switch before it judges a grant, so an origin naming another repo fails at the fetch first (phase 2)

In cloud-grant-refuse.sh a checkout whose origin is set to another repo refuses `fr run
start` with "origin is unreachable" (the fixture serves no such repo) before the grant is
read; the scenario runs that case with `--no-fetch`, where the refusal names "for repo".
Both refuse; only the reason differs with the network.

<!-- fr:journal kind=finding scope=plan id=p2-guard-cost created=2026-12-28T17:01:03+00:00 phase=2 state=open review_scope=in -->
### p2-guard-cost · finding [open] (reviewer: in scope) · Every guarded call in a granted checkout repeats the whole offline grant check (phase 2)

The edit guard checks the grant twice per allowed edit (drift, then validity) and the shell
guard once per Bash call during a pipeline: about ten git calls, one python3 and one
ssh-keygen each. Its cost was not measured, here or in a Cloud container; a cache
keyed on the marker, both ref tips and HEAD would cut it, at the price of a second place
that decides.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-28T17:01:03+00:00 phase=2 lens=security step=implement-phase -->
### lens-security-1 · lens · the shell guard gains a write-authority path (signature, signer lists, origin rule) that must match Python exactly (phase 2)

<!-- fr:journal kind=finding scope=plan id=p1-docs-stale-resolved created=2026-12-28T17:01:03+00:00 phase=2 state=fixed resolves=p1-docs-stale -->
### p1-docs-stale-resolved · finding [fixed] · resolves p1-docs-stale: fr docs check reports three pages stale for this branch (phase 2)

docs/explainers/fr-isolation.md is edited (the granted mode, its checks and drift);
docs/explainers/fr-audit.md and docs/reference/workflow-shapes.md still hold and are stamped
in .docs-reviews/feat-batch-cloud-worker-adoption.yaml, with fr-triage, fr-wave-driver,
herdr-control-sessions, omp and the explainer index that phase 2 reached too.
`fr docs check --base origin/main` passes (39 pages current).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-28T17:01:03+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

The granted case is one subshell check in the library plus a python3 helper for the checks git does not answer; the only Python change is granted.held, the (authority, drift) split held_problem now composes, so the table drives the split the shell makes. The shell's copy of the grant and SHAPE rules is deliberate: a hook cannot import fr, and the shared table holds the two together.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-28T17:01:03+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

doctor --repo reuses cloud.repo_root_of, the brief's new lines sit in the existing preflight list, the setup script gained one line: nothing duplicated to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-28T17:01:03+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

cloud-grant-refuse.sh reuses phase 1's _grant_fixture.sh, cloud-grant-live.sh follows herdr-opencode-live.sh's contract, and the rest is prose and mirrors regenerated by the sync scripts.
