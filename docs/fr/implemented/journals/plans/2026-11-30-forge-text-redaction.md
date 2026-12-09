<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-forge-text-redaction

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T21:05:35+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · _AUTH_HEADER scheme group used \s+, so a schemeless credential followed by a line break or word was kept as the scheme and printed (phase 1)

debt/render.py _AUTH_HEADER: `Authorization: s3cr3t\nHost: x` printed s3cr3t. Fixed: spaces and tabs only between scheme and credential; tests for both cases.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T21:05:35+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · quoted Digest masking stopped at the first inner quote, leaking username and response (phase 1)

Fixed: a quoted Digest value is masked to its matching closing quote, backslash escapes skipped; JSON-escaped and dict-repr tests.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-30T21:05:35+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · _TOKEN_PARAM's \s* crossed line breaks and matched a /token: URL path (phase 1)

Fixed: spaces and tabs only around the separator, and (?<!/) before the name; tests.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-30T21:05:35+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · redact tests covered the happy path only (phase 1)

Added negatives (prose `token`, tokens=3, max_tokens=3, SHA in URL, bare word), the URL-credential ordering case, the line-break cases, quoted Digest, a linear-time bound on adversarial input, and debt_cmd._clean.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-30T21:05:35+00:00 phase=1 state=open review_scope=out -->
### p1-r5 · finding [open] (reviewer: out of scope) · camelCase token parameters (refreshToken=, apiToken:) are not masked (phase 1)

True, but the spec limits R1 to `*_token`; not caused by this change's scope decision gap - a follow-up.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-30T21:05:35+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 5 findings (4 in scope, fixed; 1 out of scope) (phase 1)

Dispatched feature-dev:code-reviewer (separate context, not the implementer) over spec R1/R2, the plan phase and the code. R2 found clean (forge_body stays a leaf, no CONTROL/_hidden references remain). R1's two leaks and the newline false positive fixed in 'fix(redaction): keep scheme and token separators on one line, mask quoted Digest to its closing quote' with tests; 73 targeted tests pass.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-11-30T21:05:35+00:00 phase=1 lens=security step=review-phase -->
### lens-security-1 · lens · credential and hidden-character handling on untrusted forge text: false negatives in redact are the main risk (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T21:05:35+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: _AUTH_HEADER scheme group used \s+, so a schemeless credential followed by a line break or word was kept as the scheme and printed (phase 1)

Scheme and credential separated by [ \t]+ only; tests.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T21:05:35+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: quoted Digest masking stopped at the first inner quote, leaking username and response (phase 1)

Quoted Digest masked to the matching closing quote with escapes skipped; tests.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-30T21:05:35+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: _TOKEN_PARAM's \s* crossed line breaks and matched a /token: URL path (phase 1)

[ \t]* around the separator and (?<!/); tests.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-30T21:05:35+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: redact tests covered the happy path only (phase 1)

Negative, ordering, line-break, Digest, linear-time and debt_cmd tests added.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-30T21:05:35+00:00 phase=1 state=open resolves=p1-r5 out_of_scope=true -->
### p1-r5-resolved · finding [out-of-scope] · resolves p1-r5: camelCase token parameters (refreshToken=, apiToken:) are not masked (phase 1)

Not caused by this change: the spec scopes R1 to `*_token` names; camelCase parameter names are a separate follow-up.

<!-- fr:journal kind=decision scope=plan id=p2-d1 created=2026-11-30T21:24:02+00:00 phase=2 -->
### p2-d1 · decision · R3 sites route through logins.matches; issue and PR records pass is_bot None, comment records and gh author dicts pass their is_bot (phase 2)

`logins.matches(login, is_bot, logins)` is the one predicate at every R3 site this phase owns:
admit.pinned, claims.trusted_author (so admit.latest_admit, claims.read_claims and
queue_comment._marked inherit it), intake._admitted_otherwise (trusted and BOT_LOGINS
clauses), collect._admitted (is_bot from the raw `author` dict) and
_withhold_untrusted_pr_titles, triage.debt.is_trusted_digest, batch.distrust (so batch_adopt's
_untrusted inherits it), batch_adopt's supersede comment (extracted as `_supersede_noted` so it
is testable alone), operator_entries._preapprove's adder, triage_queue_cmd's preapproval adder
warning and triage_admit_cmd's already-eligible check. Issue and PR records spell a bot in the
login (`app/x`, `x[bot]`), so those sites pass None (spec §C). `record_is_bot(record)` reads a
record's `is_bot` as a bool or None. The pre-lowered `allowed = {t.lower() ...}` copies in
admit.latest_admit, claims.read_claims and queue_comment._marked stay: they are harmless now
that matches lowercases, and removing them is churn outside R3.

