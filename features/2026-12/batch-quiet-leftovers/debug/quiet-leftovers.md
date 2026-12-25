<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-quiet-leftovers--quiet-leftovers

<!-- fr:journal kind=discovery scope=debug id=fetch-stderr-unproven created=2026-12-25T00:20:39+00:00 -->
### fetch-stderr-unproven · discovery · #2206: protection._fetch did not leak in the probe

It prints git's stderr unredacted, but git left the token out of its own connection error for an https URL. The missing redact() is plain in the code; a leak needs git or the remote to echo a credential.

<!-- fr:journal kind=ruled-out scope=debug id=one-cause created=2026-12-25T00:20:56+00:00 -->
### one-cause · ruled-out · The six members do not share one root cause

Three independent causes, in different code. (1) Absence is assumed, not established: _locate, usable_bytes, profiles_config and services _read_config take a path that is not there, or a clone that may lack fr-config, as no configuration (#2197, #2202, #2203). (2) ensure_artifacts_current runs the ordinary migration ahead of fr placement migrate-branch unless the marker says drifted; a fresh workspace's marker says quiet, so the cross-space profiles hop refuses before pre_split can carry the file (#2198). (3) Text from a repo file, a remote URL or git is printed without escaping or redaction (#2205, #2206). Fixing any one leaves the other two.
