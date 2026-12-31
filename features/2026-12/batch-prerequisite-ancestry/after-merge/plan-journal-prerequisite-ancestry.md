<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-prerequisite-ancestry--prerequisite-ancestry

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved-2 created=2026-12-31T08:19:02+00:00 state=open resolves=l-errors-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2381 -->
### l-errors-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2381] · resolves l-errors-r10: requires.py:81-94 `_word` escapes U+0080-U+00FF non-printables as one raw byte (and others as `\u`, unknown to macOS bash 3.2), so the printed command for a value or clone path with a non-breaking space now fails and removes nothing; it worked before this fix

Filed at archive as https://github.com/derio-net/super-fr/issues/2381.
