<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-release-fragment-pin

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-27T07:57:50+00:00 input=true -->
### operator-brief · discovery · The brief of batch release-fragment-pin

batch release-fragment-pin

Batch `release-fragment-pin` of derio-net/super-fr: 1 issue, delivered as ONE pull request.

Batch title: A release uses the fragment that was reviewed

super-fr#1971: fr is unprotected: a person with write access can change another PR's fragment on
fr after review, or forge a commit dated before the merge; closing it fully needs fr protected or
a signed record (a spec-level decision). Mitigations in place: the fork check, R54 shows bump and
summary in the PR body, and the release reads the fragment as of the PR's merge time.
Fragment branch and fork checks in `scripts/changes.py` do not attest the reviewed content. A
writer on unprotected fr can change the input to a release. Bind the release to what was reviewed;
distinct from deletion protection in #2006.
Note: Merged #2086 specifies a protected review pin. Keep open for train and tag enforcement.

Why these belong together: PR 5 of the plan. The release and its check choose the fragment by the
forge push log, with the reader of #1954, never by committer dates; an approval also stores the
fragment's digest and a later change voids it like a diff change. Check first that the workflow
token can read the push log; if it cannot, the driver records the commit and the check verifies
what it can. The design is decided: read the operator decisions of 2026-12-22 in the last comments
of each issue and do not reopen them. Its line numbers are from v11.1.0, so confirm each defect on
main first; one that is gone gets evidence, not code. Fix small findings in this PR instead of
filing them. Ask the operator only for a real product decision, in one round, after the finding is
on record. pytest -n 4 at most, one run at a time; CI is the suite evidence. New sessions on Opus
only. Change no login, token, role or ruleset. Leave the PR draft; never approve or merge.

Issue comment, 2026-12-22 (operator decision): the release reads a fragment as `fr` stood at the
merge, using the push times that the forge records, not committer dates. An approval also stores
the digest of the fragment, and a later change voids it like a diff change. The protected review
record specified in #2086 is not planned. `fr` can no longer be rewritten (its ruleset), which
this relies on.

<!-- fr:journal kind=discovery scope=spec id=defects-confirmed-on-main created=2026-12-27T07:57:50+00:00 -->
### defects-confirmed-on-main · discovery · Both defects are on main at 401ccd7c5

`changes._commit_before` runs `git rev-list -1 --first-parent --before=<mergedAt>`, which compares
committer dates. `changes.load_released` uses it, and both `release_program.pending_fragments` and
`release_check.expected_version` call that. `last_change`/`is_fresh` read `%cI` too.
`ApprovalEvent` holds `head` and `patch_id` only; nothing in `fr.triage.approval` reads a fragment.

<!-- fr:journal kind=discovery scope=spec id=workflow-token-reads-the-push-log created=2026-12-27T07:57:50+00:00 -->
### workflow-token-reads-the-push-log · discovery · The release check's token can read the push log

Read on 2026-12-27: `GET /repos/derio-net/super-fr/activity?ref=refs/heads/fr` answers 200 with no
credential at all, because the repository is public, so the workflow's token can read it. The
`check` job also holds `contents: write`; GitHub asks `contents: read` for this route. So the
check places the fragments itself, and the driver need not record commits for it. The read with the
workflow's own token was not tried.

<!-- fr:journal kind=decision scope=spec id=a-driver-one-release-behind created=2026-12-27T07:57:50+00:00 -->
### a-driver-one-release-behind · decision · The program accepts facts that name no commit

The release program runs from main's tip with facts from the installed driver, which is one
release behind when this lands. Refusing facts without `frCommit` could stop the release that
brings the new driver. The program reads at `fr_sha` then; the check places every PR itself.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-27T07:57:50+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change decides what a release may contain and when an approval stops counting

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-27T07:57:50+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · A read that fails must hold with a reason, never void, approve or drop a fragment

