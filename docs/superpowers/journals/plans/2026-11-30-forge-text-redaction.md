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
