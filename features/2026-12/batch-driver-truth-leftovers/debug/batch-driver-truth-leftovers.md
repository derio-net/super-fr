<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-driver-truth-leftovers--batch-driver-truth-leftovers

<!-- fr:journal kind=repro scope=debug id=repro-unread created=2026-12-26T09:13:01+00:00 -->
### repro-unread · repro · A setting fr could not read is taken as not set

Scratch repos with a bare origin. (1) super-fr#2253: git.push: ask on the default branch; refuse_unattended_under_ask answers the hold, and None when every git call times out. (2) super-fr#2250: placement quiet with ci type none on fr-config and a workflow on main; ci_none_at answers False. (3) super-fr#2254 code 3: a .fr/profiles.yaml that does not parse; ci_none_at answers False with no error.

<!-- fr:journal kind=ruled-out scope=debug id=one-cause created=2026-12-26T09:13:09+00:00 -->
### one-cause · ruled-out · One shared root cause for all four issues

Refuted. #2253, #2250 and #2254 code 3 share one theme (an unread or unlooked-for setting is answered as a value). The other items of #2254 are separate small causes: once-only keys without the cause (1), dropped git words (2), a carried run stored as no plan (4), an uncaught decode error (5), an empty outcome printed as the detail (6), wording (7), dead code (8) and five texts. #2258 is a missing test, no defect: gatebackfill/apply.py already obeys forge.comments off.

<!-- fr:journal kind=root-cause scope=debug id=cause-settings created=2026-12-26T09:13:18+00:00 -->
### cause-settings · root-cause · load_settings, default_commit and read_at_default answer every GitUnavailableError as no settings

fr.git raises one type for git missing and for git that did not answer (a timeout, an OSError). settings/load.py catches it as git unavailable: defaults. A failing rev-parse --git-dir for another reason than no repository reads as not a git repo too, and quiet._has_origin turns the same error into no quiet switch.

<!-- fr:journal kind=root-cause scope=debug id=cause-ci-none created=2026-12-26T09:13:28+00:00 -->
### cause-ci-none · root-cause · ci_none_at resolves the services in a copy of the default branch, leniently

The copy is no git checkout, so its configuration space is always repo and fr-config is never asked. lenient=True plus a catch-all turns a broken declaration into not none, so _ci_unread, which already holds the queue with the cause, is never set.

<!-- fr:journal kind=root-cause scope=debug id=cause-leftovers created=2026-12-26T09:13:36+00:00 -->
### cause-leftovers · root-cause · The separate causes of super-fr#2254, each confirmed on main at v11.7.9

Code 1, 2, 4, 5, 6 and 7 are as described. 8: post_merge_repos and the queue's runs_post_merge are host only, so the cloud driver never reaches fast_forward(switch=True), and the host's owns_checkout is always False. Texts 1 to 5 are as described; the state import is the operator's (docs/ops.md).

<!-- fr:journal kind=decision scope=debug id=fix-all-causes created=2026-12-26T09:48:18+00:00 decided_by=operator -->
### fix-all-causes · decision · Fix all four issues in this one PR, with nothing to do by hand

Asked because the batch was dispatched as one root cause and there are several (one-cause). The operator chose to fix all of them here, and that nobody must check or change anything by hand before the merge or after it lands.

<!-- fr:journal kind=finding scope=debug id=fix-settings created=2026-12-26T10:24:30+00:00 state=fixed -->
### fix-settings · finding [fixed] · Settings git did not give are refused, never the defaults (super-fr#2253)

fr.git raises GitMissingError for no git, and the plain GitUnavailableError for a git that is there and did not answer. load_settings, default_commit and read_at_default keep the defaults for the first alone. A repository git cannot read, and an unread origin in the quiet switch, refuse too. Test: tests/unit/test_settings_unread.py lets each git call of a read time out in turn, under repo and quiet.

