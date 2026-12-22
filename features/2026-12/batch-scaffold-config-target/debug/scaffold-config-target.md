<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-scaffold-config-target--scaffold-config-target

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T12:57:33+00:00 -->
### repro-1 · repro · Under quiet, fr init scaffold exits 0 for a declaration fr ignores

Disposable quiet repo with a fetched fr-config: `fr init scaffold --profile admin ...` prints `scaffolded:`, writes `.devcontainer/fr-profiles.yaml`, and the same process says that file is ignored. Pinned by `tests/unit/test_scaffold_config_target.py` (7 of 8 fail before the fix; the `repo` case passes).

<!-- fr:journal kind=ruled-out scope=debug id=ruled-1 created=2026-12-22T12:57:51+00:00 -->
### ruled-1 · ruled-out · Not the reader: located() is right to ignore the old path

`fr.config.space._locate` ignores the product's old file while the configuration branch is fetched (R4), so a feature branch cannot shadow reviewed configuration. Reading it would remove the review boundary.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T12:58:09+00:00 -->
### cause-1 · root-cause · profiles_target falls back to the ignored product file when the local configuration checkout lacks profiles.yaml

`profiles_target` refuses under quiet and stealth only when `path.exists()` in the LOCAL configuration checkout; otherwise it returns the old product path. That is wrong because no reader takes that path once the configuration branch is fetched. The test is on the local checkout, not on the placement, so scaffold also bypasses the refusal when the branch HOLDS the file and this host has no fr-config worktree yet (the file-present cases). Stealth has the same hole in `scaffold_profile`, masked at the CLI by `refuse_repo_config`.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T13:07:22+00:00 state=open -->
### fix-1 · finding [open] · scaffold refuses before any write wherever declarations live on a configuration branch

`_refuse_configuration_branch` runs at the top of `scaffold_profile`, decided by the
placement (`config_space(...).ref`), not by whether a local checkout holds the file. It
names the branch and path, prints the entry to add by pull request and how to create a
missing file. The product fallback in `profiles_target` and the quiet branch of
`_commit_profile` are gone (unreachable). Failing test first:
`tests/unit/test_scaffold_config_target.py`, 7 of 8 red before, all green after, covering
quiet with the file missing and present, stealth, and `repo`.

<!-- fr:journal kind=finding scope=debug id=fix-1-resolved created=2026-12-22T13:07:22+00:00 state=fixed resolves=fix-1 -->
### fix-1-resolved · finding [fixed] · resolves fix-1: scaffold refuses before any write wherever declarations live on a configuration branch

The refusal and its tests are committed on the branch; 499 tests over scaffold, placement, configuration and the mirrors pass.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-22T13:43:25+00:00 -->
### review-1 · review · Seven independent reviews; the last, on the delivered code, raised nothing in scope

ScaffoldReview, ScaffoldRecheck, ScaffoldFinal, ScaffoldClose, ScaffoldVerdict, ScaffoldLast and ScaffoldHead, each a fresh reviewer, raised d-r1 to d-r16. d-r1 to d-r15 were in scope and are fixed, each with a test or a corrected text. ScaffoldHead reviewed 02f389f125, the head under review, confirmed d-r14 and d-r15 closed and every file that worked before edited identically, and raised d-r16 out of scope. ScaffoldReview judged the empty follow-up declaration right.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · The refusal's printed entry silently drops --backend/--host/--ci/--tracking/--default and, for an existing profile, duplicates it or loses ops/gates

From ScaffoldReview.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Write devcontainer.json yourself gives no content or template, above all for an --ops profile

From ScaffoldReview.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · The stealth CLI refuses earlier with no branch or entry, yet the changelog says the entry is printed under stealth

From ScaffoldReview.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · The guard removed from profiles_target was reachable under repo: with .fr or .fr/profiles.yaml symlinked out, scaffold writes outside the checkout

From ScaffoldReview. A regression of the first fix.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Remedies and docs still send quiet users to a scaffold that always refuses

From ScaffoldReview.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · Quiet scaffold composes the full .fr/profiles.yaml from an unfetched origin/fr-config, so pasting it can delete merged profiles

From ScaffoldRecheck.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · Quiet scaffold silently omits profiles still in the product's old file, and landing its output makes fr migrate artifacts refuse

From ScaffoldRecheck.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · Quiet refusals name a deleted temp file and tell the operator to --force an overwrite that never happens

From ScaffoldRecheck.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · Quiet scaffold still drops profiles held in the product's own .fr/profiles.yaml when fr-config has none

From ScaffoldFinal.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · An unreadable .fr/profiles.yaml on fr-config ends in a traceback, and a bad schema_version names the deleted temp file

From ScaffoldFinal.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · The skill, pages and command help say quiet always prints both files

From ScaffoldFinal.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · A non-UTF-8 .fr/profiles.yaml on fr-config, or one with an invalid date, still gives a traceback

