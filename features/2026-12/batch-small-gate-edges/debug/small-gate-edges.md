<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-small-gate-edges--small-gate-edges

<!-- fr:journal kind=repro scope=debug id=repro-2231 created=2026-12-25T09:26:13+00:00 -->
### repro-2231 · repro · write to agent://Rev from a base clone is blocked as a file edit (#2231)

Through the omp extension's own tool_call handler, cwd an fr-enabled base clone: `write` to agent://Rev, proc://1/kill, local://x.md, cfg://a/b, file:///tmp/x and README.md are all blocked with the edit refusal.

<!-- fr:journal kind=repro scope=debug id=repro-2229 created=2026-12-25T09:26:41+00:00 -->
### repro-2229 · repro · Five removals after the log are missed in a directory holding ignored files (#2229)

Real git repo, .codegraph/ holding an ignored database, log written, then the removal, then newest_code_mtime: missed for reset --hard HEAD~, for rm plus commit --amend, for a staged-only file removed, for an assume-unchanged file unlinked, and for a sparse-checkout exclusion.

<!-- fr:journal kind=repro scope=debug id=repro-2233 created=2026-12-25T09:27:00+00:00 -->
### repro-2233 · repro · A dead connection on branch fix/unauthorized-retry reads as a refusal (#2233)

Checkout.push_leased to an unresolvable host: refs/heads/fix/x raises TransientPushError, refs/heads/fix/unauthorized-retry raises PushRefusedError. git's words are the same in both.

<!-- fr:journal kind=root-cause scope=debug id=cause-2231 created=2026-12-25T09:27:21+00:00 -->
### cause-2231 · root-cause · The omp write extractor treats every value under a path key as a file

packages/fr-omp-extension/src/paths.ts writePaths returns keyedPaths unfiltered, so an omp internal address is resolved against the session directory. omp's write documentation: agent:// sends a message, proc://<id>/kill stops a job, proc://<id>/mode sets persistence, and plain proc://<id> sends text to a service's stdin (which may be a shell); local:// and vault:// are files, conflict:// rewrites repo files, cfg:// changes omp settings and may save a settings file, ssh:// writes a remote file, mcp:// is whatever the server does. An unknown scheme is refused by omp itself.

<!-- fr:journal kind=root-cause scope=debug id=cause-2229 created=2026-12-25T09:27:43+00:00 -->
### cause-2229 · root-cause · Nothing left in the checkout names the removed file, and the stated limits omit it