<!-- fr:journal kind=finding scope=debug id=fix-ci-none created=2026-12-26T10:24:30+00:00 state=fixed -->
### fix-ci-none · finding [fixed] · ci none is read from the configuration space, and an unread one says why (super-fr#2250, super-fr#2254 code 3)

ci_none_at takes the declaration from the repo's configuration space and the CI files from the default branch. An unprotected fr-config never lifts the checks. A declaration fr cannot read raises, so the queue is held with the cause. Test: tests/unit/test_triage_ci_none.py.

<!-- fr:journal kind=finding scope=debug id=fix-leftovers created=2026-12-26T10:24:30+00:00 state=fixed -->
### fix-leftovers · finding [fixed] · The thirteen items of super-fr#2254

Code 1 (in approval.py only the once-only keys changed), 2, 4, 5, 6 and 7 are fixed, each with a test that failed first or an updated assertion. 8 is removed with its tests. Texts 1 to 5 are corrected, with the mirrors, and the agents artifact moves to version 14.

<!-- fr:journal kind=finding scope=debug id=fix-backfill-test created=2026-12-26T10:24:30+00:00 state=fixed -->
### fix-backfill-test · finding [fixed] · A command test for gate backfill --yes under forge.comments off (super-fr#2258)

tests/unit/test_gate_cmd.py adopts an issue through the command under on and off. The code was right already. With the policy read taken out of gate_cmd.py the test fails.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-26T11:54:44+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A killed or briefly missing git reads as no origin, and the answer is cached

quiet.py _has_origin read every failing exit as no origin, and _read kept the wrong answer, so a quiet repo lost its ask hold for the life of the process.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-26T11:55:03+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · A version-1 profiles.yaml on an unprotected fr-config lifts the checks

ci_none.py: such a file has no ci to lose, and its legacy detection discounts fr's own acceptance workflow, so ci_none_at was True where origin/main answers False.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-26T11:55:24+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · An OSError on the fr-config ref reads as no quiet switch

quiet.py _ref_sha turned it into None, so the settings fell back to placement repo and the defaults.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-26T11:55:45+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · An unreadable local default branch reads as absent

settings/load.py _commit_of: a repo with no remote got the defaults instead of a refusal.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-26T11:56:12+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · A self-hosted GitLab repo with a real .gitlab-ci.yml reads as ci none

ci_none.py drops the forge of a version-1 file, and of any file on an unprotected fr-config, so an unknown host is guessed to be github, whose CI files are not there.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-26T11:56:35+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · Broken refs still read as absent

A failed git under reftable, an empty fr-config ref file, and an empty, garbage or unreadable local main each dropped the ask hold.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-26T11:56:57+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · A broken sole origin/main reads as never fetched

settings/load.py _has_tracking_refs trusts for-each-ref, which skips a ref it cannot read and exits 0, so a repo-placement repo with a remote got the defaults.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-26T11:57:16+00:00 state=open review_scope=out -->
### d-r8 · finding [open] (reviewer: out of scope) · A version-1 file under repo placement still trusts a guessed forge

ci_none.py ci_is_none skips the any-forge check there (the CI answer has source legacy), so an unknown host with a real .gitlab-ci.yml still reads as ci none. Same on origin/main. The driver refuses the repo placement, so only the board and fr triage queue list show it.

<!-- fr:journal kind=decision scope=debug id=fix-d-r8-here created=2026-12-26T17:48:10+00:00 decided_by=operator -->
### fix-d-r8-here · decision · Fix d-r8 in this PR

Asked: finding d-r8 (a version-1 profiles.yaml under repo placement still trusts a guessed forge) is outside the four issues; fix it here or file it? Answered: fix d-r8 in this PR.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-26T17:59:12+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A killed or briefly missing git reads as no origin, and the answer is cached

8c58512e28: only git's own not-found answer means no origin; anything else raises and is not cached.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-26T17:59:23+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: A version-1 profiles.yaml on an unprotected fr-config lifts the checks

