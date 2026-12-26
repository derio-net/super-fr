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