In an ambiguous directory a removal is counted only through _deleted_code_paths, which reads git diff and the branch's log. reset and amend take the commit out of that log; a staged-only file was never in a commit; assume-unchanged and skip-worktree entries are hidden from git diff. The docstring's THE STATED LIMITS names only untracked files and ctime-only changes. Naming the first two would need the reflog as a second history (more refusals after ignored churn, the false positive gh#1980 removed), and a staged-only file cannot be named at all.

<!-- fr:journal kind=root-cause scope=debug id=cause-2233 created=2026-12-25T09:28:03+00:00 -->
### cause-2233 · root-cause · The denial pattern is run over the echoed command, not git's output

gitseam._run raises GitError with the whole command line in its message. push_leased and push_ref_cas pass str(exc) to _push_failure, so _DENIED (and _STALE_LEASE, _NO_ATOMIC, _TRANSPORT) also match branch names and the directory. f41d57085e added the word unauthorized to _DENIED.

<!-- fr:journal kind=discovery scope=debug id=three-causes created=2026-12-25T09:28:21+00:00 -->
### three-causes · discovery · The three members have three separate causes

They share no code: an omp extractor, a freshness scan's stated limits, and a push-failure reader. The delivery rules ask to stop and ask the operator before fixing when there is more than one.

<!-- fr:journal kind=decision scope=debug id=op-three-causes created=2026-12-25T09:30:49+00:00 decided_by=operator -->
### op-three-causes · decision · Fix all three separate causes in this one PR; nothing to do before merge or after landing

Operator, in the one question round: all three in one PR. Follow-up: none, since tests drive the built omp extension and a real git push.

<!-- fr:journal kind=decision scope=debug id=limit-2229 created=2026-12-25T09:31:59+00:00 -->
### limit-2229 · decision · #2229: state the five cases as known limits and close the issue

From the same question round as op-three-causes, where the operator chose stating the limits over reading the reflog, which would refuse valid logs more often and still could not name a staged-only file.

<!-- fr:journal kind=decision scope=debug id=proc-2231 created=2026-12-25T09:32:18+00:00 -->
### proc-2231 · decision · #2231: of proc:// only /kill and /mode pass from the base checkout

From the same question round as op-three-causes. agent:// messages pass; text typed into a running service stays refused, since it can reach a shell the shell gate never sees. local://, cfg://, ssh://, mcp://, conflict:// and vault:// stay refused: each may name a file or a target fr cannot tell.

<!-- fr:journal kind=finding scope=debug id=fix-2231 created=2026-12-25T09:45:14+00:00 state=fixed -->
### fix-2231 · finding [fixed] · write passes agent:// messages and proc:// kill and mode, and nothing else

paths.ts NO_FILE is a closed pattern used by the write extractor alone, and only when every named target matches. gate.test.ts pins 8 addresses that pass and 18 that stay refused, a file:// address of a real base-clone file, a call that also names a real path, and edit, ast_edit and an unknown tool. The committed bundle is rebuilt.

<!-- fr:journal kind=finding scope=debug id=fix-2233 created=2026-12-25T09:45:14+00:00 state=fixed -->
### fix-2233 · finding [fixed] · A failed push is judged by git's own output, with names taken out

GitError.output holds git's words without the echoed command; push_leased and push_ref_cas classify that. Quoted words, status-line refs and URLs in it are ignored by the denial pattern. test_queue_errors.py pushes fix/unauthorized-retry over a dead port and past a timeout (transient), and pins that real denials beside a hang-up stay denials.

<!-- fr:journal kind=finding scope=debug id=fix-2229 created=2026-12-25T09:45:14+00:00 state=fixed -->
### fix-2229 · finding [fixed] · newest_code_mtime states the five removals it cannot see

Docstring only, as the operator chose (limit-2229). Each of the five was reproduced first.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-25T09:54:16+00:00 state=open review_scope=out -->
### d-r4 · finding [open] (reviewer: out of scope) · omp's "@/abs/path" shorthand is judged relative to the workspace, so a write to a base-clone file passes the edit gate from a workspace

omp 19.8.14's expandPath strips a leading : (before /, ~, ./, ../ or a drive letter) and then a leading @ (before / or ~/). fr's omp extractor hands the string on as written, so the gate joins it to the session directory. Observed: from a workspace a plain absolute base-clone path is refused and the same path with @ in front is allowed. Read in omp's source, not performed: that the write then lands in the base clone. It was there before this branch.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-25T09:54:51+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · _NAMED misses names printed without quotes (GitLab's "merge request for <branch>", ssh "To <url>", a bare host), so a dead connection can still read as a refusal

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-25T09:55:14+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Push errors are built without output=, so .output holds the echoed command again; refusal_reason still matches GH006/GH013 in a branch name, and GitError's docstring is false

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-25T09:56:38+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · newest_code_mtime's staged-only limit says "unstaged and removed", but a plain rm of a staged file still in the index is missed too, and plain git diff names it

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-25T10:27:37+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · ast_edit entries that omp trims, unquotes or splits on ; , or space (e.g. w.ts;/base/a.ts) still pass the gate from a workspace

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-25T10:27:51+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · write unwraps [...] twice in omp but once in fr, so [[/base/x]] passes the gate; ~\x/.. is also expanded differently

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-25T10:28:05+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · sloppy @@:open "/base/x" passes the gate, while omp's edit engine strips the quotes and writes the base-clone file

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-25T10:28:18+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · the narrowed unauthorized pattern reads denials like 'Unauthorized' or 401-Unauthorized as transient, and still matches a branch named exactly unauthorized

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-25T10:28:30+00:00 state=open review_scope=out -->
### d-r8 · finding [open] (reviewer: out of scope) · a hashline MV <dest> line is never judged, so a move into the base clone passes the gate from a workspace