8c58512e28: only a version-2 or later file of the configuration space counts, so an older one never lifts the checks.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-26T17:59:35+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: An OSError on the fr-config ref reads as no quiet switch

8c58512e28: an OSError on the ref raises SettingsError.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-26T17:59:47+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: An unreadable local default branch reads as absent

8c58512e28: the ref file is looked for before a branch counts as absent.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-26T17:59:58+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: A self-hosted GitLab repo with a real .gitlab-ci.yml reads as ci none

0016b1faab: on an unknown host with no declared ci, a CI file of any forge is CI.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-26T18:00:09+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: Broken refs still read as absent

0016b1faab: a failed git, and an empty, garbage or unreadable ref file, raise SettingsError.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-26T18:00:22+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: A broken sole origin/main reads as never fetched

fcfcad4d7e: when git lists no tracking ref but a ref file is there, the settings refuse and name it.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-26T18:00:33+00:00 state=fixed resolves=d-r8 answered_by=operator -->
### d-r8-resolved · finding [fixed] · resolves d-r8: A version-1 file under repo placement still trusts a guessed forge

fcfcad4d7e: only a declared ci skips the any-forge check. The operator chose to fix it here.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-26T18:37:24+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · A broken origin/main is passed over for origin/develop

With no origin/HEAD, git's exit 1 for a broken ref read as absent, so another well-known branch, which may hold no settings, became the default and the ask hold was lost.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-26T18:37:48+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: A broken origin/main is passed over for origin/develop

f111915ffe: a branch git passed over is looked for on disk before another is taken for the default; a file that is there refuses.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-26T18:38:08+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · A damaged or unreadable .git reads as no repository

git says not a git repository of an unreadable HEAD, refs, objects or .git too, so the settings fell back to the defaults, and quiet.py remembered that no switch was there.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-26T18:38:28+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: A damaged or unreadable .git reads as no repository

f111915ffe: a .git that holds a repository's parts, or that cannot be listed, refuses; one above a ceiling still counts for nothing.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-26T18:38:47+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · The board and queue list show an unread ci none as a repo with CI, with no reason

local_ci_none swallowed the TriageError.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-26T18:39:01+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: The board and queue list show an unread ci none as a repo with CI, with no reason

f111915ffe: it returns a note too, which the pages, queue list and queue add print.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-26T18:39:20+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · A carried planless fix is held for a pre-merge op that does not exist

collect.py kept pre_ops true with no doubt when the plan read again had no such op, so the reason named one and fr ops gate.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-26T18:39:34+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: A carried planless fix is held for a pre-merge op that does not exist

f111915ffe: that hold now says the fix's run names a plan since it was collected and is read again.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-26T18:59:04+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · The refusal for a broken tracking ref names a fetch that cannot repair it

git fetch exits 1 on the broken file every time, so the user stayed locked out.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-26T18:59:16+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: The refusal for a broken tracking ref names a fetch that cannot repair it

a6fc6f52aa: the refusal names the file to delete first; the tests run its commands and read the hold again.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-26T18:59:30+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · A directory below a healthy linked worktree under a git ceiling is refused

Its .git is a file, so listing it failed and it counted as damaged.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-26T18:59:44+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: A directory below a healthy linked worktree under a git ceiling is refused

a6fc6f52aa: git is asked at that folder for a file too.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-26T18:59:59+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · A clone git failed to name leaves the board silent about ci none

local_ci_none dropped every failure of Checkout.at and origin_repo.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-26T19:00:13+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: A clone git failed to name leaves the board silent about ci none

a6fc6f52aa: only no clone and no origin remote are silent; any other failure is a note.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-26T19:35:50+00:00 state=open review_scope=in -->
### d-r16 · finding [open] (reviewer: in scope) · Following the broken-ref refusal can drop the ask hold