<!-- fr:journal kind=discovery scope=plan id=p2-x1 created=2026-11-30T21:24:02+00:00 phase=2 -->
### p2-x1 · discovery · Login comparisons that stay exact, and why (phase 2)

Grep of packages/fr/src/fr/triage and commands/triage_*.py for login comparisons after the
change: `label_trust.author_trusted` reads a write permission per login from the forge (no
configured or derived set), so it is not an R3 site; it treats `x[bot]` as a bot but not
`app/x`, which only matters if a label event's actor is ever spelled `app/x` (REST events give
`x[bot]`). `claims.read_claims`' `authors` list deduplicates untrusted logins for display, not
trust. `batch_merge`'s `allowed` sets are merge methods. The R3 sites in origins and
`fr triage issue show` belong to later phases (R5, R8).

<!-- fr:journal kind=discovery scope=plan id=p2-x2 created=2026-11-30T21:24:02+00:00 phase=2 -->
### p2-x2 · discovery · Two scenario fake gh scripts served list_issue_comments through `gh issue view --json comments` (phase 2)

tests/scenarios/fixtures/{gate-backfill-apply,printed-commands-run}/bin/gh answered the old
read; gatebackfill calls list_issue_comments, so both now answer `gh api graphql` with the
paged comments shape (nodes + pageInfo), and the dead `--json comments` branch is gone. The
unit tests that faked the old argv (test_real_ghclient, test_forge_adapter_batch_ops) and the
REST record's key set (test_real_ghrestclient) were moved to the new shape.

<!-- fr:journal kind=discovery scope=plan id=p2-x3 created=2026-11-30T21:24:02+00:00 phase=2 -->
### p2-x3 · discovery · Fixtures captured once from public derio-net/super-fr#1758 (phase 2)

