<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-driver-truth-leftovers--batch-driver-truth-leftovers

<!-- fr:journal kind=repro scope=debug id=repro-unread created=2026-12-26T09:13:01+00:00 -->
### repro-unread · repro · A setting fr could not read is taken as not set

Scratch repos with a bare origin. (1) super-fr#2253: git.push: ask on the default branch; refuse_unattended_under_ask answers the hold, and None when every git call times out. (2) super-fr#2250: placement quiet with ci type none on fr-config and a workflow on main; ci_none_at answers False. (3) super-fr#2254 code 3: a .fr/profiles.yaml that does not parse; ci_none_at answers False with no error.
