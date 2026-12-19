<!-- fr:journal-schema=6 -->
# Journal: 2026-12-migrate-artifact-outcome--migrate-artifact-outcome

<!-- fr:journal kind=repro scope=debug id=d194c18aeb57 created=2026-12-19T17:20:58+00:00 -->
### d194c18aeb57 · repro · A quiet migration claims an uncommitted journal was pushed (#2115)

In a quiet feature workspace with a carried schema-5 debug journal, run fr validate artifacts, then fr migrate artifacts --yes. The report calls the journal published configuration and prints git add -- without paths; the stamp edit remains in the placement worktree.

<!-- fr:journal kind=hypothesis scope=debug id=8732d65612fb created=2026-12-19T17:22:12+00:00 -->
### 8732d65612fb · hypothesis · The CLI inferred publication from a path outside the product

The migration report also includes local placement writes and both sides of relocations. Check successful configuration moves against the writer contract, separate unchanged and frozen files, and exercise the printed commands against synthetic Git checkouts.

<!-- fr:journal kind=root-cause scope=debug id=9c6c3ce87754 created=2026-12-19T17:22:40+00:00 -->
### 9c6c3ce87754 · root-cause · Commit advice discarded the migration outcome and validation omitted the owner

The CLI split changed_paths only by product containment. This lost the successful move to the configuration branch versus an ordinary stamp in the placement checkout, included kept sources, and always printed a product commit. Validation walks all live features, but its generic repair command only migrates the calling workspace’s unmerged feature.

<!-- fr:journal kind=finding scope=debug id=migration-advice created=2026-12-19T17:30:12+00:00 state=fixed -->
### migration-advice · finding [fixed] · Separate local edits from published configuration and identify the owning workspace

Use successful cross-space actions to identify publication. Intersect the other migration paths with each checkout’s Git changes and scope both commands to those literal paths. Validation names the owning branch for a carried stamp and avoids advising a frozen rewrite. Tests execute the commands in local quiet, stealth and product repositories, preserve unrelated staged work, and cover mixed, published-only and repeated runs. The first frozen assertion used a current plan stamp with stale contents; the corrected test uses a schema-5 journal and checks unchanged bytes. The six targeted files passed; Ruff, mypy and docs check passed.

<!-- fr:journal kind=review scope=debug id=debug-review created=2026-12-19T17:48:31+00:00 -->
### debug-review · review · DebugReview raised two in-scope findings on migration advice

The native read-only review found staged-only move sources and ignored in-place journals. Independent review also challenged the destination index, local-only moves, ignored destinations, reused pathspecs and stale named epic journals.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-19T17:48:31+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Dirty membership admits staged-only or already-staged-deleted move sources into unusable add/commit pathspecs.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-19T17:48:31+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Ignored untracked in-place stamp edits silently lose their local uncommitted outcome.

<!-- fr:journal kind=finding scope=debug id=move-pair-advice created=2026-12-19T17:48:31+00:00 state=fixed -->
### move-pair-advice · finding [fixed] · Preserve both sides of a move and keep the pathspec specific to one migration

Five red controls against the initial patch reproduced unsafe advice for untracked, ignored and preexisting destination cases, a second rename replacing the first command’s pathspec, and a stale shared epic reported current under --path. Withhold unsafe pairs, create a separate NUL pathspec per rename and direct stale epic files to the unscoped writer. All five regressions and the current epic control passed in the 169-test run.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-19T17:48:31+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Dirty membership admits staged-only or already-staged-deleted move sources into unusable add/commit pathspecs.

Read the index column of Git status without rename folding. Withhold both move paths for any staged change at either end, including a deleted working copy of a staged destination. Four index-state regression cases passed. Two more red controls showed that a text-mode Git read failed on unrelated non-UTF-8 bytes and confused CR and LF names. Read only the requested paths as NUL-delimited bytes.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-19T17:48:31+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Ignored untracked in-place stamp edits silently lose their local uncommitted outcome.

Check ignored paths among non-dirty local writes and identify the uncommitted journal explicitly without printing a staging command. Added a quiet schema-5 ignored journal case.

<!-- fr:journal kind=ruled-out scope=debug id=267f343c56d0 created=2026-12-19T18:08:06+00:00 -->
### 267f343c56d0 · ruled-out · First draft CI: one prose correction, unrelated clone failure

At 440db70a the 175 passing focused tests included both Git byte-path controls. The local fast tier passed 1159, skipped 771 and failed two checkout-state assertions (snapshot path relative to product, usage id). Neither failed on CI run 50519824200. Shard 5 lost .git/objects/maintenance.lock during the test_straggler.py:79 fixture clone; no change to the fixture. The site check found a 28-word sentence. Split it in 4bcaf50b; the revised instruction has 18 words and the generated blocks remain in sync.