tests/fixtures/github_rest/issue_1758_comments.json (REST) and
tests/fixtures/gh/issue_1758_comments_graphql.json (the adapter's own GraphQL query), captured
2026-11-30. The issue has two comments, both by a User, so the Bot, Organization and null-author
cases and the two-page split edit named fields of a copy, as each test's docstring says. The
GraphQL and REST records of the capture are asserted equal field for field, which pins
"every other field keeps its value". A REST comment with no `user` now reports is_bot None
(unknown), not False.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T21:24:02+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

logins.py was written once to the spec's shape (Account, account, listed, matches) plus one reader, record_is_bot, that the sites share; nothing duplicated to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-11-30T21:24:02+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the GraphQL record builder is one function (_graphql_comment) and the query one constant; the REST record gained one key; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-11-30T21:24:02+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

no code change was needed: the tests passed on the Task 2/3 code, so there was nothing to refactor

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T21:29:44+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · list_issue_comments passed owner and name with gh -F, which types an all-digit or true/false/null repo name (phase 2)

real_ghclient.py list_issue_comments. Fixed: -f for owner, name and cursor; -F for number only; test asserts the flags.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T21:29:44+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · GraphQL paging returned a truncated list when hasNextPage was true but endCursor missing (phase 2)

An unread page would leave an outside comment unpinned. Fixed: raise GhError; test.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T21:29:44+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · no test for the GraphQL read's error path or its one call for an issue with no comments (phase 2)

Added: GhError propagates, zero comments costs one call, missing cursor refuses.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-30T21:29:44+00:00 phase=2 state=open review_scope=out -->
### p2-r4 · finding [open] (reviewer: out of scope) · BOT_LOGINS keeps a bare github-actions, so the account-type check never constrains the debt bot (phase 2)

debt/render.py BOT_LOGINS predates this change, which widens nothing; removing the bare entry needs every reader of the bot's login checked first.

<!-- fr:journal kind=discovery scope=plan id=p1-sec-yaml-continuation created=2026-11-30T21:29:44+00:00 phase=1 -->
### p1-sec-yaml-continuation · discovery · after phase 1's review, an automated security review flagged a YAML token value on an indented next line and /x_token= in a path (phase 1)

Fixed in 'fix(redaction): mask a YAML token value on an indented next line, and *_token names after a slash' with tests; an unindented next line stays untouched (p1-r3).

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-11-30T21:29:44+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 4 findings (3 in scope, fixed; 1 out of scope) (phase 2)

Dispatched feature-dev:code-reviewer on Opus (separate context, not the implementer) over spec R3/R4, the plan phase and the code. No trust widening beyond R3; canonical_comment byte-identical to main; every R3 site routed through matches; p2-x1's exact logins justified. The GraphQL read's flags, cursor truncation and error-path tests fixed in 'fix(forge): send the comment query's strings with -f and refuse a next page without a cursor'; 158 targeted tests pass.

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-11-30T21:29:44+00:00 phase=2 lens=errors step=review-phase -->
### lens-errors-1 · lens · the new GraphQL comment read and the export guard add refusal, truncation and unread paths that must fail closed (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T21:29:44+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: list_issue_comments passed owner and name with gh -F, which types an all-digit or true/false/null repo name (phase 2)

-f for strings, -F for the number; test.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T21:29:44+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: GraphQL paging returned a truncated list when hasNextPage was true but endCursor missing (phase 2)

GhError on a next page without a cursor; test.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T21:29:44+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: no test for the GraphQL read's error path or its one call for an issue with no comments (phase 2)

Error-path, one-call and missing-cursor tests added.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-30T21:29:44+00:00 phase=2 state=open resolves=p2-r4 out_of_scope=true -->
### p2-r4-resolved · finding [out-of-scope] · resolves p2-r4: BOT_LOGINS keeps a bare github-actions, so the account-type check never constrains the debt bot (phase 2)

Not caused by this change: the bare github-actions entry predates it and this change widens nothing for it.

<!-- fr:journal kind=discovery scope=plan id=p3-sec-export-guard created=2026-11-30T21:57:56+00:00 phase=3 -->
### p3-sec-export-guard · discovery · export destination guard fails closed on every git and remote read (security review) (phase 3)

Review of the R6 command guard, folded in: only a destination in no git checkout
(git ran and said so) or a checkout with no remote at all exports unchecked, with the
unchanged not-checked line; any other git failure refuses. A checkout with remotes but
no origin checks every remote. For each remote the fetch URL and every push URL
(get-url --push --all) must be github.com and readable, and the destination is guarded
against each resolved repo. The checkout is resolved from the real write root
<to>/<scope name> (or its nearest existing ancestor), so a nested checkout is judged.
The wave driver's _export also resolves the checkout's origin fetch URL and every push
URL (Checkout.remote_urls, fr.triage.export_remotes.remote_slug) and refuses, as an
export refusal before add_worktree, any that is not the guarded repo on github.com.

<!-- fr:journal kind=discovery scope=plan id=p3-x1 created=2026-11-30T21:57:56+00:00 phase=3 -->
### p3-x1 · discovery · gh CLI drops authorAssociation; origins reads it through issue_associations(state=all) (phase 3)

ORIGINS_ISSUE_LIST_FIELDS now asks for author and authorAssociation; fr.gh.list_issues
strips authorAssociation for the CLI, so collect fills it with one per-repo
issue_associations read at state "all" and the issue limit. The shared fixtures
(triage_origins_fixtures) gained ViewerReads (viewer, config 404, associations). The
export guard now strict-reads snapshots, so a test writing a bogus snapshot was fixed.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-30T21:57:56+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the association read gained two parameters with unchanged defaults; nothing duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-30T21:57:56+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

guard_state gained one defaulted target_kind; refusal texts are built from one helper (_this); nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-11-30T21:57:56+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

the driver guard is one try block at the top of _export reusing guard_state; nothing to fold

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-30T22:03:49+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · export guard tests missed URL shapes, a nonexistent or symlinked --to, git missing, and a client that cannot be built (phase 3)

Added: scp, ssh://, no .git, mixed-case origins; a not-yet-existing path; a symlinked --to; git missing; the C locale; a driver whose visibility client fails to build. The driver's pushurl-only mismatch and no-retry, and the GraphQL MEMBER closed-issue title, were already tested (test_triage_batch_drive_cmd.py, test_triage_origins_redaction.py).

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-30T22:03:49+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · _destination_toplevel matched English git output without pinning the locale (phase 3)

Fixed: git runs with LC_ALL=C and LANGUAGE=C; test.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-11-30T22:03:49+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · the driver's export guard caught only TriageError; a client that fails to build crashed the pass (phase 3)

Fixed: OSError and forge errors there are an export refusal (_GUARD_UNREADABLE); test.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-11-30T22:03:49+00:00 phase=3 state=open review_scope=out -->
### p3-r4 · finding [open] (reviewer: out of scope) · a transient visibility read failure is a blocked export refusal for the pass, not a retry (phase 3)

Follows the spec's 'owed, never retried' wording for a refusal; not caused by a defect in this change.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-11-30T22:03:49+00:00 phase=3 -->
### review-p3 · review · phase 3 review: 4 findings (3 in scope, fixed; 1 out of scope) (phase 3)

Dispatched feature-dev:code-reviewer (separate context, not the implementer) over spec R5/R6, the plan phase and the code. No path lets an outsider's title or an unchecked write through; layering and module budget hold. Fixes in 'fix(triage): export guard reads git in the C locale and refuses a visibility client that cannot be built' and 'fix(triage): name the export guard's unreadable errors as one typed tuple'; 53 targeted tests plus the layering and budget tripwires pass.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-30T22:03:49+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: export guard tests missed URL shapes, a nonexistent or symlinked --to, git missing, and a client that cannot be built (phase 3)

Edge-case tests added; the rest already existed.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-30T22:03:49+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: _destination_toplevel matched English git output without pinning the locale (phase 3)

git runs in the C locale; test.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-11-30T22:03:49+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: the driver's export guard caught only TriageError; a client that fails to build crashed the pass (phase 3)

Client and read errors are export refusals; test.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-11-30T22:03:49+00:00 phase=3 state=open resolves=p3-r4 out_of_scope=true -->
### p3-r4-resolved · finding [out-of-scope] · resolves p3-r4: a transient visibility read failure is a blocked export refusal for the pass, not a retry (phase 3)

Not caused by this change: the spec makes a refusal owed and never retried; transient-vs-permanent classification is a separate concern.

<!-- fr:journal kind=discovery scope=plan id=p4-sec-brief-commands created=2026-11-30T22:14:49+00:00 phase=4 -->
### p4-sec-brief-commands · discovery · a brief must never name an fr command that does not exist (phase 4)

test_every_fr_command_a_brief_names_exists (tests/unit/test_triage_batch_dispatch.py)
extracts each backticked `fr <words>` from UNTRUSTED_RULE, THREAD_RULE and a rendered
brief and runs `<words> --help` through fr.cli.app, expecting exit 0. It was red while
THREAD_RULE named `fr triage issue show` before the verb was registered, then green.

<!-- fr:journal kind=discovery scope=plan id=p4-d1 created=2026-11-30T22:14:49+00:00 phase=4 -->
### p4-d1 · discovery · fr-goal's skill file sits at its 120-line cap, so the R9 sentence is appended to the announce line (phase 4)

tests/unit/test_skill_validation.py caps a skill at 120 lines; fr-goal had exactly 120,
so its R9 sentence joined an existing long line instead of adding a paragraph.

<!-- fr:journal kind=discovery scope=plan id=p4-d2 created=2026-11-30T22:14:49+00:00 phase=4 -->
### p4-d2 · discovery · issue show fails closed on three axes (phase 4)

A comment is shown only for an owner, member or collaborator association, a login that
logins.matches finds in pr_authors or the viewer, or a valid ready-fr admission whose
digest equals the current one. A comment with no association and no is_bot is withheld.
The command exits 2 on any read failure (reason redacted) and on a pull request.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-11-30T22:14:49+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

two constants reworded in place; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-11-30T22:14:49+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

render_issue was written once to the spec's shape and reuses intake, admit, logins and batch_dispatch helpers; nothing duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t3 created=2026-11-30T22:14:49+00:00 phase=4 -->
### no-refactor-p4-t3 · discovery · no-refactor-because P4.T3 (phase 4)

the command reuses admit's key and URL patterns and collect's association read; no second copy to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t4 created=2026-11-30T22:14:49+00:00 phase=4 -->
### no-refactor-p4-t4 · discovery · no-refactor-because P4.T4 (phase 4)

one sentence per skill and a one-clause edit in fr-triage; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-11-30T22:19:21+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · issue show filled authorAssociation from an open-only 500-issue list (phase 4)

A closed or older member-authored issue was withheld. Fixed: a one-issue REST read (issue_association on both GitHub clients); an adapter without it leaves the association unread (not eligible); tests for a closed MEMBER issue and an unread association.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-11-30T22:19:21+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · comment trust used pr_authors plus the viewer, while the pin and THREAD_RULE use pr_authors only (phase 4)

Fixed: comments are trusted by association or pr_authors alone; tests updated and a pr_authors on/off test added.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-11-30T22:19:21+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · --repo was silently ignored beside a ref that names its own repo (phase 4)

Fixed: a disagreeing --repo is refused; tests.

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-11-30T22:19:21+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · tests omitted the fail-closed paths (phase 4)

Added: config, comment, viewer and association read failures exit 2 and print nothing; a closed issue; a deleted author; CR, U+2028/2029 and a forged close marker; the pr_authors effect; hostile refs.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-11-30T22:19:21+00:00 phase=4 state=open review_scope=out -->
### p4-r5 · finding [open] (reviewer: out of scope) · _URL_RE and the repo regex accept any host and a repo segment like ../.. (shared with fr triage admit) (phase 4)

fr triage admit predates this change; issue show no longer relies on those regexes alone (p4-r7).

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-11-30T22:19:21+00:00 phase=4 state=open review_scope=out -->
### p4-r6 · finding [open] (reviewer: out of scope) · forge error text is printed after redact (secrets only), the same as admit (phase 4)

Shared error-printing convention that predates this change.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-11-30T22:19:21+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · issue show passed a `..` repo segment to the forge, which could walk the API's routes (phase 4)

Raised by the orchestrator while fixing p4-r4's hostile-ref test. Fixed: every ref form is checked against a strict owner/repo path with no `.`/`..` segment before any read; tests for four dot-segment refs and a dotted repo name.

<!-- fr:journal kind=review scope=plan id=review-p4 created=2026-11-30T22:19:21+00:00 phase=4 -->
### review-p4 · review · phase 4 review: 7 findings (5 in scope, fixed; 2 out of scope) (phase 4)

Dispatched feature-dev:code-reviewer (separate context, not the implementer) over spec R7-R9, the plan phase, the code, skills and docs. No leak of an ineligible author's text or an outside comment and no fence bypass; the rule texts match §F verbatim; the brief's commands resolve. p4-r1..r4 and p4-r7 fixed in 'fix(triage): issue show reads the issue's own association, trusts comments as the pin does, and refuses a dot segment or a disagreeing --repo'; 230 targeted tests pass, ruff and mypy clean.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-11-30T22:19:21+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: issue show filled authorAssociation from an open-only 500-issue list (phase 4)

One-issue association read; tests.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-11-30T22:19:21+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: comment trust used pr_authors plus the viewer, while the pin and THREAD_RULE use pr_authors only (phase 4)

Comment trust is association or pr_authors only; tests.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-11-30T22:19:21+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: --repo was silently ignored beside a ref that names its own repo (phase 4)

Disagreeing --repo refused; tests.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-11-30T22:19:21+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: tests omitted the fail-closed paths (phase 4)

Fail-closed path tests added.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-11-30T22:19:21+00:00 phase=4 state=open resolves=p4-r5 out_of_scope=true -->
### p4-r5-resolved · finding [out-of-scope] · resolves p4-r5: _URL_RE and the repo regex accept any host and a repo segment like ../.. (shared with fr triage admit) (phase 4)

Not caused by this change: the shared regexes belong to fr triage admit, which predates it; issue show validates on its own (p4-r7).

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-11-30T22:19:21+00:00 phase=4 state=open resolves=p4-r6 out_of_scope=true -->
### p4-r6-resolved · finding [out-of-scope] · resolves p4-r6: forge error text is printed after redact (secrets only), the same as admit (phase 4)

Not caused by this change: the redact-then-print convention is admit's and predates it.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-11-30T22:19:21+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: issue show passed a `..` repo segment to the forge, which could walk the API's routes (phase 4)

Strict owner/repo check before any read; tests.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T22:25:50+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · the export remote-URL check was described on no page

fr-wave-driver.md and fr-triage.md now say the export checks every remote's fetch and push address (the driver: origin's must name the guarded repo), and that a forge or network error retries next pass while a refusal does not.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-30T22:25:50+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a transient forge or OS error on the export guard counted as an operator-only refusal