<!-- fr:journal kind=decision scope=spec id=gate-no-questions-brainstorm created=2026-12-27T07:58:28+00:00 -->
### gate-no-questions-brainstorm · decision · Operator gate `brainstorm` cleared without asking

The operator answered the product questions on super-fr#1971 on 2026-12-22 (push times, not committer dates; the approval stores the digest; the protected record is not planned), and the brief says not to reopen them and to ask only for a real product decision. Exploring the code raised none. Verification follows the sibling delivery of super-fr#1954: sandbox repositories and CI, no step after the merge.

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-release-fragment-pin--fragment-pin-p1 created=2026-12-27T08:00:57+00:00 -->
### tier-2026-12-batch-release-fragment-pin--fragment-pin-p1 · decision · tier: the phase changes the approval gate and the check before a release tag, which every landing relies on

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The approval digest can miss the file the release actually reads (old-layout path, a different claim reader)

check: codebase
target: spec
evidence: spec §The digest ("Files are read through the placement's view, never by a path built here"; "every one of their digests"); scripts/changes.py:334-340 (fragment_path_at prefers the old-layout path fr_fragment_path, changes.py:213); changes.py:219-240 (feature_claim, "its own small reader") and changes.py:264 (_MAX_FEATURE_FILE caps a feature.yaml at 256 KiB, a larger one claims nothing)
scope: the digest is new in this change, and the release's own rule decides what it must cover
The release picks the file with changes.fragment_path_at, which takes `features/<fid>/changes/<fid>.yaml` first and only then the clean-layout features that changes.py's own claim reader says name the head. The spec defines the digest over "every feature that names the head", read through fr's view. That rule says nothing of the old-layout file, and fr's strict loader can accept or refuse a feature.yaml that changes.py treats the other way. So a writer who adds an old-layout file after the approval, or a feature.yaml that only one of the two readers accepts, changes what the release reads and voids nothing. Define the digest as covering every path the release's rule could choose: the old-layout path plus each clean feature that changes' rule takes as claiming the head. Pin this with a table test that runs both readers over the same trees.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · A fragment void at an unchanged head is recorded as an ended label, and its comment is deduplicated away

check: codebase
target: spec
evidence: spec R7 and §The digest ("Void gains the reason, so the comment, the output and the board say …"); approval.py:416-423 (a void records head=was, voided_at=head); approval.py:487-497 (ended_by_label treats voided_at == head as "label removed"); readiness.py:257-271 (_voided_sha then returns None); views.py:479-489 ("approval ended (label removed)"); approval.py:677-683 (void_comment posts one comment per head, and its text says "Review the new head")
scope: the new void cause is what breaks this rule; nothing in the spec handles it
When the fragment changes but the diff does not, the void event's head and voided_at are the same commit. Every reader then takes it for an approval the operator ended by removing the label: the board says "label removed", and readiness reports no void. The void comment is keyed by head alone. A second void at the same head (after an earlier diff void, or after a re-label) posts nothing, and the one that does post tells the reviewer to review a new head. Record the cause on the void event so it can be told apart from an end, teach ended_by_label, readiness and views to read it, and key the void marker by head and cause. Add tests for each.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A push log that does not reach the oldest merge since the last final blocks every release and the train for good

check: consistency
target: spec
evidence: spec R2 ("it does not reach back … the release is not made and the check does not tag") and §Where fr stood ("A place that cannot be told is a ReleaseProgramError: no slot is built"); ghclient.py:110 (ACTIVITY_PAGE_CAP = 30) and :173; real_ghclient.py:282 (PER_PAGE = 100); release_facts.py:114-215 (merged = every landing since the last final)
scope: the refusal is new, and so is the dependence on a log this deep
`fr` takes a push from every writer and every run, and the log is followed for at most 30 pages of 100 moves. Once the merges since the last final are older than that, every placement refuses. No slot is built and the check never tags, so the last final never moves and the condition never clears. The spec names no way out. It should bound how far back the log must reach: for example, place each PR once and carry the placements a release commit (rc included) already recorded, so later releases only need the log back to the last recorded release. Or it should name the operator's escape and test the case.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The driver and the check can place the previous merge differently (exact vs not), and the check's file carries no earlier PRs

