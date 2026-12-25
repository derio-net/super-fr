<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-quiet-leftovers--quiet-leftovers

<!-- fr:journal kind=discovery scope=debug id=fetch-stderr-unproven created=2026-12-25T00:20:39+00:00 -->
### fetch-stderr-unproven · discovery · #2206: protection._fetch did not leak in the probe

It prints git's stderr unredacted, but git left the token out of its own connection error for an https URL. The missing redact() is plain in the code; a leak needs git or the remote to echo a credential.

<!-- fr:journal kind=ruled-out scope=debug id=one-cause created=2026-12-25T00:20:56+00:00 -->
### one-cause · ruled-out · The six members do not share one root cause

Three independent causes, in different code. (1) Absence is assumed, not established: _locate, usable_bytes, profiles_config and services _read_config take a path that is not there, or a clone that may lack fr-config, as no configuration (#2197, #2202, #2203). (2) ensure_artifacts_current runs the ordinary migration ahead of fr placement migrate-branch unless the marker says drifted; a fresh workspace's marker says quiet, so the cross-space profiles hop refuses before pre_split can carry the file (#2198). (3) Text from a repo file, a remote URL or git is printed without escaping or redaction (#2205, #2206). Fixing any one leaves the other two.

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-25T00:21:13+00:00 -->
### repro-1 · repro · All six members reproduce on main bbf7c89b (v11.5.2)

Throwaway probe on synthetic repos, run in the container. #2197: fresh quiet clone, located() gives absent paths for models, trackers and plan-config, load_models is {}, and an ENFORCED repo workflow is silently replaced by the shipped one. #2202: --single-branch clone of a quiet repo uses the product's workflow and whole profiles (secrets, ops, forge host), no refusal. #2203: stealth with no configuration clone, resolve_services answers the defaults with empty stderr. #2205: a dropped key holding ESC[2J reaches stderr raw. #2206: check_reachable, stealth _fetch and protection._check_origin print the token in the URL. #2198: the entry gate exits 2 before migrate-branch in case A (both exist) and case B (not on the default branch).

<!-- fr:journal kind=decision scope=debug id=fix-all-three created=2026-12-25T00:42:18+00:00 decided_by=operator -->
### fix-all-three · decision · Fix all three causes in this one PR

Asked because the batch was grouped as one root cause and has three. The operator chose: fix all three causes in this one PR, each with its own failing tests.

<!-- fr:journal kind=root-cause scope=debug id=cause-absence created=2026-12-25T06:23:54+00:00 -->
### cause-absence · root-cause · An absent file or worktree is taken as no configuration

Readers looked only at the working copy. With no fr-config checkout, no stealth clone, or a clone that lacks the fr-config ref, they answered the defaults (#2197, #2202, #2203). Fix: ConfigSpace.checked_out decides; without a checkout the fetched tip is read, and a repo clone that may be a quiet one refuses with the fetch to run. Pinned by tests/unit/test_config_never_reads_as_absent.py.

<!-- fr:journal kind=root-cause scope=debug id=cause-entry-hop created=2026-12-25T06:24:04+00:00 -->
### cause-entry-hop · root-cause · The entry migration runs before migrate-branch and refuses files it would carry

ensure_artifacts_current ran the ordinary migration on a branch from before quiet, and its cross-space hop refuses a product file that fr-config also holds or that main does not (#2198). Fix: the trigger leaves staleness to migrate-branch, an old file the branch only inherited is not its own, and an unchanged pipeline takes the default branch's text. Pinned by tests/unit/test_placement_pre_quiet_entry.py.

<!-- fr:journal kind=root-cause scope=debug id=cause-printed-text created=2026-12-25T06:24:13+00:00 -->
### cause-printed-text · root-cause · Text from a file, a remote URL or git is printed as it came

Dropped key names and validator values kept terminal controls (#2205); stealth and protection messages kept a credential of the tracking URL (#2206). Fix: escape_hidden and redact at the printing site; StealthRef.shown for messages, text for git. Pinned by tests/unit/test_printed_text_is_safe.py.

<!-- fr:journal kind=decision scope=debug id=followup-none created=2026-12-25T06:24:57+00:00 -->
### followup-none · decision · No manual work before or after the merge

Asked the operator what someone must change or check before the merge or after landing; the answer was: nothing, the tests and CI are enough. fr could not verify the claim, because the three root-cause entries were recorded between the answer and this entry, so it is not marked as answered by the operator.