omp's hashline edit grammar has a line MV <dest> that renames the section's file. The event's derived paths come from the [path#TAG] headers only, and fr's extractor reads only those headers, so the destination is judged nowhere. Observed: the gate allows [w.ts#1A2B] followed by MV <base>/README.md from a workspace. Read, not performed: that omp then moves the file there. origin/main has the same gap.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-25T10:44:03+00:00 state=fixed resolves=d-r8 answered_by=operator -->
### d-r8-resolved · finding [fixed] · resolves d-r8: a hashline MV <dest> line is never judged, so a move into the base clone passes the gate from a workspace

The operator chose to fix it here. In a hashline section the destination of an MV line is a target; a move to a base-clone path is refused, one inside the workspace and MV as text are allowed.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-25T10:44:25+00:00 state=fixed resolves=d-r4 answered_by=operator -->
### d-r4-resolved · finding [fixed] · resolves d-r4: omp's "@/abs/path" shorthand is judged relative to the workspace, so a write to a base-clone file passes the edit gate from a workspace

The operator chose to fix it here. Every target is judged as written and as omp's rewrites make it (paths.ts REWRITES, applied until nothing changes). omp's write resolves its target through the same functions, so the bypass was real. 14 spellings by 3 tools are pinned.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-25T10:44:47+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: _NAMED misses names printed without quotes (GitLab's "merge request for <branch>", ssh "To <url>", a bare host), so a dead connection can still read as a refusal

unauthorized is the only denial with no space in it, so the only one a name can hold: it now counts as a word of its own, and the list _NAMED is gone. Tests add GitLab's line, ssh To lines, a bare host and a branch called unauthorized, beside real Unauthorized denials.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-25T10:45:08+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Push errors are built without output=, so .output holds the echoed command again; refusal_reason still matches GH006/GH013 in a branch name, and GitError's docstring is false

All push errors carry output=exc.output; refusal_reason and is_check_pending read it. Git's status line prints the ref too, so the protection codes match with the colon the forge prints, which a ref cannot hold. A real refused push of fix/GH006 pins it.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-25T10:45:33+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: newest_code_mtime's staged-only limit says "unstaged and removed", but a plain rm of a staged file still in the index is missed too, and plain git diff names it

The docstring now says: only ever staged, then removed, unstaged first or not, and names git diff <base or HEAD>.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-25T10:46:10+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: ast_edit entries that omp trims, unquotes or splits on ; , or space (e.g. w.ts;/base/a.ts) still pass the gate from a workspace

ast_edit judges the string as written and each part of it split on ; , or space, trimmed and unquoted. Five list forms are refused from a workspace; a list of workspace paths and a workspace file with a space in its name are allowed.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-25T10:46:32+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: write unwraps [...] twice in omp but once in fr, so [[/base/x]] passes the gate; ~\x/.. is also expanded differently

The rewrites run until nothing changes, so [[path]] and [[path#TAG]#TAG] are judged; ~\x is the home directory followed by \x.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-25T10:46:53+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: sloppy @@:open "/base/x" passes the gate, while omp's edit engine strips the quotes and writes the base-clone file

A surrounding pair of double quotes is one of the rewrites, for every tool; the quoted sloppy header is pinned.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-25T10:47:14+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: the narrowed unauthorized pattern reads denials like 'Unauthorized' or 401-Unauthorized as transient, and still matches a branch named exactly unauthorized

unauthorized_client (a real OAuth error code) is a denial again, and GitLab's hint for a branch called unauthorized is not one. Left as they are, on purpose: 'Unauthorized' in single quotes and 401-Unauthorized, which no forge is known to print and which git's quoted refs and a branch such as 401-unauthorized do look like.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-25T10:53:51+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · ast_edit refuses an absolute workspace path holding a space, comma or semicolon from a base-clone cwd or an unknown base; origin/main allowed it and omp does not split it

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-25T10:54:12+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: ast_edit refuses an absolute workspace path holding a space, comma or semicolon from a base-clone cwd or an unknown base; origin/main allowed it and omp does not split it

1

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-25T10:54:39+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · ast_edit list splitting cuts on every separator at once, so w.ts;/root/My Proj/a.ts still passes the gate into a base clone whose path has a space

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-25T10:55:04+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: ast_edit list splitting cuts on every separator at once, so w.ts;/root/My Proj/a.ts still passes the gate into a base clone whose path has a space

1

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-25T10:55:30+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · single-quoted hashline paths (MV '/base/x', ['/base/x'#TAG]) pass the gate from a workspace, while omp's parser strips the quotes

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-25T10:55:55+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: single-quoted hashline paths (MV '/base/x', ['/base/x'#TAG]) pass the gate from a workspace, while omp's parser strips the quotes

1

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-25T10:56:19+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · a quoted MV to an absolute workspace path, the form omp asks for with spaced paths, is refused from a base-clone cwd or an unknown base; origin/main allowed it

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-25T10:56:39+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: a quoted MV to an absolute workspace path, the form omp asks for with spaced paths, is refused from a base-clone cwd or an unknown base; origin/main allowed it

1

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-25T11:05:15+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · ast_edit lists of absolute workspace paths with a space after the separator or quoted entries ($W/a.ts, $W/b.ts) are refused from a base-clone cwd or an unknown base, because raw untrimmed entries are judged; origin/main allowed them

omp trims each part of a list and takes its double quotes off before it uses it; the port also judges the raw part, which looks relative. Three earlier fixes of the same surface (387413b763, 14dc01d0e8, b8652445a1) each drew a new finding on how omp reads a path.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved-2 created=2026-12-25T11:05:36+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved-2 · finding [fixed] · resolves d-r10: ast_edit refuses an absolute workspace path holding a space, comma or semicolon from a base-clone cwd or an unknown base; origin/main allowed it and omp does not split it

listEntries ports omp's own rule: an entry that is there is never split; else on ;, else on , when some part is there, else on spaces when every part is. Seven such names are allowed from the base clone and with no known directory.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved-2 created=2026-12-25T11:05:54+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved-2 · finding [fixed] · resolves d-r11: ast_edit list splitting cuts on every separator at once, so w.ts;/root/My Proj/a.ts still passes the gate into a base clone whose path has a space

One separator at a time, as omp does, so a ; part keeps its spaces. Pinned with a clone at a path holding a space, plain, quoted and as a glob.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved-2 created=2026-12-25T11:06:14+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved-2 · finding [fixed] · resolves d-r12: single-quoted hashline paths (MV '/base/x', ['/base/x'#TAG]) pass the gate from a workspace, while omp's parser strips the quotes

The quote rewrite takes either kind of quote; both forms are pinned.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved-2 created=2026-12-25T11:06:34+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved-2 · finding [fixed] · resolves d-r13: a quoted MV to an absolute workspace path, the form omp asks for with spaced paths, is refused from a base-clone cwd or an unknown base; origin/main allowed it

The destination is read without its pair of quotes; the quoted, single-quoted and bare forms are allowed from the base clone and with no known directory.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-25T11:16:08+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: ast_edit lists of absolute workspace paths with a space after the separator or quoted entries ($W/a.ts, $W/b.ts) are refused from a base-clone cwd or an unknown base, because raw untrimmed entries are judged; origin/main allowed them

The operator approved this fourth attempt. An entry is trimmed and its double quotes come off before it is judged, as omp does. Compared with main's gate over 980 lists of workspace paths, from the workspace and from the base checkout: none is refused by the branch only. Six list forms are pinned.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-25T11:21:44+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · a bare lower-case `mv a b` body row in a hashline edit is read as an MV move (the regex has /i), so a workspace edit origin/main allowed is refused; omp's MV is upper case only and it accepts rows without `+`

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-25T11:22:06+00:00 state=open review_scope=out -->
### d-r16 · finding [open] (reviewer: out of scope) · the `rename` target of a patch-mode edit is not a judged path key, so a relative or `@/base` rename passes the gate; origin/main has the same gap

Observed: an edit of a workspace file with rename src/b.ts from the base checkout, or @<base>/b.ts from the workspace, is allowed. Read, not performed: that omp then puts the file in the base checkout.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-25T11:28:16+00:00 state=fixed resolves=d-r16 answered_by=operator -->
### d-r16-resolved · finding [fixed] · resolves d-r16: the `rename` target of a patch-mode edit is not a judged path key, so a relative or `@/base` rename passes the gate; origin/main has the same gap

The operator chose to fix it here. rename is a judged path key; a relative rename from the base checkout and an @/base one from a workspace are refused, a workspace one and a null field pass.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-25T11:28:40+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: a bare lower-case `mv a b` body row in a hashline edit is read as an MV move (the regex has /i), so a workspace edit origin/main allowed is refused; omp's MV is upper case only and it accepts rows without `+`

The move line is matched in capitals only, as omp's grammar does, and the comment says that omp takes content lines without a +. A shell script's mv line under an absolute workspace header passes from the base checkout.

<!-- fr:journal kind=finding scope=debug id=d-r17 created=2026-12-25T11:42:41+00:00 state=open review_scope=in -->
### d-r17 · finding [open] (reviewer: in scope) · ast_edit's list splitting also cuts ops pat/out text that starts with `/` (a `// a; b` comment) into relative pieces, so an edit of an absolute workspace path is refused from a base-clone cwd or an unknown base; origin/main allowed it and omp splits only `paths`

<!-- fr:journal kind=finding scope=debug id=d-r17-resolved created=2026-12-25T11:43:00+00:00 state=fixed resolves=d-r17 -->
### d-r17-resolved · finding [fixed] · resolves d-r17: ast_edit's list splitting also cuts ops pat/out text that starts with `/` (a `// a; b` comment) into relative pieces, so an edit of an absolute workspace path is refused from a base-clone cwd or an unknown base; origin/main allowed it and omp splits only `paths`

Only the paths field is split, once, before the rewrites. Compared with main's gate: 9018 calls carrying real source and script lines as content, and 980 lists of workspace paths, none refused by the branch only; 90 lists that reach the base checkout, all refused.

<!-- fr:journal kind=review scope=debug id=review-7 created=2026-12-25T11:50:53+00:00 -->
### review-7 · review · Seventh independent review, of the whole branch at 5b6a81d5ee: none

SmallGateReview7 read the whole branch and raised nothing. Six earlier reviewers raised d-r1 to d-r17 over the rounds before it: SmallGateReview d-r1 to d-r4, SmallGateReview2 d-r5 to d-r9, SmallGateReview3 d-r10 to d-r13, SmallGateReview4 d-r14, SmallGateReview5 d-r15 and d-r16, SmallGateReview6 d-r17. All are fixed; d-r4, d-r8 and d-r16 predate the branch and the operator chose to fix them here.

<!-- fr:journal kind=decision scope=debug id=merge-main created=2026-12-25T12:03:54+00:00 -->
### merge-main · decision · Merged origin/main (a4549bd96a): one conflict, in gitseam._run

Batch quiet-leftovers (PR 2240) landed first and masks URL credentials in GitError's message. Both kept: the message is masked as on main, and output, git's words apart from the command, is masked too. A push to a URL holding a password pins it. Follow-up unchanged: none.

<!-- fr:journal kind=finding scope=debug id=d-r18 created=2026-12-25T12:08:01+00:00 state=open review_scope=in -->
### d-r18 · finding [open] (reviewer: in scope) · the merge's new credential test passes with masking switched off (git strips the password from that message itself and the command names only origin), so nothing pins the masking of GitError.output

<!-- fr:journal kind=finding scope=debug id=d-r18-resolved created=2026-12-25T12:08:19+00:00 state=fixed resolves=d-r18 -->
### d-r18-resolved · finding [fixed] · resolves d-r18: the merge's new credential test passes with masking switched off (git strips the password from that message itself and the command names only origin), so nothing pins the masking of GitError.output

The test now pushes to a remote whose hook prints a URL with a token in it, so git's own words hold it. Run with the masking of output taken out it fails, with it in place it passes.

<!-- fr:journal kind=review scope=debug id=review-9 created=2026-12-25T12:11:44+00:00 -->
### review-9 · review · Ninth independent review, of the merged head c57d28417c: none

SmallGateReview9 read the commit after the merge and the merged diff and raised nothing. SmallGateReview8 read the merge of main and raised d-r18, fixed. The whole branch before the merge was read clean by SmallGateReview7 (review-7).

<!-- fr:journal kind=decision scope=debug id=ci-docs-fragment created=2026-12-25T12:42:34+00:00 -->
### ci-docs-fragment · decision · First CI run: docs/omp.md in shorter sentences, and the change fragment on the fr branch

The writing check allows 25 words a sentence. Under quiet a fragment in .changes/ is refused; fr change add wrote it to the feature. No code changed. Follow-up unchanged: none.

<!-- fr:journal kind=finding scope=debug id=d-r19 created=2026-12-25T12:46:41+00:00 state=open review_scope=in -->
### d-r19 · finding [open] (reviewer: in scope) · docs/omp.md no longer names `file://` among the addresses refused in a base clone; it now appears only as a spelling omp reads as a path, though `file:///tmp/x` is still refused there

<!-- fr:journal kind=finding scope=debug id=d-r19-resolved created=2026-12-25T12:47:01+00:00 state=fixed resolves=d-r19 -->
### d-r19-resolved · finding [fixed] · resolves d-r19: docs/omp.md no longer names `file://` among the addresses refused in a base clone; it now appears only as a spelling omp reads as a path, though `file:///tmp/x` is still refused there

file:// is back in the list of examples (3a4979da76); one word, no code.

<!-- fr:journal kind=finding scope=debug id=d-r20 created=2026-12-25T12:47:23+00:00 state=open review_scope=out -->
### d-r20 · finding [open] (reviewer: out of scope) · docs/omp.md line 92 says the edit gate blocks a base-clone write "while a pipeline is live", but writeGate reads no pipeline state and blocks it always; same sentence on origin/main

Suggested text: The extension blocks a write to a base clone, whether or not a pipeline is live.

<!-- fr:journal kind=finding scope=debug id=d-r20-resolved created=2026-12-25T12:47:45+00:00 state=open resolves=d-r20 out_of_scope=true -->
### d-r20-resolved · finding [out-of-scope] · resolves d-r20: docs/omp.md line 92 says the edit gate blocks a base-clone write "while a pipeline is live", but writeGate reads no pipeline state and blocks it always; same sentence on origin/main

There before this branch. The operator said to file any later gap of that kind and deliver this PR.

<!-- fr:journal kind=finding scope=debug id=d-r20-resolved-2 created=2026-12-25T12:48:14+00:00 state=open resolves=d-r20 tracked_by=https://github.com/derio-net/super-fr/issues/2249 -->
### d-r20-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2249] · resolves d-r20: docs/omp.md line 92 says the edit gate blocks a base-clone write "while a pipeline is live", but writeGate reads no pipeline state and blocks it always; same sentence on origin/main

Filed at deliver as https://github.com/derio-net/super-fr/issues/2249.

<!-- fr:journal kind=review scope=debug id=review-11 created=2026-12-25T12:49:30+00:00 -->
### review-11 · review · Eleventh independent review, of the delivered head 3a4979da76: none

SmallGateReview11 read the last commit, one word in docs/omp.md, and raised nothing. SmallGateReview10 read the docs commit before it: d-r19 fixed, d-r20 filed as issue 2249. SmallGateReview7 and SmallGateReview9 read all the code clean.