wave_driver_export.py: _GUARD_UNREADABLE errors now go through _export_failed (a failed write, retried next pass, --once exits 1); policy refusals stay refusals; test updated.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-11-30T22:25:50+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · redact kept an unschemed credential as the 'scheme' when another word followed

debt/render.py: only a known scheme (_AUTH_SCHEMES) is kept; any other value is masked to the closing quote, the next quote or the end of the line (Digest: end of line). Spec R1 and §A updated; tests for `-H Authorization:SECRET -H ...`, a 40-hex value followed by prose, a custom scheme, NTLM and lower-case bearer.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-11-30T22:25:50+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · the export remote refusal printed the raw origin URL, which can carry user:token@

wave_driver_export.py names the slug only.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-30T22:25:50+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · the real Checkout.remote_urls was never run; every export test stubbed it

test_triage_gitseam.py: a real clone with a fetch URL and two pushurls, and a missing remote raising GitError.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-30T22:25:50+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · no test for an unknown account type giving is_bot None

GraphQL unknown __typename and REST missing user / unknown type tested; REST now reads an unknown type as unknown (None), as GraphQL does, instead of False.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-11-30T22:25:50+00:00 -->
### lens-review-1 · review · lens review: 4 lenses, 6 findings (all in scope, fixed)

One reviewer per lens over the whole diff from ff4dd957 with the shape file: docs-accuracy, errors, security (Opus), tests. Each found the shape file matching the diff. Fixed in 'fix(triage): transient export-guard errors retry, REST reads an unknown account type as unknown; document the remote URL check' and 'fix(redaction): keep only a known Authorization scheme; name the slug, never the URL, in the export remote refusal'; 106 redaction and 199 adapter/gitseam/login tests pass.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T22:25:50+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: the export remote-URL check was described on no page