check: consistency
target: spec
evidence: spec §Where fr stood ("release_forge reads the pages … back to the oldest merge it needs, writes them with the PRs to a file"); plan P1.T2.S1 ("The log is read no further back than the PRs need") and P1.T2.S3 ("stops once it is past the oldest merge it needs or at the page cap"); release_check.py:375-376 and release_forge.py:692-714 (merged_from_head, the earlier merges from each head); release_facts.py:195-212 (the driver's earlier read)
scope: R5's "same code" promise is new to this change and breaks here for an honest history
The driver's PushLog is lazy: it reads as far back as place() asks, previous merges included, up to the creation or the cap. The check's script decides on its own where to stop paging before it replays the pages. If the script's stop does not count the previous merges, it records exact:false (and an older "oldest" commit) where the driver recorded exact:true. A fragment changed between the previous merge and the check's oldest page is then fresh for the driver and refused for the check, so an honest release is never tagged. The spec also lists no earlier-PR list in the --from-json file, though place(prs, earlier, …) needs one. Say that the check pages back to the oldest previous merge with the same stop rule the driver uses, carry `earlier` in the file, and add a test where the two agree on a history whose previous merge lies past the first pages.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · A fragment changed between a slot's build and its landing push is read by every later release since the last final

check: consistency
target: spec
evidence: spec R11 and §What stays open ("the release then reads the one at its own recorded commit"); release_forge.py:619-621 (gh#2217: the forge dates a train's merges when its push lands, after the release commit built on them); queue_release.py:103-119 (slot PRs stamped mergedAt = the build time); release_facts.py:203-208 (later passes take the forge's mergedAt)
scope: R1 and R11 are this change's rules; the gap sits between them
R11 checks the digest at the slot's fr_sha, and that slot's own release reads there. But every later release since the last final places the same PR at before(forge mergedAt), which is the landing push, later than the build. That placement is not capped by the slot's fr_sha. So an edit pushed in between goes, unreviewed, into the following final, and the rc and the final read different fragments for the same PR. "What stays open" says otherwise. Place a PR that a train slot landed at the fr-commit that slot's release commit recorded (it is in that commit's trailers), or cap at it, and test an rc followed by a final with an edit in between.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Pinning an old approval to the current digest accepts any change made before the upgrade

check: decisions
target: spec
evidence: operator-brief ("an approval also stores the digest of the fragment, and a later change voids it"); spec R10; approval.py:362-374 (p1-r8 pins the patch-id the head reads now)
scope: R10 is new; unsure whether the operator accepts this migration window, so tagged in
The patch-id precedent pins what `reaches` already vouched for. Nothing vouched for the fragment between the old approval and the first pass that pins it, so R10 silently accepts a change the operator's decision says should void. Pin to the digest at the approval's own time where the push log reaches (FragmentReader.at), and void when that differs from now. Where the log does not reach, hold or refuse with the remove-and-re-add remedy. Otherwise state the accepted window in §What stays open.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The one-release-behind facts path has no stated freshness rule and no way out when the check disagrees

check: decisions
target: spec
evidence: decision a-driver-one-release-behind; spec §Reading the fragment ("The program then reads at fr_sha, with no date"; "_commit_before goes, and so does the earlier reader"); release_program.py:26-32 (old facts carry `earlier`, no frCommit/frPrevious)
scope: the compatibility path is introduced by this change
With the `earlier` reader gone and no frPrevious in the facts, the spec does not say whether an old-facts release tests freshness at all. Reading every PR at fr_sha also counts a reused head's old fragment twice and picks up edits made after the merge. The check, which places every PR, then gives a different number for honest histories (a reused head, two features of one head, an edit after the merge), and the release is not tagged. The driver that sends old facts is installed from a release, so this can repeat until someone upgrades it by hand. Say what freshness the old-facts path applies, name the operator's way out (for example, install the driver from main), and test that path end to end.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · "Refused" for a stale or unplaceable-previous fragment is ambiguous: a blocked release, or a PR silently dropped

check: consistency
target: spec
evidence: spec R3 ("one that was not is refused, never guessed"); plan P1.T3.S1 ("an inexact previous merge refuses an unchanged fragment"); changes.py:505-507 (a stale fragment goes to `missing`); release_program.py:365 and release_check.py:300 (`missing` is discarded)
scope: R3 adds a new refusal and does not say what it does
Today a stale fragment makes the PR contribute nothing, and both callers throw the reason away. If R3's refusal blocks the release, it can never clear: a fragment cannot be changed after the merge. If it drops the PR, an honest PR's bump and notes vanish with nobody told. Choose one and say how it is surfaced (the program's `why`, the check's verdict). Test that choice.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R4 picks by the fragment changed last, but the Design picks by any file of the feature

check: consistency
target: spec
evidence: spec R4 ("the fragment that a commit changed last") vs §Reading the fragment ("the newest commit that touched one of their files"); changes.py:328-331 (today: last change of change.yaml only)
scope: the rule is rewritten in this change
If any file counts (a journal, a spec), a push that touches only another feature of the same head changes which fragment the release reads. The digest covers change.yaml only, so nothing is voided, and the freshness test then usually drops the PR's fragment. Make the Design say change.yaml, as R4 does.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The quiet fragment check is skipped whenever the reader is absent, and the wrapper drops unknown attributes

check: codebase
target: spec
evidence: spec §The digest ("hangs it on the patch-id reader, as clean_since is … Under `repo` there is none"); wave_driver_reads.py:124-132 (_NotedPatchIds forwards clean_since by name only); approval.py:278-283 (a missing clean_since means no check at all)
scope: the new reader's failure mode is this change's
If "no reader" means `repo`, then under quiet any path that builds or wraps a patch-id reader without the new attribute skips the fragment check without a word. The precedent for that is clean_since, which the wrapper has to forward by hand. Make an absent reader under quiet an unread fragment (Held, per R9), not "no check", and say so. Add a quiet test through the driver's wrapped reader.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R11 does not say what happens to a slot whose fragment cannot be read, or whose approval holds no digest yet

check: consistency
target: spec
evidence: spec R9, R10, R11; plan P1.T4.S3 tests only "a slot whose fragment at fr_sha differs"
scope: R11 is new and leaves two of its own inputs undefined
R9 says an unread fragment holds an approval, and R10 leaves old approvals without a digest until a pass pins them. R11 only defines "another fragment". Say what an unread fragment at fr_sha, or an approval with no digest, does to a slot (not built, and the reason given), and test both.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The design shape leaves out modules the design and plan change

check: consistency
target: spec
evidence: spec §Design shape vs plan P1.T3.S4 (triage/queue_release.py, slot_facts passes frCommit and frPrevious), P1.T4.S4 (triage/queue_exec.py; "the board's and the views' words for a void", which are triage/views.py:479-489 and readiness.py:257), P1.T3.S2 (scripts/check-change-fragment.py is told it alone keeps last_change and is_fresh)
scope: the shape is this spec's own picture
The tree omits queue_release.py, queue_exec.py, views.py and readiness.py, and check-change-fragment.py, though the Design or the plan changes each of them. Add them so the picture matches the change.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Plan tasks 1-3 have no refactor step and give no reason for skipping it

check: plan
target: plan
evidence: plan 01.yaml P1.T1 (S1 RED, S2 GREEN), P1.T2 (S1-S4), P1.T3 (S1-S4); only P1.T4.S5 is a REFACTOR
scope: the plan's TDD shape is this change's
The one agentic phase must run red → green → refactor, or say why there is no refactor. Tasks 1-3 do neither. Add a refactor step to each, or a one-line reason.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-27T08:16:05+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The plan's file list lacks README.md, and no step names the scenario that calls load_released

check: plan
target: plan
evidence: plan P1.T2.S4 ("Regenerate docs/reference/cli.md and README.md"), but phase.files has docs/** and AGENTS.md and no README.md; tests/scenarios/fr-branch-release-fragments.sh:61,65,76 call changes.load_released, whose `earlier` and date contract changes
scope: plan coverage for this change
The executor is told to write a file its own scope does not list. The shell scenario that pins today's merge-time reads is not named in P1.T3.S1, so it breaks or keeps pinning the old rule. Add README.md to files, and name the scenario in P1.T3.S1.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-27T08:16:05+00:00 -->
### spec-plan-review-1 · review · independent spec review: 14 findings

findings: s1-s14 (12 on the spec, 2 on the plan); all in scope.
verified:
- scripts/changes.py:446 — _commit_before, rev-list --before (committer date)
- scripts/changes.py:459 — load_released(repo, merged_prs, fr_sha, earlier)
- scripts/changes.py:384,395 — last_change (%cI), is_fresh
- scripts/changes.py:297,334,213 — clean_fragment_path, fragment_path_at, fr_fragment_path
- scripts/changes.py:370 — previous_merge (still used by check-change-fragment.py:294)
- scripts/check-change-fragment.py:294-295 — last_change/is_fresh caller
- scripts/release_check.py:280,300 — expected_version calls load_released at fr-commit
- scripts/release_check.py:375-376 — merged() with merged_from_head as the earlier reader
- scripts/release_program.py:347,365 — pending_fragments calls load_released
- scripts/release_forge.py:50-60 — _run_release_decide runs fr with credential_free_env and an empty GH_CONFIG_DIR
- scripts/release_forge.py:41 — _run_gh_read uses FR_RELEASE_STATUS_TOKEN
- .github/workflows/release.yml:93-94 — the check's tokens are github.token; daily schedule retries (release.yml:8-9)
- scripts/release_forge.py:212,692 — _closed_unmerged (dated by its landing commit), merged_from_head
- packages/fr/src/fr/placement/pushlog.py:48,54,64,96 — At, Untold, PushLog, PushLog.at
- packages/fr/src/fr/ghclient.py:110,210,563 — ACTIVITY_PAGE_CAP, branch_moves_of, branch_moves
- packages/fr/src/fr/triage/release_facts.py:114,137,195-212 — release_inputs, fr_sha read without refresh today, earlier
- packages/fr/src/fr/triage/queue_release.py:31,103 — ReleaseProgramError, slot_facts
- packages/fr/src/fr/triage/queue_exec.py:129 — EntryInput
- packages/fr/src/fr/triage/approval.py:148,265,303,449,499 — approval_verdict, judge_approval, settle_approvals, first_refusal, settle_entry_approval
- packages/fr/src/fr/triage/wave_driver_reads.py:131 — clean_since carried on the patch-id reader
- packages/fr/src/fr/triage/wave_driver_landing.py:96 — _push_log, one per repo and branch per pass
- packages/fr/src/fr/triage/baseline.py:137 — push_log
- packages/fr/src/fr/triage/operator_entries.py:293,325 — preapproval reads and records the patch-id
- packages/fr/src/fr/triage/model.py:163,1371,1731 — JUDGEMENTS_SCHEMA 19, ApprovalEvent, QueueApprovalEvent
- packages/fr/src/fr/commands/release_cmd.py:285 — fr release status --from-json
- docs/fr-writer-trust.md:169 — "Reviewed fragments: proposed contract, not implemented"
- tests/unit/{test_pushlog,test_release_status,test_release_forge,test_release_facts,test_release_train_drive,test_triage_judgements_schema19,test_triage_driver_layering,test_tripwire_module_budget}.py exist
- scripts/{sync-readme,sync-opencode,sync-hermes}.py exist

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-27T08:16:05+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · The driver and the check must agree for every honest history, which only a shared table of histories proves

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The approval digest can miss the file the release actually reads (old-layout path, a different claim reader)

The digest covers whatever the release's reader could pick, or is unread: a tree with both layouts and an invalid feature.yaml that may name the head are refusals of the view. A table of trees through both readers pins it.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: A fragment void at an unchanged head is recorded as an ended label, and its comment is deduplicated away

The events gain `voided_by`; ended_by_label, readiness and views ask it; the comment asks for a review of the fragment and its marker names the new digest (R7).

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A push log that does not reach the oldest merge since the last final blocks every release and the train for good

R2a: a release may read 500 pages, not 30, and a refusal for a log that is cut names the way out, a final tag set by hand.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The driver and the check can place the previous merge differently (exact vs not), and the check's file carries no earlier PRs

The check reads the earlier PRs of each head and pages back past the oldest merge among all of them, and the file carries them. One table of histories runs through both paths.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: A fragment changed between a slot's build and its landing push is read by every later release since the last final

R1: a PR is never read later than the fr-commit of the first release commit that holds it, so a candidate and its final read the same fragment.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Pinning an old approval to the current digest accepts any change made before the upgrade

R10: an old approval is judged by the fragment that stood when it was recorded: pinned, voided, or held with the way out.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The one-release-behind facts path has no stated freshness rule and no way out when the check disagrees

The old-facts path is stated: read at fr_sha, no freshness test, the `why` names the upgrade, and the way out is to install fr from main. Tested through the program and the check.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: "Refused" for a stale or unplaceable-previous fragment is ambiguous: a blocked release, or a PR silently dropped

R3: a fragment that does not count is left out, the release goes on, and the program and the check name the PR. Nothing is refused for good.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R4 picks by the fragment changed last, but the Design picks by any file of the feature

The Design says change.yaml, as R4 does.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The quiet fragment check is skipped whenever the reader is absent, and the wrapper drops unknown attributes

R9 and the Design: the driver's wrapper takes the reader as a required argument; an unread clone, placement or fr is a reader whose every answer is unread. Tested through the wrapper.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R11 does not say what happens to a slot whose fragment cannot be read, or whose approval holds no digest yet

R11: a fragment that cannot be read or an approval with no digest is not built, with the reason; both are tested.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The design shape leaves out modules the design and plan change

The Design shape lists them.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-27T08:16:05+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The plan's file list lacks README.md, and no step names the scenario that calls load_released

The spec's Tests section, which holds where the plan differs, names the scenario and README.md; the plan file is unchanged.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-27T08:16:05+00:00 state=refuted resolves=s13 -->
### s13-resolved · finding [refuted] · resolves s13: Plan tasks 1-3 have no refactor step and give no reason for skipping it

fr-plan asks for a refactor step or a reason in the phase's step record, and says that at plan time it is a guess. Task 4 has the step; the executor states each other task's reason in its record, and the phase's resolve enforces it.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-27T08:16:37+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  approval-binds-the-change-fragment: none
  release-reads-the-reviewed-fragment: none
  release-refuses-an-unplaced-fragment: none
row_kinds:
  approval-binds-the-change-fragment: none
  release-reads-the-reviewed-fragment: none
  release-refuses-an-unplaced-fragment: none
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-batch-release-fragment-pin-9864ab483d8a-a544912b created=2026-12-27T18:09:38+00:00 decided_by=operator -->
### leftovers-feat-batch-release-fragment-pin-9864ab483d8a-a544912b · decision · Hand off leftovers-feat-batch-release-fragment-pin-9864ab483d8a-a544912b

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-batch-release-fragment-pin-9864ab483d8a-a544912b-2 created=2026-12-27T18:11:49+00:00 decided_by=operator -->
### leftovers-feat-batch-release-fragment-pin-9864ab483d8a-a544912b-2 · decision · Hand off
