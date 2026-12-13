<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-gc-fast-forwarded-branch

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-13T07:44:06+00:00 -->
### repro · repro · gc reads an empty branch fast-forwarded to main as merged by content

A workspace cut at an older main, with no commits, moved to origin/main by merge --ff-only, reset --hard or rebase, is reaped. tests/unit/test_isolation_gc_fast_forward.py does each on a real repository; with the new check taken out, the three moves and the branch moved on after its own work landed fail.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-13T07:44:19+00:00 -->
### root-cause · root-cause · base_sha..tip holds only main's commits, and they count as the branch's landed work

branch_changes_present takes the recorded base_sha as the start (#757), so after a fast-forward main's own commits are the branch's changes and all of them are on main. A branch main was fast-forwarded to ends at the same commit, so the graph cannot tell the two apart. The branch's reflog can: it records how the tip got there.

<!-- fr:journal kind=root-cause scope=debug id=silent-log created=2026-12-13T07:44:32+00:00 -->
### silent-log · root-cause · The sweep logged no decision because one unreadable workspace ended it

A workspace of another repo still holds .devcontainer/fr-profiles.yaml, which fr 9.2 refuses (TransitionError). _gc_one_guarded caught IsolationError only, so the sweep exited 2 at that workspace, and decisions were printed only after the whole sweep. fr isolation gc --dry-run on the operator's host: exit 2 and no line before the fix, one line per workspace after it.

<!-- fr:journal kind=decision scope=debug id=doubt created=2026-12-13T07:44:45+00:00 -->
### doubt · decision · In doubt gc keeps the workspace; a merged PR is still reaped as before

The new checks apply only to merged-by-content, the verdict with no merged PR behind it. No reflog, or an unresolvable feature root, keeps the workspace.

<!-- fr:journal kind=finding scope=debug id=live-session-binding created=2026-12-13T07:44:59+00:00 state=open review_scope=out -->
### live-session-binding · finding [open] (reviewer: out of scope) · gc does not ask whether a live session is bound to the workspace

A comment on #2018 suggests that a background sweep keeps a workspace a live session is bound to, whatever the verdict, and names the session. A binding carries no process id or last-seen time, and a session holds one binding at a time, so fr cannot tell a live one from a dead one today. That needs a signal per harness and a rule for a crashed session.

<!-- fr:journal kind=finding scope=debug id=live-session-binding-resolved created=2026-12-13T08:00:51+00:00 state=open resolves=live-session-binding out_of_scope=true -->
### live-session-binding-resolved · finding [out-of-scope] · resolves live-session-binding: gc does not ask whether a live session is bound to the workspace

Needs its own design: a liveness signal per harness and a rule for a crashed session. To be filed as its own issue.