Both pages describe the remote-URL check and the retry rule.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-30T22:25:50+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a transient forge or OS error on the export guard counted as an operator-only refusal

Transient errors are a failed write, retried; test.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-11-30T22:25:50+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: redact kept an unschemed credential as the 'scheme' when another word followed

Only a known scheme is kept; spec and tests updated.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-11-30T22:25:50+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: the export remote refusal printed the raw origin URL, which can carry user:token@

The refusal names the slug, never the URL.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-30T22:25:50+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: the real Checkout.remote_urls was never run; every export test stubbed it

Real-clone remote_urls tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-30T22:25:50+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: no test for an unknown account type giving is_bot None

Unknown-type tests; REST aligned with GraphQL.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved-2 created=2026-11-30T23:01:18+00:00 state=fixed resolves=p3-r4 answered_by=operator -->
### p3-r4-resolved-2 · finding [fixed] · resolves p3-r4: a transient visibility read failure is a blocked export refusal for the pass, not a retry

Fixed by the errors-lens fix l-errors-r1: forge or OS errors on the export guard are a failed write retried next pass; the operator approved marking it fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved-2 created=2026-11-30T23:01:39+00:00 phase=1 state=open resolves=p1-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1852 -->
### p1-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1852] · resolves p1-r5: camelCase token parameters (refreshToken=, apiToken:) are not masked (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1852.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved-2 created=2026-11-30T23:01:49+00:00 phase=2 state=open resolves=p2-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1853 -->
### p2-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1853] · resolves p2-r4: BOT_LOGINS keeps a bare github-actions, so the account-type check never constrains the debt bot (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1853.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved-2 created=2026-11-30T23:02:00+00:00 phase=4 state=open resolves=p4-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1854 -->
### p4-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1854] · resolves p4-r5: _URL_RE and the repo regex accept any host and a repo segment like ../.. (shared with fr triage admit) (phase 4)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1854.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved-2 created=2026-11-30T23:02:10+00:00 phase=4 state=open resolves=p4-r6 tracked_by=https://github.com/derio-net/super-fr/issues/1855 -->
### p4-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1855] · resolves p4-r6: forge error text is printed after redact (secrets only), the same as admit (phase 4)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1855.
