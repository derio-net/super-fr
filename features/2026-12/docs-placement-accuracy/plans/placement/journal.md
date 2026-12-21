<!-- fr:journal-schema=6 -->
# Journal: 2026-12-docs-placement-accuracy--placement

<!-- fr:journal kind=decision scope=plan id=p1-commit-is-a-verb created=2026-12-20T22:39:13+00:00 phase=1 -->
### p1-commit-is-a-verb · decision · R6 reads "commit" only as a verb with its object (phase 1)

`fr.docs.placement.COMMIT` matches `git add`, `git commit`, and "commit" followed by its
object ("commit it", "commit the ...", "commit `.fr/x`"), never the noun. Matching every
"commit" reported four pages that only mention a commit ("at the built commit", "the one
commit named in", "a commit that nothing pushes") next to a `.fr/` path. Pinned by
`test_a_config_file_named_without_telling_the_reader_to_commit_it` and
`test_each_way_of_telling_the_reader_to_commit`.

<!-- fr:journal kind=decision scope=plan id=p1-r6-introducer created=2026-12-20T22:39:13+00:00 phase=1 -->
### p1-r6-introducer · decision · R6 counts the list's introducing paragraph and a fence's qualified lead-in (phase 1)

R6 says "neither it nor its heading". The scan also accepts the paragraph that introduces
the list and, for a fence, a qualified lead-in, the same units R5 accepts, so one
sentence such as "Under the repo placement:" qualifies both a path and a `git add` in the
steps below it. A nested list item is qualified by the list's introducing paragraph, not
by its parent item, as R5 is written.

<!-- fr:journal kind=discovery scope=plan id=p1-docs-yaml-reaches-fr-config created=2026-12-20T22:39:13+00:00 phase=1 -->
### p1-docs-yaml-reaches-fr-config · discovery · How `.fr/docs.yaml` reaches fr-config under quiet (phase 1)

No fr verb writes `.fr/docs.yaml`. Under quiet fr ignores a product copy and says so
(`fr: ignoring the product checkout's .fr/ under quiet: docs.yaml`). A change reaches
`fr-config` by a pull request into that branch (`fr.config.change`, docs/merge-protection.md).
`fr migrate artifacts --yes` moves a product copy only once the default branch has
committed it (observed: "fr moves only what the default branch has committed; land the
change there first"), proposing it to `fr-config` as a pull request when the branch exists
without the file (`fr.config.migrate`, case 3), and drops the product copy on a later run once
the branch holds the same bytes (case 2). Under stealth the pull request goes to the
tracking repo's `<branch>-config`. docs/docs-currency.md now says exactly this.

<!-- fr:journal kind=discovery scope=plan id=p1-placement-findings-baseline created=2026-12-20T22:39:13+00:00 phase=1 -->
### p1-placement-findings-baseline · discovery · 34 placement findings on 14 pages remain for phases 3-5 (phase 1)

After phase 1, `fr docs check --base origin/main` reports no stale page and 34 `placement`
findings: docs/epics.md 3, docs/explainers/01-fr-goal.md 6, fr-acceptance.md 4,
fr-brainstorming-and-plan.md 4, fr-debugging.md 1, fr-dispatch.md 2, fr-isolation.md 1,
fr-progress.md 2, docs/gate-backfill.md 2, docs/ops.md 3,
docs/reference/acceptance-matrix.md 2, plan-model.md 2, workflow-shapes.md 1,
docs/tester-gate.md 1. The full output is outside the repo at
~/.cache/fr/docs-placement-accuracy-phase1-findings.txt. docs/docs-currency.md is clean.

<!-- fr:journal kind=discovery scope=plan id=p1-cli-help-and-stamps created=2026-12-20T22:39:13+00:00 phase=1 -->
### p1-cli-help-and-stamps · discovery · The check's help string and two reference pages changed with the code (phase 1)

`fr docs check`'s help now names placement advice, and the CLI tree was regenerated with
`scripts/sync-readme.py`. Its hand-written row in docs/reference/cli.md says the same.
docs/reference/workflow-shapes.md covers `fr/run/**`, so the `docs_witness` change made it
stale; its stamp now says it is still true. Phase 5 still audits both pages whole.

<!-- fr:journal kind=discovery scope=plan id=p1-fast-tier-oom created=2026-12-20T22:39:13+00:00 phase=1 -->
### p1-fast-tier-oom · discovery · The declared fast tier's `-n 4` workers are OOM-killed in this devcontainer (phase 1)

The devcontainer has 1.9 GiB and no swap, with about 1.4 GiB in use before pytest starts.
Three runs of the declared fast tier with `-n 4` (and one with `-n 2`) lost workers
("node down: Not properly terminated"); the cgroup's `oom_kill` count rose from 24 to 43,
and the replacement workers then fail collection with "import file mismatch". No test
assertion failed. The same selection run with `-n 0` passed: 1611 passed, 6 skipped, exit 0.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-20T22:39:13+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

The task adds one scenario script and its test. Its fr-config write repeats the plumbing quiet_clone uses for triage.yaml; making quiet_clone take any file would touch every queue scenario that calls it, which is outside this phase.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-20T22:39:13+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

Docs and rule text only, plus the mirrors and the CLI tree the sync scripts regenerate; there is no code in the task to clean.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-20T22:51:25+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A fence or indented quote inside a list item ended the list, so qualified numbered steps were flagged (phase 1)

Reviewer ReviewPhase1Placement (in scope: this change's scan behaves against R5). Evidence: placement.py:286,327,340 at 4d065039ac.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-20T22:51:25+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A nested list was not qualified by the parent item that introduces it (phase 1)

Reviewer ReviewPhase1Placement (in scope: this change's scan behaves against R5). Evidence: placement.py:329-334 at 4d065039ac.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-20T22:51:25+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The commit pattern read noun uses of 'commit' as an instruction (false R6 findings) (phase 1)

Reviewer ReviewPhase1Placement (in scope: this change's scan behaves against R5). Evidence: placement.py:77 at 4d065039ac.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-20T22:51:25+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · lead_in() let a list item introduce a table, and a rule-separated list inherit the previous list's last item (false negatives) (phase 1)

Reviewer ReviewPhase1Placement (in scope: this change's scan behaves against R5). Evidence: placement.py:278,301-303 at 4d065039ac.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-20T22:51:25+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The tracked-root set was recomputed per page, O(pages x tracked) (phase 1)

Reviewer ReviewPhase1Placement (in scope: this change's scan behaves against R5). Evidence: placement.py:137, gate.py:47-48 at 4d065039ac.

<!-- fr:journal kind=decision scope=plan id=p1-nested-introducer created=2026-12-20T22:51:25+00:00 phase=1 -->
### p1-nested-introducer · decision · Nested lists and blocks inside an item are introduced by the enclosing item (replaces p1-r6-introducer) (phase 1)

A nested list (and a block inside an item) is introduced by its enclosing item, which is qualified by its own text or its list's lead-in; only a paragraph introduces a top-level list or table, and a thematic break resets the lead-in. This replaces the phase-1 decision p1-r6-introducer, reversed by review finding p1-r2.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-20T22:51:25+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: 5 in-scope findings, all fixed in f6951cd308 (phase 1)

Dispatched reviewer ReviewPhase1Placement (anthropic/claude-opus-5-5) reviewed b322354cc9..4d065039ac against spec R4, R5-R9, R13 and plan phase 1: wiring, single placement read, exit 2 / deliver refusal, render, R9 tests, scenario and docs-currency.md/rules text all found correct; raised p1-r1..p1-r5 (all in scope). Each verified against the code and fixed with a test failing before the fix (f6951cd308). Fast tier with -n 0 after the fixes: 1611 passed, 6 skipped. The two proportionality-witness failures the reviewer saw on the host fail on base b322354cc9 too (colour codes on the host) and pass in the devcontainer: not this change.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-20T22:51:25+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A fence or indented quote inside a list item ended the list, so qualified numbered steps were flagged (phase 1)

Fixed in f6951cd308; pinned by test_a_fence_and_its_explanation_inside_an_item_keep_the_list_open, test_an_indented_quote_inside_an_item_keeps_the_list_open, test_a_continuation_after_an_items_fence_is_still_reported_when_unqualified.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-20T22:51:25+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A nested list was not qualified by the parent item that introduces it (phase 1)

Fixed in f6951cd308; pinned by test_a_nested_list_is_qualified_by_the_item_that_introduces_it.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-20T22:51:25+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The commit pattern read noun uses of 'commit' as an instruction (false R6 findings) (phase 1)

Fixed in f6951cd308; pinned by test_the_noun_commit_followed_by_a_clause_is_not_an_instruction, test_commit_in_imperative_position_is_an_instruction.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-20T22:51:25+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: lead_in() let a list item introduce a table, and a rule-separated list inherit the previous list's last item (false negatives) (phase 1)

Fixed in f6951cd308; pinned by test_a_list_item_never_introduces_the_table_after_it, test_a_thematic_break_ends_what_introduces_the_list_after_it.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-20T22:51:25+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The tracked-root set was recomputed per page, O(pages x tracked) (phase 1)

Fixed in f6951cd308; pinned by test_docs_check.py::test_evaluate_reads_the_tracked_roots_once_however_many_pages, test_docs_placement.py::test_tracked_roots_names_the_roots_the_product_tracks.

<!-- fr:journal kind=decision scope=plan id=p2-reset-drops-an-emptied-lenses-key created=2026-12-20T23:06:48+00:00 phase=2 -->
### p2-reset-drops-an-emptied-lenses-key · decision · fr lenses reset drops `lenses:` when its last definition goes, and keeps the key elsewhere in place (phase 2)

`fr.lenses.reset.reset_config` re-reads the raw YAML mapping (so key order is the file's),
removes one entry from `lenses:`, and removes the `lenses` key itself only when it is then
empty; every other key keeps its position. Nothing left renders as `{}`. Multi-line strings
(a lens brief) are dumped as literal blocks so the rewritten file stays readable. It
validates the input through `parse_config` first, so a broken file is refused, never
rewritten. Refusal order: an id fr does not ship, then an id the file does not define.

<!-- fr:journal kind=decision scope=plan id=p2-reset-quiet-preview-fetches created=2026-12-20T23:06:48+00:00 phase=2 -->
### p2-reset-quiet-preview-fetches · decision · Under quiet and stealth the reset preview fetches too, so it shows the file it would propose (phase 2)

Both the preview and `--yes` call `writer.fetch()`, refuse when `writer.exists()` is false
(naming `fr migrate artifacts --yes` or `fr settings init`), and build from
`writer.tip(space.tree_path("lenses.yaml"))`; only `--yes` calls `propose`. The worktree file
is never read (pinned by a test whose fr-config worktree holds a different, stale file).
All refusals exit 2, like the group's other lens-config errors.

<!-- fr:journal kind=discovery scope=plan id=p2-migrate-path-scoped-to-agents created=2026-12-20T23:06:48+00:00 phase=2 -->
### p2-migrate-path-scoped-to-agents · discovery · `fr migrate artifacts --yes` was run with `--path` for the two agent files only (phase 2)

The unscoped dry-run also offered to migrate the epic journal
`fr/epics/metadata-off-product-branch/journal.md` (journal 5 -> 6, devops -> ops-post), an
artifact unrelated to this feature. To keep the phase to its scope, the agents re-render ran as
`fr migrate artifacts --yes --path .claude/agents/fr-phase-executor.md --path
.claude/agents/fr-spec-reviewer.md`; the epic journal is left as it was.

<!-- fr:journal kind=discovery scope=plan id=p2-row-docs-accuracy-lens-shipped created=2026-12-20T23:06:48+00:00 phase=2 -->
### p2-row-docs-accuracy-lens-shipped · discovery · Row docs-accuracy-lens-shipped set to ci with its unit and int levels (phase 2)

`fr acceptance set-status --id docs-accuracy-lens-shipped --status ci` added unit
`tests/unit/test_lenses_reset.py` and the tripwire's docs-accuracy brief test, and int
`tests/integration/test_scenarios.py#test_lenses_reset_shipped` (scenario
`tests/scenarios/lenses-reset-shipped.sh`, which passed in the devcontainer). fr committed it
on the fr branch as d2bd43f.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-20T23:06:48+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

One new manifest beside four of the same shape and its generated copy; the tests changed are set literals. Nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-20T23:06:48+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

reset.py is one pure function and a dumper; the command reuses writer_for, link_problem and read_text as they are. The quiet path repeats repos_cmd._propose's fetch/exists/propose sequence in four lines; folding both into a shared helper would change repos sync's messages, outside this phase.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-20T23:06:48+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

Skill, agent and docs text plus the generated mirrors, the agents kind's version bump by the documented procedure, and regenerated README/CLI blocks: no code to clean.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-20T23:18:05+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · R12's reset would break test_writing_standards_docs.py, which pinned the repo's own docs-accuracy definition on origin/fr-config (phase 2)

Reviewer ReviewPhase2Lens tagged this in scope: this change is wrong or incomplete here. Evidence: tests/unit/test_writing_standards_docs.py:186-198 at c31a3ab9ff.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-20T23:18:05+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · .claude/rules/explainers-currency.md still described the old repo-defined docs-accuracy lens (phase 2)

Reviewer ReviewPhase2Lens tagged this in scope: this change is wrong or incomplete here. Evidence: .claude/rules/explainers-currency.md:108-113,156-158 at c31a3ab9ff.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-20T23:18:05+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · docs/explainers/01-fr-goal.md said the review-lenses guide has four shipped texts (phase 2)

Reviewer ReviewPhase2Lens tagged this in scope: this change is wrong or incomplete here. Evidence: docs/explainers/01-fr-goal.md:1142 at c31a3ab9ff.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-20T23:18:05+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · An unreadable .fr/lenses.yaml under repo gave a traceback and exit 1 from fr lenses reset, not exit 2 (phase 2)

Reviewer ReviewPhase2Lens tagged this in scope: this change is wrong or incomplete here. Evidence: packages/fr/src/fr/commands/lenses_cmd.py:201,206 at c31a3ab9ff.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-20T23:18:05+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · fr lenses reset had no stealth tree-path test and no writer-error exit test (phase 2)

Reviewer ReviewPhase2Lens tagged this in scope: this change is wrong or incomplete here. Evidence: tests/unit/test_lenses_reset.py at c31a3ab9ff.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-20T23:18:05+00:00 phase=2 -->
### review-p2 · review · Phase 2 review: 5 in-scope findings, all fixed (phase 2)

The dispatched reviewer ReviewPhase2Lens (anthropic/claude-opus-5-5) reviewed f6951cd308..c31a3ab9ff against spec R10-R13 and plan phase 2.

Found correct: the R10 lens text and its wheel copy, R11 under repo, quiet and stealth (fetched-tip base, refusals, key order, comments, empty mapping), the security base check, READ_ONLY_COMMANDS reasoning, the agents-kind bump, and the R13 texts.

Raised p2-r1..p2-r5, all in scope. Each was verified against the code and fixed (ea22c36435, 61c732585f, f686e60964, c0cba144a6), with tests for the code fixes.

Fast tier after the fixes (-n 0): 1956 passed, 715 skipped, exit 0.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-20T23:18:05+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: R12's reset would break test_writing_standards_docs.py, which pinned the repo's own docs-accuracy definition on origin/fr-config (phase 2)

Fixed in ea22c36435; pinned by test_writing_standards_docs.py::test_the_docs_accuracy_lens_is_required_for_every_published_page, which checks the rule and the effective lens both on fr-config as it is and with reset_config applied.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-20T23:18:05+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: .claude/rules/explainers-currency.md still described the old repo-defined docs-accuracy lens (phase 2)

Fixed in 61c732585f; the rule now describes the shipped lens and the path rule, and the OpenCode mirror is regenerated.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-20T23:18:05+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: docs/explainers/01-fr-goal.md said the review-lenses guide has four shipped texts (phase 2)

Fixed in f686e60964; the page now says five texts, and its stamp is updated.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-20T23:18:05+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: An unreadable .fr/lenses.yaml under repo gave a traceback and exit 1 from fr lenses reset, not exit 2 (phase 2)

Fixed in c0cba144a6; pinned by test_lenses_reset.py::test_an_undecodable_file_is_refused_with_exit_2_not_a_traceback and ::test_a_file_it_cannot_write_is_refused_with_exit_2.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-20T23:18:05+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: fr lenses reset had no stealth tree-path test and no writer-error exit test (phase 2)

Fixed in c0cba144a6; pinned by test_lenses_reset.py::test_stealth_reads_and_proposes_the_file_below_the_target_dir and ::test_a_writer_that_fails_is_refused_with_exit_2_and_proposes_nothing (fetch, tip, propose).

<!-- fr:journal kind=decision scope=plan id=p3-config-files-named-in-their-space created=2026-12-20T23:36:11+00:00 phase=3 -->
### p3-config-files-named-in-their-space · decision · A guide that tells the reader to set a key in a `.fr/` file names the configuration space at that mention (phase 3)

`.fr/triage.yaml`, `.fr/profiles.yaml`, `.fr/settings.yaml` and `.fr/verifications/*.yaml`
live on `fr-config` under quiet (`fr.config.migrate.QUIET_FILES` and `quiet_carries`,
`fr.config.space.SPACE_FILES`). The `placement` check does not flag a bare `.fr/` name, so
each guide that sends the reader to edit one (cloud-setup, herdr-control-sessions,
merge-protection, ops, gate-backfill, tester-gate, verification-strategies) now says at
that mention that the file is in the configuration space, `fr-config` under quiet.

<!-- fr:journal kind=decision scope=plan id=p3-repo-only-lifecycle-qualified-in-place created=2026-12-20T23:36:11+00:00 phase=3 -->
### p3-repo-only-lifecycle-qualified-in-place · decision · The ops and tester guides keep their `repo` stage descriptions and say so where quiet and stealth differ (phase 3)

ops.md and tester-gate.md already had an "Under quiet and stealth" section, but the stage
tables, the instance walkers, "What the stage trusts", "When the default branch moved" and
"Where do the records go?" stated the archive, the housekeeping PR and evidence on the ops
branch as the only truth, contradicting that section. Each now says it describes `repo`
and points at the quiet/stealth section (close-out on the artifact branch, no housekeeping
PR: `fr.ops.placement_writes`, `fr.closeout.close_out`), rather than duplicating it.

<!-- fr:journal kind=discovery scope=plan id=p3-driver-serves-quiet-and-stealth-only created=2026-12-20T23:36:11+00:00 phase=3 -->
### p3-driver-serves-quiet-and-stealth-only · discovery · The wave driver and queue refuse a `repo`-placement repo, which merge-protection.md did not say (phase 3)

`fr.triage.placement_gate.SERVED` is `{quiet, stealth}`; the pass, dispatch, adopt and
`fr triage queue add` refuse a repo read as `repo`, naming `fr placement move --to quiet`.
merge-protection.md's "What the wave driver does with it" now says so. Other guides that
mention the driver (cloud-setup, herdr-control-sessions) were left to #2143's scope apart
from where they name a configuration file.

<!-- fr:journal kind=discovery scope=plan id=p3-site-build created=2026-12-20T23:36:11+00:00 phase=3 -->
### p3-site-build · discovery · The site builds in the devcontainer with blog-craft at the pinned ref; the two first-use sections render (phase 3)

blog-craft cloned from github.com/derio-net/blog-craft at `.github/blog-craft.ref`
(3b0c7d0) into the container's /tmp; `uv run --isolated --no-project --with markdown
--with pyyaml python scripts/build-site.py /tmp/site --blog-craft /tmp/blog-craft` built 37
pages, exit 0. guides/docs-currency.html's "Adopt it in your repo" leads with quiet
(`.fr/docs.yaml` on `fr-config`, changed by a pull request into it); guides/epics.html's
"The file" leads with quiet and stealth (`epics/<slug>/` with `epic.md`, `journal.md`,
`closed.yaml`), then `repo` with its archive move.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-20T23:36:11+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

Prose corrections to thirteen Markdown pages, each a local qualification of one statement; no code, and no repeated text worth folding into a shared section.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-20T23:58:33+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · gate-backfill.md said fr plan edit --tick writes a merged feature's plan on the placement branch with no PR under quiet; that plan is frozen (phase 3)

Reviewer ReviewPhase3Guides (in scope: a page this phase owns still misleads about placement). Evidence: docs/gate-backfill.md:108-111 at d1b6493f24.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-20T23:58:33+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · review-lenses.md: 'uses that target's rules' was unqualified; under quiet/stealth the rules are fr-config's tip (phase 3)

Reviewer ReviewPhase3Guides (in scope: a page this phase owns still misleads about placement). Evidence: docs/review-lenses.md:136 at d1b6493f24.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-20T23:58:33+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · ops.md: the git.pr ask paragraph named a housekeeping PR with no placement (phase 3)

Reviewer ReviewPhase3Guides (in scope: a page this phase owns still misleads about placement). Evidence: docs/ops.md:517-522 at d1b6493f24.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-20T23:58:33+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · ops.md: the op-closure rule 'on the ops branch after the recorded head' is repo-only (phase 3)

Reviewer ReviewPhase3Guides (in scope: a page this phase owns still misleads about placement). Evidence: docs/ops.md:536-539 at d1b6493f24.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-20T23:58:33+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · tester-gate.md: the exit table under 'Under quiet and stealth' named archive, fr archive and the housekeeping PR (phase 3)

Reviewer ReviewPhase3Guides (in scope: a page this phase owns still misleads about placement). Evidence: docs/tester-gate.md:74-80 at d1b6493f24.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-20T23:58:33+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · merge-protection.md: issue intake's .fr/triage.yaml was not located, although the disposition said it was (phase 3)

Reviewer ReviewPhase3Guides (in scope: a page this phase owns still misleads about placement). Evidence: docs/merge-protection.md:503 at d1b6493f24.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-20T23:58:33+00:00 phase=3 state=open review_scope=out -->
### p3-r7 · finding [open] (reviewer: out of scope) · origin/main moved: the merge conflicts, and main's new quiet-config text needs the R14 check (phase 3)

Reviewer ReviewPhase3Guides (out of scope: not caused by this change). Evidence: git merge-tree HEAD origin/main at d1b6493f24.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-12-20T23:58:33+00:00 phase=3 -->
### review-p3 · review · Phase 3 review: 6 in-scope and 1 out-of-scope finding; the in-scope ones fixed in ec5a927123 (phase 3)

The dispatched reviewer ReviewPhase3Guides (anthropic/claude-opus-5-5) reviewed d1b6493f24 against spec R1-R4, R3a and R14, reading each changed page whole.

It confirmed: R4 on epics.md, the claims about where configuration lives, the quiet behaviour of the ops gate and tester gate, the lens rules, that R14 kept other text, and that the four unchanged pages are clean.

It raised p3-r1..p3-r6 (in scope; each verified against the code and fixed in ec5a927123) and p3-r7 (out of scope; main was merged in bb86f583fc).

Afterwards, fr docs check reports no placement finding on docs/*.md, the site builds 37 pages, and the fast tier (-n 0) gave 2113 passed, exit 0.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-20T23:58:33+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: gate-backfill.md said fr plan edit --tick writes a merged feature's plan on the placement branch with no PR under quiet; that plan is frozen (phase 3)

Fixed in ec5a927123: gate-backfill.md:108-122 now splits the printed commands by placement: a merged plan's --tick is refused (artifacts/commit.py:719-757, placement/frozen.py:27-50); closeout outcome and set-status record in after-merge/ and push at once; a plan: key is discharged through its owed entry.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-20T23:58:33+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: review-lenses.md: 'uses that target's rules' was unqualified; under quiet/stealth the rules are fr-config's tip (phase 3)

Fixed in ec5a927123: review-lenses.md:136-138 now qualifies it per placement (lenses/rules.py:121-133).

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-20T23:58:33+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: ops.md: the git.pr ask paragraph named a housekeeping PR with no placement (phase 3)

Fixed in ec5a927123: ops.md:517-523 now gives the housekeeping PR as the repo case only, and stage 8's code PR under quiet/stealth.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-20T23:58:33+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: ops.md: the op-closure rule 'on the ops branch after the recorded head' is repo-only (phase 3)

Fixed in ec5a927123: ops.md:537-544 now gives the artifact branch after the artifact pin under quiet/stealth (ops/placement.py:791-816).

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-20T23:58:33+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: tester-gate.md: the exit table under 'Under quiet and stealth' named archive, fr archive and the housekeeping PR (phase 3)

Fixed in ec5a927123: tester-gate.md:74-82: the table now has its own section and gives both placements' exit-1 causes (tester/gate.py:514-521).

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-20T23:58:33+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: merge-protection.md: issue intake's .fr/triage.yaml was not located, although the disposition said it was (phase 3)

Fixed in ec5a927123: merge-protection.md:503-504 now locates it in the configuration space (config/migrate.py:50-58).

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-20T23:58:33+00:00 phase=3 state=open resolves=p3-r7 out_of_scope=true -->
### p3-r7-resolved · finding [out-of-scope] · resolves p3-r7: origin/main moved: the merge conflicts, and main's new quiet-config text needs the R14 check (phase 3)

Not caused by this change: main moved after this branch was cut. It was handled in this phase all the same: merge bb86f583fc took in origin/main with both sides kept (reviewed lines combined, generated blocks regenerated), and main's new owner-grant and epics text was checked under R14. It needed no correction.

<!-- fr:journal kind=decision scope=plan id=p4-driver-pages-name-the-space-once created=2026-12-21T00:26:26+00:00 phase=4 -->
### p4-driver-pages-name-the-space-once · decision · The wave-driver page says once, near its top, that every `.fr/` file it names is in the configuration space (phase 4)

`fr.triage.placement_gate.SERVED` is `{quiet, stealth}`, so every `.fr/triage.yaml` and
`.fr/settings.yaml` key fr-wave-driver.md names (`pr_authors`, `trust_merge_ref`,
`mirrors`, `generated`, `queue.ci`, `environments`, `merge_method`) is on `fr-config`
under quiet. One paragraph before the first figure says so instead of qualifying a
dozen mentions; fr-triage.md, which is not driver-only, qualifies the three keys it
sends the reader to set (`queue:`, `lane_owners`, `triage.state_repo`) where it names them.

<!-- fr:journal kind=decision scope=plan id=p4-collected-closeout-text-removed created=2026-12-21T00:26:26+00:00 phase=4 -->
### p4-collected-closeout-text-removed · decision · fr-wave-driver.md's close-out paragraphs that described the retired collected close-out are removed, not qualified (phase 4)

The driver serves no `repo` repo, and its close-out is `quiet_closeout`, one in-process
write with "no session, no branch, no pull request, no wave or repo to wait for"
(`fr/triage/batch_closeout.py:59-70`). Three statements contradicted the page's own §3:
a migration "before it archives" (`fr.closeout` runs no `fr migrate`), a close-out
session that opens a late pull request which the driver reopens (no revive code
remains), and a close-out that waits for every landed batch of the wave. They were
removed; the `post_merge` restart sentences of the same paragraph stay. The Tidies
item now says the close-out session it closes is one an older driver started
(`fr/triage/batch_drive.py:1335-1349`). Queue-entry wording (`the wave's close-out
stays last`) is #2143's and was left.

<!-- fr:journal kind=discovery scope=plan id=p4-commands-on-fr created=2026-12-21T00:26:26+00:00 phase=4 -->
### p4-commands-on-fr · discovery · Under quiet `fr ops gate` writes on `fr`, `fr debt archive-pr` skips, and only a branch rename refuses (phase 4)

01-fr-goal.md said `fr debt archive-pr`, `fr ops gate` and renaming a branch refuse under
quiet. `fr ops gate` locates the run under any placement (`commands/ops_gate_cmd.py:422`,
`fr.ops.placement_writes`); `fr debt archive-pr` prints `skipped:` and exits 0
(`commands/debt_cmd.py:532-539`); only the rename refuses (`isolation/rename.py:131-138`).

<!-- fr:journal kind=discovery scope=plan id=p4-site-build created=2026-12-21T00:26:26+00:00 phase=4 -->
### p4-site-build · discovery · The site builds 37 pages with blog-craft at the pinned ref; the changed explainers render (phase 4)

blog-craft at `.github/blog-craft.ref` (3b0c7d0) was still in the devcontainer's /tmp;
`uv run --isolated --no-project --with markdown --with pyyaml python scripts/build-site.py
/tmp/site --blog-craft /tmp/blog-craft` built 37 pages, exit 0. fr-init.html's "Where
should fr put its records?" lists the R3a defaults; index.html and fr-wave-driver.html
carry the corrected figure text "post_merge, one fr commit".

<!-- fr:journal kind=discovery scope=plan id=p4-scaffold-quiet-profiles-ignored created=2026-12-21T00:26:26+00:00 phase=4 -->
### p4-scaffold-quiet-profiles-ignored · discovery · Under quiet, `fr init scaffold` writes the profile declaration to `.devcontainer/fr-profiles.yaml`, which fr ignores while `fr-config` exists (phase 4)

`isolation/scaffold.py:772-775` (`profiles_target`) returns the old product path
`.devcontainer/fr-profiles.yaml` while `fr-config` lacks `.fr/profiles.yaml`, and
`config/space.py:632-634` (`_locate`) ignores that old path whenever the configuration
branch is fetched, which `fr settings init` guarantees. So on a fresh quiet repo the
declaration scaffold writes is never read. fr-init.md now states this behaviour and the
fix (carry the entry to `fr-config` by a pull request); the code is not this change's.


(The executor noted this as outside this change; the phase reviewer judges it and raises it as a finding if it holds.)

<!-- fr:journal kind=discovery scope=plan id=p4-quiet-closeout-brief-files-by-hand created=2026-12-21T00:26:26+00:00 phase=4 -->
### p4-quiet-closeout-brief-files-by-hand · discovery · The quiet close-out brief tells the operator to file findings by hand and run `fr archive --branch`, though `fr closeout feature` files them and checks outcomes (phase 4)

`run/closeout.py:397-412` prints, under quiet and stealth, "file each one yourself
(`fr archive --issues` is not available under placement ...)" and `fr archive --branch`,
which checks no outcome; `fr closeout feature` (`commands/closeout_cmd.py:307`) files
the findings and holds on a missing outcome. The fr-goal skill's "Post-merge close-out"
(`plugins/super-fr/skills/fr-goal/SKILL.md:120`) describes only the `repo` housekeeping
flow. 01-fr-goal.md now describes the brief as printed and points at `fr closeout feature`.


(The executor noted this as outside this change; the phase reviewer judges it and raises it as a finding if it holds.)

<!-- fr:journal kind=discovery scope=plan id=p4-status-help-repo-only created=2026-12-21T00:26:26+00:00 phase=4 -->
### p4-status-help-repo-only · discovery · `fr status`'s help says it sweeps docs/fr/plans/ and prints `fr archive <plan-dir>`, the `repo` case (phase 5) (phase 4)

`commands/status_cmd.py:333-340`. The explainer is corrected; whether the help string
reaches the generated CLI tree in docs/reference/cli.md is phase 5's to judge (R3).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-12-21T00:26:26+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

Prose corrections to fifteen explainer pages and one figure, each a local qualification of a statement where it stands; no code, and no repeated text worth folding into a shared section.

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · fr-init.md:53-55, 01-fr-goal.md:1609-1611, fr-isolation.md:258-259 say `fr settings init --stealth` chooses the placement; code writes a target settings file and stealth is always per run (settings/lo (phase 4)

Reviewer ReviewPhase4Explainers: fr-init.md:53-55, 01-fr-goal.md:1609-1611, fr-isolation.md:258-259 say `fr settings init --stealth` chooses the placement; code writes a target settings file and stealth is always per run (settings/load.py:290-297)

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · 01-fr-goal.md:424,1199-1200,2210-2211 say the PR body links the run record under quiet; it links spec and plan _meta.yaml only (record/pr_body.py:2095-2155) (phase 4)

Reviewer ReviewPhase4Explainers: 01-fr-goal.md:424,1199-1200,2210-2211 say the PR body links the run record under quiet; it links spec and plan _meta.yaml only (record/pr_body.py:2095-2155)

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · fr-acceptance.md:301-303 gives $FR_ARTIFACT_ROOT/docs/acceptance/report.html; from a workspace the report lands under the feature dir (paths.py:258-276, acceptance_cmd.py:279) (phase 4)

Reviewer ReviewPhase4Explainers: fr-acceptance.md:301-303 gives $FR_ARTIFACT_ROOT/docs/acceptance/report.html; from a workspace the report lands under the feature dir (paths.py:258-276, acceptance_cmd.py:279)

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · fr-debugging.md:48-50 says a batch driver reads the run "under repo from the pull request"; the batch engine refuses repo (triage/placement_gate.py:44-55) (phase 4)

Reviewer ReviewPhase4Explainers: fr-debugging.md:48-50 says a batch driver reads the run "under repo from the pull request"; the batch engine refuses repo (triage/placement_gate.py:44-55)

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · fr-wave-driver.md deletions are true but silently settle #2143 r13/r14 against the spec's "does not claim"; record it on #2143 and the PR; line 98 "wave's close-out stays last" left behind (phase 4)

Reviewer ReviewPhase4Explainers: fr-wave-driver.md deletions are true but silently settle #2143 r13/r14 against the spec's "does not claim"; record it on #2143 and the PR; line 98 "wave's close-out stays last" left behind

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · wave-of-batches.svg:48 label "post_merge, one fr commit" (~188 px mono at 12.5 px from x=274) overruns its panel edge at x=460; shorten it (phase 4)

Reviewer ReviewPhase4Explainers: wave-of-batches.svg:48 label "post_merge, one fr commit" (~188 px mono at 12.5 px from x=274) overruns its panel edge at x=460; shorten it

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · index.md's isolation-boundary figure says "every edit lands here" in the worktree; under quiet spec/plan edits land in the fr worktree; disposition missed it (phase 4)

Reviewer ReviewPhase4Explainers: index.md's isolation-boundary figure says "every edit lands here" in the worktree; under quiet spec/plan edits land in the fr worktree; disposition missed it

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · fr-progress.md:49-51 says the merge is recorded on the `fr` branch under quiet and stealth; stealth records on the tracking branch (phase 4)

Reviewer ReviewPhase4Explainers: fr-progress.md:49-51 says the merge is recorded on the `fr` branch under quiet and stealth; stealth records on the tracking branch

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=out -->
### p4-r9 · finding [open] (reviewer: out of scope) · under quiet, fr init scaffold writes .devcontainer/fr-profiles.yaml, which located() ignores while fr-config is fetched (scaffold.py:772-775, config/space.py:631-633) (phase 4)

Reviewer ReviewPhase4Explainers: under quiet, fr init scaffold writes .devcontainer/fr-profiles.yaml, which located() ignores while fr-config is fetched (scaffold.py:772-775, config/space.py:631-633)

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-12-21T00:40:54+00:00 phase=4 state=open review_scope=out -->
### p4-r10 · finding [open] (reviewer: out of scope) · quiet close-out brief says to file findings by hand and run fr archive --branch (run/closeout.py:398-411), never naming fr closeout feature, which files them (closeout.py:1592-1600) (phase 4)

Reviewer ReviewPhase4Explainers: quiet close-out brief says to file findings by hand and run fr archive --branch (run/closeout.py:398-411), never naming fr closeout feature, which files them (closeout.py:1592-1600)

<!-- fr:journal kind=decision scope=plan id=p4-overlap-2143 created=2026-12-21T00:40:54+00:00 phase=4 -->
### p4-overlap-2143 · decision · fr-wave-driver.md's removed collected-close-out paragraphs settle #2143's l-docs-accuracy-r13 and r14 text; r12 stays with #2143 (phase 4)

The three removed paragraphs described the retired collected close-out (repo's path) and contradicted the page's own section 3 and triage/batch_closeout.py:59-70 / closeout.py:1592-1630. Removing them is a placement correction. They are the passages #2143 lists as l-docs-accuracy-r13 and r14. This change does not claim #2143's closure; its owner decides. Line 98 ('the wave's close-out stays last', #2143 r12) is untouched here.

<!-- fr:journal kind=review scope=plan id=review-p4 created=2026-12-21T00:40:54+00:00 phase=4 -->
### review-p4 · review · Phase 4 review: 8 in-scope findings fixed or recorded, 2 out of scope (phase 4)

The dispatched reviewer ReviewPhase4Explainers (anthropic/claude-opus-5-5) reviewed d0a2b5a57d against spec R1-R4, R3a and R14, reading each changed explainer in full.

It confirmed: the fr-init R3a list, scaffold, run/usage/shape names, close-out brief, archive-pr, rename, gate pass, hooks, acceptance init, the driver's placement gate, R14 kept, and that the deletion is true to the code.

It raised p4-r1..r8 (in scope) and p4-r9, r10 (out of scope: existing code defects the executor noted). All seven in-scope text fixes are in f607dde85e, and p4-r5 is recorded as decision p4-overlap-2143.

Afterwards: no placement or stale finding on the explainers; site build 37 pages; fast tier (-n 0) 2386 passed, exit 0.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: fr-init.md:53-55, 01-fr-goal.md:1609-1611, fr-isolation.md:258-259 say `fr settings init --stealth` chooses the placement; code writes a target settings file and stealth is always per run (settings/lo (phase 4)

f607dde85e: fr-init.md has a separate Stealth item, and 01-fr-goal.md and fr-isolation.md say --stealth only writes a stealth target's settings and that stealth is chosen per run (settings_cmd.py:357-363, settings/load.py:290-297). Spec R3a is reworded to match.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: 01-fr-goal.md:424,1199-1200,2210-2211 say the PR body links the run record under quiet; it links spec and plan _meta.yaml only (record/pr_body.py:2095-2155) (phase 4)

f607dde85e: 01-fr-goal.md now puts the run record in $FR_RUNS_DIR/<run>/, beside the spec and plan the PR body links (pr_body.py:2095-2155).

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: fr-acceptance.md:301-303 gives $FR_ARTIFACT_ROOT/docs/acceptance/report.html; from a workspace the report lands under the feature dir (paths.py:258-276, acceptance_cmd.py:279) (phase 4)

f607dde85e: fr-acceptance.md now gives both report paths and says the command prints the path (paths.py:258-276, acceptance_cmd.py:279-280).

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: fr-debugging.md:48-50 says a batch driver reads the run "under repo from the pull request"; the batch engine refuses repo (triage/placement_gate.py:44-55) (phase 4)

f607dde85e: fr-debugging.md drops the repo clause; the driver serves quiet and stealth only (placement_gate.py:44-55).

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: fr-wave-driver.md deletions are true but silently settle #2143 r13/r14 against the spec's "does not claim"; record it on #2143 and the PR; line 98 "wave's close-out stays last" left behind (phase 4)

Recorded rather than reworked: the deletion is kept as a true placement correction. Decision p4-overlap-2143 (this record) and the PR body name #2143's l-docs-accuracy-r13 and r14 as settled by these paragraphs' removal, without claiming #2143's closure. fr-wave-driver.md:98 (#2143 r12) is left to #2143 untouched, and the operator's orchestrator is told so the #2143 owner can update its line references.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: wave-of-batches.svg:48 label "post_merge, one fr commit" (~188 px mono at 12.5 px from x=274) overruns its panel edge at x=460; shorten it (phase 4)

f607dde85e: the wave-of-batches labels are shortened (wide 'post_merge, one commit'; narrow 'post_merge, then one commit'). test_build_site passes.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: index.md's isolation-boundary figure says "every edit lands here" in the worktree; under quiet spec/plan edits land in the fr worktree; disposition missed it (phase 4)

f607dde85e: the isolation-boundary svgs say 'every code edit lands', in the text and the <title>.

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: fr-progress.md:49-51 says the merge is recorded on the `fr` branch under quiet and stealth; stealth records on the tracking branch (phase 4)

f607dde85e: fr-progress.md says the merge is recorded on the placement branch (fr under quiet, the tracking branch under stealth) (placement/ledger.py:188-192).

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=open resolves=p4-r9 out_of_scope=true -->
### p4-r9-resolved · finding [out-of-scope] · resolves p4-r9: under quiet, fr init scaffold writes .devcontainer/fr-profiles.yaml, which located() ignores while fr-config is fetched (scaffold.py:772-775, config/space.py:631-633) (phase 4)

Existing behaviour of fr init scaffold under quiet (isolation/scaffold.py:772-775, config/space.py:631-633), not caused by this docs change. fr-init.md now documents it truthfully. The code fix is a separate change, filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-12-21T00:40:54+00:00 phase=4 state=open resolves=p4-r10 out_of_scope=true -->
### p4-r10-resolved · finding [out-of-scope] · resolves p4-r10: quiet close-out brief says to file findings by hand and run fr archive --branch (run/closeout.py:398-411), never naming fr closeout feature, which files them (closeout.py:1592-1600) (phase 4)

Existing close-out brief text in run/closeout.py:398-411, not caused by this change. 01-fr-goal.md now describes both paths. Changing the brief is a code change outside this docs workstream, filed at deliver.

<!-- fr:journal kind=decision scope=plan id=p5-help-strings-name-the-placement created=2026-12-21T01:02:22+00:00 phase=5 -->
### p5-help-strings-name-the-placement · decision · Eight help lines in the generated CLI tree say which placement their path, move or commit holds for, and `settings init --stealth` names `<branch>-config` (phase 5)

R3: the false claims of `docs/reference/cli.md`'s generated tree were fixed in their source,
text only, then regenerated with `scripts/sync-readme.py` (README's `fr archive` cell too):

- `fr archive` (`cli.py` help=): moved plans to `implemented/` with no placement; under quiet
  and stealth it refuses without `--branch`, and `--branch` records `merged:` and moves nothing
  (`commands/archive_cmd.py:1364-1371`, `_record_merged`).
- `fr acceptance init`: "Scaffold matrix + CI workflow ..."; under quiet and stealth
  `_init_quiet` scaffolds nothing (`commands/acceptance_cmd.py:1279-1313`).
- `fr init scaffold`: "Write and commit ... (.fr/profiles.yaml)"; under quiet nothing is committed
  (`isolation/scaffold.py:721-737`) and the entry goes to `.devcontainer/fr-profiles.yaml` until
  `fr-config` holds `.fr/profiles.yaml`, then it refuses (`scaffold.py:759-782`); stealth refuses
  (`commands/init_cmd.py` `_refuse_under_stealth`). The paths are now code-formatted, so
  `<profile>` no longer renders as a raw HTML tag on the site.
- `fr init agents`: "and commit them"; `commit_paths` commits nothing under quiet
  (`scaffold.py:740-746`), and stealth refuses.
- `fr journal add`: `docs/fr/journals/<slug>.md`; under quiet and stealth a journal is a file of
  the feature's (or epic's) directory (`artifacts/clean_layout.py:100-114,337-347`).
- `fr run cost`: `docs/fr/usage/<run>.yaml`, then `implemented/usage/`; under quiet and stealth
  the after-merge file, then the run's own `usage.yaml` (`usage/file.py:216-226`).
- `fr usage backfill`: `implemented/usage/<run>.yaml`; under quiet and stealth the merged
  feature's `after-merge/usage/<run>.yaml` (`usage/backfill.py:89-115`).
- `fr debt archive-pr`: under quiet and stealth it prints `skipped:` and exits 0
  (`commands/debt_cmd.py:530-540`).
- `fr settings init --stealth` (option help, not in the tree; Main's added item): it wrote
  "on the stealth tracking branch <repo>@<branch>"; `init_stealth` writes
  `<target-dir>/.fr/settings.yaml` on the tracking repo's `<branch>-config`
  (`commands/settings_cmd.py:357-417`, `config/space.py:426-454`), and stealth is chosen per run.

No test asserted any of the old texts.

<!-- fr:journal kind=decision scope=plan id=p5-acceptance-old-layouts-heading created=2026-12-21T01:02:22+00:00 phase=5 -->
### p5-acceptance-old-layouts-heading · decision · acceptance-matrix.md keeps the old matrix and `-design` fragment migrations under a `repo` heading, and moves the settings key above it (phase 5)

The single `docs/acceptance/matrix.yaml` and the `<slug>-design.yaml` fragments are product files
of the `repo` layout from earlier fr versions. Five paragraphs describe migrating them; one
`### Older layouts (the `repo` placement)` heading qualifies them all instead of five inline
qualifiers. The `artifacts.acceptance: off` paragraph, which holds for every placement, moved
above the heading and names its configuration space.

<!-- fr:journal kind=discovery scope=plan id=p5-status-help-not-in-tree created=2026-12-21T01:02:22+00:00 phase=5 -->
### p5-status-help-not-in-tree · discovery · `fr status`'s repo-only docstring reaches neither `--help` nor the CLI tree (judges p4-status-help-repo-only) (phase 5)

`cli.py:141` registers `status` with `help="Read-only plan report (allowlist-safe; never mutates)."`,
which typer shows instead of the docstring at `commands/status_cmd.py:331-340` (sweeps
`docs/fr/plans/`, prints `fr archive <plan-dir>`). The generated tree carries the help= line, which is
true under every placement, so R3 owes no change; the docstring is dead text a reader of the code sees.

<!-- fr:journal kind=discovery scope=plan id=p5-option-help-repo-paths created=2026-12-21T01:02:22+00:00 phase=5 -->
### p5-option-help-repo-paths · discovery · Two option helps outside the generated sections still give the `repo` path only (phase 5)

`fr acceptance report --out` says the default is `docs/acceptance/report.html` (`commands/acceptance_cmd.py:248-253`),
though under quiet the report lands below the feature's directory in the `fr` worktree
(`acceptance_cmd.py:279-284`). `fr acceptance add --feature` names the fragment as
`docs/acceptance/features/<feature>.yaml` (`acceptance_cmd.py:1193-1196`). Neither reaches
`docs/reference/cli.md` or the README (the tree takes a command's first help paragraph only), so R3
does not cover them; left for the phase reviewer to judge.

<!-- fr:journal kind=discovery scope=plan id=p5-readme-prose-archives created=2026-12-21T01:02:22+00:00 phase=5 -->
### p5-readme-prose-archives · discovery · README's quick-start says the close-out "archives the plan", the `repo` case; README is not a docs page (phase 5)

`README.md:47-48` ("the close-out, which archives the plan and removes the workspace") is prose
outside the generated blocks, and README is not among `.fr/docs.yaml`'s pages, so neither the check
nor this phase covers it. Under quiet and stealth a close-out records the merge and moves nothing
(`commands/archive_cmd.py:1364-1371`, `fr closeout feature`).

<!-- fr:journal kind=discovery scope=plan id=p5-site-build created=2026-12-21T01:02:22+00:00 phase=5 -->
### p5-site-build · discovery · The site builds 37 pages; the changed reference pages render (phase 5)

`uv run --isolated --no-project --with markdown --with pyyaml python scripts/build-site.py /tmp/site
--blog-craft /tmp/blog-craft` in the devcontainer: 37 pages, exit 0. Read as text:
reference/plan-model.html (placement-first opening and the folder section), acceptance-matrix.html
(fragment, fold, Older layouts heading, init comment, pins, debt token), components.html,
dispatch-lifecycle.html, workflow-shapes.html and cli.html (the `fr archive` row and the nine help
lines; `fr init scaffold` now renders `<code>.devcontainer/&lt;profile&gt;/</code>`).

<!-- fr:journal kind=finding scope=plan id=p5-lenses-reset-unclassified created=2026-12-21T01:02:22+00:00 phase=5 state=fixed review_scope=in -->
### p5-lenses-reset-unclassified · finding [fixed] (reviewer: in scope) · `fr lenses reset` (phase 2) was in neither READS nor the writers, so the fast tier's test_every_command_is_a_decision failed (phase 5)

`tests/unit/test_unconverted_refusal.py::test_every_command_is_a_decision` (from main's
fr-branch-layout R19) makes every command a decision in `fr.placement.modes`. `lenses reset`
was unlisted, so `writes("lenses reset")` was true and the test's `WRITES` set did not hold it.
It writes only `.fr/lenses.yaml`: in the checkout under `repo`, or through the configuration
branch's change PR under quiet and stealth (`commands/lenses_cmd.py:263-266`), never the placement
branch, like `repos sync` and `settings init`. b5bc4fe6af lists it in `READS` with that reason;
the module's tests and the lenses tests pass (52 passed).

<!-- fr:journal kind=discovery scope=plan id=p5-docs-check-clean created=2026-12-21T01:02:22+00:00 phase=5 -->
### p5-docs-check-clean · discovery · `fr docs check --base origin/main`: 37 pages current, exit 0 (phase 5)

No placement, stale or structure finding remains on any page after commits ff90174467,
ea64f9f8d8, c487d926d7 and b5bc4fe6af. The change fragment is recorded with `fr change add
--bump minor` (features/2026-12/docs-placement-accuracy/change.yaml on `fr`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t2 created=2026-12-21T01:02:22+00:00 phase=5 -->
### no-refactor-p5-t2 · discovery · no-refactor-because P5.T2 (phase 5)

Prose and help-text corrections, each a local qualification where the statement stands; the help strings stay one docstring or help= each, with no repeated text to fold.

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-12-21T01:14:44+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · `fr acceptance report` help (acceptance_cmd.py:260, cli.md:106) says "to a file git ignores", false under quiet; contradicts acceptance-matrix.md:244,261 (which also omits stealth) (phase 5)

Reviewer ReviewPhase5Reference: `fr acceptance report` help (acceptance_cmd.py:260, cli.md:106) says "to a file git ignores", false under quiet; contradicts acceptance-matrix.md:244,261 (which also omits stealth)

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-12-21T01:14:44+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · `fr init scaffold` help (init_cmd.py:93-98) points quiet users at `.devcontainer/fr-profiles.yaml`, which fr ignores while fr-config exists, and keeps the repo-only "commit lets isolation up see it" (phase 5)

Reviewer ReviewPhase5Reference: `fr init scaffold` help (init_cmd.py:93-98) points quiet users at `.devcontainer/fr-profiles.yaml`, which fr ignores while fr-config exists, and keeps the repo-only "commit lets isolation up see it"

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-12-21T01:14:44+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · `fr init validator-wrapper` help (init_cmd.py:208, cli.md:148) omits that it is refused under stealth, unlike its edited siblings (phase 5)

Reviewer ReviewPhase5Reference: `fr init validator-wrapper` help (init_cmd.py:208, cli.md:148) omits that it is refused under stealth, unlike its edited siblings

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-12-21T01:14:44+00:00 phase=5 state=open review_scope=out -->
### p5-r4 · finding [open] (reviewer: out of scope) · `fr status` docstring names docs/fr/plans/ but cli.py:141 help= hides it from every reader (phase 5)

Reviewer ReviewPhase5Reference: `fr status` docstring names docs/fr/plans/ but cli.py:141 help= hides it from every reader

<!-- fr:journal kind=finding scope=plan id=p5-r5 created=2026-12-21T01:14:44+00:00 phase=5 state=open review_scope=out -->
### p5-r5 · finding [open] (reviewer: out of scope) · `acceptance report --out` and `add --feature` option help still name repo paths; not on any page, untouched here (phase 5)

Reviewer ReviewPhase5Reference: `acceptance report --out` and `add --feature` option help still name repo paths; not on any page, untouched here

<!-- fr:journal kind=finding scope=plan id=p5-r6 created=2026-12-21T01:14:44+00:00 phase=5 state=open review_scope=out -->
### p5-r6 · finding [open] (reviewer: out of scope) · README:47-48 says close-out "archives the plan"; README prose is not a docs.yaml page (phase 5)

Reviewer ReviewPhase5Reference: README:47-48 says close-out "archives the plan"; README prose is not a docs.yaml page

<!-- fr:journal kind=review scope=plan id=review-p5 created=2026-12-21T01:14:44+00:00 phase=5 -->
### review-p5 · review · Phase 5 review: 3 in-scope findings fixed in ea98a73d8a, 3 out of scope (phase 5)

Dispatched reviewer ReviewPhase5Reference (anthropic/claude-opus-5-5) reviewed f607dde85e..b5bc4fe6af against spec R1-R4, R3, the corrected R3a and R14.

Verified: every changed help string and page claim against the code (archive, acceptance init, init scaffold/agents, journal add, run cost, usage backfill, debt archive-pr, settings init --stealth's <branch>-config destination); help edits change text only; fr lenses reset belongs in modes.READS; R14 holds.

Raised p5-r1..r3 (in scope; fixed in ea98a73d8a) and p5-r4..r6 (out of scope).

Afterwards: fr docs check reports 37 pages current, exit 0; sync-readme --check is in sync; fast tier (-n 0) 1836 passed, exit 0, plus the changed commands' tests, 138 passed.

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-12-21T01:14:44+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: `fr acceptance report` help (acceptance_cmd.py:260, cli.md:106) says "to a file git ignores", false under quiet; contradicts acceptance-matrix.md:244,261 (which also omits stealth) (phase 5)

ea98a73d8a: the first line of fr acceptance report's help, its second paragraph and its --out help now say the file is git-ignored in the checkout under repo, in the fr worktree under quiet, and in the tracking clone under stealth (artifact_root -> space_for -> stealth_space), and that the command prints the path; acceptance-matrix.md:261 gives the stealth case; cli.md is regenerated.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-12-21T01:14:44+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: `fr init scaffold` help (init_cmd.py:93-98) points quiet users at `.devcontainer/fr-profiles.yaml`, which fr ignores while fr-config exists, and keeps the repo-only "commit lets isolation up see it" (phase 5)

ea98a73d8a: the fr init scaffold help now says fr ignores .devcontainer/fr-profiles.yaml while fr-config exists, that the entry is carried to fr-config's .fr/profiles.yaml by a pull request, and that 'the commit lets fr isolation up see it' is the repo case.

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-12-21T01:14:44+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: `fr init validator-wrapper` help (init_cmd.py:208, cli.md:148) omits that it is refused under stealth, unlike its edited siblings (phase 5)

ea98a73d8a: the fr init validator-wrapper help now says it is refused under stealth.

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-12-21T01:14:44+00:00 phase=5 state=open resolves=p5-r4 out_of_scope=true -->
### p5-r4-resolved · finding [out-of-scope] · resolves p5-r4: `fr status` docstring names docs/fr/plans/ but cli.py:141 help= hides it from every reader (phase 5)

status_cmd.py's docstring is overridden by cli.py:141's help=, so no reader sees it; the text predates this change. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved created=2026-12-21T01:14:44+00:00 phase=5 state=open resolves=p5-r5 out_of_scope=true -->
### p5-r5-resolved · finding [out-of-scope] · resolves p5-r5: `acceptance report --out` and `add --feature` option help still name repo paths; not on any page, untouched here (phase 5)

The acceptance report --out help was qualified in ea98a73d8a as part of p5-r1. The add --feature option help predates this change and reaches no page. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p5-r6-resolved created=2026-12-21T01:14:44+00:00 phase=5 state=open resolves=p5-r6 out_of_scope=true -->
### p5-r6-resolved · finding [out-of-scope] · resolves p5-r6: README:47-48 says close-out "archives the plan"; README prose is not a docs.yaml page (phase 5)

README prose is neither a docs.yaml page nor generated text, and its wording predates this change. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · placement scan treats an unclosed `<!--` in a code span as a comment, so the rest of the page is never checked and passes silently

Lens reviewer LensErrors: placement scan treats an unclosed `<!--` in a code span as a comment, so the rest of the page is never checked and passes silently

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · R6's COMMIT regex (MULTILINE ^ over newline-joined lines) reads a wrapped noun "commit" at a line start as an instruction, a false placement finding; the noun tests are single-line only

Lens reviewer LensTests: R6's COMMIT regex (MULTILINE ^ over newline-joined lines) reads a wrapped noun "commit" at a line start as an instruction, a false placement finding; the noun tests are single-line only

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The unit splitter misses setext headings (false finding under a qualifying heading) and pipe-less GFM table rows (one paragraph, a header qualifier covers every row); no test uses either form

Lens reviewer LensTests: The unit splitter misses setext headings (false finding under a qualifying heading) and pipe-less GFM table rows (one paragraph, a header qualifier covers every row); no test uses either form

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · CONFIG_FILE's lookbehind skips `./.fr/<file>`, so `git add ./.fr/docs.yaml` gives no R6 finding; no test uses that spelling

Lens reviewer LensTests: CONFIG_FILE's lookbehind skips `./.fr/<file>`, so `git add ./.fr/docs.yaml` gives no R6 finding; no test uses that spelling

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · No test makes deliver's docs_witness report a placement finding; the derived-verdict stub ignores the placement, so a wrong value passed by derived.py passes every test

Lens reviewer LensTests: No test makes deliver's docs_witness report a placement finding; the derived-verdict stub ignores the placement, so a wrong value passed by derived.py passes every test

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · fr lenses reset's symlink refusal (the write-outside-the-checkout guard) and its unreadable-placement refusal have no test

Lens reviewer LensTests: fr lenses reset's symlink refusal (the write-outside-the-checkout guard) and its unreadable-placement refusal have no test

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · placement.py COMMIT regex reads a hard-wrapped noun "commit" at line start as an instruction, so a true page gets a false `placement` finding (exit 1)

Lens reviewer LensDocsAccuracy: placement.py COMMIT regex reads a hard-wrapped noun "commit" at line start as an instruction, so a true page gets a false `placement` finding (exit 1)

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/tester-gate.md:110-111 still says the git.pr: ask write is the housekeeping PR, with no placement; under quiet and stealth there is none (tester/gate.py:497-529)

Lens reviewer LensDocsAccuracy: docs/tester-gate.md:110-111 still says the git.pr: ask write is the housekeeping PR, with no placement; under quiet and stealth there is none (tester/gate.py:497-529)

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · the shipped docs-currency rule says the commit-a-.fr/-file finding covers table rows and block quotes; the code checks only paragraphs, list items and fences

Lens reviewer LensDocsAccuracy: the shipped docs-currency rule says the commit-a-.fr/-file finding covers table rows and block quotes; the code checks only paragraphs, list items and fences

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-21T01:33:54+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · the shape file says docs/*.md (9 of 13), but the feature diff changes 10 of the 13 guides

Lens reviewer LensDocsAccuracy: the shape file says docs/*.md (9 of 13), but the feature diff changes 10 of the 13 guides

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-21T01:33:54+00:00 -->
### review-lenses · review · Lens review: security none; errors 1, tests 5, docs-accuracy 4, all in scope and fixed

One dispatched reviewer per lens (anthropic/claude-opus-5-5), over e4ab39b9a8..HEAD plus the shape file. LensSecurity: none; reset's base and writes, placement scan input and exemptions are sound; the merge-early risk is handled by the owed entry at deliver. LensErrors: l-errors-r1. LensTests: l-tests-r1..r5. LensDocsAccuracy: l-docs-accuracy-r1..r4 (r1 duplicates l-tests-r1). All fixed with tests where code: d10438bffe, 72838e81f6, eaa95a21b6, 8290eef6ba; shape.md corrected. After: fr docs check 37 pages current (exit 0); fast tier (-n 0) 2147 passed, exit 0.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: placement scan treats an unclosed `<!--` in a code span as a comment, so the rest of the page is never checked and passes silently

d10438bffe: `<!--` inside an inline code span no longer opens a comment; tests test_an_unclosed_comment_opener_in_a_code_span_hides_nothing and test_a_comment_after_a_code_span_on_the_same_line_is_still_blanked.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: R6's COMMIT regex (MULTILINE ^ over newline-joined lines) reads a wrapped noun "commit" at a line start as an instruction, a false placement finding; the noun tests are single-line only

d10438bffe: a unit's wrapped lines are joined with spaces before the commit match; tests test_a_wrapped_noun_commit_at_a_line_start_is_not_an_instruction and test_a_wrapped_imperative_commit_is_still_an_instruction.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The unit splitter misses setext headings (false finding under a qualifying heading) and pipe-less GFM table rows (one paragraph, a header qualifier covers every row); no test uses either form

d10438bffe: setext headings join the heading chain, and pipe-less table rows are units; tests test_a_setext_heading_qualifies_the_units_below_it, test_each_row_of_a_pipeless_table_is_its_own_unit and test_the_paragraph_before_a_pipeless_table_introduces_it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: CONFIG_FILE's lookbehind skips `./.fr/<file>`, so `git add ./.fr/docs.yaml` gives no R6 finding; no test uses that spelling

d10438bffe: CONFIG_FILE accepts a leading ./; test test_a_dot_slash_config_path_is_a_config_path.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: No test makes deliver's docs_witness report a placement finding; the derived-verdict stub ignores the placement, so a wrong value passed by derived.py passes every test

72838e81f6: test_docs_quiet_config.py::test_delivers_docs_witness_refuses_an_unqualified_page_in_a_quiet_repo, shown to fail when derived.py passes 'repo'.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: fr lenses reset's symlink refusal (the write-outside-the-checkout guard) and its unreadable-placement refusal have no test

72838e81f6: test_lenses_reset.py::test_a_symlinked_config_is_refused_and_nothing_is_written and ::test_an_unreadable_placement_is_refused_and_nothing_is_written, each shown to fail when its guard is removed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: placement.py COMMIT regex reads a hard-wrapped noun "commit" at line start as an instruction, so a true page gets a false `placement` finding (exit 1)

d10438bffe and eaa95a21b6: the same fix as l-tests-r1; this reviewer's example is in test_a_wrapped_noun_commit_at_a_line_start_is_not_an_instruction.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/tester-gate.md:110-111 still says the git.pr: ask write is the housekeeping PR, with no placement; under quiet and stealth there is none (tester/gate.py:497-529)

8290eef6ba: tester-gate.md gives the housekeeping PR as the repo case only; under quiet and stealth the last walker closes out (tester/gate.py:497-529).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: the shipped docs-currency rule says the commit-a-.fr/-file finding covers table rows and block quotes; the code checks only paragraphs, list items and fences

8290eef6ba: the shipped rule now says the .fr/ commit finding covers a list, paragraph or fenced block; the mirrors are synced.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-21T01:33:54+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: the shape file says docs/*.md (9 of 13), but the feature diff changes 10 of the 13 guides

shape.md now counts 10 of 13 guides; the correction was committed to fr through the operator's lock-protected checkpoint, as the R3a spec edit was.

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved-2 created=2026-12-21T01:37:52+00:00 phase=4 state=open resolves=p4-r9 tracked_by=https://github.com/derio-net/super-fr/issues/2147 -->
### p4-r9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2147] · resolves p4-r9: under quiet, fr init scaffold writes .devcontainer/fr-profiles.yaml, which located() ignores while fr-config is fetched (scaffold.py:772-775, config/space.py:631-633) (phase 4)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2147.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved-2 created=2026-12-21T01:37:52+00:00 phase=4 state=open resolves=p4-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2148 -->
### p4-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2148] · resolves p4-r10: quiet close-out brief says to file findings by hand and run fr archive --branch (run/closeout.py:398-411), never naming fr closeout feature, which files them (closeout.py:1592-1600) (phase 4)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2148.

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved-2 created=2026-12-21T01:37:52+00:00 phase=5 state=open resolves=p5-r4 tracked_by=https://github.com/derio-net/super-fr/issues/2149 -->
### p5-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2149] · resolves p5-r4: `fr status` docstring names docs/fr/plans/ but cli.py:141 help= hides it from every reader (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2149.

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved-2 created=2026-12-21T01:37:52+00:00 phase=5 state=open resolves=p5-r5 tracked_by=https://github.com/derio-net/super-fr/issues/2150 -->
### p5-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2150] · resolves p5-r5: `acceptance report --out` and `add --feature` option help still name repo paths; not on any page, untouched here (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2150.

<!-- fr:journal kind=finding scope=plan id=p5-r6-resolved-2 created=2026-12-21T01:37:52+00:00 phase=5 state=open resolves=p5-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2151 -->
### p5-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2151] · resolves p5-r6: README:47-48 says close-out "archives the plan"; README prose is not a docs.yaml page (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2151.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved-2 created=2026-12-21T04:41:22+00:00 state=fixed resolves=p3-r7 answered_by=operator -->
### p3-r7-resolved-2 · finding [fixed] · resolves p3-r7: origin/main moved: the merge conflicts, and main's new quiet-config text needs the R14 check

The operator answered the deliver question (omp ask, this session): mark fixed. Merge bb86f583fc took in origin/main with both sides kept, and the R14 check of main's new quiet-config and epics text found nothing to correct.
