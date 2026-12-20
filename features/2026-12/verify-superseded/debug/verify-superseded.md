<!-- fr:journal-schema=6 -->
# Journal: 2026-12-verify-superseded--verify-superseded

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-20T08:23:05+00:00 -->
### repro · repro · A later re-creation makes a landed deletion look missing (#2123)

Synthetic history: branch deletes a tracked file, main merges the branch and then re-creates the file with different content. verify-merge calls the deletion missing and recommends replay; down refuses cleanup. The same issue can affect later edits and squashes.