It named only the first broken ref. With a second one the fetch still failed after main was deleted, and origin/develop became the default.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-26T19:36:20+00:00 state=fixed resolves=d-r16 -->
### d-r16-resolved · finding [fixed] · resolves d-r16: Following the broken-ref refusal can drop the ask hold

9478d0213d: the refusal names every broken tracking ref; the tests run its commands with two of them.

<!-- fr:journal kind=finding scope=debug id=d-r17 created=2026-12-26T19:36:51+00:00 state=open review_scope=in -->
### d-r17 · finding [open] (reviewer: in scope) · A usual clone with a broken origin/main gets no remedy

With origin/HEAD set, git blames origin/HEAD, and neither a fetch nor set-head repairs that.

<!-- fr:journal kind=finding scope=debug id=d-r17-resolved created=2026-12-26T19:37:26+00:00 state=fixed resolves=d-r17 -->
### d-r17-resolved · finding [fixed] · resolves d-r17: A usual clone with a broken origin/main gets no remedy

9478d0213d: that failure looks for broken tracking refs first and names them with the same remedy.

<!-- fr:journal kind=finding scope=debug id=d-r18 created=2026-12-26T19:38:01+00:00 state=open review_scope=in -->
### d-r18 · finding [open] (reviewer: in scope) · Under a translated git the board notes a failure where there is no clone

local_ci_none and gitseam match git's English words, and gitseam did not ask for them.

<!-- fr:journal kind=finding scope=debug id=d-r18-resolved created=2026-12-26T19:38:35+00:00 state=fixed resolves=d-r18 -->
### d-r18-resolved · finding [fixed] · resolves d-r18: Under a translated git the board notes a failure where there is no clone

9478d0213d: every git of gitseam runs with LANGUAGE=C, which changes its messages alone.

<!-- fr:journal kind=finding scope=debug id=d-r19 created=2026-12-26T19:54:18+00:00 state=open review_scope=in -->
### d-r19 · finding [open] (reviewer: in scope) · A branch name that is not UTF-8 crashes the scan for broken refs

broken_tracking_refs decoded every tracking ref strictly, in a healthy clone whose default is not main and which has no origin/HEAD, where main works.

<!-- fr:journal kind=finding scope=debug id=d-r19-resolved created=2026-12-26T19:54:43+00:00 state=fixed resolves=d-r19 -->
### d-r19-resolved · finding [fixed] · resolves d-r19: A branch name that is not UTF-8 crashes the scan for broken refs

25ae5ea7b2: both listings of tracking refs decode names with surrogateescape.

<!-- fr:journal kind=review scope=debug id=review-head created=2026-12-26T20:02:23+00:00 -->
### review-head · review · The head 25ae5ea7b2 is clean; d-r1 to d-r19 are fixed

Reviewed the whole diff against the four issues, last at the head 25ae5ea7b2: no finding.
The earlier rounds raised d-r1 to d-r19, all recorded in this journal and fixed. Eighteen
were this change's own; d-r8 was not, and the operator chose to fix it here.

<!-- fr:journal kind=finding scope=debug id=fix-ci-tests created=2026-12-26T20:49:37+00:00 state=fixed review_scope=in -->
### fix-ci-tests · finding [fixed] (reviewer: in scope) · The tests CI found are fixed at 144472e0b2

CI failed on a scenario that pins the agents version, on a page test that read the
suite's own clone and forge, and on a warning in a single-pass drive. The warning also
said that an approval waits where a first approval is recorded; it now says that an
approval that needs the diff waits. CI is green at 144472e0b2.

<!-- fr:journal kind=review scope=debug id=review-renewed created=2026-12-26T20:58:06+00:00 -->
### review-renewed · review · The head 144472e0b2 is clean, with the follow-up declaration

Reviewed the commit that fixed the tests CI found, the whole diff once more, and the
declaration that nothing is to be done by hand: no finding. d-r1 to d-r19 stay fixed.
