<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-index-refresh--epic-index-refresh

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-22T20:00:15+00:00 -->
### repro · repro · v11.1.0 refuses to refresh an index after a saved chart edit

Reproduced on d0dcff48f5 (release v11.1.0) with disposable fixtures: a local bare remote, the quiet placement and an in-memory forge. Publish the chart, save an edit of its brief to fr, then run 'fr epic publish demo --yes'. It exits 2 with 'reconcile the changed epic index before publishing', diffing the new brief against the published one. A new unmerged chart under repo fails the same way after a committed edit. Three new tests fail; the two that pin refusal of outside edits and unknown prior versions already pass.
