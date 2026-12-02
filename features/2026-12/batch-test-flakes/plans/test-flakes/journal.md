<!-- fr:journal-schema=5 -->
# Journal: 2026-12-02-test-flakes

<!-- fr:journal kind=discovery scope=plan id=p1-d1 created=2026-12-02T05:58:25+00:00 phase=1 -->
### p1-d1 · discovery · relative-PATH bash test passes on this host (phase 1)

test_a_relative_path_entry_holding_a_git_is_never_run passes here because bash shares git's directory; the failure mode (FileNotFoundError from a PATH without bash) was shown with a throwaway script, then the test was changed to run bash by absolute path.

<!-- fr:journal kind=discovery scope=plan id=p1-d2 created=2026-12-02T05:58:25+00:00 phase=1 -->
### p1-d2 · discovery · test_p4_f12 pinned the old status argv (phase 1)

tests/unit/test_isolation_preserve.py::test_p4_f12 matched argv[:2] == [git, status]; updated to the --no-optional-locks form.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a one-line test change; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

a two-line test change; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

three one-line argv changes sharing one comment; the shared fixture is already minimal

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

ran ruff format (rewrapped one test line), ruff check, mypy and bash -n: clean; re-stamped the isolation explainer as still true

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-02T06:02:32+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · test_isolation_preserve.py:872 `runner.fail=["git","status"]` no longer matches the new argv, so the git-less fallback test silently stops injecting the failure (phase 1)

The fake runner fails a git argv by prefix (test_isolation_preserve.py:67); `_porcelain`'s
status argv is now `["git","--no-optional-locks","status",...]`, so the injected failure
never fired and test_p4_f10 no longer reached the git-less fallback (it still passed).

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-02T06:02:32+00:00 phase=1 -->
### p1-review · review · phase 1 review: 1 finding (in scope), fixed (phase 1)

Independent reviewer checked R1 (flag placement on the three status calls; no other
sweep-path status; real-git test's control and sweep path), R2 (require_clean bash and
cwd), R3 (bash resolved before PATH narrows), R4 (moving clock reaches fr.record.apply),
the change fragment, the acceptance row's test-name refs and the explainer stamp. One
finding, p1-r1 (in scope): a stale prefix matcher in test_isolation_preserve.py.
Verified against the code and fixed with a mutation-proven assertion.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-02T06:02:32+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: test_isolation_preserve.py:872 `runner.fail=["git","status"]` no longer matches the new argv, so the git-less fallback test silently stops injecting the failure (phase 1)

runner.fail now names ["git","--no-optional-locks","status"], and the test asserts a call with that prefix was recorded; with the old prefix the test now fails (mutation-checked), with the fix all 77 preserve tests pass.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-02T06:03:44+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · reviewed note says the gc sweep takes no index lock, but gc's agent-worktree sweep still runs plain `git status --porcelain` (agent_worktrees.py:173, called from gc.py:72)

docs/explainers/fr-isolation.md:18's new `reviewed` note claimed the whole sweep takes
no index lock; the agent-worktree sweep (agent_worktrees.py:173) still runs a plain status
in detached agent worktrees, which R1 does not cover.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-02T06:03:44+00:00 -->
### lens-review · review · lens review: docs-accuracy — 1 finding (in scope), fixed

docs-accuracy reviewer examined docs/explainers/fr-isolation.md, gc.py, local.py,
preserve.py and the shape file: the page body is accurate; the new reviewed note
overclaimed. Fixed by narrowing the note to the three workspace status reads R1 covers
(agent worktrees are detached, aged, sessionless — not workspaces fr commits in).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-02T06:03:44+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: reviewed note says the gc sweep takes no index lock, but gc's agent-worktree sweep still runs plain `git status --porcelain` (agent_worktrees.py:173, called from gc.py:72)

The reviewed note now names the three workspace status reads (merged-and-clean check, reap hazard, preserve listing) and 'no workspace index lock'; `fr docs check` is current.
