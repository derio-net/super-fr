<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-quiet-leftovers--quiet-leftovers

<!-- fr:journal kind=discovery scope=debug id=fetch-stderr-unproven created=2026-12-25T00:20:39+00:00 -->
### fetch-stderr-unproven · discovery · #2206: protection._fetch did not leak in the probe

It prints git's stderr unredacted, but git left the token out of its own connection error for an https URL. The missing redact() is plain in the code; a leak needs git or the remote to echo a credential.