From ScaffoldClose.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · fr-init.md and the fr-init skill claim a check scaffold makes only when fr-config has no profiles.yaml

From ScaffoldClose.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · Under quiet, a valid multi-line flow or tagged profiles mapping on fr-config gives a traceback

From ScaffoldVerdict.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-22T13:43:25+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · An anchored profiles block is dumped whole, losing the operator's comments and the anchor

From ScaffoldLast.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-22T13:43:25+00:00 state=open review_scope=out -->
### d-r16 · finding [open] (reviewer: out of scope) · An empty profiles: key crashes scaffold under repo with AttributeError after devcontainer.json is written

From ScaffoldHead.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: The refusal's printed entry silently drops --backend/--host/--ci/--tracking/--default and, for an existing profile, duplicates it or loses ops/gates

The whole file is rendered by scaffold's own code over the branch's text. Test: test_the_quiet_files_carry_every_option_and_are_what_fr_reads and the file-present cases.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Write devcontainer.json yourself gives no content or template, above all for an --ops profile

The full devcontainer.json is printed, with the ops environment and trust mount. Test: test_quiet_scaffold_refuses_before_it_writes.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: The stealth CLI refuses earlier with no branch or entry, yet the changelog says the entry is printed under stealth

The change note claims printing under quiet only; the stealth test runs the CLI and checks no file is offered.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: The guard removed from profiles_target was reachable under repo: with .fr or .fr/profiles.yaml symlinked out, scaffold writes outside the checkout

profiles_target refuses a link through link_problem before the first write. Test: test_repo_scaffold_never_writes_through_a_link.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Remedies and docs still send quiet users to a scaffold that always refuses

The local.py and ops_gate_cmd.py remedies, the stealth docstring, both skills and the pages state the quiet case.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: Quiet scaffold composes the full .fr/profiles.yaml from an unfetched origin/fr-config, so pasting it can delete merged profiles

fr-config is fetched first and an unreachable origin refuses. Tests: test_quiet_builds_on_the_branch_as_origin_has_it, test_quiet_refuses_when_origin_cannot_be_read.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: Quiet scaffold silently omits profiles still in the product's old file, and landing its output makes fr migrate artifacts refuse

It refuses and names fr migrate artifacts --yes. Test: test_quiet_sends_old_product_declarations_through_the_migration.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: Quiet refusals name a deleted temp file and tell the operator to --force an overwrite that never happens

Errors name origin/fr-config:.fr/profiles.yaml, and an existing config needs no --force. Tests: test_quiet_errors_name_the_branch_file_not_the_draft, test_quiet_prints_over_an_existing_devcontainer_without_force.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: Quiet scaffold still drops profiles held in the product's own .fr/profiles.yaml when fr-config has none

It refuses and says to propose that file on fr-config first. Test: test_quiet_never_drops_the_products_own_declarations.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: An unreadable .fr/profiles.yaml on fr-config ends in a traceback, and a bad schema_version names the deleted temp file

It refuses and names origin/fr-config:.fr/profiles.yaml. Test: test_quiet_errors_name_the_branch_file.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: The skill, pages and command help say quiet always prints both files

They now say when it prints what to fix instead.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: A non-UTF-8 .fr/profiles.yaml on fr-config, or one with an invalid date, still gives a traceback

Both refuse by name. Test: the bad-date and latin-1 cases of test_quiet_errors_name_the_branch_file.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: fr-init.md and the fr-init skill claim a check scaffold makes only when fr-config has no profiles.yaml

Both state the real conditions.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: Under quiet, a valid multi-line flow or tagged profiles mapping on fr-config gives a traceback

The text edit falls back to the whole-file dump. Test: test_quiet_merges_into_a_multi_line_flow_mapping.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-22T13:43:25+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: An anchored profiles block is dumped whole, losing the operator's comments and the anchor

The earlier check is restored; only its YAML error now means a dump. Test: test_quiet_keeps_the_comments_of_an_anchored_block.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-22T13:43:25+00:00 state=open resolves=d-r16 out_of_scope=true -->
### d-r16-resolved · finding [out-of-scope] · resolves d-r16: An empty profiles: key crashes scaffold under repo with AttributeError after devcontainer.json is written

Not caused by this fix: 3332f956e7 fails the same way, and quiet refuses the file by name.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved-2 created=2026-12-22T13:46:05+00:00 state=open resolves=d-r16 tracked_by=https://github.com/derio-net/super-fr/issues/2166 -->
### d-r16-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2166] · resolves d-r16: An empty profiles: key crashes scaffold under repo with AttributeError after devcontainer.json is written

Filed at deliver as https://github.com/derio-net/super-fr/issues/2166.

<!-- fr:journal kind=review scope=debug id=review-2 created=2026-12-22T14:21:01+00:00 -->
### review-2 · review · Renewed review of the final head: nothing raised

ScaffoldRenewed reviewed 8b532d29df (CI green). The code is unchanged since 02f389f125; the docs sentence, the change note and the empty follow-up declaration are right. No findings.
