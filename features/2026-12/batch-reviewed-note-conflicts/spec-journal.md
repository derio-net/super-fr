<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-reviewed-note-conflicts

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-24T16:21:52+00:00 input=true -->
### operator-brief · discovery · The operator's brief, batch reviewed-note-conflicts

batch reviewed-note-conflicts

Batch `reviewed-note-conflicts` of derio-net/super-fr: 1 issues, delivered as ONE pull request.

Batch title: Two PRs that restamp one page no longer conflict

super-fr#2182
Docs pages: every PR that restamps a page edits the same reviewed line, so parallel PRs conflict
Every restamp edits one shared `reviewed:` line, so any two PRs touching a page's covered code conflict. Seen on #2162, #2167 and 17 pages of #2141; each resolution voids approvals.
Note: Land it while no other PR is open: it rewrites most pages. Keep `fr docs check` as strict.

Why these belong together: Only #2182. First of wave 37 and alone: it changes how docs pages carry their review stamp, so it touches most pages. Two PRs that only restamp a page must merge without a conflict in git and on the forge, and the check must stay as strict. Propose the format to the operator in the question round. Focused tests, the bounded tier and CI. New sessions on Opus only. Leave the PR draft; never approve or merge.

The issue's "Wanted":
- Two PRs that only restamp the same page merge without a conflict, in git and on the forge.
- The check stays as strict: a covered change still needs a page edit or a new stamp from that PR.
- Old pages stay readable, with a migration or a tolerant reader. History that git already holds need not stay in the page.
The design is open. A stamp kept outside the page, one file per change like `.changes/`, is one option.

<!-- fr:journal kind=decision scope=spec id=q1-stamp-format created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q1-stamp-format · decision · A stamp is one file per pull request, .docs-reviews/<branch-slug>.yaml

Question 1. Chosen over one file per page and pull request (17 files for 17 pages) and a commit trailer (not in the diff, lost by a squash).

<!-- fr:journal kind=decision scope=spec id=q2-old-line created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q2-old-line · decision · The reviewed line leaves this repo's pages and stays readable elsewhere

Question 2. A test here keeps it from coming back. Accepted cost - an installed fr 11.4 reports these pages as bad until the release is installed; `uv run fr` works.

<!-- fr:journal kind=decision scope=spec id=q3-cleanup created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q3-cleanup · decision · No automatic cleanup, and the check refuses a pull request that deletes and adds stamps

Question 3. A scratch-repo test showed why: two branches that each delete the same old stamp and add a similar one conflict as rename/rename. Two that only add, or one that only deletes, merge cleanly.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q4-verification · decision · Verified by candidate, with no post-merge gate

Question 4. A scenario over real git branches with the installed build.

<!-- fr:journal kind=decision scope=spec id=q5-shape created=2026-12-24T16:21:52+00:00 decided_by=operator -->
### q5-shape · decision · The run takes fr-goal-light

Question 5. One agentic phase; spec and plan get one combined review.

<!-- fr:journal kind=discovery scope=spec id=mixed-rule-and-the-queue created=2026-12-24T16:21:52+00:00 -->
### mixed-rule-and-the-queue · discovery · The refuse-mix rule must judge one pull request, not a queue combination

ci.yml's docs-check runs `fr docs check` with no --base on pushes to fr-queue branches, and that diffs the combination of several pull requests against main. One of them may delete stamps while another adds some, so R5 reports the finding only with --base and at deliver.

<!-- fr:journal kind=finding scope=spec id=attempt1-s1 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s1 · finding [open] (reviewer: in scope) · Editing a stamp file that already exists counts as new, which brings the conflicts back

Returned as s1 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: consistency
target: spec
evidence: spec R2 and "What is new" (`stamps(files at HEAD whose blob differs from the merge base's) - stamps(merge base)`); R4; q3-cleanup; plan P1.T2.S1 ("a changed or added entry of a changed file" is new)
scope: this change defines which stamps count, and it makes R4 false in a case it allows
Under R2 and the plan, a PR can edit a `.docs-reviews/*.yaml` that is already on the merge base (another PR's merged stamp, or one left by a reused branch name), and its new entry counts. Two open PRs that both edit the same old file conflict on the same lines, which is the bug in #2182. A PR that edits an old file also conflicts (modify/delete) with a cleanup PR that deletes it, which is the conflict q3 rejected. Fix: count only stamps in files that are absent at the merge base. Or, when `one_change` is set, refuse an edit to a stamp file that exists at the merge base, as `mixed-stamps` does. Then change P1.T2.S1 to test that rule.

<!-- fr:journal kind=finding scope=spec id=attempt1-s2 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s2 · finding [open] (reviewer: in scope) · A new stamp that names a page another queued PR moved fails the queue combination for no real reason

Returned as s2 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: consistency
target: spec
evidence: spec R6 ("A new stamp whose path is not a page of the config is a `bad-stamp` finding too"); R5 (only `mixed-stamps` is limited to one change); .github/workflows/ci.yml:553-559 (queue and merge_group run with no --base); packages/fr/src/fr/docs/check.py:59-71
scope: a new finding this change adds, and its behaviour in the queue
Take PR A, which renames docs/p.md to docs/q.md, and PR B, which stamps docs/p.md. Each passes alone. In the queue combination (no `--base`), q is changed, so B's covered change is current. B's stamp is still new and names a path that is no longer a page, so `bad-stamp` fails the combination and an entry is ejected. Today the stamp line in p would merge with A's rename. Fix: report the "names no page" part of `bad-stamp` only when `one_change` is set, as R5 does for `mixed-stamps`. Keep the shape errors reported in every mode. Add a queue-mode test.

<!-- fr:journal kind=finding scope=spec id=attempt1-s3 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s3 · finding [open] (reviewer: in scope) · The new `.docs-reviews/` root counts as installable code and is not one of the repo's own-artifact dirs

Returned as s3 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: codebase
target: spec
evidence: scripts/installable.py:19-27 (NOT_INSTALLED_DIRS has no `.docs-reviews/`, and any path with `/` is installable); .github/workflows/ci.yml:44-45 (the light lane needs "nothing installable"); tests/fr_scope.py:363 (OWN_ARTIFACT_DIRS); phase `files:`
scope: this change adds the root directory, so registering it belongs to the same change
`is_installable(".docs-reviews/x.yaml")` returns True. So the stamp-only cleanup PR that R10 asks the guide to describe would take the full CI lane, and `release_program` would count it as an installable change (a spare RC). Fix: add `.docs-reviews/` to NOT_INSTALLED_DIRS. If a test is meant to read the stamps as the repo's own files, also add it to fr_scope's OWN_ARTIFACT_DIRS. Name both in the spec and in the phase's `files:`, together with a test in test_installable.py.

<!-- fr:journal kind=finding scope=spec id=attempt1-s4 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s4 · finding [open] (reviewer: in scope) · Some texts say an unchanged page always fails, but R11 and the plan do not list them

Returned as s4 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: consistency
target: plan
evidence: packages/fr/src/fr/run/evidence/target.py:81-82 ("every page covering a path the branch changed must change too"); packages/fr/src/fr/defaults/workflows/fr-goal.yaml:281-282 ("refuses while a page covering a changed path is unchanged"); plan P1.T6.S1 (finds other pages by `git grep "reviewed. stamp" -- docs`); spec Design shape (no AGENTS.md)
scope: these lines are true today and become false because of this change
Today a stamp also changes the page. After this change, a page can stay unchanged and pass. The DERIVED_FROM text that run briefs show, and the workflow comment, then state a wrong rule. P1.T6.S1's grep would not find them: it searches only `docs/` for "reviewed stamp". Add both files to the phase's `files:` and to T6. R11's list names AGENTS.md, but the Design shape does not draw it; add it there.

<!-- fr:journal kind=finding scope=spec id=attempt1-s5 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s5 · finding [open] (reviewer: in scope) · The plan does not say what the `docs` deliver witness hashes once pages have no stamp line

Returned as s5 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: plan
target: plan
evidence: packages/fr/src/fr/run/evidence/derived.py:132-133 (the digest is `render.status_json(outcome.pages, [])`); packages/fr/src/fr/docs/render.py:47-54; spec R9; plan P1.T2.S3 and P1.T3.S2
scope: the witness value changes meaning because of this change
Today the witness hash includes each page's `reviewed`, so it records which stamps the evidence saw. After the pages lose the line, it hashes only paths and covers, unless `Outcome` carries the stamps and the call in derived.py passes them. That call must change anyway, because T3 changes `status_json` to show the latest stamp. R9's "latest by date" also has no tie-break for two stamps of the same page on the same date. The output must be deterministic, because the witness hashes it. Fix: have T2/T3 carry the stamps in `Outcome`, pass them in derived.py, fix the tie-break (e.g. by file name), and test both.

<!-- fr:journal kind=finding scope=spec id=attempt1-s6 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s6 · finding [open] (reviewer: in scope) · No test that a copied stamp written differently in YAML is still not new

Returned as s6 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: plan
target: plan
evidence: spec R2 ("whether it is untouched, or its file was renamed or copied"); plan P1.T2.S1; plan P1.T1.S1 (a date may be quoted or not)
scope: the plan could let a copy pass, which R2 forbids
SafeLoader reads an unquoted `reviewed: 2026-12-01` as a `date` and a quoted one as a `str`, and notes can be written plain, quoted or folded. If the comparison uses the raw YAML values, a copy of an old stamp with only the quoting changed counts as new. Fix: in P1.T2.S1, require that page, date and note are normalised (ISO date string, note as read) before the comparison. Add a "not new" case for a copy that differs only in how its date and note are quoted.

<!-- fr:journal kind=finding scope=spec id=attempt1-s7 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s7 · finding [open] (reviewer: in scope) · Some tasks have no refactor step and give no reason for that

Returned as s7 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: plan
target: plan
evidence: 01.yaml tasks 1, 3 and 4 (RED and GREEN only); tasks 5 and 6 (neither red nor green)
scope: the light shape requires red, green, refactor or a stated reason
Task 2 ends in a REFACTOR step. Tasks 1, 3 and 4 stop at GREEN and say nothing about refactoring. Tasks 5 (scenario) and 6 (texts) are not red/green work and do not say so. Fix: add a REFACTOR step, or a one-line reason why none is needed, to each of tasks 1, 3 and 4. Mark tasks 5 and 6 as verification and docs work.

<!-- fr:journal kind=finding scope=spec id=attempt1-s8 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s8 · finding [open] (reviewer: in scope) · `one_change` follows whether `--base` was given, so fr-debugging's local check never sees `mixed-stamps`

Returned as s8 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: consistency
target: spec
evidence: spec R5 and Design ("`fr docs check` sets when `--base` was given"); packages/fr/src/fr/commands/docs_cmd.py:57-61; plugins/super-fr/skills/fr-debugging/SKILL.md:90 (runs `fr docs check` with no --base); .github/workflows/ci.yml:14,557-559 (merge_group also runs with no base)
scope: unsure, tagged in: the proxy is this change's design, and the cost is only a later failure
Without `--base`, a feature branch still diffs one change against the default branch. But fr-debugging's pre-PR check runs with no `--base`, so a PR that deletes one stamp and adds another first fails in CI. The spec's argument that ci.yml needs no edit names the fr-queue push but not `merge_group`, which also runs with no base. Fix: make R11 tell fr-debugging (and the guide) to pass `--base origin/<default>`, and name `merge_group` next to the queue push in the Design.

<!-- fr:journal kind=finding scope=spec id=attempt1-s9 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s9 · finding [open] (reviewer: in scope) · The spec does not explain why stamps go on the product branch under quiet and stealth

Returned as s9 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: consistency
target: spec
evidence: spec R1 ("The path is the same under every placement"); tests/integration/test_repo_invariants.py:103-106 (quiet moves `.changes/` off the product branch, R43/R46); docs/explainers/fr-init.md:44-53
scope: unsure, tagged in: it is a placement decision the spec states without a reason, though not against any operator decision
Under quiet, fr's per-PR records (such as `.changes/` fragments) move off the product branch, and a tripwire keeps them off. The spec puts a new fr-named root directory on the product branch under every placement, including a stealth target's foreign repo. It gives no reason. There probably is one: the stamp must be in the PR's diff, and the page line it replaces was already product content. Fix: state that reason in R1 or the Design, so a later quiet/stealth review does not read `.docs-reviews/` as a leaked record.

<!-- fr:journal kind=finding scope=spec id=attempt1-s10 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### attempt1-s10 · finding [open] (reviewer: in scope) · Two parallel PRs writing the same note on the same day will happen often, and the fix text does not prevent it

Returned as s10 by reviewer SpecPlanReview in attempt 1, whose ticket the corrections ended.
check: consistency
target: spec
evidence: spec "What is new" (the one honest stamp refused: same page, date and note); plan P1.T3.S1 (the stale text's example stamp); the reviewed line in docs/docs-currency.md:17 (old notes already carry the change's slug)
scope: the refusal is known and as strict as before, but this change writes the text that could avoid it
Agents in a wave often stamp a widely covered page on the same day, with the same generic note such as "the page is still true". After one PR lands, the other's PR CI finds its stamp is not new and refuses it. Fix: have the stale fix text and the guide's example tell the author to name the change in the note (the branch slug, as this repo's notes already do). Have T3's example follow that advice.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-24T16:43:42+00:00 -->
### spec-review · review · independent spec review: 10 findings

Spec and plan were reviewed together (spec-plan-review, light shape).
- Decisions: q1–q5 are all followed. q1: path `.docs-reviews/<branch-slug>.yaml` (R1). q2: line removed here, readable elsewhere, tripwire (R7, R8). q3: no auto-cleanup, delete+add refused (R5, R10). q4: verified by a candidate scenario, no post-merge gate (Verification). q5: one agentic phase.
- Strictness: renamed, copied and untouched old stamps cannot pass, and the PR merge ref, merging main, rebases and the queue all keep the old guarantee.
- Weak points:
  - edits in place (s1);
  - queue-mode `bad-stamp` (s2);
  - stamps that differ only in YAML spelling (s6).
- Shallow clones behave as before: with no merge base, the check exits 2.
verified:
- packages/fr/src/fr/docs/model.py:57-60 — a missing or malformed `reviewed` is a PageError today (fr 11.4, packages/fr/pyproject.toml:3)
- packages/fr/src/fr/docs/load.py:121-147 — merge_base_of and changed_paths diff merge-base...HEAD with -M
- packages/fr/src/fr/docs/load.py:150-158 — _only_pins_moved applies only to M .yml/.yaml files; stamp files have no `uses:` lines
- packages/fr/src/fr/docs/check.py:28-71 — check() is pure; the stale rule is "page path not in changed"
- packages/fr/src/fr/docs/gate.py:30-51 — evaluate(root, config, base, placement); this is where one_change goes
- packages/fr/src/fr/docs/render.py:11-15,35-54 — the fix text and status_text/status_json print `reviewed`
- packages/fr/src/fr/commands/docs_cmd.py:57-61 — with no --base on a non-default branch, the diff is against the default branch
- packages/fr/src/fr/run/evidence/derived.py:91-133 — docs_witness calls evaluate and hashes status_json
- packages/fr/src/fr/yamlio.py:94 — StrictLoader exists and refuses repeated keys
- packages/fr/src/fr/config/tip.py:64, packages/fr/src/fr/artifacts/view.py:334 — existing `cat-file --batch` readers that the plan can reuse
- packages/fr/src/fr/triage/regen.py:1-10,49 — the queue resolves `reviewed:` conflicts; kept for R7
- packages/fr/src/fr/docs/placement.py:152-155 — tracked_roots looks only at REPO_ROOTS, so `.docs-reviews/` does not affect the placement finding
- .github/workflows/ci.yml:545,549-559 — PR runs pass --base; queue push and others run with no base; fetch-depth 0
- scripts/queue_docs.py:25-35 — a queue push checks the candidate or the release's parent
- scripts/build-site.py:1314, scripts/sync-readme.py:128-148 — neither reads `reviewed`; sync-readme uses parse_page (works once the line is optional)
- fr-config .fr/docs.yaml — pages docs/*.md, docs/explainers/*.md, docs/reference/*.md; must_cover is skills only; no page covers `.docs-reviews/`
- AGENTS.md:607-610,917 — the `fr/docs` entry and the `uv run fr` rule exist
- tests/scenarios/_docs_fixture.sh, docs-check-structure.sh:33-40, docs-check-flags-uncovered-change.sh:22-32 — the scenarios the plan changes exist as described
- tests/integration/test_scenarios.py:352-360,850-889 — how scenarios are registered
- tests/unit/test_tripwire_explainers_fresh.py:9,47-58 — the module and docstring that T4 edits
- tests/unit/test_run_evidence.py:795-850 — deliver/docs tests that T2 extends
- fr acceptance rows docs-check-structure and docs-check-flags-uncovered-change exist (features/2026-11/claude-tender-darwin-bj3d7j/acceptance.yaml:10,30); both new rows are in the phase's acceptance list

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · The conventional stamp file name can already exist, which refuses an honest stamp the spec says cannot be refused

check: consistency
target: spec
evidence: spec R1 ("`<name>` being the branch's slug by convention"), R2 ("A stamp written into a file that was already there does not count"), R10 (nothing deletes old stamp files), Design §What is new ("the one case that refuses an honest stamp"); plan P1.T3.S1 (the fix text names `.docs-reviews/<branch-slug>.yaml`)
scope: the collision only happens because of the naming convention and the "absent at the merge base" rule this change adds
Stamp files build up for good. So a branch name used a second time (a recurring `fix/<slug>`, a batch slug, or a reopened `docs-fixes`) finds `<branch-slug>.yaml` already at the merge base. An author who writes into it, as the fix text says, is refused as stale. That contradicts the Design's claim that the same note on the same day is the only honest stamp that fails. The spec should say the file must be a name not yet in `.docs-reviews/` (with a suffix when the slug's file exists). The stale fix text and the guide should say the same, the Design sentence should list this case, and P1.T3.S1 should test that text.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · Reverting a pull request that only stamped a page always fails, and the obvious fix gives mixed-stamps

check: consistency
target: spec
evidence: spec R5 (mixed-stamps), R2, intro ("The check asks for as much as before"); packages/fr/src/fr/docs/check.py:62-76 (today any change of the page file satisfies the check, so a revert that restores the old `reviewed:` line passes)
scope: a new failure mode that the move from a page line to separate stamp files creates
Take a revert of a merged stamp-only pull request, such as the forge's Revert button makes. It deletes that pull request's stamp file and changes covered code back. The page is then stale, and the natural fix (add a new stamp) is a delete plus an add, which R5 refuses. Today the same revert restores the page's line and passes. The spec should say what the author does: restore the deleted stamp file in the revert and add a new one, or edit the page. The `mixed-stamps` message and the docs-currency guide (R10/R11) should say it too, and a test in P1.T2.S2 should cover a revert.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Stamp files come from any author but are parsed with StrictLoader alone, not fr's reader for outside YAML

check: codebase
target: spec
evidence: spec Design §Reading stamps ("through `fr.yamlio.StrictLoader`"); packages/fr/src/fr/yamlio.py:94 (StrictLoader only refuses repeated keys); packages/fr/src/fr/yamlio.py:38 (`load_foreign(text, loader)`: limits alias expansion and size, and turns constructor exceptions into `yaml.YAMLError`); .github/workflows/ci.yml:551 (pull request runs parse whatever the pull request commits); plan P1.T1.S2
scope: this change adds the new input files and chooses how they are parsed
A stamp file is text from whoever opens the pull request, read in CI, at deliver and in the queue. Through `yaml.load(..., Loader=StrictLoader)`, an unquoted `reviewed: 2026-02-30` raises a plain ValueError, so the run crashes instead of reporting the `bad-stamp` that R6 promises. An alias bomb expands without limit. The repo already has the one place for this: `fr.yamlio.load_foreign(text, StrictLoader)`. The Design and P1.T1.S2 should name it, and P1.T1.S1 should add a case with nested aliases.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The ci.yml docs-check step name still states the old rule, and both the spec and the plan's search miss it

check: consistency
target: spec
evidence: .github/workflows/ci.yml:547 ("Pages covering a changed path changed too (pull request)"); spec R11 (texts that say a covered change always needs a changed page say "a page edit or a new stamp"), Design ("so `ci.yml` needs no edit"); plan P1.T6.S1 search pattern `reviewed. stamp|page did not|page is unchanged|must change too` (does not match "changed too"); plan `files:` lacks .github/workflows/ci.yml
scope: R11's own rule covers this text; leaving it out makes this change incomplete
The step's name is the line authors see in the PR's checks, and it says the page must change. After this change, a new stamp also passes. Rename the step (for example "Pages covering a changed path were edited or stamped (pull request)"). Drop "needs no edit" from the Design, or limit it to the `--base` arguments. Add ci.yml to the phase's `files:`, and widen the search so it matches "changed too".

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-24T16:43:42+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The plan says to add `.docs-reviews/` with a trailing slash to OWN_ARTIFACT_DIRS, which compares bare directory names

check: plan
target: plan
evidence: plan P1.T6.S1 ("add `.docs-reviews/` to `NOT_INSTALLED_DIRS` ... and to `OWN_ARTIFACT_DIRS`"); tests/fr_scope.py:363 (`OWN_ARTIFACT_DIRS = ("docs", ".fr", ".changes")`, compared with `parts[0]` at :372); scripts/installable.py:19 (`NOT_INSTALLED_DIRS` holds prefixes with a trailing slash)
scope: an instruction in this change's plan that would not work as written
The two tuples spell entries differently. `.docs-reviews/` is right for NOT_INSTALLED_DIRS, but in OWN_ARTIFACT_DIRS it never equals a path's first part, so `touches_own_artifacts` would never fire for a stamp. The step should say `.docs-reviews` there, and update the docstring on :369 and the module docstring on :27 to match.

<!-- fr:journal kind=review scope=spec id=spec-review-2 created=2026-12-24T16:43:42+00:00 -->
### spec-review-2 · review · independent spec review: 5 findings

First review's findings, checked against the corrected documents: s1 (R2's absent-at-merge-base rule), s2 (R6: bad-stamp for a stamp naming no page only in one-change runs), s3 (R12 and P1.T6.S1), s4 (P1.T6.S1 fixes DERIVED_FROM and the workflow comments), s5 (R9 tie-break and deliver digest; P1.T2.S2, P1.T3.S3), s6 (R2, P1.T2.S1 quoting cases), s7 (P1.T2.S4, P1.T3.S3; the other tasks' reasons go into the step record), s8 (R5 and P1.T6.S1 give the --base form; merge_group named), s9 (Design paragraph on placement), s10 (R11, P1.T3.S1) — all fixed.
Decisions: q1 (one file per pull request, .docs-reviews/<slug>.yaml) is honoured by R1; q2 by R7/R8 and §"An fr older than this change"; q3 by R5/R10; q4 by §Verification (strategy: candidate, no gate line); q5 by the one-phase plan, whose one agentic phase is TDD-shaped and lists all four acceptance rows.
Ways an old stamp could pass that I checked and found closed: untouched, renamed, copied, or respelled files; an entry added to an existing file; a combination run without --base; a pull request check against a merge commit (deletions already on main drop out of the diff). Restoring a stamp that main deleted earlier counts as new, the same as restoring an old `reviewed:` line today, so the check is no weaker.
verified:
- packages/fr/src/fr/docs/check.py:28 — check(pages, page_errors, tracked, changed, must_cover); :62-76 the stale rule (a change of the page satisfies it, R3)
- packages/fr/src/fr/docs/gate.py:30 — evaluate(root, config, base, placement); the only callers are docs_cmd.py:58 and run/evidence/derived.py:114
- packages/fr/src/fr/docs/load.py:120 merge_base_of, :128 changed_paths (both sides of a rename, -M), :71 tracked_files, :76 load_pages (reads the working tree)
- packages/fr/src/fr/docs/model.py:32 — Page.reviewed: str; :60-64 a missing `reviewed` is a PageError today (R7 changes this)
- packages/fr/src/fr/docs/render.py:11-15 _FIXES, :40 status text, :48 status JSON `reviewed`
- packages/fr/src/fr/docs/globs.py:41 — segment-aware match; no page in this repo covers `.docs-reviews/`
- packages/fr/src/fr/commands/docs_cmd.py:55-60 — without --base, a feature branch is still diffed against the default ref (one_change = base is not None is right); :75 status docstring
- packages/fr/src/fr/run/evidence/derived.py:91 docs_witness, :129-131 digest = sha256(status_json)
- packages/fr/src/fr/run/evidence/target.py:81-82 — DERIVED_FROM["docs"] states the old rule
- plugins/super-fr/defaults/workflows/fr-goal.yaml:280-282 and packages/fr/src/fr/defaults/workflows/ (wheel copy, 3 files)
- .github/workflows/ci.yml:551 pull request run with --base; :553-556 fr-queue run selects docs_head; :559 no --base on non-PR events (merge_group, fr-queue, main)
- scripts/queue_docs.py:24 — docs_head; stamps are read from commits, so the detached switch is harmless
- scripts/installable.py:19 NOT_INSTALLED_DIRS; scripts/ci_lane.py:83 light lane uses is_installable
- tests/fr_scope.py:363 OWN_ARTIFACT_DIRS, :366 touches_own_artifacts
- packages/fr/src/fr/yamlio.py:94 StrictLoader exists
- packages/fr/src/fr/triage/regen.py:49 — `_STAMP` (queue resolution of reviewed: hunks) stays, per the Design
- packages/fr/src/fr/proportionality.py:63 — EXEMPT_PREFIXES do not cover stamps (only an entry in a report that never blocks, like .changes/)
- tests/scenarios/{docs-check-structure,docs-check-flags-uncovered-change,docs-check-default-base-readonly,docs-check-placement-advice}.sh and _docs_fixture.sh exist; registered at tests/integration/test_scenarios.py:352-360
- tests/unit/{test_docs_model,test_docs_check,test_docs_cmd,test_docs_placement,test_run_evidence,test_installable,test_fr_scope,test_tripwire_explainers_fresh,test_docs_currency_flows,test_writing_standards_docs,test_skill_validation}.py exist
- scripts/sync-{opencode,hermes,readme,defaults-data}.py exist
- texts that tell an author how to stamp: plugins/super-fr/rules/docs-currency.md:9, .claude/rules/explainers-currency.md:12,31, plugins/super-fr/skills/fr-debugging/SKILL.md:90, plugins/super-fr/skills/fr-goal/SKILL.md:113, AGENTS.md:610, docs/docs-currency.md:28,56,61,110,112, docs/explainers/fr-debugging.md:206, docs/reference/cli.md:41,277; mirrors in .opencode/ and .hermes/ — all named or matched by P1.T6.S1
- .changes/feat-herdr-core-runner.yaml — the `feat-foo` slug convention R1 borrows

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-24T16:43:42+00:00 lens=security step=spec-plan-review -->
### lens-security-1 · lens · stamp files are new YAML that any pull request author writes and CI, deliver and the queue parse

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-24T16:43:42+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · strictness depends on which stamps count as new and on the git batch read

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: The conventional stamp file name can already exist, which refuses an honest stamp the spec says cannot be refused

R1 gives a suffix when the name is taken, R11 has the texts say so, and the Design lists this refusal beside the other.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: Reverting a pull request that only stamped a page always fails, and the obvious fix gives mixed-stamps

R5 and R11 say what the author of a revert does, in the finding's message and the guide.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Stamp files come from any author but are parsed with StrictLoader alone, not fr's reader for outside YAML

The Design reads stamp files through load_foreign with StrictLoader.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The ci.yml docs-check step name still states the old rule, and both the spec and the plan's search miss it

R11 and the Design rename the ci.yml step; its commands stay.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The plan says to add `.docs-reviews/` with a trailing slash to OWN_ARTIFACT_DIRS, which compares bare directory names

The Design now spells both entries exactly, with and without the slash. The plan step keeps its old wording; the spec is the contract the executor follows, and its brief repeats this.

<!-- fr:journal kind=finding scope=spec id=attempt1-s1-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s1 -->
### attempt1-s1-resolved · finding [fixed] · resolves attempt1-s1: Editing a stamp file that already exists counts as new, which brings the conflicts back

R2 and the plan count only stamps in files absent at the merge base.

<!-- fr:journal kind=finding scope=spec id=attempt1-s2-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s2 -->
### attempt1-s2-resolved · finding [fixed] · resolves attempt1-s2: A new stamp that names a page another queued PR moved fails the queue combination for no real reason

R6 reports a new stamp that names no page only when one change is judged; the plan has a combination test.

<!-- fr:journal kind=finding scope=spec id=attempt1-s3-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s3 -->
### attempt1-s3-resolved · finding [fixed] · resolves attempt1-s3: The new `.docs-reviews/` root counts as installable code and is not one of the repo's own-artifact dirs

R12 and the Design add the directory to NOT_INSTALLED_DIRS and OWN_ARTIFACT_DIRS; the plan tests both.

<!-- fr:journal kind=finding scope=spec id=attempt1-s4-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s4 -->
### attempt1-s4-resolved · finding [fixed] · resolves attempt1-s4: Some texts say an unchanged page always fails, but R11 and the plan do not list them

R11, the Design shape and plan step P1.T6.S1 name target.py, the workflow comments and AGENTS.md, with a wider search.

<!-- fr:journal kind=finding scope=spec id=attempt1-s5-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s5 -->
### attempt1-s5-resolved · finding [fixed] · resolves attempt1-s5: The plan does not say what the `docs` deliver witness hashes once pages have no stamp line

R9 fixes the tie-break and says the deliver digest carries the new stamps; the plan tests it.

<!-- fr:journal kind=finding scope=spec id=attempt1-s6-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s6 -->
### attempt1-s6-resolved · finding [fixed] · resolves attempt1-s6: No test that a copied stamp written differently in YAML is still not new

R2 and the Design compare parsed, stripped values; P1.T2.S1 tests a copy that differs in quoting only.

<!-- fr:journal kind=finding scope=spec id=attempt1-s7-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s7 -->
### attempt1-s7-resolved · finding [fixed] · resolves attempt1-s7: Some tasks have no refactor step and give no reason for that

P1.T3.S3 is a refactor step and the scenario task is labelled TEST; the other tasks give their reason in the phase's step record.

<!-- fr:journal kind=finding scope=spec id=attempt1-s8-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s8 -->
### attempt1-s8-resolved · finding [fixed] · resolves attempt1-s8: `one_change` follows whether `--base` was given, so fr-debugging's local check never sees `mixed-stamps`

R5 asks for the --base form in every text for authors, fr-debugging's included, and the Design names merge_group.

<!-- fr:journal kind=finding scope=spec id=attempt1-s9-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s9 -->
### attempt1-s9-resolved · finding [fixed] · resolves attempt1-s9: The spec does not explain why stamps go on the product branch under quiet and stealth

The Design says why a stamp is product content under every placement.

<!-- fr:journal kind=finding scope=spec id=attempt1-s10-resolved created=2026-12-24T16:43:42+00:00 state=fixed resolves=attempt1-s10 -->
### attempt1-s10-resolved · finding [fixed] · resolves attempt1-s10: Two parallel PRs writing the same note on the same day will happen often, and the fix text does not prevent it

R11 has the check's output and the guide ask for the change's name in the note.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-24T16:44:03+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  docs-stamp-must-be-new: none
  docs-stamps-merge-clean: none
row_kinds:
  docs-stamp-must-be-new: candidate
  docs-stamps-merge-clean: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-batch-reviewed-note-conflicts-3969bfc3fc00-a6033d9f created=2026-12-24T17:39:36+00:00 decided_by=operator -->
### leftovers-feat-batch-reviewed-note-conflicts-3969bfc3fc00-a6033d9f · decision · Grow leftovers-feat-batch-reviewed-note-conflicts-3969bfc3fc00-a6033d9f

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-batch-reviewed-note-conflicts-3969bfc3fc00-a6033d9f-2 created=2026-12-24T18:17:47+00:00 decided_by=operator -->
### leftovers-feat-batch-reviewed-note-conflicts-3969bfc3fc00-a6033d9f-2 · decision · Grow
